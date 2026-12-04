"""Settings and data folders of the program.

Normally the settings live in the Windows registry and the data in
%LOCALAPPDATA%\\PowerTeX. For automated tests, the environment variables
SLIDES_TEX_CONFIG (.ini file) and SLIDES_TEX_DADOS (folder) redirect them, so
the user's real settings are not touched.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path

from PySide6.QtCore import QSettings


def configuracoes() -> QSettings:
    arquivo = os.environ.get("SLIDES_TEX_CONFIG")
    if arquivo:
        return QSettings(arquivo, QSettings.IniFormat)
    novo = QSettings("PowerTeX", "PowerTeX")
    if not novo.contains("migrado_de_slides_tex"):           # 1st time with the new name: brings over what was there before
        antigo = QSettings("slides_tex", "slides_tex")
        for chave in antigo.allKeys():
            if not novo.contains(chave):
                novo.setValue(chave, antigo.value(chave))
        novo.setValue("migrado_de_slides_tex", True)
    return novo


def pasta_dados() -> Path:
    """Folder where the program keeps pasted screenshots, recovery etc."""
    base = os.environ.get("SLIDES_TEX_DADOS")
    if not base:
        raiz = Path(os.environ.get("LOCALAPPDATA") or Path.home())
        base = str(raiz / "PowerTeX")
        antiga = raiz / "slides_tex"                         # old name of the program: copies the data once
        if antiga.is_dir() and not Path(base).exists():
            try:
                shutil.copytree(antiga, base)
            except OSError:
                pass
    pasta = Path(base)
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta


def pasta_automatica() -> Path:
    """Folder of the documents created by automatic saving (no name chosen yet)."""
    base = os.environ.get("SLIDES_TEX_DADOS")
    if base:
        pasta = Path(base) / "documentos"
    else:
        from PySide6.QtCore import QStandardPaths
        docs = QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or str(Path.home())
        pasta = Path(docs) / "PowerTeX"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta
