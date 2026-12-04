""""New project" dialog: name, folder where to create it and template (optional)."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget)
from . import modelos as modelos_mod
from .idioma import N_, tr

# slide sizes offered (pt; the same height keeps the theme's font sizes good for all of them)
TAMANHOS = [(N_("Widescreen 16:9 (padrão)"), 960.0, 540.0),
            (N_("Padrão 4:3"), 720.0, 540.0),
            (N_("Widescreen 16:10"), 864.0, 540.0),
            (N_("A4 deitado"), 841.89, 595.28)]
PERSONALIZADO = N_("Personalizado…")
MODELO_PADRAO = "Modelo: PowerTeX"      # template already chosen for a new project (the one that comes with the program)

NOME_INVALIDO = '\\/:*?"<>|'


def nome_valido(nome: str) -> bool:
    nome = nome.strip()
    return bool(nome) and not any(c in NOME_INVALIDO for c in nome) and nome not in (".", "..")


class EscolhaTamanho:
    """Slide size choice: a list (16:9, 4:3...) and, for "Custom…", width and height boxes (`linha_pers`).
    Used by the New project and the Slide size dialogs (each puts `cb` and `linha_pers` in its own form)."""

    def __init__(self, largura: float = 960.0, altura: float = 540.0) -> None:
        self.cb = QComboBox()
        for rotulo, w, h in TAMANHOS:
            self.cb.addItem(tr(rotulo), (w, h))
        self.cb.addItem(tr(PERSONALIZADO), None)
        self.sp_largura, self.sp_altura = QDoubleSpinBox(), QDoubleSpinBox()
        for sp in (self.sp_largura, self.sp_altura):
            sp.setRange(100.0, 5000.0)
            sp.setDecimals(0)
            sp.setSuffix(" pt")
        self.linha_pers = QWidget()
        hp = QHBoxLayout(self.linha_pers)
        hp.setContentsMargins(0, 0, 0, 0)
        hp.addWidget(QLabel(tr("Largura")))
        hp.addWidget(self.sp_largura)
        hp.addWidget(QLabel(tr("Altura")))
        hp.addWidget(self.sp_altura)
        hp.addStretch(1)
        self._ultimo = 0
        self.cb.currentIndexChanged.connect(self._ao_mudar)
        self.definir(largura, altura)

    def definir(self, largura: float, altura: float) -> None:
        """Shows this size: the item of the list with it, or Custom… with the numbers."""
        self.sp_largura.setValue(round(largura))
        self.sp_altura.setValue(round(altura))
        for i, (_r, w, h) in enumerate(TAMANHOS):
            if abs(w - largura) < 0.5 and abs(h - altura) < 0.5:
                self.cb.setCurrentIndex(i)
                break
        else:
            self.cb.blockSignals(True)
            self.cb.setCurrentIndex(self.cb.count() - 1)
            self.cb.blockSignals(False)
        self.linha_pers.setVisible(self.cb.currentData() is None)

    def _ao_mudar(self, _i: int = 0) -> None:
        dados = self.cb.currentData()
        if dados is None:              # custom: starts from the size that was chosen before
            anterior = self.cb.itemData(self._ultimo)
            if anterior:
                self.sp_largura.setValue(anterior[0])
                self.sp_altura.setValue(anterior[1])
        else:
            self._ultimo = self.cb.currentIndex()
        self.linha_pers.setVisible(dados is None)

    def tamanho(self) -> tuple[float, float]:
        """Slide width and height (pt)."""
        dados = self.cb.currentData()
        return tuple(dados) if dados else (self.sp_largura.value(), self.sp_altura.value())


class DialogoNovoProjeto(QDialog):
    """The project is a folder: `<onde>\\<nome>\\<nome>.slx` (with the images and PDFs beside it)."""

    def __init__(self, pasta_inicial: str, modelos: list[tuple[str, str]] | None = None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Novo projeto"))
        self.setMinimumWidth(460)
        self.ed_nome = QLineEdit(tr("Minha apresentação"))
        self.ed_pasta = QLineEdit(pasta_inicial)
        bt = QPushButton(tr("Procurar…"))
        bt.clicked.connect(self._procurar)
        linha = QWidget()
        h = QHBoxLayout(linha)
        h.setContentsMargins(0, 0, 0, 0)
        h.addWidget(self.ed_pasta, 1)
        h.addWidget(bt)
        self.cb_modelo = QComboBox()
        self.cb_modelo.addItem(tr("(em branco)"), "")
        for nome, caminho in modelos or []:
            self.cb_modelo.addItem(modelos_mod.rotulo(nome), caminho)
        padrao = self.cb_modelo.findText(modelos_mod.rotulo(MODELO_PADRAO))      # the program's own template first
        if padrao >= 0:
            self.cb_modelo.setCurrentIndex(padrao)
        self.escolha = EscolhaTamanho()
        self.cb_tamanho, self.linha_pers = self.escolha.cb, self.escolha.linha_pers
        self.sp_largura, self.sp_altura = self.escolha.sp_largura, self.escolha.sp_altura
        self.cb_tamanho.currentIndexChanged.connect(lambda _i: self.adjustSize())
        self.lbl_destino = QLabel()
        self.lbl_destino.setWordWrap(True)
        form = QFormLayout()
        form.addRow(tr("Nome do projeto"), self.ed_nome)
        form.addRow(tr("Criar em"), linha)
        form.addRow(tr("Modelo"), self.cb_modelo)
        form.addRow(tr("Tamanho do slide"), self.cb_tamanho)
        form.addRow("", self.linha_pers)
        self.botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botoes.accepted.connect(self.accept)
        self.botoes.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.lbl_destino)
        lay.addWidget(self.botoes)
        self.ed_nome.textChanged.connect(self._atualizar)
        self.ed_pasta.textChanged.connect(self._atualizar)
        self._atualizar()

    def _procurar(self) -> None:
        pasta = QFileDialog.getExistingDirectory(self, tr("Onde criar o projeto"), self.ed_pasta.text())
        if pasta:
            self.ed_pasta.setText(pasta)

    def _atualizar(self) -> None:
        ok = nome_valido(self.ed_nome.text()) and bool(self.ed_pasta.text().strip())
        self.botoes.button(QDialogButtonBox.Ok).setEnabled(ok)
        self.lbl_destino.setText(tr("O projeto ficará na pasta:\n{v1}", v1=self.pasta_do_projeto()) if ok else
                                 tr("Escolha um nome (sem \\ / : * ? \" < > |) e uma pasta."))

    def nome(self) -> str:
        return self.ed_nome.text().strip()

    def pasta_pai(self) -> str:
        return self.ed_pasta.text().strip()

    def pasta_do_projeto(self) -> Path:
        return Path(self.pasta_pai()) / self.nome()

    def tamanho(self) -> tuple[float, float]:
        """Slide width and height (pt)."""
        return self.escolha.tamanho()

    def modelo(self) -> str:
        return self.cb_modelo.currentData() or ""
