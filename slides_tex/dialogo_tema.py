""""Presentation theme" dialog: background, font and default colors."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFormLayout, QLabel, QPushButton, QVBoxLayout, QWidget)

from . import fontes
from .temas import PREDEFINIDOS, Tema
from .idioma import tr


class _BotaoCor(QPushButton):
    def __init__(self, cor: str) -> None:
        super().__init__()
        self.setFixedHeight(26)
        self.definir(cor)
        self.clicked.connect(self._escolher)

    def definir(self, cor: str) -> None:
        self.cor = QColor(cor)
        self.setStyleSheet(f"background-color: {self.cor.name()}; border: 1px solid #888;")

    def _escolher(self) -> None:
        nova = QColorDialog.getColor(self.cor, self, tr("Escolher cor"))
        if nova.isValid():
            self.definir(nova.name())


class DialogoTema(QDialog):
    def __init__(self, tema: Tema, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._origem = tema            # (fields the dialog does not show, like the bullet color, are kept)
        self.setWindowTitle(tr("Tema da apresentação"))
        self.setMinimumWidth(380)

        self.cb_pronto = QComboBox()
        self.cb_pronto.addItem(tr("— personalizado —"))
        for nome in PREDEFINIDOS:
            self.cb_pronto.addItem(tr(nome))
        self.cb_pronto.activated.connect(self._escolheu_pronto)

        self.bt_fundo = _BotaoCor(tema.fundo)
        self.cb_fonte = QComboBox()
        self.cb_fonte.setEditable(True)
        self.cb_fonte.addItems(fontes.disponiveis())
        self.cb_fonte.setCurrentText(tema.fonte)
        self.bt_texto = _BotaoCor(tema.cor_texto)
        self.sp_tamanho = QDoubleSpinBox()
        self.sp_tamanho.setRange(6, 200)
        self.sp_tamanho.setSuffix(" pt")
        self.sp_tamanho.setValue(tema.tamanho)
        self.bt_preench = _BotaoCor(tema.forma_preenchimento)
        self.bt_contorno = _BotaoCor(tema.forma_contorno)
        self.bt_linha = _BotaoCor(tema.cor_linha)
        self.ck_atualizar = QCheckBox(tr("Também trocar a fonte e a cor do texto que já existe"))

        form = QFormLayout()
        form.addRow(tr("Tema pronto"), self.cb_pronto)
        form.addRow(tr("Fundo dos slides"), self.bt_fundo)
        form.addRow(tr("Fonte do texto"), self.cb_fonte)
        form.addRow(tr("Cor do texto"), self.bt_texto)
        form.addRow(tr("Tamanho do texto"), self.sp_tamanho)
        form.addRow(tr("Preenchimento das formas"), self.bt_preench)
        form.addRow(tr("Contorno das formas"), self.bt_contorno)
        form.addRow(tr("Cor das linhas e setas"), self.bt_linha)

        aviso = QLabel(tr("O fundo vale para todos os slides (cada slide pode ter o seu). Fonte e cores "
                       "valem para os objetos que você criar daqui para frente."))
        aviso.setWordWrap(True)
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.ck_atualizar)
        lay.addWidget(aviso)
        lay.addWidget(botoes)

    def _escolheu_pronto(self, indice: int) -> None:
        if indice <= 0:
            return
        t = list(PREDEFINIDOS.values())[indice - 1]
        self.bt_fundo.definir(t.fundo)
        self.cb_fonte.setCurrentText(t.fonte)
        self.bt_texto.definir(t.cor_texto)
        self.sp_tamanho.setValue(t.tamanho)
        self.bt_preench.definir(t.forma_preenchimento)
        self.bt_contorno.definir(t.forma_contorno)
        self.bt_linha.definir(t.cor_linha)

    def tema(self) -> Tema:
        return replace(self._origem, fundo=self.bt_fundo.cor.name(), fonte=self.cb_fonte.currentText().strip() or Tema().fonte,
                    cor_texto=self.bt_texto.cor.name(), tamanho=float(self.sp_tamanho.value()),
                    forma_preenchimento=self.bt_preench.cor.name(),
                    forma_contorno=self.bt_contorno.cor.name(), cor_linha=self.bt_linha.cor.name())

    def atualizar_textos(self) -> bool:
        return self.ck_atualizar.isChecked()
