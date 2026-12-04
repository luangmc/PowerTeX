""""Insert link" dialog: the address (and the text shown, when there is no selected text)."""

from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFormLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)
from .idioma import tr


class DialogoLink(QDialog):
    """Initial `url`/`texto`; `pedir_texto` shows the text field (only when inserting new text).
    After `exec()`: `endereco()`, `texto()` and `removido()` (the user pressed "Remove link")."""

    def __init__(self, url: str = "", texto: str = "", pedir_texto: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Link"))
        self.setMinimumWidth(460)
        self._removido = False
        self.ed_texto = QLineEdit(texto)
        self.ed_url = QLineEdit(url)
        self.ed_url.setPlaceholderText("https://…")
        form = QFormLayout()
        if pedir_texto:
            form.addRow(tr("Texto"), self.ed_texto)
        form.addRow(tr("Endereço"), self.ed_url)
        dica = QLabel(tr("O link vira clicável no PDF. Ctrl + clique num link, ao editar o texto, abre o endereço no navegador."))
        dica.setWordWrap(True)
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        if url:
            self.bt_remover = QPushButton(tr("Remover link"))
            self.bt_remover.clicked.connect(self._remover)
            botoes.addButton(self.bt_remover, QDialogButtonBox.ResetRole)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(dica)
        lay.addWidget(botoes)
        self.ed_url.setFocus()
        self.ed_url.selectAll()

    def _remover(self) -> None:
        self._removido = True
        self.accept()

    def endereco(self) -> str:
        return "" if self._removido else self.ed_url.text().strip()

    def texto(self) -> str:
        return self.ed_texto.text()

    def removido(self) -> bool:
        return self._removido
