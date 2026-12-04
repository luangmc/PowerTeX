"""Reads a subset of LaTeX/Beamer and converts it into PowerTeX elements (no Qt).

Serves two uses:
- **text box**: whoever types `\\begin{itemize}\\item a\\end{itemize}` or `\\textbf{x}` in a box gets a list and
  a real bold (`parse_texto`);
- **Insert ▸ LaTeX code**: a piece with `block`, `columns`, `figure`, `tabular`... becomes objects on the slide (`parse_fragmento`);

It only understands what has a translation in PowerTeX (project principle); the rest is ignored with a warning, keeping the text.
Math (`$...$`, `\\[...\\]`, `equation`, `align`) goes raw to LaTeX, as in the rest of the program.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from . import texto_rico as T
from .idioma import tr

QUEBRA = T.QUEBRA_LINHA
PAR = "\x00PAR"                       # internal end-of-paragraph mark

# ----------------------------------------------------------------------------- output elements
Run = dict


@dataclass
class ETexto:
    paragrafos: list[dict]


@dataclass
class EBloco:
    chave: str                         # padrao, alerta, exemplo, teorema, definicao...
    titulo: list[Run]
    paragrafos: list[dict]


@dataclass
class EImagem:
    arquivo: str
    largura_rel: float | None = None   # fraction of the text width (width=0.6\textwidth)
    largura_pt: float | None = None
    altura_pt: float | None = None
    escala: float | None = None
    legenda: list[dict] | None = None
    legenda_acima: bool = False


@dataclass
class ETabela:
    linhas: list[list[list[Run]]]      # rows -> cells -> pieces
    alinhamentos: list[str] = field(default_factory=list)       # "e", "c" or "d" per column
    regras: list[int] = field(default_factory=list)             # horizontal lines (border index)
    legenda: list[dict] | None = None
    legenda_acima: bool = False
    mesclas: list[list[int]] = field(default_factory=list)      # [linha, coluna, n_linhas, n_colunas]


@dataclass
class EColunas:
    colunas: list[tuple[float | None, list]]                    # (fraction of the width, elements)


@dataclass
class Ctx:
    avisos: list[str] = field(default_factory=list)
    cor_alerta: str = "#bd2a2e"
    tam_base: float = 23.0                                      # text size (\small etc. are relative to it)
    cores: dict = field(default_factory=dict)                   # nome -> "#rrggbb" (\definecolor)
    rotulos: dict = field(default_factory=dict)                 # theorem environment -> label (\newtheorem)
    nomes: dict = field(default_factory=dict)                   # \contentsname etc. (\renewcommand)
    imagens: list[str] = field(default_factory=list)

    def avisar(self, msg: str) -> None:
        if msg not in self.avisos:
            self.avisos.append(msg)


CORES_PADRAO = {"black": "#000000", "white": "#ffffff", "red": "#ff0000", "green": "#00ff00", "blue": "#0000ff",
                "cyan": "#00ffff", "magenta": "#ff00ff", "yellow": "#ffff00", "orange": "#ff8000", "gray": "#808080",
                "grey": "#808080", "darkgray": "#404040", "lightgray": "#bfbfbf", "brown": "#bf8040",
                "purple": "#bf0040", "violet": "#800080", "pink": "#ffbfbf", "teal": "#008080", "olive": "#808000"}

# Beamer block and theorem environments -> (PowerTeX block key, default label)
AMBIENTES_BLOCO = {
    "block": ("padrao", None), "alertblock": ("alerta", None), "exampleblock": ("exemplo", None),
    "theorem": ("teorema", "Theorem"), "lemma": ("lema", "Lemma"), "corollary": ("corolario", "Corollary"),
    "proposition": ("proposicao", "Proposition"), "definition": ("definicao", "Definition"),
    "example": ("exemplo", "Example"), "proof": ("padrao", "Proof"),
    "teo": ("teorema", "Teorema"), "lema": ("lema", "Lema"), "corol": ("corolario", "Corolário"),
    "prop": ("proposicao", "Proposição"), "defi": ("definicao", "Definição"),
    "teorema": ("teorema", "Teorema"), "definicao": ("definicao", "Definição"), "proposicao": ("proposicao", "Proposição"),
    "corolario": ("corolario", "Corolário"), "exemplo": ("exemplo", "Exemplo"), "demonstracao": ("padrao", "Demonstração"),
}
AMBIENTES_LISTA = {"itemize": "marcador", "enumerate": "numero", "description": "marcador"}
TAMANHOS_REL = {"tiny": 0.5, "scriptsize": 0.6, "footnotesize": 0.7, "small": 0.85, "normalsize": 1.0, "large": 1.2,
                "Large": 1.44, "LARGE": 1.73, "huge": 2.07, "Huge": 2.49}
IGNORAR_SEM_ARG = {"centering", "raggedright", "raggedleft", "noindent", "pause", "medskip", "bigskip", "smallskip",
                   "newpage", "clearpage", "hfill", "vfill", "quad", "qquad", "rmfamily", "sffamily", "mdseries",
                   "upshape", "normalfont", "hline", "toprule", "midrule", "bottomrule", "par", "maketitle", "relax",
                   "protect", "ignorespaces", "strut", "null", "allowbreak", "linebreak", "nolinebreak", "item"}
IGNORAR_COM_ARG = {"vspace", "hspace", "vspace*", "hspace*", "label", "phantom", "vphantom", "hphantom", "footnote",
                   "index", "setlength", "addtolength", "thispagestyle", "pagestyle", "setcounter", "usebeamercolor",
                   "setbeamercolor", "setbeamerfont", "setbeamertemplate", "usetheme", "usecolortheme", "logo",
                   "note", "only", "uncover", "visible", "invisible", "onslide", "includeonly", "nocite"}
FORMATOS = {"textbf": {"b": True}, "bf": {"b": True}, "textit": {"i": True}, "emph": {"i": True}, "textsl": {"i": True},
            "it": {"i": True}, "em": {"i": True}, "underline": {"u": True}, "uline": {"u": True},
            "textsuperscript": {"pos": "sup"}, "textsubscript": {"pos": "sub"},
            "texttt": {"fonte": "Latin Modern Mono"}, "tt": {"fonte": "Latin Modern Mono"},
            "bfseries": {"b": True}, "itshape": {"i": True}, "slshape": {"i": True}, "ttfamily": {"fonte": "Latin Modern Mono"}}
ACENTOS = {"'": "\u0301", "`": "\u0300", "^": "\u0302", "~": "\u0303", '"': "\u0308", "c": "\u0327", "v": "\u030c",
           "u": "\u0306", "H": "\u030b", "r": "\u030a", "=": "\u0304", ".": "\u0307"}
SIMBOLOS = {"ldots": "…", "dots": "…", "textellipsis": "…", "LaTeX": "LaTeX", "TeX": "TeX", "XeLaTeX": "XeLaTeX",
            "textbullet": "•", "textendash": "–", "textemdash": "—", "textbackslash": "\\", "ss": "ß", "ae": "æ",
            "AE": "Æ", "oe": "œ", "OE": "Œ", "aa": "å", "AA": "Å", "o": "ø", "O": "Ø", "l": "ł", "L": "Ł",
            "i": "ı", "j": "ȷ", "S": "§", "P": "¶", "copyright": "©", "pounds": "£", "euro": "€", "dag": "†",
            "ddag": "‡", "textregistered": "®", "texttrademark": "™", "textdegree": "°", "guillemotleft": "«",
            "guillemotright": "»", "today": "", "ordfeminine": "ª", "ordmasculine": "º", "textordfeminine": "ª",
            "textordmasculine": "º"}
NOMES_PADRAO = {"contentsname": "Sumário", "figurename": "Figura", "tablename": "Tabela", "refname": "Referências",
                "bibname": "Referências", "abstractname": "Resumo"}
CITACOES = {"cite", "citep", "citet", "parencite", "textcite", "autocite", "fullcite", "footcite", "citeauthor", "citeyear",
            "ref", "eqref", "autoref", "cref", "pageref"}
ESCAPES_LITERAIS = {"&": "&", "%": "%", "#": "#", "_": "_", "{": "{", "}": "}", "$": "\\$", " ": " ", ",": " ",
                    ";": " ", ":": " ", "!": "", "/": "", "-": "", "@": "", "\\": QUEBRA}

# ----------------------------------------------------------------------------- reading utilities
_COMENTARIO = re.compile(r"(?<!\\)%[^\n]*")


def tirar_comentarios(s: str) -> str:
    return _COMENTARIO.sub("", s)


def _depois_do_comando(s: str, j: int) -> int:
    """After a control word (\\bfseries) TeX ignores the spaces and a line break."""
    while j < len(s) and s[j] in " \t":
        j += 1
    if j < len(s) and s[j] == "\n":
        j += 1
        while j < len(s) and s[j] in " \t":
            j += 1
    return j


def _pular(s: str, i: int) -> int:
    while i < len(s) and s[i] in " \t\r\n":
        i += 1
    return i


def _grupo(s: str, i: int) -> tuple[str, int]:
    """s[i] == "{": returns (content without the braces, index after the closing brace)."""
    nivel, j = 0, i
    while j < len(s):
        c = s[j]
        if c == "\\":
            j += 2
            continue
        if c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
            if nivel == 0:
                return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


def _opcional(s: str, i: int) -> tuple[str | None, int]:
    j = _pular(s, i)
    if j < len(s) and s[j] == "[":
        nivel, k = 0, j
        while k < len(s):
            if s[k] == "{":
                _, k = _grupo(s, k)
                continue
            if s[k] == "[":
                nivel += 1
            elif s[k] == "]":
                nivel -= 1
                if nivel == 0:
                    return s[j + 1:k], k + 1
            k += 1
    return None, i


def _arg(s: str, i: int) -> tuple[str | None, int]:
    """Next argument between braces (skipping spaces); None if there is none."""
    j = _pular(s, i)
    if j < len(s) and s[j] == "{":
        return _grupo(s, j)
    return None, i


def _nome_comando(s: str, i: int) -> tuple[str, int]:
    """s[i] == "\\": (name, index after). Name = letters (with optional *) or a single symbol."""
    j = i + 1
    if j >= len(s):
        return "", j
    if s[j].isalpha():
        k = j
        while k < len(s) and s[k].isalpha():
            k += 1
        if k < len(s) and s[k] == "*":
            k += 1
        return s[j:k], k
    return s[j], j + 1


def _fim_do_ambiente(s: str, i: int, nome: str) -> tuple[int, int]:
    """`i` points right after `\\begin{nome}...`: returns (start of `\\end{nome}`, index after it)."""
    padrao = re.compile(r"\\(begin|end)\s*\{" + re.escape(nome) + r"\}")
    nivel = 1
    for m in padrao.finditer(s, i):
        nivel += 1 if m.group(1) == "begin" else -1
        if nivel == 0:
            return m.start(), m.end()
    return len(s), len(s)


def _cor(spec: str, modelo: str | None, ctx: Ctx) -> str | None:
    spec = spec.strip()
    if modelo and modelo.upper() == "HTML":
        return "#" + spec.lstrip("#")[:6].lower()
    if modelo and modelo.lower() == "rgb":
        try:
            r, g, b = (float(x) for x in spec.split(","))
            return "#%02x%02x%02x" % tuple(round(max(0.0, min(1.0, v)) * 255) for v in (r, g, b))
        except ValueError:
            return None
    if modelo and modelo.lower() == "gray":
        try:
            v = round(float(spec) * 255)
            return "#%02x%02x%02x" % (v, v, v)
        except ValueError:
            return None
    nome = spec.split("!")[0]
    cor = ctx.cores.get(nome) or CORES_PADRAO.get(nome)
    if cor is None:
        ctx.avisar(tr("cor desconhecida: {spec}", spec=spec))
    return cor


# ----------------------------------------------------------------------------- running text
def _acento(letra: str, marca: str) -> str:
    return unicodedata.normalize("NFC", letra + marca)


def _inline(s: str, ctx: Ctx, attrs: dict | None = None) -> list[Run]:
    """Text with commands -> pieces (`{"t": ..., "b": True ...}`). New paragraph = piece `{"t": PAR}`."""
    attrs = dict(attrs or {})
    runs: list[Run] = []
    buf: list[str] = []

    def emitir() -> None:
        if buf:
            runs.append({"t": "".join(buf), **attrs})
            buf.clear()

    i, n = 0, len(s)
    while i < n:
        c = s[i]
        if c == "\\":
            nome, j = _nome_comando(s, i)
            if nome == "begin":                       # environment inside the text (math or unknown)
                amb, k = _arg(s, j)
                amb = (amb or "").strip()
                ini = k
                fim, depois = _fim_do_ambiente(s, ini, amb)
                corpo = s[ini:fim]
                if amb in ("equation", "equation*", "displaymath", "align", "align*", "gather", "gather*", "multline",
                           "multline*", "eqnarray", "eqnarray*", "flalign", "flalign*"):
                    emitir()
                    interno = corpo.strip()
                    if amb.startswith(("align", "flalign", "eqnarray")):
                        interno = r"\begin{aligned}" + interno + r"\end{aligned}"
                    elif amb.startswith(("gather", "multline")):
                        interno = r"\begin{gathered}" + interno + r"\end{gathered}"
                    runs.append({"t": "$$" + interno + "$$", **attrs})
                elif amb in ("center", "flushleft", "flushright", "minipage", "small", "footnotesize", "large", "tiny",
                             "quote", "quotation", "sloppypar"):
                    if amb == "minipage":
                        _opcional(s, k)
                        _arg(s, _opcional(s, k)[1])
                    emitir()
                    runs.extend(_inline(corpo, ctx, attrs))
                else:
                    ctx.avisar(tr("ambiente \\begin{{{amb}}} não é suportado dentro do texto (mantido só o conteúdo)", amb=amb))
                    emitir()
                    runs.extend(_inline(corpo, ctx, attrs))
                i = depois
                continue
            if nome in ("[", "("):                    # math \[ ... \]  /  \( ... \)
                fecha = r"\]" if nome == "[" else r"\)"
                k = s.find(fecha, j)
                k = len(s) if k < 0 else k
                emitir()
                interno = s[j:k].strip()
                runs.append({"t": ("$$" + interno + "$$") if nome == "[" else ("$" + interno + "$"), **attrs})
                i = k + 2
                continue
            if nome in FORMATOS and nome not in ("bfseries", "itshape", "slshape", "ttfamily", "bf", "it", "em", "tt"):
                arg, k = _arg(s, j)
                if arg is not None:
                    emitir()
                    runs.extend(_inline(arg, ctx, {**attrs, **FORMATOS[nome]}))
                    i = k
                    continue
            if nome in ("bfseries", "itshape", "slshape", "ttfamily", "bf", "it", "em", "tt"):      # switch until the end of the group
                emitir()
                attrs.update(FORMATOS[nome])
                i = _depois_do_comando(s, j)
                continue
            if nome == "alert":
                arg, k = _arg(s, j)
                emitir()
                runs.extend(_inline(arg or "", ctx, {**attrs, "cor": ctx.cor_alerta}))
                i = k
                continue
            if nome in ("textcolor", "color", "colorbox"):
                modelo, k = _opcional(s, j)
                cor_nome, k = _arg(s, k)
                cor = _cor(cor_nome or "", modelo, ctx)
                if nome == "color":
                    emitir()
                    if cor:
                        attrs["cor"] = cor
                    i = _depois_do_comando(s, k)
                    continue
                if nome == "colorbox":
                    cor = None
                texto, k = _arg(s, k)
                emitir()
                runs.extend(_inline(texto or "", ctx, {**attrs, **({"cor": cor} if cor else {})}))
                i = k
                continue
            if nome in ("textsc", "textsf", "textrm", "textnormal", "textup", "textmd", "mbox", "hbox", "text", "texorpdfstring",
                        "ensuremath", "makebox", "foreignlanguage"):
                if nome == "foreignlanguage":
                    _, j = _arg(s, j)
                if nome == "texorpdfstring":
                    arg, k = _arg(s, j)
                    _, k = _arg(s, k)
                else:
                    _opcional(s, j)
                    arg, k = _arg(s, _opcional(s, j)[1])
                emitir()
                runs.extend(_inline(arg or "", ctx, attrs))
                i = k
                continue
            if nome in ("href", "url"):
                alvo, k = _arg(s, j)
                digitado = (alvo or "").replace("\\string", "").replace("\\~{}", "~").replace("\\", "").strip()
                endereco = T.normalizar_url(digitado)          # (the text shown is the typed one; the link takes the full address)
                emitir()
                if nome == "href":
                    texto, k = _arg(s, k)
                    runs.extend(_inline(texto or digitado, ctx, {**attrs, "link": endereco} if endereco else attrs))
                elif endereco:
                    runs.append({"t": digitado, **attrs, "link": endereco})
                i = k
                continue
            if nome in CITACOES:
                k = j
                for _ in range(2):                    # up to two optional arguments: \cite[p. 3]{chave}
                    _, k = _opcional(s, k)
                arg, k = _arg(s, k)
                buf.append(f"[{(arg or '').strip()}]")
                ctx.avisar(tr("citações e referências cruzadas não são calculadas pelo PowerTeX: ficou o nome entre colchetes"))
                i = k
                continue
            if nome in SIMBOLOS:
                buf.append(SIMBOLOS[nome])
                # a command without an argument "eats" the next space
                i = j
                if j < n and s[j] == "{" and s[j:j + 2] == "{}":
                    i = j + 2
                elif j < n and s[j] == " ":
                    i = j + 1
                continue
            if nome in ACENTOS and (not nome.isalpha() or nome in ("c", "v", "u", "H", "r")):
                k = _pular(s, j) if nome.isalpha() else j
                letra = ""
                if k < n and s[k] == "{":
                    letra, k = _grupo(s, k)
                elif k < n:
                    letra, k = s[k], k + 1
                if letra:
                    buf.append(_acento(letra[0], ACENTOS[nome]) + letra[1:])
                    i = k
                    continue
            if nome in ESCAPES_LITERAIS:
                lit = ESCAPES_LITERAIS[nome]
                if nome == "\\":
                    _opcional(s, j)
                    emitir()
                    runs.append({"t": QUEBRA, **attrs})
                    i = _opcional(s, j)[1] if _opcional(s, j)[0] is not None else j
                    continue
                buf.append(lit)
                i = j
                continue
            if nome in TAMANHOS_REL:                       # \small, \large...: size switch (relative to the text's)
                emitir()
                if TAMANHOS_REL[nome] == 1.0:
                    attrs.pop("tam", None)
                else:
                    attrs["tam"] = round(ctx.tam_base * TAMANHOS_REL[nome], 1)
                i = _depois_do_comando(s, j)
                continue
            if nome in IGNORAR_SEM_ARG:
                i = _depois_do_comando(s, j)
                continue
            if nome in NOMES_PADRAO:
                buf.append(ctx.nomes.get(nome, NOMES_PADRAO[nome]))
                i = _depois_do_comando(s, j)
                continue
            if nome == "par":
                emitir()
                runs.append({"t": PAR})
                i = j
                continue
            if nome in IGNORAR_COM_ARG:
                _opcional(s, j)
                _, k = _arg(s, _opcional(s, j)[1])
                if nome in ("setbeamercolor", "setbeamerfont", "setbeamertemplate", "setlength", "addtolength", "setcounter"):
                    _, k = _arg(s, k)
                i = k
                continue
            if nome in ("textbf", "textit", "emph", "underline"):                       # (without an argument: ignored)
                i = j
                continue
            # unknown command: keeps the text of the argument, warns
            arg, k = _arg(s, _opcional(s, j)[1])
            ctx.avisar(tr("comando \\{nome} não é suportado (mantido só o texto)", nome=nome) if arg
                       else tr("comando \\{nome} não é suportado (ignorado)", nome=nome))
            if arg is not None:
                emitir()
                runs.extend(_inline(arg, ctx, attrs))
                i = k
            else:
                i = j
            continue
        if c == "$":                                  # math: goes raw
            duplo = s.startswith("$$", i)
            marca = "$$" if duplo else "$"
            k = s.find(marca, i + len(marca))
            while k > 0 and s[k - 1] == "\\":
                k = s.find(marca, k + 1)
            k = len(s) if k < 0 else k
            emitir()
            runs.append({"t": marca + s[i + len(marca):k] + marca, **attrs})
            i = k + len(marca)
            continue
        if c == "{":                                   # group: switches inside it do not leak
            arg, k = _grupo(s, i)
            emitir()
            runs.extend(_inline(arg, ctx, attrs))
            i = k
            continue
        if c == "}":
            i += 1
            continue
        if c == "~":
            buf.append("\u00a0")
            i += 1
            continue
        if s.startswith("---", i):
            buf.append("—")
            i += 3
            continue
        if s.startswith("--", i):
            buf.append("–")
            i += 2
            continue
        if s.startswith("``", i):
            buf.append("“")
            i += 2
            continue
        if s.startswith("''", i):
            buf.append("”")
            i += 2
            continue
        if c == "`":
            buf.append("‘")
            i += 1
            continue
        if c == "'" and 0 < i and s[i - 1].isalpha() and i + 1 < n and s[i + 1].isalpha():
            buf.append("’")
            i += 1
            continue
        if c in "\n\r\t ":
            k = i
            quebras = 0
            while k < n and s[k] in "\n\r\t ":
                quebras += s[k] == "\n"
                k += 1
            if quebras >= 2:
                emitir()
                runs.append({"t": PAR})
            else:
                buf.append(" ")
            i = k
            continue
        buf.append(c)
        i += 1
    emitir()
    return runs


def _runs_para_paragrafos(runs: list[Run]) -> list[list[Run]]:
    """Splits into paragraphs (PAR mark), joins repeated spaces and trims the ends of each one."""
    pars: list[list[Run]] = [[]]
    for r in runs:
        if r["t"] == PAR:
            pars.append([])
        else:
            pars[-1].append(dict(r))
    saida = []
    for p in pars:
        for k, r in enumerate(p):                      # repeated spaces between pieces
            r["t"] = re.sub(r" {2,}", " ", r["t"])
        while p and p[0]["t"].strip(" ") == "" and p[0]["t"] != QUEBRA:
            p.pop(0)
        if p:
            p[0]["t"] = p[0]["t"].lstrip(" ")
        while p and p[-1]["t"].strip(" ") == "" and p[-1]["t"] != QUEBRA:
            p.pop()
        if p:
            p[-1]["t"] = p[-1]["t"].rstrip(" ")
        while p and p[-1]["t"] == QUEBRA:               # a break at the end of the paragraph has no effect
            p.pop()
        if p:
            saida.append([r for r in p if r["t"]])
    return saida


def runs_de(src: str, ctx: Ctx | None = None) -> list[Run]:
    """Short text (block title, cell...) -> pieces, without extra paragraphs (breaks become spaces)."""
    ctx = ctx or Ctx()
    pars = _runs_para_paragrafos(_inline(tirar_comentarios(src), ctx))
    runs: list[Run] = []
    for k, p in enumerate(pars):
        if k:
            runs.append({"t": " "})
        runs.extend(p)
    return T.normalizar([{"alin": None, "runs": runs}])[0]["runs"] if runs else []


# ----------------------------------------------------------------------------- listas
def _partes_de_item(corpo: str) -> list[tuple[str | None, str]]:
    """Splits the body of an itemize/enumerate into items: [(optional label, text)] (ignores \\item inside nested environments)."""
    itens: list[tuple[str | None, str]] = []
    i, n = 0, len(corpo)
    inicio = None
    rotulo = None
    nivel = 0
    while i < n:
        if corpo[i] == "\\":
            nome, j = _nome_comando(corpo, i)
            if nome == "begin":
                nivel += 1
            elif nome == "end":
                nivel -= 1
            elif nome == "item" and nivel == 0:
                if inicio is not None:
                    itens.append((rotulo, corpo[inicio:i]))
                rotulo, k = _opcional(corpo, j)
                inicio = k
                i = k
                continue
            i = j
            continue
        i += 1
    if inicio is not None:
        itens.append((rotulo, corpo[inicio:]))
    return itens


def _lista(corpo: str, tipo: str, nivel: int, ctx: Ctx, descricao: bool = False) -> list[dict]:
    """Body of a list environment -> paragraphs (one per item, sub-lists with a higher `nivel`)."""
    saida: list[dict] = []
    nivel_ok = min(T.NIVEL_MAX, nivel)
    for rotulo, texto in _partes_de_item(corpo):
        # separates the item text and nested lists
        pecas: list[tuple[str, str]] = []                # ("txt"|"lista", content/kind, body)
        i, atual = 0, 0
        achados = []
        for m in re.finditer(r"\\begin\s*\{(itemize|enumerate|description)\}", texto):
            if m.start() < i:
                continue
            fim, depois = _fim_do_ambiente(texto, m.end(), m.group(1))
            achados.append((m.start(), m.group(1), texto[m.end():fim], depois))
            i = depois
        pos = 0
        item_txt = []
        subs = []
        for ini, amb, sub, depois in achados:
            item_txt.append(texto[pos:ini])
            subs.append((amb, sub))
            pos = depois
        item_txt.append(texto[pos:])
        runs = _inline("".join(item_txt), ctx)
        if rotulo and descricao:
            runs = [{"t": rotulo.strip() + ": ", "b": True}] + runs
        pars = _runs_para_paragrafos(runs)
        # extra paragraphs inside the item become line breaks
        runs_item: list[Run] = []
        for k, p in enumerate(pars):
            if k:
                runs_item.append({"t": QUEBRA})
            runs_item.extend(p)
        par = {"alin": None, "runs": runs_item, "lista": tipo}
        if nivel_ok:
            par["nivel"] = nivel_ok
        saida.append(par)
        for amb, sub in subs:
            saida.extend(_lista(sub, AMBIENTES_LISTA[amb], nivel + 1, ctx, amb == "description"))
    return saida


# ----------------------------------------------------------------------------- text of a box
_BLOCOS_NO_TEXTO = r"(?:itemize|enumerate|description)"


def parse_texto(src: str, ctx: Ctx | None = None) -> list[dict]:
    """LaTeX typed in a text box -> PowerTeX paragraphs (lists, bold, italic, color, math...)."""
    ctx = ctx or Ctx()
    s = tirar_comentarios(src)
    paragrafos: list[dict] = []
    pos = 0

    def texto_comum(trecho: str) -> None:
        for p in _runs_para_paragrafos(_inline(trecho, ctx)):
            paragrafos.append({"alin": None, "runs": p})

    for m in re.finditer(r"\\begin\s*\{(itemize|enumerate|description)\}", s):
        if m.start() < pos:
            continue
        texto_comum(s[pos:m.start()])
        fim, depois = _fim_do_ambiente(s, m.end(), m.group(1))
        paragrafos.extend(_lista(s[m.end():fim], AMBIENTES_LISTA[m.group(1)], 0, ctx, m.group(1) == "description"))
        pos = depois
    texto_comum(s[pos:])
    return T.normalizar(paragrafos) if paragrafos else [{"alin": None, "runs": []}]


_PADRAO_COMANDOS = re.compile(
    r"\\(?:begin\s*\{(?:itemize|enumerate|description|block|alertblock|exampleblock|theorem|lemma|corollary|proposition|definition|"
    r"example|columns|figure|table|tabular|frame|center)\}|item\b|textbf\{|textit\{|emph\{|underline\{|alert\{|texttt\{|url\{|href\{|"
    r"textcolor(?:\[[^\]]*\])?\{|section\{|frametitle\{|includegraphics)")


def tem_comandos_latex(paragrafos: list[dict]) -> bool:
    """Does the text (outside math) have commands PowerTeX can convert (to offer the conversion)?"""
    texto = T.texto_plano(paragrafos)
    sem_mat = re.sub(r"\$\$.*?\$\$|\$[^$]*\$", "", texto, flags=re.S)
    return bool(_PADRAO_COMANDOS.search(sem_mat))


def tem_estrutura(src: str) -> bool:
    """Does the text have block environments (columns, figure, table, block...) besides text and lists?"""
    return bool(re.search(r"\\begin\s*\{(?:block|alertblock|exampleblock|columns|figure|table|tabular|frame|theorem|lemma|corollary|"
                          r"proposition|definition|example|teo|lema|corol|prop|defi)\}|\\includegraphics", tirar_comentarios(src)))


# ----------------------------------------------------------------------------- estrutura: blocos, colunas, figuras, tabelas
LARGURA_TEXTO_PT = 840.0                 # text width of a 16:9 slide (to convert absolute widths into a fraction)
UNIDADES_PT = {"pt": 1.0, "bp": 1.0, "cm": 28.3465, "mm": 2.83465, "in": 72.0, "em": 12.0}
ENV_ESTRUTURA = set(AMBIENTES_BLOCO) | {"columns", "figure", "figure*", "table", "table*", "tabular", "tabularx"}


def _comprimento(spec: str) -> tuple[float | None, float | None]:
    """"0.5\\textwidth" -> (0.5, None); "5cm" -> (None, 141.7 pt); anything else -> (None, None)."""
    spec = spec.strip()
    m = re.fullmatch(r"([0-9]*\.?[0-9]+)?\s*\\(textwidth|linewidth|columnwidth|paperwidth|hsize)", spec)
    if m:
        return (float(m.group(1)) if m.group(1) else 1.0), None
    m = re.fullmatch(r"([0-9]*\.?[0-9]+)\s*(pt|bp|cm|mm|in|em)", spec)
    if m:
        return None, float(m.group(1)) * UNIDADES_PT[m.group(2)]
    return None, None


def _imagem(s: str, i: int, ctx: Ctx) -> tuple[EImagem | None, int]:
    """`i` right after \\includegraphics: options and file."""
    opcoes, k = _opcional(s, i)
    arq, k = _arg(s, k)
    if not arq:
        return None, k
    arq = arq.strip()
    ctx.imagens.append(arq)
    img = EImagem(arq)
    for par in (opcoes or "").split(","):
        if "=" not in par:
            continue
        chave, valor = (x.strip() for x in par.split("=", 1))
        if chave == "width":
            rel, pt = _comprimento(valor)
            img.largura_rel, img.largura_pt = rel, pt
        elif chave == "height":
            _rel, pt = _comprimento(valor)
            img.altura_pt = pt
        elif chave == "scale":
            try:
                img.escala = float(valor)
            except ValueError:
                pass
        elif chave not in ("keepaspectratio", "page", "angle", "trim", "clip"):
            ctx.avisar(tr("opção de imagem '{chave}' ignorada", chave=chave))
    return img, k


def _dividir_topo(s: str, separador: str) -> list[str]:
    """Splits `s` by `separador` ("&" or "\\\\") outside braces and math ($...$)."""
    partes, atual, nivel, mat, i = [], [], 0, False, 0
    while i < len(s):
        c = s[i]
        if nivel == 0 and not mat and s.startswith(separador, i):
            partes.append("".join(atual))
            atual = []
            i += len(separador)
            continue
        if c == "\\":
            atual.append(s[i:i + 2])
            i += 2
            continue
        if c == "{":
            nivel += 1
        elif c == "}":
            nivel -= 1
        elif c == "$":
            mat = not mat
        atual.append(c)
        i += 1
    partes.append("".join(atual))
    return partes


_REGRA = re.compile(r"\\(?:toprule|midrule|bottomrule|hline|cmidrule(?:\s*\([^)]*\))?\s*\{[^}]*\}|cline\s*\{[^}]*\})")


def _tabular(corpo: str, spec: str, ctx: Ctx) -> ETabela:
    alinh = []
    for ch in re.sub(r"@\{[^}]*\}|!\{[^}]*\}|\|", "", spec):
        if ch in "clr":
            alinh.append({"c": "c", "l": "e", "r": "d"}[ch])
        elif ch in "pmbX":
            alinh.append("e")
    regras: list[int] = []
    linhas: list[list[list[Run]]] = []
    mesclas: list[list[int]] = []
    for src in _dividir_topo(corpo, "\\\\"):
        achou_antes = bool(_REGRA.match(src.lstrip()))
        resto = src
        while True:                                              # horizontal lines before the text of the row
            m = _REGRA.match(resto.lstrip())
            if not m:
                break
            if len(linhas) not in regras:
                regras.append(len(linhas))
            resto = resto.lstrip()[m.end():]
        sufixo = re.search(r"(?:\s*" + _REGRA.pattern + r")+\s*$", resto)
        com_regra_no_fim = False
        if sufixo and resto[:sufixo.start()].strip():
            com_regra_no_fim = True
            resto = resto[:sufixo.start()]
        if not resto.strip():
            continue
        linha: list[list[Run]] = []
        for c in _dividir_topo(resto, "&"):
            mm = re.match(r"\s*\\multicolumn\s*\{(\d+)\}\s*\{[^}]*\}\s*\{(.*)\}\s*$", c, re.S)
            if mm:
                n = int(mm.group(1))
                mesclas.append([len(linhas), len(linha), 1, n])
                linha.append(runs_de(mm.group(2), ctx))
                linha.extend([[] for _ in range(n - 1)])
            else:
                linha.append(runs_de(c, ctx))
        linhas.append(linha)
        if com_regra_no_fim and len(linhas) not in regras:
            regras.append(len(linhas))
    n_col = max((len(linha) for linha in linhas), default=0)
    for linha in linhas:
        linha.extend([[] for _ in range(n_col - len(linha))])
    return ETabela(linhas, (alinh + ["c"] * n_col)[:n_col], sorted(set(regras)), mesclas=mesclas)


def _titulo_do_bloco(s: str, i: int) -> tuple[str | None, int]:
    r"""Title of a `\begin{block}`: the correct Beamer form is `{Title}`, but `[Title]` is also accepted (as in theorems);
    a slide specification `<2->` before it is ignored. Returns (title or None, index where the body starts)."""
    j = _pular(s, i)
    if j < len(s) and s[j] == "<":
        fim = s.find(">", j)
        j = _pular(s, fim + 1) if fim >= 0 else j
    opcional, k = _opcional(s, j)
    arg, k2 = _arg(s, k)
    if arg is not None:
        return arg, k2
    if opcional is not None:
        return opcional, k
    return None, i


def _estrutura(env: str, s: str, ini: int, fim: int, ctx: Ctx) -> list:
    """Converts environment `env` whose body is s[ini:fim] (ini right after \\begin{env})."""
    corpo = s[ini:fim]
    if env in AMBIENTES_BLOCO:
        chave, rotulo = AMBIENTES_BLOCO[env]
        if env in ("block", "alertblock", "exampleblock"):
            titulo, k = _titulo_do_bloco(s, ini)
            corpo = s[k:fim]
            runs = runs_de(titulo or "", ctx)
        else:
            nome, k = _opcional(s, ini)
            corpo = s[k:fim] if nome is not None else corpo
            rot = ctx.rotulos.get(env) or rotulo or env
            runs = runs_de(rot + (f" ({nome})" if nome else ""), ctx)
        return [EBloco(chave, runs, parse_texto(corpo, ctx))]
    if env == "columns":
        _opcional(s, ini)
        colunas = []
        base = _opcional(s, ini)[1]
        interior = s[base:fim]
        for m in re.finditer(r"\\begin\s*\{column\}", interior):
            k = m.end()
            _, k = _opcional(interior, k)
            largura, k = _arg(interior, k)
            f, _depois = _fim_do_ambiente(interior, k, "column")
            rel, pt = _comprimento(largura or "")
            frac = rel if rel is not None else (pt / LARGURA_TEXTO_PT if pt else None)
            colunas.append((frac, _elementos(interior[k:f], ctx)))
        return [EColunas(colunas)] if colunas else []
    if env in ("figure", "figure*", "table", "table*"):
        _opcional(s, ini)
        return _elementos(corpo, ctx)
    if env in ("tabular", "tabularx"):
        k = ini
        if env == "tabularx":
            _, k = _arg(s, k)
        _opcional(s, k)
        spec, k = _arg(s, _opcional(s, k)[1])
        return [_tabular(s[k:fim], spec or "", ctx)]
    return []


def _elementos(s: str, ctx: Ctx) -> list:
    """Splits a piece into elements: text, blocks, columns, images and tables (in the order they appear)."""
    saida: list = []
    padrao = re.compile(r"\\begin\s*\{(\w+\*?)\}|\\includegraphics\b|\\caption\s*(?:\[[^\]]*\])?\s*\{")
    ultimo, pos = 0, 0
    legenda: list[dict] | None = None
    legenda_antes = False
    imagem_vista = False

    def texto(trecho: str) -> None:
        if trecho.strip():
            pars = parse_texto(trecho, ctx)
            if not T.esta_vazio(pars):
                saida.append(ETexto(pars))

    while True:
        m = padrao.search(s, pos)
        if not m:
            break
        if m.group(0).startswith("\\caption"):
            texto(s[ultimo:m.start()])
            conteudo, k = _grupo(s, m.end() - 1)
            legenda = [{"alin": None, "runs": runs_de(conteudo, ctx)}]
            legenda_antes = not imagem_vista and not any(isinstance(e, ETabela) for e in saida)
            ultimo = pos = k
            continue
        if m.group(0).startswith("\\includegraphics"):
            texto(s[ultimo:m.start()])
            img, k = _imagem(s, m.end(), ctx)
            if img is not None:
                saida.append(img)
                imagem_vista = True
            ultimo = pos = k
            continue
        env = m.group(1)
        if env not in ENV_ESTRUTURA:
            pos = m.end()
            continue
        texto(s[ultimo:m.start()])
        fim, depois = _fim_do_ambiente(s, m.end(), env)
        saida.extend(_estrutura(env, s, m.end(), fim, ctx))
        ultimo = pos = depois
    texto(s[ultimo:])
    if legenda is not None:
        alvo = next((e for e in saida if isinstance(e, (EImagem, ETabela))), None)
        if alvo is not None:
            alvo.legenda = legenda
            alvo.legenda_acima = legenda_antes
    return saida


def parse_fragmento(src: str, ctx: Ctx | None = None) -> list:
    """Piece of LaTeX/Beamer -> elements (ETexto, EBloco, EColunas, EImagem, ETabela) in the order they appear."""
    ctx = ctx or Ctx()
    return _elementos(tirar_comentarios(src), ctx)


# ----------------------------------------------------------------------------- document labels and colors
def _aprender(texto: str, ctx: Ctx) -> None:
    """Reads from the preamble (or from a .sty) the colors (\\definecolor) and the theorem labels (\\newtheorem)."""
    for m in re.finditer(r"\\definecolor\s*\{([^}]*)\}\s*\{([^}]*)\}\s*\{([^}]*)\}", texto):
        cor = _cor(m.group(3), m.group(2).strip(), ctx)
        if cor:
            ctx.cores[m.group(1).strip()] = cor
    for m in re.finditer(r"\\renewcommand\s*\{\\(\w+name)\}\s*\{([^}]*)\}", texto):
        ctx.nomes[m.group(1)] = m.group(2).strip()
    for m in re.finditer(r"\\newtheorem\*?\s*\{([^}]*)\}\s*(?:\[[^\]]*\])?\s*\{([^}]*)\}", texto):
        ctx.rotulos[m.group(1).strip()] = m.group(2).strip()
