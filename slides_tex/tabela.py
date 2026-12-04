"""Tables: grid of cells, each one with formatted text/LaTeX (like a text box).

Model (`Objeto.props` of a table):
    {"linhas": 3, "colunas": 3,
     "larg_col": [0.33, 0.33, 0.34],          # fractions of the width (sum to 1)
     "alt_min": 32.0,                          # minimum height of each row (pt)
     "celulas": [props_de_texto, ...],         # row by row (len = linhas * colunas)
     "cabecalho": True, "cor_cabecalho": "#e8eaed",
     "preenchimento": "", "contorno": "#444444", "espessura": 1.0, "sem_contorno": False}

Merged cells: "mesclas": [[row, column, n_rows, n_columns], ...]. The top-left cell
("master") keeps the text and takes the whole rectangle; the others stay hidden (their text
is kept and comes back if the cells are unmerged).

The table height is automatic: each row grows to fit the text of its cells.
Each cell is treated as a "fake" text box (`celula_obj`) to reuse the
LaTeX rendering service, the text editor and the export.
"""

from __future__ import annotations

import copy
from typing import Callable

from . import texto_rico as T
from .modelo import Objeto
from .idioma import N_, tr

MARGEM_CELULA = 6.0          # gap between the grid and the text, on every side of the cell
ALTURA_MIN_LINHA = 32.0
TAMANHO_TEXTO = 20.0


def margem(o: Objeto) -> float:
    """Gap between the grid and the text (default `MARGEM_CELULA`; blocks use a smaller one)."""
    return float(o.props.get("margem", MARGEM_CELULA))


def props_celula(texto: str = "") -> dict:
    p = T.props_texto_padrao(texto)
    p["tamanho"] = TAMANHO_TEXTO
    p["ajuste"] = "nenhum"
    return p


def props_tabela(linhas: int, colunas: int) -> dict:
    return {"linhas": linhas, "colunas": colunas, "larg_col": [1.0 / colunas] * colunas,
            "alt_min": ALTURA_MIN_LINHA,
            "celulas": [props_celula() for _ in range(linhas * colunas)],
            "cabecalho": True, "cor_cabecalho": "#e8eaed", "cor_texto_cabecalho": "",
            "listrado": False, "cor_listra": "#f1f3f4", "bordas": "tudo", "preenchimento": "",
            "contorno": "#444444", "espessura": 1.0, "sem_contorno": False, "tracejado": "continuo"}


def novo_bloco(chave: str, defn: dict, tema, largura: float) -> Objeto:
    """Ready-made block (colored title + body): a table of 2 rows and 1 column, without a grid.
    `defn`: nome, cor_titulo, cor_corpo, cor_texto_titulo, cor_texto, italico, titulo (see `temas.blocos_de`)."""
    o = Objeto.novo("tabela", 0, 0, largura, None, linhas=2, colunas=1)
    pr = o.props
    pr.update(bloco=chave, cabecalho=True, cabecalho_negrito=False, cor_cabecalho=defn["cor_titulo"],
              cor_texto_cabecalho=defn.get("cor_texto_titulo") or "#ffffff", preenchimento=defn["cor_corpo"],
              listrado=False, bordas="nenhuma", sem_contorno=True, margem=4.0, alt_min=24.0)
    titulo, corpo = pr["celulas"]
    for c in (titulo, corpo):
        c.update(fonte=tema.fonte, tamanho=tema.tamanho, alin="e", cor=tema.cor_texto)
    titulo["paragrafos"] = T.paragrafos_de_texto(defn.get("titulo") or tr(defn["nome"]))
    corpo["cor"] = defn.get("cor_texto") or tema.cor_texto
    corpo["paragrafos"] = [{"alin": None, "runs": [{"t": tr("Texto do bloco."), **({"i": True} if defn.get("italico") else {})}]}]
    return o


def n_linhas(o: Objeto) -> int:
    return int(o.props["linhas"])


def n_colunas(o: Objeto) -> int:
    return int(o.props["colunas"])


def indice(o: Objeto, r: int, c: int) -> int:
    return r * n_colunas(o) + c


def larguras(o: Objeto) -> list[float]:
    return [f * o.w for f in o.props["larg_col"]]


def celula_obj(o: Objeto, r: int, c: int) -> Objeto:
    """Cell (r, c) as a standalone text box: column width minus the margins.
    In the header row the text is bold."""
    props = dict(o.props["celulas"][indice(o, r, c)])
    props["ajuste"] = "nenhum"
    if "valin" not in props and o.props.get("valin"):
        props["valin"] = o.props["valin"]
    if r == 0 and o.props.get("cabecalho"):
        props = copy.deepcopy(props)
        if o.props.get("cabecalho_negrito", True):
            for par in props["paragrafos"]:
                for run in par["runs"]:
                    run["b"] = True
        if o.props.get("cor_texto_cabecalho"):
            props["cor"] = o.props["cor_texto_cabecalho"]
            for par in props["paragrafos"]:
                for run in par["runs"]:
                    run.pop("cor", None)
    _rs, cs = tamanho_da_celula(o, r, c)
    w = max(10.0, sum(larguras(o)[c:c + cs]) - 2 * margem(o))
    return Objeto("texto", 0.0, 0.0, w, 10.0, 0.0, props, id=f"{o.id}:{r}:{c}")


def celulas(o: Objeto) -> list[Objeto]:
    """The visible cells (those hidden by a merge are left out)."""
    return [celula_obj(o, r, c) for r in range(n_linhas(o)) for c in range(n_colunas(o)) if not coberta(o, r, c)]


# ----------------------------------------------------------------------------- merged cells
def mesclas(o: Objeto) -> list[tuple[int, int, int, int]]:
    return [tuple(int(v) for v in m) for m in o.props.get("mesclas", [])]


def mescla_de(o: Objeto, r: int, c: int) -> tuple[int, int, int, int] | None:
    for r0, c0, rs, cs in mesclas(o):
        if r0 <= r < r0 + rs and c0 <= c < c0 + cs:
            return r0, c0, rs, cs
    return None


def coberta(o: Objeto, r: int, c: int) -> bool:
    """True if the cell is hidden under a merge (it is not the top-left one)."""
    m = mescla_de(o, r, c)
    return m is not None and (m[0], m[1]) != (r, c)


def tamanho_da_celula(o: Objeto, r: int, c: int) -> tuple[int, int]:
    """(n_rows, n_columns) the cell takes (1, 1 if it is not the master of a merge)."""
    m = mescla_de(o, r, c)
    return (m[2], m[3]) if m and (m[0], m[1]) == (r, c) else (1, 1)


def mesclar(o: Objeto, r: int, c: int, direcao: str) -> bool:
    """Merges cell (r, c) with its neighbor in `direcao` ("direita" or "baixo"). False if not possible
    (table edge, or the neighbor already belongs to another merge)."""
    r0, c0, rs, cs = mescla_de(o, r, c) or (r, c, 1, 1)
    if direcao == "direita":
        if c0 + cs >= n_colunas(o) or any(mescla_de(o, rr, c0 + cs) for rr in range(r0, r0 + rs)):
            return False
        cs += 1
    else:
        if r0 + rs >= n_linhas(o) or any(mescla_de(o, r0 + rs, cc) for cc in range(c0, c0 + cs)):
            return False
        rs += 1
    outras = [list(m) for m in mesclas(o) if (m[0], m[1]) != (r0, c0)]
    o.props["mesclas"] = outras + [[r0, c0, rs, cs]]
    return True


def separar(o: Objeto, r: int, c: int) -> bool:
    """Undoes the merge containing cell (r, c)."""
    m = mescla_de(o, r, c)
    if m is None:
        return False
    o.props["mesclas"] = [list(x) for x in mesclas(o) if x != m]
    return True


def itens_de_texto(o: Objeto) -> list[Objeto]:
    """Objects whose text must be rendered: the box/shape itself, or the table cells."""
    if o.tipo == "tabela":
        return celulas(o)
    return [o] if o.tipo in ("texto", "forma") else []


def alturas(o: Objeto, altura_texto: Callable[[Objeto], float]) -> list[float]:
    """Height of each row: the tallest text height of its cells + margins (at least the minimum height).
    A cell merged across several rows only grows the last of them if the text does not fit in the set."""
    n = n_linhas(o)
    precisa = [0.0] * n
    largas = []
    for r in range(n):
        for c in range(n_colunas(o)):
            if coberta(o, r, c):
                continue
            rs, _cs = tamanho_da_celula(o, r, c)
            h = altura_texto(celula_obj(o, r, c)) + 2 * margem(o)
            if rs == 1:
                precisa[r] = max(precisa[r], h)
            else:
                largas.append((r, rs, h))
    saida = [max(minimo_da_linha(o, r), precisa[r]) for r in range(n)]
    for r, rs, h in largas:
        falta = h - sum(saida[r:r + rs])
        if falta > 0:
            saida[r + rs - 1] += falta
    return saida


def minimo_da_linha(o: Objeto, r: int) -> float:
    """Minimum height of row r: the one the user stretched (`alt_lin`) or the default (`alt_min`)."""
    lin = o.props.get("alt_lin")
    if lin and r < len(lin):
        return float(lin[r])
    return float(o.props.get("alt_min", ALTURA_MIN_LINHA))


def escalar_alturas(o: Objeto, atuais: list[float], h_novo: float) -> None:
    """The user stretched/shrank the table to height `h_novo`: spreads the difference among the rows
    (proportionally). Rows never get smaller than their text (that is guaranteed in `alturas`)."""
    total = sum(atuais)
    if total > 0 and h_novo > 0:
        k = h_novo / total
        o.props["alt_lin"] = [round(h * k, 2) for h in atuais]


def retangulo(o: Objeto, hs: list[float], r: int, c: int) -> tuple[float, float, float, float]:
    """(x, y, w, h) of the cell, in the table's local coordinates."""
    ws = larguras(o)
    rs, cs = tamanho_da_celula(o, r, c)
    return sum(ws[:c]), sum(hs[:r]), sum(ws[c:c + cs]), sum(hs[r:r + rs])


def celula_em(o: Objeto, hs: list[float], x: float, y: float) -> tuple[int, int] | None:
    """Cell under the local point (x, y), or None if it is outside the table."""
    if x < 0 or y < 0 or x > o.w or y > sum(hs):
        return None
    acum, c = 0.0, 0
    for c, w in enumerate(larguras(o)):
        acum += w
        if x <= acum:
            break
    acum, r = 0.0, 0
    for r, h in enumerate(hs):
        acum += h
        if y <= acum:
            break
    m = mescla_de(o, r, c)
    return (m[0], m[1]) if m else (r, c)


BORDAS = ("tudo", "horizontais", "externas", "livro", "nenhuma")
NOME_BORDAS = {"tudo": N_("Todas"), "horizontais": N_("Só horizontais"), "externas": N_("Só externas"),
               "livro": N_("Estilo livro (topo, cabeçalho e base)"), "nenhuma": N_("Nenhuma")}

# ready-made styles: (name, changes to the table properties)
ESTILOS = {
    N_("Simples"): dict(cabecalho=True, cor_cabecalho="#e8eaed", cor_texto_cabecalho="", listrado=False,
                    bordas="tudo", preenchimento="", contorno="#444444", espessura=1.0, sem_contorno=False),
    N_("Azul"): dict(cabecalho=True, cor_cabecalho="#1c4e9c", cor_texto_cabecalho="#ffffff", listrado=True,
                 cor_listra="#e8f0fe", bordas="horizontais", preenchimento="", contorno="#9db7e3",
                 espessura=1.0, sem_contorno=False),
    N_("Listrado"): dict(cabecalho=True, cor_cabecalho="#d9d9d9", cor_texto_cabecalho="", listrado=True,
                     cor_listra="#f1f3f4", bordas="nenhuma", preenchimento="", sem_contorno=False),
    N_("Minimalista"): dict(cabecalho=True, cor_cabecalho="#ffffff", cor_texto_cabecalho="", listrado=False,
                        bordas="horizontais", preenchimento="", contorno="#222222", espessura=1.2,
                        sem_contorno=False),
    N_("Livro (LaTeX)"): dict(cabecalho=True, cor_cabecalho="", cor_texto_cabecalho="", listrado=False, bordas="livro",
                          preenchimento="", contorno="#000000", espessura=1.2, sem_contorno=False),
    N_("Sem bordas"): dict(cabecalho=False, listrado=False, bordas="nenhuma", preenchimento=""),
}


def aplicar_estilo_pronto(o: Objeto, nome: str) -> None:
    o.props.update(copy.deepcopy(ESTILOS[nome]))


def faixas(o: Objeto, hs: list[float]) -> list[tuple[str, tuple[float, float, float, float]]]:
    """Filled rectangles (color "#rrggbb", (x, y, w, h)) in drawing order: background, bands, header."""
    pr = o.props
    saida = []
    total = sum(hs)
    if pr.get("preenchimento"):
        saida.append((pr["preenchimento"], (0.0, 0.0, o.w, total)))
    y = 0.0
    for r, h in enumerate(hs):
        corpo = r - (1 if pr.get("cabecalho") else 0)
        if pr.get("listrado") and corpo >= 0 and corpo % 2 == 1:
            saida.append((pr.get("cor_listra", "#f1f3f4"), (0.0, y, o.w, h)))
        y += h
    if pr.get("cabecalho") and hs and pr.get("cor_cabecalho", "#e8eaed"):
        saida.append((pr.get("cor_cabecalho", "#e8eaed"), (0.0, 0.0, o.w, hs[0])))
    return saida


def grade(o: Objeto, hs: list[float]) -> list[tuple[float, float, float, float]]:
    """Segments (x1, y1, x2, y2) of the grid lines, according to the `bordas` option (without cutting merged cells)."""
    modo = o.props.get("bordas", "tudo")
    if modo == "nenhuma":
        return []
    ws = larguras(o)
    n, m = n_linhas(o), n_colunas(o)
    ys, xs = [0.0], [0.0]
    for h in hs:
        ys.append(ys[-1] + h)
    for w in ws:
        xs.append(xs[-1] + w)
    ms = mesclas(o)
    saida = []
    livro = {0, n} | ({1} if o.props.get("cabecalho") else set()) | {int(k) for k in o.props.get("regras", [])}
    for k in range(n + 1):                                  # horizontais
        if modo == "livro":                                 # like booktabs: top, under the header, bottom (+ extra `regras`)
            if k not in livro:
                continue
        elif not (modo in ("tudo", "horizontais") or k in (0, n)):
            continue
        ini = None
        for c in range(m + 1):
            oculta = c < m and any(r0 < k < r0 + rs and c0 <= c < c0 + cs for r0, c0, rs, cs in ms)
            if c < m and not oculta:
                ini = xs[c] if ini is None else ini
            elif ini is not None:
                saida.append((ini, ys[k], xs[c], ys[k]))
                ini = None
    for k in range(m + 1):                                  # verticais
        if not (modo == "tudo" or (modo == "externas" and k in (0, m))):
            continue
        ini = None
        for r in range(n + 1):
            oculta = r < n and any(c0 < k < c0 + cs and r0 <= r < r0 + rs for r0, c0, rs, cs in ms)
            if r < n and not oculta:
                ini = ys[r] if ini is None else ini
            elif ini is not None:
                saida.append((xs[k], ini, xs[k], ys[r]))
                ini = None
    return saida


def borda_em(o: Objeto, hs: list[float], x: float, y: float, tol: float) -> tuple[str, int] | None:
    """Divider under the local point: ("col", i) = between columns i and i+1; ("lin", i) = below row i."""
    if y < -tol or y > sum(hs) + tol or x < -tol or x > o.w + tol:
        return None
    acum = 0.0
    for i, w in enumerate(larguras(o)[:-1]):
        acum += w
        if abs(x - acum) <= tol:
            return "col", i
    acum = 0.0
    for i, h in enumerate(hs[:-1]):
        acum += h
        if abs(y - acum) <= tol:
            return "lin", i
    return None


def mover_coluna(o: Objeto, i: int, delta: float, minimo: float = 30.0) -> None:
    """Drags the divider between columns i and i+1 by `delta` pt (without letting any of them get too narrow)."""
    ws = larguras(o)
    delta = max(minimo - ws[i], min(ws[i + 1] - minimo, delta))
    ws[i] += delta
    ws[i + 1] -= delta
    o.props["larg_col"] = [w / o.w for w in ws]


def mover_linha(o: Objeto, hs: list[float], i: int, delta: float) -> None:
    """Drags the divider below row i: only that row changes height (the table grows/shrinks)."""
    novas = list(hs)
    novas[i] = max(8.0, novas[i] + delta)
    o.props["alt_lin"] = [round(h, 2) for h in novas]


def adicionar_linha(o: Objeto) -> None:
    redimensionar(o, n_linhas(o) + 1, n_colunas(o))


# ----------------------------------------------------------------------------- insert / delete in the middle
def _limpar_alturas(o: Objeto) -> None:
    o.props.pop("alt_lin", None)
    o.props.pop("h_total", None)


def _ajustar_mesclas(o: Objeto, eixo: str, i: int, inserir: bool) -> None:
    """Fixes the merges after inserting/deleting row/column `i` (axis "lin" or "col")."""
    novas = []
    for r0, c0, rs, cs in mesclas(o):
        ini, tam = (r0, rs) if eixo == "lin" else (c0, cs)
        if inserir:
            if ini >= i:
                ini += 1
            elif ini < i < ini + tam:               # inserted in the middle of the merge: it grows
                tam += 1
        else:
            if i < ini:
                ini -= 1
            elif ini <= i < ini + tam:
                tam -= 1
        if tam <= 0:
            continue
        r0, rs = (ini, tam) if eixo == "lin" else (r0, rs)
        c0, cs = (ini, tam) if eixo == "col" else (c0, cs)
        if rs > 1 or cs > 1:
            novas.append([r0, c0, rs, cs])
    o.props["mesclas"] = novas


def inserir_linha(o: Objeto, i: int) -> None:
    """New empty row at position `i` (0 = before the first, n = after the last)."""
    m = n_colunas(o)
    o.props["celulas"][i * m:i * m] = [props_celula() for _ in range(m)]
    o.props["linhas"] = n_linhas(o) + 1
    _ajustar_mesclas(o, "lin", i, True)
    _limpar_alturas(o)


def excluir_linha(o: Objeto, i: int) -> bool:
    if n_linhas(o) <= 1:
        return False
    m = n_colunas(o)
    del o.props["celulas"][i * m:(i + 1) * m]
    o.props["linhas"] = n_linhas(o) - 1
    _ajustar_mesclas(o, "lin", i, False)
    _limpar_alturas(o)
    return True


def inserir_coluna(o: Objeto, i: int) -> None:
    """New empty column at position `i`; it gets an equal slice of the width and the others shrink."""
    n, m = n_linhas(o), n_colunas(o)
    antigas = o.props["celulas"]
    novas = []
    for r in range(n):
        linha = list(antigas[r * m:(r + 1) * m])
        linha.insert(i, props_celula())
        novas.extend(linha)
    o.props["celulas"] = novas
    lc = [f * m / (m + 1) for f in o.props["larg_col"]]
    lc.insert(i, 1.0 / (m + 1))
    o.props["larg_col"] = lc
    o.props["colunas"] = m + 1
    _ajustar_mesclas(o, "col", i, True)
    _limpar_alturas(o)


def excluir_coluna(o: Objeto, i: int) -> bool:
    n, m = n_linhas(o), n_colunas(o)
    if m <= 1:
        return False
    antigas = o.props["celulas"]
    o.props["celulas"] = [c for r in range(n) for k, c in enumerate(antigas[r * m:(r + 1) * m]) if k != i]
    lc = [f for k, f in enumerate(o.props["larg_col"]) if k != i]
    total = sum(lc)
    o.props["larg_col"] = [f / total for f in lc]
    o.props["colunas"] = m - 1
    _ajustar_mesclas(o, "col", i, False)
    _limpar_alturas(o)
    return True


def definir_largura_coluna(o: Objeto, i: int, largura: float, minimo: float = 30.0) -> bool:
    """Width (pt) typed for column i: the difference comes out of the neighbor (the one on the right, or the one on the left
    if it is the last). False if the table has only one column."""
    m = n_colunas(o)
    if m <= 1:
        return False
    j = i + 1 if i + 1 < m else i - 1
    ws = larguras(o)
    delta = largura - ws[i]
    delta = max(minimo - ws[i], min(ws[j] - minimo, delta))
    ws[i] += delta
    ws[j] -= delta
    o.props["larg_col"] = [w / o.w for w in ws]
    return True


# ----------------------------------------------------------------------------- selection of several cells
def normalizar_faixa(o: Objeto, r0: int, c0: int, r1: int, c1: int) -> tuple[int, int, int, int]:
    """Rectangle of cells (start and end row/column), enlarged so it does not cut any merge."""
    r0, r1 = sorted((r0, r1))
    c0, c1 = sorted((c0, c1))
    mudou = True
    while mudou:
        mudou = False
        for mr, mc, rs, cs in mesclas(o):
            if mr <= r1 and mr + rs - 1 >= r0 and mc <= c1 and mc + cs - 1 >= c0:      # crosses the range
                novo = (min(r0, mr), min(c0, mc), max(r1, mr + rs - 1), max(c1, mc + cs - 1))
                if novo != (r0, c0, r1, c1):
                    r0, c0, r1, c1 = novo
                    mudou = True
    return r0, c0, r1, c1


def mesclar_faixa(o: Objeto, r0: int, c0: int, r1: int, c1: int) -> bool:
    """Merges all the cells of the range into one (the top-left keeps the text)."""
    r0, c0, r1, c1 = normalizar_faixa(o, r0, c0, r1, c1)
    if r0 == r1 and c0 == c1:
        return False
    dentro = lambda m: r0 <= m[0] and m[0] + m[2] - 1 <= r1 and c0 <= m[1] and m[1] + m[3] - 1 <= c1   # noqa: E731
    o.props["mesclas"] = [list(m) for m in mesclas(o) if not dentro(m)] + [[r0, c0, r1 - r0 + 1, c1 - c0 + 1]]
    return True


def celulas_da_faixa(o: Objeto, faixa: tuple[int, int, int, int]) -> list[int]:
    """Indices (in `props["celulas"]`) of the cells of the range."""
    r0, c0, r1, c1 = normalizar_faixa(o, *faixa)
    return [indice(o, r, c) for r in range(r0, r1 + 1) for c in range(c0, c1 + 1)]


def redimensionar(o: Objeto, linhas: int, colunas: int) -> None:
    """Changes the number of rows/columns keeping the text of the cells that still exist."""
    antigas = {(r, c): o.props["celulas"][indice(o, r, c)]
               for r in range(n_linhas(o)) for c in range(n_colunas(o))}
    n_c_antigo = n_colunas(o)
    novas = [antigas.get((r, c)) or props_celula() for r in range(linhas) for c in range(colunas)]
    o.props["celulas"] = novas
    if colunas != n_c_antigo:
        o.props["larg_col"] = [1.0 / colunas] * colunas
    o.props["linhas"], o.props["colunas"] = linhas, colunas
    o.props["mesclas"] = [list(x) for x in mesclas(o) if x[0] + x[2] <= linhas and x[1] + x[3] <= colunas]
    o.props.pop("alt_lin", None)
    o.props.pop("h_total", None)
