"""Images and PDFs linked to the original file (like \\includegraphics).

The slide keeps only the file path. This service reads the file, draws it on
the screen and **watches the disk**: if the file is rewritten (e.g. the plot was generated
again), the slide updates by itself.

PDF is drawn by Qt (QtPdf) at a resolution proportional to the zoom; the real vector
version goes into the final PDF on export (Stage 5).

EPS is converted to (vector) PDF by MiKTeX's `epstopdf` (which uses the Ghostscript bundled with it) and the
conversion is cached in the data folder; from then on the EPS behaves like a one-page PDF.
The slide keeps pointing to the original `.eps` (if it is rewritten, it is converted again).

**Animated** GIF/WebP move on screen (editor and presentation): one QMovie per file, which only plays while
someone draws it (stops after `PARAR_ANIMACAO_S` without being drawn) and announces each new frame through the
`quadro` signal. Thumbnails (`quadros_parados`) and the PDF use the 1st frame.
"""

from __future__ import annotations

import hashlib
import math
import os
import shutil
import subprocess
import time
from collections import OrderedDict
from contextlib import contextmanager
from pathlib import Path

from PySide6.QtCore import (QBuffer, QByteArray, QIODevice, QObject, QRectF, QSize, QSizeF, Qt,
                            QTimer, Signal)
from PySide6.QtGui import QColor, QFont, QImage, QImageReader, QMovie, QPainter, QPen
from PySide6.QtPdf import QPdfDocument
from PySide6.QtSvg import QSvgRenderer

from .config import pasta_dados
from .modelo import Objeto, retangulo_completo
from .idioma import tr

EXT_RASTER = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".webp", ".tif", ".tiff"}
EXT_SVG = {".svg"}
EXT_PDF = {".pdf"}
EXT_EPS = {".eps"}
EXTENSOES = EXT_RASTER | EXT_SVG | EXT_PDF | EXT_EPS
FILTRO_DIALOGO = "Imagens e PDF (" + " ".join("*" + e for e in sorted(EXTENSOES)) + ")"


def filtro_dialogo() -> str:
    """File-dialog filter of images and PDF, in the interface language."""
    return tr("Imagens e PDF") + " (" + " ".join("*" + e for e in sorted(EXTENSOES)) + ")"

INTERVALO_VERIFICACAO_MS = 800   # how often it checks whether some file changed
LIMITE_CACHE = 24                # rendered images kept in memory
LADO_MAX = 4096                  # largest side (px) of a rendered image
EXT_ANIMAVEL = {".gif", ".webp"}  # formats that can be animated
PARAR_ANIMACAO_S = 3.0           # a GIF nobody drew for this long stops playing (saves processor)


def tipo_do_arquivo(caminho: str) -> str | None:
    """"raster", "svg", "pdf", "eps" or None (unsupported extension)."""
    ext = Path(caminho).suffix.lower()
    if ext in EXT_EPS:
        return "eps"
    if ext in EXT_RASTER:
        return "raster"
    if ext in EXT_SVG:
        return "svg"
    if ext in EXT_PDF:
        return "pdf"
    return None


def tamanho_svg(r: QSvgRenderer) -> QSizeF:
    """Natural size of an SVG (with decimals): uses the viewBox, otherwise the declared size."""
    vb = r.viewBoxF()
    if vb.width() > 0 and vb.height() > 0:
        return QSizeF(vb.width(), vb.height())
    return QSizeF(r.defaultSize())


def _assinatura(caminho: str) -> tuple[int, int] | None:
    """(modification date, size) of the file; None if it does not exist."""
    try:
        st = os.stat(caminho)
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def _programa_epstopdf() -> str | None:
    """Path of `epstopdf` (from MiKTeX), or None."""
    achado = shutil.which("epstopdf")
    if achado:
        return achado
    xe = shutil.which("xelatex")
    if xe:
        for nome in ("epstopdf.exe", "epstopdf"):
            p = Path(xe).with_name(nome)
            if p.is_file():
                return str(p)
    return None


def _balde(pixels: float) -> int:
    """Rounds to a power of 2 (few cached versions, without losing sharpness)."""
    return int(min(LADO_MAX, max(128, 2 ** math.ceil(math.log2(max(pixels, 1))))))


class ServicoImagens(QObject):
    mudou = Signal(str)   # the file (path) was changed on disk
    quadro = Signal(str)  # an animated GIF (path) moved to the next frame: whoever shows it must repaint

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._vistos: dict[str, tuple | None] = {}      # caminho -> assinatura confirmada
        self._candidatos: dict[str, tuple | None] = {}  # change detected, waiting for it to settle
        self._pdfs: dict[str, QPdfDocument] = {}
        self._buffers: dict[str, QBuffer] = {}
        self._svgs: dict[str, QSvgRenderer] = {}
        self._originais: dict[str, QImage] = {}
        self._eps: dict[str, tuple] = {}                # path of the .eps -> (signature, converted pdf | None, error)
        self._cache: OrderedDict[tuple, QImage] = OrderedDict()
        self._animados: dict[str, bool] = {}            # path -> has more than one frame?
        self._filmes: dict[str, QMovie] = {}            # GIFs tocando
        self._ultimo_uso: dict[str, float] = {}         # path -> when it was drawn for the last time
        self._parados = 0                               # > 0: draw the 1st frame (thumbnails)
        self._timer = QTimer(self, interval=INTERVALO_VERIFICACAO_MS)
        self._timer.timeout.connect(self._verificar)
        self._timer.start()

    # ------------------------------------------------------------ watching
    def vigiar(self, caminho: str) -> None:
        if caminho and caminho not in self._vistos:
            self._vistos[caminho] = _assinatura(caminho)

    def _verificar(self) -> None:
        self._parar_esquecidos()
        self._verificar_disco()

    def _verificar_disco(self) -> None:
        """Checks whether some file in use changed. Only accepts the change when the file
        stops changing (avoids reading a file still being written)."""
        for caminho, antiga in list(self._vistos.items()):
            atual = _assinatura(caminho)
            if atual == antiga:
                self._candidatos.pop(caminho, None)
            elif self._candidatos.get(caminho, "-") == atual:   # stable for 2 checks
                self._candidatos.pop(caminho, None)
                self._vistos[caminho] = atual
                self._esquecer(caminho)
                self.mudou.emit(caminho)
            else:
                self._candidatos[caminho] = atual

    def _esquecer(self, caminho: str) -> None:
        self._animados.pop(caminho, None)
        filme = self._filmes.pop(caminho, None)
        if filme is not None:
            filme.stop()
            filme.deleteLater()
        self._eps.pop(caminho, None)
        self._pdfs.pop(caminho, None)
        self._buffers.pop(caminho, None)
        self._svgs.pop(caminho, None)
        self._originais.pop(caminho, None)
        for chave in [k for k in self._cache if k[0] == caminho]:
            del self._cache[chave]

    def recarregar(self, caminho: str) -> None:
        self._vistos[caminho] = _assinatura(caminho)
        self._esquecer(caminho)
        self.mudou.emit(caminho)

    # --------------------------------------------------------------- EPS
    def pdf_de_eps(self, caminho: str) -> Path | None:
        """PDF (cached) converted from the `.eps`; converts it the first time (and when the file changes).
        None if the conversion failed (the reason is in `erro_eps`)."""
        sig = _assinatura(caminho)
        if sig is None:
            return None
        ent = self._eps.get(caminho)
        if ent and ent[0] == sig:
            return ent[1]
        pasta = pasta_dados() / "cache" / "eps"
        pasta.mkdir(parents=True, exist_ok=True)
        chave = hashlib.sha1(f"{os.path.normcase(os.path.abspath(caminho))}|{sig}".encode("utf-8")).hexdigest()[:16]
        destino = pasta / f"{chave}.pdf"
        erro = ""
        if not destino.exists():
            prog = _programa_epstopdf()
            if prog is None:
                erro = tr("o epstopdf não foi encontrado (instale o MiKTeX)")
            else:
                try:
                    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
                    r = subprocess.run([prog, caminho, f"--outfile={destino}"], capture_output=True, text=True,
                                       timeout=90, creationflags=flags)
                    if r.returncode != 0 or not destino.exists():
                        linhas = [x.strip() for x in ((r.stderr or "") + "\n" + (r.stdout or "")).splitlines() if x.strip()]
                        erro = next((x for x in linhas if "rror" in x), linhas[0] if linhas else tr("falha na conversão"))[:160]
                        destino.unlink(missing_ok=True)
                except (OSError, subprocess.TimeoutExpired) as e:
                    erro = str(e)[:160]
        pdf = destino if not erro and destino.exists() else None
        self._eps[caminho] = (sig, pdf, erro)
        return pdf

    def erro_eps(self, caminho: str) -> str:
        ent = self._eps.get(caminho)
        return ent[2] if ent else ""

    def _leitura(self, caminho: str) -> tuple[str, str | None]:
        """(file the service actually reads, kind): an EPS is read through the converted PDF; kind None = failed."""
        tipo = tipo_do_arquivo(caminho)
        if tipo == "eps":
            pdf = self.pdf_de_eps(caminho)
            return (str(pdf), "pdf") if pdf is not None else (caminho, None)
        return caminho, tipo

    # --------------------------------------------------------------- consulta
    def existe(self, caminho: str) -> bool:
        return bool(caminho) and os.path.isfile(caminho)

    def _pdf(self, caminho: str) -> QPdfDocument | None:
        doc = self._pdfs.get(caminho)
        if doc is None:
            # The PDF is read into memory and the file is released: if QPdfDocument kept it
            # open, Windows would not let the user replace/delete the file (e.g. when
            # regenerating a figure) while the program was open.
            try:
                dados = Path(caminho).read_bytes()
            except OSError:
                return None
            buf = QBuffer(self)
            buf.setData(QByteArray(dados))
            buf.open(QIODevice.ReadOnly)
            doc = QPdfDocument(self)
            doc.load(buf)                       # (the buffer version does not return the error: check the status)
            if doc.status() != QPdfDocument.Status.Ready:
                return None
            self._pdfs[caminho] = doc
            self._buffers[caminho] = buf          # must stay alive while the document exists
        return doc

    def n_paginas(self, caminho: str) -> int:
        if tipo_do_arquivo(caminho) != "pdf" or not self.existe(caminho):
            return 1
        doc = self._pdf(caminho)
        return doc.pageCount() if doc else 1

    def tamanho_natural(self, caminho: str, pagina: int = 1) -> QSizeF | None:
        """"Real" size in pt (1/72 in.). None if it cannot be read."""
        if not self.existe(caminho):
            return None
        caminho, tipo = self._leitura(caminho)
        if tipo == "pdf":
            doc = self._pdf(caminho)
            if doc is None or not (1 <= pagina <= doc.pageCount()):
                return None
            return doc.pagePointSize(pagina - 1)
        if tipo == "svg":
            r = self._svg(caminho)
            return tamanho_svg(r) if r and r.isValid() else None
        img = self._original(caminho)
        # 96 dpi, the usual size for images without a defined resolution
        return QSizeF(img.width() * 0.75, img.height() * 0.75) if img and not img.isNull() else None

    def imagem_pagina(self, caminho: str, pagina: int, largura_px: int) -> QImage | None:
        """Renders a PDF page at the requested width (used in the dialog thumbnails)."""
        doc = self._pdf(caminho)
        if doc is None or not (1 <= pagina <= doc.pageCount()):
            return None
        s = doc.pagePointSize(pagina - 1)
        alt = max(1, int(round(largura_px * s.height() / max(s.width(), 1e-6))))
        return doc.render(pagina - 1, QSize(largura_px, alt))

    def _svg(self, caminho: str) -> QSvgRenderer | None:
        r = self._svgs.get(caminho)
        if r is None:
            r = QSvgRenderer(caminho)
            self._svgs[caminho] = r
        return r

    def _original(self, caminho: str) -> QImage | None:
        img = self._originais.get(caminho)
        if img is None:
            img = QImage(caminho)
            self._originais[caminho] = img
        return img

    def _guardar(self, chave: tuple, img: QImage) -> QImage:
        self._cache[chave] = img
        while len(self._cache) > LIMITE_CACHE:
            self._cache.popitem(last=False)
        return img

    def _raster(self, caminho: str, pagina: int, tipo: str, largura_px: int, w: float, h: float) -> QImage | None:
        chave = (caminho, pagina, largura_px)
        if chave in self._cache:
            self._cache.move_to_end(chave)
            return self._cache[chave]
        alt = max(1, int(round(largura_px * h / max(w, 1e-6))))
        if tipo == "pdf":
            doc = self._pdf(caminho)
            if doc is None or not (1 <= pagina <= doc.pageCount()):
                return None
            return self._guardar(chave, doc.render(pagina - 1, QSize(largura_px, alt)))
        img = self._original(caminho)
        if img is None or img.isNull():
            return None
        if img.width() <= largura_px * 1.25:   # already the right size (or smaller): used directly
            return self._guardar(chave, img)
        return self._guardar(chave, img.scaledToWidth(largura_px, Qt.SmoothTransformation))

    # ------------------------------------------------------------- animation
    def eh_animado(self, caminho: str) -> bool:
        """GIF/WebP with more than one frame?"""
        if Path(caminho).suffix.lower() not in EXT_ANIMAVEL:
            return False
        r = self._animados.get(caminho)
        if r is None:
            leitor = QImageReader(caminho)
            r = bool(leitor.supportsAnimation()) and leitor.imageCount() != 1
            if r and leitor.imageCount() == 0:          # (some formats cannot count without reading everything)
                filme = QMovie(caminho)
                r = filme.frameCount() != 1
            self._animados[caminho] = r
        return r

    @contextmanager
    def quadros_parados(self):
        """Inside the `with`, animated GIFs are drawn at the 1st frame (thumbnails, still images)."""
        self._parados += 1
        try:
            yield
        finally:
            self._parados -= 1

    def _filme(self, caminho: str) -> QMovie:
        filme = self._filmes.get(caminho)
        if filme is None:
            filme = QMovie(caminho, parent=self)
            filme.setCacheMode(QMovie.CacheNone)
            filme.frameChanged.connect(lambda _n, c=caminho: self.quadro.emit(c))
            self._filmes[caminho] = filme
        if filme.state() != QMovie.Running:
            filme.start()
        return filme

    def _parar_esquecidos(self) -> None:
        agora = time.monotonic()
        for caminho, filme in self._filmes.items():
            if filme.state() == QMovie.Running and agora - self._ultimo_uso.get(caminho, 0.0) > PARAR_ANIMACAO_S:
                filme.setPaused(True)

    def tocando(self, caminho: str) -> bool:
        filme = self._filmes.get(caminho)
        return filme is not None and filme.state() == QMovie.Running

    # ----------------------------------------------------------------- desenho
    def estado(self, o: Objeto) -> str:
        """"ok", "faltando" (file does not exist), "invalido" (invalid format/page) or "vazio" (empty)."""
        caminho = o.props.get("arquivo", "")
        if not caminho:
            return "vazio"
        if not self.existe(caminho):
            return "faltando"
        if tipo_do_arquivo(caminho) is None or self.tamanho_natural(caminho, int(o.props.get("pagina", 1))) is None:
            return "invalido"
        return "ok"

    def desenhar(self, p: QPainter, o: Objeto, inteira: bool = False) -> None:
        """Draws the image in the object's rectangle (0, 0, w, h). With a crop, only the remaining part shows;
        `inteira=True` draws the whole image (also the cropped part, which falls outside the rectangle): it is the "ghost" of the crop mode."""
        caminho = o.props.get("arquivo", "")
        self.vigiar(caminho)
        estado = self.estado(o)
        if estado != "ok":
            self._pintar_aviso(p, o, estado)
            return
        original = caminho
        caminho, tipo = self._leitura(caminho)
        pagina = int(o.props.get("pagina", 1))
        alvo = QRectF(*retangulo_completo(o))              # the whole image (without crop: it is the object's own rectangle)
        recortada = alvo != QRectF(0, 0, o.w, o.h)
        if tipo == "svg":
            p.save()
            if recortada and not inteira:
                p.setClipRect(QRectF(0, 0, o.w, o.h))
            self._svg(caminho).render(p, alvo)
            p.restore()
            return
        if tipo == "raster" and not self._parados and self.eh_animado(caminho):     # animated GIF: the current frame
            self._ultimo_uso[caminho] = time.monotonic()
            filme = self._filme(caminho)
            if filme.state() == QMovie.Paused:
                filme.setPaused(False)
            img = filme.currentImage()
            if not img.isNull():
                p.save()
                p.setRenderHint(QPainter.SmoothPixmapTransform)
                if recortada and not inteira:
                    p.setClipRect(QRectF(0, 0, o.w, o.h))
                p.drawImage(alvo, img)
                p.restore()
                return
        # resolution proportional to the current zoom (screen pixels the whole image takes)
        t = p.transform()
        escala = math.hypot(t.m11(), t.m12())
        largura_px = _balde(alvo.width() * escala * 1.0)
        nat = self.tamanho_natural(original, pagina)
        img = self._raster(caminho, pagina, tipo, largura_px, nat.width(), nat.height())
        if img is None:
            self._pintar_aviso(p, o, "invalido")
            return
        p.save()
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        if recortada and not inteira:
            p.setClipRect(QRectF(0, 0, o.w, o.h))
        p.drawImage(alvo, img)
        p.restore()

    def _pintar_aviso(self, p: QPainter, o: Objeto, estado: str) -> None:
        p.save()
        alvo = QRectF(0, 0, o.w, o.h)
        p.setBrush(QColor(240, 240, 240))
        pen = QPen(QColor("#d93025"), 1.5, Qt.DashLine)
        pen.setCosmetic(True)
        p.setPen(pen)
        p.drawRect(alvo)
        p.drawLine(alvo.topLeft(), alvo.bottomRight())
        p.drawLine(alvo.topRight(), alvo.bottomLeft())
        arq = o.props.get("arquivo", "")
        nome = Path(arq).name
        msg = {"vazio": tr("Imagem sem arquivo"), "faltando": tr("Arquivo não encontrado:\n{nome}", nome=nome),
               "invalido": tr("Não foi possível abrir:\n{nome}", nome=nome)}[estado]
        if estado == "invalido" and tipo_do_arquivo(arq) == "eps" and self.erro_eps(arq):
            msg += f"\n({self.erro_eps(arq)})"
        f = QFont("Arial")
        f.setPixelSize(max(10, int(min(o.w, o.h) / 9)))
        p.setFont(f)
        p.setPen(QColor("#d93025"))
        p.fillRect(alvo.adjusted(o.w * 0.1, o.h * 0.3, -o.w * 0.1, -o.h * 0.3), QColor(255, 255, 255, 230))
        p.drawText(alvo, int(Qt.AlignCenter | Qt.TextWordWrap), msg)
        p.restore()


_instancia: ServicoImagens | None = None


def instancia() -> ServicoImagens:
    global _instancia
    if _instancia is None:
        _instancia = ServicoImagens()
    return _instancia
