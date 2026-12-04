"""Slide layouts: title slide, title and content, section title...

Applying a layout creates (or repositions/reformats) the title, subtitle and body boxes of the slide, with
the theme font and colors. The boxes are plain (they can be edited, moved and deleted); they only get the mark
`props["papel"]` ("titulo", "subtitulo" or "corpo") so the program recognizes them when switching layout or
template. Empty boxes stay as "placeholders" (dotted outline only while editing; not in the PDF).
"""

from __future__ import annotations

from . import temas
from . import texto_rico as T
from .modelo import Apresentacao, Estilo, Objeto, Slide
from .idioma import N_
from .idioma import tr

LAYOUTS = {"capa": N_("Capa (título e subtítulo)"), "titulo_conteudo": N_("Título e conteúdo"),
           "secao": N_("Título da seção"), "titulo": N_("Só o título"), "branco": N_("Em branco")}
PAPEIS = ("titulo", "subtitulo", "corpo")
# names of layouts and blocks of the PowerTeX template (`modelos_prontos/PowerTeX.slxt`): kept in Portuguese in the
# file and translated where they are shown (menus) or used (block title)
NOMES_DO_MODELO = (N_("Capa"), N_("Encerramento"), N_("Definição"), N_("Teorema"), N_("Lema"), N_("Corolário"),
                   N_("Proposição"))


def todos(apres: Apresentacao) -> dict[str, str]:
    """Layouts offered: the presentation template's (if it defines any) or the program's common layouts."""
    if apres.estilos:
        return {k: e.nome for k, e in apres.estilos.items()}
    return dict(LAYOUTS)


def caixas(apres: Apresentacao, nome: str) -> list[dict]:
    """Description of the layout's boxes: role, position/size, alignment, text size, bold...
    Layouts of a template (`apres.estilos`) bring their own list, in pt, with the fields: papel, x, y, w, h, tam, alin,
    negrito, cor ("" = the theme's), lista, recuo/suspenso (pt, of the lists), reduzir, fonte (optional)."""
    if nome in apres.estilos:
        return [dict(c) for c in apres.estilos[nome].caixas]
    W, H = apres.largura, apres.altura
    t = apres.tema.tamanho
    if nome == "capa":
        return [dict(papel="titulo", x=80, y=H * 0.28, w=W - 160, h=120, tam=t * 1.9, alin="c", negrito=True),
                dict(papel="subtitulo", x=80, y=H * 0.28 + 150, w=W - 160, h=80, tam=t * 0.95, alin="c", negrito=False, cinza=True)]
    if nome == "titulo_conteudo":
        return [dict(papel="titulo", x=60, y=34, w=W - 120, h=70, tam=t * 1.4, alin="e", negrito=True),
                dict(papel="corpo", x=60, y=130, w=W - 120, h=H - 130 - 50, tam=t, alin="e", negrito=False, lista=True, reduzir=True)]
    if nome == "secao":
        return [dict(papel="titulo", x=80, y=H * 0.36, w=W - 160, h=100, tam=t * 2.2, alin="e", negrito=True),
                dict(papel="subtitulo", x=80, y=H * 0.36 + 120, w=W - 160, h=70, tam=t * 0.95, alin="e", negrito=False, cinza=True)]
    if nome == "titulo":
        return [dict(papel="titulo", x=60, y=34, w=W - 120, h=70, tam=t * 1.4, alin="e", negrito=True)]
    return []


def _cinza(cor_texto: str) -> str:
    """A softer tone than the text color (mixes 55% with the middle background)."""
    c = cor_texto.lstrip("#")
    r, g, b = (int(c[i:i + 2], 16) for i in (0, 2, 4))
    return "#%02x%02x%02x" % tuple(int(v * 0.55 + 128 * 0.45) for v in (r, g, b))


def _formatar(o: Objeto, c: dict, apres: Apresentacao) -> None:
    """Puts the layout's format on the box (position, text size, alignment...), keeping the text."""
    tema = apres.tema
    o.x, o.y, o.w = float(c["x"]), float(c["y"]), float(c["w"])
    o.props["papel"] = c["papel"]
    o.props["fonte"], o.props["tamanho"] = c.get("fonte") or tema.fonte, round(float(c["tam"]), 1)
    o.props["cor"] = c.get("cor") or (_cinza(tema.cor_texto) if c.get("cinza") else tema.cor_texto)
    o.props["alin"] = c["alin"]
    o.props["ajuste"] = "reduzir" if c.get("reduzir") else "caixa"
    if c.get("reduzir"):
        o.h = float(c["h"])
    elif c.get("h"):
        o.h = float(c["h"])           # (initial height; with "caixa" fitting the program recomputes it from the text)
    for p in o.props["paragrafos"]:
        p["alin"] = None
        if c.get("lista"):
            p["lista"] = "marcador"
            T.aplicar_recuo_ao_paragrafo(p, recuo=c.get("recuo"), suspenso=c.get("suspenso"))
        for r in p["runs"]:
            for k in ("fonte", "cor", "tam"):
                r.pop(k, None)
    T.aplicar_formato_global(o.props, b=bool(c.get("negrito")))
    temas.aplicar_marcador(o.props, tema)
    if c.get("negrito"):
        o.props["fmt_vazio"] = {"b": True}         # the text the user types in the placeholder already comes out in bold
    else:
        o.props.pop("fmt_vazio", None)


def aplicar(doc, slide: Slide, nome: str) -> None:
    """Applies the layout to the slide (one undo step). Reuses the boxes already marked with the role."""
    apres = doc.apres
    descricao = caixas(apres, nome)
    existentes = {o.props["papel"]: o for o in slide.objetos if o.tipo == "texto" and o.props.get("papel")}
    papeis = {c["papel"] for c in descricao}
    doc.undo_stack.beginMacro(tr("Estilo de slide: {v1}", v1=todos(apres).get(nome, nome)))
    try:
        mudados, antes = [], []
        for c in descricao:
            o = existentes.get(c["papel"])
            if o is not None:
                antes.append(o.estado())
                _formatar(o, c, apres)
                mudados.append(o)
        if mudados:
            doc.alterar_objetos(slide, mudados, antes, [o.estado() for o in mudados], tr("Estilo de slide"))
        novos = []
        for c in descricao:
            if c["papel"] in existentes:
                continue
            o = Objeto.novo("texto", c["x"], c["y"], c["w"], c["h"], tema=apres.tema)
            o.props["paragrafos"] = T.paragrafos_de_texto("")
            _formatar(o, c, apres)
            novos.append(o)
        if novos:
            doc.adicionar_objetos(slide, novos, tr("Estilo de slide"))
        sobra = [o for p, o in existentes.items() if p not in papeis and T.esta_vazio(o.props["paragrafos"])]
        if sobra:                                            # empty placeholder that the new layout does not use
            doc.remover_objetos(slide, sobra)
        doc.definir_layout(slide, nome)
    finally:
        doc.undo_stack.endMacro()


def caixa_do_objeto(o: Objeto, base: dict, apres: Apresentacao) -> dict:
    """Description of the layout box (`caixas`) from how box `o` is now on the slide (position, size, format)."""
    c = dict(base)
    c.update(x=round(o.x, 1), y=round(o.y, 1), w=round(o.w, 1))
    if c.get("reduzir") or o.props.get("ajuste") != "caixa":
        c["h"] = round(o.h, 1)
    c["tam"] = round(float(o.props.get("tamanho") or c["tam"]), 1)
    c["alin"] = o.props.get("alin") or c["alin"]
    cor = o.props.get("cor") or ""
    c["cor"] = "" if cor.lower() == apres.tema.cor_texto.lower() else cor
    c["negrito"] = bool(o.props.get("fmt_vazio", {}).get("b")) if T.esta_vazio(o.props["paragrafos"]) else T.todos_com(o.props, "b")
    if o.props.get("fonte") and o.props["fonte"] != apres.tema.fonte:
        c["fonte"] = o.props["fonte"]
    else:
        c.pop("fonte", None)
    return c


def atualizar_estilo(doc, slide: Slide) -> int:
    """Saves in the slide's (template) layout the position and format of the boxes the slide has today. One undo step.
    Returns how many layout boxes were updated (0 if the slide has no template layout)."""
    apres = doc.apres
    est = apres.estilos.get(slide.layout) if slide.layout else None
    if est is None:
        return 0
    por_papel = {o.props["papel"]: o for o in slide.objetos if o.tipo == "texto" and o.props.get("papel")}
    novas, n = [], 0
    for c in est.caixas:
        o = por_papel.get(c["papel"])
        if o is None:
            novas.append(dict(c))
        else:
            novas.append(caixa_do_objeto(o, c, apres))
            n += 1
    if n:
        estilos = dict(apres.estilos)
        estilos[slide.layout] = Estilo(est.nome, est.mestre, est.fundo, est.numerar, novas)
        doc.mudar_aparencia(tr("Atualizar o estilo com as caixas do slide"), estilos=estilos)
    return n
