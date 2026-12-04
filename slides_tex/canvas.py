"""Editing canvas: scene (the slide objects) and view (zoom/scroll)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import (QBrush, QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPainterPathStroker, QPen,
                           QPolygonF, QTransform)
from PySide6.QtWidgets import (QGraphicsItem, QGraphicsLineItem, QGraphicsPathItem,
                               QGraphicsRectItem, QGraphicsScene, QGraphicsView)

from . import geometria as G
from . import organizar as O
from . import animacoes, elementos_auto, servico_imagens, servico_texto, tabela
from . import texto_rico as T
from .desenho import caminho_qt, pintar_conteudo, pintar_objeto, pontos_do_caminho
from .documento import Documento
from .editor_texto import EditorTexto
from . import conectores
from .modelo import Objeto, Slide, altura_automatica, nome_do_objeto, recorte_de, retangulo_completo, tem_texto, travado
from .servico_texto import ESPERA_ARRASTO_MS
from .idioma import tr

COR_SELECAO = QColor("#1a73e8")
ALCA_PX = 9.0          # size of the handles, in screen pixels
ROT_PX = 26.0          # distance of the rotation handle, in screen pixels
TAM_MIN = 12.0         # minimum size of an object, in pt
# creation tools: drag a straight line (and the arrow heads) / click point by point
FERRAMENTAS_RETA = {"linha": ("nenhuma", "nenhuma"), "seta": ("nenhuma", "triangulo"),
                    "seta_dupla": ("triangulo", "triangulo")}
FERRAMENTAS_PONTOS = ("poligono", "curva")
MARGEM_ITEM = 300.0  # margin of the repaint area (handles stay outside the object)

# handle -> direction (dx, dy) in {-1, 0, 1}
ALCAS = {"no": (-1, -1), "n": (0, -1), "ne": (1, -1), "e": (1, 0),
         "se": (1, 1), "s": (0, 1), "so": (-1, 1), "o": (-1, 0)}


def _cursor_da_alca(dx: int, dy: int, rotacao: float) -> Qt.CursorShape:
    """Chooses the resize cursor according to the real direction (with rotation)."""
    ang = (math.degrees(math.atan2(dy, dx)) + rotacao) % 180.0
    # 0 = horizontal, 90 = vertical, 45 = diagonal "\", 135 = diagonal "/"
    if ang < 22.5 or ang >= 157.5:
        return Qt.SizeHorCursor
    if ang < 67.5:
        return Qt.SizeFDiagCursor
    if ang < 112.5:
        return Qt.SizeVerCursor
    return Qt.SizeBDiagCursor


class ItemObjeto(QGraphicsItem):
    """Represents a model Objeto on the canvas, with editing handles."""

    def __init__(self, obj: Objeto) -> None:
        super().__init__()
        self.obj = obj
        self._sincronizando = False
        self._alca: str | None = None
        self._ini: dict = {}
        self.editando = False   # True while the text is being edited on the slide
        self.celula_editando: int | None = None   # table: index of the cell being edited
        self.sel_celulas: tuple[int, int, int, int] | None = None   # table: selected range of cells
        self._ancora_celula: tuple[int, int] | None = None          # (r, c) where the Shift+drag started
        self._borda: tuple[str, int] | None = None   # table: divider being dragged ("col"/"lin", index)
        self._ini_borda: dict = {}
        self._selecionando = False                 # Shift+drag choosing cells
        self._sobre = False                        # the mouse is over it (outline highlight)
        self.editando_pontos = False   # path in "edit points" mode (double click)
        self._arrasto: dict | None = None   # state of a drag of the object body
        self.cortando = False               # image in crop mode (double click): frame with handles + whole image faded
        self._corte: dict | None = None     # state of a drag of a handle/of the image in crop mode
        # box Qt knows (scene index). Only changes in `sincronizar`, AFTER prepareGeometryChange:
        # if boundingRect() read the model directly, Qt would remove the item from the index using the new box and leave
        # a dangling pointer there (freeze when repainting at another zoom).
        self._caixa = QRectF()
        # no ItemIsMovable: dragging is done here (to have guides and snapping, and to move groups)
        self.setFlags(QGraphicsItem.ItemIsSelectable | QGraphicsItem.ItemSendsGeometryChanges)
        self.setAcceptHoverEvents(True)
        self.sincronizar()

    # ------------------------------------------------------- paths (lines, polygons…)
    def _eh_reta(self) -> bool:
        """Line/arrow: open path of 2 points, no curve. Only has handles at the ends."""
        o = self.obj
        return (o.tipo == "caminho" and len(o.props["pontos"]) == 2
                and not o.props.get("fechado") and not o.props.get("curva"))

    def _modo_vertices(self) -> bool:
        return self._eh_reta() or (self.obj.tipo == "caminho" and self.editando_pontos)

    def _pontos_caminho(self) -> list:
        return pontos_do_caminho(self.obj)

    def _caminho_qt(self) -> QPainterPath:
        p = self.obj.props
        return caminho_qt(self._pontos_caminho(), bool(p.get("fechado")), bool(p.get("curva")))

    def _vertice_em(self, pos: QPointF) -> int | None:
        tol = ALCA_PX / self._escala()
        for i, (x, y) in enumerate(self._pontos_caminho()):
            if abs(pos.x() - x) <= tol and abs(pos.y() - y) <= tol:
                return i
        return None

    def _segmento_proximo(self, pos: QPointF):
        """(segment index, closest point) if `pos` is near the line, otherwise None."""
        pts = self._pontos_caminho()
        pares = list(zip(pts, pts[1:])) + ([(pts[-1], pts[0])] if self.obj.props.get("fechado") else [])
        tol = 10.0 / self._escala()
        melhor = None
        for i, ((x1, y1), (x2, y2)) in enumerate(pares):
            dx, dy = x2 - x1, y2 - y1
            n2 = dx * dx + dy * dy
            t = 0.0 if n2 < 1e-9 else max(0.0, min(1.0, ((pos.x() - x1) * dx + (pos.y() - y1) * dy) / n2))
            qx, qy = x1 + t * dx, y1 + t * dy
            d = math.hypot(pos.x() - qx, pos.y() - qy)
            if d <= tol and (melhor is None or d < melhor[0]):
                melhor = (d, i, QPointF(qx, qy))
        return (melhor[1], melhor[2]) if melhor else None

    def _duplo_clique_caminho(self, ev) -> None:
        if self._eh_reta():
            return
        if not self.editando_pontos:
            self.editando_pontos = True
            self.prepareGeometryChange()
            self.update()
            return
        o = self.obj
        antes = o.estado()
        idx = self._vertice_em(ev.pos())
        minimo = 3 if o.props.get("fechado") else 2
        if idx is not None:                                   # remove the point
            if len(o.props["pontos"]) <= minimo:
                return
            visuais = G.pontos_visuais(o.x, o.y, o.w, o.h, o.rotacao, o.props["pontos"])
            del visuais[idx]
            self._aplicar_visuais(visuais)
        else:
            seg = self._segmento_proximo(ev.pos())
            if seg is None:                                   # clicked far away: leaves the mode
                self.editando_pontos = False
                self.prepareGeometryChange()
                self.update()
                return
            i, q = seg                                        # insert a point on the line
            fr = [q.x() / o.w if o.w > 1e-9 else 0.5, q.y() / o.h if o.h > 1e-9 else 0.5]
            o.props["pontos"].insert(i + 1, fr)
        self.scene().doc.alterar_objetos(self.scene().slide, [o], [antes], [o.estado()], tr("Editar pontos"))

    def _aplicar_visuais(self, visuais: list) -> None:
        """Saves points given in visual (screen) position, recomputing the object's box."""
        o = self.obj
        centro0 = (o.x + o.w / 2, o.y + o.h / 2)
        o.x, o.y, o.w, o.h, frac = G.caixa_dos_pontos(visuais, centro0, o.rotacao)
        o.props["pontos"] = frac

    # --------------------------------------------------------------- geometria
    def sincronizar(self) -> None:
        """Copies position/size/rotation from the model to the item."""
        o = self.obj
        if o.tipo == "tabela" and self.scene() is not None:
            self.scene().doc.atualizar_tabela(o, True)    # the table height follows the columns/rows live
        self._sincronizando = True
        nova = QRectF(-MARGEM_ITEM, -MARGEM_ITEM, o.w + 2 * MARGEM_ITEM, o.h + 2 * MARGEM_ITEM)
        if self.cortando and o.tipo == "imagem":          # in crop mode the whole image shows (faded) outside the frame
            x, y, fw, fh = retangulo_completo(o)
            nova = QRectF(x - MARGEM_ITEM, y - MARGEM_ITEM, fw + 2 * MARGEM_ITEM, fh + 2 * MARGEM_ITEM)
        if nova != self._caixa:
            self.prepareGeometryChange()      # the old box still applies: it is what Qt needs to update the index
            self._caixa = nova
        self.setTransformOriginPoint(o.w / 2, o.h / 2)
        self.setRotation(o.rotacao)
        self.setPos(o.x, o.y)
        self._sincronizando = False
        self.update()

    def itemChange(self, mudanca, valor):
        if mudanca == QGraphicsItem.ItemPositionHasChanged and not self._sincronizando:
            self.obj.x, self.obj.y = valor.x(), valor.y()
            if self.scene() is not None:
                self.scene().geometria_viva.emit()
        elif mudanca == QGraphicsItem.ItemSelectedHasChanged and not valor and self.editando_pontos:
            self.editando_pontos = False        # lost the selection: leaves "edit points" mode
        if mudanca == QGraphicsItem.ItemSelectedHasChanged and not valor:
            self.sel_celulas = None
            if self.cortando:                              # lost the selection: the crop stays as it is and the mode ends
                self.terminar_corte()
        return super().itemChange(mudanca, valor)

    # ------------------------------------------------------------------- image crop
    def iniciar_corte(self) -> None:
        """Crop mode: the image frame gets handles to crop; dragging the image moves it
        inside the frame; Enter, Esc or clicking outside finish."""
        if self.obj.tipo != "imagem" or self.cortando:
            return
        self.cortando = True
        self.setSelected(True)
        self.sincronizar()

    def terminar_corte(self) -> None:
        if not self.cortando:
            return
        self.cortando = False
        self._corte = None
        self.sincronizar()

    def _iniciar_arrasto_corte(self, ev) -> None:
        o = self.obj
        e, t, d, b = recorte_de(o)
        _x, _y, fw, fh = retangulo_completo(o)
        a = self._alca_em(ev.pos()) if self._mostra_alcas() else None
        self._corte = {"alca": a, "ini": ev.scenePos(), "rec": (e, t, d, b), "w": o.w, "h": o.h, "fw": fw, "fh": fh,
                       "centro": (o.x + o.w / 2, o.y + o.h / 2), "rot": o.rotacao}
        self.scene().alca_ativa = "corte"

    def _cortar(self, ev) -> None:
        """Drag in crop mode: handle = moves the frame edge (the image does not change size or place);
        outside the handles = moves the image inside the frame."""
        o, c = self.obj, self._corte
        th = math.radians(c["rot"])
        co, si = math.cos(th), math.sin(th)
        d = ev.scenePos() - c["ini"]
        ldx, ldy = d.x() * co + d.y() * si, -d.x() * si + d.y() * co        # the drag in the (rotated) coordinates of the object
        e0, t0, _d0, _b0 = c["rec"]
        w0, h0, fw, fh = c["w"], c["h"], c["fw"], c["fh"]
        esq0, topo0 = e0 * fw, t0 * fh                                       # where the frame starts inside the whole image
        if c["alca"] is None:
            esq = max(0.0, min(fw - w0, esq0 - ldx))
            topo = max(0.0, min(fh - h0, topo0 - ldy))
            o.props["recorte"] = [esq / fw, topo / fh, 1 - (esq + w0) / fw, 1 - (topo + h0) / fh]
            return
        dx, dy = ALCAS[c["alca"]]
        e_, d_, t_, b_ = 0.0, w0, 0.0, h0                                    # frame edges (in the old coordinates)
        if dx == -1:
            e_ = max(-esq0, min(w0 - TAM_MIN, ldx))
        elif dx == 1:
            d_ = min(fw - esq0, max(TAM_MIN, w0 + ldx))
        if dy == -1:
            t_ = max(-topo0, min(h0 - TAM_MIN, ldy))
        elif dy == 1:
            b_ = min(fh - topo0, max(TAM_MIN, h0 + ldy))
        nw, nh = d_ - e_, b_ - t_
        cx, cy = (e_ + d_) / 2 - w0 / 2, (t_ + b_) / 2 - h0 / 2             # offset of the center (old coordinates)
        c0 = c["centro"]
        ncx, ncy = c0[0] + co * cx - si * cy, c0[1] + si * cx + co * cy
        o.w, o.h = nw, nh
        o.x, o.y = ncx - nw / 2, ncy - nh / 2
        esq, topo = esq0 + e_, topo0 + t_
        o.props["recorte"] = [esq / fw, topo / fh, 1 - (esq + nw) / fw, 1 - (topo + nh) / fh]

    def _normalizar_recorte(self) -> None:
        r = self.obj.props.get("recorte")
        if r is not None:
            r = [round(max(0.0, v), 4) for v in r]
            if max(r) < 0.0005:
                self.obj.props.pop("recorte", None)
            else:
                self.obj.props["recorte"] = r

    def boundingRect(self) -> QRectF:
        return self._caixa

    def shape(self) -> QPainterPath:
        o = self.obj
        path = QPainterPath()
        if o.tipo == "caminho":
            # only the line (and the inside, if filled) responds to the mouse — not the whole box
            base = self._caminho_qt()
            esp = float(o.props.get("espessura", 0))
            st = QPainterPathStroker()
            st.setWidth(max(esp, 12.0 / self._escala()))
            path = st.createStroke(base)
            if o.props.get("fechado") and o.props.get("preenchimento"):
                path = path.united(base)
        else:
            path.addRect(QRectF(0, 0, o.w, o.h))
        if self._mostra_alcas():
            tol = ALCA_PX / self._escala()
            for r in self._retangulos_alcas(tol).values():
                # boolean union: with addRect/addPath Qt's "odd-even" rule would make holes
                # in the overlapping parts (exactly on the edge, where the user clicks)
                alca = QPainterPath()
                alca.addRect(r)
                path = path.united(alca)
        return path

    # ------------------------------------------------------------------- handles
    def _escala(self) -> float:
        cena = self.scene()
        vistas = cena.views() if cena else []
        return vistas[0].transform().m11() if vistas else 1.0

    def _mostra_alcas(self) -> bool:
        cena = self.scene()
        # (while the text is edited the box shows the same frame and handles as when it is only selected)
        return (bool(cena) and self.isSelected() and len(cena.selectedItems()) == 1)

    def _pontos_alcas(self) -> dict[str, QPointF]:
        w, h = self.obj.w, self.obj.h
        if travado(self.obj) and not self.cortando:     # locked: no handles (crop still works)
            return {}
        if self._modo_vertices():          # lines and "edit points": one handle per vertex
            return {f"v{i}": QPointF(x, y) for i, (x, y) in enumerate(self._pontos_caminho())}
        # text with automatic height ("caixa" fitting): only the width is adjusted
        ativas = ("o", "e") if altura_automatica(self.obj) else tuple(ALCAS)
        pts = {n: QPointF((dx + 1) / 2 * w, (dy + 1) / 2 * h)
               for n, (dx, dy) in ALCAS.items() if n in ativas}
        if not self.cortando:
            pts["rot"] = QPointF(w / 2, -ROT_PX / self._escala())
        return pts

    def _retangulos_alcas(self, lado: float) -> dict[str, QRectF]:
        return {n: QRectF(p.x() - lado / 2, p.y() - lado / 2, lado, lado)
                for n, p in self._pontos_alcas().items()}

    def _alca_em(self, pos: QPointF) -> str | None:
        tol = ALCA_PX / self._escala()
        for n, p in self._pontos_alcas().items():
            if abs(pos.x() - p.x()) <= tol and abs(pos.y() - p.y()) <= tol:
                return n
        return None

    # ------------------------------------------------------------------ desenho
    def paint(self, p: QPainter, option, widget=None) -> None:
        o = self.obj
        if self.cortando and o.tipo == "imagem":
            p.save()
            p.setOpacity(0.35)
            servico_imagens.instancia().desenhar(p, o, True)          # the whole image, faded
            p.restore()
            pintar_conteudo(p, o)                                      # and the part that stays, normal
            self._pintar_selecao(p)
            return
        if o.tipo == "texto":
            if not self.editando:
                pintar_conteudo(p, o)
        elif o.tipo == "tabela":
            pintar_conteudo(p, o, celula_oculta=self.celula_editando)
        else:   # shape: stays drawn; only the text disappears while it is edited
            pintar_conteudo(p, o, sem_texto=self.editando)
        if o.tipo == "texto" and T.esta_vazio(o.props["paragrafos"]) and not self.isSelected() and not self.editando:
            # an empty box stays visible through a dotted outline
            pen = QPen(QColor(128, 128, 128, 170), 1, Qt.DashLine)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(0, 0, o.w, o.h))
        if self._sobre and not self.isSelected() and not self.editando and o.tipo != "caminho":
            pen = QPen(COR_SELECAO, 1.5)           # the mouse is over it: thin blue outline
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(QRectF(0, 0, o.w, o.h))
        if o.tipo == "tabela" and self.sel_celulas and self.isSelected():
            self._pintar_faixa(p)
        if self.isSelected() or self.editando:
            self._pintar_selecao(p)

    def _pintar_cadeado(self, p: QPainter, s: float) -> None:
        """Padlock drawn outside the top-right corner of a locked object (fixed size on the screen)."""
        p.save()
        p.translate(self.obj.w + 6 / s, -6 / s)
        p.scale(1 / s, 1 / s)
        pen = QPen(COR_SELECAO, 1.6)
        p.setPen(pen)
        p.setBrush(QBrush(Qt.white))
        p.drawRoundedRect(QRectF(0, -9, 12, 9), 1.5, 1.5)
        p.setBrush(Qt.NoBrush)
        p.drawArc(QRectF(2.5, -15, 7, 10), 0, 180 * 16)
        p.restore()

    def _pintar_faixa(self, p: QPainter) -> None:
        """Highlight of the selected cells (Shift + click/drag)."""
        o = self.obj
        hs = servico_texto.alturas_da_tabela(o)
        r0, c0, r1, c1 = tabela.normalizar_faixa(o, *self.sel_celulas)
        x0, y0, _w, _h = tabela.retangulo(o, hs, r0, c0)
        x1, y1, w1, h1 = tabela.retangulo(o, hs, r1, c1)
        cor = QColor(COR_SELECAO)
        cor.setAlpha(60)
        p.fillRect(QRectF(x0, y0, x1 + w1 - x0, y1 + h1 - y0), cor)

    def _pintar_selecao(self, p: QPainter) -> None:
        o = self.obj
        pen = QPen(COR_SELECAO, 1.5)
        pen.setCosmetic(True)  # fixed thickness in pixels, independent of the zoom
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        vertices = self._mostra_alcas() and self._modo_vertices()
        if not (vertices and self._eh_reta()):     # straight lines have no "box"
            p.drawRect(QRectF(0, 0, o.w, o.h))
        if not self._mostra_alcas():
            return
        s = self._escala()
        pts = self._pontos_alcas()
        lado = ALCA_PX / s
        if vertices:
            if self.editando_pontos:               # shows the "skeleton" connecting the points
                esq = QPen(COR_SELECAO, 1, Qt.DashLine)
                esq.setCosmetic(True)
                p.setPen(esq)
                p.drawPolyline(QPolygonF(list(pts.values())))
                p.setPen(pen)
        if travado(o) and not pts:                 # small padlock at the top-right corner
            self._pintar_cadeado(p, s)
        if "rot" in pts and not vertices:          # (in crop mode there is no rotation handle)
            p.drawLine(QPointF(o.w / 2, 0), pts["rot"])
        p.setBrush(QBrush(Qt.white))
        for n, pt in pts.items():
            r = QRectF(pt.x() - lado / 2, pt.y() - lado / 2, lado, lado)
            if n == "rot" or n.startswith("v"):
                p.drawEllipse(r)
            else:
                p.drawRect(r)

    # ------------------------------------------------------------------- mouse
    def hoverEnterEvent(self, ev) -> None:
        self._sobre = True
        self.update()
        super().hoverEnterEvent(ev)

    def hoverLeaveEvent(self, ev) -> None:
        self._sobre = False
        self.update()
        super().hoverLeaveEvent(ev)

    def hoverMoveEvent(self, ev) -> None:
        a = self._alca_em(ev.pos()) if self._mostra_alcas() else None
        if a == "rot" or (a and a.startswith("v")):
            self.setCursor(Qt.PointingHandCursor)
        elif a:
            dx, dy = ALCAS[a]
            self.setCursor(_cursor_da_alca(dx, dy, self.obj.rotacao))
        elif (b := self._borda_sob(ev.pos())) is not None:
            self.setCursor(Qt.SplitHCursor if b[0] == "col" else Qt.SplitVCursor)
        else:
            self.setCursor(Qt.SizeAllCursor)
        super().hoverMoveEvent(ev)

    def _borda_sob(self, pos) -> tuple[str, int] | None:
        """Divider of the (selected) table under the point, to drag and change width/height."""
        if self.obj.tipo != "tabela" or not self.isSelected() or self.editando or travado(self.obj):
            return None
        hs = servico_texto.alturas_da_tabela(self.obj)
        return tabela.borda_em(self.obj, hs, pos.x(), pos.y(), 5.0 / self._escala())

    def _arrastar_borda(self, ev) -> None:
        o, ini = self.obj, self._ini_borda
        pos = self.mapFromScene(ev.scenePos())
        o.props["larg_col"] = list(ini["larg"])
        if ini["alt"] is None:
            o.props.pop("alt_lin", None)
        else:
            o.props["alt_lin"] = list(ini["alt"])
        tipo, i = self._borda
        if tipo == "col":
            tabela.mover_coluna(o, i, pos.x() - ini["x"])
        else:
            tabela.mover_linha(o, ini["hs"], i, pos.y() - ini["y"])
        o.h = o.props["h_total"] = sum(servico_texto.alturas_da_tabela(o))

    def mouseDoubleClickEvent(self, ev) -> None:
        if self.obj.tipo == "caminho" and ev.button() == Qt.LeftButton:
            self._duplo_clique_caminho(ev)
            ev.accept()
            self.ungrabMouse()   # does not leave the item "stuck" to the mouse: the next click is a new click
            return
        if self.obj.tipo == "tabela" and ev.button() == Qt.LeftButton and self._alca_em(ev.pos()) is None:
            hs = servico_texto.alturas_da_tabela(self.obj)
            rc = tabela.celula_em(self.obj, hs, ev.pos().x(), ev.pos().y())
            if rc is not None:
                self.scene().iniciar_edicao_celula(self.obj, *rc)
                ev.accept()
                self.ungrabMouse()
                return
        if self.obj.tipo == "imagem" and ev.button() == Qt.LeftButton and self._alca_em(ev.pos()) is None:
            self.iniciar_corte()                  # double click on the image: crop
            ev.accept()
            self.ungrabMouse()
            return
        if tem_texto(self.obj) and ev.button() == Qt.LeftButton and self._alca_em(ev.pos()) is None:
            self.scene().iniciar_edicao(self.obj)
            ev.accept()
            self.ungrabMouse()   # the editor takes over; the item must not stay "stuck" to the mouse
            return
        super().mouseDoubleClickEvent(ev)

    def mousePressEvent(self, ev) -> None:
        if self.cortando and ev.button() == Qt.LeftButton:
            self._iniciar_arrasto_corte(ev)
            ev.accept()
            return
        if ev.button() == Qt.LeftButton and self._mostra_alcas():
            a = self._alca_em(ev.pos())
            if a:
                self._alca = a
                self.scene().alca_ativa = a       # the scene uses this to name the undo step
                o = self.obj
                self._ini = {"w": o.w, "h": o.h, "rot": o.rotacao}
                if a.startswith("v"):          # vertex of a path: remembers where all of them are on the screen
                    self._ini["visuais"] = G.pontos_visuais(o.x, o.y, o.w, o.h, o.rotacao, o.props["pontos"])
                    self._ini["centro0"] = (o.x + o.w / 2, o.y + o.h / 2)
                elif a != "rot":
                    dx, dy = ALCAS[a]
                    # point opposite to the handle: stays still during the resize
                    ancora = QPointF((1 - dx) / 2 * o.w if dx else o.w / 2,
                                     (1 - dy) / 2 * o.h if dy else o.h / 2)
                    self._ini["ancora"] = self.mapToScene(ancora)
                ev.accept()
                return
        if (ev.button() == Qt.LeftButton and ev.modifiers() & Qt.ShiftModifier and self.obj.tipo == "tabela"
                and self.isSelected() and not self.editando):          # selects a range of cells
            hs = servico_texto.alturas_da_tabela(self.obj)
            rc = tabela.celula_em(self.obj, hs, ev.pos().x(), ev.pos().y())
            if rc is not None:
                if self._ancora_celula is None or not self.sel_celulas:
                    self._ancora_celula = rc
                self.sel_celulas = (*self._ancora_celula, *rc)
                self._selecionando = True
                self.update()
                self.scene().formato_mudou.emit()
                ev.accept()
                return
        if ev.button() == Qt.LeftButton and self.obj.tipo == "tabela":      # plain click: clears the range
            hs = servico_texto.alturas_da_tabela(self.obj)
            self._ancora_celula = tabela.celula_em(self.obj, hs, ev.pos().x(), ev.pos().y())
            if self.sel_celulas:
                self.sel_celulas = None
                self.update()
                self.scene().formato_mudou.emit()
        if ev.button() == Qt.LeftButton and (b := self._borda_sob(ev.pos())) is not None:
            o = self.obj
            self._borda = b
            self._ini_borda = {"x": ev.pos().x(), "y": ev.pos().y(), "hs": servico_texto.alturas_da_tabela(o),
                               "larg": list(o.props["larg_col"]), "alt": list(o.props["alt_lin"]) if o.props.get("alt_lin") else None}
            self.scene().alca_ativa = "borda"
            ev.accept()
            return
        super().mousePressEvent(ev)       # handles the selection (Ctrl toggles etc.)
        if ev.button() == Qt.LeftButton and self.isSelected():
            sel = [i for i in self.scene().selectedItems() if isinstance(i, ItemObjeto) and not travado(i.obj)]
            if not sel:                                   # only locked objects: nothing to drag
                return
            self._arrasto = {"ini": ev.scenePos(), "moveu": False,
                             "pos": {i: QPointF(i.obj.x, i.obj.y) for i in sel},
                             "bbox": O.bbox_de([i.obj for i in sel])}

    def _arrastar(self, ev) -> None:
        a = self._arrasto
        d = ev.scenePos() - a["ini"]
        if not a["moveu"] and d.manhattanLength() < 3:     # small jitters do not count
            return
        a["moveu"] = True
        dx, dy = d.x(), d.y()
        if ev.modifiers() & Qt.ShiftModifier:               # Shift: only horizontally or only vertically
            if abs(dx) >= abs(dy):
                dy = 0.0
            else:
                dx = 0.0
        cena = self.scene()
        dx, dy = cena.aplicar_encaixe([i.obj for i in a["pos"]], a["bbox"], dx, dy)
        for it, p0 in a["pos"].items():
            it.obj.x, it.obj.y = p0.x() + dx, p0.y() + dy
            it.sincronizar()
        cena.geometria_viva.emit()

    def mouseMoveEvent(self, ev) -> None:
        if self._corte is not None:
            self._cortar(ev)
            self.sincronizar()
            self.scene().geometria_viva.emit()
            ev.accept()
            return
        if self._selecionando:
            hs = servico_texto.alturas_da_tabela(self.obj)
            rc = tabela.celula_em(self.obj, hs, ev.pos().x(), ev.pos().y())
            if rc is not None and self._ancora_celula is not None:
                self.sel_celulas = (*self._ancora_celula, *rc)
                self.update()
            ev.accept()
            return
        if self._borda is not None:
            self._arrastar_borda(ev)
            self.sincronizar()
            self.scene().geometria_viva.emit()
            ev.accept()
            return
        if self._alca is None:
            if self._arrasto is not None:
                self._arrastar(ev)
                ev.accept()
                return
            super().mouseMoveEvent(ev)
            return
        if self._alca == "rot":
            self._girar(ev)
        elif self._alca.startswith("v"):
            self._mover_vertice(ev)
        else:
            self._redimensionar(ev)
        self.sincronizar()
        self.scene().geometria_viva.emit()
        ev.accept()

    def mouseReleaseEvent(self, ev) -> None:
        if self._corte is not None:
            self._corte = None
            self._normalizar_recorte()
            self.sincronizar()
            ev.accept()
            return
        if self._selecionando:
            self._selecionando = False
            self.scene().formato_mudou.emit()
            ev.accept()
            return
        if self._borda is not None:
            self._borda = None
            ev.accept()
            return
        if self._alca is not None:
            self._alca = None
            self.scene().limpar_guias()
            ev.accept()
            return
        if self._arrasto is not None:
            self._arrasto = None
            self.scene().limpar_guias()
        super().mouseReleaseEvent(ev)

    def _mover_vertice(self, ev) -> None:
        k = int(self._alca[1:])
        visuais = list(self._ini["visuais"])
        m = ev.scenePos()
        if ev.modifiers() & Qt.ShiftModifier:
            self.scene().limpar_guias()
        else:
            m = self.scene().encaixar_ponto(m, {self.obj.id})       # vertex snaps to the guides
        novo = (m.x(), m.y())
        if (ev.modifiers() & Qt.ShiftModifier) and len(visuais) == 2:
            # Shift: the line can only have angles that are multiples of 15° (relative to the other point)
            fixo = visuais[1 - k]
            ang = round(math.atan2(novo[1] - fixo[1], novo[0] - fixo[0]) / math.radians(15)) * math.radians(15)
            dist = math.hypot(novo[0] - fixo[0], novo[1] - fixo[1])
            novo = (fixo[0] + dist * math.cos(ang), fixo[1] + dist * math.sin(ang))
        visuais[k] = novo
        o = self.obj
        o.x, o.y, o.w, o.h, o.props["pontos"] = G.caixa_dos_pontos(
            visuais, self._ini["centro0"], self._ini["rot"])
        self.scene().desenhar_guias_pendentes((novo[0], novo[1], novo[0], novo[1]))

    def _girar(self, ev) -> None:
        o = self.obj
        c = self.mapToScene(QPointF(o.w / 2, o.h / 2))
        m = ev.scenePos()
        ang = math.degrees(math.atan2(m.y() - c.y(), m.x() - c.x())) + 90.0
        if ev.modifiers() & Qt.ShiftModifier:
            ang = round(ang / 15.0) * 15.0
        ang %= 360.0
        o.rotacao = round(ang, 2)

    def _redimensionar(self, ev) -> None:
        o, ini = self.obj, self._ini
        dx, dy = ALCAS[self._alca]
        w0, h0 = ini["w"], ini["h"]
        th = math.radians(ini["rot"])
        c, s = math.cos(th), math.sin(th)
        a = ini["ancora"]
        manter = bool(ev.modifiers() & Qt.ShiftModifier)
        if o.tipo == "imagem":      # images keep their proportions; Shift frees them
            manter = not manter
        m = ev.scenePos()
        quarto = ini["rot"] / 90.0
        if abs(quarto - round(quarto)) < 1e-6 and not (dx and dy and manter):   # only without a "crooked" rotation and without locked proportions
            vira = int(round(quarto)) % 2 == 1          # rotated 90°: the "horizontal" handle moves the screen vertical
            m = self.scene().encaixar_ponto(m, {o.id}, bool(dy if vira else dx), bool(dx if vira else dy))
        else:
            self.scene().limpar_guias()
        # anchor -> mouse vector, in the rotated coordinates of the object
        vx = (m.x() - a.x()) * c + (m.y() - a.y()) * s
        vy = -(m.x() - a.x()) * s + (m.y() - a.y()) * c
        w = w0 if dx == 0 else max(TAM_MIN, dx * vx)
        h = h0 if dy == 0 else max(TAM_MIN, dy * vy)
        if dx and dy and manter:    # keeps the proportions
            k = max(w / w0, h / h0)
            w, h = w0 * k, h0 * k
        # anchor in the new local coordinates; repositions so it does not move
        ax = 0.0 if dx == 1 else (w if dx == -1 else w / 2)
        ay = 0.0 if dy == 1 else (h if dy == -1 else h / 2)
        ex, ey = ax - w / 2, ay - h / 2
        o.w, o.h = w, h
        o.x = a.x() - w / 2 - (ex * c - ey * s)
        o.y = a.y() - h / 2 - (ex * s + ey * c)
        if o.tipo == "tabela":                            # the table never gets smaller than its text: fixes the height right away
            self.scene().doc.atualizar_tabela(o, True)
            if abs(o.h - h) > 0.01:                       # (and keeps the edge opposite to the handle still)
                h = o.h
                ay = 0.0 if dy == 1 else (h if dy == -1 else h / 2)
                ey = ay - h / 2
                o.x = a.x() - w / 2 - (ex * c - ey * s)
                o.y = a.y() - h / 2 - (ex * s + ey * c)
        self.scene().desenhar_guias_pendentes(O.bbox_visual(o))


class RotuloAnimacao(QGraphicsItem):
    """Tags with the click number at which an object enters (blue) or exits (red), next to the top-left
    corner of the object. Only shown with the Animations panel open; fixed size on screen; do not respond to the mouse.
    "▸" = plays by itself when the slide opens."""

    ALT = 16.0
    ESPACO = 2.0
    COR = {"entrada": QColor("#1a73e8"), "saida": QColor("#d93025")}

    def __init__(self, partes: list[tuple[int, str]]) -> None:
        super().__init__()
        self.partes = partes
        self.setFlag(QGraphicsItem.ItemIgnoresTransformations, True)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self._fonte = QFont("Segoe UI")
        self._fonte.setPixelSize(11)
        self._fonte.setBold(True)
        fm = QFontMetricsF(self._fonte)
        self._larguras = [max(self.ALT, fm.horizontalAdvance(self.texto(n)) + 8) for n, _t in partes]
        total = sum(self._larguras) + self.ESPACO * (len(partes) - 1)
        self._x0 = -total - 4                                  # to the left of the object
        self._caixa = QRectF(self._x0 - 1, -1, total + 2, self.ALT + 2)    # fixed: does not change after it is created

    @staticmethod
    def texto(n: int) -> str:
        return str(n) if n else "▸"

    def boundingRect(self) -> QRectF:
        return self._caixa

    def paint(self, p: QPainter, option, widget=None) -> None:
        p.setFont(self._fonte)
        x = self._x0
        for (n, tipo), w in zip(self.partes, self._larguras):
            r = QRectF(x, 0, w, self.ALT)
            p.setPen(Qt.NoPen)
            p.setBrush(self.COR.get(tipo, self.COR["entrada"]))
            p.drawRoundedRect(r, 4, 4)
            p.setPen(QColor("white"))
            p.drawText(r, int(Qt.AlignCenter), self.texto(n))
            x += w + self.ESPACO


class ItemFixo(QGraphicsItem):
    """Object of the master slide, drawn behind the slide objects and not reacting to the mouse."""

    def __init__(self, obj: Objeto) -> None:
        super().__init__()
        self.obj = obj
        self.setAcceptedMouseButtons(Qt.NoButton)      # cliques atravessam
        self.setAcceptHoverEvents(False)

    def boundingRect(self) -> QRectF:
        return QRectF(-3000, -3000, 7000, 7000)        # covers any position/size of object

    def shape(self) -> QPainterPath:
        return QPainterPath()                          # no clickable area

    def paint(self, p: QPainter, option, widget=None) -> None:
        pintar_objeto(p, self.obj)


class ItemLegenda(ItemFixo):
    """Caption of a figure/table: clicking it selects the owner object; double click edits the text on the slide."""

    def __init__(self, obj: Objeto, dono: Objeto) -> None:
        super().__init__(obj)
        self.dono = dono
        self.oculto = False                            # while the text is edited, the editor shows in its place
        self.setAcceptedMouseButtons(Qt.LeftButton)

    def shape(self) -> QPainterPath:
        p = QPainterPath()
        p.addRect(QRectF(self.obj.x, self.obj.y, self.obj.w, max(self.obj.h, 12.0)))
        return p

    def mousePressEvent(self, ev) -> None:
        self.scene().selecionar([self.dono])
        ev.accept()

    def mouseDoubleClickEvent(self, ev) -> None:
        self.scene().iniciar_edicao_legenda(self.dono)
        ev.accept()
        self.ungrabMouse()

    def paint(self, p: QPainter, option, widget=None) -> None:
        if not self.oculto:
            super().paint(p, option, widget)


class MolduraSelecao(QGraphicsItem):
    """Frame with handles around several selected objects (or a group).

    Dragging a handle resizes all of them together; the dot on top rotates all of them around
    the center of the frame. (Moving is done by dragging the objects themselves.)
    """

    def __init__(self) -> None:
        super().__init__()
        self.caixa = QRectF()
        self.travada = False
        self._alca: str | None = None
        self._ini: dict = {}
        self.setZValue(1e5)
        self.setAcceptHoverEvents(True)
        self.setVisible(False)

    def definir(self, caixa: QRectF | None) -> None:
        self.prepareGeometryChange()
        self.caixa = caixa or QRectF()
        self.setVisible(caixa is not None)
        self.update()

    def em_uso(self) -> bool:
        return self._alca is not None

    def _escala(self) -> float:
        v = self.scene().views() if self.scene() else []
        return v[0].transform().m11() if v else 1.0

    def _pontos(self) -> dict[str, QPointF]:
        if self.travada:                         # some locked object in the selection: no handles
            return {}
        c = self.caixa
        pts = {n: QPointF(c.x() + (dx + 1) / 2 * c.width(), c.y() + (dy + 1) / 2 * c.height())
               for n, (dx, dy) in ALCAS.items()}
        pts["rot"] = QPointF(c.center().x(), c.y() - ROT_PX / self._escala())
        return pts

    def boundingRect(self) -> QRectF:
        return self.caixa.adjusted(-MARGEM_ITEM, -MARGEM_ITEM, MARGEM_ITEM, MARGEM_ITEM)

    def shape(self) -> QPainterPath:             # only the handles respond to the mouse
        path = QPainterPath()
        lado = ALCA_PX / self._escala()
        for p in self._pontos().values():
            path.addRect(QRectF(p.x() - lado / 2, p.y() - lado / 2, lado, lado))
        return path

    def _alca_em(self, pos: QPointF) -> str | None:
        tol = ALCA_PX / self._escala()
        for n, p in self._pontos().items():
            if abs(pos.x() - p.x()) <= tol and abs(pos.y() - p.y()) <= tol:
                return n
        return None

    def paint(self, p: QPainter, option, widget=None) -> None:
        pen = QPen(COR_SELECAO, 1.2, Qt.DashLine)
        pen.setCosmetic(True)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        p.drawRect(self.caixa)
        pts = self._pontos()
        if not pts:
            return
        sol = QPen(COR_SELECAO, 1.5)
        sol.setCosmetic(True)
        p.setPen(sol)
        p.drawLine(QPointF(self.caixa.center().x(), self.caixa.y()), pts["rot"])
        lado = ALCA_PX / self._escala()
        p.setBrush(QBrush(Qt.white))
        for n, pt in pts.items():
            r = QRectF(pt.x() - lado / 2, pt.y() - lado / 2, lado, lado)
            p.drawEllipse(r) if n == "rot" else p.drawRect(r)

    def hoverMoveEvent(self, ev) -> None:
        a = self._alca_em(ev.pos())
        if a == "rot":
            self.setCursor(Qt.PointingHandCursor)
        elif a:
            self.setCursor(_cursor_da_alca(*ALCAS[a], 0.0))
        super().hoverMoveEvent(ev)

    def _membros(self) -> list[ItemObjeto]:
        return [i for i in self.scene().selectedItems() if isinstance(i, ItemObjeto)]

    def mousePressEvent(self, ev) -> None:
        a = self._alca_em(ev.pos()) if ev.button() == Qt.LeftButton else None
        if a is None:
            ev.ignore()
            return
        self._alca = a
        self.scene().alca_ativa = a
        c = self.caixa
        m = ev.scenePos()
        self._ini = {
            "caixa": (c.left(), c.top(), c.right(), c.bottom()),
            "centro": (c.center().x(), c.center().y()),
            "ang0": math.atan2(m.y() - c.center().y(), m.x() - c.center().x()),
            "membros": [(i, i.obj.x, i.obj.y, i.obj.w, i.obj.h, i.obj.rotacao) for i in self._membros()],
        }
        ev.accept()

    def mouseMoveEvent(self, ev) -> None:
        if self._alca is None:
            ev.ignore()
            return
        if self._alca == "rot":
            self._girar(ev)
        else:
            self._redimensionar(ev)
        for it, *_ in self._ini["membros"]:
            it.sincronizar()
        self.scene().geometria_viva.emit()
        ev.accept()

    def mouseReleaseEvent(self, ev) -> None:
        if self._alca is not None:
            self._alca = None
            self.scene().limpar_guias()
            ev.accept()
            return
        ev.ignore()

    def _redimensionar(self, ev) -> None:
        x0, y0, x1, y1 = self._ini["caixa"]
        dx, dy = ALCAS[self._alca]
        bw, bh = x1 - x0, y1 - y0
        ax = x0 if dx == 1 else (x1 if dx == -1 else (x0 + x1) / 2)
        ay = y0 if dy == 1 else (y1 if dy == -1 else (y0 + y1) / 2)
        m = ev.scenePos()
        if dx and dy and (ev.modifiers() & Qt.ShiftModifier):       # locked proportions: cannot snap
            self.scene().limpar_guias()
        else:
            ids = {it.obj.id for it, *_ in self._ini["membros"]}
            m = self.scene().encaixar_ponto(m, ids, bool(dx), bool(dy))
        sx = sy = 1.0
        if dx and bw > 1e-9:
            sx = max(8.0, dx * (m.x() - ax)) / bw
        if dy and bh > 1e-9:
            sy = max(8.0, dy * (m.y() - ay)) / bh
        if dx and dy and (ev.modifiers() & Qt.ShiftModifier):       # Shift: keeps the proportions
            sx = sy = max(sx, sy)
        for it, x, y, w, h, _rot in self._ini["membros"]:
            o = it.obj
            cx = ax + (x + w / 2 - ax) * sx
            cy = ay + (y + h / 2 - ay) * sy
            nw = max(1.0, w * sx)
            nh = h if altura_automatica(o) else (max(1.0, h * sy) if h > 1e-9 else 0.0)  # automatic height: not changed
            o.w, o.h = nw, nh
            o.x, o.y = cx - nw / 2, cy - nh / 2
        self.scene().desenhar_guias_pendentes(O.bbox_de([it.obj for it, *_ in self._ini["membros"]]))

    def _girar(self, ev) -> None:
        cx, cy = self._ini["centro"]
        m = ev.scenePos()
        delta = math.degrees(math.atan2(m.y() - cy, m.x() - cx) - self._ini["ang0"])
        if ev.modifiers() & Qt.ShiftModifier:
            delta = round(delta / 15.0) * 15.0
        for it, x, y, w, h, rot in self._ini["membros"]:
            o = it.obj
            nx, ny = G.rotacionar((x + w / 2, y + h / 2), (cx, cy), delta)
            o.x, o.y = nx - w / 2, ny - h / 2
            o.rotacao = round((rot + delta) % 360.0, 2)


LIMITE_ENCAIXE_PX = 6.0     # distance (in screen pixels) at which an object "sticks" to a guide
COR_GUIA = QColor("#e91e63")


class CenaSlide(QGraphicsScene):
    """Scene that shows the current slide of the document."""

    geometria_viva = Signal()        # object being moved/resized/rotated
    ferramenta_concluida = Signal()  # finished creating an object
    modo_mestre_mudou = Signal(bool)  # entered/left editing of the master slide
    edicao_mudou = Signal()          # editing of a text started or finished
    texto_confirmado = Signal(object)    # finished editing the text of a box/shape (the object), already saved in the model
    formato_mudou = Signal()         # cursor/selection of the text being edited changed
    numero_duplo_clique = Signal()   # double click on the slide number (the window opens the numbering dialog)
    tamanho_mudou = Signal()         # another presentation, with another slide size, was opened

    FOLGA = 400.0  # gray area around the slide (where objects can be dropped)

    def __init__(self, doc: Documento) -> None:
        super().__init__()
        self.doc = doc
        self.slide: Slide | None = None
        self.ferramenta = "selecionar"
        self.cor_fundo = QColor("#e8eaed")
        self.editor: EditorTexto | None = None   # active text editor (if any)
        self._celula: tuple | None = None        # (table, index) when the editor is for a cell
        self._legenda_ed: tuple | None = None    # (owner object, label text) when the editor is for a caption
        self._recem_criado = False
        self._antes: dict[str, tuple[Objeto, dict]] = {}
        self._inicio: QPointF | None = None
        self._previa: QGraphicsRectItem | QGraphicsLineItem | None = None
        self.modo_mestre = False                           # editing the master slide?
        self._fixos: list[ItemFixo] = []                   # master elements shown behind
        self.guias_ativas = True                           # guias inteligentes ligadas
        self.grade_visivel = False                         # grid drawn over the slide (editor only)
        self.grade_encaixe = False                         # moving/resizing/creating snaps to the grid
        self.grade_passo = 20.0                            # grid spacing (pt)
        self._guias: list[QGraphicsLineItem] = []          # guide lines visible during the drag
        self._guias_pendentes: list[tuple] = []            # guias achadas por encaixar_ponto, ainda por desenhar
        self._parcial = False       # Alt+click: selects only one member of a group
        self._expandindo = False
        self._moldura = MolduraSelecao()                   # frame of the multiple/group selection
        self.addItem(self._moldura)
        self.alca_ativa: str | None = None                 # handle being dragged (if any)
        self._pts_criacao: list[QPointF] = []              # points of a polygon/curve being created
        self._previa_pontos: QGraphicsPathItem | None = None
        self.rotulos_animacao = False                      # show the click numbers (Animations panel open)
        self._rotulos_anim: list[RotuloAnimacao] = []
        a = doc.apres
        self.setSceneRect(-self.FOLGA, -self.FOLGA, a.largura + 2 * self.FOLGA,
                          a.altura + 2 * self.FOLGA)
        doc.slide_mudou.connect(self._ao_slide_mudar)
        doc.estrutura_mudou.connect(self._ao_estrutura_mudar)
        doc.atual_mudou.connect(self._ao_atual_mudar)
        self.geometria_viva.connect(self._ao_geometria_viva)
        self.geometria_viva.connect(self._acompanhar_conectores_vivo)
        self.geometria_viva.connect(self._atualizar_moldura_viva)
        self.geometria_viva.connect(self._acompanhar_legendas)
        self.geometria_viva.connect(self._posicionar_rotulos_animacao)
        doc.animacoes_mudaram.connect(self._ao_animacoes_mudarem)
        servico_imagens.instancia().quadro.connect(self._ao_quadro_gif)
        self.selectionChanged.connect(self._ao_mudar_selecao)
        self.mostrar_slide(doc.slide_atual)

    # ------------------------------------------------------------ content
    def _itens_objeto(self) -> list[ItemObjeto]:
        return [i for i in self.items() if isinstance(i, ItemObjeto)]

    def _item_de(self, obj: Objeto) -> ItemObjeto | None:
        return next((i for i in self._itens_objeto() if i.obj is obj), None)

    def mostrar_slide(self, slide: Slide) -> None:
        self.terminar_edicao()
        for it in self._itens_objeto():
            self.removeItem(it)
        self.slide = slide
        self.sincronizar()
        self.update()

    def _acompanhar_legendas(self) -> None:
        """While an object is moved/stretched, its caption goes along."""
        if self.slide is not None and any(elementos_auto.legenda_de(o) for o in self.slide.objetos):
            self._sincronizar_fixos()

    def _ao_estrutura_mudar(self) -> None:
        """Slides inserted/removed/reordered: the slide number may have changed."""
        a = self.doc.apres
        novo = QRectF(-self.FOLGA, -self.FOLGA, a.largura + 2 * self.FOLGA, a.altura + 2 * self.FOLGA)
        if novo != self.sceneRect():          # opened a project with another slide size
            self.setSceneRect(novo)
            self.tamanho_mudou.emit()
        if self.slide is not None and (self.slide in self.doc.apres.slides or self.doc.apres.eh_mestre(self.slide)):
            self._sincronizar_fixos()
            self.update()

    def _ao_slide_mudar(self, slide: Slide) -> None:
        if slide is self.slide or self.doc.apres.eh_mestre(slide):   # the master shows behind all of them
            self.sincronizar()
            self._atualizar_moldura()
            self.update()

    # ------------------------------------------------------------- slide mestre
    def _sincronizar_fixos(self) -> None:
        """Shows (behind, not editable) the elements of the master slide."""
        for it in self._fixos:
            self.removeItem(it)
        self._fixos = []
        a = self.doc.apres
        if self.slide is None or a.eh_mestre(self.slide):
            return
        atras = a.mestre_de(self.slide)
        if atras is not None:
            for i, o in enumerate(atras.objetos):
                it = ItemFixo(o)
                it.setZValue(-1000 + i)
                self.addItem(it)
                self._fixos.append(it)
        for i, o in enumerate(elementos_auto.objetos_automaticos(a, self.slide)):    # number, captions
            dono = next((x for x in self.slide.objetos if o.id == f"leg:{x.id}"), None)
            it = ItemLegenda(o, dono) if dono is not None else ItemFixo(o)
            it.setZValue(-500 + i)
            self.addItem(it)
            self._fixos.append(it)

    def definir_modo_mestre(self, ligado: bool, mestre: Slide | None = None) -> None:
        """Enters/leaves editing of a master. When entering, edits what applies to the current slide: the master of its layout
        (if the layout has its own, like the template's title slide) or the general master; `mestre` chooses another one."""
        if ligado == self.modo_mestre:
            return
        self.terminar_edicao()
        a = self.doc.apres
        self.modo_mestre = ligado
        if ligado:
            alvo = mestre or a.mestre_de(self.doc.slide_atual) or a.mestre
            self.mostrar_slide(alvo)
        else:
            self.mostrar_slide(self.doc.slide_atual)
        self.modo_mestre_mudou.emit(ligado)

    def trocar_mestre(self, mestre: Slide) -> None:
        """Already editing a master: switches to editing another one (the general one or a layout's)."""
        if not self.modo_mestre or mestre is self.slide:
            return
        self.terminar_edicao()
        self.mostrar_slide(mestre)
        self.modo_mestre_mudou.emit(True)

    def descricao_do_mestre(self) -> str:
        par = self.doc.apres.estilo_do_mestre(self.slide) if self.slide is not None else None
        if par:
            return tr("MESTRE DO ESTILO «{nome}» — aparece só nos slides com esse estilo", nome=par[1].nome)
        return tr("SLIDE MESTRE — o que você colocar aqui aparece em todos os slides")

    def _ao_atual_mudar(self, _i: int) -> None:
        if self.modo_mestre:                 # choosing another slide leaves master editing
            self.modo_mestre = False
            self.modo_mestre_mudou.emit(False)
        self.mostrar_slide(self.doc.slide_atual)

    # ------------------------------------------------- groups and selection frame
    def _ao_mudar_selecao(self) -> None:
        self._expandir_grupos()
        self._atualizar_moldura()

    def _expandir_grupos(self) -> None:
        """Selecting a member of a group selects the whole group (except Alt+click)."""
        if self._expandindo or self._parcial or self.slide is None:
            return
        grupos = {O.grupo_de(o) for o in self.objetos_selecionados()} - {None}
        if not grupos:
            return
        self._expandindo = True
        try:
            for it in self._itens_objeto():
                if O.grupo_de(it.obj) in grupos and not it.isSelected():
                    it.setSelected(True)
        finally:
            self._expandindo = False

    def _atualizar_moldura(self) -> None:
        sel = self.objetos_selecionados()
        if len(sel) >= 2 and self.editor is None:
            x0, y0, x1, y1 = O.bbox_de(sel)
            self._moldura.travada = any(travado(o) for o in sel)
            self._moldura.definir(QRectF(x0, y0, x1 - x0, y1 - y0))
        else:
            self._moldura.definir(None)

    def _atualizar_moldura_viva(self) -> None:
        if not self._moldura.em_uso():      # while a handle of the frame is dragged it stays still
            self._atualizar_moldura()

    # ------------------------------------------------------- guias inteligentes
    def limpar_guias(self) -> None:
        for g in self._guias:
            self.removeItem(g)
        self._guias = []

    def _na_grade(self, v: float) -> float:
        return round(v / self.grade_passo) * self.grade_passo

    def aplicar_encaixe(self, objs: list[Objeto], bbox: tuple, dx: float, dy: float) -> tuple[float, float]:
        """Adjusts the offset (dx, dy) so the selection "sticks" to edges/centers of other
        objects and of the slide, and draws the magenta guides. `bbox` = box of the selection before moving.
        With "snap to grid" the top-left corner of the selection goes to the nearest grid point instead."""
        self.limpar_guias()
        if self.grade_encaixe and self.grade_passo > 0:
            return self._na_grade(bbox[0] + dx) - bbox[0], self._na_grade(bbox[1] + dy) - bbox[1]
        if not self.guias_ativas or self.slide is None:
            return dx, dy
        a = self.doc.apres
        ids = {o.id for o in objs}
        outros = [O.bbox_visual(o) for o in self.slide.objetos if o.id not in ids]
        slide_caixa = (0.0, 0.0, a.largura, a.altura)
        alvos_x = [(v, None) for v in (0.0, a.largura / 2, a.largura)]
        alvos_y = [(v, None) for v in (0.0, a.altura / 2, a.altura)]
        for c in outros:
            alvos_x += [(c[0], c), ((c[0] + c[2]) / 2, c), (c[2], c)]
            alvos_y += [(c[1], c), ((c[1] + c[3]) / 2, c), (c[3], c)]
        tol = LIMITE_ENCAIXE_PX / self._escala_vista()

        def caracteristicas(c0, c1, d):     # start, middle and end of the selection, already moved
            return [c0 + d, (c0 + c1) / 2 + d, c1 + d]

        def melhor(feats, alvos):
            m = None
            for f in feats:
                for t, _ in alvos:
                    if abs(t - f) <= tol and (m is None or abs(t - f) < abs(m)):
                        m = t - f
            return m

        mx = melhor(caracteristicas(bbox[0], bbox[2], dx), alvos_x)
        dx += mx or 0.0
        my = melhor(caracteristicas(bbox[1], bbox[3], dy), alvos_y)
        dy += my or 0.0
        fb = (bbox[0] + dx, bbox[1] + dy, bbox[2] + dx, bbox[3] + dy)
        pen = QPen(COR_GUIA, 1)
        pen.setCosmetic(True)

        def linha(x1, y1, x2, y2):
            g = QGraphicsLineItem(x1, y1, x2, y2)
            g.setPen(pen)
            g.setZValue(1e6)
            self.addItem(g)
            self._guias.append(g)

        for f in caracteristicas(fb[0], fb[2], 0.0):
            for t, c in alvos_x:
                if abs(t - f) < 0.5:
                    ref = c or slide_caixa
                    linha(t, min(fb[1], ref[1]), t, max(fb[3], ref[3]))
        for f in caracteristicas(fb[1], fb[3], 0.0):
            for t, c in alvos_y:
                if abs(t - f) < 0.5:
                    ref = c or slide_caixa
                    linha(min(fb[0], ref[0]), t, max(fb[2], ref[2]), t)
        return dx, dy

    def encaixar_ponto(self, p: QPointF, ids: set, em_x: bool = True, em_y: bool = True) -> QPointF:
        """Snaps a point (the edge being stretched, the corner being created...) to the guides:
        edges and centers of the slide and of the other objects. After applying the new geometry, call
        `desenhar_guias_pendentes` to show the lines."""
        self.limpar_guias()
        self._guias_pendentes = []
        if self.grade_encaixe and self.grade_passo > 0:
            return QPointF(self._na_grade(p.x()) if em_x else p.x(), self._na_grade(p.y()) if em_y else p.y())
        if not self.guias_ativas or self.slide is None or not (em_x or em_y):
            return p
        a = self.doc.apres
        slide_caixa = (0.0, 0.0, a.largura, a.altura)
        outros = [O.bbox_visual(o) for o in self.slide.objetos if o.id not in ids]
        tol = LIMITE_ENCAIXE_PX / self._escala_vista()

        def mais_perto(valor, alvos):        # [(position, reference box)] -> (position, box) or None
            m = None
            for t, c in alvos:
                if abs(t - valor) <= tol and (m is None or abs(t - valor) < abs(m[0] - valor)):
                    m = (t, c)
            return m

        x, y = p.x(), p.y()
        if em_x:
            alvos = [(v, slide_caixa) for v in (0.0, a.largura / 2, a.largura)]
            for c in outros:
                alvos += [(c[0], c), ((c[0] + c[2]) / 2, c), (c[2], c)]
            m = mais_perto(x, alvos)
            if m:
                x = m[0]
                self._guias_pendentes.append(("x", m[0], m[1]))
        if em_y:
            alvos = [(v, slide_caixa) for v in (0.0, a.altura / 2, a.altura)]
            for c in outros:
                alvos += [(c[1], c), ((c[1] + c[3]) / 2, c), (c[3], c)]
            m = mais_perto(y, alvos)
            if m:
                y = m[0]
                self._guias_pendentes.append(("y", m[0], m[1]))
        return QPointF(x, y)

    def desenhar_guias_pendentes(self, caixa: tuple) -> None:
        """Draws the guide lines found by `encaixar_ponto`, extended to cover `caixa`
        (x0, y0, x1, y1: what is being stretched/created) and the reference object."""
        pen = QPen(COR_GUIA, 1)
        pen.setCosmetic(True)
        for eixo, t, ref in self._guias_pendentes:
            if eixo == "x":
                g = QGraphicsLineItem(t, min(caixa[1], ref[1]), t, max(caixa[3], ref[3]))
            else:
                g = QGraphicsLineItem(min(caixa[0], ref[0]), t, max(caixa[2], ref[2]), t)
            g.setPen(pen)
            g.setZValue(1e6)
            self.addItem(g)
            self._guias.append(g)
        self._guias_pendentes = []

    def _acompanhar_conectores_vivo(self) -> None:
        """While objects are dragged, the lines attached to them follow (the selected ones are being moved by hand)."""
        if self.slide is None:
            return
        sel = {o.id for o in self.objetos_selecionados()}
        guardados = {}
        for o in self.slide.objetos:                       # the selected lines are not touched now
            if o.id in sel and o.tipo == "caminho":
                guardados[o.id] = (o.props.pop("liga_ini", None), o.props.pop("liga_fim", None))
        try:
            mudaram = conectores.atualizar(self.slide)
        finally:
            for o in self.slide.objetos:
                if o.id in guardados:
                    ini, fim = guardados[o.id]
                    if ini is not None:
                        o.props["liga_ini"] = ini
                    if fim is not None:
                        o.props["liga_fim"] = fim
        for o in mudaram:
            it = self._item_de(o)
            if it is not None:
                it.sincronizar()

    def _tolerancia_conexao(self) -> float:
        return 14.0 / self._escala_vista()

    def _ao_geometria_viva(self) -> None:
        # the width of a text box changed: asks for the new LaTeX (with a delay)
        for o in self.objetos_selecionados():
            if tem_texto(o):
                self.doc.textos.consultar(o, ESPERA_ARRASTO_MS)

    # ------------------------------------------------------ text editing
    def iniciar_edicao(self, obj: Objeto, recem_criado: bool = False) -> None:
        self.terminar_edicao()
        item = self._item_de(obj)
        if item is None or not tem_texto(obj):
            return
        self.selecionar([obj])
        item.editando = True
        item.update()
        self._recem_criado = recem_criado
        self.editor = EditorTexto(item, obj)
        self.editor.formato_mudou.connect(self.formato_mudou)
        self.editor.encerrar.connect(lambda _ok: self.terminar_edicao())
        self.setFocusItem(self.editor)
        self.edicao_mudou.emit()
        self.formato_mudou.emit()

    def iniciar_edicao_celula(self, tab: Objeto, r: int, c: int) -> None:
        """Edits the text of cell (r, c) of a table, directly on the slide."""
        self.terminar_edicao()
        item = self._item_de(tab)
        if item is None:
            return
        self.selecionar([tab])
        hs = servico_texto.alturas_da_tabela(tab)
        x, y, _w, _h = tabela.retangulo(tab, hs, r, c)
        idx = tabela.indice(tab, r, c)
        item.editando = True
        item.celula_editando = idx
        item.update()
        self._celula = (tab, idx)
        self.editor = EditorTexto(item, tabela.celula_obj(tab, r, c))
        self.editor.celula_tabela = True
        self.editor.area_celula = (x + tabela.margem(tab), y + tabela.margem(tab), _h - 2 * tabela.margem(tab))
        self.editor._reposicionar()
        self.editor.navegar.connect(self._navegar_celula)
        self.editor.formato_mudou.connect(self.formato_mudou)
        self.editor.encerrar.connect(lambda _ok: self.terminar_edicao())
        self.setFocusItem(self.editor)
        self.edicao_mudou.emit()
        self.formato_mudou.emit()

    def iniciar_edicao_legenda(self, dono: Objeto) -> None:
        """Edits the caption text of object `dono` directly on the slide (the "Figure 1:" label shows along)."""
        self.terminar_edicao()
        if self.slide is None:
            return
        numeros = elementos_auto.numeros_de_legenda(self.doc.apres)
        leg = elementos_auto.objeto_legenda(self.doc.apres, dono, numeros.get(dono.id))
        if leg is None:                                        # empty caption (no text and no number): starts from scratch
            cfg = elementos_auto.legenda_de(dono)
            if cfg is None:
                return
            leg = elementos_auto.Objeto("texto", dono.x, dono.y + dono.h + 6, max(40.0, dono.w), 30.0, 0.0,
                                        T.props_texto_padrao(""), id=f"leg:{dono.id}")
        item = next((i for i in self._fixos if getattr(i, "dono", None) is dono), None)
        if item is None:
            return
        self.selecionar([dono])
        item.oculto = True
        item.update()
        self._legenda_ed = (dono, elementos_auto.rotulo_da_legenda(dono, numeros.get(dono.id), self.doc.apres.tema.idioma), item)
        self.editor = EditorTexto(item, leg)
        self.editor.setPos(leg.x, leg.y)
        self.editor.encerrar.connect(lambda _ok: self.terminar_edicao())
        self.editor.formato_mudou.connect(self.formato_mudou)
        self.setFocusItem(self.editor)
        self.edicao_mudou.emit()
        self.formato_mudou.emit()

    def _navegar_celula(self, passo: int) -> None:
        """Tab / Shift+Tab: goes to the next/previous cell (wraps around at the ends)."""
        if self._celula is None:
            return
        tab, idx = self._celula
        n = tabela.n_linhas(tab) * tabela.n_colunas(tab)
        if passo > 0 and idx == n - 1:                     # Tab on the last cell: adds a row
            self.terminar_edicao()
            antes = tab.estado()
            tabela.adicionar_linha(tab)
            self.doc.alterar_objetos(self.slide, [tab], [antes], [tab.estado()], tr("Adicionar linha"))
            self.iniciar_edicao_celula(tab, tabela.n_linhas(tab) - 1, 0)
            return
        novo = (idx + passo) % n
        while tabela.coberta(tab, novo // tabela.n_colunas(tab), novo % tabela.n_colunas(tab)):   # skips the hidden ones
            novo = (novo + passo) % n
        self.terminar_edicao()
        self.iniciar_edicao_celula(tab, novo // tabela.n_colunas(tab), novo % tabela.n_colunas(tab))

    def terminar_edicao(self) -> None:
        """Confirms the typed text (becomes an undo step)."""
        ed = self.editor
        if ed is None:
            return
        self.editor = None
        if self._legenda_ed is not None:                   # caption text of a figure/table
            dono, rotulo, item = self._legenda_ed
            self._legenda_ed = None
            texto, mudou = T.texto_plano(ed.paragrafos()), ed.mudou()
            ed.setParentItem(None)
            self.removeItem(ed)
            item.oculto = False
            item.update()
            if mudou:
                if rotulo and texto.startswith(rotulo):
                    texto = texto[len(rotulo):]
                elif rotulo and texto.startswith(rotulo.rstrip(": ")):
                    texto = texto[len(rotulo.rstrip(": ")):].lstrip(": ")
                antes, depois = dono.estado(), dono.estado()
                depois["props"]["legenda"] = {**elementos_auto.LEGENDA_PADRAO, **(depois["props"].get("legenda") or {}),
                                              "texto": texto.strip()}
                self.doc.alterar_objetos(self.slide, [dono], [antes], [depois], tr("Editar legenda"))
            self.edicao_mudou.emit()
            self.formato_mudou.emit()
            return
        if self._celula is not None:                       # text of a table cell
            tab, idx = self._celula
            self._celula = None
            novos, mudou = ed.paragrafos(), ed.mudou()
            ed.setParentItem(None)
            self.removeItem(ed)
            item = self._item_de(tab)
            if item is not None:
                item.editando = False
                item.celula_editando = None
                item.update()
            if mudou:
                antes, depois = tab.estado(), tab.estado()
                depois["props"]["celulas"][idx]["paragrafos"] = novos
                self.doc.alterar_objetos(self.slide, [tab], [antes], [depois], tr("Editar célula"))
            self.edicao_mudou.emit()
            self.formato_mudou.emit()
            return
        obj = ed.obj
        novos = ed.paragrafos()
        mudou = ed.mudou()
        ed.setParentItem(None)
        self.removeItem(ed)
        item = self._item_de(obj)
        if item is not None:
            item.editando = False
            item.update()
        criado, self._recem_criado = self._recem_criado, False
        if criado and T.esta_vazio(novos):
            self.doc.undo_stack.undo()          # new, empty box: discards it
        elif mudou:
            antes = obj.estado()
            depois = obj.estado()
            depois["props"]["paragrafos"] = novos
            self.doc.alterar_objetos(self.slide, [obj], [antes], [depois], tr("Editar texto"))
        self.edicao_mudou.emit()
        self.formato_mudou.emit()
        if mudou and not T.esta_vazio(novos):
            self.texto_confirmado.emit(obj)

    def sincronizar(self) -> None:
        """Updates the items to reflect the model, keeping the selection."""
        if self.slide is None:
            return
        self.doc.atualizar_textos(self.slide)   # asks for LaTeX and adjusts the height of the boxes
        existentes = {it.obj.id: it for it in self._itens_objeto()}
        ids = set()
        for z, o in enumerate(self.slide.objetos):
            ids.add(o.id)
            it = existentes.get(o.id)
            if it is None or it.obj is not o:
                if it is not None:
                    self.removeItem(it)
                it = ItemObjeto(o)
                self.addItem(it)
            else:
                it.sincronizar()
            it.setZValue(z)
        for oid, it in existentes.items():
            if oid not in ids:
                self.removeItem(it)
        self._sincronizar_fixos()
        self._sincronizar_rotulos_animacao()

    def _ao_quadro_gif(self, caminho: str) -> None:
        """An animated GIF changed frame: repaints only the items that show it."""
        for it in self.items():
            o = getattr(it, "obj", None)
            if o is not None and o.tipo == "imagem" and o.props.get("arquivo") == caminho:
                it.update()

    # ------------------------------------------------------------ animations
    def mostrar_rotulos_animacao(self, ligado: bool) -> None:
        self.rotulos_animacao = bool(ligado)
        self._sincronizar_rotulos_animacao()

    def _ao_animacoes_mudarem(self, slide: Slide) -> None:
        if slide is self.slide:
            self._sincronizar_rotulos_animacao()

    def _sincronizar_rotulos_animacao(self) -> None:
        for it in self._rotulos_anim:
            self.removeItem(it)
        self._rotulos_anim = []
        if not self.rotulos_animacao or self.slide is None or self.modo_mestre:
            return
        itens = {it.obj.id: it for it in self._itens_objeto()}
        for oid, partes in animacoes.rotulos(self.slide).items():
            if oid in itens:
                r = RotuloAnimacao(partes)
                r.dono = itens[oid]
                r.setZValue(100000)
                self.addItem(r)
                self._rotulos_anim.append(r)
        self._posicionar_rotulos_animacao()

    def _posicionar_rotulos_animacao(self) -> None:
        for r in self._rotulos_anim:
            r.setPos(r.dono.mapToScene(QPointF(0, 0)))     # top-left corner of the object (follows the drag)

    def objetos_selecionados(self) -> list[Objeto]:
        itens = sorted(self.selectedItems(), key=lambda i: i.zValue())
        return [i.obj for i in itens if isinstance(i, ItemObjeto)]

    def selecionar(self, objetos: list[Objeto]) -> None:
        ids = {o.id for o in objetos}
        self._parcial = False
        self.clearSelection()
        for it in self._itens_objeto():
            it.setSelected(it.obj.id in ids)

    # --------------------------------------------------------------- fundo
    def _mostrar_conexoes(self) -> bool:
        """Connection points show while drawing a line/arrow or dragging the end of one."""
        if self.ferramenta in FERRAMENTAS_RETA:
            return True
        return bool(self.alca_ativa and self.alca_ativa.startswith("v"))

    def drawForeground(self, p: QPainter, rect: QRectF) -> None:
        """The grid (only in the editor), over the slide; and the connection points for lines."""
        if self._mostrar_conexoes() and self.slide is not None:
            esc = self._escala_vista()
            p.setPen(QPen(COR_SELECAO, 1.2 / esc))
            p.setBrush(QColor(255, 255, 255, 220))
            r = 4.0 / esc
            for o in self.slide.objetos:
                if o.tipo in conectores.LIGAVEIS:
                    for x, y in conectores.pontos_de_conexao(o).values():
                        p.drawEllipse(QPointF(x, y), r, r)
        if not self.grade_visivel or self.grade_passo <= 0:
            return
        a = self.doc.apres
        pen = QPen(QColor(120, 120, 120, 70), 1)
        pen.setCosmetic(True)
        p.setPen(pen)
        passo = self.grade_passo
        x = passo
        while x < a.largura:
            p.drawLine(QPointF(x, 0), QPointF(x, a.altura))
            x += passo
        y = passo
        while y < a.altura:
            p.drawLine(QPointF(0, y), QPointF(a.largura, y))
            y += passo

    def definir_grade(self, visivel: bool | None = None, encaixe: bool | None = None, passo: float | None = None) -> None:
        if visivel is not None:
            self.grade_visivel = visivel
        if encaixe is not None:
            self.grade_encaixe = encaixe
        if passo is not None and passo > 0:
            self.grade_passo = float(passo)
        self.update()

    def drawBackground(self, p: QPainter, rect: QRectF) -> None:
        p.fillRect(rect, self.cor_fundo)
        a = self.doc.apres
        slide = QRectF(0, 0, a.largura, a.altura)
        p.fillRect(slide.translated(0, 3), QColor(0, 0, 0, 45))  # sombra leve
        p.fillRect(slide, QColor(a.fundo_de(self.slide)) if self.slide is not None else QColor("white"))
        if self.modo_mestre:       # visual warning: what is drawn here appears on EVERY slide
            pen = QPen(QColor("#f9a825"), 3)
            pen.setCosmetic(True)
            p.setPen(pen)
            p.setBrush(Qt.NoBrush)
            p.drawRect(slide)
            p.setPen(QColor("#f9a825"))
            f = p.font()
            f.setPixelSize(18)
            f.setBold(True)
            p.setFont(f)
            p.drawText(QRectF(0, -34, a.largura, 28), int(Qt.AlignLeft | Qt.AlignVCenter),
                       self.descricao_do_mestre())

    # --------------------------------------------------------------- mouse
    def mousePressEvent(self, ev) -> None:
        if self.editor is not None:
            alvo = self.itemAt(ev.scenePos(), QTransform())
            pai = self.editor.parentItem()
            if self._celula is not None and alvo is pai:        # another cell of the same table
                tab = self._celula[0]
                hs = servico_texto.alturas_da_tabela(tab)
                pos = pai.mapFromScene(ev.scenePos())
                rc = tabela.celula_em(tab, hs, pos.x(), pos.y())
                if rc is not None and tabela.indice(tab, *rc) != self._celula[1]:
                    self.terminar_edicao()
                    self.iniciar_edicao_celula(tab, *rc)
                ev.accept()
                return
            if alvo is pai and getattr(pai, "_alca_em", None) and pai._alca_em(pai.mapFromScene(ev.scenePos())):
                self.terminar_edicao()                      # resize/rotate handle: leaves editing and continues normally
            elif alvo is self.editor or alvo is pai or self.editor.isAncestorOf(alvo):
                super().mousePressEvent(ev) if alvo is not pai else ev.accept()
                return
            self.terminar_edicao()   # clicked outside: ends editing and continues normally
        if self.ferramenta != "selecionar" and ev.button() == Qt.LeftButton:
            if self.ferramenta in FERRAMENTAS_PONTOS:       # polygon/curve: one click per point
                self._clicou_ponto(ev.scenePos())
                ev.accept()
                return
            self._inicio = self.encaixar_ponto(ev.scenePos(), set())       # the starting corner also snaps
            self._guias_pendentes = []
            self.limpar_guias()
            pen = QPen(COR_SELECAO, 1.5, Qt.DashLine)
            pen.setCosmetic(True)
            self._previa = QGraphicsLineItem() if self.ferramenta in FERRAMENTAS_RETA else QGraphicsRectItem()
            self._previa.setPen(pen)
            self._previa.setZValue(1e6)
            self.addItem(self._previa)
            ev.accept()
            return
        self._parcial = bool(ev.modifiers() & Qt.AltModifier)   # Alt+click: one member of the group
        super().mousePressEvent(ev)
        # keeps the state before any drag, to create the "undo"
        self._antes = {i.obj.id: (i.obj, i.obj.estado())
                       for i in self.selectedItems() if isinstance(i, ItemObjeto)}

    def mouseMoveEvent(self, ev) -> None:
        if self._pts_criacao:
            self._atualizar_previa_pontos(ev.scenePos())
            ev.accept()
            return
        if self._previa is not None:
            shift = bool(ev.modifiers() & Qt.ShiftModifier)
            fim = ev.scenePos()
            if shift:                                  # Shift locks angle/proportions: no snapping
                self.limpar_guias()
            else:
                fim = self.encaixar_ponto(fim, set())
                a, b = self._inicio, fim
                self.desenhar_guias_pendentes((min(a.x(), b.x()), min(a.y(), b.y()), max(a.x(), b.x()), max(a.y(), b.y())))
            if isinstance(self._previa, QGraphicsLineItem):
                p2 = self._ponto_da_reta(self._inicio, fim, shift)
                self._previa.setLine(self._inicio.x(), self._inicio.y(), p2.x(), p2.y())
            else:
                self._previa.setRect(self._retangulo_do_arraste(self._inicio, fim, shift))
            ev.accept()
            return
        super().mouseMoveEvent(ev)

    def mouseReleaseEvent(self, ev) -> None:
        if self._pts_criacao:
            ev.accept()
            return
        if self._previa is not None:
            shift = bool(ev.modifiers() & Qt.ShiftModifier)
            fim = ev.scenePos() if shift else self.encaixar_ponto(ev.scenePos(), set())
            self.limpar_guias()
            self._guias_pendentes = []
            reta = isinstance(self._previa, QGraphicsLineItem)
            self.removeItem(self._previa)
            self._previa = None
            if reta:
                self._criar_reta(self._inicio, self._ponto_da_reta(self._inicio, fim, shift))
            else:
                self._criar_objeto(self._retangulo_do_arraste(self._inicio, fim, shift), self._inicio)
            ev.accept()
            return
        super().mouseReleaseEvent(ev)
        self._confirmar_alteracao()
        self._atualizar_moldura()

    def mouseDoubleClickEvent(self, ev) -> None:
        if self._pts_criacao and ev.button() == Qt.LeftButton:   # double click finishes the path
            self._concluir_pontos()
            ev.accept()
            return
        if ev.button() == Qt.LeftButton and self._numero_em(ev.scenePos()):
            self.numero_duplo_clique.emit()
            ev.accept()
            return
        super().mouseDoubleClickEvent(ev)

    def _numero_em(self, pos: QPointF) -> bool:
        """Is the point on the slide number (and not on top of a slide object)?"""
        if self.slide is None or self.modo_mestre:
            return False
        if any(isinstance(i, (ItemObjeto, ItemLegenda, MolduraSelecao)) for i in self.items(pos)):
            return False
        num = elementos_auto.objeto_numero(self.doc.apres, self.slide)
        return num is not None and QRectF(num.x, num.y, num.w, max(num.h, 12.0)).contains(pos)

    @staticmethod
    def _retangulo_do_arraste(a: QPointF, b: QPointF, quadrado: bool) -> QRectF:
        if quadrado:    # Shift: equal sides (circle, square), growing towards where the mouse went
            lado = max(abs(b.x() - a.x()), abs(b.y() - a.y()))
            b = QPointF(a.x() + math.copysign(lado, b.x() - a.x() or 1),
                        a.y() + math.copysign(lado, b.y() - a.y() or 1))
        return QRectF(a, b).normalized()

    @staticmethod
    def _ponto_da_reta(a: QPointF, b: QPointF, travar_angulo: bool) -> QPointF:
        if not travar_angulo:
            return b
        ang = round(math.atan2(b.y() - a.y(), b.x() - a.x()) / math.radians(15)) * math.radians(15)
        d = math.hypot(b.x() - a.x(), b.y() - a.y())
        return QPointF(a.x() + d * math.cos(ang), a.y() + d * math.sin(ang))

    def _criar_objeto(self, r: QRectF, clique: QPointF) -> None:
        tipo = self.ferramenta
        tema = self.doc.apres.tema            # default font and colors of the presentation theme
        if r.width() < 8 and r.height() < 8:  # only clicked: uses the default size
            obj = Objeto.novo(tipo, clique.x(), clique.y(), tema=tema)
        else:
            obj = Objeto.novo(tipo, r.x(), r.y(), max(r.width(), TAM_MIN), max(r.height(), TAM_MIN), tema=tema)
        self.doc.adicionar_objetos(self.slide, [obj], tr("Inserir {v1}", v1=nome_do_objeto(obj).lower()))
        self.selecionar([obj])
        self.ferramenta_concluida.emit()
        if tipo == "texto":      # already opens for typing
            self.iniciar_edicao(obj, recem_criado=True)

    # ------------------------------------------------ lines, arrows, polygons, curves
    def _novo_caminho(self, visuais: list, fechado: bool, curva: bool, ini: str = "nenhuma",
                      fim: str = "nenhuma") -> Objeto:
        x, y, w, h, frac = G.caixa_dos_pontos(visuais, (0.0, 0.0), 0.0)
        tema = self.doc.apres.tema
        estilo = {} if fechado else {"preenchimento": "", "contorno": tema.cor_linha, "espessura": 3.0}
        return Objeto.novo("caminho", x, y, w, h, tema=tema, pontos=frac, fechado=fechado, curva=curva,
                           seta_ini=ini, seta_fim=fim, **estilo)

    def _criar_reta(self, a: QPointF, b: QPointF) -> None:
        if math.hypot(b.x() - a.x(), b.y() - a.y()) < 6:      # only clicked: default horizontal line
            b = QPointF(a.x() + 200, a.y())
        ini, fim = FERRAMENTAS_RETA[self.ferramenta]
        obj = self._novo_caminho([(a.x(), a.y()), (b.x(), b.y())], False, False, ini, fim)
        tol = self._tolerancia_conexao()                   # ends near a connection point get attached to it
        for qual in ("ini", "fim"):
            conectores.ligar_extremo(self.slide, obj, qual, tol)
        conectores.atualizar(Slide([*self.slide.objetos, obj]))
        self.doc.adicionar_objetos(self.slide, [obj], tr("Inserir {v1}", v1=nome_do_objeto(obj).lower()))
        self.selecionar([obj])
        self.ferramenta_concluida.emit()

    def _clicou_ponto(self, pos: QPointF) -> None:
        pts = self._pts_criacao
        if (self.ferramenta == "poligono" and len(pts) >= 3
                and math.hypot(pos.x() - pts[0].x(), pos.y() - pts[0].y()) < 12 / self._escala_vista()):
            self._concluir_pontos()                           # clicked the first point: closes
            return
        if not pts or math.hypot(pos.x() - pts[-1].x(), pos.y() - pts[-1].y()) > 1.0:
            pts.append(pos)
        self._atualizar_previa_pontos(pos)

    def _escala_vista(self) -> float:
        v = self.views()
        return v[0].transform().m11() if v else 1.0

    def _atualizar_previa_pontos(self, cursor: QPointF) -> None:
        if self._previa_pontos is None:
            self._previa_pontos = QGraphicsPathItem()
            pen = QPen(COR_SELECAO, 1.5, Qt.DashLine)
            pen.setCosmetic(True)
            self._previa_pontos.setPen(pen)
            self._previa_pontos.setZValue(1e6)
            self.addItem(self._previa_pontos)
        pts = [(p.x(), p.y()) for p in self._pts_criacao] + [(cursor.x(), cursor.y())]
        self._previa_pontos.setPath(caminho_qt(pts, False, self.ferramenta == "curva" and len(pts) > 2))

    def _concluir_pontos(self) -> None:
        pts = [(p.x(), p.y()) for p in self._pts_criacao]
        poligono = self.ferramenta == "poligono"
        self.cancelar_criacao()
        if len(pts) < (3 if poligono else 2):
            self.ferramenta_concluida.emit()                  # too few points: discards
            return
        obj = self._novo_caminho(pts, fechado=poligono, curva=not poligono)
        self.doc.adicionar_objetos(self.slide, [obj], tr("Inserir {v1}", v1=nome_do_objeto(obj).lower()))
        self.selecionar([obj])
        self.ferramenta_concluida.emit()

    def cancelar_criacao(self) -> None:
        """Discards a polygon/curve that was being drawn."""
        self._pts_criacao = []
        if self._previa_pontos is not None:
            self.removeItem(self._previa_pontos)
            self._previa_pontos = None

    def _ajustar_conexoes(self, objs: list, antes: list, alca: str | None) -> None:
        """After dragging: an end of a line dragged by its handle attaches to the nearest connection point (or lets
        go); a line moved on its own lets go of the objects that stayed where they were."""
        movidos = {o.id for o, a in zip(objs, antes) if (o.x, o.y, o.w, o.h, o.rotacao) != (a["x"], a["y"], a["w"], a["h"], a["rotacao"])}
        for o, a in zip(objs, antes):
            if not conectores.eh_conectavel(o) or o.id not in movidos:
                continue
            if alca and alca.startswith("v") and len(objs) == 1:
                qual = "ini" if alca == "v0" else "fim"
                conectores.ligar_extremo(self.slide, o, qual, self._tolerancia_conexao())
                fim = conectores.ponto_ligado(self.slide, o.props.get("liga_" + qual))
                if fim is not None:                         # snaps exactly onto the point
                    x, y, w, h, frac = conectores.geometria_com_extremos(
                        o, fim if qual == "ini" else None, fim if qual == "fim" else None)
                    o.x, o.y, o.w, o.h, o.rotacao = x, y, w, h, 0.0
                    o.props["pontos"] = [list(p) for p in frac]
            elif not alca:                                  # the whole line was dragged
                for qual in ("ini", "fim"):
                    liga = o.props.get("liga_" + qual)
                    if isinstance(liga, dict) and liga.get("obj") not in movidos:
                        o.props.pop("liga_" + qual, None)
            self._item_de(o).sincronizar() if self._item_de(o) is not None else None

    def _confirmar_alteracao(self) -> None:
        """If something was moved/resized/rotated, records it in the undo."""
        if not self._antes:
            return
        objs = [o for o, _ in self._antes.values()]
        antes = [e for _, e in self._antes.values()]
        self._ajustar_conexoes(objs, antes, self.alca_ativa)
        depois = [o.estado() for o in objs]
        self._antes = {}
        alca, self.alca_ativa = self.alca_ativa, None
        if alca and alca.startswith("v"):
            self.update()                     # (hides the connection points)
        if antes == depois:
            return
        if alca == "corte" or any(x["props"].get("recorte") != y["props"].get("recorte") for x, y in zip(antes, depois)):
            texto = "Cortar imagem"
        elif alca and alca.startswith("v"):
            texto = "Editar pontos"
        elif any(x["rotacao"] != y["rotacao"] for x, y in zip(antes, depois)):
            texto = "Girar"
        elif any((x["w"], x["h"]) != (y["w"], y["h"]) for x, y in zip(antes, depois)):
            texto = "Redimensionar"
        else:
            texto = "Mover"
        self.doc.alterar_objetos(self.slide, objs, antes, depois, tr(texto))

    # -------------------------------------------------------------- teclado
    def iniciar_corte(self, obj: Objeto) -> bool:
        """Enters the crop mode of image `obj` (double click on the image, or Format ▸ Crop image)."""
        if obj.tipo != "imagem":
            return False
        self.terminar_edicao()
        self.selecionar([obj])
        item = self._item_de(obj)
        if item is None:
            return False
        item.iniciar_corte()
        return True

    def terminar_corte(self) -> None:
        for it in self._itens_objeto():
            it.terminar_corte()
        self._atualizar_moldura()

    def em_corte(self) -> bool:
        return any(it.cortando for it in self._itens_objeto())

    def keyPressEvent(self, ev) -> None:
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape) and self.em_corte():
            self.terminar_corte()                         # Enter/Esc finish the crop (what was cropped stays)
            ev.accept()
            return
        if self._pts_criacao and ev.key() in (Qt.Key_Return, Qt.Key_Enter):
            self._concluir_pontos()                       # Enter finishes the polygon/curve
            ev.accept()
            return
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self.editor is None:
            sel = self.objetos_selecionados()             # Enter on a selected shape/box: start typing
            if len(sel) == 1 and tem_texto(sel[0]):
                self.iniciar_edicao(sel[0])
                ev.accept()
                return
            if len(sel) == 1 and sel[0].tipo == "tabela":
                self.iniciar_edicao_celula(sel[0], 0, 0)
                ev.accept()
                return
        if ev.key() == Qt.Key_Escape:
            if self._pts_criacao:
                self.cancelar_criacao()
                self.ferramenta_concluida.emit()
                ev.accept()
                return
            for it in self._itens_objeto():               # Esc leaves "edit points" mode
                if it.editando_pontos:
                    it.editando_pontos = False
                    it.prepareGeometryChange()
                    it.update()
        passo = {Qt.Key_Left: (-1, 0), Qt.Key_Right: (1, 0),
                 Qt.Key_Up: (0, -1), Qt.Key_Down: (0, 1)}.get(ev.key())
        sel = [o for o in self.objetos_selecionados() if not travado(o)]
        if passo and sel and self.editor is None:
            k = 10.0 if ev.modifiers() & Qt.ShiftModifier else 1.0
            antes = [o.estado() for o in sel]
            for o in sel:
                o.x += passo[0] * k
                o.y += passo[1] * k
            self.doc.alterar_objetos(self.slide, sel, antes, [o.estado() for o in sel],
                                     tr("Mover"), ("setas", tuple(o.id for o in sel)))
            ev.accept()
            return
        super().keyPressEvent(ev)


class VisaoSlide(QGraphicsView):
    """Canvas view: zoom (Ctrl + wheel) and automatic fit to the window."""

    zoom_mudou = Signal(float)
    arquivos_soltos = Signal(list, QPointF)   # files dragged from Explorer + point on the slide

    def __init__(self, cena: CenaSlide) -> None:
        super().__init__(cena)
        self._cena = cena
        self._auto = True
        self.setAcceptDrops(True)
        self.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform
                            | QPainter.TextAntialiasing)
        self.setDragMode(QGraphicsView.RubberBandDrag)
        self.setTransformationAnchor(QGraphicsView.AnchorUnderMouse)
        self.setResizeAnchor(QGraphicsView.AnchorViewCenter)
        self.setViewportUpdateMode(QGraphicsView.FullViewportUpdate)
        self.setFrameShape(QGraphicsView.NoFrame)
        cena.ferramenta_concluida.connect(lambda: self.definir_ferramenta("selecionar"))

    # ---------------------------------------------- dragging files onto the slide
    def _aceita_arraste(self, ev) -> bool:
        from .inserir import arquivos_de_mime
        return bool(arquivos_de_mime(ev.mimeData()))

    def dragEnterEvent(self, ev) -> None:
        if self._aceita_arraste(ev):
            ev.acceptProposedAction()
        else:
            super().dragEnterEvent(ev)

    def dragMoveEvent(self, ev) -> None:
        if self._aceita_arraste(ev):
            ev.acceptProposedAction()
        else:
            super().dragMoveEvent(ev)

    def dropEvent(self, ev) -> None:
        from .inserir import arquivos_de_mime
        caminhos = arquivos_de_mime(ev.mimeData())
        if caminhos:
            ev.acceptProposedAction()
            self.arquivos_soltos.emit(caminhos, self.mapToScene(ev.position().toPoint()))
        else:
            super().dropEvent(ev)

    def definir_ferramenta(self, nome: str) -> None:
        self._cena.cancelar_criacao()
        self._cena.ferramenta = nome
        self._cena.update()                         # (connection points appear with the line tools)
        self.setCursor(Qt.ArrowCursor if nome == "selecionar" else Qt.CrossCursor)
        self.setDragMode(QGraphicsView.RubberBandDrag if nome == "selecionar"
                         else QGraphicsView.NoDrag)

    @property
    def zoom(self) -> float:
        return self.transform().m11()

    @property
    def ajustado(self) -> bool:
        """True while the slide is fitted to the window ("Fit" mode)."""
        return self._auto

    def definir_zoom(self, z: float) -> None:
        """Manual zoom (1.0 = 100%), keeping the center of the screen where it is."""
        z = min(8.0, max(0.1, z))
        centro = self.mapToScene(self.viewport().rect().center())
        self.resetTransform()
        self.scale(z, z)
        self._auto = False
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.centerOn(centro)
        self.zoom_mudou.emit(self.zoom)

    def ajustar(self) -> None:
        a = self._cena.doc.apres
        # no scroll bars while the whole slide fits in the window
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.fitInView(QRectF(-24, -24, a.largura + 48, a.altura + 48), Qt.KeepAspectRatio)
        self._auto = True
        self.zoom_mudou.emit(self.zoom)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        if self._auto:
            self.ajustar()

    def wheelEvent(self, ev) -> None:
        if ev.modifiers() & Qt.ControlModifier:
            fator = 1.15 if ev.angleDelta().y() > 0 else 1 / 1.15
            novo = min(8.0, max(0.1, self.zoom * fator))
            self.scale(novo / self.zoom, novo / self.zoom)
            self._auto = False
            self.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            self.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            self.zoom_mudou.emit(self.zoom)
            ev.accept()
        else:
            super().wheelEvent(ev)
