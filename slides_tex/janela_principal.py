"""Main window: icon bar, thumbnails, canvas and properties."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QAction, QActionGroup, QKeySequence
from PySide6.QtWidgets import (QApplication, QDockWidget, QFileDialog, QHBoxLayout, QInputDialog, QLabel, QMainWindow,
                               QMenu, QMessageBox, QSizePolicy, QStackedWidget, QToolBar, QToolButton, QVBoxLayout, QWidget)

from . import AUTOR, NOME, editor_texto, fontes, fontes_latex, idioma, importar_slides, inserir, latex_importar, layouts, modelos, servico_imagens, tabela, tema, temas
from . import organizar as O
from . import texto_rico as T
from .dialogo_latex import DialogoCodigoLatex
from .modelo import FORMAS, FORMAS_ABERTAS, FORMAS_FECHADAS, GRUPOS_FORMAS, NOME_FORMA, Objeto
from .regua import AreaComReguas
from .grade_slides import GradeSlides
from .acoes_arquivo import AcoesArquivo
from .acoes_objetos import AcoesObjetos
from .apresentacao import JanelaApresentacao
from .config import configuracoes
from .controle_zoom import ControleZoom
from .dialogo_ajuda import DialogoAjuda
from .dialogo_numeracao import DialogoNumeracao
from .dialogo_tema import DialogoTema
from .barra_formatacao import BarraFormatacao
from .canvas import CenaSlide, VisaoSlide
from .documento import Documento
from .icones import icone
from .menus import criar_menus
from .miniaturas import PainelMiniaturas
from .painel_animacoes import LARGURA_PAINEL_ANIMACOES, PainelAnimacoes
from .painel_arquivos import PainelArquivos
from .tela_inicial import TelaInicial
from .propriedades import PainelPropriedades
from .idioma import N_, tr

NOME_PROGRAMA = NOME


class JanelaPrincipal(AcoesArquivo, AcoesObjetos, QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(tr("PowerTeX - by {autor}", autor=AUTOR))
        self.resize(1400, 800)
        self._cfg = configuracoes()
        fontes.registrar_fontes_do_latex()          # the editor uses the same font as the PDF (Latin Modern)
        self.escuro = self._cfg.value("tema_escuro", False, type=bool)

        self.doc = Documento()
        self.doc.setParent(self)  # dies together with the window (avoids late signals)
        self.cena = CenaSlide(self.doc)
        self.visao = VisaoSlide(self.cena)
        self.cena.tamanho_mudou.connect(lambda: QTimer.singleShot(0, self.visao.ajustar))
        self.miniaturas = PainelMiniaturas(self.doc)
        self.miniaturas.exportar_slide.connect(self.exportar_slide_atual)
        self.propriedades = PainelPropriedades(self.doc, self.cena)
        self.propriedades.numeracao_pedida.connect(self.abrir_dialogo_numeracao)
        self.cena.numero_duplo_clique.connect(self.abrir_dialogo_numeracao)

        corpo = QWidget()
        lay = QHBoxLayout(corpo)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        lay.addWidget(self.miniaturas)
        self.area_slide = AreaComReguas(self.visao)        # rulers on top and on the left of the slide
        self.grade_slides = GradeSlides(self.doc)          # "grid view": all the slides at once
        self.grade_slides.abrir_slide.connect(self._abrir_da_grade)
        self.grade_slides.voltar.connect(lambda: self.a_visao_grade.setChecked(False))
        self.pilha_centro = QStackedWidget()
        self.pilha_centro.addWidget(self.area_slide)
        self.pilha_centro.addWidget(self.grade_slides)
        lay.addWidget(self.pilha_centro, 1)
        lay.addWidget(self._criar_aba_propriedades())
        lay.addWidget(self.propriedades)
        self.setCentralWidget(corpo)

        # "Files" panel: tree of the project folder (as in Overleaf)
        self.painel_arquivos = PainelArquivos()
        self.dock_arquivos = QDockWidget(tr("Arquivos"), self)
        self.dock_arquivos.setObjectName("dock_arquivos")
        self.dock_arquivos.setWidget(self.painel_arquivos)
        self.dock_arquivos.setFeatures(QDockWidget.DockWidgetMovable)      # hidden only through the Files button
        self.addDockWidget(Qt.LeftDockWidgetArea, self.dock_arquivos)
        self.dock_arquivos.setVisible(self._cfg.value("painel_arquivos", True, type=bool))
        self.painel_arquivos.inserir_pedido.connect(lambda c: self._inserir_arquivos(c))
        self.painel_arquivos.reunir_pedido.connect(self.reunir_arquivos_na_pasta)
        self.painel_arquivos.arquivos_movidos.connect(self.ao_arquivos_movidos)

        # "Animations" panel, on the right
        self.painel_animacoes = PainelAnimacoes(self.doc, self.cena)
        self.painel_animacoes.testar_pedido.connect(lambda: self.apresentar(False))
        self.dock_animacoes = QDockWidget(tr("Animações"), self)
        self.dock_animacoes.setObjectName("dock_animacoes")
        self.dock_animacoes.setWidget(self.painel_animacoes)
        self.dock_animacoes.setFeatures(QDockWidget.DockWidgetMovable)     # hidden only through the Animate button
        self.addDockWidget(Qt.RightDockWidgetArea, self.dock_animacoes)
        self.dock_animacoes.setVisible(False)

        self._criar_acoes()
        self._criar_barra()
        self._criar_barra_status()
        criar_menus(self)
        self._aplicar_tema()

        self.cena.selectionChanged.connect(self._atualizar_estado_acoes)
        self.doc.atual_mudou.connect(lambda _i: self._atualizar_status())
        self.doc.estrutura_mudou.connect(self._atualizar_status)
        # LaTeX catalog fonts used by the document: installed by MiKTeX in the background when missing
        self._fontes_falharam: set[str] = set()
        self._timer_fontes = QTimer(self, singleShot=True, interval=700)
        self._timer_fontes.timeout.connect(self._conferir_fontes_latex)
        for sinal in (self.doc.estrutura_mudou, self.doc.tema_mudou):
            sinal.connect(self._timer_fontes.start)
        self.doc.slide_mudou.connect(lambda _s: self._timer_fontes.start())
        fontes.instalador().comecou.connect(self._fontes_comecaram)
        fontes.instalador().terminou.connect(self._fontes_terminaram)
        self.visao.zoom_mudou.connect(self._atualizar_status)
        self._atualizar_estado_acoes()
        self._atualizar_status()
        self.mostrar_painel_propriedades(self._cfg.value("painel_propriedades", True, type=bool))

        # start screen (recent projects), above everything; shown when the program opens (see __main__.py)
        self.tela_inicial = TelaInicial(self, self._cfg.value("tela_inicial", True, type=bool))
        self.tela_inicial.abrir_pedido.connect(self._abrir_da_tela_inicial)
        self.tela_inicial.novo_pedido.connect(self._novo_projeto_dialogo)
        self.tela_inicial.abrir_dialogo_pedido.connect(self._abrir_dialogo)
        self.tela_inicial.em_branco_pedido.connect(self.esconder_tela_inicial)
        self.tela_inicial.tutorial_pedido.connect(self.abrir_tutorial)
        self.tela_inicial.mostrar_ao_abrir_mudou.connect(lambda v: self._cfg.setValue("tela_inicial", bool(v)))

    # -------------------------------------------------------------- actions
    def _acao(self, nome: str, texto: str, dica: str, atalho=None, slot=None,
              checavel: bool = False) -> QAction:
        a = QAction(tr(texto), self)
        a.setToolTip(f"{tr(dica)} ({QKeySequence(atalho).toString()})" if atalho else tr(dica))
        if atalho:
            a.setShortcut(QKeySequence(atalho))
        a.setCheckable(checavel)
        if slot:
            a.triggered.connect(slot)
        self._icones[nome] = a
        return a

    def _criar_acoes(self) -> None:
        self._icones: dict[str, QAction] = {}
        d = self.doc
        self.a_novo = self._acao("novo_slide", tr("Novo slide"), tr("Novo slide"), "Ctrl+M", d.novo_slide)
        # fixed text ("Undo"), so the button does not change width at every edit
        pilha = d.undo_stack
        self.a_desfazer = self._acao("desfazer", tr("Desfazer"), tr("Desfazer"), QKeySequence.Undo, self._desfazer)
        self.a_refazer = self._acao("refazer", tr("Refazer"), tr("Refazer"), QKeySequence.Redo, self._refazer)
        self.a_desfazer.setEnabled(False)
        self.a_refazer.setEnabled(False)
        pilha.canUndoChanged.connect(lambda _c: self._atualizar_desfazer())
        pilha.canRedoChanged.connect(lambda _c: self._atualizar_desfazer())
        self.cena.edicao_mudou.connect(self._atualizar_desfazer)
        self.cena.texto_confirmado.connect(self._ao_texto_confirmado)
        pilha.undoTextChanged.connect(
            lambda t: self.a_desfazer.setToolTip(tr("Desfazer: {t} (Ctrl+Z)", t=tr(t)) if t else tr("Desfazer (Ctrl+Z)")))
        pilha.redoTextChanged.connect(
            lambda t: self.a_refazer.setToolTip(tr("Refazer: {t} (Ctrl+Y)", t=tr(t)) if t else tr("Refazer (Ctrl+Y)")))

        grupo = QActionGroup(self)
        grupo.setExclusive(True)
        self.ferramentas = {}
        ferramentas = [("selecionar", N_("Selecionar"), N_("Selecionar e mover objetos")),
                       ("texto", N_("Texto"), N_("Caixa de texto (clique ou arraste no slide)"))]
        ferramentas += [(f, NOME_FORMA[f], tr("{forma} (arraste no slide; Shift = proporção igual)", forma=tr(NOME_FORMA[f])))
                        for f in FORMAS]
        ferramentas += [
            ("linha", N_("Linha"), N_("Linha (arraste no slide; Shift trava o ângulo)")),
            ("seta", N_("Seta"), N_("Seta (arraste no slide; Shift trava o ângulo)")),
            ("seta_dupla", N_("Seta dupla"), N_("Seta com ponta nos dois lados")),
            ("poligono", N_("Polígono"), N_("Polígono: clique em cada ponto; clique no primeiro, Enter ou duplo clique para fechar")),
            ("curva", N_("Curva"), N_("Curva suave: clique em cada ponto; Enter ou duplo clique para terminar"))]
        for nome, texto, dica in ferramentas:
            a = self._acao(nome, tr(texto), tr(dica), checavel=True)
            a.triggered.connect(lambda _c=False, n=nome: self.visao.definir_ferramenta(n))
            grupo.addAction(a)
            self.ferramentas[nome] = a
        self.ferramentas["selecionar"].setChecked(True)
        self.cena.ferramenta_concluida.connect(lambda: self.ferramentas["selecionar"].setChecked(True))

        self.a_arquivos = self._acao("arquivos", tr("Arquivos"), tr("Mostrar/ocultar o painel de arquivos do projeto"),
                                     checavel=True)
        self.a_arquivos.setChecked(self._cfg.value("painel_arquivos", True, type=bool))
        self.a_arquivos.triggered.connect(self._mostrar_painel_arquivos)
        self.a_animacoes = self._acao("animar", tr("Animar"), tr("Mostrar/ocultar o painel de animações: elementos que "
                                      "aparecem ou somem a cada clique"), checavel=True)
        self.a_animacoes.triggered.connect(self.mostrar_painel_animacoes)
        self.a_tela_inicial = QAction(tr("Tela inicial (projetos recentes)"), self)
        self.a_tela_inicial.triggered.connect(lambda: self.mostrar_tela_inicial())
        self.a_propriedades = QAction(tr("Painel de propriedades (direita)"), self)
        self.a_propriedades.setCheckable(True)
        self.a_propriedades.setToolTip(tr("Mostrar/ocultar o painel da direita (também pela setinha ao lado dele)"))
        self.a_propriedades.triggered.connect(self.mostrar_painel_propriedades)
        self.a_animar_selecao = QAction(tr("Animação"), self)
        self.a_animar_selecao.setToolTip(tr("Animar o objeto selecionado (ele aparece num clique)"))
        self.a_animar_selecao.triggered.connect(self.animar_selecao)
        self.a_giphy = QAction(tr("GIFs e stickers (GIPHY)…"), self)
        self.a_giphy.setToolTip(tr("Procurar GIFs e stickers animados na internet (GIPHY) e colocar no slide"))
        self.a_giphy.triggered.connect(lambda: self.inserir_giphy())
        self.a_imagem = self._acao("imagem", tr("Imagem"), tr("Inserir imagem ou PDF (vinculado ao arquivo)"),
                                   slot=self._inserir_dialogo)
        # Ctrl+V: pastes files copied in Explorer, a path as text or an image (screenshot)
        self.a_colar = QAction(tr("Colar"), self)
        self.a_colar.setShortcut(QKeySequence.Paste)
        self.a_colar.setShortcutContext(Qt.WidgetShortcut)
        self.a_colar.triggered.connect(self._colar)
        self.visao.addAction(self.a_colar)
        # Ctrl+Shift+V: only the text, without formatting (also while typing in a box)
        self.a_colar_simples = QAction(tr("Colar sem formatação"), self)
        self.a_colar_simples.setShortcut(QKeySequence("Ctrl+Shift+V"))
        self.a_colar_simples.setShortcutContext(Qt.WidgetShortcut)
        self.a_colar_simples.triggered.connect(lambda _c=False: self.colar_sem_formatacao())
        self.visao.addAction(self.a_colar_simples)
        # find and replace (the dialog stays open beside the slides)
        self._localizar = None
        # rulers and grid (View menu; remembered in the settings)
        self.a_reguas = QAction(tr("Mostrar régua"), self, checkable=True)
        self.a_reguas.setChecked(self._cfg.value("reguas", True, type=bool))
        self.a_reguas.toggled.connect(self._mostrar_reguas)
        self.area_slide.mostrar_reguas(self.a_reguas.isChecked())
        self.a_grade = QAction(tr("Mostrar grade"), self, checkable=True)
        self.a_grade.setShortcut(QKeySequence("Ctrl+'"))
        self.a_grade_encaixe = QAction(tr("Encaixar na grade"), self, checkable=True)
        self.a_grade.setChecked(self._cfg.value("grade_visivel", False, type=bool))
        self.a_grade_encaixe.setChecked(self._cfg.value("grade_encaixe", False, type=bool))
        self.cena.definir_grade(self.a_grade.isChecked(), self.a_grade_encaixe.isChecked(),
                                self._cfg.value("grade_passo", 20.0, type=float))
        self.a_grade.toggled.connect(lambda v: (self.cena.definir_grade(visivel=v), self._cfg.setValue("grade_visivel", v)))
        self.a_grade_encaixe.toggled.connect(
            lambda v: (self.cena.definir_grade(encaixe=v), self._cfg.setValue("grade_encaixe", v)))
        self.addAction(self.a_grade)
        # right click on the rulers: hide them, grid options
        self.area_slide.definir_menu([self.a_reguas, self.a_grade, self.a_grade_encaixe])
        self.a_visao_grade = QAction(tr("Visão em grade (todos os slides)"), self, checkable=True)
        self.a_visao_grade.setShortcut(QKeySequence("Ctrl+Alt+1"))
        self.a_visao_grade.toggled.connect(self.mostrar_visao_grade)
        self.addAction(self.a_visao_grade)
        self.a_localizar = QAction(tr("Localizar e substituir…"), self)
        self.a_localizar.setShortcuts([QKeySequence("Ctrl+H"), QKeySequence("Ctrl+F")])
        self.a_localizar.triggered.connect(lambda _c=False: self.abrir_localizar())
        self.addAction(self.a_localizar)
        self.visao.arquivos_soltos.connect(self._inserir_arquivos)

        self.a_excluir = self._acao("excluir", tr("Excluir"), tr("Excluir objeto selecionado"),
                                    "Delete", self._excluir_selecionados)
        self.a_duplicar = self._acao("duplicar", tr("Duplicar"), tr("Duplicar objeto selecionado"),
                                     "Ctrl+D", self._duplicar_selecionados)
        # object shortcuts only work with the focus on the canvas (not while typing in the fields)
        self.a_excluir.setShortcuts([QKeySequence("Delete"), QKeySequence("Backspace")])
        self.a_excluir.setToolTip(tr("Excluir objeto selecionado (Delete ou Backspace)"))
        for a in (self.a_excluir, self.a_duplicar):
            a.setShortcutContext(Qt.WidgetShortcut)
            self.visao.addAction(a)

        self.a_tema = self._acao("tema", tr("Claro/escuro"), tr("Alternar a aparência clara/escura do programa"),
                                 slot=self._alternar_tema)
        # presentation theme (background, font and default colors) and master slide
        self.a_tema_apres = self._acao("paleta", tr("Tema"), tr("Tema da apresentação: fundo, fonte e cores padrão"),
                                       slot=self.abrir_dialogo_tema)
        self.a_mestre = self._acao("mestre", tr("Mestre"), tr("Editar o slide mestre: o do estilo do slide atual (ex.: a capa do modelo), se ele tiver um, "
                                   "ou o geral, que aparece em todos os slides"),
                                   slot=self._alternar_mestre, checavel=True)
        self.a_numeracao = self._acao("numerar", tr("Numerar"), tr("Numeração dos slides: ligar, posição, tamanho, fonte e cor do número"),
                                      slot=self.abrir_dialogo_numeracao)
        self.cena.modo_mestre_mudou.connect(self._ao_modo_mestre_mudar)
        self.doc.tema_mudou.connect(self.cena.update)
        self.a_ajuda = self._acao("ajuda", tr("Ajuda"), tr("Atalhos e dicas"), "F1", self.mostrar_ajuda)
        self._ajuda = None
        self._criar_acoes_arquivo()
        self._criar_acoes_objetos()
        # presentation: F5 starts from the beginning; Shift+F5 and the button, from the current slide
        self.a_apresentar = self._acao("apresentar", tr("Apresentar"), tr("Apresentar a partir do slide atual"),
                                       "Shift+F5", lambda: self.apresentar(False))
        self.a_apresentar_inicio = QAction(tr("Do início"), self)
        self.a_apresentar_inicio.setShortcut(QKeySequence("F5"))
        self.a_apresentar_inicio.triggered.connect(lambda: self.apresentar(True))
        self.addAction(self.a_apresentar_inicio)
        self._apresentacao = None

    def _criar_botao_tabela(self) -> QToolButton:
        """"Table" button: the arrow offers a few ready sizes and "Other size…"."""
        menu = QMenu(tr(self))
        for linhas, colunas in ((2, 2), (3, 3), (4, 3), (5, 4), (6, 5)):
            menu.addAction(tr("{linhas} × {colunas}", linhas=linhas, colunas=colunas), lambda l=linhas, c=colunas: self.inserir_tabela(l, c))
        menu.addSeparator()
        menu.addAction(tr("Outro tamanho…"), self._inserir_tabela_perguntando)
        self.a_tabela = self._acao("tabela", tr("Tabela"), tr("Inserir tabela (linhas × colunas)"),
                                   slot=lambda: self.inserir_tabela(3, 3))
        bt = QToolButton()
        bt.setDefaultAction(self.a_tabela)
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.MenuButtonPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    def inserir_tabela(self, linhas: int, colunas: int) -> Objeto:
        """Inserts a table in the middle of the current slide and selects it."""
        self.cena.terminar_edicao()
        a = self.doc.apres
        w = min(a.largura * 0.7, 120.0 * colunas)
        o = Objeto.novo("tabela", 0, 0, w, None, linhas=linhas, colunas=colunas)
        o.x, o.y = (a.largura - w) / 2, a.altura * 0.25
        self.doc.adicionar_objetos(self.cena.slide, [o], tr("Inserir tabela"))
        self.cena.selecionar([o])
        return o

    def _criar_botao_bloco(self) -> QToolButton:
        """"Block" button: colored title + body, in the template colors (the arrow chooses the kind)."""
        menu = QMenu(tr(self))
        self.registrar_menu_blocos(menu)
        self.a_bloco = self._acao("bloco", tr("Bloco"), tr("Inserir um bloco pronto (título e corpo)"),
                                  slot=lambda: self.inserir_bloco(next(iter(temas.blocos_de(self.doc.apres.tema)))))
        bt = QToolButton()
        bt.setDefaultAction(self.a_bloco)
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.MenuButtonPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    def inserir_bloco(self, chave: str) -> Objeto | None:
        """Inserts the ready-made block `chave` (a title + body table) and selects it."""
        defs = temas.blocos_de(self.doc.apres.tema)
        if chave not in defs:
            return None
        self.cena.terminar_edicao()
        a = self.doc.apres
        w = min(a.largura - 120.0, 860.0)
        o = tabela.novo_bloco(chave, defs[chave], a.tema, w)
        o.x, o.y = (a.largura - w) / 2, a.altura * 0.28
        self.doc.adicionar_objetos(self.cena.slide, [o], tr("Inserir bloco"))
        self.cena.selecionar([o])
        return o

    # ------------------------------------------------------- LaTeX code (lists, blocks, columns, figures, tables...)
    def _montador_latex(self) -> importar_slides.Montador:
        pasta = self.caminho.parent if getattr(self, "caminho", None) else None
        return importar_slides.Montador(self.doc, pasta_projeto=pasta)

    def _contexto_latex(self) -> latex_importar.Ctx:
        t = self.doc.apres.tema
        return latex_importar.Ctx(cor_alerta=t.cor_marcador or "#d93025", tam_base=t.tamanho)

    def inserir_codigo_latex(self, codigo: str | None = None) -> list:
        """Turns a piece of LaTeX/Beamer into objects of the current slide. Without `codigo`, opens the dialog."""
        self.cena.terminar_edicao()
        if codigo is None:
            dlg = DialogoCodigoLatex(self)
            if not dlg.exec():
                return []
            codigo = dlg.codigo()
        ctx = self._contexto_latex()
        elementos = latex_importar.parse_fragmento(codigo, ctx)
        if not elementos:
            QMessageBox.information(self, tr("Código LaTeX"), tr("Não encontrei nada para inserir nesse código."))
            return []
        m = self._montador_latex()
        objs = m.inserir_elementos(self.cena.slide, elementos)
        self.cena.selecionar(objs)
        self._avisar_latex(ctx.avisos + m.avisos)
        return objs

    def _avisar_latex(self, avisos: list[str]) -> None:
        if avisos:
            self.statusBar().showMessage(tr("{n} aviso(s) na conversão do LaTeX: {lista}", n=len(avisos), lista="; ".join(avisos[:3])), 12000)

    def _ao_texto_confirmado(self, obj) -> None:
        """Finished editing a box: if the text has LaTeX commands the program understands, offers to convert them."""
        if obj.props.get("latex_literal") or not latex_importar.tem_comandos_latex(obj.props["paragrafos"]):
            return
        QTimer.singleShot(0, lambda: self._oferecer_conversao(obj))

    def _oferecer_conversao(self, obj) -> None:
        if obj not in self.cena.slide.objetos:
            return
        r = QMessageBox.question(
            self, tr("Comandos LaTeX no texto"),
            tr("Este texto tem comandos LaTeX (como \\begin{itemize}, \\item ou \\textbf{...}).\n\n"
            "Converter para a formatação do PowerTeX (listas, negrito, blocos…)?\n"
            "Se preferir mostrar o código como ele está, escolha Não."),
            QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if r == QMessageBox.Yes:
            self.converter_latex_do_objeto(obj)
        else:
            obj.props["latex_literal"] = True          # do not ask again for this box

    def inserir_link(self) -> None:
        """Insert ▸ Link (Ctrl+K): in the text being edited, makes the selection (or the text typed next) a link; with the box
        only selected, the link applies to the whole text. The link is clickable in the PDF and shows blue and underlined."""
        from .dialogo_link import DialogoLink
        ed = self.cena.editor
        if ed is not None:
            url, sel = ed.link_atual()
            dlg = DialogoLink(url, "", pedir_texto=not sel, parent=self)
            if dlg.exec():
                if dlg.removido():
                    ed.definir_link("")
                elif dlg.endereco():
                    ed.definir_link(dlg.endereco(), dlg.texto())
            self.visao.setFocus()
            return
        objs = [o for o in self.cena.objetos_selecionados() if o.tipo in ("texto", "forma")]
        if not objs:
            self.statusBar().showMessage(tr("Selecione uma caixa de texto (ou parte do texto, editando) para pôr o link."), 6000)
            return
        runs = [r for o in objs for p in o.props["paragrafos"] for r in p["runs"]]
        dlg = DialogoLink(next((r["link"] for r in runs if r.get("link")), ""), parent=self)
        if not dlg.exec():
            return
        url = T.normalizar_url(dlg.endereco())
        antes = [o.estado() for o in objs]
        for o in objs:
            for p in o.props["paragrafos"]:
                for r in p["runs"]:
                    if url:
                        r["link"] = url
                    else:
                        r.pop("link", None)
            o.props["paragrafos"] = T.normalizar(o.props["paragrafos"])
        self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs], tr("Link"))

    def converter_latex_selecao(self) -> int:
        """Format ▸ Convert LaTeX commands in the text: converts the selected boxes. Returns how many changed."""
        self.cena.terminar_edicao()
        n = 0
        for o in list(self.cena.objetos_selecionados()):
            if o.tipo in ("texto", "forma") and latex_importar.tem_comandos_latex(o.props["paragrafos"]):
                n += self.converter_latex_do_objeto(o)
        if not n:
            self.statusBar().showMessage(tr("Nenhum texto selecionado tem comandos LaTeX para converter."), 6000)
        return n

    def converter_latex_do_objeto(self, obj) -> int:
        """Replaces the text of `obj` with the result of interpreting the LaTeX it contains (lists, bold, blocks...)."""
        fonte = "\n\n".join(T.texto_plano([p]) for p in obj.props["paragrafos"])
        ctx = self._contexto_latex()
        slide = self.cena.slide
        obj.props.pop("latex_literal", None)
        if latex_importar.tem_estrutura(fonte) and obj.tipo == "texto":      # blocks, columns, figures...: becomes several objects
            elementos = latex_importar.parse_fragmento(fonte, ctx)
            m = self._montador_latex()
            regiao = importar_slides.Regiao(obj.x, obj.y, max(obj.w, 300.0), self.doc.apres.altura - obj.y - 40)
            novos = m.objetos_de(elementos, regiao, centralizar=False)
            self.doc.undo_stack.beginMacro(tr("Converter comandos LaTeX"))
            try:
                self.doc.remover_objetos(slide, [obj])
                if novos:
                    self.doc.adicionar_objetos(slide, novos, tr("Converter comandos LaTeX"))
            finally:
                self.doc.undo_stack.endMacro()
            self.cena.selecionar(novos)
            self._avisar_latex(ctx.avisos + m.avisos)
            return 1
        pars = latex_importar.parse_texto(fonte, ctx)
        antes, depois = obj.estado(), obj.estado()
        depois["props"]["paragrafos"] = pars
        self.doc.alterar_objetos(slide, [obj], [antes], [depois], tr("Converter comandos LaTeX"))
        self._avisar_latex(ctx.avisos)
        return 1

    def _inserir_tabela_perguntando(self) -> None:
        linhas, ok = QInputDialog.getInt(self, tr("Nova tabela"), tr("Linhas:"), 3, 1, 30)
        if not ok:
            return
        colunas, ok = QInputDialog.getInt(self, tr("Nova tabela"), tr("Colunas:"), 3, 1, 12)
        if ok:
            self.inserir_tabela(linhas, colunas)

    def ao_arquivos_movidos(self, pares: list) -> None:
        """Files/folders were moved in the Files panel: the project images now point to the new place.
        (Not undoable: the file has already moved on disk.)"""
        self.cena.terminar_edicao()

        def novo_caminho(p: str) -> str | None:
            n = os.path.normpath(p)
            for antigo, novo in pares:
                a = os.path.normpath(antigo)
                if os.path.normcase(n) == os.path.normcase(a):
                    return novo
                if os.path.normcase(n).startswith(os.path.normcase(a) + os.sep):
                    return os.path.join(novo, n[len(a) + 1:])
            return None

        mudou = 0
        for slide in self.doc.apres.todos_os_slides():
            alterou = False
            for o in slide.objetos:
                if o.tipo == "imagem" and o.props.get("arquivo"):
                    novo = novo_caminho(o.props["arquivo"])
                    if novo:
                        o.props["arquivo"] = os.path.normpath(novo)
                        alterou = True
                        mudou += 1
            if alterou:
                self.doc.slide_mudou.emit(slide)
        if mudou:
            self.doc.undo_stack.resetClean()               # the project changed (automatic saving writes it)
            self._agendar_salvar_auto()
            self._atualizar_titulo()
            self.statusBar().showMessage(tr("{mudou} imagem(ns) do projeto passaram a apontar para o novo lugar.", mudou=mudou), 6000)

    def _criar_aba_propriedades(self) -> QWidget:
        """Thin strip between the slide and the right panel with a small arrow that opens/closes the panel."""
        faixa = QWidget()
        faixa.setFixedWidth(16)
        lf = QVBoxLayout(faixa)
        lf.setContentsMargins(0, 0, 0, 0)
        self.bt_painel = QToolButton()
        self.bt_painel.setFixedSize(16, 56)
        self.bt_painel.setAutoRaise(True)
        self.bt_painel.setFocusPolicy(Qt.NoFocus)
        self.bt_painel.clicked.connect(lambda: self.mostrar_painel_propriedades(not self.propriedades.isVisible()))
        lf.addStretch(1)
        lf.addWidget(self.bt_painel)
        lf.addStretch(1)
        return faixa

    def mostrar_painel_propriedades(self, ligado: bool = True) -> None:
        """Opens/closes the properties panel on the right (the choice is remembered)."""
        ligado = bool(ligado)
        self.propriedades.setVisible(ligado)
        self.bt_painel.setArrowType(Qt.RightArrow if ligado else Qt.LeftArrow)
        self.bt_painel.setToolTip(tr("Ocultar o painel da direita") if ligado else tr("Mostrar o painel da direita (propriedades)"))
        if hasattr(self, "a_propriedades"):
            self.a_propriedades.setChecked(ligado)
        self._cfg.setValue("painel_propriedades", ligado)

    # ------------------------------------------------------------ language
    def registrar_menu_idioma(self, menu: QMenu) -> None:
        """View ▸ Language: one checkable item per language (takes effect when the program is opened again)."""
        grupo = QActionGroup(menu)
        grupo.setExclusive(True)
        self.acoes_idioma: dict[str, QAction] = {}
        for chave, nome in idioma.IDIOMAS.items():
            a = menu.addAction(tr(nome))
            a.setCheckable(True)
            a.setChecked(chave == idioma.escolhido())
            grupo.addAction(a)
            a.triggered.connect(lambda _c=False, k=chave: self.escolher_idioma(k))
            self.acoes_idioma[chave] = a

    def escolher_idioma(self, chave: str, perguntar: bool = True) -> None:
        """Saves the language and offers to restart the program now."""
        if chave not in idioma.IDIOMAS or chave == idioma.escolhido():
            return
        idioma.definir(chave)
        if chave == idioma.atual() or not perguntar:
            return
        # (the message is shown in the language being chosen, so the user can read it)
        if chave == "en":
            titulo, texto, agora, depois = ("Language", "The program will be in English the next time it is opened.",
                                            "Restart now", "Later")
        else:
            titulo, texto, agora, depois = ("Idioma", "O programa ficará em português na próxima vez que for aberto.",
                                            "Reiniciar agora", "Depois")
        caixa = QMessageBox(self)
        caixa.setIcon(QMessageBox.Information)
        caixa.setWindowTitle(tr(titulo))
        caixa.setText(tr(texto))
        bt_agora = caixa.addButton(agora, QMessageBox.AcceptRole)
        caixa.addButton(depois, QMessageBox.RejectRole)
        caixa.exec()
        if caixa.clickedButton() is bt_agora:
            self.reiniciar()

    def reiniciar(self) -> bool:
        """Closes the window (asking about unsaved changes as usual) and opens the program again with the same project."""
        import sys
        from PySide6.QtCore import QProcess
        projeto_aberto = str(self.caminho) if self.caminho else None
        if not self.close():
            return False
        if getattr(sys, "frozen", False):             # PowerTeX.exe
            programa, args = sys.executable, []
        else:
            programa, args = sys.executable, ["-m", "slides_tex"]
        if projeto_aberto:
            args.append(projeto_aberto)
        QProcess.startDetached(programa, args)
        QApplication.instance().quit()
        return True

    def mostrar_tela_inicial(self) -> None:
        """Shows the start screen (Start + recent projects) above the editor."""
        self.cena.terminar_edicao()
        self.tela_inicial.mostrar()

    def esconder_tela_inicial(self) -> None:
        if self.tela_inicial.isVisible():
            self.tela_inicial.hide()
            self.visao.setFocus()

    def _abrir_da_tela_inicial(self, caminho: str) -> None:
        if not self.tela_inicial.isVisible():          # (click and "activate" of the same item: opens only once)
            return
        if not Path(caminho).is_file():
            QMessageBox.warning(self, tr("Projeto não encontrado"),
                                tr("O arquivo não existe mais:\n{caminho}\n\nEle será tirado da lista.", caminho=caminho))
            self.tela_inicial.remover(caminho)
            return
        self.abrir_arquivo(caminho)                    # (if it opens, the screen disappears by itself)

    def mostrar_painel_animacoes(self, ligado: bool = True) -> None:
        """Opens/closes the Animations panel (while it is open, the slide shows the click number of each object)."""
        ligado = bool(ligado)
        self.a_animacoes.setChecked(ligado)
        self.dock_animacoes.setVisible(ligado)
        if ligado:
            self.resizeDocks([self.dock_animacoes], [LARGURA_PAINEL_ANIMACOES], Qt.Horizontal)
        self.cena.mostrar_rotulos_animacao(ligado)
        if ligado:
            self.painel_animacoes.atualizar()

    def animar_selecao(self) -> int:
        """Insert ▸ Animation: opens the panel and animates what is selected (returns how many objects)."""
        self.mostrar_painel_animacoes(True)
        n = self.painel_animacoes.adicionar_para_selecao()
        if not n:
            self.statusBar().showMessage(tr("Selecione no slide o objeto que deve aparecer num clique e use "
                                         "“+ Animar o objeto selecionado” no painel Animações."), 8000)
        return n

    def _mostrar_painel_arquivos(self, ligado: bool) -> None:
        self.dock_arquivos.setVisible(bool(ligado))
        self._cfg.setValue("painel_arquivos", bool(ligado))

    def _criar_botao_imagem(self) -> QToolButton:
        """"Image" button: clicking inserts from the computer; the arrow offers GIFs and stickers from GIPHY."""
        menu = QMenu(tr(self))
        menu.addAction(self.a_imagem)
        menu.addAction(self.a_giphy)
        bt = QToolButton()
        bt.setDefaultAction(self.a_imagem)
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.MenuButtonPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    def inserir_giphy(self, dialogo=None) -> list:
        """Opens the GIPHY search and inserts the chosen GIF on the slide (copied into the project folder).
        `dialogo` (tests): a dialog already built. Returns the objects created."""
        from .dialogo_giphy import DialogoGiphy
        self.cena.terminar_edicao()
        dlg = dialogo or DialogoGiphy(self)
        if not dlg.exec() or dlg.arquivo_escolhido is None:
            return []
        antes = set(id(o) for o in self.doc.slide_atual.objetos)
        self._inserir_arquivos([str(dlg.arquivo_escolhido)])
        return [o for o in self.doc.slide_atual.objetos if id(o) not in antes]

    def _criar_botao_apresentar(self) -> QToolButton:
        menu = QMenu(tr(self))
        menu.addAction(self.a_apresentar_inicio)
        menu.addAction(self.a_apresentar)
        bt = QToolButton()
        bt.setDefaultAction(self.a_apresentar)      # click = from the current slide
        bt.setMenu(menu)                            # the arrow offers "From the beginning (F5)"
        bt.setPopupMode(QToolButton.MenuButtonPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    def apresentar(self, desde_inicio: bool = False) -> None:
        """Opens the full-screen presentation mode (from the first slide or from the current slide)."""
        if self._apresentacao is not None:
            return
        self.cena.terminar_edicao()
        self._aguardar_textos_com_aviso()
        inicio = 0 if desde_inicio else self.doc.atual
        jan = JanelaApresentacao(self.doc, inicio)
        jan.encerrada.connect(self._ao_encerrar_apresentacao)
        self._apresentacao = jan
        jan.iniciar(self.screen())

    def mostrar_ajuda(self) -> None:
        if self._ajuda is None:
            self._ajuda = DialogoAjuda(self)
        self._ajuda.show()
        self._ajuda.raise_()
        self._ajuda.activateWindow()

    # ------------------------------------------------------- theme and master slide
    def abrir_dialogo_tema(self) -> None:
        self.cena.terminar_edicao()
        dlg = DialogoTema(self.doc.apres.tema, self)
        if dlg.exec():
            self.doc.definir_tema(dlg.tema(), dlg.atualizar_textos())

    # ------------------------------------------------------- slide layouts and templates
    def _criar_botao_layout(self) -> QToolButton:
        menu = QMenu(tr(self))
        self.registrar_menu_estilos(menu)
        self.a_layout = self._acao("layout", tr("Estilo"), tr("Estilo do slide: capa, título e conteúdo, seção…"))
        bt = QToolButton()
        bt.setDefaultAction(self.a_layout)
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.InstantPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    def registrar_menu_dinamico(self, menu: QMenu, preencher) -> None:
        """A menu whose content depends on the template (layouts, blocks...): rebuilt when the template changes."""
        if not hasattr(self, "_menus_dinamicos"):
            self._menus_dinamicos = []
            self.doc.estrutura_mudou.connect(self._atualizar_menus_dinamicos)
            self.doc.tema_mudou.connect(self._atualizar_menus_dinamicos)
        self._menus_dinamicos.append((menu, preencher))
        menu.clear()
        preencher(menu)

    def _atualizar_menus_dinamicos(self) -> None:
        for m, preencher in self._menus_dinamicos:
            m.clear()
            preencher(m)

    def registrar_menu_estilos(self, menu: QMenu) -> None:
        """A menu with the slide layouts (the template's, if it has any)."""
        def preencher(m: QMenu) -> None:
            for chave, nome in layouts.todos(self.doc.apres).items():
                m.addAction(tr(nome), lambda c=chave: self.aplicar_layout(c))
        self.registrar_menu_dinamico(menu, preencher)

    def registrar_menu_blocos(self, menu: QMenu) -> None:
        """A menu with the ready-made blocks (the template's, if it has any)."""
        def preencher(m: QMenu) -> None:
            for chave, d in temas.blocos_de(self.doc.apres.tema).items():
                m.addAction(tr(d["nome"]), lambda c=chave: self.inserir_bloco(c))
        self.registrar_menu_dinamico(menu, preencher)

    def cortar_imagem_selecionada(self) -> bool:
        """Format ▸ Crop image: enters the crop mode of the selected image."""
        sel = [o for o in self.cena.objetos_selecionados() if o.tipo == "imagem"]
        if len(sel) != 1:
            self.statusBar().showMessage(tr("Selecione uma imagem para cortar (ou dê dois cliques nela)."), 6000)
            return False
        return self.cena.iniciar_corte(sel[0])

    def atualizar_estilo_do_slide(self, perguntar: bool = True) -> int:
        """Slide ▸ Update the layout with this slide's boxes: the title/body... of this slide (position, size, font,
        color) become the layout's look in the template. Then offers to redo the other slides with this layout."""
        if self.cena.modo_mestre:
            return 0
        self.cena.terminar_edicao()
        slide = self.cena.slide
        nome = slide.layout
        n = layouts.atualizar_estilo(self.doc, slide)
        if not n:
            self.statusBar().showMessage(tr("Este slide não tem um estilo do modelo para atualizar (escolha um em Estilo do slide)."), 7000)
            return 0
        outros = [s for s in self.doc.apres.slides if s is not slide and s.layout == nome]
        if outros and perguntar:
            r = QMessageBox.question(self, tr("Atualizar o estilo"),
                                     tr("O estilo foi atualizado ({n} caixa(s)).\n\nRefazer também os outros {m} slide(s) que usam "
                                        "esse estilo, para ficarem iguais?\n(As posições que você ajustou à mão nesses slides serão trocadas.)",
                                        n=n, m=len(outros)))
            if r == QMessageBox.Yes:
                self.doc.undo_stack.beginMacro(tr("Refazer slides com o estilo atualizado"))
                try:
                    for s in outros:
                        s.layout = ""
                        layouts.aplicar(self.doc, s, nome)
                finally:
                    self.doc.undo_stack.endMacro()
        self.statusBar().showMessage(tr("Estilo «{nome}» atualizado.", nome=self.doc.apres.estilos[nome].nome), 6000)
        return n

    def aplicar_layout(self, nome: str) -> None:
        if self.cena.modo_mestre:
            return
        self.cena.terminar_edicao()
        layouts.aplicar(self.doc, self.cena.slide, nome)
        self.cena.selecionar([])

    def _criar_botao_modelo(self) -> QToolButton:
        menu = QMenu(tr(self))
        menu.aboutToShow.connect(lambda: self._preencher_menu_modelos(menu))
        self.a_modelo = self._acao("modelo", tr("Modelo"), tr("Modelos: salvar a aparência atual ou aplicar um modelo"))
        bt = QToolButton()
        bt.setDefaultAction(self.a_modelo)
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.InstantPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    def _preencher_menu_modelos(self, menu: QMenu) -> None:
        menu.clear()
        menu.addAction(tr("Salvar a aparência atual como modelo…"), self.salvar_como_modelo)
        menu.addAction(tr("Aplicar modelo de um arquivo…"), self._aplicar_modelo_de_arquivo)
        menu.addSeparator()
        aplicar = menu.addMenu(tr("Aplicar modelo"))
        for nome, caminho in modelos.listar():
            aplicar.addAction(modelos.rotulo(nome), lambda c=caminho: self.aplicar_modelo(c))

    def salvar_como_modelo(self, nome: str | None = None) -> None:
        self.cena.terminar_edicao()
        if nome is None:
            nome, ok = QInputDialog.getText(self, tr("Salvar como modelo"), tr("Nome do modelo:"), text=self.nome_projeto())
            if not ok:
                return
        nome = nome.strip()
        if not nome:
            return
        try:
            c = modelos.salvar(self.doc.apres, nome)
        except modelos.ErroModelo as e:
            QMessageBox.critical(self, tr("Modelo"), str(e))
            return
        self.statusBar().showMessage(tr("Modelo salvo: {c}", c=c), 6000)

    def aplicar_modelo(self, caminho: str) -> bool:
        self.cena.terminar_edicao()
        try:
            dados = modelos.ler(caminho)
        except modelos.ErroModelo as e:
            QMessageBox.critical(self, tr("Modelo"), str(e))
            return False
        self.doc.aplicar_modelo(dados)
        return True

    def _aplicar_modelo_de_arquivo(self) -> None:
        c, _ = QFileDialog.getOpenFileName(self, tr("Aplicar modelo"), str(modelos.pasta()),
                                           f"Modelos (*{modelos.EXTENSAO})")
        if c:
            self.aplicar_modelo(c)

    def abrir_dialogo_numeracao(self) -> None:
        self.cena.terminar_edicao()
        dlg = DialogoNumeracao(self.doc.apres, self)
        if dlg.exec():
            self.doc.definir_numeracao(dlg.valores())

    def _alternar_mestre(self, ligado: bool = False) -> None:
        self.cena.definir_modo_mestre(bool(ligado))

    def _ao_modo_mestre_mudar(self, ligado: bool) -> None:
        self.a_mestre.setChecked(ligado)
        if ligado:
            self.statusBar().showMessage(tr("{descricao}. Clique em Mestre de novo ou escolha um slide para sair; no painel da "
                                            "direita dá para trocar o mestre em edição.",
                                            descricao=self.cena.descricao_do_mestre().capitalize()), 9000)

    def _ao_encerrar_apresentacao(self, indice: int) -> None:
        self._apresentacao = None
        self.doc.definir_atual(indice)           # back to editing the slide where the presentation stopped
        self.activateWindow()

    def _criar_barra(self) -> None:
        barra = QToolBar(tr("Principal"))
        barra.setMovable(False)
        barra.setIconSize(QSize(26, 26))
        barra.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        self.addToolBar(barra)
        self.barra = barra
        barra.addAction(self.a_novo_proj)
        self.bt_abrir = self._criar_botao_abrir()
        barra.addWidget(self.bt_abrir)
        self.bt_salvar = self._criar_botao_salvar()
        barra.addWidget(self.bt_salvar)
        for a in (self.a_salvar_como, self.a_pdf):
            barra.addAction(a)
        barra.addSeparator()
        barra.addAction(self.a_novo)
        self.bt_apresentar = self._criar_botao_apresentar()
        barra.addWidget(self.bt_apresentar)
        barra.addAction(self.a_tema_apres)
        barra.addAction(self.a_mestre)
        barra.addAction(self.a_numeracao)
        barra.addAction(self.a_animacoes)
        self.bt_layout = self._criar_botao_layout()
        barra.addWidget(self.bt_layout)
        self.bt_modelo = self._criar_botao_modelo()
        barra.addWidget(self.bt_modelo)
        barra.addSeparator()
        barra.addAction(self.a_desfazer)
        barra.addAction(self.a_refazer)
        barra.addSeparator()
        barra.addAction(self.ferramentas["selecionar"])
        barra.addAction(self.ferramentas["texto"])
        self.bt_forma = self._botao_menu(
            tr("Forma"), [self.ferramentas[f] for f in FORMAS_FECHADAS] + [None]
            + [(tr(g), [self.ferramentas[f] for f in fs]) for g, fs in GRUPOS_FORMAS]
            + [(tr("Chaves, colchetes e parênteses"), [self.ferramentas[f] for f in FORMAS_ABERTAS])])
        barra.addWidget(self.bt_forma)
        self.bt_linha = self._botao_menu(
            tr("Linha"), [self.ferramentas[f] for f in ("linha", "seta", "seta_dupla", "poligono", "curva")])
        barra.addWidget(self.bt_linha)
        self.bt_imagem = self._criar_botao_imagem()
        barra.addWidget(self.bt_imagem)
        self.bt_tabela = self._criar_botao_tabela()
        barra.addWidget(self.bt_tabela)
        self.bt_bloco = self._criar_botao_bloco()
        barra.addWidget(self.bt_bloco)
        barra.addAction(self.a_arquivos)
        barra.addSeparator()
        self.bt_organizar = self._criar_botao_organizar()
        barra.addWidget(self.bt_organizar)
        barra.addAction(self.a_duplicar)
        barra.addAction(self.a_excluir)
        espaco = QWidget()
        espaco.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        barra.addWidget(espaco)
        barra.addAction(self.a_ajuda)
        barra.addAction(self.a_tema)
        self.addToolBarBreak()
        self.barra_fmt = BarraFormatacao(self.doc, self.cena, self.visao)
        self.addToolBar(self.barra_fmt)

    def _botao_menu(self, texto: str, acoes: list) -> QToolButton:
        """Toolbar button with a menu: clicking uses the last option; the arrow opens the list."""
        menu = QMenu(tr(self))
        for a in acoes:
            if a is None:
                menu.addSeparator()
            elif isinstance(a, tuple):              # (title, [actions]) = submenu
                sub = menu.addMenu(a[0])
                for b in a[1]:
                    sub.addAction(b)
            else:
                menu.addAction(a)
        bt = QToolButton()
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.MenuButtonPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        bt.setDefaultAction(acoes[0])
        for a in acoes:                              # (the choice in a submenu also becomes the button's action)
            if isinstance(a, tuple):
                for b in a[1]:
                    b.triggered.connect(lambda _c=False, b=b: bt.setDefaultAction(b))
        bt.triggered.connect(bt.setDefaultAction)      # remembers the last choice
        return bt

    def _conferir_fontes_latex(self) -> None:
        """Registers in Qt the LaTeX fonts the document uses and asks MiKTeX for the missing ones."""
        usadas = [n for n in fontes_latex.usadas_em(self.doc.apres) if fontes_latex.no_catalogo(n)]
        for n in usadas:
            fontes.registrar_no_qt(n)
        falta = [n for n in fontes_latex.faltando(usadas) if n not in self._fontes_falharam]
        if falta:
            fontes.instalador().instalar(falta)

    def _fontes_comecaram(self, nomes: list) -> None:
        self.statusBar().showMessage(tr("Baixando a fonte {nome} do MiKTeX…", nome=", ".join(nomes)), 60000)

    def _fontes_terminaram(self, ok: bool, nomes: list, msg: str) -> None:
        if not ok:
            self._fontes_falharam.update(nomes)
            self.statusBar().showMessage(tr("Não foi possível instalar a fonte {nome} pelo MiKTeX.",
                                            nome=", ".join(nomes)), 12000)
            return
        self.statusBar().showMessage(tr("Fonte instalada: {nome}", nome=", ".join(nomes)), 6000)
        self.doc.textos.invalidar()
        for s in self.doc.apres.todos_os_slides():       # the LaTeX of the boxes changed: render again
            self.doc.atualizar_textos(s)
        self.cena.update()

    def _criar_barra_status(self) -> None:
        self.lbl_slide = QLabel()
        self.lbl_salvo = QLabel()
        self.controle_zoom = ControleZoom(self.visao)
        sb = self.statusBar()
        sb.addWidget(self.lbl_slide)
        sb.addPermanentWidget(self.lbl_salvo)
        self._atualizar_rotulo_salvo()
        sb.addPermanentWidget(self.controle_zoom)
        # zoom with the keyboard (works in the whole window)
        for nome, atalhos, slot in (
                ("Ajustar ao slide", ["Ctrl+0"], self.visao.ajustar),
                ("Aumentar zoom", ["Ctrl+=", "Ctrl++"], lambda: self.controle_zoom.passo(+1)),
                ("Diminuir zoom", ["Ctrl+-"], lambda: self.controle_zoom.passo(-1))):
            a = QAction(tr(nome), self)
            a.setShortcuts([QKeySequence(s) for s in atalhos])
            a.triggered.connect(slot)
            self.addAction(a)

    # --------------------------------------------------------- operations
    def _desfazer(self) -> None:
        ed = self.cena.editor
        (ed.document().undo if ed else self.doc.undo_stack.undo)()

    def _refazer(self) -> None:
        ed = self.cena.editor
        (ed.document().redo if ed else self.doc.undo_stack.redo)()

    def _atualizar_desfazer(self) -> None:
        # while typing, undo/redo apply to the text being edited
        try:
            editando = self.cena.editor is not None
            self.a_desfazer.setEnabled(editando or self.doc.undo_stack.canUndo())
            self.a_refazer.setEnabled(editando or self.doc.undo_stack.canRedo())
        except RuntimeError:   # window being closed: Qt objects already destroyed
            pass

    # ------------------------------------------------- images and PDF
    def _inserir_dialogo(self) -> None:
        pasta = self._cfg.value("pasta_imagens", "", type=str)
        caminhos, _ = QFileDialog.getOpenFileNames(
            self, tr("Inserir imagem ou PDF"), pasta,
            servico_imagens.filtro_dialogo() + ";;" + tr("Todos os arquivos (*)"))
        if caminhos:
            self._cfg.setValue("pasta_imagens", str(Path(caminhos[0]).parent))
            self._inserir_arquivos(caminhos)

    def _inserir_arquivos(self, caminhos: list, centro=None) -> None:
        self.cena.terminar_edicao()
        criados, ignorados = inserir.inserir_arquivos(self.doc, caminhos, centro,
                                                      pasta_projeto=self.garantir_pasta_projeto())
        self._selecionar_criados(criados)
        if ignorados:
            QMessageBox.warning(self, tr("Arquivos ignorados"),
                                tr("Não foi possível inserir:\n{lista}\n\nFormatos aceitos: PNG, JPG, GIF, BMP, WEBP, TIFF, SVG e PDF.",
                                   lista="\n".join(ignorados)))

    def _colar(self) -> None:
        if self.cena.editor is not None:    # typing a text: the editor handles Ctrl+V
            return
        if self.colar_objetos():            # objects copied with Ctrl+C in the program itself
            return
        mime = QApplication.clipboard().mimeData()
        criados = inserir.colar(self.doc, mime, pasta_projeto=self.garantir_pasta_projeto())
        if criados is None and mime.hasText() and mime.text().strip():     # plain text: becomes a new text box
            criados = [self._caixa_com_texto(mime.text())]
        self._selecionar_criados(criados or [])

    def mostrar_visao_grade(self, ligar: bool) -> None:
        """Grid view (all the slides; drag to reorder) in the place of the slide area, or back to the editor."""
        if ligar:
            self.cena.terminar_edicao()
        self.grade_slides.ativar(ligar)
        self.pilha_centro.setCurrentWidget(self.grade_slides if ligar else self.area_slide)
        if not ligar:
            self.visao.setFocus()

    def _abrir_da_grade(self, i: int) -> None:
        self.doc.definir_atual(i)
        self.a_visao_grade.setChecked(False)

    def _mostrar_reguas(self, ligar: bool) -> None:
        self.area_slide.mostrar_reguas(ligar)
        self._cfg.setValue("reguas", ligar)

    def registrar_menu_grade(self, menu) -> None:
        """View ▸ Grid: show, snap and spacing."""
        menu.addAction(self.a_grade)
        menu.addAction(self.a_grade_encaixe)
        menu.addSeparator()
        grupo = QActionGroup(menu)
        for passo in (10, 20, 40, 60):
            a = menu.addAction(tr("Espaçamento de {n} pt", n=passo))
            a.setCheckable(True)
            a.setChecked(abs(self.cena.grade_passo - passo) < 0.01)
            grupo.addAction(a)
            a.triggered.connect(lambda _c=False, n=passo: (self.cena.definir_grade(passo=n),
                                                            self._cfg.setValue("grade_passo", float(n))))

    def abrir_localizar(self) -> None:
        """Opens the "Find and replace" dialog; the text selected in the box being edited goes to the search field."""
        from .dialogo_localizar import DialogoLocalizar
        if self._localizar is None:
            self._localizar = DialogoLocalizar(self)
        ed = self.cena.editor
        sel = ed.textCursor().selectedText() if ed is not None else ""
        if sel and "\u2029" not in sel:
            self._localizar.ed_busca.setText(sel)
        self._localizar.show()
        self._localizar.raise_()
        self._localizar.activateWindow()
        self._localizar.ed_busca.setFocus()
        self._localizar.ed_busca.selectAll()

    def colar_sem_formatacao(self) -> None:
        """Ctrl+Shift+V: pastes only the text. Typing in a box: with the formatting at the cursor;
        otherwise: a new text box with the theme formatting."""
        texto = QApplication.clipboard().text()
        if self.cena.editor is not None:
            self.cena.editor.colar_sem_formatacao(texto)
            return
        if texto.strip():
            self._selecionar_criados([self._caixa_com_texto(texto)])
        else:
            self._colar()

    def _caixa_com_texto(self, texto: str):
        """New text box (theme formatting) with plain `texto`, in the middle of the current slide."""
        texto = texto.replace("\r\n", "\n").replace("\r", "\n").strip("\n")
        a = self.doc.apres
        largura = min(700.0, a.largura - 80)
        o = Objeto.novo("texto", (a.largura - largura) / 2, a.altura / 3, largura, tema=a.tema)
        o.props["paragrafos"] = T.paragrafos_de_texto(texto)
        o.h = max(o.h, editor_texto.altura_previa(o.props, largura))
        self.doc.adicionar_objetos(self.doc.slide_atual, [o], tr("Colar texto"))
        return o

    def _selecionar_criados(self, criados: list) -> None:
        no_slide = [o for o in criados if o in self.doc.slide_atual.objetos]
        if no_slide:
            self.cena.selecionar(no_slide)

    def _excluir_selecionados(self) -> None:
        self.doc.remover_objetos(self.cena.slide, self.cena.objetos_selecionados())

    def _duplicar_selecionados(self) -> None:
        sel = self.cena.objetos_selecionados()
        copias = O.copiar_objetos(sel, 20, 20)        # duplicated groups become new groups
        if copias:
            self.doc.adicionar_objetos(self.cena.slide, copias, tr("Duplicar"))
            self.cena.selecionar(copias)

    def _atualizar_estado_acoes(self) -> None:
        try:
            tem = bool(self.cena.selectedItems())
        except RuntimeError:   # window being closed
            return
        self.a_excluir.setEnabled(tem)
        self.a_duplicar.setEnabled(tem)
        self._atualizar_estado_organizar()

    def _atualizar_status(self, *_args) -> None:
        self.lbl_slide.setText(tr("Slide {v1} de {v2}", v1=self.doc.atual + 1, v2=len(self.doc.apres.slides)))

    # -------------------------------------------------------------- theme
    def _alternar_tema(self) -> None:
        self.escuro = not self.escuro
        self._cfg.setValue("tema_escuro", self.escuro)
        self._aplicar_tema()

    def _aplicar_tema(self) -> None:
        tema.aplicar_tema(QApplication.instance(), self.escuro)
        cor = tema.cor_icone(self.escuro)
        for nome, acao in self._icones.items():
            acao.setIcon(icone(nome, cor))
        self.barra_fmt.recolorir(cor)
        self.cena.cor_fundo = tema.cor_fundo_canvas(self.escuro)
        self.cena.update()
