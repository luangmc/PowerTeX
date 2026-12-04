"""Data model of the presentation (independent of the interface).

Units: points (pt). The default slide is 960 x 540 pt (16:9), the same size
as common slide programs, so font sizes like 28 pt have the same visual "weight".
Position (x, y) = top-left corner of the object *without rotation*; rotation is
done around the center.
"""

from __future__ import annotations

import copy
import uuid
from dataclasses import dataclass, field

from . import animacoes, temas, texto_rico
from .idioma import N_, tr

LARGURA_PADRAO = 960.0
ALTURA_PADRAO = 540.0


def novo_id() -> str:
    return uuid.uuid4().hex[:10]


TIPOS = ("texto", "imagem", "forma", "caminho")

# Geometries of a "forma" (closed object with box x,y,w,h).
FORMAS_FECHADAS = ("retangulo", "retarredondado", "elipse", "losango", "triangulo")
# more shapes, by group of the "Shape" menu (geometry in geometria.py)
GRUPOS_FORMAS = (
    (N_("Mais formas básicas"), ("pentagono", "hexagono", "octogono", "paralelogramo", "trapezio", "cruz",
                                 "coracao", "nuvem", "raio")),
    (N_("Setas"), ("seta_direita", "seta_esquerda", "seta_cima", "seta_baixo", "seta_dupla_h", "divisa",
                   "seta_pentagono")),
    (N_("Estrelas e balão"), ("estrela4", "estrela5", "estrela6", "balao")),
)
FORMAS_EXTRAS = tuple(f for _g, fs in GRUPOS_FORMAS for f in fs)
FORMAS_ABERTAS = ("chave_esq", "chave_dir", "chaves", "colchete_esq", "colchete_dir", "colchetes",
                  "parentese_esq", "parentese_dir", "parenteses")   # outline only (see geometria)
FORMAS = FORMAS_FECHADAS + FORMAS_EXTRAS + FORMAS_ABERTAS
NOME_FORMA = {"retangulo": N_("Retângulo"), "retarredondado": N_("Retângulo arredondado"),
              "elipse": N_("Elipse"), "losango": N_("Losango"), "triangulo": N_("Triângulo"),
              "chave_esq": N_("Chave esquerda"), "chave_dir": N_("Chave direita"),
              "chaves": N_("Par de chaves"), "colchete_esq": N_("Colchete esquerdo"),
              "colchete_dir": N_("Colchete direito"), "colchetes": N_("Par de colchetes"),
              "parentese_esq": N_("Parêntese esquerdo"), "parentese_dir": N_("Parêntese direito"),
              "parenteses": N_("Par de parênteses"),
              "pentagono": N_("Pentágono"), "hexagono": N_("Hexágono"), "octogono": N_("Octógono"),
              "paralelogramo": N_("Paralelogramo"), "trapezio": N_("Trapézio"), "cruz": N_("Cruz"),
              "coracao": N_("Coração"), "nuvem": N_("Nuvem"), "raio": N_("Raio"),
              "seta_direita": N_("Seta para a direita"), "seta_esquerda": N_("Seta para a esquerda"),
              "seta_cima": N_("Seta para cima"), "seta_baixo": N_("Seta para baixo"),
              "seta_dupla_h": N_("Seta dupla (esquerda e direita)"), "divisa": N_("Divisa (chevron)"),
              "seta_pentagono": N_("Seta pentágono"), "estrela4": N_("Estrela de 4 pontas"),
              "estrela5": N_("Estrela de 5 pontas"), "estrela6": N_("Estrela de 6 pontas"),
              "balao": N_("Balão de fala")}

ESTILOS_LINHA = ("continuo", "tracejado", "pontilhado")
PONTAS = ("nenhuma", "triangulo", "aberta", "circulo")   # arrow heads of a path
MARGEM_TEXTO_FORMA = 10.0   # gap between the edge of the shape and the text inside it


def _estilo_forma() -> dict:
    return {"preenchimento": "#cfe2ff",   # "" = no fill
            "contorno": "#1c4e9c", "espessura": 2.0, "tracejado": "continuo"}


def _texto_da_forma() -> dict:
    """Text inside the shape: same model as the text boxes, centered."""
    t = texto_rico.props_texto_padrao("")
    t["alin"] = "c"
    t["tamanho"] = 24.0
    return t


# Default properties and initial size of each kind of object.
PADROES: dict[str, dict] = {
    "texto": texto_rico.props_texto_padrao(""),   # format described in texto_rico.py
    # image: link to the original file (like \includegraphics), never a copy.
    # "arquivo" is the path; "pagina" only applies to PDF (starts at 1).
    "imagem": {"arquivo": "", "pagina": 1},
    "forma": {"forma": "retangulo", "raio": 18.0, **_estilo_forma(), **_texto_da_forma()},
    # path: line, arrow, polygon or curve. "pontos" are fractions [0..1] of the box
    # (so moving/resizing the box carries the points along).
    "caminho": {"pontos": [[0.0, 0.0], [1.0, 1.0]], "fechado": False, "curva": False,
                "seta_ini": "nenhuma", "seta_fim": "nenhuma", **_estilo_forma()},
    "tabela": {},                                  # built in tabela.props_tabela (see Objeto.novo)
}
TAMANHO_PADRAO: dict[str, tuple[float, float]] = {
    "texto": (360.0, 80.0),
    "imagem": (320.0, 200.0),
    "forma": (240.0, 140.0),
    "caminho": (200.0, 120.0),
    "tabela": (480.0, 96.0),
}
NOME_TIPO = {"texto": N_("Caixa de texto"), "imagem": N_("Imagem"), "forma": N_("Forma"), "caminho": N_("Linha"), "tabela": N_("Tabela")}
TEM_ESTILO = ("forma", "caminho", "tabela")     # objects with fill/outline


def nome_do_objeto(o: "Objeto") -> str:
    """Name of the kind of object, in the interface language (ex.: "Retângulo", "Seta", "Caixa de texto")."""
    if o.tipo == "forma":
        return tr(NOME_FORMA.get(o.props.get("forma"), N_("Forma")))
    if o.tipo == "caminho":
        p = o.props
        if p.get("fechado"):
            return tr(N_("Polígono") if not p.get("curva") else N_("Curva fechada"))
        if len(p["pontos"]) == 2 and not p.get("curva"):
            return tr(N_("Seta") if "nenhuma" != p.get("seta_fim") or "nenhuma" != p.get("seta_ini") else N_("Linha"))
        return tr(N_("Curva") if p.get("curva") else N_("Polilinha"))
    return tr(NOME_TIPO.get(o.tipo, o.tipo))


def tem_texto(o: "Objeto") -> bool:
    """Objects that keep formatted text (text box and shapes)."""
    return o.tipo in ("texto", "forma")


def espessura_do_contorno(pr: dict) -> float:
    """Effective outline thickness: 0 when "no outline" is checked (the chosen color and thickness
    are kept for when the outline comes back)."""
    return 0.0 if pr.get("sem_contorno") else float(pr.get("espessura", 0))


SOMBRA_PADRAO = {"sombra_cor": "#000000", "sombra_dist": 6.0, "sombra_transp": 60}   # (props of a shadow)


def sombra_de(o: "Objeto") -> dict | None:
    """Shadow of a shape/image (`props["sombra"]`): {"cor", "dist", "opacidade"} or None. It always falls to the bottom
    right of the page, at `dist` pt in each direction."""
    pr = o.props
    if not pr.get("sombra") or o.tipo not in ("forma", "imagem"):
        return None
    transp = float(pr.get("sombra_transp", SOMBRA_PADRAO["sombra_transp"]))
    return {"cor": pr.get("sombra_cor") or SOMBRA_PADRAO["sombra_cor"],
            "dist": float(pr.get("sombra_dist", SOMBRA_PADRAO["sombra_dist"])),
            "opacidade": max(0.0, min(1.0, 1.0 - transp / 100.0))}


def deslocamento_sombra_local(o: "Objeto", dist: float) -> tuple[float, float]:
    """Offset (dist, dist) of the page in the object's own (rotated) coordinates."""
    import math
    a = math.radians(o.rotacao)
    return dist * math.cos(a) + dist * math.sin(a), -dist * math.sin(a) + dist * math.cos(a)


def degrade_de(o: "Objeto") -> tuple[str, str, str] | None:
    """Gradient fill of a shape: (color 1 = the fill, color 2, direction "v" top->bottom | "h" left->right) or None."""
    pr = o.props
    if o.tipo != "forma" or not pr.get("preenchimento") or not pr.get("degrade"):
        return None
    return pr["preenchimento"], pr["degrade"], "h" if pr.get("degrade_dir") == "h" else "v"


def mascara_de(o: "Objeto") -> "Objeto | None":
    """Image cut in the outline of a shape (`props["mascara"]` = name of the shape): a shape object with the
    image frame, used to get the outline (the same geometry on screen and in the PDF). None = rectangle."""
    m = o.props.get("mascara") if o.tipo == "imagem" else None
    if not m or m == "retangulo" or m not in FORMAS_FECHADAS + FORMAS_EXTRAS:
        return None
    return Objeto("forma", o.x, o.y, o.w, o.h, o.rotacao, {"forma": m, "raio": min(o.w, o.h) * 0.15})


def travado(o: "Objeto") -> bool:
    """Locked object (`props["travado"]`): does not move, resize or rotate (it can still be edited and deleted)."""
    return bool(o.props.get("travado"))


def opacidade_de(o: "Objeto") -> float:
    """0..1 from `props["transparencia"]` (0 = opaque, 100 = invisible)."""
    try:
        t = float(o.props.get("transparencia") or 0.0)
    except (TypeError, ValueError):
        t = 0.0
    return max(0.0, min(1.0, 1.0 - t / 100.0))


AJUSTES = ("reduzir", "caixa", "nenhum")      # fitting the text to the box
NOME_AJUSTE = {"reduzir": N_("Reduzir o texto para caber"), "caixa": N_("Ajustar a caixa ao texto"),
               "nenhum": N_("Não ajustar")}
K_MIN = 0.2                                    # smallest scale the text can be reduced to


def ajuste_de(o: "Objeto") -> str:
    """"reduzir" (text shrinks until it fits), "caixa" (the box height follows the text) or "nenhum".
    Default: text box = "caixa"; shape = "reduzir"."""
    a = o.props.get("ajuste")
    if a in AJUSTES:
        return a
    return "reduzir" if o.tipo == "forma" else "caixa"


def altura_automatica(o: "Objeto") -> bool:
    """True if the object height is defined by the text (the user does not control it)."""
    return tem_texto(o) and ajuste_de(o) == "caixa"      # (the table has its own height: see tabela.py)


def altura_do_texto(o: "Objeto") -> float:
    """Height the object's text must fit in (shape: without the margins)."""
    return max(8.0, o.h - 2 * MARGEM_TEXTO_FORMA) if o.tipo == "forma" else o.h


RECORTE_MIN = 0.02      # what is left of the image after cropping is never smaller than 2% (in each direction)


def recorte_de(o: "Objeto") -> tuple[float, float, float, float]:
    """Image crop: fraction of the image left out on the left, top, right and bottom (0 = no crop)."""
    r = o.props.get("recorte") if o.tipo == "imagem" else None
    if not r or len(r) != 4:
        return 0.0, 0.0, 0.0, 0.0
    e, t, d, b = (max(0.0, min(1.0, float(v))) for v in r)
    if e + d > 1 - RECORTE_MIN:
        e = d = min(e, d, (1 - RECORTE_MIN) / 2)
    if t + b > 1 - RECORTE_MIN:
        t = b = min(t, b, (1 - RECORTE_MIN) / 2)
    return e, t, d, b


def retangulo_completo(o: "Objeto") -> tuple[float, float, float, float]:
    """(x, y, width, height) of the WHOLE image in object coordinates: the part left after cropping is at (0, 0, w, h)."""
    e, t, d, b = recorte_de(o)
    fw, fh = o.w / (1 - e - d), o.h / (1 - t - b)
    return -e * fw, -t * fh, fw, fh


VALIN = ("t", "m", "b")
NOME_VALIN = {"t": N_("Alinhar em cima"), "m": N_("Alinhar no meio"), "b": N_("Alinhar embaixo")}


def valin_de(o: "Objeto") -> str:
    """Vertical alignment of the text in the box: "t" (top), "m" (middle) or "b" (bottom).
    Default: middle in shapes, top in text boxes and table cells."""
    v = o.props.get("valin")
    if v in VALIN:
        return v
    return "m" if o.tipo == "forma" else "t"


def deslocamento_valin(valin: str, altura_area: float, altura_texto: float) -> float:
    """How much the text moves down inside an area of `altura_area` according to the alignment (never negative:
    text taller than the area stays at the top)."""
    folga = max(0.0, altura_area - altura_texto)
    return 0.0 if valin == "t" else folga / 2 if valin == "m" else folga


def y_do_texto(o: "Objeto", altura_texto: float) -> float:
    """y (from the top of the object) where the text starts. Shapes have `MARGEM_TEXTO_FORMA` at the top and bottom."""
    margem = MARGEM_TEXTO_FORMA if o.tipo == "forma" else 0.0
    return margem + deslocamento_valin(valin_de(o), o.h - 2 * margem, altura_texto)


def largura_do_texto(o: "Objeto") -> float:
    """Width at which the object's text is laid out."""
    if o.tipo == "forma":
        return max(20.0, o.w - 2 * MARGEM_TEXTO_FORMA)
    return o.w


@dataclass
class Objeto:
    tipo: str
    x: float = 0.0
    y: float = 0.0
    w: float = 100.0
    h: float = 100.0
    rotacao: float = 0.0          # degrees, clockwise
    props: dict = field(default_factory=dict)
    id: str = field(default_factory=novo_id)

    @classmethod
    def novo(cls, tipo: str, x: float, y: float, w: float | None = None,
             h: float | None = None, tema: "temas.Tema | None" = None, **props) -> "Objeto":
        """New object with the defaults of the kind (and of `tema`, if given); `props` overrides everything."""
        if tipo in FORMAS:                  # shortcut: Objeto.novo("elipse", ...)
            if tipo in FORMAS_ABERTAS:      # braces/brackets: no fill
                props = {"preenchimento": "", **props}
            props = {"forma": tipo, **props}
            tipo = "forma"
        w0, h0 = TAMANHO_PADRAO[tipo]
        base = copy.deepcopy(PADROES[tipo])
        if tipo == "tabela":
            from . import tabela
            base = tabela.props_tabela(int(props.pop("linhas", 3)), int(props.pop("colunas", 3)))
        if tema is not None:
            temas.aplicar_ao_novo(tipo, base, tema)
        base.update(props)
        return cls(tipo, x, y, w0 if w is None else w, h0 if h is None else h, 0.0, base)

    def estado(self) -> dict:
        """Copy of the editable data (used for undo/redo)."""
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h,
                "rotacao": self.rotacao, "props": copy.deepcopy(self.props)}

    def aplicar_estado(self, e: dict) -> None:
        self.x, self.y, self.w, self.h = e["x"], e["y"], e["w"], e["h"]
        self.rotacao = e["rotacao"]
        self.props = copy.deepcopy(e["props"])

    def duplicar(self, dx: float = 0.0, dy: float = 0.0) -> "Objeto":
        o = Objeto(self.tipo, self.x + dx, self.y + dy, self.w, self.h,
                   self.rotacao, copy.deepcopy(self.props))
        return o

    def para_dict(self) -> dict:
        return {"id": self.id, "tipo": self.tipo, **self.estado()}

    @classmethod
    def de_dict(cls, d: dict) -> "Objeto":
        tipo = d["tipo"]
        if tipo == "retangulo":              # old files: rectangle was a kind of its own
            tipo = "forma"
            d = {**d, "props": {"forma": "retangulo", **d["props"]}}
        o = cls(tipo, id=d.get("id") or novo_id())
        o.aplicar_estado(d)
        # fills in properties old files did not have
        for k, v in copy.deepcopy(PADROES.get(tipo, {})).items():
            o.props.setdefault(k, v)
        return o


@dataclass
class Slide:
    objetos: list[Objeto] = field(default_factory=list)
    id: str = field(default_factory=novo_id)
    fundo: str | None = None        # None = uses the theme background
    sem_mestre: bool = False        # True = does not show the master slide elements on this slide
    layout: str = ""                # slide layout applied (see layouts.py); "" = none
    animacoes: list[dict] = field(default_factory=list)   # in playing order (see animacoes.py)
    oculto: bool = False            # hidden slide: skipped in the presentation and in the PDF (it does not get a number)

    def duplicar(self) -> "Slide":
        objs = [o.duplicar() for o in self.objetos]
        mapa = {a.id: b.id for a, b in zip(self.objetos, objs)}
        return Slide(objs, fundo=self.fundo, sem_mestre=self.sem_mestre, layout=self.layout,
                     animacoes=animacoes.remapear(animacoes.validas(self), mapa), oculto=self.oculto)

    def para_dict(self) -> dict:
        d = {"id": self.id, "objetos": [o.para_dict() for o in self.objetos],
             "fundo": self.fundo, "sem_mestre": self.sem_mestre, "layout": self.layout}
        anims = animacoes.para_salvar(self)
        if anims:                                   # (files without animations stay the same)
            d["animacoes"] = anims
        if self.oculto:
            d["oculto"] = True
        return d

    @classmethod
    def de_dict(cls, d: dict) -> "Slide":
        return cls([Objeto.de_dict(o) for o in d.get("objetos", [])], d.get("id") or novo_id(),
                   d.get("fundo") or None, bool(d.get("sem_mestre", False)), d.get("layout") or "",
                   animacoes.de_lista(d.get("animacoes")), bool(d.get("oculto", False)))


@dataclass
class Estilo:
    """Slide layout defined by a template (e.g. title slide, section, closing of the LK template).

    `mestre`: None = the slide uses the presentation's master slide; a Slide = what goes behind the slides
    of this layout (instead of the master; empty = nothing). `fundo`: own color (None = the theme's).
    `numerar`: False = the slide number does not show. `caixas`: description of the text boxes the
    layout creates (see `layouts.caixas`)."""
    nome: str
    mestre: Slide | None = None
    fundo: str | None = None
    numerar: bool = True
    caixas: list[dict] = field(default_factory=list)

    def para_dict(self) -> dict:
        d = {"nome": self.nome, "fundo": self.fundo, "numerar": self.numerar, "caixas": copy.deepcopy(self.caixas)}
        d["mestre"] = self.mestre.para_dict() if self.mestre is not None else None
        return d

    @classmethod
    def de_dict(cls, chave: str, d: dict) -> "Estilo":
        m = d.get("mestre")
        mestre = Slide.de_dict({**m, "id": m.get("id") or f"estilo:{chave}"}) if isinstance(m, dict) else None
        return cls(str(d.get("nome") or chave), mestre, d.get("fundo") or None, bool(d.get("numerar", True)),
                   copy.deepcopy(list(d.get("caixas") or [])))


@dataclass
class Apresentacao:
    largura: float = LARGURA_PADRAO
    altura: float = ALTURA_PADRAO
    slides: list[Slide] = field(default_factory=lambda: [Slide()])
    tema: temas.Tema = field(default_factory=temas.Tema)
    mestre: Slide = field(default_factory=Slide)     # elements shown behind every slide
    numeracao: dict = field(default_factory=dict)    # slide numbering (see elementos_auto.NUMERACAO_PADRAO)
    estilos: dict[str, Estilo] = field(default_factory=dict)   # slide layouts of the template (key -> Estilo)

    def estilo_de(self, slide: Slide) -> Estilo | None:
        return self.estilos.get(slide.layout) if slide.layout else None

    def estilo_do_mestre(self, slide: Slide) -> tuple[str, Estilo] | None:
        """(key, layout) of which `slide` is the own master; None if it is not the master of any layout."""
        return next(((k, e) for k, e in self.estilos.items() if e.mestre is slide), None)

    def fundo_de(self, slide: Slide) -> str:
        """Background of the slide: its own, or the layout's (the layout's own color or its master's background), or the theme's.
        While editing a layout's master, the background shown is that layout's."""
        est = self.estilo_de(slide)
        if est is None:
            par = self.estilo_do_mestre(slide)
            est = par[1] if par else None
        do_estilo = (est.mestre.fundo if est is not None and est.mestre is not None else None) or (est.fundo if est else None)
        return slide.fundo or do_estilo or self.tema.fundo

    def eh_mestre(self, slide: Slide) -> bool:
        """Is it the master slide or the master of some layout (shown behind the slides)?"""
        return slide is self.mestre or any(slide is e.mestre for e in self.estilos.values())

    def mestre_de(self, slide: Slide) -> Slide | None:
        """What shows behind the slide objects: the presentation master or the layout's (None = nothing)."""
        if slide.sem_mestre or self.eh_mestre(slide):
            return None
        est = self.estilo_de(slide)
        return est.mestre if est is not None and est.mestre is not None else self.mestre

    def todos_os_slides(self) -> list[Slide]:
        """Slides of the presentation plus the master slide and the layout masters (which also have texts to render)."""
        return [*self.slides, self.mestre, *(e.mestre for e in self.estilos.values() if e.mestre is not None)]

    def para_dict(self) -> dict:
        return {"versao": 1, "largura": self.largura, "altura": self.altura,
                "tema": self.tema.para_dict(), "mestre": self.mestre.para_dict(),
                "numeracao": dict(self.numeracao),
                "estilos": {k: e.para_dict() for k, e in self.estilos.items()},
                "slides": [s.para_dict() for s in self.slides]}

    @classmethod
    def de_dict(cls, d: dict) -> "Apresentacao":
        return cls(d.get("largura", LARGURA_PADRAO), d.get("altura", ALTURA_PADRAO),
                   [Slide.de_dict(s) for s in d.get("slides", [])] or [Slide()],
                   temas.Tema.de_dict(d.get("tema")),
                   Slide.de_dict(d["mestre"]) if d.get("mestre") else Slide(),
                   dict(d.get("numeracao") or {}),
                   {k: Estilo.de_dict(k, e) for k, e in (d.get("estilos") or {}).items() if isinstance(e, dict)})
