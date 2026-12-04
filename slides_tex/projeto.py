"""Saving and opening projects (.slx): a single text file (JSON).

Images stay **linked to the original files**. In the file we write
the path relative to the project folder (so everything can be moved together) and, beside it,
the absolute path as a fallback. When opening, the first one that exists wins.

Images pasted without a source file (screenshots) live in a folder of the program;
so the project does not depend on it, these few files are embedded in the .slx
and recreated when opening (even on another computer).
"""

from __future__ import annotations

import base64
import json
import os
import re
import tempfile
from pathlib import Path

from .inserir import pasta_colados
from .modelo import Apresentacao
from .idioma import N_, tr

EXTENSAO = ".slx"
FILTRO_DIALOGO = N_("Apresentação slides_tex (*.slx)")   # (shown with tr())
VERSAO = 1
MAX_SUBIR_PASTAS = 3     # relative path only if it goes up at most this much ("../../..")


class ErroProjeto(Exception):
    """Invalid project file, or one that could not be written/read."""


def _norm(caminho: str) -> str:
    return os.path.normcase(os.path.normpath(caminho))


def _eh_colado(caminho: str) -> bool:
    return _norm(os.path.dirname(caminho)) == _norm(str(pasta_colados()))


def _relativo(caminho: str, base: Path) -> str:
    """Path relative to the project folder (with /), or the absolute one itself if not worth it."""
    try:
        rel = os.path.relpath(caminho, base)
    except ValueError:      # another drive
        return caminho.replace("\\", "/")
    if rel.replace("\\", "/").split("/").count("..") > MAX_SUBIR_PASTAS:
        return caminho.replace("\\", "/")
    return rel.replace("\\", "/")


def objetos_do_dict(d: dict):
    """All the objects (dictionaries) of a project/template: slides, master slide and layout masters."""
    for s in d.get("slides", []):
        yield from s.get("objetos", [])
    if d.get("mestre"):
        yield from d["mestre"].get("objetos", [])
    for e in (d.get("estilos") or {}).values():
        if isinstance(e, dict) and e.get("mestre"):
            yield from e["mestre"].get("objetos", [])


def salvar(apres: Apresentacao, caminho: str | Path) -> None:
    caminho = Path(caminho)
    base = caminho.parent.resolve()
    d = apres.para_dict()
    colados: dict[str, str] = {}
    for o in objetos_do_dict(d):
        if o["tipo"] != "imagem" or not o["props"].get("arquivo"):
            continue
        arq = o["props"]["arquivo"]
        if _eh_colado(arq):
            if os.path.isfile(arq):
                nome = os.path.basename(arq)
                colados[nome] = base64.b64encode(Path(arq).read_bytes()).decode("ascii")
                o["props"]["arquivo"] = "colados/" + nome
            continue
        o["props"]["arquivo_abs"] = arq.replace("\\", "/")
        o["props"]["arquivo"] = _relativo(arq, base)
    d["colados"] = colados
    texto = json.dumps(d, ensure_ascii=False, indent=1)
    try:
        # writes to a temporary file and swaps: if something fails halfway, the old project stays intact
        fd, tmp = tempfile.mkstemp(prefix=".slx_", suffix=".tmp", dir=str(base))
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(texto)
        os.replace(tmp, caminho)
    except OSError as e:
        raise ErroProjeto(tr("Não foi possível salvar em\n{caminho}\n\n{e}", caminho=caminho, e=e)) from e


def abrir(caminho: str | Path, base: str | Path | None = None) -> Apresentacao:
    """Reads a `.slx`. `base` = folder the relative image paths are relative to (default: the file's folder;
    the version history reads its copies with the project folder)."""
    caminho = Path(caminho)
    try:
        d = json.loads(caminho.read_text(encoding="utf-8"))
    except OSError as e:
        raise ErroProjeto(tr("Não foi possível ler\n{caminho}\n\n{e}", caminho=caminho, e=e)) from e
    except json.JSONDecodeError as e:
        raise ErroProjeto(tr("O arquivo não é um projeto válido:\n{name}\n\n{e}", name=caminho.name, e=e)) from e
    if not isinstance(d, dict) or "slides" not in d:
        raise ErroProjeto(tr("O arquivo não é um projeto do slides_tex:\n{name}", name=caminho.name))
    if int(d.get("versao", 1)) > VERSAO:
        raise ErroProjeto(tr("Este projeto foi criado por uma versão mais nova do programa (formato {versao}). "
                             "Atualize o PowerTeX para abri-lo.", versao=d["versao"]))

    base = Path(base).resolve() if base else caminho.parent.resolve()
    colados_dir = pasta_colados()
    for nome, b64 in (d.get("colados") or {}).items():       # recreates the embedded screenshots
        destino = colados_dir / os.path.basename(nome)
        if not destino.exists():
            destino.write_bytes(base64.b64decode(b64))
    for o in objetos_do_dict(d):
        if o.get("tipo") != "imagem":
            continue
        p = o["props"]
        arq = p.get("arquivo", "")
        abs_ = p.pop("arquivo_abs", None)
        if arq.startswith("colados/"):
            p["arquivo"] = str(colados_dir / arq.split("/", 1)[1])
        elif arq:
            resolvido = arq if os.path.isabs(arq) else str((base / arq).resolve())
            if not os.path.isfile(resolvido) and abs_ and os.path.isfile(abs_):
                resolvido = abs_
            p["arquivo"] = os.path.normpath(resolvido)
    try:
        return Apresentacao.de_dict(d)
    except (KeyError, TypeError, ValueError) as e:
        raise ErroProjeto(tr("Projeto com dados inválidos ({e}).", e=e)) from e


# LaTeX commands that, inside $...$, could read/write files or run programs.
_SUSPEITOS = re.compile(
    r"\\(write18|write|immediate|openout|openin|input|include|read|catcode|csname|"
    r"directlua|usepackage|RequirePackage|ShellEscape|newwrite|newread)\b")


def comandos_suspeitos(apres: Apresentacao) -> set[str]:
    """Potentially dangerous commands present in the texts (to warn when opening)."""
    achados: set[str] = set()
    for s in apres.todos_os_slides():
        for o in s.objetos:
            if o.tipo == "tabela":
                fontes = [c for c in o.props.get("celulas", [])]
            elif o.tipo in ("texto", "forma"):
                fontes = [o.props]
            else:
                continue
            for pr in fontes:
                for par in pr.get("paragrafos", []):
                    for r in par["runs"]:
                        achados.update("\\" + m.group(1) for m in _SUSPEITOS.finditer(r["t"]))
    return achados
