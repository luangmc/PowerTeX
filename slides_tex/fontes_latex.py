"""LaTeX fonts (MiKTeX packages) that the program can use and install by itself.

The catalog (`catalogo_fontes.CATALOGO`) says, for each family, which MiKTeX package brings it and where its files
are inside the MiKTeX tree. A family is "installed" when its regular file exists in one of the MiKTeX roots; it is
then loaded by file in LaTeX (`\\fontspec[Path=...]`, so it does not depend on its internal name) and registered in
Qt so the editor shows the same font as the PDF. Missing packages are installed with the MiKTeX command line.
No Qt here (also used by the command line export).
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from .catalogo_fontes import CATALOGO

CATEGORIAS = ("sans", "serif", "mono", "deco")
ESTILOS_FONTSPEC = (("bold", "BoldFont"), ("italic", "ItalicFont"), ("bolditalic", "BoldItalicFont"))
TEMPO_INSTALAR_S = 600          # one package can take a while on a slow connection

_raizes: list[Path] | None = None
_cache_arquivos: dict = {}      # family -> files (or None); cleared by esquecer_raizes()


def no_catalogo(nome: str) -> bool:
    return nome in CATALOGO


def pacote_de(nome: str) -> str | None:
    item = CATALOGO.get(nome)
    return item[0] if item else None


def categoria_de(nome: str) -> str | None:
    item = CATALOGO.get(nome)
    return item[1] if item else None


def raizes() -> list[Path]:
    """Root folders of the MiKTeX trees of this computer (where `fonts/...` lives)."""
    global _raizes
    if _raizes is None:
        candidatas: list[Path] = []
        exe = shutil.which("xelatex")
        if exe:
            p = Path(exe).resolve()
            for pai in p.parents:
                if (pai / "fonts").is_dir() or (pai / "miktex").is_dir():
                    candidatas.append(pai)
                    break
        for var, sub in (("LOCALAPPDATA", "Programs/MiKTeX"), ("APPDATA", "MiKTeX"), ("LOCALAPPDATA", "MiKTeX"),
                         ("ProgramFiles", "MiKTeX"), ("ProgramData", "MiKTeX")):
            base = os.environ.get(var)
            if base:
                candidatas.append(Path(base) / sub)
        vistas, saida = set(), []
        for c in candidatas:
            chave = str(c).lower()
            if chave not in vistas and c.is_dir():
                vistas.add(chave)
                saida.append(c)
        _raizes = saida
    return _raizes


def esquecer_raizes() -> None:
    """Looks for the MiKTeX roots again next time (after an installation a new root may exist)."""
    global _raizes
    _raizes = None
    _cache_arquivos.clear()


def _achar(relativo: str) -> Path | None:
    for r in raizes():
        p = r / relativo
        if p.is_file():
            return p
    return None


def arquivos(nome: str) -> dict[str, Path] | None:
    """{style: file} of an installed catalog family (style = regular/bold/italic/bolditalic); None if not installed."""
    if nome not in _cache_arquivos:
        _cache_arquivos[nome] = _procurar_arquivos(nome)
    return _cache_arquivos[nome]


def _procurar_arquivos(nome: str) -> dict[str, Path] | None:
    item = CATALOGO.get(nome)
    if not item:
        return None
    regular = _achar(item[2]["regular"])
    if regular is None:
        return None
    saida = {"regular": regular}
    for estilo, rel in item[2].items():
        if estilo != "regular":
            p = _achar(rel)
            if p is not None:
                saida[estilo] = p
    return saida


def instalada(nome: str) -> bool:
    return arquivos(nome) is not None


def comando_fontspec(nome: str) -> str | None:
    r"""`\fontspec[Path=...]{nome}` loading the files of an installed catalog family; None if it is not one."""
    arqs = arquivos(nome)
    if not arqs:
        return None
    reg = arqs["regular"]
    partes = [f"Path={reg.parent.as_posix()}/", f"UprightFont={reg.name}"]
    for estilo, chave in ESTILOS_FONTSPEC:
        if estilo in arqs:
            # fontspec looks for the other styles in the same Path: give the path relative to it when it differs
            p = arqs[estilo]
            partes.append(f"{chave}={p.name if p.parent == reg.parent else p.as_posix()}")
    return r"\fontspec[%s]{%s}" % (",".join(partes), nome)


def faltando(nomes) -> list[str]:
    """Catalog families among `nomes` that are not installed (in order, without repetition)."""
    saida = []
    for n in nomes:
        if n and n in CATALOGO and n not in saida and not instalada(n):
            saida.append(n)
    return saida


def pacotes_de(nomes) -> list[str]:
    saida = []
    for n in nomes:
        p = pacote_de(n)
        if p and p not in saida:
            saida.append(p)
    return saida


def comando_instalar(pacotes: list[str]) -> list[str] | None:
    """Command line that installs MiKTeX packages (None if MiKTeX's package manager is not found)."""
    miktex = shutil.which("miktex")
    if miktex:
        return [miktex, "packages", "install", *pacotes]
    mpm = shutil.which("mpm")
    if mpm:
        return [mpm, *[f"--install={p}" for p in pacotes]]
    return None


def instalar(nomes, tempo_s: float = TEMPO_INSTALAR_S) -> tuple[bool, str]:
    """Installs (blocking) the MiKTeX packages of the given families. Returns (ok, message)."""
    pacotes = pacotes_de(faltando(nomes))
    if not pacotes:
        return True, ""
    cmd = comando_instalar(pacotes)
    if cmd is None:
        return False, "MiKTeX package manager not found"
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=tempo_s,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired) as e:
        return False, str(e)
    esquecer_raizes()
    ok = r.returncode == 0 and not faltando(nomes)
    return ok, (r.stderr or r.stdout or "").strip()[-500:]


def usadas_em(apres) -> list[str]:
    """Fonts used anywhere in a presentation (theme, numbering, text boxes, shapes, table cells, master, layouts)."""
    vistas: list[str] = []

    def add(n) -> None:
        if isinstance(n, str) and n and n not in vistas:
            vistas.append(n)

    def de_props(pr: dict) -> None:
        add(pr.get("fonte"))
        for par in pr.get("paragrafos") or []:
            for run in par.get("runs") or []:
                add(run.get("fonte"))
        for cel in pr.get("celulas") or []:
            de_props(cel)
        leg = pr.get("legenda")
        if isinstance(leg, dict):
            add(leg.get("fonte"))

    add(getattr(apres.tema, "fonte", None))
    add((apres.numeracao or {}).get("fonte"))
    slides = list(apres.slides) + [apres.mestre]
    for est in (apres.estilos or {}).values():
        if est.mestre is not None:
            slides.append(est.mestre)
        for c in est.caixas:
            add(c.get("fonte"))
    for s in slides:
        if s is None:
            continue
        for o in s.objetos:
            de_props(o.props)
    return vistas
