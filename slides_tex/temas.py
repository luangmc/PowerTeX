"""Presentation theme: default colors and font, and ready-made themes (no Qt).

The theme defines the slide background and the DEFAULT values of new objects (font,
text color, colors of shapes and lines). Objects that already exist keep their
own values; the theme dialog offers "update the existing text".
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field, fields

from . import texto_rico as T
from .idioma import N_


@dataclass
class Tema:
    fundo: str = "#ffffff"                 # background color of the slides
    fonte: str = T.FONTE_PADRAO            # font of new text
    cor_texto: str = "#000000"
    tamanho: float = T.TAMANHO_PADRAO      # size of new text
    forma_preenchimento: str = "#cfe2ff"   # fill of new shapes
    forma_contorno: str = "#1c4e9c"        # outline of new shapes
    cor_linha: str = "#202124"             # color of new lines and arrows
    cor_marcador: str = ""                 # color of the list bullets/numbers ("" = the text's)
    marcador: str = ""                     # bullet shape: "" = dot, "triangulo" = ▶
    blocos: dict = field(default_factory=dict)   # ready-made blocks of the template (key -> definition); empty = the defaults
    idioma: str = "pt"                     # language of the automatic caption labels: "pt" (Figura, Tabela) or "en" (Figure, Table)

    def para_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def de_dict(cls, d: dict | None) -> "Tema":
        validos = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in validos})


# Temas prontos (nome -> Tema)
PREDEFINIDOS: dict[str, Tema] = {
    N_("Branco clássico"): Tema(),
    N_("Escuro"): Tema(fundo="#1e1f22", fonte="Segoe UI", cor_texto="#f1f3f4", tamanho=28.0,
                   forma_preenchimento="#3b4252", forma_contorno="#8ab4f8", cor_linha="#e8eaed"),
    N_("Acadêmico (azul)"): Tema(fundo="#ffffff", fonte="Georgia", cor_texto="#1a237e", tamanho=28.0,
                             forma_preenchimento="#e8eaf6", forma_contorno="#283593", cor_linha="#283593"),
    N_("Papel creme"): Tema(fundo="#fbf5e6", fonte="Palatino Linotype", cor_texto="#3e2723", tamanho=28.0,
                        forma_preenchimento="#f0e0c0", forma_contorno="#8d6e63", cor_linha="#5d4037"),
    N_("LaTeX (Latin Modern)"): Tema(fundo="#ffffff", fonte="Latin Modern Roman", cor_texto="#000000",
                                 tamanho=28.0, forma_preenchimento="#eeeeee", forma_contorno="#333333",
                                 cor_linha="#000000"),
}


def blocos_de(tema: Tema) -> dict[str, dict]:
    """Ready-made blocks offered (Block button): the template's or, without a template, "Block", "Alert" and "Example"
    in the theme colors. Each definition: nome, cor_titulo, cor_corpo; optional cor_texto_titulo, cor_texto,
    italico (body in italics) and titulo (initial text of the title)."""
    if tema.blocos:
        return {k: dict(v) for k, v in tema.blocos.items()}
    return {"padrao": {"nome": N_("Bloco"), "cor_titulo": tema.forma_contorno, "cor_corpo": tema.forma_preenchimento},
            "alerta": {"nome": N_("Bloco de alerta"), "cor_titulo": "#c5221f", "cor_corpo": "#fce8e6"},
            "exemplo": {"nome": N_("Bloco de exemplo"), "cor_titulo": "#e8710a", "cor_corpo": "#fef0e0"}}


def aplicar_ao_novo(tipo: str, props: dict, tema: Tema) -> None:
    """Fills `props` (of a new object) with the theme defaults."""
    if tipo == "texto":
        props.update(fonte=tema.fonte, tamanho=tema.tamanho, cor=tema.cor_texto)
        aplicar_marcador(props, tema)
    elif tipo == "forma":
        props.update(preenchimento=tema.forma_preenchimento, contorno=tema.forma_contorno,
                     fonte=tema.fonte, cor=tema.cor_texto)
        aplicar_marcador(props, tema)
    elif tipo == "caminho":
        props.update(preenchimento=tema.forma_preenchimento, contorno=tema.forma_contorno)


def aplicar_marcador(props: dict, tema: Tema) -> None:
    """Copies the theme's list bullet color/shape to the box (only writes if the theme defines something)."""
    for chave, valor in (("cor_marcador", tema.cor_marcador), ("marcador", tema.marcador)):
        if valor:
            props[chave] = valor
        else:
            props.pop(chave, None)


def aplicar_ao_texto_existente(props: dict, tema: Tema) -> None:
    """Replaces the font and color of an existing text with the theme's, removing per-piece exceptions."""
    props["fonte"], props["cor"] = tema.fonte, tema.cor_texto
    aplicar_marcador(props, tema)
    for p in props.get("paragrafos", []):
        for r in p["runs"]:
            r.pop("fonte", None)
            r.pop("cor", None)
