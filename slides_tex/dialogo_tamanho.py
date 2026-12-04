"""File ▸ Slide size…: changes the slide size of the open presentation (16:9, 4:3... or custom) and how the
content fits the new size (see `tamanho_slide.py`)."""

from __future__ import annotations

from PySide6.QtWidgets import (QButtonGroup, QDialog, QDialogButtonBox, QFormLayout, QLabel, QRadioButton,
                               QVBoxLayout)

from .dialogo_projeto import EscolhaTamanho
from .idioma import tr


class DialogoTamanho(QDialog):
    def __init__(self, largura: float, altura: float, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Tamanho do slide"))
        self.setMinimumWidth(480)
        self.atual = (largura, altura)
        self.escolha = EscolhaTamanho(largura, altura)
        form = QFormLayout()
        form.addRow(tr("Tamanho do slide"), self.escolha.cb)
        form.addRow("", self.escolha.linha_pers)
        self.rb_adaptar = QRadioButton(tr("Adaptar o conteúdo (recomendado)"))
        self.rb_igual = QRadioButton(tr("Reduzir ou ampliar tudo por igual"))
        self.rb_adaptar.setChecked(True)
        grupo = QButtonGroup(self)
        grupo.addButton(self.rb_adaptar)
        grupo.addButton(self.rb_igual)
        exp_adaptar = QLabel(tr("As caixas, formas e imagens acompanham o novo formato (o que está na borda "
                                "continua na borda); as letras ficam do mesmo tamanho e o texto se reorganiza."))
        exp_igual = QLabel(tr("Nada se deforma: tudo muda de tamanho junto, inclusive as letras, e sobra "
                              "espaço em duas bordas."))
        for lb in (exp_adaptar, exp_igual):
            lb.setWordWrap(True)
            lb.setContentsMargins(22, 0, 0, 6)
            lb.setStyleSheet("color: palette(placeholder-text);")
        nota = QLabel(tr("O fundo do modelo (slide mestre e estilos) sempre acompanha o novo formato. "
                         "Dá para desfazer com Ctrl+Z."))
        nota.setWordWrap(True)
        self.botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botoes.accepted.connect(self.accept)
        self.botoes.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addSpacing(6)
        lay.addWidget(QLabel(tr("O que fazer com o que já está nos slides:")))
        lay.addWidget(self.rb_adaptar)
        lay.addWidget(exp_adaptar)
        lay.addWidget(self.rb_igual)
        lay.addWidget(exp_igual)
        lay.addWidget(nota)
        lay.addWidget(self.botoes)
        self.escolha.cb.currentIndexChanged.connect(lambda _i: self.adjustSize())

    def tamanho(self) -> tuple[float, float]:
        return self.escolha.tamanho()

    def modo(self) -> str:
        return "igual" if self.rb_igual.isChecked() else "adaptar"
