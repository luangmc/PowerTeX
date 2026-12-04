"""Document: keeps the presentation and all the editing operations.

Every change goes through a QUndoCommand, which gives undo/redo for free.
The views (canvas, thumbnails, properties) only listen to the signals below.
"""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QUndoCommand, QUndoStack

from .servico_texto import ESPERA_ARRASTO_MS
from . import editor_texto, elementos_auto, servico_imagens, servico_texto, tabela, temas
from . import texto_rico as T
from .modelo import (MARGEM_TEXTO_FORMA, Apresentacao, Objeto, Slide, altura_automatica, largura_do_texto,
                     tem_texto)
from .idioma import tr


class Documento(QObject):
    estrutura_mudou = Signal()      # slides adicionados/removidos/reordenados
    slide_mudou = Signal(object)    # content of a Slide changed
    atual_mudou = Signal(int)       # current slide changed
    tema_mudou = Signal()           # the presentation theme was changed
    animacoes_mudaram = Signal(object)   # the list of animations of a Slide changed (the drawing does not change)

    def __init__(self, apresentacao: Apresentacao | None = None) -> None:
        super().__init__()
        self.apres = apresentacao or Apresentacao()
        self.undo_stack = QUndoStack(self)
        self.atual = 0
        self.textos = servico_texto.instancia()
        self.textos.pronto.connect(self._ao_texto_pronto)
        self.imagens = servico_imagens.instancia()
        self.imagens.mudou.connect(self._ao_arquivo_mudar)
        # connectors follow the objects they are attached to (connected first: runs before the screens redraw)
        self.slide_mudou.connect(self._acompanhar_conectores)

    def _acompanhar_conectores(self, slide) -> None:
        from . import conectores
        if conectores.atualizar(slide):
            self.slide_mudou.emit(slide)

    def _ao_arquivo_mudar(self, caminho: str) -> None:
        """An image/PDF file changed on disk: redraws the slides that use it."""
        for s in self.apres.todos_os_slides():
            if any(o.tipo == "imagem" and o.props.get("arquivo") == caminho for o in s.objetos):
                self.slide_mudou.emit(s)

    def substituir(self, apres: Apresentacao) -> None:
        """Replaces the whole presentation (New / Open). Clears the undo."""
        self.undo_stack.clear()
        self.apres = apres
        self.atual = 0
        self.estrutura_mudou.emit()
        self.atual_mudou.emit(0)

    # ------------------------------------------------------------------ text
    def atualizar_textos(self, slide: Slide) -> bool:
        """Asks for the rendering of the slide's text boxes and adjusts the height
        of each box to its text. True if something changed.

        The texts of the master slide are prepared too, since they appear on every slide."""
        mudou = self._atualizar_textos_de(slide)
        self._agendar_automaticos(slide)
        atras = self.apres.mestre_de(slide)
        if atras is not None:
            self._atualizar_textos_de(atras)
        return mudou

    def _atualizar_textos_de(self, slide: Slide) -> bool:
        mudou = False
        for o in slide.objetos:
            if o.tipo == "tabela":
                mudou = self.atualizar_tabela(o) or mudou
                continue
            if not tem_texto(o):
                continue
            if T.esta_vazio(o.props["paragrafos"]):   # empty: the height of one line per paragraph
                h = float(o.props.get("tamanho", T.TAMANHO_PADRAO)) * T.ENTRELINHA * len(o.props["paragrafos"])
            else:
                info = self.textos.consultar(o)
                # while LaTeX has not finished, uses the preview height (so the box already follows the text)
                h = info.h if info is not None else editor_texto.altura_previa(o.props, largura_do_texto(o))
            if altura_automatica(o):             # "caixa" fitting: the box height follows the text
                h += 2 * MARGEM_TEXTO_FORMA if o.tipo == "forma" else 0.0
                if abs(o.h - h) > 0.05:
                    o.h = h
                    mudou = True
        return mudou

    def _agendar_automaticos(self, slide: Slide) -> None:
        for o in elementos_auto.objetos_automaticos(self.apres, slide):
            self.textos.consultar(o)

    def atualizar_tabela(self, o: Objeto, arrasto: bool = False) -> bool:
        """Recomputes the table height (sum of the rows, which grow with the text) and asks for the LaTeX of the cells.
        Also applies while dragging the handles: so the table follows the mouse in real time."""
        for cel in tabela.celulas(o):
            if not T.esta_vazio(cel.props["paragrafos"]):
                self.textos.consultar(cel, ESPERA_ARRASTO_MS if arrasto else None)
        hs = servico_texto.alturas_da_tabela(o)
        if abs(o.h - o.props.get("h_total", o.h)) > 0.5:      # the height was stretched (handle or panel)
            tabela.escalar_alturas(o, hs, o.h)
            hs = servico_texto.alturas_da_tabela(o)
        h = sum(hs)
        if abs(o.h - h) > 0.05 or o.props.get("h_total") != h:
            o.h = o.props["h_total"] = h
            return True
        return False

    def _ao_texto_pronto(self, chave: str) -> None:
        for s in self.apres.todos_os_slides():
            usa = any(self.textos.chave(c) == chave
                      for c in [x for o in s.objetos for x in tabela.itens_de_texto(o)]
                      + elementos_auto.objetos_automaticos(self.apres, s)
                      if not T.esta_vazio(c.props["paragrafos"]))
            if self.atualizar_textos(s) or usa:
                self.slide_mudou.emit(s)

    # ------------------------------------------------------------- consultas
    @property
    def slide_atual(self) -> Slide:
        return self.apres.slides[self.atual]

    def indice_de(self, slide: Slide) -> int:
        return self.apres.slides.index(slide)

    # ---------------------------------------------------------------- slides
    def definir_atual(self, i: int) -> None:
        i = max(0, min(i, len(self.apres.slides) - 1))
        if i != self.atual:
            self.atual = i
            self.atual_mudou.emit(i)

    def _corrigir_atual(self, antigo: Slide | None) -> None:
        """Keeps `atual` valid and announces if the shown slide changed."""
        self.atual = max(0, min(self.atual, len(self.apres.slides) - 1))
        if self.slide_atual is not antigo:
            self.atual_mudou.emit(self.atual)

    def novo_slide(self) -> None:
        self.undo_stack.push(_CmdAdicionarSlide(self, Slide(), self.atual + 1, tr("Novo slide")))

    def duplicar_slide(self, i: int) -> None:
        copia = self.apres.slides[i].duplicar()
        self.undo_stack.push(_CmdAdicionarSlide(self, copia, i + 1, tr("Duplicar slide")))

    def colar_slide(self, slide: Slide, posicao: int) -> None:
        """Inserts `slide` (a new copy) at position `posicao` (0 = at the beginning) and makes it the current slide."""
        posicao = max(0, min(posicao, len(self.apres.slides)))
        self.undo_stack.push(_CmdAdicionarSlide(self, slide, posicao, tr("Colar slide")))

    def remover_slide(self, i: int) -> None:
        if len(self.apres.slides) > 1:
            self.undo_stack.push(_CmdRemoverSlide(self, i))

    def mover_slide(self, de: int, para: int) -> None:
        if de != para:
            self.undo_stack.push(_CmdMoverSlide(self, de, para))

    # --------------------------------------------------------------- objetos
    def adicionar_objetos(self, slide: Slide, objetos: list[Objeto], texto: str = "Adicionar") -> None:
        self.undo_stack.push(_CmdAdicionarObjetos(self, slide, objetos, texto))

    def remover_objetos(self, slide: Slide, objetos: list[Objeto]) -> None:
        if objetos:
            self.undo_stack.push(_CmdRemoverObjetos(self, slide, objetos))

    # ------------------------------------------------------------ slide e tema
    def mudar_tamanho_slide(self, largura: float, altura: float, modo: str = "adaptar") -> None:
        """Changes the slide size of the presentation (File ▸ Slide size…), fitting the content; one undo step."""
        from . import tamanho_slide
        a = self.apres
        if abs(largura - a.largura) < 1e-6 and abs(altura - a.altura) < 1e-6:
            return
        antes = _foto_tamanho(a)
        tamanho_slide.mudar_tamanho(a, largura, altura, modo)
        depois = _foto_tamanho(a)
        _aplicar_foto_tamanho(a, antes)           # the command applies it (redo)
        self.undo_stack.push(_CmdTamanhoSlide(self, antes, depois))

    def alterar_slide(self, slide: Slide, texto: str, **campos) -> None:
        """Changes properties of the slide itself (fundo, sem_mestre), with undo."""
        antes = {k: getattr(slide, k) for k in campos}
        if antes != campos:
            self.undo_stack.push(_CmdAlterarSlide(self, slide, antes, campos, texto))

    def ocultar_slide(self, indice: int, ocultar: bool | None = None) -> None:
        """Hides/shows slide `indice` (None = toggles), with undo."""
        if 0 <= indice < len(self.apres.slides):
            s = self.apres.slides[indice]
            novo = (not s.oculto) if ocultar is None else bool(ocultar)
            self.alterar_slide(s, tr("Ocultar slide") if novo else tr("Mostrar slide"), oculto=novo)

    def definir_animacoes(self, slide: Slide, animacoes: list[dict], texto: str, chave_fusao=None) -> None:
        """Replaces the slide's list of animations (one undo step). `chave_fusao` joins consecutive changes
        of the same field (e.g. the duration being adjusted in the box)."""
        novas = [dict(a) for a in animacoes]
        if novas != slide.animacoes:
            self.undo_stack.push(_CmdAnimacoes(self, slide, novas, texto, chave_fusao))

    def definir_idioma_legendas(self, idioma: str) -> None:
        """Language of the caption label ("pt": Figura/Tabela; "en": Figure/Table) in the whole project (one undo step)."""
        if idioma in elementos_auto.IDIOMAS and idioma != self.apres.tema.idioma:
            self.undo_stack.push(_CmdTema(self, replace(self.apres.tema, idioma=idioma)))

    def definir_tema(self, tema: temas.Tema, atualizar_textos: bool = False) -> None:
        """Replaces the theme (one undo step). Optionally also the font/color of the existing texts."""
        if tema == self.apres.tema and not atualizar_textos:
            return
        self.undo_stack.beginMacro(tr("Mudar tema"))
        self.undo_stack.push(_CmdTema(self, tema))
        if atualizar_textos:
            for s in self.apres.todos_os_slides():
                objs = [o for o in s.objetos if tem_texto(o)]
                antes = [o.estado() for o in objs]
                for o in objs:
                    temas.aplicar_ao_texto_existente(o.props, tema)
                depois = [o.estado() for o in objs]
                if objs and antes != depois:
                    self.undo_stack.push(_CmdAlterar(self, s, objs, antes, depois, tr("Atualizar texto"), None))
        self.undo_stack.endMacro()

    def mudar_aparencia(self, texto: str, **novos) -> None:
        """Replaces theme / master / numbering (one undo step)."""
        self.undo_stack.push(_CmdAparencia(self, novos, texto))

    def definir_layout(self, slide: Slide, nome: str) -> None:
        if slide.layout != nome:
            self.undo_stack.push(_CmdLayout(self, slide, nome))

    def aplicar_modelo(self, dados: dict) -> None:
        """Applies a template (theme + master slide + numbering) and redoes the layout of the slides that have a
        slide layout, so the title/body boxes take the template's font and colors."""
        from . import layouts, modelos
        self.undo_stack.beginMacro(tr("Aplicar modelo"))
        try:
            nova = Apresentacao()
            modelos.aplicar_dados(nova, dados)
            self.mudar_aparencia(tr("Aplicar modelo"), tema=nova.tema, mestre=nova.mestre, numeracao=dict(nova.numeracao),
                                 estilos=nova.estilos)
            for s in self.apres.slides:
                if s.layout and s.layout in layouts.todos(self.apres):
                    nome, s.layout = s.layout, ""            # (forces the layout to be redone)
                    layouts.aplicar(self, s, nome)
        finally:
            self.undo_stack.endMacro()

    def definir_numeracao(self, numeracao: dict) -> None:
        numeracao = {**(self.apres.numeracao or {}), **numeracao}      # (keeps the color/margins defined by the template)
        if {**elementos_auto.NUMERACAO_PADRAO, **elementos_auto.NUMERACAO_EXTRA, **numeracao} != elementos_auto.config_numeracao(self.apres):
            self.mudar_aparencia(tr("Numeração dos slides"), numeracao=dict(numeracao))

    def reordenar_objetos(self, slide: Slide, nova_ordem: list[Objeto], texto: str) -> None:
        """Changes the stacking order (first = back)."""
        if [o.id for o in nova_ordem] != [o.id for o in slide.objetos]:
            self.undo_stack.push(_CmdReordenar(self, slide, list(nova_ordem), texto))

    def alterar_objetos(self, slide: Slide, objetos: list[Objeto], antes: list[dict],
                        depois: list[dict], texto: str, chave_fusao=None) -> None:
        """Records an already computed change. `chave_fusao` joins consecutive
        edits of the same field into a single undo step."""
        if antes == depois:
            return
        self.undo_stack.push(_CmdAlterar(self, slide, objetos, antes, depois, texto, chave_fusao))


# ===================================================================== comandos
class _CmdAdicionarSlide(QUndoCommand):
    def __init__(self, doc: Documento, slide: Slide, indice: int, texto: str) -> None:
        super().__init__(texto)
        self.doc, self.slide, self.indice = doc, slide, indice

    def redo(self) -> None:
        d = self.doc
        antigo = d.slide_atual
        d.apres.slides.insert(self.indice, self.slide)
        d.atual = self.indice
        d.estrutura_mudou.emit()
        d._corrigir_atual(antigo)

    def undo(self) -> None:
        d = self.doc
        antigo = d.slide_atual
        d.apres.slides.remove(self.slide)
        d.atual = min(self.indice, len(d.apres.slides) - 1)
        d.estrutura_mudou.emit()
        d._corrigir_atual(antigo)


class _CmdRemoverSlide(QUndoCommand):
    def __init__(self, doc: Documento, indice: int) -> None:
        super().__init__(tr("Excluir slide"))
        self.doc, self.indice = doc, indice
        self.slide = doc.apres.slides[indice]

    def redo(self) -> None:
        d = self.doc
        antigo = d.slide_atual
        d.apres.slides.remove(self.slide)
        d.atual = min(self.indice, len(d.apres.slides) - 1)
        d.estrutura_mudou.emit()
        d._corrigir_atual(antigo)

    def undo(self) -> None:
        d = self.doc
        antigo = d.slide_atual
        d.apres.slides.insert(self.indice, self.slide)
        d.atual = self.indice
        d.estrutura_mudou.emit()
        d._corrigir_atual(antigo)


def _foto_tamanho(a: Apresentacao) -> dict:
    """Everything a slide size change touches: the size, every object's geometry/props, the layouts' boxes."""
    import copy
    return {"tam": (a.largura, a.altura),
            "objs": [(o, o.estado()) for s in a.todos_os_slides() for o in s.objetos],
            "caixas": {k: copy.deepcopy(e.caixas) for k, e in a.estilos.items()}}


def _aplicar_foto_tamanho(a: Apresentacao, foto: dict) -> None:
    import copy
    a.largura, a.altura = foto["tam"]
    for o, e in foto["objs"]:
        o.aplicar_estado(e)
    for k, cx in foto["caixas"].items():
        if k in a.estilos:
            a.estilos[k].caixas = copy.deepcopy(cx)


class _CmdTamanhoSlide(QUndoCommand):
    def __init__(self, doc: Documento, antes: dict, depois: dict) -> None:
        super().__init__(tr("Tamanho do slide"))
        self.doc, self.antes, self.depois = doc, antes, depois

    def _aplicar(self, foto: dict) -> None:
        d = self.doc
        _aplicar_foto_tamanho(d.apres, foto)
        d.estrutura_mudou.emit()                  # the canvas takes the new size; thumbnails are redrawn
        for s in d.apres.todos_os_slides():
            d.slide_mudou.emit(s)

    def redo(self) -> None:
        self._aplicar(self.depois)

    def undo(self) -> None:
        self._aplicar(self.antes)


class _CmdMoverSlide(QUndoCommand):
    def __init__(self, doc: Documento, de: int, para: int) -> None:
        super().__init__(tr("Mover slide"))
        self.doc, self.de, self.para = doc, de, para

    def _mover(self, a: int, b: int) -> None:
        d = self.doc
        slide = d.apres.slides.pop(a)
        d.apres.slides.insert(b, slide)
        d.atual = b
        d.estrutura_mudou.emit()
        d.atual_mudou.emit(b)

    def redo(self) -> None:
        self._mover(self.de, self.para)

    def undo(self) -> None:
        self._mover(self.para, self.de)


class _CmdAdicionarObjetos(QUndoCommand):
    def __init__(self, doc: Documento, slide: Slide, objetos: list[Objeto], texto: str) -> None:
        super().__init__(texto)
        self.doc, self.slide, self.objetos = doc, slide, list(objetos)

    def redo(self) -> None:
        self.slide.objetos.extend(self.objetos)
        self.doc.slide_mudou.emit(self.slide)

    def undo(self) -> None:
        for o in self.objetos:
            self.slide.objetos.remove(o)
        self.doc.slide_mudou.emit(self.slide)


class _CmdRemoverObjetos(QUndoCommand):
    def __init__(self, doc: Documento, slide: Slide, objetos: list[Objeto]) -> None:
        super().__init__(tr("Excluir"))
        self.doc, self.slide = doc, slide
        # (original position, object), in increasing order, to restore correctly
        self.itens = sorted(((slide.objetos.index(o), o) for o in objetos), key=lambda t: t[0])

    def redo(self) -> None:
        for _, o in self.itens:
            self.slide.objetos.remove(o)
        self.doc.slide_mudou.emit(self.slide)

    def undo(self) -> None:
        for i, o in self.itens:
            self.slide.objetos.insert(i, o)
        self.doc.slide_mudou.emit(self.slide)


class _CmdAlterarSlide(QUndoCommand):
    def __init__(self, doc: Documento, slide: Slide, antes: dict, depois: dict, texto: str) -> None:
        super().__init__(texto)
        self.doc, self.slide, self.antes, self.depois = doc, slide, antes, depois

    def _aplicar(self, valores: dict) -> None:
        for k, v in valores.items():
            setattr(self.slide, k, v)
        self.doc.slide_mudou.emit(self.slide)
        if "oculto" in valores:                  # the numbers of the other slides change too
            self.doc.estrutura_mudou.emit()

    def redo(self) -> None:
        self._aplicar(self.depois)

    def undo(self) -> None:
        self._aplicar(self.antes)


class _CmdAnimacoes(QUndoCommand):
    def __init__(self, doc: Documento, slide: Slide, depois: list[dict], texto: str, chave) -> None:
        super().__init__(texto)
        self.doc, self.slide, self.chave = doc, slide, chave
        self.antes = [dict(a) for a in slide.animacoes]
        self.depois = depois

    def _aplicar(self, lista: list[dict]) -> None:
        self.slide.animacoes = [dict(a) for a in lista]
        self.doc.animacoes_mudaram.emit(self.slide)

    def redo(self) -> None:
        self._aplicar(self.depois)

    def undo(self) -> None:
        self._aplicar(self.antes)

    def id(self) -> int:
        return -1 if self.chave is None else 7_000_000 + (hash(self.chave) % 100000)

    def mergeWith(self, outro: QUndoCommand) -> bool:
        if not isinstance(outro, _CmdAnimacoes) or self.chave is None or outro.chave != self.chave \
                or outro.slide is not self.slide:
            return False
        self.depois = outro.depois
        return True


class _CmdAparencia(QUndoCommand):
    """Replaces (at once) theme, master slide and/or numbering: used by the numbering and by the templates."""

    def __init__(self, doc: Documento, depois: dict, texto: str) -> None:
        super().__init__(texto)
        a = doc.apres
        self.doc = doc
        self.antes = {"tema": a.tema, "mestre": a.mestre, "numeracao": dict(a.numeracao), "estilos": a.estilos}
        self.depois = {**self.antes, **depois}

    def _aplicar(self, d: dict) -> None:
        a = self.doc.apres
        a.tema, a.mestre, a.numeracao, a.estilos = d["tema"], d["mestre"], dict(d["numeracao"]), d["estilos"]
        self.doc.tema_mudou.emit()
        for s in a.todos_os_slides():
            self.doc.slide_mudou.emit(s)

    def redo(self) -> None:
        self._aplicar(self.depois)

    def undo(self) -> None:
        self._aplicar(self.antes)


class _CmdLayout(QUndoCommand):
    def __init__(self, doc: Documento, slide: Slide, novo: str) -> None:
        super().__init__(tr("Estilo do slide"))
        self.doc, self.slide, self.antes, self.depois = doc, slide, slide.layout, novo

    def _aplicar(self, nome: str) -> None:
        self.slide.layout = nome
        self.doc.slide_mudou.emit(self.slide)

    def redo(self) -> None:
        self._aplicar(self.depois)

    def undo(self) -> None:
        self._aplicar(self.antes)


class _CmdTema(QUndoCommand):
    def __init__(self, doc: Documento, tema: temas.Tema) -> None:
        super().__init__(tr("Mudar tema"))
        self.doc, self.antes, self.depois = doc, doc.apres.tema, tema

    def _aplicar(self, tema: temas.Tema) -> None:
        self.doc.apres.tema = tema
        self.doc.tema_mudou.emit()
        for s in self.doc.apres.todos_os_slides():     # the background changed: redraws everything
            self.doc.slide_mudou.emit(s)

    def redo(self) -> None:
        self._aplicar(self.depois)

    def undo(self) -> None:
        self._aplicar(self.antes)


class _CmdReordenar(QUndoCommand):
    def __init__(self, doc: Documento, slide: Slide, nova: list[Objeto], texto: str) -> None:
        super().__init__(texto)
        self.doc, self.slide = doc, slide
        self.antes, self.depois = list(slide.objetos), nova

    def redo(self) -> None:
        self.slide.objetos[:] = self.depois
        self.doc.slide_mudou.emit(self.slide)

    def undo(self) -> None:
        self.slide.objetos[:] = self.antes
        self.doc.slide_mudou.emit(self.slide)


class _CmdAlterar(QUndoCommand):
    def __init__(self, doc, slide, objetos, antes, depois, texto, chave) -> None:
        super().__init__(texto)
        self.doc, self.slide, self.objetos = doc, slide, list(objetos)
        self.antes, self.depois, self.chave = antes, depois, chave

    def _aplicar(self, estados: list[dict]) -> None:
        for o, e in zip(self.objetos, estados):
            o.aplicar_estado(e)
        self.doc.slide_mudou.emit(self.slide)

    def redo(self) -> None:
        self._aplicar(self.depois)

    def undo(self) -> None:
        self._aplicar(self.antes)

    def id(self) -> int:
        return -1 if self.chave is None else (hash(self.chave) % 100000) + 1

    def mergeWith(self, outro: QUndoCommand) -> bool:
        if (not isinstance(outro, _CmdAlterar) or self.chave is None
                or outro.chave != self.chave
                or [o.id for o in outro.objetos] != [o.id for o in self.objetos]):
            return False
        self.depois = outro.depois
        return True
