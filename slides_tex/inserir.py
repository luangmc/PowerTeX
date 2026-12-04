"""Insert images and PDFs on the slide: with the button, by dragging or by pasting (Ctrl+V).

Project rule: the image is a **link to the original file** (like LaTeX's
\\includegraphics) — never a copy. If the file is rewritten, the slide
updates by itself. The only exception is pasting an image that does not come
from a file (e.g. a screenshot): it is saved in a folder of the program and the
link points to that file.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QMimeData, QPointF, QSize, Qt
from PySide6.QtGui import QIcon, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QListView, QListWidget,
                               QListWidgetItem, QVBoxLayout, QAbstractItemView)

from . import pasta_projeto as pasta_projeto_mod
from . import servico_imagens
from .config import pasta_dados
from .documento import Documento
from .modelo import Objeto, Slide
from .idioma import tr

FRACAO_MAX = 0.7        # the new image takes at most 70% of the slide
PASSO_CASCATA = 24.0    # offset between several images inserted together


def pasta_colados() -> Path:
    pasta = pasta_dados() / "colados"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


# ============================================================ pages dialog
class DialogoPaginasPdf(QDialog):
    """Shows the pages of a PDF and lets you choose which to insert."""

    def __init__(self, caminho: str, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Escolher páginas do PDF"))
        self.resize(720, 520)
        img = servico_imagens.instancia()
        n = img.n_paginas(caminho)
        self.lista = QListWidget()
        self.lista.setViewMode(QListView.IconMode)
        self.lista.setResizeMode(QListView.Adjust)
        self.lista.setMovement(QListView.Static)
        self.lista.setIconSize(QSize(170, 170))
        self.lista.setSpacing(8)
        self.lista.setSelectionMode(QAbstractItemView.ExtendedSelection)
        for i in range(1, n + 1):
            im = img.imagem_pagina(caminho, i, 340)
            pm = QPixmap(im.size() if im else QSize(10, 10))
            pm.fill(Qt.white)           # PDFs have a transparent background: shown over white
            if im:
                p = QPainter(pm)
                p.drawImage(0, 0, im)
                p.end()
            it = QListWidgetItem(QIcon(pm), tr("Página {i}", i=i))
            it.setData(Qt.UserRole, i)
            self.lista.addItem(it)
        self.lista.item(0).setSelected(True)
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        self.lista.itemDoubleClicked.connect(lambda _i: self.accept())
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel(tr("{nome} — {n} páginas.\nEscolha uma página. Com várias selecionadas (Ctrl/Shift), a "
                                "primeira vai neste slide e as outras em novos slides logo depois.",
                                nome=Path(caminho).name, n=n)))
        lay.addWidget(self.lista, 1)
        lay.addWidget(botoes)

    def paginas(self) -> list[int]:
        return sorted(it.data(Qt.UserRole) for it in self.lista.selectedItems())


def _perguntar_paginas(caminho: str, parent=None) -> list[int] | None:
    dlg = DialogoPaginasPdf(caminho, parent)
    if dlg.exec() and dlg.paginas():
        return dlg.paginas()
    return None


# ================================================================== insertion
def _objeto(doc: Documento, caminho: str, pagina: int, centro: QPointF) -> Objeto | None:
    nat = servico_imagens.instancia().tamanho_natural(caminho, pagina)
    if nat is None or nat.width() <= 0 or nat.height() <= 0:
        return None
    a = doc.apres
    k = min(1.0, FRACAO_MAX * a.largura / nat.width(), FRACAO_MAX * a.altura / nat.height())
    w, h = nat.width() * k, nat.height() * k
    return Objeto.novo("imagem", centro.x() - w / 2, centro.y() - h / 2, w, h,
                       arquivo=os.path.normpath(caminho), pagina=pagina)


def inserir_arquivos(doc: Documento, caminhos: list[str], centro: QPointF | None = None,
                     escolher_paginas: Callable[[str], list[int] | None] | None = None,
                     pasta_projeto: Path | None = None) -> tuple[list[Objeto], list[str]]:
    """Inserts files on the current slide. Returns (objects created, files ignored).

    `pasta_projeto`: files outside it are copied inside (the project is a folder).

    `escolher_paginas(caminho)` decides the pages of a PDF with several (None = cancelled).
    """
    a = doc.apres
    centro = centro or QPointF(a.largura / 2, a.altura / 2)
    imagens = servico_imagens.instancia()
    ignorados: list[str] = []

    # 1) decides everything (including questions to the user) before touching the document
    plano: list[tuple[str, list[int], QPointF]] = []
    for caminho in caminhos:
        if servico_imagens.tipo_do_arquivo(caminho) is None or not imagens.existe(caminho):
            ignorados.append(caminho)
            continue
        paginas = [1]
        if servico_imagens.tipo_do_arquivo(caminho) == "pdf" and imagens.n_paginas(caminho) > 1:
            paginas = (escolher_paginas or _perguntar_paginas)(caminho)
            if not paginas:
                continue                # cancelled
        if pasta_projeto is not None and not pasta_projeto_mod.esta_dentro(caminho, pasta_colados()):
            try:
                caminho = pasta_projeto_mod.trazer_para_pasta(caminho, pasta_projeto)
            except OSError:
                ignorados.append(caminho)
                continue
        n = len(plano)
        plano.append((caminho, paginas, centro + QPointF(n * PASSO_CASCATA, n * PASSO_CASCATA)))
    if not plano:
        return [], ignorados

    # 2) runs as a single undo step
    criados: list[Objeto] = []
    doc.undo_stack.beginMacro(tr("Inserir imagem"))
    for caminho, paginas, pos0 in plano:
        slide_destino: Slide = doc.slide_atual
        for k, pag in enumerate(paginas):
            if k > 0:                   # extra pages: a new slide for each
                doc.novo_slide()
                slide_destino = doc.slide_atual
            pos = pos0 if k == 0 else QPointF(a.largura / 2, a.altura / 2)
            obj = _objeto(doc, caminho, pag, pos)
            if obj is None:
                ignorados.append(caminho)
                break
            doc.adicionar_objetos(slide_destino, [obj], tr("Inserir imagem"))
            criados.append(obj)
    doc.undo_stack.endMacro()
    return criados, ignorados


def arquivos_de_mime(mime: QMimeData) -> list[str]:
    """Paths of (supported) files present in the clipboard / drag."""
    caminhos = []
    if mime.hasUrls():
        caminhos = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
    elif mime.hasText():
        t = mime.text().strip().strip('"')
        if os.path.isfile(t):
            caminhos = [t]
    return [c for c in caminhos if servico_imagens.tipo_do_arquivo(c)]


def salvar_imagem_colada(img: QImage) -> str:
    """Saves a pasted image (with no source file) and returns its path."""
    chave = hashlib.sha1(bytes(img.constBits())[:200000] + f"{img.width()}x{img.height()}".encode()).hexdigest()[:12]
    caminho = pasta_colados() / f"colado_{chave}.png"
    if not caminho.exists():
        img.save(str(caminho), "PNG")
    return str(caminho)


def colar(doc: Documento, mime: QMimeData,
          escolher_paginas: Callable[[str], list[int] | None] | None = None,
          pasta_projeto: Path | None = None) -> list[Objeto] | None:
    """Ctrl+V: inserts copied files, a path as text or an image. None = nothing to paste."""
    caminhos = arquivos_de_mime(mime)
    if not caminhos and mime.hasImage():
        img = mime.imageData()
        if isinstance(img, QImage) and not img.isNull():
            caminhos = [salvar_imagem_colada(img)]
        elif img is not None and hasattr(img, "toImage"):
            caminhos = [salvar_imagem_colada(img.toImage())]
    if not caminhos:
        return None
    criados, _ = inserir_arquivos(doc, caminhos, escolher_paginas=escolher_paginas, pasta_projeto=pasta_projeto)
    return criados
