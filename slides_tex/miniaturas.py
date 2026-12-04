"""Slide thumbnails panel (left column)."""

from __future__ import annotations

import json
import time

from PySide6.QtCore import QEvent, QMimeData, QPoint, QRect, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QDrag, QGuiApplication, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QListWidget, QListWidgetItem, QMenu,
                               QStyle, QStyledItemDelegate)

from .desenho import renderizar_slide
from .documento import Documento
from .modelo import Slide
from .idioma import tr

FORMATO_SLIDE = "application/x-slides-tex-slide"      # slide copied to the clipboard (works between windows/projects)
PASSO_ROLAGEM = 18                                     # pixels per mouse-wheel "click" (×3 lines = ~54 px per wheel step)
FORMATO_MOVER = "application/x-powertex-mover-slide"   # drag inside the panel (data = the dragged row)
COR_ARRASTO = QColor("#1a73e8")


def velocidade_rolagem(y: float, altura: float, restante: float, segundos: float) -> float:
    """Auto-scroll speed while dragging (pixels per 16 ms tick; < 0 = up, 0 = no scroll).

    It scrolls when the mouse is near the top/bottom edge (or past it): faster the closer to/further past the edge,
    the more there is still to scroll in that direction, and the longer the mouse stays there.
    """
    margem = max(30.0, min(90.0, altura * 0.18))
    if y < margem:
        frac, sinal = (margem - y) / margem, -1
    elif y > altura - margem:
        frac, sinal = (y - (altura - margem)) / margem, 1
    else:
        return 0.0
    if restante <= 0:
        return 0.0
    frac = min(frac, 2.0)
    maxima = 6.0 + min(44.0, restante / 50.0)            # long list = faster
    acelera = min(2.5, 1.0 + segundos / 1.2)               # holding at the edge speeds up
    return sinal * max(1.0, maxima * frac * frac * acelera / 2.0)

LARGURA_MINI = 190
NUMERO_LARGURA = 26   # column with the slide number, on the left


PAPEL_OCULTO = Qt.UserRole + 7          # item data: the slide is hidden


def _olho_riscado(p: QPainter, r: QRect, cor: QColor) -> None:
    """Small crossed-out eye (hidden slide) centered in `r`."""
    from PySide6.QtCore import QPointF, QRectF
    from PySide6.QtGui import QPainterPath
    cx, cy = r.center().x() + 0.5, r.center().y() + 0.5
    p.save()
    p.setPen(QPen(cor, 1.3))
    p.setBrush(Qt.NoBrush)
    olho = QPainterPath(QPointF(cx - 7, cy))
    olho.quadTo(QPointF(cx, cy - 7), QPointF(cx + 7, cy))
    olho.quadTo(QPointF(cx, cy + 7), QPointF(cx - 7, cy))
    p.drawPath(olho)
    p.drawEllipse(QRectF(cx - 2, cy - 2, 4, 4))
    p.drawLine(QPointF(cx - 6, cy + 5), QPointF(cx + 6, cy - 5))
    p.restore()


class _DesenhoMiniatura(QStyledItemDelegate):
    """Number on the left; thumbnail with a blue frame when selected."""

    def __init__(self, altura: int) -> None:
        super().__init__()
        self.altura = altura
        self.arrastada = -1          # row being dragged (drawn faded)

    def sizeHint(self, option, index) -> QSize:
        return QSize(NUMERO_LARGURA + LARGURA_MINI + 12, self.altura + 12)

    def paint(self, p: QPainter, option, index) -> None:
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        r = option.rect
        sel = bool(option.state & QStyle.State_Selected)
        pm: QPixmap = index.data(Qt.DecorationRole)
        miniatura = QRect(r.left() + NUMERO_LARGURA, r.top() + 6, LARGURA_MINI, self.altura)
        p.setPen(option.palette.color(option.palette.ColorRole.Text))
        p.drawText(QRect(r.left(), r.top() + 6, NUMERO_LARGURA - 6, 20),
                   int(Qt.AlignRight | Qt.AlignTop), index.data(Qt.DisplayRole))
        oculto = bool(index.data(PAPEL_OCULTO))
        if pm is not None:
            if oculto or index.row() == self.arrastada:   # hidden (or being dragged): faded
                p.setOpacity(0.35)
            p.drawPixmap(miniatura, pm)
            p.setOpacity(1.0)
        if oculto:
            _olho_riscado(p, QRect(r.left() + 4, r.top() + 28, NUMERO_LARGURA - 10, 14),
                          option.palette.color(option.palette.ColorRole.Text))
        cor = QColor("#1a73e8") if sel else QColor(128, 128, 128, 120)
        p.setPen(QPen(cor, 3 if sel else 1))
        p.setBrush(Qt.NoBrush)
        p.drawRect(miniatura.adjusted(-1, -1, 1, 1))
        p.restore()


class PainelMiniaturas(QListWidget):
    exportar_slide = Signal(int)          # "Export this slide (PDF)…" in the menu (slide index)

    def __init__(self, doc: Documento) -> None:
        super().__init__()
        self.doc = doc
        self._ocupado = False
        self._pendentes: set[int] = set()
        self._timer = QTimer(self, singleShot=True, interval=120)
        self._timer.timeout.connect(self._atualizar_pendentes)

        altura = round(LARGURA_MINI * doc.apres.altura / doc.apres.largura)
        self._desenho = _DesenhoMiniatura(altura)
        self.setItemDelegate(self._desenho)
        self.setSpacing(2)
        self.setUniformItemSizes(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)       # the wheel scrolls slowly, not slide by slide
        self.verticalScrollBar().setSingleStep(PASSO_ROLAGEM)
        self.setSelectionMode(QAbstractItemView.SingleSelection)
        # drag to reorder: done here (startDrag/dragMoveEvent/dropEvent) instead of Qt's InternalMove, which sent the
        # slide to the end when dropped in a gap; a blue line shows where it goes, and the list scrolls by itself
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(False)
        self.setAutoScroll(False)
        self._alvo: int | None = None          # insertion index under the mouse (0..count)
        self._y_linha: float | None = None     # where the blue line is drawn (glides to the target)
        self._pos_arrasto: QPoint | None = None
        self._dentro = False                   # the drag is over the panel
        self._borda_desde: float | None = None # since when the mouse is at the scrolling edge
        self._rolagem = QTimer(self, interval=16)
        self._rolagem.timeout.connect(self._passo_arrasto)
        self.setContextMenuPolicy(Qt.CustomContextMenu)
        self.setFixedWidth(NUMERO_LARGURA + LARGURA_MINI + 44)

        self.currentRowChanged.connect(self._ao_trocar_linha)
        self.customContextMenuRequested.connect(self._menu)
        doc.estrutura_mudou.connect(self.reconstruir)
        doc.atual_mudou.connect(self._ao_atual_mudar)
        doc.slide_mudou.connect(self._agendar)
        self.reconstruir()

    def _imagem(self, i: int) -> QPixmap:
        self.doc.atualizar_textos(self.doc.apres.slides[i])   # asks for the LaTeX of the texts
        return renderizar_slide(self.doc.apres.slides[i], self.doc.apres, LARGURA_MINI * 2)

    def reconstruir(self) -> None:
        self._ocupado = True
        self.clear()
        a = self.doc.apres
        self._desenho.altura = round(LARGURA_MINI * a.altura / a.largura)     # (the project may have another size)
        for i in range(len(self.doc.apres.slides)):
            it = QListWidgetItem(str(i + 1))
            it.setData(Qt.DecorationRole, self._imagem(i))
            it.setData(PAPEL_OCULTO, self.doc.apres.slides[i].oculto)
            self.addItem(it)
        self.setCurrentRow(self.doc.atual)
        self._ocupado = False

    # the thumbnail is redrawn after a moment, so dragging stays light
    def _agendar(self, slide) -> None:
        if self.doc.apres.eh_mestre(slide):          # the master shows on every slide
            self._pendentes.update(range(len(self.doc.apres.slides)))
            self._timer.start()
        elif slide in self.doc.apres.slides:
            self._pendentes.add(self.doc.indice_de(slide))
            self._timer.start()

    def _atualizar_pendentes(self) -> None:
        for i in self._pendentes:
            if i < self.count():
                self.item(i).setData(Qt.DecorationRole, self._imagem(i))
                self.item(i).setData(PAPEL_OCULTO, self.doc.apres.slides[i].oculto)
        self._pendentes.clear()

    def _ao_atual_mudar(self, i: int) -> None:
        if self.currentRow() != i:
            self._ocupado = True
            self.setCurrentRow(i)
            self._ocupado = False

    def _ao_trocar_linha(self, linha: int) -> None:
        if not self._ocupado and linha >= 0:
            self.doc.definir_atual(linha)

    # ------------------------------------------------------- drag to reorder
    def indice_insercao(self, y: float) -> int:
        """Gap under height `y` (viewport): before the first slide whose middle is below `y`; after the last."""
        for r in range(self.count()):
            if y < self.visualItemRect(self.item(r)).center().y():
                return r
        return self.count()

    def _y_do_alvo(self, alvo: int) -> float:
        if alvo < self.count():
            return self.visualItemRect(self.item(alvo)).top() + 1.0
        return self.visualItemRect(self.item(self.count() - 1)).bottom() + 2.0

    @staticmethod
    def _destino(origem: int, alvo: int) -> int:
        return alvo if alvo <= origem else alvo - 1

    def startDrag(self, _acoes) -> None:
        linha = self.currentRow()
        if linha < 0:
            return
        mime = QMimeData()
        mime.setData(FORMATO_MOVER, str(linha).encode())
        drag = QDrag(self)
        drag.setMimeData(mime)
        pm = self.item(linha).data(Qt.DecorationRole)
        if isinstance(pm, QPixmap) and not pm.isNull():
            r = pm.devicePixelRatio()
            mini = pm.scaledToWidth(round(LARGURA_MINI * 0.75 * r), Qt.SmoothTransformation)
            mini.setDevicePixelRatio(r)
            img = QPixmap(mini.size())
            img.setDevicePixelRatio(r)
            img.fill(Qt.transparent)
            p = QPainter(img)
            p.setOpacity(0.85)
            p.drawPixmap(0, 0, mini)
            p.setOpacity(1.0)
            p.setPen(QPen(COR_ARRASTO, 2))
            p.drawRect(QRect(0, 0, round(mini.width() / r) - 1, round(mini.height() / r) - 1))
            p.end()
            drag.setPixmap(img)
            drag.setHotSpot(QPoint(round(img.width() / r / 2), round(img.height() / r / 2)))
        self._desenho.arrastada = linha
        self.viewport().update()
        try:
            drag.exec(Qt.MoveAction)
        finally:
            self._fim_arrasto()

    def _fim_arrasto(self) -> None:
        self._rolagem.stop()
        self._desenho.arrastada = -1
        self._alvo = self._y_linha = self._pos_arrasto = self._borda_desde = None
        self._dentro = False
        self.viewport().update()

    def _mostrar_alvo(self, pos: QPoint) -> None:
        self._pos_arrasto = pos
        self._dentro = True
        alvo = self.indice_insercao(pos.y())
        if alvo != self._alvo:
            if self._alvo is None or self._y_linha is None:
                self._y_linha = self._y_do_alvo(alvo)       # first time: no glide
            self._alvo = alvo
        if not self._rolagem.isActive():
            self._rolagem.start()
        self.viewport().update()

    def dragEnterEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(FORMATO_MOVER):
            ev.acceptProposedAction()
            self._mostrar_alvo(ev.position().toPoint())
        else:
            ev.ignore()

    def dragMoveEvent(self, ev) -> None:
        if ev.mimeData().hasFormat(FORMATO_MOVER):
            ev.acceptProposedAction()
            self._mostrar_alvo(ev.position().toPoint())
        else:
            ev.ignore()

    def dragLeaveEvent(self, ev) -> None:
        # keeps scrolling if the mouse went past the top/bottom edge (uses the cursor position from then on)
        self._dentro = False
        ev.accept()

    def dropEvent(self, ev) -> None:
        if not ev.mimeData().hasFormat(FORMATO_MOVER):
            ev.ignore()
            return
        try:
            origem = int(bytes(ev.mimeData().data(FORMATO_MOVER)).decode())
        except ValueError:
            ev.ignore()
            return
        alvo = self.indice_insercao(ev.position().toPoint().y())
        ev.setDropAction(Qt.MoveAction)
        ev.accept()
        self._fim_arrasto()
        para = self._destino(origem, alvo)
        if 0 <= origem < self.count() and para != origem:
            # postponed: Qt is still finishing the drag; the list is rebuilt afterwards
            QTimer.singleShot(0, lambda: self.doc.mover_slide(origem, para))

    def _passo_arrasto(self) -> None:
        """Every 16 ms while dragging: scrolls near the edges and glides the blue line."""
        vp = self.viewport()
        pos = self._pos_arrasto if self._dentro else vp.mapFromGlobal(QCursor.pos())
        if pos is None:
            return
        barra = self.verticalScrollBar()
        if pos.y() < vp.height() / 2:
            restante = barra.value() - barra.minimum()
        else:
            restante = barra.maximum() - barra.value()
        fora = not self._dentro and not (0 <= pos.x() <= vp.width() + 40)     # left sideways: no scrolling
        agora = time.monotonic()
        v = 0.0 if fora else velocidade_rolagem(pos.y(), vp.height(), restante, 0.0)
        if v:
            if self._borda_desde is None:
                self._borda_desde = agora
            v = velocidade_rolagem(pos.y(), vp.height(), restante, agora - self._borda_desde)
            barra.setValue(barra.value() + round(v))
            if self._dentro:
                self._alvo = self.indice_insercao(pos.y())
        else:
            self._borda_desde = None
        if self._alvo is not None and self.count():
            meta = self._y_do_alvo(self._alvo)
            y = meta if self._y_linha is None else self._y_linha + (meta - self._y_linha) * 0.4
            self._y_linha = meta if abs(meta - y) < 0.5 else y
        vp.update()

    def paintEvent(self, ev) -> None:
        super().paintEvent(ev)
        if self._alvo is None or self._y_linha is None or not self.count():
            return
        origem = self._desenho.arrastada
        if origem >= 0 and self._destino(origem, self._alvo) == origem:
            return                                    # dropping here changes nothing: no line
        p = QPainter(self.viewport())
        p.setRenderHint(QPainter.Antialiasing)
        y = self._y_linha
        x0, x1 = NUMERO_LARGURA - 6, NUMERO_LARGURA + LARGURA_MINI + 6
        p.setPen(QPen(COR_ARRASTO, 3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(x0 + 4, round(y), x1 - 4, round(y))
        p.setBrush(COR_ARRASTO)
        p.setPen(Qt.NoPen)
        for x in (x0, x1):
            p.drawEllipse(QPoint(x, round(y)), 4, 4)
        p.end()

    # ------------------------------------------------------- copy and paste slides
    @staticmethod
    def tem_slide_copiado() -> bool:
        mime = QGuiApplication.clipboard().mimeData()
        return mime is not None and mime.hasFormat(FORMATO_SLIDE)

    def copiar_slide(self, linha: int | None = None) -> bool:
        """Copies the slide (the selected one, if `linha` is not given) to the clipboard."""
        linha = self.currentRow() if linha is None else linha
        if not 0 <= linha < len(self.doc.apres.slides):
            return False
        mime = QMimeData()
        mime.setData(FORMATO_SLIDE, json.dumps(self.doc.apres.slides[linha].para_dict()).encode("utf-8"))
        QGuiApplication.clipboard().setMimeData(mime)
        return True

    def colar_slide(self, depois_de: int | None = None) -> bool:
        """Pastes the copied slide after slide `depois_de` (the selected one, if not given; -1 = at the beginning).
        It can be pasted as many times as wanted, in any position."""
        mime = QGuiApplication.clipboard().mimeData()
        if mime is None or not mime.hasFormat(FORMATO_SLIDE):
            return False
        try:
            copia = Slide.de_dict(json.loads(bytes(mime.data(FORMATO_SLIDE)).decode("utf-8"))).duplicar()   # (duplicate = new ids)
        except (ValueError, KeyError, TypeError):
            return False
        depois_de = self.currentRow() if depois_de is None else depois_de
        self.doc.colar_slide(copia, depois_de + 1)
        return True

    def _menu(self, pos) -> None:
        self.montar_menu(pos).exec(self.viewport().mapToGlobal(pos))

    def montar_menu(self, pos) -> QMenu:
        """Right-click menu for the point `pos` (of the viewport): over a slide or in the empty space."""
        menu = QMenu(tr(self))
        item = self.itemAt(pos)
        linha = self.row(item) if item else -1
        if linha >= 0:
            menu.addAction(tr("Copiar slide"), lambda: self.copiar_slide(linha))
        colar = menu.addAction(tr("Colar slide aqui (depois deste)") if linha >= 0 else tr("Colar slide no fim"),
                               lambda: self.colar_slide(linha if linha >= 0 else len(self.doc.apres.slides) - 1))
        colar.setEnabled(self.tem_slide_copiado())
        menu.addSeparator()
        menu.addAction(tr("Novo slide"), self.doc.novo_slide)
        if linha >= 0:
            menu.addAction(tr("Duplicar slide"), lambda: self.doc.duplicar_slide(linha))
            menu.addAction(tr("Exportar este slide (PDF)…"), lambda: self.exportar_slide.emit(linha))
            oculto = self.doc.apres.slides[linha].oculto
            menu.addAction(tr("Mostrar slide") if oculto else tr("Ocultar slide"),
                           lambda: self.doc.ocultar_slide(linha))
            menu.addSeparator()
            excluir = menu.addAction(tr("Excluir slide"), lambda: self.doc.remover_slide(linha))
            excluir.setEnabled(len(self.doc.apres.slides) > 1)
        return menu

    def event(self, ev) -> bool:
        # with the focus here, Ctrl+C / Ctrl+V act on the slide (not on the window's copy/paste objects shortcut)
        if ev.type() == QEvent.ShortcutOverride and ev.modifiers() == Qt.ControlModifier and ev.key() in (Qt.Key_C, Qt.Key_V):
            ev.accept()
            return True
        return super().event(ev)

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key_Delete and self.currentRow() >= 0:
            self.doc.remover_slide(self.currentRow())
            ev.accept()
            return
        if ev.modifiers() == Qt.ControlModifier and ev.key() == Qt.Key_C:
            self.copiar_slide()
            ev.accept()
            return
        if ev.modifiers() == Qt.ControlModifier and ev.key() == Qt.Key_V:
            self.colar_slide()
            ev.accept()
            return
        super().keyPressEvent(ev)
