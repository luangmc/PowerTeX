"""Light/dark theme of the interface."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def _paleta(escuro: bool) -> QPalette:
    pal = QPalette()
    if escuro:
        fundo, base, texto = QColor("#2b2d31"), QColor("#1e1f22"), QColor("#e3e5e8")
        botao, realce, desab = QColor("#383a40"), QColor("#4a8af4"), QColor("#7d8087")
    else:
        fundo, base, texto = QColor("#f1f3f4"), QColor("#ffffff"), QColor("#202124")
        botao, realce, desab = QColor("#e8eaed"), QColor("#1a73e8"), QColor("#9aa0a6")
    pal.setColor(QPalette.Window, fundo)
    pal.setColor(QPalette.WindowText, texto)
    pal.setColor(QPalette.Base, base)
    pal.setColor(QPalette.AlternateBase, fundo)
    pal.setColor(QPalette.Text, texto)
    pal.setColor(QPalette.Button, botao)
    pal.setColor(QPalette.ButtonText, texto)
    pal.setColor(QPalette.ToolTipBase, base)
    pal.setColor(QPalette.ToolTipText, texto)
    pal.setColor(QPalette.Highlight, realce)
    pal.setColor(QPalette.HighlightedText, QColor("white"))
    pal.setColor(QPalette.PlaceholderText, desab)
    for papel in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        pal.setColor(QPalette.Disabled, papel, desab)
    return pal


def aplicar_tema(app: QApplication, escuro: bool) -> None:
    app.setStyle("Fusion")
    app.setPalette(_paleta(escuro))


def cor_fundo_canvas(escuro: bool) -> QColor:
    return QColor("#1a1b1e") if escuro else QColor("#e3e5e8")


def cor_icone(escuro: bool) -> QColor:
    return QColor("#e3e5e8") if escuro else QColor("#3c4043")
