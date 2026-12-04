"""Entry point: python -m slides_tex [file.slx]"""

import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication

from . import NOME, __version__
from .icone_app import icone
from .janela_principal import JanelaPrincipal


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName(NOME)
    app.setApplicationVersion(__version__)
    app.setWindowIcon(icone())
    if "--autoteste" in sys.argv:      # checks the program and LaTeX, without opening for normal use
        from . import autoteste
        i = sys.argv.index("--autoteste")
        saida = sys.argv[i + 1] if i + 1 < len(sys.argv) else None
        return autoteste.executar(saida)
    if "--exportar" in sys.argv:       # exports a .slx to PDF/PNG without opening the window (see cli.py)
        from . import cli
        return cli.executar(sys.argv[sys.argv.index("--exportar") + 1:])
    janela = JanelaPrincipal()
    janela.showMaximized()           # always opens taking the whole screen
    janela.doc.textos.aquecer()      # keeps LaTeX "warm" for the first real rendering
    if len(sys.argv) > 1:      # e.g. double click on a .slx associated with the program
        janela.abrir_arquivo(sys.argv[1])
    else:                      # without a file: start screen (recent projects) and, if there is any, recovering what was not saved
        if janela.tela_inicial.ck_mostrar.isChecked():
            janela.mostrar_tela_inicial()
        QTimer.singleShot(300, janela.oferecer_recuperacao)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
