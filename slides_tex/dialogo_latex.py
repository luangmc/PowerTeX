""""Insert LaTeX code" dialog: paste a piece (lists, blocks, columns, figures, tables, formatting) and it becomes slide objects."""

from __future__ import annotations

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout, QWidget
from . import idioma
from .idioma import tr

EXEMPLO = (r"\begin{block}{Título do bloco}" "\n"
           r"Texto com \textbf{negrito} e $x^2$." "\n"
           r"\end{block}" "\n"
           r"\begin{itemize}" "\n"
           r"  \item primeiro \item segundo" "\n"
           r"\end{itemize}")
EXEMPLO_EN = (r"\begin{block}{Block title}" "\n"
              r"Text with \textbf{bold} and $x^2$." "\n"
              r"\end{block}" "\n"
              r"\begin{itemize}" "\n"
              r"  \item first \item second" "\n"
              r"\end{itemize}")


class DialogoCodigoLatex(QDialog):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Inserir código LaTeX"))
        self.resize(640, 460)
        ajuda = QLabel(tr("Cole um trecho de LaTeX/Beamer. O PowerTeX o transforma em objetos do slide (listas, blocos, "
                       "colunas, figuras, tabelas e formatação). O que ele não entende é ignorado e avisado.\n"
                       "Entende: itemize, enumerate, block, alertblock, exampleblock, theorem/lemma/definition…, columns, "
                       "figure, table, tabular (booktabs), \\includegraphics, \\textbf, \\textit, \\underline, \\alert, "
                       "\\texttt, \\textcolor e matemática."))
        ajuda.setWordWrap(True)
        self.texto = QPlainTextEdit()
        f = QFont("Consolas")
        f.setStyleHint(QFont.Monospace)
        self.texto.setFont(f)
        self.texto.setPlaceholderText(EXEMPLO_EN if idioma.atual() == "en" else EXEMPLO)
        self.texto.setTabChangesFocus(False)
        self.botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.botoes.button(QDialogButtonBox.Ok).setText(tr("Inserir"))
        self.botoes.accepted.connect(self.accept)
        self.botoes.rejected.connect(self.reject)
        self.botoes.button(QDialogButtonBox.Ok).setEnabled(False)
        self.texto.textChanged.connect(lambda: self.botoes.button(QDialogButtonBox.Ok).setEnabled(bool(self.texto.toPlainText().strip())))
        lay = QVBoxLayout(self)
        lay.addWidget(ajuda)
        lay.addWidget(self.texto, 1)
        lay.addWidget(self.botoes)

    def codigo(self) -> str:
        return self.texto.toPlainText()
