"""Arranging objects: visual boxes, align, distribute, groups and copies.

Pure functions (no Qt) on `Objeto`. A **group** is a set of objects that
share the same `props["grupo"]`; in the document they are still plain
objects, so drawing, thumbnails and PDF do not need to know about groups.
"""

from __future__ import annotations

import copy

from . import geometria as G
from .modelo import Objeto, novo_id

Caixa = tuple[float, float, float, float]   # x0, y0, x1, y1


def bbox_visual(o: Objeto) -> Caixa:
    """Smallest (axis-aligned) rectangle containing the object, with the rotation applied."""
    if o.tipo == "caminho":
        pts = G.pontos_visuais(o.x, o.y, o.w, o.h, o.rotacao, o.props["pontos"])
    else:
        c = (o.x + o.w / 2, o.y + o.h / 2)
        quinas = [(o.x, o.y), (o.x + o.w, o.y), (o.x + o.w, o.y + o.h), (o.x, o.y + o.h)]
        pts = [G.rotacionar(q, c, o.rotacao) for q in quinas]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def uniao(caixas: list[Caixa]) -> Caixa:
    return (min(c[0] for c in caixas), min(c[1] for c in caixas),
            max(c[2] for c in caixas), max(c[3] for c in caixas))


def bbox_de(objs: list[Objeto]) -> Caixa:
    return uniao([bbox_visual(o) for o in objs])


# ------------------------------------------------------------------------ grupos
def grupo_de(o: Objeto) -> str | None:
    return o.props.get("grupo") or None


def unidades(objs: list[Objeto]) -> list[list[Objeto]]:
    """Groups the objects into "units": each group counts as one; loose objects, one by one."""
    por_grupo: dict[str, list[Objeto]] = {}
    saida: list[list[Objeto]] = []
    for o in objs:
        g = grupo_de(o)
        if g is None:
            saida.append([o])
        elif g in por_grupo:
            por_grupo[g].append(o)
        else:
            por_grupo[g] = [o]
            saida.append(por_grupo[g])
    return saida


def membros_do_grupo(todos: list[Objeto], grupo: str) -> list[Objeto]:
    return [o for o in todos if grupo_de(o) == grupo]


def copiar_objetos(objs: list[Objeto], dx: float = 0.0, dy: float = 0.0) -> list[Objeto]:
    """Independent copies (new ids). Copied groups become NEW, separate groups."""
    mapa: dict[str, str] = {}
    copias = []
    for o in objs:
        c = o.duplicar(dx, dy)
        g = grupo_de(c)
        if g is not None:
            c.props["grupo"] = mapa.setdefault(g, novo_id())
        copias.append(c)
    return copias


# ---------------------------------------------------------------- alinhar/distribuir
MODOS_ALINHAR = ("esquerda", "centro", "direita", "topo", "meio", "base")


def alinhar(objs: list[Objeto], modo: str, slide: Caixa) -> dict[str, tuple[float, float]]:
    """Offsets (dx, dy) per object id to align.

    With a single unit, aligns to the slide; with several, to the box that contains them.
    """
    unids = unidades(objs)
    caixas = [bbox_de(u) for u in unids]
    ref = slide if len(unids) == 1 else uniao(caixas)
    desloc: dict[str, tuple[float, float]] = {}
    for u, (x0, y0, x1, y1) in zip(unids, caixas):
        dx = dy = 0.0
        if modo == "esquerda":
            dx = ref[0] - x0
        elif modo == "direita":
            dx = ref[2] - x1
        elif modo == "centro":
            dx = (ref[0] + ref[2]) / 2 - (x0 + x1) / 2
        elif modo == "topo":
            dy = ref[1] - y0
        elif modo == "base":
            dy = ref[3] - y1
        elif modo == "meio":
            dy = (ref[1] + ref[3]) / 2 - (y0 + y1) / 2
        for o in u:
            desloc[o.id] = (dx, dy)
    return desloc


def distribuir(objs: list[Objeto], eixo: str) -> dict[str, tuple[float, float]]:
    """Spaces the units evenly between the first and the last ("h" or "v")."""
    unids = unidades(objs)
    if len(unids) < 3:
        return {}
    i0, i1 = (0, 2) if eixo == "h" else (1, 3)
    itens = sorted(((bbox_de(u), u) for u in unids), key=lambda t: t[0][i0])
    primeiro, ultimo = itens[0][0], itens[-1][0]
    ocupado = sum(c[i1] - c[i0] for c, _ in itens)
    vao = ((ultimo[i1] - primeiro[i0]) - ocupado) / (len(itens) - 1)
    desloc: dict[str, tuple[float, float]] = {}
    cursor = primeiro[i0]
    for c, u in itens:
        d = cursor - c[i0]
        for o in u:
            desloc[o.id] = (d, 0.0) if eixo == "h" else (0.0, d)
        cursor += (c[i1] - c[i0]) + vao
    return desloc


# ------------------------------------------------------------------------ camadas
def reordenar(todos: list[Objeto], selecionados: list[Objeto], modo: str) -> list[Objeto]:
    """New stacking order (first = back). Modes: frente, tras, avancar, recuar.

    The selected objects keep their relative order.
    """
    ids = {o.id for o in selecionados}
    marcados = [o for o in todos if o.id in ids]
    if modo == "frente":
        return [o for o in todos if o.id not in ids] + marcados
    if modo == "tras":
        return marcados + [o for o in todos if o.id not in ids]
    nova = list(todos)
    if modo == "avancar":                     # up one level: from the top down
        for i in range(len(nova) - 2, -1, -1):
            if nova[i].id in ids and nova[i + 1].id not in ids:
                nova[i], nova[i + 1] = nova[i + 1], nova[i]
    elif modo == "recuar":                    # down one level: from the bottom up
        for i in range(1, len(nova)):
            if nova[i].id in ids and nova[i - 1].id not in ids:
                nova[i], nova[i - 1] = nova[i - 1], nova[i]
    return nova


# ----------------------------------------------------------- clipboard
FORMATO_MIME = "application/x-slides-tex-objetos"


def serializar(objs: list[Objeto]) -> str:
    import json
    return json.dumps({"versao": 1, "objetos": [o.para_dict() for o in objs]}, ensure_ascii=False)


def desserializar(texto: str) -> list[Objeto]:
    import json
    d = json.loads(texto)
    return [Objeto.de_dict(x) for x in d["objetos"]]


def colar_copias(objs: list[Objeto], dx: float, dy: float) -> list[Objeto]:
    """Objects read from the clipboard, with new ids and new groups."""
    return copiar_objetos([copy.deepcopy(o) for o in objs], dx, dy)


# ------------------------------------------------------------------------ flip
def espelhar(objs: list[Objeto], eixo: str) -> None:
    """Flips the objects horizontally (`eixo` "h") or vertically ("v") as a whole, inside the box of the selection
    Lines and arrows have their points mirrored; shapes and images get the flag
    `espelhar_h`/`espelhar_v` (drawn mirrored); text is moved but stays readable. The rotation is negated."""
    if not objs:
        return
    x0, y0, x1, y1 = bbox_de(objs)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    for o in objs:
        ox, oy = o.x + o.w / 2, o.y + o.h / 2
        if eixo == "h":
            o.x = 2 * cx - ox - o.w / 2
        else:
            o.y = 2 * cy - oy - o.h / 2
        if abs(o.rotacao) > 1e-9:
            o.rotacao = round((-o.rotacao) % 360.0, 6)
        if o.tipo == "caminho":
            k = 0 if eixo == "h" else 1
            for p in o.props["pontos"]:
                p[k] = round(1.0 - p[k], 6)
        elif o.tipo in ("forma", "imagem"):
            chave = "espelhar_h" if eixo == "h" else "espelhar_v"
            if o.props.get(chave):
                o.props.pop(chave)
            else:
                o.props[chave] = True
