"""Geometry of shapes and paths (no Qt).

Used both to draw on screen and to export to TikZ, so that
the editor and the PDF show exactly the same curve.

"Local" coordinates: origin at the top-left corner of the object's box
(without rotation), y axis pointing down.
"""

from __future__ import annotations

import math

Ponto = tuple[float, float]


# ----------------------------------------------------------------- line style
def padrao_tracejado(estilo: str, espessura: float) -> list[float] | None:
    """[dash, gap] in bp (absolute); None = solid line."""
    esp = max(espessura, 0.5)
    if estilo == "tracejado":
        return [max(6.0, 3.0 * esp), max(4.0, 2.0 * esp)]
    if estilo == "pontilhado":
        return [esp, max(2.0, 2.0 * esp)]
    return None


# ------------------------------------------------------------------- formas simples
def poligono_da_forma(forma: str, w: float, h: float) -> list[Ponto] | None:
    """Vertices of polygonal shapes (diamond, triangle). None for the others."""
    if forma == "losango":
        return [(w / 2, 0), (w, h / 2), (w / 2, h), (0, h / 2)]
    if forma == "triangulo":
        return [(w / 2, 0), (w, h), (0, h)]
    return _poligono_extra(forma, w, h)


# ------------------------------------------------- braces, brackets, parentheses
# Open shapes (only the outline is drawn). Each one is a list of strokes; a stroke is a list of
# commands ("M", p) move, ("L", p) line, ("C", c1, c2, p) cubic Bézier.
FORMAS_ABERTAS = ("chave_esq", "chave_dir", "colchete_esq", "colchete_dir",
                  "parentese_esq", "parentese_dir", "chaves", "colchetes", "parenteses")
_K = 0.5523    # Bézier constant of a quarter ellipse


def _parentese(w: float, h: float) -> list:
    """"(" filling the box: half ellipse with radius w, h/2."""
    k = _K
    return [("M", (w, 0)),
            ("C", (w - k * w, 0), (0, h / 2 - k * h / 2), (0, h / 2)),
            ("C", (0, h / 2 + k * h / 2), (w - k * w, h), (w, h))]


def _colchete(w: float, h: float) -> list:
    return [("M", (w, 0)), ("L", (0, 0)), ("L", (0, h)), ("L", (w, h))]


def _chave(w: float, h: float) -> list:
    """"{" filling the box: tip in the middle of the left side."""
    k, rx = _K, w / 2
    ry = min(h / 4, max(w / 2, h * 0.08))
    m = h / 2
    return [("M", (w, 0)),
            ("C", (w - k * rx, 0), (rx, ry - k * ry), (rx, ry)),
            ("L", (rx, m - ry)),
            ("C", (rx, m - ry + k * ry), (k * rx, m), (0, m)),
            ("C", (k * rx, m), (rx, m + ry - k * ry), (rx, m + ry)),
            ("L", (rx, h - ry)),
            ("C", (rx, h - ry + k * ry), (w - k * rx, h), (w, h))]


def _transformar(traco: list, f) -> list:
    return [(cmd[0], *[f(p) for p in cmd[1:]]) for cmd in traco]


def tracos_da_forma_aberta(forma: str, w: float, h: float, espessura: float = 0.0) -> list | None:
    """Strokes of a brace/bracket/parenthesis shape (local coordinates); None for the other shapes.
    The strokes are moved in by half the line thickness, so the line stays inside the box."""
    if forma not in FORMAS_ABERTAS:
        return None
    m = min(max(espessura, 0.0) / 2, w / 4, h / 4)
    if m > 0:
        tracos = tracos_da_forma_aberta(forma, w - 2 * m, h - 2 * m)
        return [_transformar(t, lambda p: (p[0] + m, p[1] + m)) for t in tracos]
    base = {"chave": _chave, "colchete": _colchete, "parentese": _parentese}
    tipo = forma.split("_")[0].rstrip("s")       # "chaves" -> "chave", "colchete_esq" -> "colchete"
    if forma.endswith("_esq"):
        return [base[tipo](w, h)]
    if forma.endswith("_dir"):
        return [_transformar(base[tipo](w, h), lambda p: (w - p[0], p[1]))]
    # pair: one on each side, narrow in proportion to the height
    fator = {"chave": 0.12, "colchete": 0.08, "parentese": 0.12}[tipo]
    ws = min(w / 2, max(4.0, h * fator))
    esq = base[tipo](ws, h)
    return [esq, _transformar(esq, lambda p: (w - p[0], p[1]))]


# ----------------------------------------------------------------------- caminhos
def pontos_locais(pontos_frac: list[list[float]], w: float, h: float) -> list[Ponto]:
    return [(fx * w, fy * h) for fx, fy in pontos_frac]


def segmentos_bezier(pts: list[Ponto], fechado: bool) -> list[tuple[Ponto, Ponto, Ponto, Ponto]]:
    """Smooth curve passing through all the points (Catmull-Rom converted to cubic Bézier).

    Returns segments (p0, control1, control2, p1). With `fechado`, includes the
    segment back to the first point.
    """
    n = len(pts)
    if n < 2:
        return []
    segs = []
    total = n if fechado else n - 1
    for i in range(total):
        p1, p2 = pts[i], pts[(i + 1) % n]
        if fechado:
            p0, p3 = pts[(i - 1) % n], pts[(i + 2) % n]
        else:
            p0 = pts[i - 1] if i > 0 else p1
            p3 = pts[i + 2] if i + 2 < n else p2
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        segs.append((p1, c1, c2, p2))
    return segs


def comprimento_seta(espessura: float) -> float:
    return max(8.0, 4.0 * espessura + 6.0)


def largura_seta(espessura: float) -> float:
    return 0.8 * comprimento_seta(espessura)


def direcao(a: Ponto, b: Ponto) -> Ponto:
    """Unit vector from a to b ((1,0) if they are the same point)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    return (dx / n, dy / n) if n > 1e-9 else (1.0, 0.0)


def recuo_da_ponta(ponta: str, espessura: float) -> float:
    """How much the line must stop before the end point so the head does not sit over the stroke."""
    if ponta in ("triangulo", "circulo"):
        return comprimento_seta(espessura)
    if ponta == "aberta":
        return 0.0
    return 0.0


def caminho_com_recuo(pts: list[Ponto], fechado: bool, curva: bool,
                      seta_ini: str, seta_fim: str, espessura: float):
    """Adjusts the ends of an open path for the arrow heads.

    Returns (points_or_segments, start_direction, end_direction) where the directions
    point OUT of the path (from inside towards the end) — the head is drawn
    along them. The end points are pulled back according to the head.
    """
    # directions (outwards) at the ends, from the original geometry
    if curva and len(pts) > 2:
        segs = segmentos_bezier(pts, False)
        d_ini = direcao(segs[0][1] if segs[0][1] != segs[0][0] else segs[0][2], segs[0][0])
        d_fim = direcao(segs[-1][2] if segs[-1][2] != segs[-1][3] else segs[-1][1], segs[-1][3])
    else:
        d_ini = direcao(pts[1], pts[0])
        d_fim = direcao(pts[-2], pts[-1])
    novos = list(pts)
    r_ini = min(recuo_da_ponta(seta_ini, espessura), _comp_aprox(pts) / 2)
    r_fim = min(recuo_da_ponta(seta_fim, espessura), _comp_aprox(pts) / 2)
    novos[0] = (pts[0][0] - d_ini[0] * r_ini, pts[0][1] - d_ini[1] * r_ini)
    novos[-1] = (pts[-1][0] - d_fim[0] * r_fim, pts[-1][1] - d_fim[1] * r_fim)
    return novos, d_ini, d_fim


def desenho_da_ponta(ponta: str, extremo: Ponto, d: Ponto, espessura: float):
    """Describes how to draw the arrow head at `extremo` of the path.

    `d` is the unit vector pointing OUT of the path. Returns:
      ("preenchido", [points])        filled polygon (triangle)
      ("aberta", [a, vertex, b])      V line
      ("circulo", center, radius)     filled circle
      None                            no head
    """
    if ponta == "nenhuma":
        return None
    L, W = comprimento_seta(espessura), largura_seta(espessura)
    n = (-d[1], d[0])                                   # perpendicular
    base = (extremo[0] - d[0] * L, extremo[1] - d[1] * L)
    if ponta == "triangulo":
        return ("preenchido", [extremo, (base[0] + n[0] * W / 2, base[1] + n[1] * W / 2),
                               (base[0] - n[0] * W / 2, base[1] - n[1] * W / 2)])
    if ponta == "aberta":
        return ("aberta", [(base[0] + n[0] * W / 2, base[1] + n[1] * W / 2), extremo,
                           (base[0] - n[0] * W / 2, base[1] - n[1] * W / 2)])
    if ponta == "circulo":
        return ("circulo", (extremo[0] - d[0] * L / 2, extremo[1] - d[1] * L / 2), L / 2)
    return None


def _comp_aprox(pts: list[Ponto]) -> float:
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:]))


# ------------------------------------------------------------ recompute the box
def rotacionar(p: Ponto, centro: Ponto, graus: float) -> Ponto:
    t = math.radians(graus)
    c, s = math.cos(t), math.sin(t)
    dx, dy = p[0] - centro[0], p[1] - centro[1]
    return (centro[0] + dx * c - dy * s, centro[1] + dx * s + dy * c)


def pontos_visuais(x: float, y: float, w: float, h: float, rot: float,
                   pontos_frac: list[list[float]]) -> list[Ponto]:
    """Position (on screen) of each point of a path, with the rotation already applied."""
    centro = (x + w / 2, y + h / 2)
    return [rotacionar((x + fx * w, y + fy * h), centro, rot) for fx, fy in pontos_frac]


def caixa_dos_pontos(visuais: list[Ponto], centro0: Ponto, rot: float):
    """New box (x, y, w, h) and fractions for points given in VISUAL position.

    Keeps the points exactly where they are on screen, even with the object rotated:
    "unrotates" the points around the old center, measures the box and repositions the
    center so the rotation puts them back in place.
    """
    desgirados = [rotacionar(p, centro0, -rot) for p in visuais]
    xs, ys = [p[0] for p in desgirados], [p[1] for p in desgirados]
    x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
    w, h = x1 - x0, y1 - y0
    c1 = ((x0 + x1) / 2, (y0 + y1) / 2)
    c_tela = rotacionar(c1, centro0, rot)         # where the new center is on screen
    frac = [[(p[0] - x0) / w if w > 1e-9 else 0.5, (p[1] - y0) / h if h > 1e-9 else 0.5]
            for p in desgirados]
    return c_tela[0] - w / 2, c_tela[1] - h / 2, w, h, frac


# ------------------------------------------------------------- more shapes
# Polygons given as fractions of the box (0..1), or computed from w and h when the proportions matter
# (arrow heads keep a fixed angle). Curved shapes (heart, cloud) are closed strokes of commands.
FORMAS_POLIGONO = ("pentagono", "hexagono", "octogono", "paralelogramo", "trapezio", "cruz", "raio",
                   "estrela4", "estrela5", "estrela6", "seta_direita", "seta_esquerda", "seta_cima", "seta_baixo",
                   "seta_dupla_h", "divisa", "seta_pentagono", "balao")
FORMAS_CURVAS = ("coracao", "nuvem")

_FRACOES = {
    "pentagono": [(0.5, 0), (1, 0.38), (0.81, 1), (0.19, 1), (0, 0.38)],
    "hexagono": [(0.25, 0), (0.75, 0), (1, 0.5), (0.75, 1), (0.25, 1), (0, 0.5)],
    "octogono": [(0.29, 0), (0.71, 0), (1, 0.29), (1, 0.71), (0.71, 1), (0.29, 1), (0, 0.71), (0, 0.29)],
    "paralelogramo": [(0.25, 0), (1, 0), (0.75, 1), (0, 1)],
    "trapezio": [(0.25, 0), (0.75, 0), (1, 1), (0, 1)],
    "cruz": [(0.3, 0), (0.7, 0), (0.7, 0.3), (1, 0.3), (1, 0.7), (0.7, 0.7), (0.7, 1), (0.3, 1), (0.3, 0.7),
             (0, 0.7), (0, 0.3), (0.3, 0.3)],
    "raio": [(0.38, 0), (0.78, 0), (0.56, 0.38), (0.88, 0.38), (0.22, 1), (0.42, 0.55), (0.12, 0.55)],
    "balao": [(0, 0), (1, 0), (1, 0.78), (0.45, 0.78), (0.2, 1), (0.27, 0.78), (0, 0.78)],
}


def _normalizar(pts: list[Ponto]) -> list[Ponto]:
    """Stretches the points so that they fill the box 0..1 exactly."""
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    x0, y0 = min(xs), min(ys)
    dx, dy = (max(xs) - x0) or 1.0, (max(ys) - y0) or 1.0
    return [((x - x0) / dx, (y - y0) / dy) for x, y in pts]


def _estrela(pontas: int, interno: float) -> list[Ponto]:
    pts = []
    for k in range(2 * pontas):
        r = 1.0 if k % 2 == 0 else interno
        a = -math.pi / 2 + k * math.pi / pontas
        pts.append((r * math.cos(a), r * math.sin(a)))
    return _normalizar(pts)


_FRACOES["estrela4"] = _estrela(4, 0.4)
_FRACOES["estrela5"] = _estrela(5, 0.4)
_FRACOES["estrela6"] = _estrela(6, 0.55)


def _poligono_extra(forma: str, w: float, h: float) -> list[Ponto] | None:
    if forma in _FRACOES:
        return [(fx * w, fy * h) for fx, fy in _FRACOES[forma]]
    if forma in ("seta_direita", "seta_esquerda", "seta_dupla_h"):
        c = min(w / (2 if forma == "seta_dupla_h" else 1) * 0.5, h * 0.5)       # length of each head
        y1, y2 = h * 0.25, h * 0.75
        if forma == "seta_dupla_h":
            return [(0, h / 2), (c, 0), (c, y1), (w - c, y1), (w - c, 0), (w, h / 2), (w - c, h), (w - c, y2),
                    (c, y2), (c, h)]
        pts = [(0, y1), (w - c, y1), (w - c, 0), (w, h / 2), (w - c, h), (w - c, y2), (0, y2)]
        return pts if forma == "seta_direita" else [(w - x, y) for x, y in pts]
    if forma in ("seta_cima", "seta_baixo"):
        c = min(h * 0.5, w * 0.5)
        x1, x2 = w * 0.25, w * 0.75
        pts = [(x1, h), (x1, c), (0, c), (w / 2, 0), (w, c), (x2, c), (x2, h)]
        return pts if forma == "seta_cima" else [(x, h - y) for x, y in pts]
    if forma in ("divisa", "seta_pentagono"):
        c = min(w * 0.5, h * 0.5)
        pts = [(0, 0), (w - c, 0), (w, h / 2), (w - c, h), (0, h)]
        return pts + [(c, h / 2)] if forma == "divisa" else pts
    return None


def _nuvem() -> list:
    """Cloud: bumps (Bézier arcs) around an ellipse, normalized to the box."""
    n, saida = 9, []
    pts = [(math.cos(-math.pi / 2 + 2 * math.pi * k / n), 0.8 * math.sin(-math.pi / 2 + 2 * math.pi * k / n))
           for k in range(n)]
    cmds: list = [("M", pts[0])]
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        meio = -math.pi / 2 + 2 * math.pi * (k + 0.5) / n
        nx, ny = math.cos(meio), math.sin(meio)
        bojo = 0.45
        cmds.append(("C", (a[0] + nx * bojo, a[1] + ny * bojo), (b[0] + nx * bojo, b[1] + ny * bojo), b))
    # normalizes using points sampled on the curve (the control points stick out)
    amostras = []
    atual = cmds[0][1]
    for cmd in cmds[1:]:
        p0, c1, c2, p1 = atual, cmd[1], cmd[2], cmd[3]
        for i in range(11):
            t = i / 10
            u = 1 - t
            amostras.append((u ** 3 * p0[0] + 3 * u * u * t * c1[0] + 3 * u * t * t * c2[0] + t ** 3 * p1[0],
                             u ** 3 * p0[1] + 3 * u * u * t * c1[1] + 3 * u * t * t * c2[1] + t ** 3 * p1[1]))
        atual = p1
    xs, ys = [p[0] for p in amostras], [p[1] for p in amostras]
    x0, y0, dx, dy = min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)
    f = lambda p: ((p[0] - x0) / dx, (p[1] - y0) / dy)       # noqa: E731
    for cmd in cmds:
        saida.append((cmd[0], *[f(p) for p in cmd[1:]]))
    return saida


_CURVAS = {
    "coracao": [("M", (0.5, 0.25)), ("C", (0.5, 0.0), (0.0, 0.0), (0.0, 0.3)), ("C", (0.0, 0.6), (0.35, 0.75), (0.5, 1.0)),
                ("C", (0.65, 0.75), (1.0, 0.6), (1.0, 0.3)), ("C", (1.0, 0.0), (0.5, 0.0), (0.5, 0.25))],
    "nuvem": _nuvem(),
}


def trajeto_da_forma_curva(forma: str, w: float, h: float) -> list | None:
    """Closed stroke (commands M/L/C, local coordinates) of the curved shapes; None for the others."""
    if forma not in _CURVAS:
        return None
    return _transformar(_CURVAS[forma], lambda p: (p[0] * w, p[1] * h))
