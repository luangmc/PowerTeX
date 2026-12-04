"""The tutorial that comes with the program (Help > Tutorial): a regular project that shows the features.

The projects live in `slides_tex/tutoriais/<language>/`. Opening the tutorial
copies the folder of the current language into the user's documents (so it can be edited freely) and opens the copy;
if the copy already exists it is opened as it is.
"""

from __future__ import annotations

import shutil
from pathlib import Path

NOMES = {"pt": "Tutorial PowerTeX", "en": "PowerTeX Tutorial"}     # folder and .slx name, per language


def origem(idioma: str) -> Path:
    """Folder of the tutorial that comes with the program (Portuguese if the language has none)."""
    base = Path(__file__).resolve().parent / "tutoriais"
    return base / (idioma if idioma in NOMES else "pt")


def preparar(pasta_base: Path, idioma: str) -> Path:
    """Copies the tutorial to `pasta_base/<name>` (only if it is not there yet) and returns the `.slx` to open."""
    idioma = idioma if idioma in NOMES else "pt"
    nome = NOMES[idioma]
    destino = Path(pasta_base) / nome
    slx = destino / f"{nome}.slx"
    if not slx.exists():
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(origem(idioma), destino, dirs_exist_ok=True)
    return slx
