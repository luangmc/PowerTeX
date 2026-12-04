"""Turns what `latex_importar` read (blocks, columns, figures, tables, Beamer frames) into PowerTeX objects and slides.

The `Montador` works with a `Documento` (to use the slide layouts and the undo like the rest of the program):
`inserir_elementos` puts the elements on an existing slide (Insert ▸ LaTeX code and the conversion of a box's text).
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from pathlib import Path

from . import editor_texto, layouts, servico_imagens, servico_texto, tabela, temas
from . import latex_importar as L
from . import texto_rico as T
from .documento import Documento
from .modelo import Objeto, Slide
from .idioma import tr

EXTENSOES_IMAGEM = ("", ".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg", ".gif", ".bmp")
ESPACO_ENTRE = 14.0
MARGEM_LATERAL = 60.0
TOPO_CONTEUDO = 104.0
BASE_CONTEUDO = 500.0


@dataclass
class Regiao:
    x: float
    y: float
    w: float
    h: float


def _plano(runs: list[dict]) -> str:
    return T.texto_plano([{"alin": None, "runs": runs}])


def _paragrafos(runs: list[dict]) -> list[dict]:
    return [{"alin": None, "runs": copy.deepcopy(runs)}]


class Montador:
    def __init__(self, doc: Documento, pasta_projeto: Path | None = None, pastas_imagens: list[Path] | None = None) -> None:
        self.doc = doc
        self.apres = doc.apres
        self.tema = doc.apres.tema
        self.pasta_projeto = Path(pasta_projeto) if pasta_projeto else None
        self.pastas_imagens = [Path(p) for p in (pastas_imagens or [])]
        self.avisos: list[str] = []

    def avisar(self, msg: str) -> None:
        if msg not in self.avisos:
            self.avisos.append(msg)

    # ------------------------------------------------------------------ content region
    def regiao_do_corpo(self, nome_estilo: str = "titulo_conteudo") -> Regiao:
        """Where the content of a slide fits: the layout's "corpo" box, or a default area below the title."""
        a = self.apres
        for c in layouts.caixas(a, nome_estilo) if nome_estilo in layouts.todos(a) else []:
            if c["papel"] == "corpo":
                return Regiao(float(c["x"]), float(c["y"]), float(c["w"]), float(c["h"]))
        return Regiao(MARGEM_LATERAL, TOPO_CONTEUDO, a.largura - 2 * MARGEM_LATERAL, BASE_CONTEUDO - TOPO_CONTEUDO)

    def _recuos_da_lista(self) -> tuple[float | None, float | None]:
        for nome in ("titulo_conteudo", "titulo_subtitulo"):
            if nome in layouts.todos(self.apres):
                for c in layouts.caixas(self.apres, nome):
                    if c["papel"] == "corpo" and c.get("lista"):
                        return c.get("recuo"), c.get("suspenso")
        return None, None

    def _ajustar_listas(self, pars: list[dict]) -> None:
        """List items with the template layout's indentation and the Beamer spacing between items."""
        recuo, suspenso = self._recuos_da_lista()
        for p in pars:
            if p.get("lista"):
                if not p.get("nivel"):
                    T.aplicar_recuo_ao_paragrafo(p, recuo=recuo, suspenso=suspenso)
                p.setdefault("depois", round(self.tema.tamanho * 0.3, 1))

    # ------------------------------------------------------------------ imagens
    def resolver_imagem(self, nome: str, origem: Path | None, caminhos: list[str]) -> str | None:
        """Finds the file named in \\includegraphics (optional extension, \\graphicspath) and brings it into the project folder."""
        if Path(nome).is_absolute():
            candidatos = [Path(nome + ext) for ext in EXTENSOES_IMAGEM]
        else:
            bases = [Path(origem)] if origem else []
            bases += [Path(origem) / c for c in caminhos] if origem else []
            bases += self.pastas_imagens
            bases += [self.pasta_projeto] if self.pasta_projeto else []
            candidatos = [base / (nome + ext) for base in bases for ext in EXTENSOES_IMAGEM]
        for cand in candidatos:
            if cand.is_file() and servico_imagens.tipo_do_arquivo(str(cand)):
                if self.pasta_projeto is not None:
                    from . import pasta_projeto as pp
                    return pp.trazer_para_pasta(cand, self.pasta_projeto, "Imagens")
                return str(cand)
        return None

    # ------------------------------------------------------------------ elements -> objects (position local to the element)
    def _texto(self, e: L.ETexto, w: float) -> tuple[list[Objeto], float]:
        o = Objeto.novo("texto", 0, 0, w, 20.0, tema=self.tema)
        pars = copy.deepcopy(e.paragrafos)
        self._ajustar_listas(pars)
        o.props["paragrafos"] = pars
        o.props["ajuste"] = "caixa"
        o.h = editor_texto.altura_previa(o.props, w)
        return [o], o.h

    def _bloco(self, e: L.EBloco, w: float) -> tuple[list[Objeto], float]:
        defs = temas.blocos_de(self.tema)
        chave = e.chave if e.chave in defs else ("padrao" if "padrao" in defs else next(iter(defs)))
        if chave != e.chave:
            self.avisar(tr("o modelo não tem o bloco '{bloco}': usado '{chave}'", bloco=e.chave, chave=chave))
        defn = defs[chave]
        o = tabela.novo_bloco(chave, defn, self.tema, w)
        o.props["celulas"][0]["paragrafos"] = _paragrafos(e.titulo)
        corpo = copy.deepcopy(e.paragrafos) if e.paragrafos else [{"alin": None, "runs": []}]
        if defn.get("italico"):
            for p in corpo:
                for r in p["runs"]:
                    r.setdefault("i", True)
        o.props["celulas"][1]["paragrafos"] = corpo
        o.h = sum(servico_texto.alturas_da_tabela(o))
        return [o], o.h

    def _legenda(self, o: Objeto, legenda: list[dict] | None, acima: bool) -> float:
        """Ties the caption (Figure n / Table n) to the object; returns the height it takes."""
        if not legenda:
            return 0.0
        tam = self.tema.tamanho                               # (the Beamer caption has the text size)
        o.props["legenda"] = {"ativa": True, "texto": T.texto_plano(legenda), "posicao": "acima" if acima else "abaixo",
                              "numerar": True, "tamanho": tam, "cor": "", "negrito": False}
        return tam * T.ENTRELINHA + 10.0

    def _imagem(self, e: L.EImagem, w: float, origem: Path | None, caminhos: list[str]) -> tuple[list[Objeto], float]:
        caminho = self.resolver_imagem(e.arquivo, origem, caminhos)
        if caminho is None:
            self.avisar(tr("imagem não encontrada: {arquivo}", arquivo=e.arquivo))
        nat = servico_imagens.instancia().tamanho_natural(caminho) if caminho else None
        razao = (nat.height() / nat.width()) if nat and nat.width() > 0 else 0.6
        largura = None
        if e.largura_rel is not None:
            largura = e.largura_rel * w
        elif e.largura_pt:
            largura = e.largura_pt
        elif e.altura_pt:
            largura = e.altura_pt / razao
        elif nat:
            largura = nat.width() * (e.escala or 1.0)
        largura = min(largura or w * 0.5, w)
        o = Objeto("imagem", 0, 0, largura, largura * razao, 0.0, {"arquivo": caminho or e.arquivo, "pagina": 1}, id=_id())
        o.x = (w - largura) / 2
        extra = self._legenda(o, e.legenda, e.legenda_acima)
        if e.legenda_acima:
            o.y = extra
        return [o], o.h + extra

    def _estimativa_largura(self, runs: list[dict], tam: float) -> float:
        n = sum(len(r["t"]) * (1.08 if r.get("b") else 1.0) for r in runs)
        return n * tam * 0.52

    def _tabela(self, e: L.ETabela, w: float) -> tuple[list[Objeto], float]:
        n, m = len(e.linhas), len(e.linhas[0]) if e.linhas else 0
        if not n or not m:
            return [], 0.0
        tam = self.tema.tamanho
        o = Objeto.novo("tabela", 0, 0, w, None, linhas=n, colunas=m)
        tabela.aplicar_estilo_pronto(o, "Livro (LaTeX)")
        cab = 1 in e.regras
        regras = set(e.regras)
        if regras == set(range(n + 1)):
            bordas, extras = "horizontais", []
        elif not regras:
            bordas, extras = "nenhuma", []
        else:
            bordas = "livro"
            extras = sorted(k for k in regras if k not in (0, n) and not (cab and k == 1))
        o.props.update(bordas=bordas, cabecalho=cab, cabecalho_negrito=False, cor_cabecalho="", margem=4.0, alt_min=26.0,
                       contorno="#000000", espessura=1.2)
        if extras:
            o.props["regras"] = extras
        larg = [0.0] * m
        for r, linha in enumerate(e.linhas):
            for c, runs in enumerate(linha):
                cel = o.props["celulas"][tabela.indice(o, r, c)]
                cel.update(fonte=self.tema.fonte, tamanho=tam, cor=self.tema.cor_texto, alin=e.alinhamentos[c] if c < len(e.alinhamentos) else "c")
                cel["paragrafos"] = _paragrafos(runs) if runs else [{"alin": None, "runs": []}]
                larg[c] = max(larg[c], self._estimativa_largura(runs, tam))
        larg = [x + 2 * 4.0 + 24.0 for x in larg]
        total = sum(larg)
        if total > w:
            larg = [x * w / total for x in larg]
            total = w
        o.w = total
        o.props["larg_col"] = [x / total for x in larg]
        o.props["mesclas"] = [list(x) for x in e.mesclas]
        o.x = (w - total) / 2
        extra = self._legenda(o, e.legenda, e.legenda_acima)
        o.h = sum(servico_texto.alturas_da_tabela(o))
        if e.legenda_acima:
            o.y = extra
        return [o], o.h + extra

    def _colunas(self, e: L.EColunas, w: float, origem, caminhos) -> tuple[list[Objeto], float]:
        n = len(e.colunas)
        fr = [f for f, _ in e.colunas]
        livre = [i for i, f in enumerate(fr) if f is None]
        resto = max(0.0, 1.0 - sum(f for f in fr if f is not None))
        for i in livre:
            fr[i] = resto / len(livre) if livre else 0
        soma = sum(fr)
        if soma > 1.0 + 1e-6:
            fr = [f / soma for f in fr]
        objetos, x, altura = [], 0.0, 0.0
        for f, (_, elems) in zip(fr, e.colunas):
            largura = w * f
            objs, h = self._empilhar(elems, largura, origem, caminhos)
            for o in objs:
                o.x += x
            objetos += objs
            altura = max(altura, h)
            x += largura
        return objetos, altura

    def _empilhar(self, elementos: list, w: float, origem, caminhos) -> tuple[list[Objeto], float]:
        objetos: list[Objeto] = []
        y = 0.0
        for k, e in enumerate(elementos):
            if isinstance(e, L.ETexto):
                objs, h = self._texto(e, w)
            elif isinstance(e, L.EBloco):
                objs, h = self._bloco(e, w)
            elif isinstance(e, L.EImagem):
                objs, h = self._imagem(e, w, origem, caminhos)
            elif isinstance(e, L.ETabela):
                objs, h = self._tabela(e, w)
            elif isinstance(e, L.EColunas):
                objs, h = self._colunas(e, w, origem, caminhos)
            else:
                continue
            for o in objs:
                o.y += y
            objetos += objs
            y += h + ESPACO_ENTRE
        return objetos, max(0.0, y - ESPACO_ENTRE)

    def objetos_de(self, elementos: list, regiao: Regiao, origem: Path | None = None, caminhos: list[str] | None = None,
                   centralizar: bool = True) -> list[Objeto]:
        """Elements -> objects placed in `regiao` (vertically centered, like Beamer, if they fit)."""
        objs, altura = self._empilhar(elementos, regiao.w, origem, caminhos or [])
        y0 = regiao.y + (max(0.0, (regiao.h - altura) / 2) if centralizar else 0.0)
        for o in objs:
            o.x += regiao.x
            o.y += y0
        return objs

    # ------------------------------------------------------------------ colocar num slide
    def inserir_elementos(self, slide: Slide, elementos: list, regiao: Regiao | None = None, centralizar: bool = False,
                          origem: Path | None = None, caminhos: list[str] | None = None) -> list[Objeto]:
        """Creates the objects and adds them to `slide` (one undo step)."""
        regiao = regiao or self.regiao_do_corpo()
        objs = self.objetos_de(elementos, regiao, origem, caminhos, centralizar)
        if objs:
            self.doc.adicionar_objetos(slide, objs, tr("Inserir código LaTeX"))
        return objs


def _id() -> str:
    from .modelo import novo_id
    return novo_id()
