"""Actions on the selected objects: copy/paste, group, layers, align, distribute."""

from __future__ import annotations

from PySide6.QtCore import QMimeData, Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import QApplication, QMenu, QToolButton

from . import organizar as O
from . import servico_texto, tabela
from .modelo import AJUSTES, NOME_AJUSTE, ajuste_de, novo_id, tem_texto, travado
from .idioma import N_, tr
from .idioma import N_

NOMES_ALINHAR = {"esquerda": N_("Alinhar à esquerda"), "centro": N_("Centralizar na horizontal"),
                 "direita": N_("Alinhar à direita"), "topo": N_("Alinhar ao topo"),
                 "meio": N_("Centralizar na vertical"), "base": N_("Alinhar à base")}
PASSO_COLAR = 20.0   # offset of each repeated paste, so everything does not pile up


class AcoesObjetos:
    """Mixin of JanelaPrincipal (uses self.doc, self.cena, self.visao, self._cfg)."""

    # ---------------------------------------------------------------- creation
    def _acao_objeto(self, texto: str, atalho, slot, checavel: bool = False) -> QAction:
        """Action without an icon, valid only with the focus on the slide (not while typing in the fields)."""
        a = QAction(tr(texto), self)
        if atalho:
            a.setShortcut(QKeySequence(atalho))
        a.setCheckable(checavel)
        a.setShortcutContext(Qt.WidgetShortcut)
        a.triggered.connect(lambda _c=False: slot())
        self.visao.addAction(a)
        return a

    def _criar_acoes_objetos(self) -> None:
        self._ult_colado: str | None = None
        self._n_colagens = 0
        self._slide_copiado: str | None = None
        self._slide_ult_colagem: str | None = None
        self._geometria_copiada: tuple[float, float, float, float] | None = None      # (x, y, width, height)
        ao = self._acao_objeto
        self.a_copiar = ao(tr("Copiar"), QKeySequence.Copy, self.copiar_objetos)
        self.a_recortar = ao(tr("Recortar"), QKeySequence.Cut, self.recortar_objetos)
        self.a_sel_tudo = ao(tr("Selecionar tudo"), QKeySequence.SelectAll, self.selecionar_tudo)
        self.a_link = ao(tr("Link…"), "Ctrl+K", self.inserir_link)         # (also works with the text being edited)
        self.a_copiar_geom = ao(tr("Copiar posição e tamanho"), "Ctrl+Alt+C", self.copiar_geometria)
        self.a_colar_geom = ao(tr("Colar posição e tamanho"), "Ctrl+Alt+V", self.colar_geometria)
        self.propriedades.bt_copiar_geom.clicked.connect(lambda _c=False: self.copiar_geometria())
        self.propriedades.bt_colar_geom.clicked.connect(lambda _c=False: self.colar_geometria())
        self.a_agrupar = ao(tr("Agrupar"), "Ctrl+G", self.agrupar)
        self.a_desagrupar = ao(tr("Desagrupar"), "Ctrl+Shift+G", self.desagrupar)
        self.a_ordem = {
            "frente": ao(tr("Trazer para a frente"), "Ctrl+Shift+PgUp", lambda: self.ordenar("frente")),
            "avancar": ao(tr("Avançar um nível"), "Ctrl+PgUp", lambda: self.ordenar("avancar")),
            "recuar": ao(tr("Recuar um nível"), "Ctrl+PgDown", lambda: self.ordenar("recuar")),
            "tras": ao(tr("Enviar para trás"), "Ctrl+Shift+PgDown", lambda: self.ordenar("tras")),
        }
        self.a_alinhar = {m: ao(tr(NOMES_ALINHAR[m]), None, lambda m=m: self.alinhar(m))
                          for m in O.MODOS_ALINHAR}
        self.a_distribuir = {
            "h": ao(tr("Distribuir na horizontal"), None, lambda: self.distribuir("h")),
            "v": ao(tr("Distribuir na vertical"), None, lambda: self.distribuir("v")),
        }
        self.a_espelhar = {
            "h": ao(tr("Espelhar na horizontal"), None, lambda: self.espelhar("h")),
            "v": ao(tr("Espelhar na vertical"), None, lambda: self.espelhar("v")),
        }
        self.propriedades.bt_espelhar_h.clicked.connect(lambda _c=False: self.espelhar("h"))
        self.a_travar = ao(tr("Travar posição e tamanho"), "Ctrl+Alt+L", self.alternar_trava, checavel=True)
        self.propriedades.ck_travar.toggled.connect(lambda v: self.travar(v) if not self.propriedades._atualizando else None)
        self.propriedades.bt_espelhar_v.clicked.connect(lambda _c=False: self.espelhar("v"))
        self.a_guias = ao(tr("Guias inteligentes"), None, self._alternar_guias, checavel=True)
        guias = self._cfg.value("guias_inteligentes", True, type=bool)
        self.a_guias.setChecked(guias)
        self.cena.guias_ativas = guias
        # right-click menu
        self.visao.setContextMenuPolicy(Qt.CustomContextMenu)
        self.visao.customContextMenuRequested.connect(self._abrir_menu_contexto)

    def _criar_botao_organizar(self) -> QToolButton:
        """"Arrange" button of the toolbar, with the menu of layers, align, distribute and group."""
        menu = QMenu(tr(self))
        menu.addAction(self.a_agrupar)
        menu.addAction(self.a_desagrupar)
        menu.addSeparator()
        ordem = menu.addMenu(tr("Ordem"))
        for a in self.a_ordem.values():
            ordem.addAction(a)
        alinhar = menu.addMenu(tr("Alinhar"))
        for a in self.a_alinhar.values():
            alinhar.addAction(a)
        dist = menu.addMenu(tr("Distribuir"))
        for a in self.a_distribuir.values():
            dist.addAction(a)
        girar = menu.addMenu(tr("Espelhar"))
        for a in self.a_espelhar.values():
            girar.addAction(a)
        menu.addAction(self.a_travar)
        menu.addSeparator()
        menu.addAction(self.a_guias)
        acao = self._acao("organizar", tr("Organizar"), tr("Agrupar, ordem das camadas, alinhar e distribuir"))
        bt = QToolButton()
        bt.setDefaultAction(acao)            # gives the icon (which changes color with the theme) and the text
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.InstantPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    # ------------------------------------------------- right-click menu
    def montar_menu_contexto(self, pos) -> QMenu | None:
        """Menu for the point `pos` (in the slide area). Clicking an object not yet selected selects it.
        None while a text is being edited."""
        if self.cena.editor is not None:
            return None
        item = self.visao.itemAt(pos)
        while item is not None and not hasattr(item, "obj"):
            item = item.parentItem()
        if item is not None and getattr(item, "obj", None) in self.cena.slide.objetos                 and not item.isSelected():
            self.cena.selecionar([item.obj])
        sel = self.cena.objetos_selecionados()
        menu = QMenu(tr(self))
        celula = None
        if len(sel) == 1 and sel[0].tipo == "tabela" and item is not None:      # cell under the click
            local = item.mapFromScene(self.visao.mapToScene(pos))
            celula = tabela.celula_em(sel[0], servico_texto.alturas_da_tabela(sel[0]), local.x(), local.y())
        if not sel:                                         # clicked on empty space
            menu.addAction(tr("Colar"), self._colar, QKeySequence.Paste)
            menu.addAction(self.a_sel_tudo)
            menu.addSeparator()
            menu.addAction(tr("Novo slide"), self.doc.novo_slide)
            return menu
        if celula is not None:
            tab = sel[0]
            r, c = celula
            faixa = getattr(item, "sel_celulas", None)
            if faixa and len(tabela.celulas_da_faixa(tab, faixa)) > 1:
                menu.addAction(tr("Mesclar as células selecionadas"), lambda: self._mudar_tabela(
                    tab, lambda o: tabela.mesclar_faixa(o, *faixa), tr("Mesclar células")))
            for texto, direcao in ((N_("Mesclar com a célula da direita"), "direita"), (N_("Mesclar com a célula de baixo"), "baixo")):
                ok = tabela.mesclar(tab.duplicar(), r, c, direcao)               # only checks whether it is possible
                menu.addAction(tr(texto), lambda d=direcao: self._mudar_tabela(tab, lambda o: tabela.mesclar(o, r, c, d), tr("Mesclar células"))
                               ).setEnabled(ok)
            menu.addAction(tr("Separar células"), lambda: self._mudar_tabela(tab, lambda o: tabela.separar(o, r, c), tr("Separar células"))
                           ).setEnabled(tabela.mescla_de(tab, r, c) is not None)
            menu.addSeparator()
            for texto, f in ((N_("Inserir linha acima"), lambda o: tabela.inserir_linha(o, r)),
                             (N_("Inserir linha abaixo"), lambda o: tabela.inserir_linha(o, r + 1)),
                             (N_("Inserir coluna à esquerda"), lambda o: tabela.inserir_coluna(o, c)),
                             (N_("Inserir coluna à direita"), lambda o: tabela.inserir_coluna(o, c + 1))):
                menu.addAction(tr(texto), lambda f=f, t=texto: self._mudar_tabela(tab, f, tr(t)))
            menu.addAction(tr("Excluir a linha"), lambda: self._mudar_tabela(tab, lambda o: tabela.excluir_linha(o, r), tr("Excluir linha"))
                           ).setEnabled(tabela.n_linhas(tab) > 1)
            menu.addAction(tr("Excluir a coluna"), lambda: self._mudar_tabela(tab, lambda o: tabela.excluir_coluna(o, c), tr("Excluir coluna"))
                           ).setEnabled(tabela.n_colunas(tab) > 1)
            menu.addSeparator()
        menu.addAction(self.a_recortar)
        menu.addAction(self.a_copiar)
        menu.addAction(tr("Colar"), self._colar, QKeySequence.Paste)
        menu.addAction(self.a_colar_simples)
        menu.addAction(self.a_duplicar)
        menu.addAction(self.a_excluir)
        menu.addSeparator()
        ordem = menu.addMenu(tr("Ordem"))
        for a in self.a_ordem.values():
            ordem.addAction(a)
        menu.addAction(self.a_agrupar)
        menu.addAction(self.a_desagrupar)
        alinhar = menu.addMenu(tr("Alinhar"))
        for a in self.a_alinhar.values():
            alinhar.addAction(a)
        espelhar = menu.addMenu(tr("Espelhar"))
        for a in self.a_espelhar.values():
            espelhar.addAction(a)
        self.a_travar.setChecked(all(travado(o) for o in sel))
        menu.addAction(self.a_travar)
        menu.addAction(self.a_copiar_geom)
        menu.addAction(self.a_colar_geom)
        if len([o for o in sel if tem_texto(o)]) == len(sel):          # text and shapes
            menu.addSeparator()
            sub = menu.addMenu(tr("Ajuste do texto"))
            atual = ajuste_de(sel[0])
            for chave in AJUSTES:
                a = sub.addAction(tr(NOME_AJUSTE[chave]))
                a.setCheckable(True)
                a.setChecked(chave == atual)
                a.triggered.connect(lambda _c=False, c=chave: self.propriedades._editar_prop(
                    "ajuste", c, ("texto", "forma")))
        if len(sel) == 1 and sel[0].tipo == "imagem":
            menu.addSeparator()
            menu.addAction(tr("Trocar arquivo…"), self.propriedades._trocar_arquivo)
            menu.addAction(tr("Recarregar do disco"), self.propriedades._recarregar_arquivo)
            menu.addAction(tr("Mostrar na pasta"), self.propriedades._mostrar_na_pasta)
        return menu

    def _mudar_tabela(self, tab, mudar, texto: str) -> None:
        antes = tab.estado()
        mudar(tab)
        self.doc.alterar_objetos(self.cena.slide, [tab], [antes], [tab.estado()], tr(texto))

    def _abrir_menu_contexto(self, pos) -> None:
        menu = self.montar_menu_contexto(pos)
        if menu is not None:
            menu.exec(self.visao.viewport().mapToGlobal(pos))

    def _atualizar_estado_organizar(self) -> None:
        try:
            sel = self.cena.objetos_selecionados()
        except RuntimeError:
            return
        unidades = O.unidades(sel)
        self.a_copiar.setEnabled(bool(sel))
        self.a_recortar.setEnabled(bool(sel))
        pode_copiar, pode_colar = len(sel) == 1, bool(sel) and self._geometria_copiada is not None
        for w in (self.a_copiar_geom, self.propriedades.bt_copiar_geom):
            w.setEnabled(pode_copiar)
        for w in (self.a_colar_geom, self.propriedades.bt_colar_geom):
            w.setEnabled(pode_colar)
        self.a_agrupar.setEnabled(len(sel) >= 2 and len(unidades) >= 2)
        self.a_desagrupar.setEnabled(any(O.grupo_de(o) for o in sel))
        for a in self.a_ordem.values():
            a.setEnabled(bool(sel))
        for a in self.a_alinhar.values():
            a.setEnabled(bool(sel))
        for a in self.a_distribuir.values():
            a.setEnabled(len(unidades) >= 3)

    # --------------------------------------------------- copy, cut and paste
    def copiar_objetos(self) -> None:
        sel = self.cena.objetos_selecionados()
        if not sel:
            return
        mime = QMimeData()
        mime.setData(O.FORMATO_MIME, O.serializar(sel).encode("utf-8"))
        QApplication.clipboard().setMimeData(mime)
        self._slide_copiado = self.cena.slide.id
        self._ult_colado, self._n_colagens = None, 0

    def recortar_objetos(self) -> None:
        sel = self.cena.objetos_selecionados()
        if sel:
            self.copiar_objetos()
            self.doc.remover_objetos(self.cena.slide, sel)

    def colar_objetos(self) -> bool:
        """Pastes objects copied with Ctrl+C. False if the clipboard has no objects."""
        mime = QApplication.clipboard().mimeData()
        if mime is None or not mime.hasFormat(O.FORMATO_MIME):
            return False
        texto = bytes(mime.data(O.FORMATO_MIME)).decode("utf-8")
        try:
            originais = O.desserializar(texto)
        except (ValueError, KeyError, TypeError):
            return False
        # repeated pastes of the same content on the same slide move away in a cascade;
        # changing slides (or copying something new) starts over
        if texto == self._ult_colado and self.cena.slide.id == self._slide_ult_colagem:
            self._n_colagens += 1
        else:
            self._ult_colado, self._n_colagens = texto, 0
        self._slide_ult_colagem = self.cena.slide.id
        mesmo_slide = self.cena.slide.id == self._slide_copiado
        d = PASSO_COLAR * (self._n_colagens + (1 if mesmo_slide else 0))
        copias = O.colar_copias(originais, d, d)
        self.doc.adicionar_objetos(self.cena.slide, copias, tr("Colar"))
        self.cena.selecionar(copias)
        return True

    # ------------------------------------------------ copy and paste position and size
    def copiar_geometria(self) -> bool:
        """Keeps x, y, width and height of the selected object (only one) to paste into others."""
        sel = self.cena.objetos_selecionados()
        if self.cena.editor is not None or len(sel) != 1:
            self.statusBar().showMessage(tr("Selecione um único objeto para copiar a posição e o tamanho."), 5000)
            return False
        o = sel[0]
        self._geometria_copiada = (o.x, o.y, o.w, o.h)
        self._atualizar_estado_organizar()
        self.statusBar().showMessage(tr("Posição e tamanho copiados: ({x:.1f}, {y:.1f}) pt, {w:.1f} × {h:.1f} pt. "
                                        "Selecione outro objeto e use Colar posição e tamanho.", x=o.x, y=o.y, w=o.w, h=o.h),
                                     7000)
        return True

    def colar_geometria(self) -> bool:
        """Applies the copied position and size to the selected objects (one undo step). Tables only change position
        (their height follows the content)."""
        sel = [o for o in self.cena.objetos_selecionados() if not travado(o)]
        if self.cena.editor is not None or not sel or self._geometria_copiada is None:
            return False
        x, y, w, h = self._geometria_copiada

        def aplicar(o) -> None:
            o.x, o.y = x, y
            if o.tipo != "tabela":
                o.w, o.h = w, h
        self._mudar(sel, aplicar, tr("Colar posição e tamanho"))
        self.statusBar().showMessage(tr("Posição e tamanho colados em {v1} objeto(s).", v1=len(sel)), 5000)
        return True

    def selecionar_tudo(self) -> None:
        self.cena.selecionar(list(self.cena.slide.objetos))

    # ------------------------------------------------------------------ groups
    def _mudar(self, objs: list, mudar, texto: str, chave=None) -> None:
        if not objs:
            return
        antes = [o.estado() for o in objs]
        for o in objs:
            mudar(o)
        self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs], tr(texto), chave)

    def agrupar(self) -> None:
        sel = self.cena.objetos_selecionados()
        if len(O.unidades(sel)) < 2:
            return
        gid = novo_id()
        self._mudar(sel, lambda o: o.props.__setitem__("grupo", gid), tr("Agrupar"))
        self.cena.selecionar(sel)

    def desagrupar(self) -> None:
        sel = [o for o in self.cena.objetos_selecionados() if O.grupo_de(o)]
        self._mudar(sel, lambda o: o.props.pop("grupo", None), tr("Desagrupar"))

    # ----------------------------------------------------- layers and alignment
    def ordenar(self, modo: str) -> None:
        sel = self.cena.objetos_selecionados()
        if not sel:
            return
        nova = O.reordenar(self.cena.slide.objetos, sel, modo)
        nome = {"frente": N_("Trazer para a frente"), "tras": N_("Enviar para trás"),
                "avancar": N_("Avançar um nível"), "recuar": N_("Recuar um nível")}[modo]
        self.doc.reordenar_objetos(self.cena.slide, nova, tr(nome))

    def _aplicar_deslocamentos(self, desloc: dict, texto: str) -> None:
        sel = [o for o in self.cena.objetos_selecionados() if desloc.get(o.id, (0, 0)) != (0, 0) and not travado(o)]

        def mover(o):
            dx, dy = desloc[o.id]
            o.x += dx
            o.y += dy
        self._mudar(sel, mover, tr(texto))

    def alinhar(self, modo: str) -> None:
        a = self.doc.apres
        sel = self.cena.objetos_selecionados()
        if sel:
            self._aplicar_deslocamentos(O.alinhar(sel, modo, (0.0, 0.0, a.largura, a.altura)),
                                        tr(NOMES_ALINHAR[modo]))

    def travar(self, ligar: bool) -> None:
        """Locks (or unlocks) the position and size of the selected objects."""
        sel = [o for o in self.cena.objetos_selecionados() if travado(o) != ligar]
        if not sel:
            return

        def mudar(o) -> None:
            if ligar:
                o.props["travado"] = True
            else:
                o.props.pop("travado", None)
        self._mudar(sel, mudar, tr("Travar") if ligar else tr("Destravar"))
        self.cena.selecionar(self.cena.objetos_selecionados())       # redraws handles/frame

    def alternar_trava(self) -> None:
        sel = self.cena.objetos_selecionados()
        if sel:
            self.travar(not all(travado(o) for o in sel))

    def espelhar(self, eixo: str) -> None:
        """Flips the selection horizontally ("h") or vertically ("v"), as a whole (locked objects stay)."""
        sel = [o for o in self.cena.objetos_selecionados() if not travado(o)]
        if not sel:
            return
        antes = [o.estado() for o in sel]
        O.espelhar(sel, eixo)
        self.doc.alterar_objetos(self.cena.slide, sel, antes, [o.estado() for o in sel],
                                 tr("Espelhar na horizontal") if eixo == "h" else tr("Espelhar na vertical"))

    def distribuir(self, eixo: str) -> None:
        sel = self.cena.objetos_selecionados()
        if sel:
            self._aplicar_deslocamentos(O.distribuir(sel, eixo),
                                        tr("Distribuir na horizontal") if eixo == "h" else tr("Distribuir na vertical"))

    def _alternar_guias(self) -> None:
        self.cena.guias_ativas = self.a_guias.isChecked()
        self._cfg.setValue("guias_inteligentes", self.a_guias.isChecked())
