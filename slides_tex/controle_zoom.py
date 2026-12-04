"""Zoom control of the status bar: "−", editable box (Fit, 50%, 100%...) and "+"."""

from __future__ import annotations

import re

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QComboBox, QHBoxLayout, QToolButton, QWidget

from .canvas import VisaoSlide
from .idioma import tr

PASSOS = (0.1, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5, 2.0, 3.0, 4.0, 8.0)   # "+" and "−" step through these values
OPCOES = (0.5, 0.75, 1.0, 1.5, 2.0, 3.0)
AJUSTAR = "Ajustar"


def interpretar(texto: str) -> float | None:
    """"150", "150%", "1,5x"... -> zoom factor; "ajustar" -> 0 (fit to slide); invalid -> None."""
    t = texto.strip().lower()
    if t.startswith("aj") or t.startswith("fit"):
        return 0.0
    m = re.search(r"\d+(?:[.,]\d+)?", t)
    if not m:
        return None
    v = float(m.group().replace(",", "."))
    return v / 100 if "x" not in t else v


class ControleZoom(QWidget):
    def __init__(self, visao: VisaoSlide, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.visao = visao
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.bt_menos = QToolButton(text="−", toolTip=tr("Diminuir o zoom (Ctrl + −)"), autoRaise=True)
        self.bt_mais = QToolButton(text="+", toolTip=tr("Aumentar o zoom (Ctrl + +)"), autoRaise=True)
        self.caixa = QComboBox(editable=True, insertPolicy=QComboBox.NoInsert, minimumWidth=112)
        self.caixa.setCompleter(None)          # no autocompletion: just type the number
        self.caixa.setToolTip(tr("Zoom: escolha ou digite um valor (ex.: 120). “Ajustar” encaixa o slide na janela (Ctrl + 0)"))
        self.caixa.addItem(tr(AJUSTAR))
        for v in OPCOES:
            self.caixa.addItem(f"{v * 100:.0f}%")
        lay.addWidget(self.bt_menos)
        lay.addWidget(self.caixa)
        lay.addWidget(self.bt_mais)
        self.bt_menos.clicked.connect(lambda: self.passo(-1))
        self.bt_mais.clicked.connect(lambda: self.passo(+1))
        self.caixa.activated.connect(lambda _i: self._aplicar(self.caixa.currentText()))
        self.caixa.lineEdit().editingFinished.connect(lambda: self._aplicar(self.caixa.lineEdit().text()))
        visao.zoom_mudou.connect(self.atualizar)
        self.atualizar()

    def _aplicar(self, texto: str) -> None:
        v = interpretar(texto)
        if v is None:
            self.atualizar()                  # meaningless text: goes back to the current value
        elif v == 0:
            self.visao.ajustar()
        else:
            self.visao.definir_zoom(v)
        self.visao.setFocus()                 # gives the keyboard back to the slide (Delete, arrows...)

    def passo(self, sentido: int) -> None:
        z = self.visao.zoom
        if sentido > 0:
            novo = next((p for p in PASSOS if p > z * 1.005), PASSOS[-1])
        else:
            novo = next((p for p in reversed(PASSOS) if p < z / 1.005), PASSOS[0])
        self.visao.definir_zoom(novo)

    def atualizar(self, *_args) -> None:
        z = self.visao.zoom
        texto = f"{AJUSTAR} ({z * 100:.0f}%)" if self.visao.ajustado else f"{z * 100:.0f}%"
        le = self.caixa.lineEdit()
        if le.text() != texto and not (le.hasFocus() and le.isModified()):
            le.setText(tr(texto))
            le.setModified(False)
        self.bt_menos.setEnabled(z > PASSOS[0] * 1.005)
        self.bt_mais.setEnabled(z < PASSOS[-1] / 1.005)
        self.caixa.setCursor(Qt.ArrowCursor)
