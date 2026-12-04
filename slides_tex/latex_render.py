"""Rendering of LaTeX fragments to vector SVG.

Pipeline: XeLaTeX (-no-pdf, produces .xdv) -> dvisvgm (glyphs converted to
paths, so Qt shows them without depending on fonts embedded in the SVG).

The SVG size is the box laid out by TeX (see PAGINA), not just the "ink"
of the text, so the alignment on the slide is predictable.

Performance:
- Results are cached on disk, indexed by a hash of the content.
- `render_lote` compiles several fragments in a single XeLaTeX call (the
  fixed cost of ~1.5 s is paid only once). If the batch fails, it tries one by one
  to isolate which fragment has the error.
- An attempt to precompile the preamble into a format (.fmt) failed with
  MiKTeX (the generated format does not load, and a BOM makes MiKTeX ignore the %&format line).
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .config import pasta_dados
from .idioma import tr

CACHE_DIR = pasta_dados() / "cache" / "latex"      # in the user's data folder (also works in the .exe)
TEMPO_LIMITE = 180  # seconds per compilation

# The preamble has two versions. Math (amsmath + unicode-math) costs ~0.6 s of
# compilation, so it is only loaded when the text has equations ($...$ or \[...\]).
PREAMBULO_TEXTO = r"""\documentclass{article}
\usepackage{fontspec}
\usepackage{xcolor}
\usepackage[normalem]{ulem}
"""
PREAMBULO_MATEMATICA = r"""\usepackage{amsmath,amssymb}
\usepackage{unicode-math}
"""
PREAMBULO_FIM = r"""\pagestyle{empty}
\hoffset=-1in \voffset=-1in
\begin{document}
"""


def usa_matematica(corpo: str) -> bool:
    """Does the LaTeX code have equations? (real $, not the escaped dollar sign \\$)"""
    return "$" in corpo.replace("\\$", "") or "\\[" in corpo or "\\(" in corpo


def _preambulo(corpo: str) -> str:
    link = r"\newcommand{\pxlink}[2]{#2}" + "\n" if "\\pxlink" in corpo else ""      # (on screen the link only has the style; the PDF is the clickable one)
    return (PREAMBULO_TEXTO + (PREAMBULO_MATEMATICA if usa_matematica(corpo) else "") + link + PREAMBULO_FIM)

# Each fragment becomes a page of the exact size of the box laid out by TeX
# (width x (height+depth)). dvisvgm reads the size from the "papersize".
# That way the SVG has the real dimensions of the box — not just the "ink" of the glyphs —
# and the alignment (center/right) and the line heights are correct.
PAGINA = r"""\setbox0=\hbox{%s}\dimen0=\ht0 \advance\dimen0 by \dp0
\shipout\vbox{\special{papersize=\the\wd0,\the\dimen0}\box0}
"""


class LatexError(RuntimeError):
    """Error compiling the LaTeX fragment."""


@dataclass
class RenderResult:
    svg_path: Path
    from_cache: bool


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=TEMPO_LIMITE,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired as e:
        raise LatexError(tr("Tempo esgotado ao executar {v1}.", v1=cmd[0])) from e
    except FileNotFoundError as e:
        raise LatexError(tr("Programa não encontrado: {v1}. O MiKTeX está instalado?", v1=cmd[0])) from e


def _corpo(body: str, width_pt: float | None) -> str:
    if width_pt is not None:
        # bp = 1/72 inch: the same unit as the slide (and the dvisvgm SVG)
        return "\\begin{minipage}[t]{%.2fbp}\n%s\n\\end{minipage}" % (width_pt, body)
    return body


def _chave(corpo: str) -> str:
    return hashlib.sha256((_preambulo(corpo) + corpo).encode("utf-8")).hexdigest()[:24]


def chave_de(body: str, width_pt: float | None = None) -> str:
    """Stable identifier of the result (changes if the content or the preamble changes)."""
    return _chave(_corpo(body, width_pt))


def consultar_cache(body: str, width_pt: float | None = None) -> Path | None:
    """Path of the SVG if it is already cached (without compiling anything)."""
    p = CACHE_DIR / f"{chave_de(body, width_pt)}.svg"
    return p if p.exists() else None


def render_fragment(body: str, width_pt: float | None = None) -> RenderResult:
    """Compiles `body` (LaTeX code) and returns the path of an SVG.

    `width_pt`: if given, the content is laid out in a box of this width
    (automatic line breaks). If None, the width is the content's own.
    """
    r = render_lote([(body, width_pt)])[0]
    if isinstance(r, LatexError):
        raise r
    return r


def render_lote(itens: list[tuple[str, float | None]]) -> list[RenderResult | LatexError]:
    """Renders several fragments; returns, in the same order, the result or the error of each one."""
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    resultados: list[RenderResult | LatexError | None] = [None] * len(itens)
    faltam: list[tuple[int, str, str]] = []   # (position, body, key)
    for i, (body, w) in enumerate(itens):
        corpo = _corpo(body, w)
        chave = _chave(corpo)
        saida = CACHE_DIR / f"{chave}.svg"
        if saida.exists():
            resultados[i] = RenderResult(saida, True)
        else:
            faltam.append((i, corpo, chave))

    # fragments with and without equations compile in separate batches (different preambles)
    for com_matematica in (False, True):
        grupo = [f for f in faltam if usa_matematica(f[1]) == com_matematica]
        if not grupo:
            continue
        try:
            svgs = _compilar([c for _, c, _ in grupo])
            for (i, _, chave), svg in zip(grupo, svgs):
                saida = CACHE_DIR / f"{chave}.svg"
                _mover(svg, saida)
                resultados[i] = RenderResult(saida, False)
        except LatexError as erro:
            if len(grupo) == 1:
                resultados[grupo[0][0]] = erro
            else:  # isolates the problematic fragment by compiling one by one
                for i, corpo, chave in grupo:
                    try:
                        (svg,) = _compilar([corpo])
                        saida = CACHE_DIR / f"{chave}.svg"
                        _mover(svg, saida)
                        resultados[i] = RenderResult(saida, False)
                    except LatexError as e:
                        resultados[i] = e
    return resultados  # type: ignore[return-value]


def _mover(origem: Path, destino: Path) -> None:
    """Moves the finished SVG into the cache. Between different drives (e.g. temporary on C: and cache on G:)
    os.replace fails: copies to a provisional name next to the destination and swaps at once (the cache never
    ends up with a half-written file)."""
    try:
        os.replace(origem, destino)
    except OSError:
        provisorio = destino.with_name(destino.name + f".{os.getpid()}.tmp")
        shutil.copyfile(origem, provisorio)
        os.replace(provisorio, destino)
        try:
            os.remove(origem)
        except OSError:
            pass


def _compilar(corpos: list[str]) -> list[Path]:
    """Compiles the bodies in a single document (one page each). Returns the temporary SVGs.

    The returned files stay in a temporary directory that is NOT deleted
    here; the caller moves the files to the cache (_mover). The leftovers
    are cleaned by the operating system.
    """
    tmpdir = Path(tempfile.mkdtemp(prefix="slides_tex_"))
    fonte = _preambulo(corpos[0]) + "".join(PAGINA % c for c in corpos) + "\\end{document}\n"
    (tmpdir / "frag.tex").write_text(fonte, encoding="utf-8")

    xe = _run(["xelatex", "-no-pdf", "-no-shell-escape", "-interaction=nonstopmode",
               "-halt-on-error", "frag.tex"], tmpdir)
    if xe.returncode != 0 or not (tmpdir / "frag.xdv").exists():
        raise LatexError(_extrair_erro(xe.stdout))

    n = len(corpos)
    dv = _run(["dvisvgm", "--no-fonts", "--bbox=papersize", f"--page=1-{n}",
               "-o", "frag-%p.svg", "frag.xdv"], tmpdir)
    arquivos = [tmpdir / f"frag-{i}.svg" for i in range(1, n + 1)]
    if n == 1 and not arquivos[0].exists():  # with a single page, dvisvgm may omit the number
        alt = sorted(tmpdir.glob("frag*.svg"))
        arquivos = alt[:1]
    if dv.returncode != 0 or not all(a.exists() for a in arquivos):
        raise LatexError("dvisvgm falhou:\n" + (dv.stderr or dv.stdout)[-600:])
    return arquivos


def _extrair_erro(log: str) -> str:
    """Takes the relevant lines of the LaTeX log (those starting with '!')."""
    lines = log.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("!"):
            return "\n".join(lines[i:i + 4])
    return tr("Erro desconhecido ao compilar o LaTeX.") + "\n" + "\n".join(lines[-10:])


_RE_VIEWBOX = re.compile(r"viewBox=['\"]\s*([-\d.eE]+)\s+([-\d.eE]+)\s+([-\d.eE]+)\s+([-\d.eE]+)")


def tamanho_svg(caminho: Path) -> tuple[float, float]:
    """Width and height (pt) of the SVG, read from the header."""
    with open(caminho, "r", encoding="utf-8") as f:
        cabecalho = f.read(600)
    m = _RE_VIEWBOX.search(cabecalho)
    if not m:
        raise LatexError(tr("SVG sem viewBox: {c}", c=caminho))
    return float(m.group(3)), float(m.group(4))
