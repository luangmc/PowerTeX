"""Grid view of the slides ("slide sorter"): every slide at once, in rows; drag to reorder.

Opened by View ▸ Grid view (it takes the place of the slide area). Double-click (or Enter) opens the slide in the
editor; Esc goes back. Hidden slides show faded, with the crossed-out eye, as in the slide panel.
"""

from __future__ import annotations

from PySide6.QtCore import QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QListView, QListWidget, QListWidgetItem, QStyle, QStyledItemDelegate

from .desenho import renderizar_slide
from .miniaturas import PAPEL_OCULTO, _olho_riscado

LARGURA = 240        # width of each slide in the grid (px)
LEGENDA = 22         # space for the number under the slide


class _Desenho(QStyledItemDelegate):
    def __init__(self, altura: int) -> None:
        super().__init__()
        self.altura = altura

    def sizeHint(self, option, index) -> QSize:
        return QSize(LARGURA + 24, self.altura + LEGENDA + 20)

    def paint(self, p: QPainter, option, index) -> None:
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = option.rect
        sel = bool(option.state & QStyle.State_Selected)
        img = QRect(r.left() + 12, r.top() + 8, LARGURA, self.altura)
        pm: QPixmap = index.data(Qt.DecorationRole)
        oculto = bool(index.data(PAPEL_OCULTO))
        if pm is not None:
            if oculto:
                p.setOpacity(0.35)
            p.drawPixmap(img, pm)
            p.setOpacity(1.0)
        p.setPen(QPen(QColor("#1a73e8") if sel else QColor(128, 128, 128, 120), 3 if sel else 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(img.adjusted(-1, -1, 1, 1))
        cor = option.palette.color(option.palette.ColorRole.Text)
        p.setPen(cor)
        legenda = QRect(img.left(), img.bottom() + 4, LARGURA, LEGENDA - 4)
        p.drawText(legenda, int(Qt.AlignHCenter | Qt.AlignVCenter), index.data(Qt.DisplayRole))
        if oculto:
            _olho_riscado(p, QRect(legenda.center().x() + 14, legenda.top(), 20, legenda.height()), cor)
        p.restore()


class GradeSlides(QListWidget):
    abrir_slide = Signal(int)       # double-click / Enter: open this slide in the editor
    voltar = Signal()               # Esc

    def __init__(self, doc) -> None:
        super().__init__()
        self.doc = doc
        altura = round(LARGURA * doc.apres.altura / doc.apres.largura)
        self.setItemDelegate(_Desenho(altura))
        self.setViewMode(QListView.IconMode)
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Snap)
        self.setUniformItemSizes(True)
        self.setSpacing(6)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        self.setDragDropMode(QAbstractItemView.InternalMove)
        self.setDefaultDropAction(Qt.MoveAction)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.itemDoubleClicked.connect(lambda it: self.abrir_slide.emit(self.row(it)))
        self._ativa = False
        self._timer = QTimer(self, singleShot=True, interval=150)
        self._timer.timeout.connect(self.reconstruir)
        doc.estrutura_mudou.connect(self._agendar)
        doc.slide_mudou.connect(self._agendar)

    def _agendar(self, *_a) -> None:
        if self._ativa:
            self._timer.start()

    def ativar(self, ligar: bool) -> None:
        self._ativa = ligar
        if ligar:
            self.reconstruir()
            self.setFocus()

    def reconstruir(self) -> None:
        apres = self.doc.apres
        self.clear()
        self.itemDelegate().altura = round(LARGURA * apres.altura / apres.largura)     # (another slide size)
        for i, s in enumerate(apres.slides):
            self.doc.atualizar_textos(s)
            it = QListWidgetItem(str(i + 1))
            it.setData(Qt.DecorationRole, renderizar_slide(s, apres, LARGURA * 2))
            it.setData(PAPEL_OCULTO, s.oculto)
            it.setFlags(it.flags() | Qt.ItemIsDragEnabled)
            self.addItem(it)
        if 0 <= self.doc.atual < self.count():
            self.setCurrentRow(self.doc.atual)

    def dropEvent(self, ev) -> None:
        """Drop = moves the slide in the presentation (one undo step); the grid is then redrawn."""
        de = self.currentRow()
        alvo = self.indexAt(ev.position().toPoint())
        para = alvo.row() if alvo.isValid() else self.count() - 1
        ev.setDropAction(Qt.IgnoreAction)
        ev.accept()
        if de >= 0 and para != de:
            self.doc.mover_slide(de, para)
            self.doc.definir_atual(para)
            QTimer.singleShot(0, self.reconstruir)

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key_Escape:
            self.voltar.emit()
            ev.accept()
            return
        if ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self.currentRow() >= 0:
            self.abrir_slide.emit(self.currentRow())
            ev.accept()
            return
        super().keyPressEvent(ev)
