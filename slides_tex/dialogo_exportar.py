""""Export PDF (specific slides)" dialog: all, only the current slide, or a range like 1-3, 5, 8-."""

from __future__ import annotations

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QLineEdit, QRadioButton, QVBoxLayout, QWidget)

from . import animacoes, exportar
from .idioma import tr


class DialogoExportarSlides(QDialog):
    """After `exec()`: `indices()` = chosen slides (0, 1, 2...), or None for the whole presentation."""

    def __init__(self, total: int, atual: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Exportar PDF: escolher os slides"))
        self.setMinimumWidth(420)
        self.total, self.atual = total, atual
        self.rb_todos = QRadioButton(tr("Todos os slides ({total})", total=total))
        self.rb_atual = QRadioButton(tr("Só o slide atual (slide {v1})", v1=atual + 1))
        self.rb_estes = QRadioButton(tr("Estes slides:"))
        self.ed_estes = QLineEdit()
        self.ed_estes.setPlaceholderText(tr("ex.: 1-3, 5, 8-"))
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        dica = QLabel(tr("Números separados por vírgula; 3-6 é do 3 ao 6; 8- é do 8 até o fim; -4 é do início ao 4.\n"
                      "A numeração dos slides e das legendas (Figura 1, Tabela 2…) continua a da apresentação inteira."))
        dica.setWordWrap(True)
        self.botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botoes.accepted.connect(self.accept)
        self.botoes.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        for w in (self.rb_todos, self.rb_atual, self.rb_estes, self.ed_estes, self.lbl, dica, self.botoes):
            lay.addWidget(w)
        self.rb_todos.setChecked(True)
        for rb in (self.rb_todos, self.rb_atual, self.rb_estes):
            rb.toggled.connect(self._atualizar)
        self.ed_estes.textChanged.connect(self._ao_digitar)
        self._atualizar()

    def _ao_digitar(self, _t: str) -> None:
        self.rb_estes.setChecked(True)                 # typing already chooses "These slides"
        self._atualizar()

    def _calcular(self) -> list[int] | None:
        if self.rb_todos.isChecked():
            return list(range(self.total))
        if self.rb_atual.isChecked():
            return [self.atual]
        return exportar.intervalo_de_slides(self.ed_estes.text() or "", self.total) if self.ed_estes.text().strip() else []

    def _atualizar(self) -> None:
        self.ed_estes.setEnabled(self.rb_estes.isChecked())
        try:
            escolhidos = self._calcular()
        except exportar.ErroExportacao as e:
            self.lbl.setText(tr("<span style='color:#c5221f'>{e}</span>", e=e))
            self.botoes.button(QDialogButtonBox.Ok).setEnabled(False)
            return
        if not escolhidos:
            self.lbl.setText(tr("Digite os slides que quer exportar."))
        else:
            self.lbl.setText(tr("Serão exportados {v1} de {total} slide(s): {v2}", v1=len(escolhidos), total=self.total, v2=exportar.resumo_de_slides(escolhidos)))
        self.botoes.button(QDialogButtonBox.Ok).setEnabled(bool(escolhidos))

    def indices(self) -> list[int] | None:
        escolhidos = self._calcular()
        return None if escolhidos == list(range(self.total)) else escolhidos


class DialogoAnimacoesPdf(QDialog):
    """Asks how the animations go into the PDF. After `exec()`: `modo()` = "cliques" or "completo"."""

    def __init__(self, padrao: str, cliques: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Exportar PDF: animações"))
        self.setMinimumWidth(460)
        msg = QLabel(tr("Esta apresentação tem animações. Como elas devem ficar no PDF?"))
        msg.setWordWrap(True)
        self.rb_cliques = QRadioButton(tr("Uma página por clique (como no Beamer)"))
        dica1 = QLabel(tr("Para apresentar pelo PDF: cada clique vira uma página nova com o elemento a mais "
                          "(este PDF terá {cliques} página(s) extra).", cliques=cliques))
        self.rb_completo = QRadioButton(tr("Só o slide completo"))
        dica2 = QLabel(tr("Para imprimir ou enviar: uma página por slide, como ele fica depois do último clique."))
        for d in (dica1, dica2):
            d.setWordWrap(True)
            d.setContentsMargins(22, 0, 0, 6)
            d.setStyleSheet("color: gray;")
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        for w in (msg, self.rb_cliques, dica1, self.rb_completo, dica2, botoes):
            lay.addWidget(w)
        (self.rb_completo if padrao == animacoes.PDF_COMPLETO else self.rb_cliques).setChecked(True)

    def modo(self) -> str:
        return animacoes.PDF_COMPLETO if self.rb_completo.isChecked() else animacoes.PDF_CLIQUES
