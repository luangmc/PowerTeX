"""Rulers (top and left of the slide), in pt, the same unit as the properties panel.

They follow the zoom and the scrolling of the view, and highlight where the selected objects are.
Only on screen: nothing of this goes to the PDF.
"""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import QGridLayout, QWidget

from . import organizar as O
from .idioma import tr

ESPESSURA = 20                       # ruler thickness in pixels
PASSOS = (5, 10, 20, 25, 50, 100, 200, 250, 500, 1000)


class Regua(QWidget):
    def __init__(self, visao, horizontal: bool) -> None:
        super().__init__()
        self.visao = visao
        self.horizontal = horizontal
        if horizontal:
            self.setFixedHeight(ESPESSURA)
        else:
            self.setFixedWidth(ESPESSURA)

    def _pos(self, valor: float) -> float:
        """Pixel (in this ruler) of slide coordinate `valor`."""
        vp = self.visao.viewport()
        p = self.visao.mapFromScene(QPointF(valor, valor))
        g = vp.mapTo(self.window(), p)
        local = self.mapFrom(self.window(), g)
        return float(local.x() if self.horizontal else local.y())

    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        pal = self.palette()
        fundo = pal.color(pal.ColorRole.Window)
        texto = pal.color(pal.ColorRole.WindowText)
        p.fillRect(self.rect(), fundo)
        cena = self.visao.scene()
        a = cena.doc.apres
        escala = self.visao.transform().m11() or 1.0
        # the slide area, lighter
        x0, x1 = self._pos(0.0), self._pos(a.largura if self.horizontal else a.altura)
        claro = QColor(pal.color(pal.ColorRole.Base))
        if self.horizontal:
            p.fillRect(QRectF(x0, 0, x1 - x0, self.height()), claro)
        else:
            p.fillRect(QRectF(0, x0, self.width(), x1 - x0), claro)
        # the selection, highlighted
        sel = cena.objetos_selecionados() if hasattr(cena, "objetos_selecionados") else []
        if sel:
            b = O.bbox_de(sel)
            s0, s1 = (b[0], b[2]) if self.horizontal else (b[1], b[3])
            cor = QColor("#1a73e8")
            cor.setAlpha(70)
            q0, q1 = self._pos(s0), self._pos(s1)
            if self.horizontal:
                p.fillRect(QRectF(q0, 0, q1 - q0, self.height()), cor)
            else:
                p.fillRect(QRectF(0, q0, self.width(), q1 - q0), cor)
        # ticks: a step that leaves ~60 px between the numbers
        passo = next((s for s in PASSOS if s * escala >= 60), PASSOS[-1])
        menor = passo / 5 if passo % 5 == 0 else passo / 2
        comprimento = self.width() if self.horizontal else self.height()
        v_ini = (-self._pos(0.0)) / escala
        v_fim = v_ini + comprimento / escala
        f = QFont(self.font())
        f.setPixelSize(9)
        p.setFont(f)
        p.setPen(QPen(texto, 1))
        k = int(v_ini // menor) - 1
        while k * menor <= v_fim + menor:
            v = k * menor
            px = self._pos(v)
            principal = abs(v / passo - round(v / passo)) < 1e-6
            t = ESPESSURA * (0.55 if principal else 0.25)
            if self.horizontal:
                p.drawLine(QPointF(px, ESPESSURA - t), QPointF(px, ESPESSURA))
                if principal:
                    p.drawText(QPointF(px + 2, 9), f"{v:g}")
            else:
                p.drawLine(QPointF(ESPESSURA - t, px), QPointF(ESPESSURA, px))
                if principal:
                    p.save()
                    p.translate(9, px - 2)
                    p.rotate(-90)
                    p.drawText(QPointF(0, 0), f"{v:g}")
                    p.restore()
            k += 1
        p.setPen(QPen(pal.color(pal.ColorRole.Mid), 1))
        if self.horizontal:
            p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        else:
            p.drawLine(self.width() - 1, 0, self.width() - 1, self.height())
        p.end()


class AreaComReguas(QWidget):
    """The view with a ruler on top and another on the left (`mostrar_reguas` turns them on/off)."""

    def __init__(self, visao) -> None:
        super().__init__()
        self.visao = visao
        self.regua_h = Regua(visao, True)
        self.regua_v = Regua(visao, False)
        self.canto = QWidget()
        self.canto.setFixedSize(ESPESSURA, ESPESSURA)
        lay = QGridLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.canto, 0, 0)
        lay.addWidget(self.regua_h, 0, 1)
        lay.addWidget(self.regua_v, 1, 0)
        lay.addWidget(visao, 1, 1)
        for barra in (visao.horizontalScrollBar(), visao.verticalScrollBar()):
            barra.valueChanged.connect(self.atualizar)
        visao.zoom_mudou.connect(self.atualizar)
        cena = visao.scene()
        cena.selectionChanged.connect(self.atualizar)
        cena.geometria_viva.connect(self.atualizar)
        cena.doc.slide_mudou.connect(self.atualizar)

    def atualizar(self, *_a) -> None:
        self.regua_h.update()
        self.regua_v.update()

    def definir_menu(self, acoes) -> None:
        """Actions shown when the rulers (or the corner between them) are right-clicked."""
        for w in (self.regua_h, self.regua_v, self.canto):
            w.setContextMenuPolicy(Qt.ActionsContextMenu)
            w.addActions(acoes)
            w.setToolTip(tr("Botão direito: ocultar a régua ou mostrar a grade"))

    def mostrar_reguas(self, ligar: bool) -> None:
        for w in (self.regua_h, self.regua_v, self.canto):
            w.setVisible(ligar)

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self.atualizar()
