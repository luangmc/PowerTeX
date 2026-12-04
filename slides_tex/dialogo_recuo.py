""""Indentation and lists" dialog: where the text starts, bullet space and first-line indentation."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QLabel, QVBoxLayout, QWidget

from . import texto_rico as T
from .idioma import tr


def _caixa() -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(T.RECUO_AUTOMATICO, 400.0)
    s.setDecimals(1)
    s.setSingleStep(2.0)
    s.setSuffix(" pt")
    s.setSpecialValueText(tr("Automático"))           # the minimum value (-1) means "automatic"
    return s


class DialogoRecuo(QDialog):
    def __init__(self, atuais: dict, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Recuo e listas"))
        self.setMinimumWidth(380)
        self.sp_recuo, self.sp_suspenso, self.sp_primeira = _caixa(), _caixa(), _caixa()
        for sp, k in ((self.sp_recuo, "recuo"), (self.sp_suspenso, "suspenso"), (self.sp_primeira, "primeira")):
            sp.setValue(atuais.get(k, T.RECUO_AUTOMATICO))
        form = QFormLayout()
        form.addRow(tr("Recuo do texto"), self.sp_recuo)
        form.addRow(tr("Espaço do marcador (listas)"), self.sp_suspenso)
        form.addRow(tr("Recuo da 1ª linha (sem lista)"), self.sp_primeira)
        dica = QLabel(tr("Vale para os parágrafos selecionados (ou a caixa toda, se não estiver editando).\n"
                      "“Automático” = o recuo padrão; 0 = sem recuo; valor negativo na 1ª linha = para fora."))
        dica.setWordWrap(True)
        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(dica)
        lay.addWidget(botoes)

    def valores(self) -> dict:
        return {"recuo": self.sp_recuo.value(), "suspenso": self.sp_suspenso.value(), "primeira": self.sp_primeira.value()}
