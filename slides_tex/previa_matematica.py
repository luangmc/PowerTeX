"""Approximate look of inline math for the Qt preview (no Qt).

While LaTeX has not rendered a box yet (or while it is being moved/resized), the slide shows a Qt
preview. Showing the math as code ($\\pm$, keV$_{ee}$...) makes the text much wider than in the PDF,
so the line breaks and the height change when LaTeX finishes. Here the simple math becomes Unicode
symbols, sub/superscripts and italic letters, which take about the same space as the real formula.
Only for the preview: while typing, the editor keeps showing the code.
"""

from __future__ import annotations

from . import texto_rico as T

GREGAS = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau upsilon phi "
          "chi psi omega").split()
_MIN = "αβγδεζηθικλμνξπρστυφχψω"
_MAI = {"Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ",
        "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω"}
SIMBOLOS = {**dict(zip(GREGAS, _MIN)), **_MAI,
            "varepsilon": "ε", "vartheta": "ϑ", "varphi": "φ", "varrho": "ϱ", "varsigma": "ς",
            "pm": "±", "mp": "∓", "times": "×", "cdot": "·", "div": "÷", "ast": "∗", "star": "⋆", "circ": "∘",
            "bullet": "•", "approx": "≈", "sim": "∼", "simeq": "≃", "cong": "≅", "equiv": "≡", "neq": "≠", "ne": "≠",
            "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "ll": "≪", "gg": "≫", "propto": "∝", "infty": "∞",
            "partial": "∂", "nabla": "∇", "sum": "∑", "prod": "∏", "int": "∫", "oint": "∮", "sqrt": "√",
            "rightarrow": "→", "to": "→", "leftarrow": "←", "gets": "←", "leftrightarrow": "↔",
            "Rightarrow": "⇒", "Leftarrow": "⇐", "Leftrightarrow": "⇔", "implies": "⟹", "iff": "⟺",
            "uparrow": "↑", "downarrow": "↓", "mapsto": "↦", "in": "∈", "notin": "∉", "subset": "⊂",
            "subseteq": "⊆", "supset": "⊃", "cup": "∪", "cap": "∩", "emptyset": "∅", "forall": "∀",
            "exists": "∃", "neg": "¬", "wedge": "∧", "vee": "∨", "angle": "∠", "perp": "⊥", "parallel": "∥",
            "degree": "°", "prime": "′", "hbar": "ℏ", "ell": "ℓ", "Re": "ℜ", "Im": "ℑ", "aleph": "ℵ",
            "ldots": "…", "cdots": "⋯", "dots": "…", "langle": "⟨", "rangle": "⟩", "lbrace": "{", "rbrace": "}",
            "{": "{", "}": "}", "%": "%", "$": "$", "&": "&", "#": "#", "_": "_",
            ",": " ", ";": " ", ":": " ", "!": "", "quad": "  ", "qquad": "    ", " ": " ",
            "left": "", "right": "", "big": "", "Big": "", "bigg": "", "Bigg": "", "displaystyle": "",
            "textstyle": "", "limits": "", "nolimits": ""}
# commands whose argument is shown upright as it is (text inside math)
TEXTO_RETO = {"text", "mathrm", "textrm", "operatorname", "mbox", "textnormal", "mathsf", "textsf", "mathtt"}
FUNCOES = {"sin", "cos", "tan", "log", "ln", "exp", "lim", "max", "min", "sup", "inf", "det", "arg", "deg",
           "sinh", "cosh", "tanh", "cot", "sec", "csc", "dim", "ker", "gcd", "Pr"}


def _grupo(s: str, i: int) -> tuple[str, int]:
    """Argument at position i: {...} (balanced) or a single character/command."""
    while i < len(s) and s[i] == " ":
        i += 1
    if i >= len(s):
        return "", i
    if s[i] == "{":
        prof, j = 0, i
        while j < len(s):
            if s[j] == "\\":
                j += 2
                continue
            if s[j] == "{":
                prof += 1
            elif s[j] == "}":
                prof -= 1
                if prof == 0:
                    return s[i + 1:j], j + 1
            j += 1
        return s[i + 1:], len(s)
    if s[i] == "\\":
        j = i + 1
        while j < len(s) and s[j].isalpha():
            j += 1
        return s[i:max(j, i + 2)], max(j, i + 2)
    return s[i], i + 1


def pedacos(mat: str, pos: str | None = None, reto: bool = False) -> list[tuple[str, str | None, bool]]:
    """Math code -> [(text, pos "sup"/"sub"/None, italic)]."""
    saida: list[tuple[str, str | None, bool]] = []

    def por(t: str, italico: bool = False, p: str | None = pos) -> None:
        if t:
            saida.append((t, p, italico))

    i, n = 0, len(mat)
    while i < n:
        c = mat[i]
        if c == "\\":
            j = i + 1
            while j < n and mat[j].isalpha():
                j += 1
            if j == i + 1:                      # \, \; \{ ...
                j = min(n, i + 2)
            nome = mat[i + 1:j]
            i = j
            if nome in TEXTO_RETO:
                arg, i = _grupo(mat, i)
                saida.extend(pedacos(arg, pos, reto=True) if nome != "text" else [(arg, pos, False)])
            elif nome in FUNCOES:
                por(nome)
            elif nome in ("frac", "dfrac", "tfrac"):
                a, i = _grupo(mat, i)
                b, i = _grupo(mat, i)
                saida.extend(pedacos(a, pos, reto))
                por("/")
                saida.extend(pedacos(b, pos, reto))
            elif nome in ("mathbf", "boldsymbol", "mathit", "mathcal", "mathbb", "vec", "hat", "bar", "tilde",
                          "overline", "underline", "dot", "ddot", "widehat", "widetilde"):
                arg, i = _grupo(mat, i)
                saida.extend(pedacos(arg, pos, reto))
            elif nome == "sqrt":
                arg, i = _grupo(mat, i)
                por("√")
                saida.extend(pedacos(arg, pos, reto))
            elif nome in SIMBOLOS:
                por(SIMBOLOS[nome])
            else:                               # unknown: shows the name (better than nothing)
                por(nome, not reto)
        elif c in "_^":
            arg, i = _grupo(mat, i + 1)
            saida.extend(pedacos(arg, "sub" if c == "_" else "sup", reto))
        elif c in "{}":
            i += 1
        elif c == " ":
            i += 1                              # spaces do not count in math
        elif c == "-":
            por("−")
            i += 1
        elif c == "'":
            por("′")
            i += 1
        else:
            por(c, c.isalpha() and not reto)
            i += 1
    return saida


def paragrafos(pars: list[dict]) -> list[dict]:
    """Copy of the paragraphs with each $...$ replaced by its approximate look (runs with pos/italic)."""
    saida = []
    for p in pars:
        if not any("$" in r["t"] for r in p["runs"]):
            saida.append(p)
            continue
        chars = [(c, k) for k, r in enumerate(p["runs"]) for c in r["t"]]
        runs: list[dict] = []
        for tok in T._tokens(chars):
            if tok[0] == "txt":
                for c, k in tok[1]:
                    runs.append({**p["runs"][k], "t": c})
            else:
                _, conteudo, k, _destaque = tok
                base = {kk: v for kk, v in p["runs"][k].items() if kk not in ("t", "pos")}
                for texto, pos, italico in pedacos(conteudo, p["runs"][k].get("pos")):
                    r = {**base, "t": texto}
                    if pos:
                        r["pos"] = pos
                    if italico:
                        r["i"] = True
                    runs.append(r)
        saida.append({**p, "runs": runs})
    return T.normalizar(saida)
