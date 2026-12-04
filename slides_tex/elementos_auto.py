"""Automatic elements of a slide: what the program draws by itself, without being an editable object.

Today: the slide number and the captions of tables and figures. Each one becomes a "fake" text box
(`Objeto` of kind "texto" with its own id), so the screen, thumbnails, presentation and PDF
reuse the same LaTeX rendering service.
"""

from __future__ import annotations

from . import texto_rico as T
from .modelo import Apresentacao, Objeto, Slide
from .idioma import N_

POSICOES = {"dir_baixo": N_("Embaixo, à direita"), "centro_baixo": N_("Embaixo, no centro"), "esq_baixo": N_("Embaixo, à esquerda"),
            "dir_cima": N_("Em cima, à direita"), "centro_cima": N_("Em cima, no centro"), "esq_cima": N_("Em cima, à esquerda")}
FORMATOS = {"n": "3", "n_total": "3 / 12"}
NUMERACAO_PADRAO = {"ativa": False, "posicao": "dir_baixo", "inicio": 1, "pular_capa": False,
                    "tamanho": 16.0, "formato": "n"}
# Look of the number: color and font ("" = the theme's), bold and distance from the edge (pt).
NUMERACAO_EXTRA = {"cor": "", "fonte": "", "negrito": False, "margem_x": 28.0, "margem_y": 20.0}
LEGENDA_PADRAO = {"ativa": False, "texto": "", "posicao": "abaixo", "numerar": True,
                  "tamanho": 0.0, "cor": "", "negrito": False}      # size 0 / color "" = automatic (from the theme)
ROTULOS = {"imagem": "Figura", "tabela": "Tabela"}          # (in Portuguese; the keys say which objects have captions)
IDIOMAS = {"pt": N_("Português (Figura, Tabela)"), "en": N_("English (Figure, Table)")}
ROTULOS_POR_IDIOMA = {"pt": ROTULOS, "en": {"imagem": "Figure", "tabela": "Table"}}


def nome_do_rotulo(tipo: str, idioma: str = "pt") -> str:
    """"Figura"/"Tabela" (or "Figure"/"Table") for the kind of object."""
    return ROTULOS_POR_IDIOMA.get(idioma, ROTULOS)[tipo]
POSICOES_LEGENDA = {"abaixo": N_("Abaixo"), "acima": N_("Acima")}
FRACAO_TAMANHO_LEGENDA = 0.6          # caption size relative to the theme text
DISTANCIA_LEGENDA = 6.0
MARGEM_X = 28.0
MARGEM_Y = 20.0
LARGURA_NUMERO = 160.0


def config_numeracao(apres: Apresentacao) -> dict:
    return {**NUMERACAO_PADRAO, **NUMERACAO_EXTRA, **(getattr(apres, "numeracao", None) or {})}


def numero_de(apres: Apresentacao, slide: Slide) -> int | None:
    """Number shown on the slide (None if numbering is off or the slide has no number)."""
    cfg = config_numeracao(apres)
    if not cfg["ativa"] or slide not in apres.slides or slide.oculto:
        return None
    i = [s for s in apres.slides if not s.oculto].index(slide)      # hidden slides do not count
    if cfg["pular_capa"] and i == 0:
        return None
    est = apres.estilo_de(slide)
    if est is not None and not est.numerar:
        return None
    return int(cfg["inicio"]) + i


def objeto_numero(apres: Apresentacao, slide: Slide) -> Objeto | None:
    n = numero_de(apres, slide)
    if n is None:
        return None
    cfg = config_numeracao(apres)
    ultimo = int(cfg["inicio"]) + len([s for s in apres.slides if not s.oculto]) - 1      # (hidden slides do not count)
    texto = str(n) if cfg["formato"] == "n" else f"{n} / {ultimo}"
    tam = float(cfg["tamanho"])
    lado, vertical = cfg["posicao"].split("_")
    props = T.props_texto_padrao(texto)
    props.update(fonte=cfg["fonte"] or apres.tema.fonte, cor=cfg["cor"] or apres.tema.cor_texto, tamanho=tam,
                 ajuste="caixa", alin={"esq": "e", "centro": "c", "dir": "d"}[lado])
    if cfg["negrito"]:
        T.aplicar_formato_global(props, b=True)
    altura = tam * T.ENTRELINHA
    mx, my = float(cfg["margem_x"]), float(cfg["margem_y"])
    x = {"esq": mx, "centro": (apres.largura - LARGURA_NUMERO) / 2,
         "dir": apres.largura - mx - LARGURA_NUMERO}[lado]
    y = my if vertical == "cima" else apres.altura - my - altura
    return Objeto("texto", x, y, LARGURA_NUMERO, altura, 0.0, props, id=f"num:{slide.id}")


def legenda_de(o: Objeto) -> dict | None:
    """Caption settings of the object (only images and tables), or None if it has none."""
    if o.tipo not in ROTULOS:
        return None
    cfg = {**LEGENDA_PADRAO, **(o.props.get("legenda") or {})}
    return cfg if cfg["ativa"] else None


def numeros_de_legenda(apres: Apresentacao) -> dict[str, int]:
    """Number of each numbered caption (per kind, in slide and layer order): {object id: n}."""
    cont: dict[str, int] = {}
    saida: dict[str, int] = {}
    for s in apres.slides:
        if s.oculto:                                    # hidden slides do not count
            continue
        for o in s.objetos:
            cfg = legenda_de(o)
            if cfg and cfg["numerar"]:
                cont[o.tipo] = cont.get(o.tipo, 0) + 1
                saida[o.id] = cont[o.tipo]
    return saida


def texto_da_legenda(o: Objeto, numero: int | None, idioma: str = "pt") -> list[dict]:
    cfg = legenda_de(o)
    pars = T.paragrafos_de_texto(cfg["texto"])
    if cfg["numerar"] and numero is not None:
        rotulo = f"{nome_do_rotulo(o.tipo, idioma)} {numero}" + (": " if cfg["texto"].strip() else "")
        pars[0]["runs"] = [{"t": rotulo, "b": True}] + pars[0]["runs"]
    return pars


def rotulo_da_legenda(o: Objeto, numero: int | None, idioma: str = "pt") -> str:
    """Text of the automatic label ("Figura 1: " / "Figure 1: "), or "" if the caption is not numbered."""
    cfg = legenda_de(o)
    if not cfg or not cfg["numerar"] or numero is None:
        return ""
    return f"{nome_do_rotulo(o.tipo, idioma)} {numero}" + (": " if cfg["texto"].strip() else "")


def _altura_texto(obj: Objeto) -> float:
    from . import editor_texto, servico_texto
    info = servico_texto.instancia().exato(obj)
    return info.h if info is not None else editor_texto.altura_previa(obj.props, obj.w)


def objeto_legenda(apres: Apresentacao, o: Objeto, numero: int | None) -> Objeto | None:
    cfg = legenda_de(o)
    if cfg is None:
        return None
    pars = texto_da_legenda(o, numero, apres.tema.idioma)
    if T.esta_vazio(pars):
        return None
    props = T.props_texto_padrao("")
    props.update(fonte=apres.tema.fonte, cor=cfg["cor"] or apres.tema.cor_texto, alin="c", ajuste="caixa",
                 tamanho=float(cfg["tamanho"]) or round(apres.tema.tamanho * FRACAO_TAMANHO_LEGENDA, 1),
                 paragrafos=pars)
    if cfg["negrito"]:
        for par in props["paragrafos"]:
            for run in par["runs"]:
                run["b"] = True
    leg = Objeto("texto", o.x, o.y + o.h + DISTANCIA_LEGENDA, max(40.0, o.w), 10.0, 0.0, props, id=f"leg:{o.id}")
    leg.h = _altura_texto(leg)
    if cfg["posicao"] == "acima":
        leg.y = o.y - DISTANCIA_LEGENDA - leg.h
    return leg


def objetos_automaticos(apres: Apresentacao, slide: Slide) -> list[Objeto]:
    """Text boxes drawn automatically on this slide (number, captions...)."""
    saida: list[Objeto] = []
    num = objeto_numero(apres, slide)
    if num is not None:
        saida.append(num)
    if any(legenda_de(o) for o in slide.objetos):
        numeros = numeros_de_legenda(apres)
        for o in slide.objetos:
            leg = objeto_legenda(apres, o, numeros.get(o.id))
            if leg is not None:
                saida.append(leg)
    return saida
