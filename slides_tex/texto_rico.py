"""Formatted text of a text box and its conversion to LaTeX (no Qt).

Model kept in `Objeto.props` of a text box:

    {"fonte": "Arial", "tamanho": 28.0, "cor": "#000000", "alin": "e",
     "paragrafos": [
        {"alin": None,                     # None = uses the box "alin"
         "runs": [{"t": "Olá ", "b": True},   # piece with its own formatting
                  {"t": "mundo", "cor": "#ff0000", "tam": 40.0}]}]}

In each piece (run) only the keys that differ from the box default appear:
b (bold), i (italic), u (underline), cor (color), fonte (font), tam (size), link,
pos ("sup" superscript / "sub" subscript).
Alignment: "e" left, "c" center, "d" right, "j" justified.
Spacing: the paragraph may have "linha" (line spacing multiplier, 1 = normal),
"antes" and "depois" (space before/after the paragraph, in pt). They only appear when they differ from the default.
List level: "nivel" 1 or 2 (omitted = 0) indents the item as a sub-list (Tab / Shift+Tab in the editor).
List: the paragraph may have "lista": "marcador" (•) or "numero" (1. 2. 3.). Consecutive
paragraphs of the same kind form a list (the numbering restarts after any
paragraph that is not "numero").

In the text, `$...$` is inline math, `$$...$$` is a displayed equation
(the content goes raw to LaTeX) and `\\$` is a literal dollar sign. Everything else
is plain text: LaTeX special characters are escaped automatically.
"""

from __future__ import annotations

import copy

from . import fontes_latex

FONTE_PADRAO = "Arial"
TAMANHO_PADRAO = 28.0
COR_PADRAO = "#000000"
ALINHAMENTO_PADRAO = "e"
ENTRELINHA = 1.2          # line height = ENTRELINHA × font size
QUEBRA_LINHA = " "   # Shift+Enter in the editor

CHAVES_RUN = ("b", "i", "u", "cor", "fonte", "tam", "link", "pos")
LINK_COR = "#0b57d0"        # color (and underline) of links when the piece has no color of its own
LISTAS = ("marcador", "numero")
NIVEL_MAX = 2
ESPACOS = {"linha": 1.0, "antes": 0.0, "depois": 0.0}      # key -> default value (omitted from the model)
RECUO_LISTA = 1.3         # indentation of the text of a list, in "em" (multiple of the box font size)
# Indentation (pt) per paragraph; missing key = automatic: "recuo" = where the text starts (list: size×1.3×(level+1); plain: 0),
# "suspenso" = width of the bullet column of a list (size×1.3), "primeira" = first-line indentation of a plain paragraph (0).
RECUOS = ("recuo", "suspenso", "primeira")
RECUO_AUTOMATICO = -200.0  # (indentation can be negative: 1st line outdented) value that, when applied, removes the own indentation and goes back to automatic


def comando_fontspec(nome: str) -> str:
    """Font selection in LaTeX: an installed catalog font is loaded by file; any other one by name."""
    return fontes_latex.comando_fontspec(nome) or (r"\fontspec{%s}" % nome)


def props_texto_padrao(texto: str = "Texto") -> dict:
    return {"fonte": FONTE_PADRAO, "tamanho": TAMANHO_PADRAO, "cor": COR_PADRAO,
            "alin": ALINHAMENTO_PADRAO, "paragrafos": paragrafos_de_texto(texto)}


def paragrafos_de_texto(texto: str) -> list[dict]:
    """Plain text (lines separated by \\n) -> paragraphs without formatting."""
    return [{"alin": None, "runs": [{"t": linha}] if linha else []}
            for linha in texto.split("\n")]


def texto_plano(paragrafos: list[dict]) -> str:
    return "\n".join("".join(r["t"] for r in p["runs"]) for p in paragrafos)


def esta_vazio(paragrafos: list[dict]) -> bool:
    return not texto_plano(paragrafos).strip()


def normalizar(paragrafos: list[dict]) -> list[dict]:
    """Joins neighboring pieces with the same formatting and removes empty pieces."""
    saida = []
    for p in paragrafos:
        runs: list[dict] = []
        for r in p["runs"]:
            if not r["t"]:
                continue
            fmt = {k: r[k] for k in CHAVES_RUN if r.get(k) not in (None, False)}
            if runs and {k: v for k, v in runs[-1].items() if k != "t"} == fmt:
                runs[-1]["t"] += r["t"]
            else:
                runs.append({"t": r["t"], **fmt})
        par = {"alin": p.get("alin"), "runs": runs}
        if p.get("lista") in LISTAS:
            par["lista"] = p["lista"]
            if int(p.get("nivel") or 0) > 0:
                par["nivel"] = min(NIVEL_MAX, int(p["nivel"]))
        for k, padrao in ESPACOS.items():
            if p.get(k) is not None and abs(float(p[k]) - padrao) > 1e-6:
                par[k] = round(float(p[k]), 2)
        for k in RECUOS:
            if p.get(k) is not None:
                par[k] = round(float(p[k]), 2)
        saida.append(par)
    return saida


def aplicar_formato_global(props: dict, **mudancas) -> None:
    """Applies a formatting to the whole box (all the pieces).

    E.g.: aplicar_formato_global(props, b=True) or (props, fonte="Georgia").
    `None`/False removes the pieces' own formatting.
    """
    padrao = {"fonte": "fonte", "tam": "tamanho", "cor": "cor"}
    for chave, valor in mudancas.items():
        if chave in padrao:                 # changes the box default
            props[padrao[chave]] = valor
        for p in props["paragrafos"]:
            for r in p["runs"]:
                if chave in padrao:
                    r.pop(chave, None)      # removes the exception, the new default applies
                elif valor:
                    r[chave] = valor
                else:
                    r.pop(chave, None)
    props["paragrafos"] = normalizar(props["paragrafos"])


TAMANHO_MIN, TAMANHO_MAX = 1.0, 500.0


def mudar_tamanho_tudo(props: dict, delta: float) -> None:
    """Increases (delta > 0) or decreases the size of the whole text of the box, keeping the differences between the pieces
    (each piece with its own size also changes by `delta` pt)."""
    def novo(t) -> float:
        return round(max(TAMANHO_MIN, min(TAMANHO_MAX, float(t) + delta)), 1)
    props["tamanho"] = novo(props.get("tamanho", TAMANHO_PADRAO))
    for p in props["paragrafos"]:
        for r in p["runs"]:
            if "tam" in r:
                r["tam"] = novo(r["tam"])
    props["paragrafos"] = normalizar(props["paragrafos"])


def todos_com(props: dict, chave: str, valor=None) -> bool:
    """True if the whole text of the box has formatting `chave` (b, i or u; with `valor`: equal to it)."""
    runs = [r for p in props["paragrafos"] for r in p["runs"] if r["t"]]
    return bool(runs) and all((r.get(chave) == valor) if valor is not None else r.get(chave) for r in runs)


def alinhar_tudo(props: dict, alin: str) -> None:
    props["alin"] = alin
    for p in props["paragrafos"]:
        p["alin"] = None


def todos_lista(props: dict, tipo: str) -> bool:
    """True if all the paragraphs of the box are list items of kind `tipo`."""
    pars = props["paragrafos"]
    return bool(pars) and all(p.get("lista") == tipo for p in pars)


def alternar_lista_tudo(props: dict, tipo: str) -> None:
    """Turns list `tipo` on in all the paragraphs (or off, if all were already in it)."""
    tirar = todos_lista(props, tipo)
    for p in props["paragrafos"]:
        if tirar:
            p.pop("lista", None)
            p.pop("nivel", None)
        else:
            p["lista"] = tipo


def aplicar_espacamento_tudo(props: dict, **valores) -> None:
    """Changes `linha`, `antes` and/or `depois` in all the paragraphs of the box (the default value removes the key)."""
    for p in props["paragrafos"]:
        for k, v in valores.items():
            if v is None or abs(float(v) - ESPACOS[k]) < 1e-6:
                p.pop(k, None)
            else:
                p[k] = round(float(v), 2)


def aplicar_recuo_tudo(props: dict, **valores) -> None:
    """Changes `recuo`, `suspenso` and/or `primeira` (pt) in all the paragraphs of the box; `None` leaves it and
    `RECUO_AUTOMATICO` (or less) goes back to automatic."""
    for p in props["paragrafos"]:
        aplicar_recuo_ao_paragrafo(p, **valores)


def aplicar_recuo_ao_paragrafo(p: dict, **valores) -> None:
    for k, v in valores.items():
        if v is None:
            continue
        if float(v) <= RECUO_AUTOMATICO + 1e-6:
            p.pop(k, None)
        else:
            p[k] = round(float(v), 2)


def recuo_de(props: dict) -> dict:
    """Indentation of the first paragraph (what the interface shows); `RECUO_AUTOMATICO` = automatic."""
    p = props["paragrafos"][0] if props["paragrafos"] else {}
    return {k: float(p[k]) if p.get(k) is not None else RECUO_AUTOMATICO for k in RECUOS}


def espacamento_de(props: dict) -> dict:
    """Spacing of the first paragraph (what the interface shows)."""
    p = props["paragrafos"][0] if props["paragrafos"] else {}
    return {k: float(p.get(k, v)) for k, v in ESPACOS.items()}


def copiar(props: dict) -> dict:
    return copy.deepcopy(props)


# ======================================================================= LaTeX
_ESCAPES = {
    "\\": r"\textbackslash{}", "{": r"\{", "}": r"\}", "&": r"\&", "#": r"\#",
    "%": r"\%", "_": r"\_", "^": r"\textasciicircum{}", "~": r"\textasciitilde{}",
    "$": r"\$", QUEBRA_LINHA: r"\\", "\t": r"\hspace{2em}",
}


def escapar(texto: str) -> str:
    return "".join(_ESCAPES.get(c, c) for c in texto)


def escapar_link(texto: str) -> str:
    r"""Like `escapar`, but lets the line break inside long addresses (after / ? & = - _ .)."""
    return "".join(_ESCAPES.get(c, c) + (r"\allowbreak{}" if c in "/?&=-_." else "") for c in texto)


_URL_ESCAPES = {"%": r"\%", "#": r"\#", "&": r"\&", "_": r"\_", "~": r"\string~", "\\": "/", "{": "", "}": "", "$": r"\$", "^": ""}


def normalizar_url(url: str) -> str:
    """Full address of a link: `google.com` becomes `https://google.com` and `a@b.com` becomes `mailto:a@b.com`
    (without the scheme the PDF reader/browser treats it as a file in the folder). Addresses with a scheme stay as they are."""
    url = (url or "").strip()
    if not url:
        return ""
    if "://" in url or url.lower().startswith(("mailto:", "tel:", "file:", "doi:")):
        return url
    if "@" in url and "/" not in url:
        return "mailto:" + url
    return "https://" + url.lstrip("/")


def url_latex(url: str) -> str:
    r"""Link address as the argument of `\href`: % # & _ ~ become commands hyperref understands."""
    return "".join(_URL_ESCAPES.get(c, c) for c in normalizar_url(url))


def _hex(cor: str) -> str:
    return cor.lstrip("#").upper()[:6]


def _num(x: float) -> str:
    return f"{x:.2f}".rstrip("0").rstrip(".")


def _tamanho(tam: float, linha: float = 1.0) -> str:
    # bp (1/72 in.) = slide unit; so "28" in the program is exactly 28 bp
    return r"\fontsize{%sbp}{%sbp}\selectfont " % (_num(tam), _num(tam * ENTRELINHA * linha))


def _tokens(chars: list[tuple[str, tuple]]) -> list[tuple]:
    """Splits text and math.

    Input: [(character, attributes)]. Output: ("txt", [(c, attr)...]) or
    ("mat", content, attr, displayed).
    """
    toks: list[tuple] = []
    buf: list[tuple[str, tuple]] = []

    def despejar() -> None:
        nonlocal buf
        if buf:
            toks.append(("txt", buf))
            buf = []

    s = "".join(c for c, _ in chars)
    n, i = len(s), 0
    while i < n:
        c = s[i]
        if c == "\\" and i + 1 < n and s[i + 1] == "$":      # literal \$
            buf.append(("$", chars[i][1]))
            i += 2
        elif c == "$":
            destaque = s.startswith("$$", i)
            ab = 2 if destaque else 1
            fim = _achar_fecho(s, i + ab, "$$" if destaque else "$")
            if fim < 0:                                       # without a pair: literal dollar sign
                buf.append(("$", chars[i][1]))
                i += 1
            else:
                despejar()
                toks.append(("mat", s[i + ab:fim], chars[i][1], destaque))
                i = fim + ab
        else:
            buf.append(chars[i])
            i += 1
    despejar()
    return toks


def _achar_fecho(s: str, ini: int, delim: str) -> int:
    i = ini
    while i < len(s):
        if s[i] == "\\":
            i += 2
            continue
        if s.startswith(delim, i):
            return i if s[ini:i].strip() else -1   # empty `$$` is not math
        i += 1
    return -1


def _attr(run: dict) -> tuple:
    return (bool(run.get("b")), bool(run.get("i")), bool(run.get("u")),
            run.get("cor"), run.get("fonte"), run.get("tam"), run.get("link"), run.get("pos"))


def _envolver(texto: str, attr: tuple, eh_matematica: bool = False, escala: float = 1.0) -> str:
    b, i, u, cor, fonte, tam, link, pos = attr
    if link and not eh_matematica:             # link: blue and underlined (if the piece has no color of its own) and clickable in the PDF
        u, cor = True, cor or LINK_COR
    if not eh_matematica:
        if b:
            texto = r"\textbf{%s}" % texto
        if i:
            texto = r"\textit{%s}" % texto
        if u:
            texto = r"\uline{%s}" % texto
        if pos == "sup":
            texto = r"\textsuperscript{%s}" % texto
        elif pos == "sub":
            texto = r"\textsubscript{%s}" % texto
    if cor:
        texto = r"\textcolor[HTML]{%s}{%s}" % (_hex(cor), texto)
    if link and not eh_matematica:
        texto = r"\pxlink{%s}{%s}" % (url_latex(link), texto)
    prefixo = ""
    if fonte:
        prefixo += comando_fontspec(fonte)
    if tam:
        prefixo += _tamanho(tam * escala)
    return "{%s%s}" % (prefixo, texto) if prefixo else texto


def _romano(n: int) -> str:
    saida = ""
    for valor, letra in ((10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= valor:
            saida += letra
            n -= valor
    return saida


def rotulo_de_lista(tipo: str, nivel: int, n: int) -> str:
    """Bullet/number (in LaTeX) of item `n` of a list of `tipo` at `nivel` (0 to 2)."""
    if tipo == "marcador":
        return (r"$\bullet$", r"$\circ$", r"\raisebox{0.2ex}{\rule{0.55ex}{0.55ex}}")[nivel]
    return ("%d." % n, "%s." % (chr(96 + (n - 1) % 26 + 1) if n > 0 else "a"), "%s." % _romano(n))[nivel]


def rotulo_estilizado(rotulo: str, tipo: str, nivel: int, props: dict) -> str:
    """Applies the theme's shape (`props["marcador"]`) and color (`props["cor_marcador"]`) to the list label."""
    if tipo == "marcador" and props.get("marcador") == "triangulo":
        estilo = (r"\scriptstyle", r"\scriptstyle", r"\scriptscriptstyle")[nivel]
        rotulo = r"$%s\blacktriangleright$" % estilo
    if props.get("cor_marcador"):
        rotulo = r"\textcolor[HTML]{%s}{%s}" % (_hex(props["cor_marcador"]), rotulo)
    return rotulo


def _latex_paragrafo(p: dict, tam_padrao: float, rotulo: str | None = None, escala: float = 1.0,
                     nivel: int = 0) -> str:
    """`tam_padrao` already comes multiplied by `escala` (text fitting); the sizes of the pieces do not."""
    chars = [(c, _attr(r)) for r in p["runs"] for c in r["t"]]
    saida = []
    for tok in _tokens(chars):
        if tok[0] == "txt":
            grupo, atual = [], None
            for c, a in tok[1] + [("", None)]:
                if a != atual and grupo:
                    saida.append(_envolver((escapar_link if atual and atual[6] else escapar)("".join(grupo)), atual, escala=escala))
                    grupo = []
                atual = a
                if c:
                    grupo.append(c)
        else:
            _, conteudo, a, destaque = tok
            matematica = r"\[%s\]" % conteudo if destaque else "$%s$" % conteudo
            saida.append(_envolver(matematica, a, eh_matematica=True, escala=escala))
    tam = max([tam_padrao] + [r["tam"] * escala for r in p["runs"] if r.get("tam")])
    linha = float(p.get("linha") or 1.0)
    corpo = "".join(saida) or r"\mbox{}"
    # The line height follows the LARGEST size of the paragraph (\strut), but text without its own size stays at the
    # box default size (before, the whole paragraph inherited the largest size and "Big normal" came out all big).
    base = r"\fontsize{%sbp}{%sbp}\selectfont " % (_num(tam_padrao), _num(tam * ENTRELINHA * linha))
    if rotulo is not None:          # list item: bullet/number hanging to the left of the text (at the largest size, as in the editor)
        automatico = tam_padrao * RECUO_LISTA
        suspenso = float(p["suspenso"]) * escala if p.get("suspenso") is not None else automatico
        recuo = float(p["recuo"]) * escala if p.get("recuo") is not None else automatico * (nivel + 1)   # sub-lists indent one more step
        tam_rotulo = _tamanho(tam, linha) if abs(tam - tam_padrao) > 1e-6 else ""
        pendurado = r"\advance\leftskip by %sbp\noindent\llap{\hbox to %sbp{%s%s\hfil}}" % (
            _num(recuo), _num(suspenso), tam_rotulo, rotulo)
        return "{%s%s\\strut %s\\par}" % (base, pendurado, corpo)
    recuo = ""
    if p.get("recuo"):
        recuo += r"\advance\leftskip by %sbp " % _num(float(p["recuo"]) * escala)
    if p.get("primeira"):
        recuo += r"\parindent=%sbp " % _num(float(p["primeira"]) * escala)
    return "{%s%s\\strut %s\\par}" % (base, recuo, corpo)


_ALIN_CMD = {"e": r"\raggedright ", "c": r"\centering ", "d": r"\raggedleft ", "j": ""}


def latex_corpo(props: dict, largura: float, escala: float = 1.0) -> str:
    """LaTeX code (document body) of a text box of a given width.
    `escala` (< 1) shrinks the whole text ("shrink text to fit" fitting)."""
    fonte = props.get("fonte") or FONTE_PADRAO
    tam = float(props.get("tamanho") or TAMANHO_PADRAO) * escala
    cor = props.get("cor") or COR_PADRAO
    alin_caixa = props.get("alin") or ALINHAMENTO_PADRAO
    linhas = [r"\setlength{\parindent}{0pt}\setlength{\parskip}{0pt}",
              r"%s%s\color[HTML]{%s}" % (comando_fontspec(fonte), _tamanho(tam), _hex(cor))]
    cont, tipos = [0] * (NIVEL_MAX + 1), [None] * (NIVEL_MAX + 1)   # numbering and list kind per level
    for p in props["paragrafos"]:
        alin = _ALIN_CMD.get(p.get("alin") or alin_caixa, "")
        lista = p.get("lista") if p.get("lista") in LISTAS else None
        nivel = min(NIVEL_MAX, int(p.get("nivel") or 0)) if lista else 0
        rotulo = None
        if lista is None:                                   # plain paragraph: all lists restart
            cont, tipos = [0] * (NIVEL_MAX + 1), [None] * (NIVEL_MAX + 1)
        else:
            for k in range(nivel + 1, NIVEL_MAX + 1):       # an item restarts the sub-lists below it
                cont[k], tipos[k] = 0, None
            if tipos[nivel] != lista:                       # switched bullet <-> number: new list
                cont[nivel], tipos[nivel] = 0, lista
            cont[nivel] += 1
            rotulo = rotulo_estilizado(rotulo_de_lista(lista, nivel, cont[nivel]), lista, nivel, props)
        antes, depois = float(p.get("antes") or 0) * escala, float(p.get("depois") or 0) * escala
        if antes > 0:
            linhas.append(r"\vspace*{%sbp}" % _num(antes))
        linhas.append("{%s%s}" % (alin, _latex_paragrafo(p, tam, rotulo, escala, nivel)))
        if depois > 0:
            linhas.append(r"\vspace*{%sbp}" % _num(depois))
    return "\n".join(linhas)
