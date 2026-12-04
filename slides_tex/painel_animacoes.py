""""Animations" panel: lists the animations of the current slide, in the
order they play, and edits the selected one (entrance/exit, effect, direction, start and duration).

Every change goes through `Documento.definir_animacoes` (undo/redo). Dragging an item of the list changes the order.
Clicking an item selects the object on the slide; while the panel is open the slide shows the click number of each
animated object (`CenaSlide.mostrar_rotulos_animacao`).
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (QAbstractItemView, QComboBox, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout,
                               QLabel, QListWidget, QListWidgetItem, QPushButton, QVBoxLayout, QWidget)

from . import animacoes as A
from . import texto_rico as T
from .canvas import CenaSlide
from .documento import Documento
from .modelo import Objeto, nome_do_objeto, tem_texto
from .idioma import N_, tr

PAPEL_INDICE = Qt.UserRole + 1      # index of the animation in slide.animacoes
LARGURA_PAINEL_ANIMACOES = 290      # width the panel opens with (px)


def nome_curto(o: Objeto, limite: int = 28) -> str:
    """Name of the object for the list: its kind and a bit of its text (or the image file name)."""
    nome = nome_do_objeto(o)
    trecho = ""
    if tem_texto(o):
        trecho = " ".join(T.texto_plano(o.props.get("paragrafos", [])).split())
    elif o.tipo == "imagem" and o.props.get("arquivo"):
        trecho = Path(o.props["arquivo"]).name
    elif o.tipo == "tabela":
        from . import tabela
        trecho = " ".join(" ".join(T.texto_plano(c.props["paragrafos"]).split()) for c in tabela.celulas(o)).strip()
    if trecho:
        if len(trecho) > limite:
            trecho = trecho[:limite - 1].rstrip() + "…"
        return f"{nome}: “{trecho}”"
    return nome


def rotulo_do_inicio(a: dict, etapa: int) -> str:
    if a["inicio"] == "clique":
        return tr("Clique {etapa}", etapa=etapa)
    if etapa == 0:
        return tr("Ao abrir o slide") if a["inicio"] == "com" else tr("Ao abrir (depois)")
    return tr("↳ Junto") if a["inicio"] == "com" else tr("↳ Depois")


class PainelAnimacoes(QWidget):
    testar_pedido = Signal()          # "Watch in presentation mode" button

    def __init__(self, doc: Documento, cena: CenaSlide) -> None:
        super().__init__()
        self.doc, self.cena = doc, cena
        self._atualizando = False
        self.setMinimumWidth(240)
        self.setMaximumWidth(460)

        self.titulo = QLabel()
        f = self.titulo.font()
        f.setBold(True)
        self.titulo.setFont(f)
        self.bt_adicionar = QPushButton(tr("+ Animar o objeto selecionado"))
        self.bt_adicionar.setToolTip(tr("Faz o objeto selecionado (ou os selecionados) aparecer num clique.\n"
                                     "Se ele já tem uma entrada, a nova animação é de saída."))
        self.bt_adicionar.clicked.connect(self.adicionar_para_selecao)

        self.lista = QListWidget()
        self.lista.setDragDropMode(QAbstractItemView.InternalMove)
        self.lista.setDefaultDropAction(Qt.MoveAction)
        self.lista.setSelectionMode(QAbstractItemView.SingleSelection)
        self.lista.setWordWrap(True)
        self.lista.setSpacing(2)
        self.lista.setToolTip(tr("Ordem em que as animações tocam. Arraste para mudar a ordem."))
        self.lista.currentRowChanged.connect(self._ao_escolher_linha)
        self.lista.model().rowsMoved.connect(lambda *_: QTimer.singleShot(0, self._ao_reordenar))
        self.vazio = QLabel(tr("Nenhuma animação neste slide.\n\nSelecione um objeto no slide e clique em "
                            "“+ Animar o objeto selecionado”."))
        self.vazio.setWordWrap(True)
        self.vazio.setAlignment(Qt.AlignCenter)
        self.vazio.setStyleSheet("color: gray;")

        # --- editing the selected animation
        self.g_edicao = QGroupBox(tr("Animação escolhida"))
        form = QFormLayout(self.g_edicao)
        self.cb_tipo = QComboBox()
        for k in A.TIPOS:
            self.cb_tipo.addItem(tr(A.NOME_TIPO[k]), k)
        self.cb_tipo.setToolTip(tr("Entrada: o objeto aparece. Saída: o objeto some."))
        self.cb_efeito = QComboBox()
        for k in A.EFEITOS:
            self.cb_efeito.addItem(tr(A.NOME_EFEITO[k]), k)
        self.cb_direcao = QComboBox()
        self.lbl_direcao = QLabel(tr("Direção"))
        self.cb_inicio = QComboBox()
        for k in A.INICIOS:
            self.cb_inicio.addItem(tr(A.NOME_INICIO[k]), k)
        self.cb_inicio.setToolTip(tr("Ao clicar: espera um clique.\nJunto com a anterior: no mesmo clique, ao mesmo tempo.\n"
                                  "Depois da anterior: no mesmo clique, quando a anterior terminar."))
        self.sp_duracao = QDoubleSpinBox()
        self.sp_duracao.setRange(0.1, A.DURACAO_MAX)
        self.sp_duracao.setSingleStep(0.1)
        self.sp_duracao.setDecimals(1)
        self.sp_duracao.setSuffix(" s")
        self.lbl_duracao = QLabel(tr("Duração"))
        form.addRow(tr("Tipo"), self.cb_tipo)
        form.addRow(tr("Efeito"), self.cb_efeito)
        form.addRow(self.lbl_direcao, self.cb_direcao)
        form.addRow(tr("Início"), self.cb_inicio)
        form.addRow(self.lbl_duracao, self.sp_duracao)
        self.cb_tipo.activated.connect(lambda _i: self._editar("tipo", self.cb_tipo.currentData()))
        self.cb_efeito.activated.connect(lambda _i: self._editar("efeito", self.cb_efeito.currentData()))
        self.cb_direcao.activated.connect(lambda _i: self._editar("direcao", self.cb_direcao.currentData()))
        self.cb_inicio.activated.connect(lambda _i: self._editar("inicio", self.cb_inicio.currentData()))
        self.sp_duracao.valueChanged.connect(lambda v: self._editar("duracao", round(float(v), 2), fundir=True))
        botoes = QWidget()
        lb = QHBoxLayout(botoes)
        lb.setContentsMargins(0, 0, 0, 0)
        self.bt_subir = QPushButton("↑")
        self.bt_descer = QPushButton("↓")
        self.bt_excluir = QPushButton(tr("Excluir"))
        self.bt_subir.setToolTip(tr("Tocar antes (sobe na lista)"))
        self.bt_descer.setToolTip(tr("Tocar depois (desce na lista)"))
        self.bt_excluir.setToolTip(tr("Tira esta animação (o objeto continua no slide)"))
        for b in (self.bt_subir, self.bt_descer):
            b.setFixedWidth(36)
        self.bt_subir.clicked.connect(lambda: self.mover(-1))
        self.bt_descer.clicked.connect(lambda: self.mover(+1))
        self.bt_excluir.clicked.connect(self.excluir)
        lb.addWidget(self.bt_subir)
        lb.addWidget(self.bt_descer)
        lb.addStretch(1)
        lb.addWidget(self.bt_excluir)
        form.addRow(tr(botoes))

        self.bt_testar = QPushButton(tr("▶  Ver no modo apresentação"))
        self.bt_testar.setToolTip(tr("Apresenta a partir deste slide para ver as animações (Esc volta)"))
        self.bt_testar.clicked.connect(self.testar_pedido)
        dica = QLabel(tr("No modo apresentação cada clique toca a próxima animação. No PDF você escolhe ao "
                      "exportar: uma página por clique (como no Beamer) ou só o slide completo."))
        dica.setWordWrap(True)
        dica.setStyleSheet("color: gray;")

        lay = QVBoxLayout(self)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.addWidget(self.titulo)
        lay.addWidget(self.bt_adicionar)
        lay.addWidget(self.lista, 1)
        lay.addWidget(self.vazio, 1)
        lay.addWidget(self.g_edicao)
        lay.addWidget(self.bt_testar)
        lay.addWidget(dica)

        doc.animacoes_mudaram.connect(self._ao_animacoes_mudarem)
        doc.slide_mudou.connect(self._ao_slide_mudar)
        doc.atual_mudou.connect(lambda _i: self.atualizar())
        doc.estrutura_mudou.connect(self.atualizar)
        cena.selectionChanged.connect(self._ao_mudar_selecao)
        cena.modo_mestre_mudou.connect(lambda _l: self.atualizar())
        self.atualizar()

    # ------------------------------------------------------------ queries
    @property
    def slide(self):
        return self.doc.slide_atual

    def _selecionados(self) -> list[Objeto]:
        try:
            return self.cena.objetos_selecionados()
        except RuntimeError:
            return []

    def _indice_atual(self) -> int | None:
        """Index (in slide.animacoes) of the animation selected in the list."""
        it = self.lista.currentItem()
        return None if it is None else it.data(PAPEL_INDICE)

    def _objetos(self) -> dict[str, Objeto]:
        return {o.id: o for o in self.slide.objetos}

    # ------------------------------------------------------------ showing
    def atualizar(self, escolher: int | None = None) -> None:
        """Rebuilds the list. `escolher` = index (in slide.animacoes) to keep selected."""
        if escolher is None:
            escolher = self._indice_atual()
        mestre = self.cena.modo_mestre
        slide = self.slide
        self._atualizando = True
        try:
            self.lista.clear()
            objs = self._objetos()
            visiveis = [(k, a) for k, a in enumerate(slide.animacoes) if a.get("obj") in objs]
            etapas = A.etapa_de_cada([a for _k, a in visiveis])
            for (k, a), etapa in zip(visiveis, etapas):
                texto = f"{rotulo_do_inicio(a, etapa)}  ·  {A.descricao(a)}\n{nome_curto(objs[a['obj']])}"
                it = QListWidgetItem(tr(texto))
                it.setData(PAPEL_INDICE, k)
                it.setToolTip(tr(texto))
                self.lista.addItem(it)
                if k == escolher:
                    self.lista.setCurrentItem(it)
            tem = bool(visiveis)
            self.lista.setVisible(tem)
            self.vazio.setVisible(not tem)
            n = A.numero_de_cliques(slide)
            if mestre:
                self.titulo.setText(tr("Animações não valem no slide mestre"))
            else:
                cliques = f" — {n} clique{'s' if n != 1 else ''}" if tem else ""
                self.titulo.setText(tr("Animações do slide {v1}{cliques}", v1=self.doc.atual + 1, cliques=cliques))
            self.lista.setEnabled(not mestre)
        finally:
            self._atualizando = False
        self._mostrar_edicao()
        self._atualizar_botao_adicionar()

    def _atualizar_botao_adicionar(self) -> None:
        sel = self._selecionados()
        self.bt_adicionar.setEnabled(bool(sel) and not self.cena.modo_mestre)
        self.bt_adicionar.setText(tr("+ Animar os objetos selecionados") if len(sel) > 1 else tr("+ Animar o objeto selecionado"))

    def _mostrar_edicao(self) -> None:
        k = self._indice_atual()
        a = self.slide.animacoes[k] if k is not None and k < len(self.slide.animacoes) else None
        self.g_edicao.setEnabled(a is not None)
        if a is None:
            return
        self._atualizando = True
        try:
            self.cb_tipo.setCurrentIndex(self.cb_tipo.findData(a["tipo"]))
            self.cb_efeito.setCurrentIndex(self.cb_efeito.findData(a["efeito"]))
            nomes = A.NOME_DIRECAO_ENTRADA if a["tipo"] == "entrada" else A.NOME_DIRECAO_SAIDA
            self.cb_direcao.clear()
            for d in A.DIRECOES:
                nome = tr(nomes[d])
                self.cb_direcao.addItem(nome[:1].upper() + nome[1:], d)
            self.cb_direcao.setCurrentIndex(self.cb_direcao.findData(a.get("direcao", "esquerda")))
            deslizar = a["efeito"] == "deslizar"
            self.cb_direcao.setVisible(deslizar)
            self.lbl_direcao.setVisible(deslizar)
            self.cb_inicio.setCurrentIndex(self.cb_inicio.findData(a["inicio"]))
            instantaneo = a["efeito"] == "aparecer"
            self.sp_duracao.setValue(float(a.get("duracao", A.DURACAO_PADRAO)) or A.DURACAO_PADRAO)
            self.sp_duracao.setEnabled(not instantaneo)
            self.lbl_duracao.setEnabled(not instantaneo)
            self.sp_duracao.setToolTip(tr("“Aparecer” é instantâneo") if instantaneo else tr("Quanto tempo o efeito leva"))
            linha = self.lista.currentRow()
            self.bt_subir.setEnabled(linha > 0)
            self.bt_descer.setEnabled(0 <= linha < self.lista.count() - 1)
        finally:
            self._atualizando = False

    # ------------------------------------------------------------ signals
    def _ao_animacoes_mudarem(self, slide) -> None:
        if slide is self.slide:
            self.atualizar()

    def _ao_slide_mudar(self, slide) -> None:
        if slide is self.slide:          # object deleted/restored or text changed: names and list
            self.atualizar()

    def _ao_escolher_linha(self, _linha: int) -> None:
        if self._atualizando:
            return
        self._mostrar_edicao()
        k = self._indice_atual()
        if k is None:
            return
        o = self._objetos().get(self.slide.animacoes[k]["obj"])
        if o is not None and [x.id for x in self._selecionados()] != [o.id]:
            self._atualizando = True
            try:
                self.cena.selecionar([o])
            finally:
                self._atualizando = False

    def _ao_mudar_selecao(self) -> None:
        self._atualizar_botao_adicionar()
        if self._atualizando:
            return
        sel = {o.id for o in self._selecionados()}
        k = self._indice_atual()
        if not sel or (k is not None and k < len(self.slide.animacoes) and self.slide.animacoes[k]["obj"] in sel):
            return
        for i in range(self.lista.count()):              # selects the first animation of the object clicked on the slide
            it = self.lista.item(i)
            if self.slide.animacoes[it.data(PAPEL_INDICE)]["obj"] in sel:
                self._atualizando = True
                try:
                    self.lista.setCurrentItem(it)
                finally:
                    self._atualizando = False
                self._mostrar_edicao()
                return

    # ------------------------------------------------------------ editing
    def adicionar_para_selecao(self) -> int:
        """Animates the selected objects (the first on a new click, the others together with it). Returns how many."""
        if self.cena.modo_mestre:
            return 0
        sel = self._selecionados()
        if not sel:
            return 0
        self.cena.terminar_edicao()
        slide = self.slide
        lista = [dict(a) for a in slide.animacoes]
        validas = A.validas(slide)
        for n, o in enumerate(sel):
            ja_entra = any(a["obj"] == o.id and a["tipo"] == "entrada" for a in validas)
            lista.append(A.nova(o.id, tipo="saida" if ja_entra else "entrada",
                                inicio="clique" if n == 0 else "com"))
        texto = N_("Adicionar animação") if len(sel) == 1 else N_("Adicionar animações")
        self.doc.definir_animacoes(slide, lista, tr(texto))
        self.atualizar(escolher=len(lista) - len(sel))
        return len(sel)

    def _editar(self, campo: str, valor, fundir: bool = False) -> None:
        if self._atualizando:
            return
        k = self._indice_atual()
        if k is None:
            return
        lista = [dict(a) for a in self.slide.animacoes]
        if lista[k].get(campo) == valor:
            return
        lista[k][campo] = valor
        if campo == "efeito" and valor != "aparecer" and not lista[k].get("duracao"):
            lista[k]["duracao"] = A.DURACAO_PADRAO
        nomes = {"tipo": N_("Tipo da animação"), "efeito": N_("Efeito da animação"), "direcao": N_("Direção da animação"),
                 "inicio": N_("Início da animação"), "duracao": N_("Duração da animação")}
        self.doc.definir_animacoes(self.slide, lista, tr(nomes[campo]), (campo, k) if fundir else None)

    def mover(self, passo: int) -> None:
        """Moves the selected animation up (-1) or down (+1) in the order (among those shown in the list)."""
        linha = self.lista.currentRow()
        alvo = linha + passo
        if linha < 0 or not 0 <= alvo < self.lista.count():
            return
        ordem = [self.lista.item(i).data(PAPEL_INDICE) for i in range(self.lista.count())]
        ordem[linha], ordem[alvo] = ordem[alvo], ordem[linha]
        self._aplicar_ordem(ordem, escolher_original=ordem[alvo])

    def _ao_reordenar(self) -> None:
        """The list was reordered by dragging an item."""
        ordem = [self.lista.item(i).data(PAPEL_INDICE) for i in range(self.lista.count())]
        k = self._indice_atual()
        self._aplicar_ordem(ordem, escolher_original=k)

    def _aplicar_ordem(self, ordem: list[int], escolher_original: int | None) -> None:
        anims = self.slide.animacoes
        resto = [k for k in range(len(anims)) if k not in ordem]     # (of deleted objects: they stay at the end)
        nova_ordem = ordem + resto
        lista = [dict(anims[k]) for k in nova_ordem]
        self.doc.definir_animacoes(self.slide, lista, tr("Mudar a ordem das animações"))
        self.atualizar(escolher=nova_ordem.index(escolher_original) if escolher_original in nova_ordem else None)

    def excluir(self) -> None:
        k = self._indice_atual()
        if k is None:
            return
        linha = self.lista.currentRow()
        lista = [dict(a) for i, a in enumerate(self.slide.animacoes) if i != k]
        self.doc.definir_animacoes(self.slide, lista, tr("Excluir animação"))
        if self.lista.count():
            self.lista.setCurrentRow(min(linha, self.lista.count() - 1))
