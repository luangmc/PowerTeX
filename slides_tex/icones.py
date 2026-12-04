"""Toolbar icons, drawn in code (vector).

They stay sharp at any size and change color with the theme.
All of them are drawn on a 32 x 32 grid.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

_G = 32  # grid size


def _caneta(cor: QColor, largura: float = 2.2) -> QPen:
    pen = QPen(cor, largura)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    return pen


def _selecionar(p: QPainter, cor: QColor) -> None:
    p.setBrush(cor)
    p.drawPolygon(QPolygonF([QPointF(9, 5), QPointF(9, 24), QPointF(14, 19.5),
                             QPointF(17.5, 27), QPointF(21, 25.5), QPointF(17.5, 18.5),
                             QPointF(24, 18.5)]))


def _texto(p: QPainter, cor: QColor) -> None:
    p.drawLine(QPointF(8, 9), QPointF(24, 9))
    p.drawLine(QPointF(16, 9), QPointF(16, 24))
    p.drawLine(QPointF(12.5, 24), QPointF(19.5, 24))
    p.drawLine(QPointF(8, 9), QPointF(8, 12))
    p.drawLine(QPointF(24, 9), QPointF(24, 12))


def _retangulo(p: QPainter, cor: QColor) -> None:
    p.drawRect(QRectF(6, 9, 20, 14))


def _imagem(p: QPainter, cor: QColor) -> None:
    p.drawRoundedRect(QRectF(5.5, 7.5, 21, 17), 2, 2)
    p.drawEllipse(QRectF(10, 11, 4, 4))
    path = QPainterPath(QPointF(6.5, 22.5))
    path.lineTo(13, 17)
    path.lineTo(17, 20.5)
    path.lineTo(21, 16)
    path.lineTo(25.5, 21.5)
    p.drawPath(path)


def _ponta(p: QPainter, cor: QColor, ponto: QPointF, dx: float, dy: float) -> None:
    """Small filled arrow head at `ponto`, pointing in direction (dx, dy)."""
    n = (-dy, dx)
    base = QPointF(ponto.x() - dx * 6, ponto.y() - dy * 6)
    p.save()
    p.setBrush(cor)
    p.drawPolygon(QPolygonF([ponto, QPointF(base.x() + n[0] * 3.5, base.y() + n[1] * 3.5),
                             QPointF(base.x() - n[0] * 3.5, base.y() - n[1] * 3.5)]))
    p.restore()


def _linha(p: QPainter, cor: QColor) -> None:
    p.drawLine(QPointF(7, 24.5), QPointF(25, 7.5))


def _seta(p: QPainter, cor: QColor) -> None:
    p.drawLine(QPointF(7, 24.5), QPointF(21, 11.3))
    _ponta(p, cor, QPointF(25.5, 7), 0.69, -0.72)


def _seta_dupla(p: QPainter, cor: QColor) -> None:
    p.drawLine(QPointF(11, 20.7), QPointF(21, 11.3))
    _ponta(p, cor, QPointF(25.5, 7), 0.69, -0.72)
    _ponta(p, cor, QPointF(6.5, 25), -0.69, 0.72)


def _poligono(p: QPainter, cor: QColor) -> None:
    p.drawPolygon(QPolygonF([QPointF(8, 24), QPointF(5.5, 12), QPointF(15, 5.5),
                             QPointF(26.5, 11), QPointF(24, 24)]))


def _curva(p: QPainter, cor: QColor) -> None:
    path = QPainterPath(QPointF(5.5, 22))
    path.cubicTo(QPointF(8, 5), QPointF(15, 5), QPointF(16, 16))
    path.cubicTo(QPointF(17, 26), QPointF(24, 26), QPointF(26.5, 10))
    p.drawPath(path)


def _paleta(p: QPainter, cor: QColor) -> None:
    """Paint palette: outline with a hole and three drops."""
    path = QPainterPath(QPointF(16, 5.5))
    path.cubicTo(QPointF(24, 5.5), QPointF(27.5, 11), QPointF(27.5, 15.5))
    path.cubicTo(QPointF(27.5, 21), QPointF(22.5, 21), QPointF(21, 22.5))
    path.cubicTo(QPointF(19, 24.5), QPointF(20.5, 27), QPointF(16, 27))
    path.cubicTo(QPointF(8.5, 27), QPointF(4.5, 21.5), QPointF(4.5, 16))
    path.cubicTo(QPointF(4.5, 10), QPointF(9.5, 5.5), QPointF(16, 5.5))
    p.drawPath(path)
    p.save()
    p.setBrush(cor)
    for x, y in ((10.5, 15), (13.5, 10.5), (19.5, 11)):
        p.drawEllipse(QPointF(x, y), 1.4, 1.4)
    p.restore()


def _mestre(p: QPainter, cor: QColor) -> None:
    """Two stacked slides with a band on the back one (the "mold" of all of them)."""
    p.drawRoundedRect(QRectF(8.5, 6.5, 18, 13), 1.5, 1.5)
    p.save()
    p.setBrush(QColor(cor.red(), cor.green(), cor.blue(), 70))
    p.drawRoundedRect(QRectF(5.5, 11.5, 18, 13), 1.5, 1.5)
    p.restore()
    p.drawLine(QPointF(5.5, 15), QPointF(23.5, 15))


def _ajuda(p: QPainter, cor: QColor) -> None:
    """Question mark inside a circle."""
    p.drawEllipse(QRectF(5.5, 5.5, 21, 21))
    f = QFont("Arial")
    f.setPixelSize(15)
    f.setBold(True)
    p.setFont(f)
    p.setPen(cor)
    p.drawText(QRectF(5.5, 5.5, 21, 21), int(Qt.AlignCenter), "?")


def _apresentar(p: QPainter, cor: QColor) -> None:
    """Screen with a "play" triangle."""
    p.drawRoundedRect(QRectF(4.5, 7, 23, 16.5), 2, 2)
    p.save()
    p.setBrush(cor)
    p.drawPolygon(QPolygonF([QPointF(13.5, 11.5), QPointF(13.5, 19), QPointF(20.5, 15.25)]))
    p.restore()
    p.drawLine(QPointF(11, 26.5), QPointF(21, 26.5))


def _organizar(p: QPainter, cor: QColor) -> None:
    """Dois quadrados sobrepostos (camadas)."""
    p.drawRect(QRectF(5.5, 5.5, 14, 14))
    p.save()
    p.setBrush(QColor(cor.red(), cor.green(), cor.blue(), 60))
    p.drawRect(QRectF(12.5, 12.5, 14, 14))
    p.restore()


def _retarredondado(p: QPainter, cor: QColor) -> None:
    p.drawRoundedRect(QRectF(6, 9, 20, 14), 5, 5)


def _elipse(p: QPainter, cor: QColor) -> None:
    p.drawEllipse(QRectF(5.5, 8, 21, 16))


def _losango(p: QPainter, cor: QColor) -> None:
    p.drawPolygon(QPolygonF([QPointF(16, 5.5), QPointF(26.5, 16), QPointF(16, 26.5), QPointF(5.5, 16)]))


def _triangulo(p: QPainter, cor: QColor) -> None:
    p.drawPolygon(QPolygonF([QPointF(16, 6.5), QPointF(26.5, 25), QPointF(5.5, 25)]))


def _folha(p: QPainter) -> None:
    """Sheet with a folded corner (base of the New and PDF icons)."""
    path = QPainterPath(QPointF(9, 5.5))
    path.lineTo(18.5, 5.5)
    path.lineTo(24, 11)
    path.lineTo(24, 26.5)
    path.lineTo(9, 26.5)
    path.closeSubpath()
    p.drawPath(path)
    p.drawLine(QPointF(18.5, 5.5), QPointF(18.5, 11))
    p.drawLine(QPointF(18.5, 11), QPointF(24, 11))


def _novo(p: QPainter, cor: QColor) -> None:
    _folha(p)


def _pdf(p: QPainter, cor: QColor) -> None:
    _folha(p)
    f = QFont("Arial")
    f.setPixelSize(8)
    f.setBold(True)
    p.setFont(f)
    p.setPen(cor)
    p.drawText(QRectF(9, 14, 15, 11), int(Qt.AlignCenter), "PDF")


def _abrir(p: QPainter, cor: QColor) -> None:
    path = QPainterPath(QPointF(5.5, 24.5))
    path.lineTo(5.5, 8.5)
    path.lineTo(12, 8.5)
    path.lineTo(14.5, 11.5)
    path.lineTo(23.5, 11.5)
    path.lineTo(23.5, 14)
    p.drawPath(path)
    corpo = QPainterPath(QPointF(5.5, 24.5))
    corpo.lineTo(9, 14)
    corpo.lineTo(27, 14)
    corpo.lineTo(23.5, 24.5)
    corpo.closeSubpath()
    p.drawPath(corpo)


def _disquete(p: QPainter) -> None:
    p.drawRoundedRect(QRectF(6.5, 6.5, 19, 19), 2, 2)
    p.drawRect(QRectF(10.5, 6.5, 10, 6))
    p.drawRect(QRectF(10.5, 17.5, 11, 8))


def _salvar(p: QPainter, cor: QColor) -> None:
    _disquete(p)


def _salvar_como(p: QPainter, cor: QColor) -> None:
    _disquete(p)
    p.setBrush(cor)
    p.drawEllipse(QRectF(21, 21, 8, 8))
    p.setPen(QColor("white"))
    p.drawLine(QPointF(25, 22.8), QPointF(25, 27.2))
    p.drawLine(QPointF(22.8, 25), QPointF(27.2, 25))


def _seta_curva(p: QPainter, cor: QColor, espelhar: bool) -> None:
    if espelhar:
        p.translate(_G, 0)
        p.scale(-1, 1)
    path = QPainterPath(QPointF(8, 13))
    path.cubicTo(QPointF(22, 8), QPointF(27, 22), QPointF(15, 24))
    p.drawPath(path)
    p.drawLine(QPointF(8, 13), QPointF(13, 8))
    p.drawLine(QPointF(8, 13), QPointF(14, 17))


def _desfazer(p: QPainter, cor: QColor) -> None:
    _seta_curva(p, cor, False)


def _refazer(p: QPainter, cor: QColor) -> None:
    _seta_curva(p, cor, True)


def _novo_slide(p: QPainter, cor: QColor) -> None:
    p.drawRoundedRect(QRectF(4.5, 7, 23, 17), 2, 2)
    p.drawLine(QPointF(16, 11.5), QPointF(16, 19.5))
    p.drawLine(QPointF(12, 15.5), QPointF(20, 15.5))


def _excluir(p: QPainter, cor: QColor) -> None:
    p.drawLine(QPointF(8, 10), QPointF(24, 10))
    p.drawLine(QPointF(13, 10), QPointF(13, 7))
    p.drawLine(QPointF(13, 7), QPointF(19, 7))
    p.drawLine(QPointF(19, 7), QPointF(19, 10))
    path = QPainterPath(QPointF(10, 10))
    path.lineTo(11, 25)
    path.lineTo(21, 25)
    path.lineTo(22, 10)
    p.drawPath(path)
    p.drawLine(QPointF(14, 14), QPointF(14, 21))
    p.drawLine(QPointF(18, 14), QPointF(18, 21))


def _duplicar(p: QPainter, cor: QColor) -> None:
    p.drawRect(QRectF(11, 11, 14, 14))
    path = QPainterPath(QPointF(8, 20))
    path.lineTo(8, 7)
    path.lineTo(21, 7)
    p.drawPath(path)


def _tema(p: QPainter, cor: QColor) -> None:
    p.drawEllipse(QRectF(7, 7, 18, 18))
    p.setBrush(cor)
    meia = QPainterPath()
    meia.moveTo(16, 7)
    meia.arcTo(QRectF(7, 7, 18, 18), 90, -180)
    meia.closeSubpath()
    p.drawPath(meia)


def _letra(p: QPainter, cor: QColor, letra: str, negrito=False, italico=False, sublinhado=False) -> None:
    f = QFont("Georgia" if italico else "Arial")
    f.setPixelSize(24)
    f.setBold(negrito)
    f.setItalic(italico)
    p.setFont(f)
    p.setPen(cor)
    p.drawText(QRectF(0, -1, _G, _G), int(Qt.AlignCenter), letra)
    if sublinhado:
        p.setPen(_caneta(cor, 2.2))
        p.drawLine(QPointF(9, 27), QPointF(23, 27))


def _negrito(p: QPainter, cor: QColor) -> None:
    _letra(p, cor, "B", negrito=True)


def _italico(p: QPainter, cor: QColor) -> None:
    _letra(p, cor, "I", italico=True)


def _sublinhado(p: QPainter, cor: QColor) -> None:
    _letra(p, cor, "U", sublinhado=True)


def _linhas(p: QPainter, comprimentos: list[float], alinhamento: str) -> None:
    y = 8.0
    for i, c in enumerate(comprimentos):
        x0 = {"e": 6.0, "c": 16 - c / 2, "d": 26 - c, "j": 6.0}[alinhamento]
        p.drawLine(QPointF(x0, y + i * 5.5), QPointF(x0 + c, y + i * 5.5))


def _alin_e(p, cor): _linhas(p, [20, 13, 20, 9], "e")
def _alin_c(p, cor): _linhas(p, [20, 13, 20, 9], "c")
def _alin_d(p, cor): _linhas(p, [20, 13, 20, 9], "d")
def _alin_j(p, cor): _linhas(p, [20, 20, 20, 20], "j")


def _valin(p, cor, topo: float) -> None:
    """Vertical alignment: a box and two text lines at position `topo` inside it."""
    p.drawRect(QRectF(5, 5, 22, 22))
    p.drawLine(QPointF(10, topo), QPointF(22, topo))
    p.drawLine(QPointF(10, topo + 4), QPointF(18, topo + 4))


def _valin_t(p, cor): _valin(p, cor, 9.5)
def _valin_m(p, cor): _valin(p, cor, 14.0)
def _valin_b(p, cor): _valin(p, cor, 18.5)


def _layout(p, cor):
    p.drawRoundedRect(QRectF(4.5, 6.5, 23, 19), 2, 2)
    p.drawLine(QPointF(9, 12), QPointF(23, 12))
    p.drawLine(QPointF(9, 17), QPointF(18, 17))
    p.drawLine(QPointF(9, 21), QPointF(21, 21))


def _modelo(p, cor):
    p.drawRect(QRectF(5.5, 6.5, 21, 19))
    p.drawLine(QPointF(5.5, 12), QPointF(26.5, 12))
    p.drawLine(QPointF(12, 12), QPointF(12, 25.5))


def _numerar(p, cor):
    """Slide with a number in the corner."""
    p.drawRoundedRect(QRectF(4.5, 7.5, 23, 17), 2, 2)
    p.drawLine(QPointF(19, 21), QPointF(24, 21))
    p.drawLine(QPointF(21.5, 18), QPointF(21.5, 21))


def _tabela(p, cor):
    p.drawRect(QRectF(5, 8, 22, 16))
    p.drawLine(QPointF(5, 14), QPointF(27, 14))
    p.drawLine(QPointF(5, 19), QPointF(27, 19))
    p.drawLine(QPointF(12.5, 8), QPointF(12.5, 24))
    p.drawLine(QPointF(19.5, 8), QPointF(19.5, 24))


def _bloco(p, cor):
    """Ready-made block: title band (filled) and body (outline)."""
    p.drawRect(QRectF(5, 7, 22, 18))
    p.setBrush(cor)
    p.drawRect(QRectF(5, 7, 22, 6))


def _espacamento(p, cor):
    """Line spacing: three lines and a double-headed arrow."""
    for y in (8.0, 16.0, 24.0):
        p.drawLine(QPointF(14, y), QPointF(27, y))
    p.drawLine(QPointF(7, 8), QPointF(7, 24))
    p.drawLine(QPointF(7, 8), QPointF(4.5, 11))
    p.drawLine(QPointF(7, 8), QPointF(9.5, 11))
    p.drawLine(QPointF(7, 24), QPointF(4.5, 21))
    p.drawLine(QPointF(7, 24), QPointF(9.5, 21))


def _arquivos(p, cor):
    """Pasta aberta (painel Arquivos)."""
    pol = QPolygonF([QPointF(5, 24), QPointF(5, 9), QPointF(13, 9), QPointF(15.5, 12), QPointF(26, 12),
                     QPointF(26, 24)])
    p.drawPolygon(pol)
    p.drawLine(QPointF(5, 24), QPointF(8.5, 16))
    p.drawLine(QPointF(8.5, 16), QPointF(28, 16))
    p.drawLine(QPointF(28, 16), QPointF(26, 24))


def _lista_marcadores(p, cor):
    for i in range(3):
        y = 9.0 + i * 7.0
        p.setBrush(cor)
        p.drawEllipse(QPointF(7.5, y), 1.7, 1.7)
        p.setBrush(Qt.NoBrush)
        p.drawLine(QPointF(12, y), QPointF(26, y))


def _lista_numerada(p, cor):
    f = QFont("Arial")
    f.setPixelSize(7)
    f.setBold(True)
    p.setFont(f)
    for i in range(3):
        y = 9.0 + i * 7.0
        p.setPen(cor)
        p.drawText(QRectF(3, y - 4.5, 8, 9), int(Qt.AlignCenter), str(i + 1))
        p.setPen(_caneta(cor))
        p.drawLine(QPointF(12, y), QPointF(26, y))



def _animar(p, cor):
    """Moving dot (with a trail): animations."""
    p.setBrush(cor)
    p.drawEllipse(QPointF(21, 16), 5.5, 5.5)
    p.setBrush(Qt.NoBrush)
    for y, x0 in ((10.5, 7.0), (16.0, 4.0), (21.5, 7.0)):
        p.drawLine(QPointF(x0, y), QPointF(13.0, y))


_DESENHOS = {
    "selecionar": _selecionar, "texto": _texto, "retangulo": _retangulo, "imagem": _imagem,
    "retarredondado": _retarredondado, "elipse": _elipse, "losango": _losango,
    "organizar": _organizar, "ajuda": _ajuda, "apresentar": _apresentar, "paleta": _paleta, "mestre": _mestre, "triangulo": _triangulo, "linha": _linha, "seta": _seta, "seta_dupla": _seta_dupla,
    "poligono": _poligono, "curva": _curva,
    "novo": _novo, "abrir": _abrir, "salvar": _salvar, "salvar_como": _salvar_como, "pdf": _pdf,
    "desfazer": _desfazer, "refazer": _refazer, "novo_slide": _novo_slide,
    "excluir": _excluir, "duplicar": _duplicar, "tema": _tema,
    "negrito": _negrito, "italico": _italico, "sublinhado": _sublinhado,
    "alin_e": _alin_e, "alin_c": _alin_c, "alin_d": _alin_d, "alin_j": _alin_j,
    "layout": _layout, "modelo": _modelo, "numerar": _numerar, "tabela": _tabela, "bloco": _bloco, "valin_t": _valin_t, "valin_m": _valin_m, "valin_b": _valin_b, "espacamento": _espacamento, "arquivos": _arquivos, "lista_marcadores": _lista_marcadores, "lista_numerada": _lista_numerada,
    "animar": _animar,
}


def icone_cor_texto(cor: QColor, amostra: QColor, tamanho: int = 64) -> QIcon:
    """Letter "A" with a bar below in the current text color."""
    pm = QPixmap(tamanho, tamanho)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    p.scale(tamanho / _G, tamanho / _G)
    _letra(p, cor, "A", negrito=True)
    p.fillRect(QRectF(7, 25.5, 18, 4.5), amostra)
    p.end()
    return QIcon(pm)


def icone(nome: str, cor: QColor, tamanho: int = 64) -> QIcon:
    """Builds icon `nome` in the requested color (rendered at high resolution)."""
    pm = QPixmap(tamanho, tamanho)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    p.scale(tamanho / _G, tamanho / _G)
    p.setPen(_caneta(cor))
    p.setBrush(Qt.NoBrush)
    _DESENHOS[nome](p, cor)
    p.end()
    return QIcon(pm)


def _forma_aberta(forma: str):
    """Icon of a brace/bracket/parenthesis shape: the same strokes as the slide."""
    def desenhar(p: QPainter, cor: QColor) -> None:
        from . import geometria
        from .desenho import caminho_de_tracos
        par = forma in ("chaves", "colchetes", "parenteses")
        x, w = (6.0, 20.0) if par else (11.0, 10.0)
        p.setBrush(Qt.NoBrush)
        p.save()
        p.translate(x, 5.0)
        for traco in geometria.tracos_da_forma_aberta(forma, w, 22.0, 2.2):
            p.drawPath(caminho_de_tracos(traco))
        p.restore()
    return desenhar


for _f in ("chave_esq", "chave_dir", "chaves", "colchete_esq", "colchete_dir", "colchetes",
           "parentese_esq", "parentese_dir", "parenteses"):
    _DESENHOS[_f] = _forma_aberta(_f)


def _x_indice(p: QPainter, cor: QColor, cima: bool) -> None:
    """Superscript/subscript: big "x" and a small "2" above or below."""
    f = QFont("Arial")
    f.setPixelSize(20)
    p.setFont(f)
    p.setPen(cor)
    p.drawText(QRectF(3, 4, 18, 24), int(Qt.AlignCenter), "x")
    f.setPixelSize(12)
    f.setBold(True)
    p.setFont(f)
    p.drawText(QRectF(18, 2 if cima else 16, 11, 14), int(Qt.AlignCenter), "2")


_DESENHOS["sobrescrito"] = lambda p, cor: _x_indice(p, cor, True)
_DESENHOS["subscrito"] = lambda p, cor: _x_indice(p, cor, False)


def _forma_extra(forma: str):
    """Icon of one of the extra shapes: the same geometry as the slide, in a 20 x 18 box."""
    def desenhar(p: QPainter, cor: QColor) -> None:
        from . import geometria
        from .desenho import caminho_de_tracos
        w, h = (20.0, 20.0) if forma.startswith("estrela") or forma in ("cruz", "octogono", "hexagono", "pentagono") \
            else (22.0, 18.0)
        p.save()
        p.translate((32 - w) / 2, (32 - h) / 2)
        curva = geometria.trajeto_da_forma_curva(forma, w, h)
        if curva is not None:
            path = caminho_de_tracos(curva)
            path.closeSubpath()
            p.drawPath(path)
        else:
            p.drawPolygon(QPolygonF([QPointF(x, y) for x, y in geometria.poligono_da_forma(forma, w, h)]))
        p.restore()
    return desenhar


def _registrar_formas_extras() -> None:
    from .modelo import FORMAS_EXTRAS
    for f in FORMAS_EXTRAS:
        _DESENHOS[f] = _forma_extra(f)


_registrar_formas_extras()
