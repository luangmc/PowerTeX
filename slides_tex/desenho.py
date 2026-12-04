"""Drawing of the objects with QPainter.

Used by the canvas, the thumbnails and the presentation mode,
so all of them show exactly the same thing.
"""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QPolygonF

from . import editor_texto, servico_imagens, servico_texto
from . import geometria as G
from . import animacoes, elementos_auto, tabela
from . import texto_rico as T
from .modelo import (MARGEM_TEXTO_FORMA, Apresentacao, Objeto, Slide, degrade_de, deslocamento_sombra_local, espessura_do_contorno,
                     largura_do_texto, mascara_de, opacidade_de, sombra_de, valin_de,
                     y_do_texto)


def pintar_conteudo(p: QPainter, o: Objeto, sem_texto: bool = False, celula_oculta: int | None = None) -> None:
    """Draws the object in local coordinates: (0,0) to (w,h).

    `sem_texto` hides the text of a shape (used while it is being edited).
    """
    op = opacidade_de(o)
    if op < 1.0:
        p.save()
        p.setOpacity(p.opacity() * op)
        _pintar_conteudo(p, o, sem_texto, celula_oculta)
        p.restore()
    else:
        _pintar_conteudo(p, o, sem_texto, celula_oculta)


def espelhar_pintor(p: QPainter, o: Objeto) -> None:
    """Mirrors the painter inside the object box (flags `espelhar_h`/`espelhar_v` of shapes and images)."""
    if o.props.get("espelhar_h"):
        p.translate(o.w, 0)
        p.scale(-1, 1)
    if o.props.get("espelhar_v"):
        p.translate(0, o.h)
        p.scale(1, -1)


def _pintar_conteudo(p: QPainter, o: Objeto, sem_texto: bool, celula_oculta: int | None) -> None:
    _pintar_sombra(p, o)
    if o.tipo == "forma":
        p.save()
        espelhar_pintor(p, o)               # the shape is mirrored, its text is not
        _pintar_forma(p, o)
        p.restore()
        if not sem_texto:
            _pintar_texto(p, o, MARGEM_TEXTO_FORMA)
    elif o.tipo == "caminho":
        _pintar_caminho(p, o)
    elif o.tipo == "texto":
        _pintar_texto(p, o)
    elif o.tipo == "imagem":
        mascara = mascara_de(o)
        if mascara is None:
            p.save()
            espelhar_pintor(p, o)
            servico_imagens.instancia().desenhar(p, o)
            p.restore()
        else:
            _pintar_imagem_com_mascara(p, o, mascara)
    elif o.tipo == "tabela":
        _pintar_tabela(p, o, celula_oculta)


def _pintar_tabela(p: QPainter, o: Objeto, celula_oculta: int | None = None) -> None:
    """Background, cell texts and grid. `celula_oculta`: index of the cell whose text is not drawn
    (while it is being edited)."""
    pr = o.props
    hs = servico_texto.alturas_da_tabela(o)
    p.setPen(Qt.NoPen)
    for cor, (x, y, w, h) in tabela.faixas(o, hs):
        p.fillRect(QRectF(x, y, w, h), QColor(cor))
    for r in range(tabela.n_linhas(o)):
        for c in range(tabela.n_colunas(o)):
            if tabela.indice(o, r, c) == celula_oculta or tabela.coberta(o, r, c):
                continue
            cel = tabela.celula_obj(o, r, c)
            if T.esta_vazio(cel.props["paragrafos"]):
                continue
            x, y, _w, h_cel = tabela.retangulo(o, hs, r, c)
            cel.h = max(1.0, h_cel - 2 * tabela.margem(o))          # text area (for the vertical alignment)
            p.save()
            p.translate(x + tabela.margem(o), y + tabela.margem(o))
            _pintar_texto(p, cel)
            p.restore()
    esp = espessura_do_contorno(pr)
    if esp > 0:
        pen = QPen(QColor(pr.get("contorno", "#444444")), esp)
        pen.setJoinStyle(Qt.MiterJoin)
        pen.setCapStyle(Qt.FlatCap)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        for x1, y1, x2, y2 in tabela.grade(o, hs):
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))


def aplicar_estilo(p: QPainter, pr: dict) -> None:
    """Sets the QPainter pen and brush according to fill/outline/dash style."""
    esp = espessura_do_contorno(pr)
    if esp > 0:
        pen = QPen(QColor(pr.get("contorno", "#000000")), esp)
        pen.setJoinStyle(Qt.MiterJoin)
        pen.setCapStyle(Qt.FlatCap)
        padrao = G.padrao_tracejado(pr.get("tracejado", "continuo"), esp)
        if padrao:                      # Qt measures the dashes in multiples of the thickness
            pen.setDashPattern([padrao[0] / esp, padrao[1] / esp])
        p.setPen(pen)
    else:
        p.setPen(Qt.NoPen)
    fill = pr.get("preenchimento", "")
    p.setBrush(QColor(fill) if fill else Qt.NoBrush)


def caminho_da_forma(o: Objeto) -> tuple[QPainterPath, bool]:
    """(path of the shape in local coordinates, open?) — open = braces/brackets (outline only)."""
    pr = o.props
    r = QRectF(0, 0, o.w, o.h)
    forma = pr.get("forma", "retangulo")
    path = QPainterPath()
    tracos = G.tracos_da_forma_aberta(forma, o.w, o.h, espessura_do_contorno(pr))
    if tracos is not None:
        for traco in tracos:
            path.addPath(caminho_de_tracos(traco))
        return path, True
    curva = G.trajeto_da_forma_curva(forma, o.w, o.h)
    poligono = G.poligono_da_forma(forma, o.w, o.h)
    if curva is not None:
        path = caminho_de_tracos(curva)
        path.closeSubpath()
    elif poligono:
        path.addPolygon(QPolygonF([QPointF(x, y) for x, y in poligono]))
        path.closeSubpath()
    elif forma == "elipse":
        path.addEllipse(r)
    elif forma == "retarredondado":
        raio = min(float(pr.get("raio", 18)), o.w / 2, o.h / 2)
        path.addRoundedRect(r, raio, raio)
    else:
        path.addRect(r)
    return path, False


def _pintar_forma(p: QPainter, o: Objeto) -> None:
    aplicar_estilo(p, o.props)
    path, aberta = caminho_da_forma(o)
    if aberta:
        p.setBrush(Qt.NoBrush)
    elif (dg := degrade_de(o)) is not None:
        c1, c2, direcao = dg
        grad = QLinearGradient(QPointF(0, 0), QPointF(o.w, 0) if direcao == "h" else QPointF(0, o.h))
        grad.setColorAt(0.0, QColor(c1))
        grad.setColorAt(1.0, QColor(c2))
        p.setBrush(QBrush(grad))
    p.drawPath(path)


def _pintar_imagem_com_mascara(p: QPainter, o: Objeto, mascara: Objeto) -> None:
    """Image cut in the outline of a shape, with smooth edges: drawn on a layer and then cut with the antialiased
    outline (a QPainter clip would have jagged edges)."""
    t = p.transform()
    escala = max(1.0, min(8.0, abs(t.determinant()) ** 0.5 * (p.device().devicePixelRatioF()
                                                              if hasattr(p.device(), "devicePixelRatioF") else 1.0)))
    lw, lh = max(1, math.ceil(o.w * escala)), max(1, math.ceil(o.h * escala))
    camada = QImage(lw, lh, QImage.Format_ARGB32_Premultiplied)
    camada.fill(Qt.transparent)
    q = QPainter(camada)
    q.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
    q.scale(lw / o.w, lh / o.h)
    q.save()
    espelhar_pintor(q, o)
    servico_imagens.instancia().desenhar(q, o)
    q.restore()
    molde = QImage(lw, lh, QImage.Format_ARGB32_Premultiplied)       # the outline, opaque inside, transparent outside
    molde.fill(Qt.transparent)
    m = QPainter(molde)
    m.setRenderHint(QPainter.Antialiasing)
    m.scale(lw / o.w, lh / o.h)
    m.fillPath(caminho_da_forma(mascara)[0], QColor("black"))
    m.end()
    q.resetTransform()
    q.setCompositionMode(QPainter.CompositionMode_DestinationIn)     # keeps the image only where the outline is
    q.drawImage(0, 0, molde)
    q.end()
    p.drawImage(QRectF(0, 0, o.w, o.h), camada)


def _pintar_sombra(p: QPainter, o: Objeto) -> None:
    """Shadow: the same outline of the object, in the shadow color, moved to the bottom right of the page."""
    s = sombra_de(o)
    if s is None:
        return
    p.save()
    p.translate(*deslocamento_sombra_local(o, s["dist"]))
    p.setOpacity(p.opacity() * s["opacidade"])
    espelhar_pintor(p, o)
    cor = QColor(s["cor"])
    if o.tipo == "imagem":
        p.setPen(Qt.NoPen)
        p.setBrush(cor)
        mascara = mascara_de(o)
        p.drawPath(caminho_da_forma(mascara)[0]) if mascara is not None else p.drawRect(QRectF(0, 0, o.w, o.h))
    else:
        path, aberta = caminho_da_forma(o)
        esp = espessura_do_contorno(o.props)
        if esp > 0:
            pen = QPen(cor, esp)
            pen.setJoinStyle(Qt.MiterJoin)
            pen.setCapStyle(Qt.FlatCap)
            p.setPen(pen)
        else:
            p.setPen(Qt.NoPen)
        p.setBrush(cor if (o.props.get("preenchimento") and not aberta) else Qt.NoBrush)
        p.drawPath(path)
    p.restore()


def caminho_de_tracos(traco: list) -> QPainterPath:
    """QPainterPath of a stroke from geometria.tracos_da_forma_aberta."""
    path = QPainterPath()
    for cmd in traco:
        if cmd[0] == "M":
            path.moveTo(QPointF(*cmd[1]))
        elif cmd[0] == "L":
            path.lineTo(QPointF(*cmd[1]))
        else:
            path.cubicTo(QPointF(*cmd[1]), QPointF(*cmd[2]), QPointF(*cmd[3]))
    return path


def caminho_qt(pts: list, fechado: bool, curva: bool) -> QPainterPath:
    """QPainterPath of a polyline or of a smooth curve passing through the points."""
    path = QPainterPath()
    if len(pts) < 2:
        return path
    if curva:
        segs = G.segmentos_bezier(pts, fechado)
        path.moveTo(QPointF(*segs[0][0]))
        for _, c1, c2, p1 in segs:
            path.cubicTo(QPointF(*c1), QPointF(*c2), QPointF(*p1))
    else:
        path.moveTo(QPointF(*pts[0]))
        for q in pts[1:]:
            path.lineTo(QPointF(*q))
    if fechado:
        path.closeSubpath()
    return path


def pontos_do_caminho(o: Objeto) -> list:
    return G.pontos_locais(o.props["pontos"], o.w, o.h)


def _pintar_caminho(p: QPainter, o: Objeto) -> None:
    pr = o.props
    pts = pontos_do_caminho(o)
    if len(pts) < 2:
        return
    esp = espessura_do_contorno(pr)
    fechado, curva = bool(pr.get("fechado")), bool(pr.get("curva"))
    if fechado:
        aplicar_estilo(p, pr)
        p.drawPath(caminho_qt(pts, True, curva))
        return
    if esp <= 0:
        return
    ini, fim = pr.get("seta_ini", "nenhuma"), pr.get("seta_fim", "nenhuma")
    novos, d_ini, d_fim = G.caminho_com_recuo(pts, False, curva, ini, fim, esp)
    aplicar_estilo(p, {**pr, "preenchimento": ""})
    p.drawPath(caminho_qt(novos, False, curva))
    cor = QColor(pr.get("contorno", "#000000"))
    for ponta, extremo, d in ((ini, pts[0], d_ini), (fim, pts[-1], d_fim)):
        desc = G.desenho_da_ponta(ponta, extremo, d, esp)
        if desc is None:
            continue
        if desc[0] == "preenchido":
            p.setPen(Qt.NoPen)
            p.setBrush(cor)
            p.drawPolygon(QPolygonF([QPointF(*q) for q in desc[1]]))
        elif desc[0] == "circulo":
            p.setPen(Qt.NoPen)
            p.setBrush(cor)
            p.drawEllipse(QPointF(*desc[1]), desc[2], desc[2])
        else:                                   # open: V with the same thickness, always solid
            pen = QPen(cor, esp)
            pen.setJoinStyle(Qt.MiterJoin)
            pen.setCapStyle(Qt.FlatCap)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawPolyline(QPolygonF([QPointF(*q) for q in desc[1]]))


def _pintar_texto(p: QPainter, o: Objeto, margem: float = 0.0) -> None:
    """Text of a text box (margin 0, aligned to the top) or of a shape
    (with `margem` on the sides and vertically centered)."""
    if T.esta_vazio(o.props["paragrafos"]):
        return
    servico = servico_texto.instancia()
    info = servico.exato(o)          # only what matches the CURRENT state (never an old image)
    if info is not None:
        # the SVG is in bp, the same unit as the slide: 1 unit = 1 unit
        info.renderer().render(p, QRectF(margem, y_do_texto(o, info.h), info.w, info.h))
        return
    erro = servico.erro(o)
    pr = o.props
    if erro:   # LaTeX error: shows the raw text in red so the user notices
        fonte = QFont(pr.get("fonte", T.FONTE_PADRAO))
        fonte.setPixelSize(max(1, int(round(float(pr.get("tamanho", T.TAMANHO_PADRAO))))))
        p.save()
        p.setOpacity(0.9)
        p.setFont(fonte)
        p.setPen(QColor("#d93025"))
        centralizar = o.tipo == "forma"
        v = valin_de(o)
        area = QRectF(margem, 0, largura_do_texto(o), o.h if (centralizar or v != "t") else max(o.h, 1000))
        alinh = (Qt.AlignHCenter if centralizar else Qt.AlignLeft) | {"t": Qt.AlignTop, "m": Qt.AlignVCenter, "b": Qt.AlignBottom}[v]
        p.drawText(area, int(alinh | Qt.TextWordWrap), T.texto_plano(pr["paragrafos"]))
        p.restore()
        return
    # LaTeX still compiling: formatted PREVIEW of the current state (Qt draws it right away).
    # Equations show as code until LaTeX finishes.
    doc = editor_texto.documento_previa(pr, largura_do_texto(o), servico.escala(o))
    y = y_do_texto(o, doc.size().height())
    p.save()
    p.translate(margem, y)
    doc.drawContents(p)
    editor_texto.pintar_marcadores(p, doc, pr, servico.escala(o))
    p.restore()


def pintar_objeto(p: QPainter, o: Objeto, aspecto: "animacoes.Aspecto | None" = None) -> None:
    """Draws the object in slide coordinates (with position and rotation). `aspecto` = how it looks at a moment
    of an animation (transparency, offset, zoom)."""
    p.save()
    p.translate(o.x + o.w / 2, o.y + o.h / 2)
    if aspecto is not None and not aspecto.neutro:
        p.translate(aspecto.dx, aspecto.dy)
        p.scale(aspecto.escala, aspecto.escala)
        p.setOpacity(p.opacity() * aspecto.opacidade)
    p.rotate(o.rotacao)
    p.translate(-o.w / 2, -o.h / 2)
    pintar_conteudo(p, o)
    p.restore()


def pintar_slide(p: QPainter, slide: Slide, aspectos: dict | None = None) -> None:
    """`aspectos`: object id -> Aspecto (None = invisible); objects not in the dictionary are drawn normally."""
    for o in slide.objetos:
        if aspectos is not None and o.id in aspectos:
            if aspectos[o.id] is not None:
                pintar_objeto(p, o, aspectos[o.id])
        else:
            pintar_objeto(p, o)


def pintar_pagina(p: QPainter, apres: Apresentacao, slide: Slide, aspectos: dict | None = None) -> None:
    """The slide as it appears: background (of the slide or the theme), master slide elements
    (behind) and the slide objects. Used in the thumbnails and in the presentation.
    `aspectos` (animations): see `pintar_slide`; an object's caption follows the object."""
    p.fillRect(QRectF(0, 0, apres.largura, apres.altura), QColor(apres.fundo_de(slide)))
    fundo = apres.mestre_de(slide)
    if fundo is not None:
        pintar_slide(p, fundo)
    pintar_slide(p, slide, aspectos)
    for o in elementos_auto.objetos_automaticos(apres, slide):      # slide number, captions...
        dono = animacoes.dono_de(o.id)
        if aspectos is not None and dono in aspectos:
            if aspectos[dono] is not None:
                pintar_objeto(p, o, aspectos[dono])
        else:
            pintar_objeto(p, o)


def renderizar_slide(slide: Slide, apres: Apresentacao, largura_px: int) -> QPixmap:
    """Image of the whole slide (thumbnails)."""
    altura_px = int(round(largura_px * apres.altura / apres.largura))
    pm = QPixmap(largura_px, altura_px)
    pm.fill(Qt.white)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.TextAntialiasing)
    p.scale(largura_px / apres.largura, altura_px / apres.altura)
    p.setClipRect(QRectF(0, 0, apres.largura, apres.altura))
    with servico_imagens.instancia().quadros_parados():        # (thumbnails: an animated GIF stays at the 1st frame)
        pintar_pagina(p, apres, slide)
    p.end()
    return pm
