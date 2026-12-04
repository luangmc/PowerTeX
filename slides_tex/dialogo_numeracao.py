""""Slide numbers" dialog: turn on, position, first number, skip the title slide, format and the look of the number
(size, font, color, bold and distance from the edge)."""

from __future__ import annotations

from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox,
                               QFormLayout, QGroupBox, QHBoxLayout, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from . import fontes
from .elementos_auto import FORMATOS, POSICOES, config_numeracao
from .modelo import Apresentacao
from .idioma import tr


class DialogoNumeracao(QDialog):
    def __init__(self, apres: Apresentacao, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Numeração dos slides"))
        self.setMinimumWidth(400)
        cfg = config_numeracao(apres)
        self._tema = apres.tema
        self.ck_ativa = QCheckBox(tr("Numerar os slides"))
        self.ck_ativa.setChecked(bool(cfg["ativa"]))
        self.cb_pos = QComboBox()
        for chave, nome in POSICOES.items():
            self.cb_pos.addItem(tr(nome), chave)
        self.cb_pos.setCurrentIndex(max(0, self.cb_pos.findData(cfg["posicao"])))
        self.cb_formato = QComboBox()
        for chave, exemplo in FORMATOS.items():
            self.cb_formato.addItem(exemplo, chave)
        self.cb_formato.setCurrentIndex(max(0, self.cb_formato.findData(cfg["formato"])))
        self.sp_inicio = QSpinBox()
        self.sp_inicio.setRange(-99, 9999)
        self.sp_inicio.setValue(int(cfg["inicio"]))
        self.ck_capa = QCheckBox(tr("Não numerar o primeiro slide (capa)"))
        self.ck_capa.setChecked(bool(cfg["pular_capa"]))

        # --- look of the number
        self.g_aparencia = QGroupBox(tr("Aparência do número"))
        self.sp_tam = QDoubleSpinBox()
        self.sp_tam.setRange(6, 72)
        self.sp_tam.setSuffix(" pt")
        self.sp_tam.setValue(float(cfg["tamanho"]))
        self.cb_fonte = QComboBox()
        self.cb_fonte.addItem(tr("A do tema ({fonte})", fonte=apres.tema.fonte), "")
        for nome in fontes.disponiveis():
            self.cb_fonte.addItem(tr(nome), nome)
        if cfg["fonte"] and self.cb_fonte.findData(cfg["fonte"]) < 0:      # font that came from a file/template
            self.cb_fonte.addItem(tr(cfg["fonte"]), cfg["fonte"])
        self.cb_fonte.setCurrentIndex(max(0, self.cb_fonte.findData(cfg["fonte"] or "")))
        self.cor = cfg["cor"] or ""                    # "" = the theme's text color
        self.bt_cor = QPushButton()
        self.bt_cor.setToolTip(tr("Escolher a cor do número"))
        self.bt_cor.clicked.connect(self._escolher_cor)
        self.ck_cor_tema = QCheckBox(tr("A do tema"))
        self.ck_cor_tema.setChecked(not self.cor)
        self.ck_cor_tema.toggled.connect(self._cor_do_tema)
        linha_cor = QWidget()
        lc = QHBoxLayout(linha_cor)
        lc.setContentsMargins(0, 0, 0, 0)
        lc.addWidget(self.bt_cor, 1)
        lc.addWidget(self.ck_cor_tema)
        self.ck_negrito = QCheckBox(tr("Negrito"))
        self.ck_negrito.setChecked(bool(cfg["negrito"]))
        self.sp_mx = QDoubleSpinBox()
        self.sp_my = QDoubleSpinBox()
        for sp, v in ((self.sp_mx, cfg["margem_x"]), (self.sp_my, cfg["margem_y"])):
            sp.setRange(0, 200)
            sp.setSuffix(" pt")
            sp.setValue(float(v))
        self.sp_mx.setToolTip(tr("Distância entre o número e a borda esquerda/direita do slide (não vale no centro)"))
        self.sp_my.setToolTip(tr("Distância entre o número e a borda de cima/de baixo do slide"))
        fa = QFormLayout(self.g_aparencia)
        fa.addRow(tr("Tamanho"), self.sp_tam)
        fa.addRow(tr("Fonte"), self.cb_fonte)
        fa.addRow(tr("Cor"), linha_cor)
        fa.addRow(self.ck_negrito)
        fa.addRow(tr("Distância da borda (lado)"), self.sp_mx)
        fa.addRow(tr("Distância da borda (cima/baixo)"), self.sp_my)
        self._mostrar_cor()

        form = QFormLayout()
        form.addRow(self.ck_ativa)
        form.addRow(tr("Posição no slide"), self.cb_pos)
        form.addRow(tr("Formato"), self.cb_formato)
        form.addRow(tr("O primeiro slide é o número"), self.sp_inicio)
        form.addRow(self.ck_capa)
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.g_aparencia)
        lay.addWidget(botoes)
        self.ck_ativa.toggled.connect(self._habilitar)
        self._habilitar(self.ck_ativa.isChecked())

    # ------------------------------------------------------------ color
    def _cor_efetiva(self) -> str:
        return self.cor or self._tema.cor_texto

    def _mostrar_cor(self) -> None:
        c = QColor(self._cor_efetiva())
        texto = "#ffffff" if c.lightness() < 140 else "#000000"
        self.bt_cor.setText(c.name().upper())
        self.bt_cor.setStyleSheet(f"background: {c.name()}; color: {texto};")

    def _escolher_cor(self) -> None:
        c = QColorDialog.getColor(QColor(self._cor_efetiva()), self, tr("Cor do número do slide"))
        if c.isValid():
            self.cor = c.name()
            self.ck_cor_tema.blockSignals(True)
            self.ck_cor_tema.setChecked(False)
            self.ck_cor_tema.blockSignals(False)
            self._mostrar_cor()

    def _cor_do_tema(self, ligado: bool) -> None:
        if ligado:
            self.cor = ""
        elif not self.cor:
            self.cor = self._tema.cor_texto
        self._mostrar_cor()

    # ------------------------------------------------------------ result
    def _habilitar(self, ligado: bool) -> None:
        for w in (self.cb_pos, self.cb_formato, self.sp_inicio, self.ck_capa, self.g_aparencia):
            w.setEnabled(ligado)

    def valores(self) -> dict:
        return {"ativa": self.ck_ativa.isChecked(), "posicao": self.cb_pos.currentData(),
                "formato": self.cb_formato.currentData(), "inicio": self.sp_inicio.value(),
                "pular_capa": self.ck_capa.isChecked(), "tamanho": self.sp_tam.value(),
                "fonte": self.cb_fonte.currentData() or "", "cor": self.cor, "negrito": self.ck_negrito.isChecked(),
                "margem_x": self.sp_mx.value(), "margem_y": self.sp_my.value()}
