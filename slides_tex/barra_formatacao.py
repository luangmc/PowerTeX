"""Text formatting bar (font, size, bold, color, alignment).

How it works:
- editing a text on the slide: applies to the selection (or to what is typed next);
- with a text box selected (not editing): applies to the whole text.
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QKeySequence
from PySide6.QtWidgets import QColorDialog, QComboBox, QMenu, QToolBar, QToolButton, QVBoxLayout, QWidget

from . import fontes, tabela
from . import texto_rico as T
from .canvas import CenaSlide, VisaoSlide
from .documento import Documento
from .icones import icone, icone_cor_texto
from .modelo import NOME_VALIN, VALIN, ajuste_de, tem_texto, valin_de
from .idioma import N_, tr

PASSO_TAMANHO = 1.0       # how much the small arrows change the font size (pt)
TAMANHOS = [8, 10, 12, 14, 16, 18, 20, 24, 28, 32, 36, 40, 48, 60, 72, 96, 120]
MAIS_FONTES = "Mais fontes…"


class BarraFormatacao(QToolBar):
    def __init__(self, doc: Documento, cena: CenaSlide, visao: VisaoSlide) -> None:
        super().__init__(tr("Formatação"))
        self.doc, self.cena, self.visao = doc, cena, visao
        self._atualizando = False
        self.cor_texto = QColor("#000000")
        self.cor_icone = QColor("#3c4043")
        self.setMovable(False)
        self.setIconSize(QSize(22, 22))

        # --- font and size
        self.cb_fonte = QComboBox()
        self.cb_fonte.setMinimumWidth(170)
        self.cb_fonte.setToolTip(tr("Fonte"))
        self.cb_tam = QComboBox()
        self.cb_tam.setEditable(True)
        self.cb_tam.setFixedWidth(68)
        self.cb_tam.setToolTip(tr("Tamanho da fonte (pt)"))
        self.cb_tam.addItems([str(t) for t in TAMANHOS])
        self.cb_tam.setInsertPolicy(QComboBox.NoInsert)
        self._recarregar_fontes()
        self.cb_fonte.activated.connect(self._fonte_escolhida)
        self.cb_tam.activated.connect(lambda _i: self._tamanho_digitado())
        self.cb_tam.lineEdit().editingFinished.connect(self._tamanho_digitado)
        self.addWidget(self.cb_fonte)
        self.addWidget(self.cb_tam)
        # small arrows next to the size: +1 / −1 pt (keeping the size differences inside the text)
        self.a_maior = QAction(tr("Aumentar o tamanho da fonte"), self)
        self.a_maior.setShortcuts([QKeySequence("Ctrl+Shift+."), QKeySequence("Ctrl+>")])
        self.a_maior.triggered.connect(lambda: self.mudar_tamanho(+PASSO_TAMANHO))
        self.a_menor = QAction(tr("Diminuir o tamanho da fonte"), self)
        self.a_menor.setShortcuts([QKeySequence("Ctrl+Shift+,"), QKeySequence("Ctrl+<")])
        self.a_menor.triggered.connect(lambda: self.mudar_tamanho(-PASSO_TAMANHO))
        setas = QWidget()
        ls = QVBoxLayout(setas)
        ls.setContentsMargins(1, 0, 0, 0)
        ls.setSpacing(0)
        self.bt_maior, self.bt_menor = QToolButton(), QToolButton()
        for bt, seta, acao, dica in ((self.bt_maior, Qt.UpArrow, self.a_maior, N_("Aumentar a fonte (Ctrl+Shift+.)")),
                                     (self.bt_menor, Qt.DownArrow, self.a_menor, N_("Diminuir a fonte (Ctrl+Shift+,)"))):
            bt.setArrowType(seta)
            bt.setFixedSize(18, 13)
            bt.setAutoRepeat(True)                    # holding the button keeps changing
            bt.setAutoRepeatDelay(400)
            bt.setAutoRepeatInterval(90)
            bt.setToolTip(tr(dica))
            bt.setFocusPolicy(Qt.NoFocus)             # does not take the focus away from the text being edited
            bt.clicked.connect(acao.trigger)
            ls.addWidget(bt)
        for a in (self.a_maior, self.a_menor):        # shortcuts work in the whole window (like Ctrl+B), also while editing text
            visao.addAction(a)
        self.addWidget(setas)
        self.addSeparator()

        # --- bold, italic, underline, color
        self.a_b = self._acao("negrito", tr("Negrito"), tr("Negrito"), "Ctrl+B", lambda: self._alternar("b"), True)
        self.a_i = self._acao("italico", tr("Itálico"), tr("Itálico"), "Ctrl+I", lambda: self._alternar("i"), True)
        self.a_u = self._acao("sublinhado", tr("Sublinhado"), tr("Sublinhado"), "Ctrl+U", lambda: self._alternar("u"), True)
        self.a_cor = QAction(tr("Cor do texto"), self)
        self.a_cor.setToolTip(tr("Cor do texto"))
        self.a_cor.triggered.connect(self._escolher_cor)
        self.a_sup = self._acao("sobrescrito", tr("Sobrescrito"), tr("Sobrescrito"), "Ctrl+.", lambda: self._alternar_pos("sup"), True)
        self.a_sub = self._acao("subscrito", tr("Subscrito"), tr("Subscrito"), "Ctrl+,", lambda: self._alternar_pos("sub"), True)
        for a in (self.a_b, self.a_i, self.a_u, self.a_sup, self.a_sub, self.a_cor):
            self.addAction(a)
        self.addSeparator()

        # --- alignment
        grupo = QActionGroup(self)
        self.a_alin = {}
        for chave, nome, atalho in (("e", N_("Alinhar à esquerda"), "Ctrl+Shift+L"),
                                    ("c", N_("Centralizar"), "Ctrl+Shift+E"),
                                    ("d", N_("Alinhar à direita"), "Ctrl+Shift+R"),
                                    ("j", N_("Justificar"), "Ctrl+Shift+J")):
            a = self._acao(f"alin_{chave}", tr(nome), tr(nome), atalho,
                           lambda c=chave: self._alinhar(c), True)
            grupo.addAction(a)
            self.a_alin[chave] = a
            self.addAction(a)
        self.addSeparator()

        # --- vertical alignment of the text in the box (top / middle / bottom)
        grupo_v = QActionGroup(self)
        self.a_valin = {}
        for chave, atalho in (("t", "Ctrl+Alt+Shift+T"), ("m", "Ctrl+Alt+Shift+M"), ("b", "Ctrl+Alt+Shift+B")):
            a = self._acao(f"valin_{chave}", tr(NOME_VALIN[chave]), tr("{nome} (na caixa de texto)", nome=tr(NOME_VALIN[chave])), atalho,
                           lambda c=chave: self._valinhar(c), True)
            grupo_v.addAction(a)
            self.a_valin[chave] = a
            self.addAction(a)
        self.addSeparator()

        # --- lists
        self.a_marc = self._acao("lista_marcadores", tr("Lista com marcadores"), tr("Lista com marcadores"),
                                 "Ctrl+Shift+8", lambda: self._lista("marcador"), True)
        self.a_num = self._acao("lista_numerada", tr("Lista numerada"), tr("Lista numerada"),
                                "Ctrl+Shift+7", lambda: self._lista("numero"), True)
        self.addAction(self.a_marc)
        self.addAction(self.a_num)

        # --- spacing: between lines and before/after the paragraph
        self.a_esp = self._acao("espacamento", tr("Espaçamento"), tr("Espaço entre linhas e entre parágrafos"),
                                "Ctrl+Alt+E", lambda: None)
        menu = self.montar_menu_espacamento(self)
        bt = QToolButton()
        bt.setDefaultAction(self.a_esp)
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.InstantPopup)
        self.addWidget(bt)

        self.recolorir(self.cor_icone)

        cena.selectionChanged.connect(self.atualizar)
        cena.edicao_mudou.connect(self.atualizar)
        cena.formato_mudou.connect(self.atualizar)
        doc.slide_mudou.connect(lambda _s: self.atualizar())
        self.atualizar()

    def _alvos(self, o) -> list[dict]:
        """Text properties to format: the object's own; in a table, those of the selected cells
        (Shift + click) or, with no cell selection, those of all cells."""
        if o.tipo != "tabela":
            return [o.props]
        item = self.cena._item_de(o)
        if item is not None and item.sel_celulas:
            return [o.props["celulas"][i] for i in tabela.celulas_da_faixa(o, item.sel_celulas)]
        return list(o.props["celulas"])

    # ----------------------------------------------------------------- creation
    def _acao(self, nome, texto, dica, atalho, slot, checavel=False) -> QAction:
        if not hasattr(self, "_acoes"):
            self._acoes: dict[str, QAction] = {}
        a = QAction(tr(texto), self)
        a.setToolTip(f"{tr(dica)} ({QKeySequence(atalho).toString()})")
        a.setShortcut(QKeySequence(atalho))
        a.setCheckable(checavel)
        a.triggered.connect(lambda _c=False: slot())
        self._acoes[nome] = a
        return a

    def recolorir(self, cor: QColor) -> None:
        self.cor_icone = cor
        for nome, a in self._acoes.items():
            a.setIcon(icone(nome, cor))
        self.a_cor.setIcon(icone_cor_texto(cor, self.cor_texto))

    def _recarregar_fontes(self, selecionar: str | None = None) -> None:
        self._atualizando = True
        self.cb_fonte.clear()
        self.cb_fonte.addItems(fontes.disponiveis())
        self.cb_fonte.insertSeparator(self.cb_fonte.count())
        self.cb_fonte.addItem(tr(MAIS_FONTES))
        if selecionar:
            self._mostrar_fonte(selecionar)
        self._atualizando = False

    def _mostrar_fonte(self, nome: str) -> None:
        i = self.cb_fonte.findText(nome)
        if i < 0:   # font that is not in the list (e.g. came from a file): show it anyway
            self.cb_fonte.insertItem(0, tr(nome))
            i = 0
        self.cb_fonte.setCurrentIndex(i)

    # ------------------------------------------------------------------ state
    def _textos(self):
        try:
            return [o for o in self.cena.objetos_selecionados() if tem_texto(o) or o.tipo == "tabela"]
        except RuntimeError:
            return []

    def atualizar(self) -> None:
        """Enables the bar and shows the current formatting of the text."""
        try:
            ed = self.cena.editor
            objs = self._textos()
            ativo = ed is not None or bool(objs)
            for w in (self.cb_fonte, self.cb_tam, *self._acoes.values(), self.a_cor, self.a_maior, self.a_menor,
                      self.bt_maior, self.bt_menor):
                w.setEnabled(ativo)
        except RuntimeError:   # window being closed
            return
        if not ativo:
            return
        self._atualizando = True
        try:
            if ed is not None:
                f = ed.formato_atual()
            else:
                p = self._alvos(objs[0])[0]
                f = {"b": T.todos_com(p, "b"), "i": T.todos_com(p, "i"), "u": T.todos_com(p, "u"),
                     "pos": next((v for v in ("sup", "sub") if T.todos_com(p, "pos", v)), None),
                     "cor": p.get("cor", T.COR_PADRAO), "fonte": p.get("fonte", T.FONTE_PADRAO),
                     "tam": float(p.get("tamanho", T.TAMANHO_PADRAO)), "alin": p.get("alin", "e"),
                     "lista": next((t for t in T.LISTAS if T.todos_lista(p, t)), None)}
            self.a_marc.setChecked(f["lista"] == "marcador")
            self.a_num.setChecked(f["lista"] == "numero")
            self.a_b.setChecked(f["b"])
            self.a_i.setChecked(f["i"])
            self.a_u.setChecked(f["u"])
            self.a_sup.setChecked(f.get("pos") == "sup")
            self.a_sub.setChecked(f.get("pos") == "sub")
            self.a_alin[f["alin"]].setChecked(True)
            alvo = objs[0] if objs else ed.obj
            self.a_valin[self._valin_atual(alvo)].setChecked(True)
            self._mostrar_fonte(f["fonte"])
            if not self.cb_tam.lineEdit().hasFocus():
                tam = f["tam"]
                self.cb_tam.setEditText(str(int(tam)) if abs(tam - int(tam)) < 0.01 else f"{tam:.1f}")
            self.cor_texto = QColor(f["cor"])
            self.a_cor.setIcon(icone_cor_texto(self.cor_icone, self.cor_texto))
        except RuntimeError:   # text editor destroyed while closing
            pass
        finally:
            self._atualizando = False

    # ---------------------------------------------------------------- apply
    def _aplicar(self, **kw) -> None:
        if self._atualizando:
            return
        if self.cena.editor is not None:
            self.cena.editor.aplicar(**kw)
        else:
            self._aplicar_global(**kw)
        self.visao.setFocus()   # gives the focus back to the slide (and to the text being edited)

    def _aplicar_global(self, **kw) -> None:
        objs = self._textos()
        if not objs:
            return
        antes = [o.estado() for o in objs]
        for o in objs:
            for pr in self._alvos(o):
                T.aplicar_formato_global(pr, **kw)
        self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs],
                                 tr("Formatar texto"), ("fmt", tuple(sorted(kw)), tuple(o.id for o in objs)))

    def _alternar(self, chave: str) -> None:
        marcado = {"b": self.a_b, "i": self.a_i, "u": self.a_u}[chave].isChecked()
        self._aplicar(**{chave: marcado})

    def _alternar_pos(self, pos: str) -> None:
        """Superscript/subscript: turns on `pos` (and turns off the other one) or goes back to normal."""
        a = self.a_sup if pos == "sup" else self.a_sub
        self._aplicar(pos=pos if a.isChecked() else None)

    def _alinhar(self, alin: str) -> None:
        if self._atualizando:
            return
        if self.cena.editor is not None:
            self.cena.editor.alinhar(alin)
        else:
            objs = self._textos()
            antes = [o.estado() for o in objs]
            for o in objs:
                for pr in self._alvos(o):
                    T.alinhar_tudo(pr, alin)
            self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs],
                                     tr("Alinhar texto"), ("alin", tuple(o.id for o in objs)))
        self.visao.setFocus()

    def _valin_atual(self, o) -> str:
        if o.tipo == "tabela":
            p = self._alvos(o)[0]
            return p.get("valin") if p.get("valin") in VALIN else (o.props.get("valin") if o.props.get("valin") in VALIN else "t")
        return valin_de(o)

    def _valinhar(self, valin: str) -> None:
        """Vertical alignment of the text (top / middle / bottom) in the box, shape or table cells.
        In a text box whose height follows the text there would be no difference: it switches to "Do not fit"
        (the height stays the same; drag the bottom handle to enlarge it)."""
        if self._atualizando:
            return
        objs = self._textos()
        if not objs:
            return
        antes = [o.estado() for o in objs]
        for o in objs:
            for pr in self._alvos(o):
                pr["valin"] = valin
            if o.tipo == "texto" and valin != "t" and ajuste_de(o) == "caixa":
                o.props["ajuste"] = "nenhum"
        self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs], tr("Alinhamento vertical"),
                                 ("valin", tuple(o.id for o in objs)))
        ed = self.cena.editor
        if ed is not None:                        # the text being edited follows at once
            ed.obj.props["valin"] = valin
            ed._reposicionar()
        self.atualizar()
        self.visao.setFocus()

    def _lista(self, tipo: str) -> None:
        """Turns the list on/off: in the paragraphs of the selection (editing) or in the whole box."""
        if self._atualizando:
            return
        if self.cena.editor is not None:
            self.cena.editor.alternar_lista(tipo)
        else:
            objs = self._textos()
            if objs:
                antes = [o.estado() for o in objs]
                for o in objs:
                    for pr in self._alvos(o):
                        T.alternar_lista_tudo(pr, tipo)
                self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs],
                                         tr("Lista"))           # no merging: each click is one undo step
        self.atualizar()
        self.visao.setFocus()

    def montar_menu_espacamento(self, pai) -> QMenu:
        """"Line spacing / before / after the paragraph" menu (used by the button and by the Format menu)."""
        menu = QMenu(tr(pai))
        m_linha = menu.addMenu(tr("Espaço entre linhas"))
        for v in (1.0, 1.15, 1.5, 2.0, 2.5):
            m_linha.addAction(tr("Simples") if v == 1.0 else f"{v:g}".replace(".", ","),
                              lambda v=v: self._espacamento(linha=v))
        m_antes = menu.addMenu(tr("Espaço antes do parágrafo"))
        m_depois = menu.addMenu(tr("Espaço depois do parágrafo"))
        for v in (0, 6, 12, 18, 24):
            m_antes.addAction(f"{v} pt", lambda v=v: self._espacamento(antes=float(v)))
            m_depois.addAction(f"{v} pt", lambda v=v: self._espacamento(depois=float(v)))
        menu.addSeparator()
        menu.addAction(tr("Recuo e listas…"), self.abrir_dialogo_recuo)
        return menu

    def abrir_dialogo_recuo(self) -> None:
        """Text indentation, bullet space and first-line indentation (paragraphs of the selection or whole box)."""
        from .dialogo_recuo import DialogoRecuo
        if self.cena.editor is not None:
            atuais = self.cena.editor.recuo_atual()
        else:
            objs = self._textos()
            if not objs:
                return
            atuais = T.recuo_de(self._alvos(objs[0])[0])
        dlg = DialogoRecuo(atuais, self)
        if dlg.exec():
            self._recuo(**dlg.valores())
        else:
            self.visao.setFocus()

    def _recuo(self, **valores) -> None:
        if self.cena.editor is not None:
            self.cena.editor.definir_recuo(**valores)
        else:
            objs = self._textos()
            if objs:
                antes = [o.estado() for o in objs]
                for o in objs:
                    for pr in self._alvos(o):
                        T.aplicar_recuo_tudo(pr, **valores)
                self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs], tr("Recuo"))
        self.visao.setFocus()

    def _espacamento(self, **valores) -> None:
        """Line spacing (`linha`: multiplier) and space `antes`/`depois` (before/after) the paragraph (pt)."""
        if self.cena.editor is not None:
            self.cena.editor.definir_espacamento(**valores)
        else:
            objs = self._textos()
            if objs:
                antes = [o.estado() for o in objs]
                for o in objs:
                    for pr in self._alvos(o):
                        T.aplicar_espacamento_tudo(pr, **valores)
                self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs], tr("Espaçamento"))
        self.visao.setFocus()

    def _fonte_escolhida(self, _i: int) -> None:
        if self._atualizando:
            return
        nome = self.cb_fonte.currentText()
        if nome in (MAIS_FONTES, tr(MAIS_FONTES)):
            dlg = fontes.DialogoFontes(self)
            if dlg.exec() and dlg.escolhida():
                nome = dlg.escolhida()
                fontes.adicionar_extra(nome)
                self._recarregar_fontes(nome)
            else:
                self.atualizar()
                self.visao.setFocus()
                return
        self._aplicar(fonte=nome)

    def _tamanho_digitado(self) -> None:
        if self._atualizando:
            return
        try:
            tam = float(self.cb_tam.currentText().replace(",", "."))
        except ValueError:
            self.atualizar()
            return
        if 1 <= tam <= 500:
            self._aplicar(tam=tam)

    def mudar_tamanho(self, delta: float) -> None:
        """Small arrows/shortcuts: increases or decreases by `delta` pt the text being edited (the selection) or, with boxes
        selected, their whole text (each piece changes by the same amount)."""
        if self.cena.editor is not None:
            self.cena.editor.mudar_tamanho(delta)
        else:
            objs = self._textos()
            if not objs:
                return
            antes = [o.estado() for o in objs]
            for o in objs:
                for pr in self._alvos(o):
                    T.mudar_tamanho_tudo(pr, delta)
            self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs], tr("Tamanho da fonte"),
                                     ("fmt_passo", tuple(o.id for o in objs)))
        self.atualizar()

    def _escolher_cor(self) -> None:
        cor = QColorDialog.getColor(self.cor_texto, self, tr("Cor do texto"))
        if cor.isValid():
            self.cor_texto = cor
            self.a_cor.setIcon(icone_cor_texto(self.cor_icone, cor))
            self._aplicar(cor=cor.name())
        else:
            self.visao.setFocus()
