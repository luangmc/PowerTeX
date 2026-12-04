"""Changing the slide size of a presentation (no Qt): used by File ▸ Slide size… and by templates made for
another size.

Two ways of fitting the content (`modo`):
- "adaptar": positions and sizes follow the new width and height separately (a box at the right edge stays at the
  right edge); letters keep their size; images keep their proportions, anchored to the side they are near.
- "igual": everything is scaled by the same factor (the smaller one) and centered: nothing is distorted, but the
  letters change size and empty space is left at two edges.
The master slide and the layouts of the template are always adapted ("adaptar"): they are the slide's frame.
"""

from __future__ import annotations

from .modelo import Apresentacao, Objeto

MODOS = ("adaptar", "igual")


def _ancorar(v: float, tam: float, novo: float, escala: float, total: float) -> float:
    """Start, on one axis, of an object resized from `tam` to `novo` while the slide is scaled by `escala`
    (`total` = old slide size): near the start of the slide it keeps the start, near the end it keeps the end,
    in the middle it keeps the center (all scaled)."""
    centro = (v + tam / 2) / total if total else 0.5
    if centro < 1 / 3:
        return v * escala
    if centro > 2 / 3:
        return (v + tam) * escala - novo
    return (v + tam / 2) * escala - novo / 2


def escalar_objetos(objetos, sx: float, sy: float, largura: float, altura: float) -> None:
    """Adapts objects drawn for a slide of `largura` × `altura` to another size (`sx`, `sy` = new/old).
    Positions and sizes follow the slide; images keep their proportions (the smaller factor), anchored to the
    side of the slide they are near (e.g. a logo in the corner stays in the corner)."""
    for o in objetos:
        if o.tipo != "imagem" or abs(sx - sy) < 1e-6:
            o.x, o.y, o.w, o.h = o.x * sx, o.y * sy, o.w * sx, o.h * sy
            if o.tipo == "tabela" and o.props.get("alt_lin"):
                o.props["alt_lin"] = [round(float(h) * sy, 2) for h in o.props["alt_lin"]]
            continue
        s = min(sx, sy)
        nw, nh = o.w * s, o.h * s
        o.x = _ancorar(o.x, o.w, nw, sx, largura)
        o.y = _ancorar(o.y, o.h, nh, sy, altura)
        o.w, o.h = nw, nh


def _escalar_texto(props: dict, s: float) -> None:
    """Multiplies the text sizes (box, pieces, indents, spacing) by `s`."""
    if "tamanho" in props:
        props["tamanho"] = round(float(props["tamanho"]) * s, 1)
    for p in props.get("paragrafos") or []:
        for k in ("recuo", "suspenso", "primeira", "antes", "depois"):
            if isinstance(p.get(k), (int, float)) and p[k] >= 0:
                p[k] = round(p[k] * s, 2)
        for r in p.get("runs") or []:
            if "tam" in r:
                r["tam"] = round(float(r["tam"]) * s, 1)
    for k in ("margem", "fmt_vazio_tam"):
        if isinstance(props.get(k), (int, float)):
            props[k] = round(props[k] * s, 2)


def escalar_por_igual(o: Objeto, s: float, dx: float, dy: float) -> None:
    """Scales one object by `s` (position, size, letters, line thickness, corner radius) and shifts it."""
    o.x, o.y, o.w, o.h = o.x * s + dx, o.y * s + dy, o.w * s, o.h * s
    pr = o.props
    for k in ("espessura", "raio", "sombra_dist"):
        if isinstance(pr.get(k), (int, float)):
            pr[k] = round(pr[k] * s, 2)
    if o.tipo == "tabela":
        if pr.get("alt_lin"):
            pr["alt_lin"] = [round(float(h) * s, 2) for h in pr["alt_lin"]]
        if isinstance(pr.get("alt_min"), (int, float)):
            pr["alt_min"] = round(pr["alt_min"] * s, 2)
        for c in pr.get("celulas") or []:
            _escalar_texto(c, s)
    elif "paragrafos" in pr:
        _escalar_texto(pr, s)


def adaptar_moldura(apres: Apresentacao, largura: float, altura: float) -> None:
    """The master and the layouts (with their text boxes) were drawn for `largura` × `altura`: adapts them to the
    presentation's current size."""
    if not largura or not altura:
        return
    sx, sy = apres.largura / largura, apres.altura / altura
    if abs(sx - 1) < 1e-6 and abs(sy - 1) < 1e-6:
        return
    escalar_objetos(apres.mestre.objetos, sx, sy, largura, altura)
    for e in apres.estilos.values():
        if e.mestre is not None:
            escalar_objetos(e.mestre.objetos, sx, sy, largura, altura)
        for c in e.caixas:
            for k, f in (("x", sx), ("w", sx), ("y", sy), ("h", sy)):
                if isinstance(c.get(k), (int, float)):
                    c[k] = c[k] * f


def mudar_tamanho(apres: Apresentacao, largura: float, altura: float, modo: str = "adaptar") -> None:
    """Changes the slide size to `largura` × `altura` (pt), fitting the slides' content as `modo` says."""
    antiga_w, antiga_h = apres.largura, apres.altura
    if (abs(largura - antiga_w) < 1e-6 and abs(altura - antiga_h) < 1e-6) or largura <= 0 or altura <= 0:
        return
    apres.largura, apres.altura = float(largura), float(altura)
    adaptar_moldura(apres, antiga_w, antiga_h)
    sx, sy = largura / antiga_w, altura / antiga_h
    if modo == "igual":
        s = min(sx, sy)
        dx, dy = (largura - antiga_w * s) / 2, (altura - antiga_h * s) / 2
        for slide in apres.slides:
            for o in slide.objetos:
                escalar_por_igual(o, s, dx, dy)
    else:
        for slide in apres.slides:
            escalar_objetos(slide.objetos, sx, sy, antiga_w, antiga_h)
