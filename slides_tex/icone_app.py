"""Program icon and logo: "Subida + TeX" (slides growing exponentially, TeX on the biggest one), drawn from the SVGs
in `slides_tex/logo/` (made by the author).

At 32 px and below the letters can't be read, so the icon uses the same drawing without "TeX".
"""

from __future__ import annotations

import struct
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QRectF, Qt
from PySide6.QtGui import QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

TAMANHOS = (16, 24, 32, 48, 64, 128, 256)
PASTA_LOGO = Path(__file__).resolve().parent / "logo"
PEQUENO = 32          # up to this size (px) the icon has no "TeX"


def _desenhar_svg(nome: str, largura: int, altura: int | None = None) -> QPixmap:
    altura = altura or largura
    pm = QPixmap(largura, altura)
    pm.fill(Qt.transparent)
    r = QSvgRenderer(str(PASTA_LOGO / nome))
    p = QPainter(pm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    r.render(p, QRectF(0, 0, largura, altura))
    p.end()
    return pm


def pixmap(tamanho: int) -> QPixmap:
    """The program icon (blue rounded square) at `tamanho` × `tamanho` px."""
    return _desenhar_svg("powertex_icone_pequeno.svg" if tamanho <= PEQUENO else "powertex_icone.svg", tamanho)


def logo(tamanho: int, escuro: bool = False, razao_pixel: float = 1.0) -> QPixmap:
    """The logo without the square (for the start screen): blue on light backgrounds, white on dark ones."""
    lado = max(1, round(tamanho * razao_pixel))
    pm = _desenhar_svg("powertex_branco.svg" if escuro else "powertex.svg", lado)
    pm.setDevicePixelRatio(razao_pixel)
    return pm


def icone() -> QIcon:
    ic = QIcon()
    for t in TAMANHOS:
        ic.addPixmap(pixmap(t))
    return ic


def gravar_ico(caminho: str | Path, tamanhos: tuple[int, ...] = TAMANHOS) -> None:
    """Writes an .ico with several sizes (each one as PNG, a format accepted since Windows Vista)."""
    imagens = []
    for t in tamanhos:
        ba = QByteArray()
        buf = QBuffer(ba)
        buf.open(QIODevice.WriteOnly)
        pixmap(t).save(buf, "PNG")
        imagens.append((t, bytes(ba)))
    cabecalho = struct.pack("<HHH", 0, 1, len(imagens))
    deslocamento = 6 + 16 * len(imagens)
    entradas, dados = b"", b""
    for t, png in imagens:
        lado = 0 if t >= 256 else t                     # 0 means 256 in the ICO format
        entradas += struct.pack("<BBBBHHII", lado, lado, 0, 0, 1, 32, len(png), deslocamento + len(dados))
        dados += png
    Path(caminho).parent.mkdir(parents=True, exist_ok=True)
    Path(caminho).write_bytes(cabecalho + entradas + dados)
