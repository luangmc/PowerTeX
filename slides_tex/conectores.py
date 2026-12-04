"""Connectors: lines/arrows whose ends are attached to other objects (no Qt).

An open path (`caminho`) may have `props["liga_ini"]` / `props["liga_fim"]` = {"obj": id, "ponto": "n"|"e"|"s"|"o"}:
that end stays on the middle of the top/right/bottom/left side of the object (with its rotation). The geometry of
the line is DERIVED from the objects: `atualizar(slide)` recomputes it whenever something changes (also after
undo/redo), so it never needs its own undo step.
"""

from __future__ import annotations

from . import geometria as G
from .modelo import Objeto, Slide

PONTOS = {"n": (0.5, 0.0), "e": (1.0, 0.5), "s": (0.5, 1.0), "o": (0.0, 0.5)}
LIGAVEIS = ("texto", "forma", "imagem", "tabela")


def pontos_de_conexao(o: Objeto) -> dict[str, tuple[float, float]]:
    """Connection points of the object (middle of each side), in slide coordinates (rotation applied)."""
    centro = (o.x + o.w / 2, o.y + o.h / 2)
    return {n: G.rotacionar((o.x + fx * o.w, o.y + fy * o.h), centro, o.rotacao) for n, (fx, fy) in PONTOS.items()}


def eh_conectavel(o: Objeto) -> bool:
    """Open path with only 2 points (a straight line or arrow)."""
    return o.tipo == "caminho" and not o.props.get("fechado") and len(o.props.get("pontos", [])) == 2


def mais_perto(slide: Slide, p: tuple[float, float], tol: float, excluir: set = frozenset()):
    """(object id, point name, position) of the nearest connection point within `tol`, or None."""
    melhor = None
    for o in slide.objetos:
        if o.tipo not in LIGAVEIS or o.id in excluir:
            continue
        for nome, q in pontos_de_conexao(o).items():
            d = ((q[0] - p[0]) ** 2 + (q[1] - p[1]) ** 2) ** 0.5
            if d <= tol and (melhor is None or d < melhor[0]):
                melhor = (d, o.id, nome, q)
    return None if melhor is None else melhor[1:]


def ponto_ligado(slide: Slide, liga) -> tuple[float, float] | None:
    if not isinstance(liga, dict):
        return None
    alvo = next((o for o in slide.objetos if o.id == liga.get("obj")), None)
    if alvo is None or liga.get("ponto") not in PONTOS:
        return None
    return pontos_de_conexao(alvo)[liga["ponto"]]


def geometria_com_extremos(o: Objeto, ini, fim) -> tuple[float, float, float, float, list] | None:
    """New (x, y, w, h, fractions) of the line with its ends at `ini`/`fim` (None = keeps that end)."""
    visuais = G.pontos_visuais(o.x, o.y, o.w, o.h, o.rotacao, o.props["pontos"])
    if ini is not None:
        visuais[0] = ini
    if fim is not None:
        visuais[-1] = fim
    x, y, w, h, frac = G.caixa_dos_pontos(visuais, (0.0, 0.0), 0.0)
    return x, y, w, h, frac


def atualizar(slide: Slide | None) -> list[Objeto]:
    """Puts the attached ends of every connector of the slide back on their objects. Returns the lines that changed."""
    mudaram = []
    if slide is None:
        return mudaram
    for o in slide.objetos:
        if not eh_conectavel(o) or not (o.props.get("liga_ini") or o.props.get("liga_fim")):
            continue
        ini = ponto_ligado(slide, o.props.get("liga_ini"))
        fim = ponto_ligado(slide, o.props.get("liga_fim"))
        if ini is None and fim is None:
            continue
        x, y, w, h, frac = geometria_com_extremos(o, ini, fim)
        novo = (round(x, 3), round(y, 3), round(w, 3), round(h, 3), [[round(a, 6), round(b, 6)] for a, b in frac])
        atual = (round(o.x, 3), round(o.y, 3), round(o.w, 3), round(o.h, 3),
                 [[round(a, 6), round(b, 6)] for a, b in o.props["pontos"]])
        if novo != atual or abs(o.rotacao) > 1e-9:
            o.x, o.y, o.w, o.h = x, y, w, h
            o.rotacao = 0.0
            o.props["pontos"] = [list(p) for p in frac]
            mudaram.append(o)
    return mudaram


def ligar_extremo(slide: Slide, o: Objeto, qual: str, tol: float) -> bool:
    """Attaches end `qual` ("ini"/"fim") of line `o` to the nearest connection point (or detaches it if there is
    none within `tol`). Returns True if it is attached."""
    if not eh_conectavel(o):
        return False
    visuais = G.pontos_visuais(o.x, o.y, o.w, o.h, o.rotacao, o.props["pontos"])
    p = visuais[0] if qual == "ini" else visuais[-1]
    achado = mais_perto(slide, p, tol, {o.id})
    chave = "liga_" + qual
    if achado is None:
        o.props.pop(chave, None)
        return False
    o.props[chave] = {"obj": achado[0], "ponto": achado[1]}
    return True
