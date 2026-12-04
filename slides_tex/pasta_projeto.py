"""Project as a folder (as in Overleaf): the `.slx` and the images/PDFs live in the same folder.

Rule: every image/PDF of a slide stays inside the project folder. When inserting a file from outside,
it is copied into the folder; on "Save as" to another folder, the files go along.
"""

from __future__ import annotations

import filecmp
import shutil
from pathlib import Path


def esta_dentro(arquivo: str | Path, pasta: str | Path) -> bool:
    try:
        Path(arquivo).resolve().relative_to(Path(pasta).resolve())
        return True
    except (ValueError, OSError):
        return False


def _destino_livre(origem: Path, destino: Path) -> Path:
    """`destino`, or "name (2).ext"... if a DIFFERENT file with this name already exists
    (if it is identical, it is reused)."""
    n = 2
    cand = destino
    while cand.exists():
        if cand.is_file() and filecmp.cmp(origem, cand, shallow=False):
            return cand
        cand = destino.with_name(f"{destino.stem} ({n}){destino.suffix}")
        n += 1
    return cand


def trazer_para_pasta(origem: str | Path, pasta: str | Path, subpasta: str | Path = "") -> str:
    """Makes sure `origem` is inside `pasta`; if it is not, copies it (into `pasta/subpasta`).
    Returns the path of the file inside the folder."""
    origem, pasta = Path(origem), Path(pasta)
    if esta_dentro(origem, pasta):
        return str(origem)
    alvo = pasta / subpasta
    alvo.mkdir(parents=True, exist_ok=True)
    destino = _destino_livre(origem, alvo / origem.name)
    if not destino.exists():
        shutil.copy2(origem, destino)
    return str(destino)


def reunir_arquivos(apres, pasta_nova: str | Path, pasta_antiga: str | Path | None, ignorar: Path | None = None) -> int:
    """Copies into `pasta_nova` the images/PDFs of all slides that are outside it (keeping the
    relative subfolder when they were inside the old folder) and updates the objects.
    `ignorar`: files inside this folder are not touched (e.g. pasted screenshots, which are embedded).
    Returns how many files were brought in."""
    n = 0
    for slide in apres.todos_os_slides():
        for o in slide.objetos:
            arq = o.props.get("arquivo") if o.tipo == "imagem" else None
            if not arq or not Path(arq).is_file():
                continue
            if (ignorar and esta_dentro(arq, ignorar)) or esta_dentro(arq, pasta_nova):
                continue
            sub = ""
            if pasta_antiga and esta_dentro(arq, pasta_antiga):
                sub = Path(arq).resolve().relative_to(Path(pasta_antiga).resolve()).parent
            o.props["arquivo"] = trazer_para_pasta(arq, pasta_nova, sub)
            n += 1
    return n
