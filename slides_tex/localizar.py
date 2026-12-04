"""Find and replace in the texts of the presentation (no Qt).

The texts searched are those of text boxes, shapes and table cells of every slide, in slide and layer
order. A position is counted in the plain text of the box (paragraphs joined by "\\n"), which is also the
position of the character in the text editor (`QTextDocument`), so a match can be selected there.
Replacing keeps the formatting: the new text takes the formatting of the first replaced character.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from . import tabela
from . import texto_rico as T
from .modelo import Apresentacao, Objeto, tem_texto


@dataclass(frozen=True)
class Ocorrencia:
    slide: int              # slide index
    obj: str                # object id
    celula: int | None      # table cell index (None = the object's own text)
    inicio: int
    fim: int


def _regex(busca: str, caso: bool, palavra: bool) -> re.Pattern | None:
    if not busca:
        return None
    padrao = re.escape(busca)
    if palavra:
        padrao = r"(?<!\w)" + padrao + r"(?!\w)"
    return re.compile(padrao, 0 if caso else re.IGNORECASE)


def intervalos(texto: str, busca: str, caso: bool = False, palavra: bool = False) -> list[tuple[int, int]]:
    rx = _regex(busca, caso, palavra)
    return [(m.start(), m.end()) for m in rx.finditer(texto)] if rx else []


def textos(apres: Apresentacao):
    """(slide index, object, cell index or None, props with "paragrafos") of every text, in order."""
    for i, s in enumerate(apres.slides):
        for o in s.objetos:
            if o.tipo == "tabela":
                ncol = tabela.n_colunas(o)
                for k, cel in enumerate(o.props.get("celulas", [])):
                    r, c = divmod(k, ncol)
                    if not tabela.coberta(o, r, c):
                        yield i, o, k, cel
            elif tem_texto(o):
                yield i, o, None, o.props


def props_de(apres: Apresentacao, oc: Ocorrencia) -> tuple[Objeto, dict] | None:
    if not 0 <= oc.slide < len(apres.slides):
        return None
    o = next((x for x in apres.slides[oc.slide].objetos if x.id == oc.obj), None)
    if o is None:
        return None
    if oc.celula is None:
        return o, o.props
    cels = o.props.get("celulas", [])
    return (o, cels[oc.celula]) if 0 <= oc.celula < len(cels) else None


def todas(apres: Apresentacao, busca: str, caso: bool = False, palavra: bool = False) -> list[Ocorrencia]:
    saida = []
    for i, o, k, pr in textos(apres):
        for a, b in intervalos(T.texto_plano(pr["paragrafos"]), busca, caso, palavra):
            saida.append(Ocorrencia(i, o.id, k, a, b))
    return saida


def proxima(apres: Apresentacao, busca: str, caso: bool = False, palavra: bool = False,
            depois_de: Ocorrencia | None = None, slide_inicial: int = 0) -> Ocorrencia | None:
    """The next match after `depois_de` (or from the beginning of `slide_inicial`), going back to the start
    at the end."""
    lista = todas(apres, busca, caso, palavra)
    if not lista:
        return None
    ordem = {}
    for n, (i, o, k, _pr) in enumerate(textos(apres)):
        ordem[(o.id, k)] = (i, n)

    def chave(oc: Ocorrencia) -> tuple:
        return (*ordem.get((oc.obj, oc.celula), (oc.slide, 0)), oc.inicio)
    if depois_de is not None:
        ref = (*ordem.get((depois_de.obj, depois_de.celula), (depois_de.slide, 0)), depois_de.inicio)
        seguintes = [oc for oc in lista if chave(oc) > ref]
    else:
        seguintes = [oc for oc in lista if oc.slide >= slide_inicial]
    return min(seguintes or lista, key=chave)


def _trocar(par: dict, a: int, b: int, novo: str) -> None:
    """Replaces characters a..b of the paragraph by `novo`, with the formatting of the 1st replaced character."""
    chars = [(c, {k: v for k, v in r.items() if k != "t"}) for r in par["runs"] for c in r["t"]]
    fmt = chars[a][1] if a < len(chars) else (chars[a - 1][1] if chars else {})
    chars[a:b] = [(c, fmt) for c in novo]
    runs: list[dict] = []
    for c, f in chars:
        if runs and {k: v for k, v in runs[-1].items() if k != "t"} == f:
            runs[-1]["t"] += c
        else:
            runs.append({"t": c, **f})
    par["runs"] = runs


def substituir_intervalo(props: dict, inicio: int, fim: int, novo: str) -> bool:
    """Replaces the characters inicio..fim of the plain text (it must not cross a paragraph break)."""
    pos = 0
    for par in props["paragrafos"]:
        n = sum(len(r["t"]) for r in par["runs"])
        if pos <= inicio and fim <= pos + n:
            _trocar(par, inicio - pos, fim - pos, novo)
            props["paragrafos"] = T.normalizar(props["paragrafos"])
            return True
        pos += n + 1
    return False


def substituir_tudo(props: dict, busca: str, novo: str, caso: bool = False, palavra: bool = False) -> int:
    """Replaces every match in the text (paragraph by paragraph). Returns how many."""
    total = 0
    for par in props["paragrafos"]:
        texto = "".join(r["t"] for r in par["runs"])
        for a, b in reversed(intervalos(texto, busca, caso, palavra)):
            _trocar(par, a, b, novo)
            total += 1
    if total:
        props["paragrafos"] = T.normalizar(props["paragrafos"])
    return total
