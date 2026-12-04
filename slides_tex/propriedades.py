"""Properties panel of the selected object (right column)."""

from __future__ import annotations

import math
import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog,
                               QFormLayout, QFrame, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSpinBox, QVBoxLayout,
                               QWidget)

from . import elementos_auto, servico_imagens, tabela
from .modelo import retangulo_completo
from .canvas import CenaSlide
from .documento import Documento
from .modelo import (AJUSTES, FORMAS_ABERTAS, FORMAS_EXTRAS, FORMAS_FECHADAS, NOME_AJUSTE, NOME_FORMA, SOMBRA_PADRAO, TEM_ESTILO, ajuste_de, altura_automatica,
                     nome_do_objeto, tem_texto)
from .idioma import N_, tr

TODOS_OS_TIPOS = ("texto", "imagem", "forma", "caminho", "tabela")

ESTILIVEIS = TEM_ESTILO    # object types with fill/outline/dash style


def _quebravel(caminho: str) -> str:
    """Path with invisible break points (zero-width space) after slashes, dots, _ and -,
    so the text wraps into several lines instead of being cut."""
    return "".join(c + chr(0x200B) if c in (chr(92), "/", ".", "_", "-") else c for c in caminho)


def _spin(minimo: float, maximo: float, sufixo: str) -> QDoubleSpinBox:
    s = QDoubleSpinBox()
    s.setRange(minimo, maximo)
    s.setDecimals(1)
    s.setSuffix(tr(sufixo))
    s.setKeyboardTracking(False)
    return s


class _BotaoCor(QPushButton):
    """Button that shows the current color and opens the color chooser when clicked."""

    def __init__(self) -> None:
        super().__init__()
        self.cor = QColor("black")
        self.setFixedHeight(24)

    def definir(self, cor: str) -> None:
        self.cor = QColor(cor)
        self.setStyleSheet(f"background-color: {self.cor.name()}; border: 1px solid #888;")


class PainelPropriedades(QWidget):
    numeracao_pedida = Signal()      # "Slide numbers…" button (the window opens the dialog)

    def __init__(self, doc: Documento, cena: CenaSlide) -> None:
        super().__init__()
        self.doc, self.cena = doc, cena
        self._atualizando = False
        self._ultimo_fundo = "#cfe2ff"
        self.setFixedWidth(272)

        self.titulo = QLabel(tr("Nenhum objeto selecionado"))
        self.titulo.setWordWrap(True)
        f = self.titulo.font()
        f.setBold(True)
        self.titulo.setFont(f)

        # --- position and size
        self.g_geom = QGroupBox(tr("Posição e tamanho"))
        form = QFormLayout(self.g_geom)
        self.sp = {
            "x": _spin(-5000, 5000, " pt"), "y": _spin(-5000, 5000, " pt"),
            "w": _spin(1, 5000, " pt"), "h": _spin(1, 5000, " pt"),
            "rotacao": _spin(0, 359.9, " °"),
        }
        for rotulo, campo in (("X", "x"), ("Y", "y"), (N_("Largura"), "w"),
                              (N_("Altura"), "h"), (N_("Rotação"), "rotacao")):
            form.addRow(tr(rotulo), self.sp[campo])
            self.sp[campo].valueChanged.connect(lambda v, c=campo: self._editar_geom(c, v))
        linha_geom = QWidget()                      # copy the position and size of an object and paste into others (connected by the window)
        lg = QHBoxLayout(linha_geom)
        lg.setContentsMargins(0, 0, 0, 0)
        self.bt_copiar_geom = QPushButton(tr("Copiar"))
        self.bt_colar_geom = QPushButton(tr("Colar"))
        self.bt_copiar_geom.setToolTip(tr("Copia a posição e o tamanho deste objeto (Ctrl+Alt+C)"))
        self.bt_colar_geom.setToolTip(tr("Cola a posição e o tamanho copiados nos objetos selecionados (Ctrl+Alt+V)"))
        lg.addWidget(self.bt_copiar_geom)
        lg.addWidget(self.bt_colar_geom)
        form.addRow(tr("Posição e tamanho"), linha_geom)

        # --- appearance of any object (transparency...)
        self.g_aparencia = QGroupBox(tr("Aparência"))
        fa = QFormLayout(self.g_aparencia)
        self.sp_transp = QSpinBox()
        self.sp_transp.setRange(0, 100)
        self.sp_transp.setSingleStep(10)
        self.sp_transp.setSuffix(" %")
        self.sp_transp.setToolTip(tr("0 % = opaco; 100 % = invisível"))
        self.sp_transp.valueChanged.connect(
            lambda v: self._editar_prop("transparencia", int(v) if v else None, TODOS_OS_TIPOS))
        fa.addRow(tr("Transparência"), self.sp_transp)
        linha_esp = QWidget()                       # (connected by the window: AcoesObjetos.espelhar)
        le = QHBoxLayout(linha_esp)
        le.setContentsMargins(0, 0, 0, 0)
        self.bt_espelhar_h = QPushButton(tr("Horizontal"))
        self.bt_espelhar_v = QPushButton(tr("Vertical"))
        self.bt_espelhar_h.setToolTip(tr("Espelhar na horizontal"))
        self.bt_espelhar_v.setToolTip(tr("Espelhar na vertical"))
        le.addWidget(self.bt_espelhar_h)
        le.addWidget(self.bt_espelhar_v)
        fa.addRow(tr("Espelhar"), linha_esp)
        self.linha_sombra = QWidget()                  # shapes and images
        ls = QFormLayout(self.linha_sombra)
        ls.setContentsMargins(0, 0, 0, 0)
        self.ck_sombra = QCheckBox(tr("Sombra"))
        self.bt_sombra = _BotaoCor()
        self.sp_sombra_dist = _spin(0, 100, " pt")
        self.sp_sombra_transp = QSpinBox()
        self.sp_sombra_transp.setRange(0, 100)
        self.sp_sombra_transp.setSingleStep(10)
        self.sp_sombra_transp.setSuffix(" %")
        ls.addRow(self.ck_sombra)
        ls.addRow(tr("Cor da sombra"), self.bt_sombra)
        ls.addRow(tr("Distância"), self.sp_sombra_dist)
        ls.addRow(tr("Transparência"), self.sp_sombra_transp)
        fa.addRow(self.linha_sombra)
        self.ck_sombra.toggled.connect(self._alternar_sombra)
        self.bt_sombra.clicked.connect(lambda: self._escolher_cor("sombra_cor", self.bt_sombra, ("forma", "imagem")))
        self.sp_sombra_dist.valueChanged.connect(lambda v: self._editar_prop("sombra_dist", v, ("forma", "imagem")))
        self.sp_sombra_transp.valueChanged.connect(lambda v: self._editar_prop("sombra_transp", int(v), ("forma", "imagem")))
        self.ck_travar = QCheckBox(tr("Travar posição e tamanho"))
        self.ck_travar.setToolTip(tr("O objeto não se move, não muda de tamanho e não gira com o mouse ou o teclado "
                                     "(dá para editar e apagar) (Ctrl+Alt+L)"))
        fa.addRow(self.ck_travar)

        # (the text is edited directly on the slide and formatted by the formatting bar)

        # --- fitting the text to the box
        self.g_texto = QGroupBox(tr("Texto"))
        ft = QFormLayout(self.g_texto)
        self.cb_ajuste = QComboBox()
        for chave in AJUSTES:
            self.cb_ajuste.addItem(tr(NOME_AJUSTE[chave]), chave)
        self.cb_ajuste.setToolTip(tr("Reduzir: o texto encolhe sozinho até caber na caixa.\n"
                                  "Ajustar a caixa: a altura da caixa cresce/diminui com o texto.\n"
                                  "Não ajustar: o texto pode passar da caixa."))
        ft.addRow(tr("Ajuste"), self.cb_ajuste)
        self.cb_ajuste.activated.connect(
            lambda _i: self._editar_prop("ajuste", self.cb_ajuste.currentData(), ("texto", "forma")))

        # --- caption of images and tables
        self.g_legenda = QGroupBox(tr("Legenda"))
        fl = QFormLayout(self.g_legenda)
        self.ck_legenda = QCheckBox(tr("Mostrar legenda"))
        self.ed_legenda = QLineEdit()
        self.ed_legenda.setPlaceholderText(tr("Texto da legenda (aceita $equações$)"))
        self.cb_pos_legenda = QComboBox()
        for chave, nome in elementos_auto.POSICOES_LEGENDA.items():
            self.cb_pos_legenda.addItem(tr(nome), chave)
        self.ck_num_legenda = QCheckBox(tr("Numerar (Figura 1, Tabela 1…)"))
        self.cb_idioma_legenda = QComboBox()                      # applies to the whole project (kept in the theme)
        for chave, nome in elementos_auto.IDIOMAS.items():
            self.cb_idioma_legenda.addItem(tr(nome), chave)
        self.cb_idioma_legenda.setToolTip(tr("Idioma do rótulo automático das legendas de todas as figuras e tabelas do projeto"))
        self.sp_tam_legenda = _spin(0, 200, " pt")
        self.sp_tam_legenda.setSpecialValueText(tr("Automático"))
        self.sp_tam_legenda.setKeyboardTracking(False)
        self.bt_cor_legenda = _BotaoCor()
        self.bt_cor_auto_legenda = QPushButton(tr("Cor automática"))
        self.ck_neg_legenda = QCheckBox(tr("Negrito"))
        fl.addRow(self.ck_legenda)
        fl.addRow(self.ed_legenda)
        fl.addRow(tr("Posição"), self.cb_pos_legenda)
        fl.addRow(self.ck_num_legenda)
        fl.addRow(tr("Rótulo (projeto todo)"), self.cb_idioma_legenda)
        fl.addRow(tr("Tamanho da fonte"), self.sp_tam_legenda)
        fl.addRow(tr("Cor do texto"), self.bt_cor_legenda)
        fl.addRow("", self.bt_cor_auto_legenda)
        fl.addRow(self.ck_neg_legenda)
        dica_l = QLabel(tr("Duplo clique na legenda, no slide, para editar o texto."))
        dica_l.setWordWrap(True)
        fl.addRow(tr(dica_l))
        self.sp_tam_legenda.valueChanged.connect(lambda v: self._editar_legenda(tamanho=float(v)))
        self.bt_cor_legenda.clicked.connect(self._escolher_cor_legenda)
        self.bt_cor_auto_legenda.clicked.connect(lambda: self._editar_legenda(cor=""))
        self.ck_neg_legenda.toggled.connect(lambda v: self._editar_legenda(negrito=bool(v)))
        self.ck_legenda.toggled.connect(lambda v: self._editar_legenda(ativa=bool(v)))
        self.ed_legenda.editingFinished.connect(lambda: self._editar_legenda(texto=self.ed_legenda.text()))
        self.cb_pos_legenda.activated.connect(lambda _i: self._editar_legenda(posicao=self.cb_pos_legenda.currentData()))
        self.ck_num_legenda.toggled.connect(lambda v: self._editar_legenda(numerar=bool(v)))
        self.cb_idioma_legenda.activated.connect(lambda _i: self.doc.definir_idioma_legendas(self.cb_idioma_legenda.currentData()))

        # --- table: rows, columns and header
        self.g_tabela = QGroupBox(tr("Tabela"))
        ftb = QFormLayout(self.g_tabela)
        self.sp_linhas, self.sp_colunas = QSpinBox(), QSpinBox()
        self.sp_linhas.setRange(1, 30)
        self.sp_colunas.setRange(1, 12)
        self.sp_linhas.setKeyboardTracking(False)
        self.sp_colunas.setKeyboardTracking(False)
        self.ck_cabecalho = QCheckBox(tr("Linha de cabeçalho"))
        self.bt_cab = _BotaoCor()
        ftb.addRow(tr("Linhas"), self.sp_linhas)
        ftb.addRow(tr("Colunas"), self.sp_colunas)
        ftb.addRow(self.ck_cabecalho)
        ftb.addRow(tr("Cor do cabeçalho"), self.bt_cab)
        self.sp_col = QSpinBox()                         # which column to adjust
        self.sp_col.setMinimum(1)
        self.sp_col.setKeyboardTracking(False)
        self.sp_larg_col = _spin(30, 3000, " pt")
        self.sp_larg_col.setKeyboardTracking(False)
        ftb.addRow(tr("Coluna"), self.sp_col)
        ftb.addRow(tr("Largura da coluna"), self.sp_larg_col)
        self.sp_col.valueChanged.connect(lambda _v: self._mostrar_largura_coluna())
        self.sp_larg_col.valueChanged.connect(self._editar_largura_coluna)
        self.cb_estilo_tab = QComboBox()
        self.cb_estilo_tab.addItem(tr("Escolher…"), "")
        for nome in tabela.ESTILOS:
            self.cb_estilo_tab.addItem(tr(nome), nome)
        self.cb_bordas = QComboBox()
        for chave in tabela.BORDAS:
            self.cb_bordas.addItem(tr(tabela.NOME_BORDAS[chave]), chave)
        self.ck_listrado = QCheckBox(tr("Linhas alternadas"))
        ftb.addRow(tr("Estilo pronto"), self.cb_estilo_tab)
        ftb.addRow(tr("Bordas"), self.cb_bordas)
        ftb.addRow(self.ck_listrado)
        self.cb_estilo_tab.activated.connect(lambda _i: self._aplicar_estilo_tabela())
        self.cb_bordas.activated.connect(lambda _i: self._editar_prop("bordas", self.cb_bordas.currentData(), ("tabela",)))
        self.ck_listrado.toggled.connect(lambda v: self._editar_prop("listrado", bool(v), ("tabela",)))
        dica_t = QLabel(tr("Duplo clique numa célula para digitar (Tab vai para a próxima; na última, cria uma linha). "
                        "Arraste as divisórias para mudar colunas e linhas."))
        dica_t.setWordWrap(True)
        ftb.addRow(tr(dica_t))
        self.sp_linhas.valueChanged.connect(lambda _v: self._mudar_tamanho_tabela())
        self.sp_colunas.valueChanged.connect(lambda _v: self._mudar_tamanho_tabela())
        self.ck_cabecalho.toggled.connect(lambda v: self._editar_prop("cabecalho", bool(v), ("tabela",)))
        self.bt_cab.clicked.connect(lambda: self._escolher_cor("cor_cabecalho", self.bt_cab, ("tabela",)))

        # --- style (shapes and lines): fill, outline, dash style
        self.g_forma = QGroupBox(tr("Estilo"))
        ff = QFormLayout(self.g_forma)
        self.bt_preench = _BotaoCor()
        self.ck_sem_fundo = QCheckBox(tr("Sem preenchimento"))
        self.bt_contorno = _BotaoCor()
        self.ck_sem_contorno = QCheckBox(tr("Sem contorno"))
        self.sp_espessura = _spin(0, 100, " pt")
        self.cb_tracejado = QComboBox()
        for chave, rotulo in (("continuo", N_("Contínuo")), ("tracejado", N_("Tracejado")),
                              ("pontilhado", N_("Pontilhado"))):
            self.cb_tracejado.addItem(tr(rotulo), chave)
        self.sp_raio = _spin(0, 500, " pt")
        self.linha_raio = QWidget()
        lr = QFormLayout(self.linha_raio)
        lr.setContentsMargins(0, 0, 0, 0)
        lr.addRow(tr("Raio dos cantos"), self.sp_raio)
        self.linha_fundo = QWidget()
        lf = QFormLayout(self.linha_fundo)
        lf.setContentsMargins(0, 0, 0, 0)
        lf.addRow(tr("Preenchimento"), self.bt_preench)
        lf.addRow("", self.ck_sem_fundo)
        ff.addRow(tr(self.linha_fundo))
        ff.addRow(tr("Contorno"), self.bt_contorno)
        ff.addRow("", self.ck_sem_contorno)
        ff.addRow(tr("Espessura"), self.sp_espessura)
        ff.addRow(tr("Estilo"), self.cb_tracejado)
        ff.addRow(tr(self.linha_raio))
        self.linha_degrade = QWidget()                 # gradient: from the fill color to a 2nd color
        ld = QFormLayout(self.linha_degrade)
        ld.setContentsMargins(0, 0, 0, 0)
        self.ck_degrade = QCheckBox(tr("Degradê"))
        self.bt_degrade = _BotaoCor()
        self.cb_degrade_dir = QComboBox()
        self.cb_degrade_dir.addItem(tr("De cima para baixo"), "v")
        self.cb_degrade_dir.addItem(tr("Da esquerda para a direita"), "h")
        ld.addRow(self.ck_degrade)
        ld.addRow(tr("Até a cor"), self.bt_degrade)
        ld.addRow(tr("Direção"), self.cb_degrade_dir)
        ff.addRow(self.linha_degrade)
        self.ck_degrade.toggled.connect(self._alternar_degrade)
        self.bt_degrade.clicked.connect(lambda: self._escolher_cor("degrade", self.bt_degrade, ("forma",)))
        self.cb_degrade_dir.activated.connect(
            lambda _i: self._editar_prop("degrade_dir", self.cb_degrade_dir.currentData(), ("forma",)))
        self.bt_preench.clicked.connect(
            lambda: self._escolher_cor("preenchimento", self.bt_preench, ESTILIVEIS))
        self.ck_sem_fundo.toggled.connect(self._alternar_sem_fundo)
        self.ck_sem_contorno.toggled.connect(self._alternar_sem_contorno)
        self.bt_contorno.clicked.connect(
            lambda: self._escolher_cor("contorno", self.bt_contorno, ESTILIVEIS))
        self.sp_espessura.valueChanged.connect(lambda v: self._editar_prop("espessura", v, ESTILIVEIS))
        self.cb_tracejado.activated.connect(
            lambda _i: self._editar_prop("tracejado", self.cb_tracejado.currentData(), ESTILIVEIS))
        self.sp_raio.valueChanged.connect(lambda v: self._editar_prop("raio", v, ("forma",)))

        # --- lines, arrows, polygons and curves
        self.g_caminho = QGroupBox(tr("Linha"))
        fc = QFormLayout(self.g_caminho)
        self.cb_ponta_ini, self.cb_ponta_fim = QComboBox(), QComboBox()
        for cb in (self.cb_ponta_ini, self.cb_ponta_fim):
            for chave, rotulo in (("nenhuma", N_("Nenhuma")), ("triangulo", N_("Seta")),
                                  ("aberta", N_("Seta aberta")), ("circulo", N_("Círculo"))):
                cb.addItem(tr(rotulo), chave)
        self.linha_pontas = QWidget()
        lpt = QFormLayout(self.linha_pontas)
        lpt.setContentsMargins(0, 0, 0, 0)
        lpt.addRow(tr("Início"), self.cb_ponta_ini)
        lpt.addRow(tr("Fim"), self.cb_ponta_fim)
        self.ck_curva = QCheckBox(tr("Curva suave"))
        self.ck_fechado = QCheckBox(tr("Fechar (formar uma figura)"))
        fc.addRow(tr(self.linha_pontas))
        fc.addRow(self.ck_curva)
        fc.addRow(self.ck_fechado)
        dica = QLabel(tr("Duplo clique na linha ou figura para editar os pontos."))
        dica.setWordWrap(True)
        fc.addRow(tr(dica))
        self.cb_ponta_ini.activated.connect(
            lambda _i: self._editar_prop("seta_ini", self.cb_ponta_ini.currentData(), ("caminho",)))
        self.cb_ponta_fim.activated.connect(
            lambda _i: self._editar_prop("seta_fim", self.cb_ponta_fim.currentData(), ("caminho",)))
        self.ck_curva.toggled.connect(lambda v: self._editar_prop("curva", bool(v), ("caminho",)))
        self.ck_fechado.toggled.connect(self._alternar_fechado)

        # --- image / PDF (linked to the original file)
        self.g_imagem = QGroupBox(tr("Imagem"))
        li = QVBoxLayout(self.g_imagem)
        self.lbl_arquivo = QLabel()
        self.lbl_arquivo.setWordWrap(True)
        self.lbl_arquivo.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.lbl_status = QLabel()
        self.lbl_status.setWordWrap(True)
        self.sp_pagina = QSpinBox()
        self.sp_pagina.setKeyboardTracking(False)
        self.linha_pagina = QWidget()
        lp = QFormLayout(self.linha_pagina)
        lp.setContentsMargins(0, 0, 0, 0)
        lp.addRow(tr("Página"), self.sp_pagina)
        bt_trocar = QPushButton(tr("Trocar arquivo…"))
        bt_recarregar = QPushButton(tr("Recarregar"))
        bt_pasta = QPushButton(tr("Mostrar na pasta"))
        self.bt_cortar = QPushButton(tr("Cortar imagem"))
        self.bt_cortar.setToolTip(tr("Também: dois cliques na imagem. Arraste as alças para cortar e a imagem para ajustar; Enter termina."))
        self.bt_sem_corte = QPushButton(tr("Remover o corte"))
        self.cb_mascara = QComboBox()                   # shape of the image (round photo, star...)
        for chave in ("retangulo",) + tuple(f for f in FORMAS_FECHADAS + FORMAS_EXTRAS if f != "retangulo"):
            self.cb_mascara.addItem(tr(NOME_FORMA[chave]), chave)
        self.linha_mascara = QWidget()
        lm = QFormLayout(self.linha_mascara)
        lm.setContentsMargins(0, 0, 0, 0)
        lm.addRow(tr("Recortar no formato"), self.cb_mascara)
        self.cb_mascara.activated.connect(lambda _i: self._editar_prop(
            "mascara", None if self.cb_mascara.currentData() == "retangulo" else self.cb_mascara.currentData(), "imagem"))
        self.bt_cortar.clicked.connect(self._cortar_imagem)
        self.bt_sem_corte.clicked.connect(self._remover_corte)
        bt_trocar.clicked.connect(self._trocar_arquivo)
        bt_recarregar.clicked.connect(self._recarregar_arquivo)
        bt_pasta.clicked.connect(self._mostrar_na_pasta)
        self.sp_pagina.valueChanged.connect(lambda v: self._editar_prop("pagina", int(v), "imagem"))
        for w in (self.lbl_arquivo, self.lbl_status, self.linha_pagina, self.linha_mascara, self.bt_cortar, self.bt_sem_corte, bt_trocar, bt_recarregar, bt_pasta):
            li.addWidget(w)

        # --- the slide itself (shown when nothing is selected)
        self.g_slide = QGroupBox(tr("Slide"))
        fs = QFormLayout(self.g_slide)
        self.bt_fundo_slide = _BotaoCor()
        self.ck_fundo_tema = QCheckBox(tr("Usar o fundo do tema"))
        self.ck_mostra_mestre = QCheckBox(tr("Mostrar os elementos do slide mestre"))
        fs.addRow(tr("Fundo"), self.bt_fundo_slide)
        fs.addRow(self.ck_fundo_tema)
        fs.addRow(self.ck_mostra_mestre)
        self.bt_numeracao = QPushButton(tr("Numeração dos slides…"))
        self.bt_numeracao.setToolTip(tr("Ligar a numeração, posição, tamanho, fonte e cor do número "
                                     "(também: duplo clique no número do slide)"))
        self.bt_numeracao.clicked.connect(self.numeracao_pedida)
        fs.addRow(self.bt_numeracao)
        self.bt_fundo_slide.clicked.connect(self._escolher_fundo_slide)
        self.ck_fundo_tema.toggled.connect(self._alternar_fundo_tema)
        self.ck_mostra_mestre.toggled.connect(self._alternar_mostrar_mestre)

        # --- which master is being edited (only in Master mode): the general one or a layout's (title slide, section...)
        self.g_mestre_sel = QGroupBox(tr("Mestre em edição"))
        lm = QVBoxLayout(self.g_mestre_sel)
        self.cb_mestre = QComboBox()
        self.lbl_mestre = QLabel()
        self.lbl_mestre.setWordWrap(True)
        lm.addWidget(self.cb_mestre)
        lm.addWidget(self.lbl_mestre)
        self.cb_mestre.currentIndexChanged.connect(self._escolher_mestre)

        # the content goes in a scrolling area: with a table selected the panel is taller than the screen,
        # and without it the program window grew beyond the screen (cutting the bottom part)
        conteudo = QWidget()
        lay = QVBoxLayout(conteudo)
        lay.addWidget(self.titulo)
        for g in (self.g_mestre_sel, self.g_slide, self.g_geom, self.g_aparencia, self.g_legenda, self.g_tabela, self.g_texto, self.g_forma, self.g_caminho, self.g_imagem):
            lay.addWidget(g)
        lay.addStretch(1)
        self.rolagem = QScrollArea()
        self.rolagem.setWidget(conteudo)
        self.rolagem.setWidgetResizable(True)
        self.rolagem.setFrameShape(QFrame.NoFrame)
        self.rolagem.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        externo = QVBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        externo.addWidget(self.rolagem)
        # lists with long texts (e.g. "Borders") must not widen the panel: the excess was cut on the right
        for cb in self.findChildren(QComboBox):
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            cb.setMinimumContentsLength(8)
        for fl in self.findChildren(QFormLayout):          # long label + field that do not fit: the field goes down to the next line
            fl.setRowWrapPolicy(QFormLayout.WrapLongRows)

        cena.selectionChanged.connect(self.atualizar)
        cena.modo_mestre_mudou.connect(lambda _v: self.atualizar())
        doc.tema_mudou.connect(self.atualizar)
        cena.geometria_viva.connect(self.atualizar)
        doc.slide_mudou.connect(lambda _s: self.atualizar())
        doc.atual_mudou.connect(lambda _i: self.atualizar())
        self.atualizar()

    # ------------------------------------------------------------ showing
    def _selecionados(self):
        try:
            return self.cena.objetos_selecionados()
        except RuntimeError:  # scene already destroyed when closing
            return []

    def atualizar(self) -> None:
        sel = self._selecionados()
        self._atualizando = True
        try:
            unico = sel[0] if len(sel) == 1 else None
            mestre = self.cena.modo_mestre
            par = self.doc.apres.estilo_do_mestre(self.cena.slide) if mestre and self.cena.slide is not None else None
            self.g_mestre_sel.setVisible(mestre)
            if mestre:
                self._preencher_seletor_mestre(par)
            self.g_slide.setVisible(not sel and (not mestre or par is not None))
            self.ck_mostra_mestre.setVisible(not mestre)
            self.ck_fundo_tema.setText(tr("Usar o fundo do estilo/tema") if mestre else tr("Usar o fundo do tema"))
            if not sel:
                self.titulo.setText((tr("Mestre do estilo «{nome}»", nome=par[1].nome) if par else tr("Slide mestre")) if mestre else tr("Slide (nada selecionado)"))
                slide = self.cena.slide
                if slide is not None:
                    tema = self.doc.apres.tema
                    self.bt_fundo_slide.definir(self.doc.apres.fundo_de(slide))
                    self.bt_fundo_slide.setEnabled(slide.fundo is not None)
                    self.ck_fundo_tema.setChecked(slide.fundo is None)
                    if not mestre:
                        self.ck_mostra_mestre.setChecked(not slide.sem_mestre)
                    self.ck_fundo_tema.setToolTip(tr("Fundo do tema: {fundo}", fundo=tema.fundo))
            elif unico:
                self.titulo.setText(nome_do_objeto(unico))
            else:
                self.titulo.setText(tr("{v1} objetos selecionados", v1=len(sel)))
            self.g_geom.setVisible(unico is not None)
            self.g_aparencia.setVisible(bool(sel))
            if sel:
                self.sp_transp.setValue(int(round(float(sel[0].props.get("transparencia") or 0))))
                preso = all(o.props.get("travado") for o in sel)
                self.ck_travar.setChecked(preso)
                for w in list(self.sp.values()) + [self.bt_colar_geom, self.bt_espelhar_h, self.bt_espelhar_v]:
                    w.setEnabled(not preso)
            legendaveis = [o for o in sel if o.tipo in elementos_auto.ROTULOS]
            self.g_legenda.setVisible(bool(legendaveis) and len(legendaveis) == len(sel))
            if legendaveis:
                cfg = {**elementos_auto.LEGENDA_PADRAO, **(legendaveis[0].props.get("legenda") or {})}
                self.ck_legenda.setChecked(bool(cfg["ativa"]))
                if not self.ed_legenda.hasFocus():
                    self.ed_legenda.setText(tr(cfg["texto"]))
                self.cb_pos_legenda.setCurrentIndex(max(0, self.cb_pos_legenda.findData(cfg["posicao"])))
                self.ck_num_legenda.setChecked(bool(cfg["numerar"]))
                self.cb_idioma_legenda.setCurrentIndex(max(0, self.cb_idioma_legenda.findData(self.doc.apres.tema.idioma)))
                self.sp_tam_legenda.setValue(float(cfg["tamanho"]))
                self.bt_cor_legenda.definir(cfg["cor"] or self.doc.apres.tema.cor_texto)
                self.ck_neg_legenda.setChecked(bool(cfg["negrito"]))
                for w in (self.ed_legenda, self.cb_pos_legenda, self.ck_num_legenda, self.sp_tam_legenda,
                          self.bt_cor_legenda, self.bt_cor_auto_legenda, self.ck_neg_legenda):
                    w.setEnabled(bool(cfg["ativa"]))
            tabelas = [o for o in sel if o.tipo == "tabela"]
            self.g_tabela.setVisible(len(tabelas) == 1 and len(sel) == 1)
            if tabelas:
                tb = tabelas[0]
                self.sp_linhas.setValue(int(tb.props["linhas"]))
                self.sp_colunas.setValue(int(tb.props["colunas"]))
                self.ck_cabecalho.setChecked(bool(tb.props.get("cabecalho")))
                self.bt_cab.definir(tb.props.get("cor_cabecalho", "#e8eaed"))
                self.bt_cab.setEnabled(bool(tb.props.get("cabecalho")))
                self.sp_col.setMaximum(int(tb.props["colunas"]))
                self.sp_larg_col.setEnabled(int(tb.props["colunas"]) > 1)
                self.sp_larg_col.setValue(tabela.larguras(tb)[min(self.sp_col.value(), int(tb.props["colunas"])) - 1])
                self.cb_bordas.setCurrentIndex(max(0, self.cb_bordas.findData(tb.props.get("bordas", "tudo"))))
                self.ck_listrado.setChecked(bool(tb.props.get("listrado")))
                self.cb_estilo_tab.setCurrentIndex(0)
            com_texto = [o for o in sel if tem_texto(o)]
            self.g_texto.setVisible(bool(com_texto))
            if com_texto:
                self.cb_ajuste.setCurrentIndex(max(0, self.cb_ajuste.findData(ajuste_de(com_texto[0]))))
            estilizaveis = [o for o in sel if o.tipo in ESTILIVEIS]
            self.g_forma.setVisible(bool(estilizaveis))
            if unico:
                for campo, sp in self.sp.items():
                    sp.setValue(getattr(unico, campo))
                self.sp["h"].setEnabled(not altura_automatica(unico))   # "caixa" fitting: the height follows the text
            self._mostrar_imagem(unico if unico and unico.tipo == "imagem" else None)
            caminhos = [o for o in sel if o.tipo == "caminho"]
            self.g_caminho.setVisible(bool(caminhos))
            if caminhos:
                c = caminhos[0]
                aberto = not c.props.get("fechado")
                multi = len(c.props["pontos"]) > 2
                self.linha_pontas.setVisible(aberto)
                self.ck_curva.setVisible(multi)
                self.ck_fechado.setVisible(multi)
                self.cb_ponta_ini.setCurrentIndex(max(0, self.cb_ponta_ini.findData(c.props.get("seta_ini"))))
                self.cb_ponta_fim.setCurrentIndex(max(0, self.cb_ponta_fim.findData(c.props.get("seta_fim"))))
                self.ck_curva.setChecked(bool(c.props.get("curva")))
                self.ck_fechado.setChecked(bool(c.props.get("fechado")))
            if estilizaveis:
                o = estilizaveis[0]
                fundo = o.props.get("preenchimento", "")
                if fundo:
                    self._ultimo_fundo = fundo     # to restore when "no fill" is unchecked
                self.ck_sem_fundo.setChecked(not fundo)
                self.bt_preench.definir(fundo or "#ffffff")
                self.bt_preench.setEnabled(bool(fundo))
                # an open line has no inside to fill
                self.linha_fundo.setVisible(not (o.tipo == "caminho" and not o.props.get("fechado")))
                self.bt_contorno.definir(o.props.get("contorno", "#000000"))
                self.ck_sem_contorno.setChecked(bool(o.props.get("sem_contorno")))
                self.bt_contorno.setEnabled(not o.props.get("sem_contorno"))
                self.sp_espessura.setEnabled(not o.props.get("sem_contorno"))
                self.sp_espessura.setValue(float(o.props.get("espessura", 0)))
                self.cb_tracejado.setCurrentIndex(max(0, self.cb_tracejado.findData(
                    o.props.get("tracejado", "continuo"))))
                self.linha_raio.setVisible(any(x.tipo == "forma" and x.props.get("forma") == "retarredondado"
                                               for x in estilizaveis))
                self.sp_raio.setValue(float(o.props.get("raio", 18)))
                formas = [x for x in estilizaveis if x.tipo == "forma" and x.props.get("forma") not in FORMAS_ABERTAS]
                self.linha_degrade.setVisible(bool(formas) and bool(fundo))
                if formas:
                    f0 = formas[0]
                    self.ck_degrade.setChecked(bool(f0.props.get("degrade")))
                    self.bt_degrade.definir(f0.props.get("degrade") or "#ffffff")
                    self.bt_degrade.setEnabled(bool(f0.props.get("degrade")))
                    self.cb_degrade_dir.setEnabled(bool(f0.props.get("degrade")))
                    self.cb_degrade_dir.setCurrentIndex(max(0, self.cb_degrade_dir.findData(f0.props.get("degrade_dir", "v"))))
            sombreaveis = [o for o in sel if o.tipo in ("forma", "imagem")]
            self.linha_sombra.setVisible(bool(sombreaveis))
            if sombreaveis:
                s0 = sombreaveis[0].props
                ligada = bool(s0.get("sombra"))
                self.ck_sombra.setChecked(ligada)
                self.bt_sombra.definir(s0.get("sombra_cor") or SOMBRA_PADRAO["sombra_cor"])
                self.sp_sombra_dist.setValue(float(s0.get("sombra_dist", SOMBRA_PADRAO["sombra_dist"])))
                self.sp_sombra_transp.setValue(int(s0.get("sombra_transp", SOMBRA_PADRAO["sombra_transp"])))
                for w in (self.bt_sombra, self.sp_sombra_dist, self.sp_sombra_transp):
                    w.setEnabled(ligada)
        finally:
            self._atualizando = False

    def _mostrar_imagem(self, o) -> None:
        self.g_imagem.setVisible(o is not None)
        if o is None:
            return
        img = servico_imagens.instancia()
        arq = o.props.get("arquivo", "")
        self.lbl_arquivo.setText(_quebravel(arq) if arq else tr("(sem arquivo)"))
        self.lbl_arquivo.setToolTip(tr(arq))
        estado = img.estado(o)
        self.lbl_status.setText(tr({
            "ok": N_("Vinculada ao arquivo: se ele mudar, o slide atualiza sozinho."),
            "faltando": N_("⚠ Arquivo não encontrado. Se ele voltar para esse caminho, a imagem reaparece."),
            "invalido": N_("⚠ Não foi possível abrir o arquivo (formato ou página inválidos)."),
            "vazio": N_("⚠ Sem arquivo.")}[estado]))
        self.cb_mascara.setCurrentIndex(max(0, self.cb_mascara.findData(o.props.get("mascara") or "retangulo")))
        n = img.n_paginas(arq)
        self.linha_pagina.setVisible(n > 1)
        if n > 1:
            self.sp_pagina.setRange(1, n)
            self.sp_pagina.setValue(int(o.props.get("pagina", 1)))

    def _imagem_selecionada(self):
        sel = [o for o in self._selecionados() if o.tipo == "imagem"]
        return sel[0] if len(sel) == 1 else None

    def _cortar_imagem(self) -> None:
        o = self._imagem_selecionada()
        if o is not None:
            self.cena.iniciar_corte(o)

    def _remover_corte(self) -> None:
        """Back to the whole image: the frame grows to show what was cropped (the image scale does not change)."""
        o = self._imagem_selecionada()
        if o is None or not o.props.get("recorte"):
            return
        self.cena.terminar_corte()
        x, y, fw, fh = retangulo_completo(o)
        antes = o.estado()
        cx, cy = o.x + o.w / 2, o.y + o.h / 2
        th = math.radians(o.rotacao)
        # the center of the whole image, relative to the center of the frame (object coordinates)
        dx, dy = (x + fw / 2) - o.w / 2, (y + fh / 2) - o.h / 2
        ncx, ncy = cx + math.cos(th) * dx - math.sin(th) * dy, cy + math.sin(th) * dx + math.cos(th) * dy
        o.props.pop("recorte", None)
        o.w, o.h = fw, fh
        o.x, o.y = ncx - fw / 2, ncy - fh / 2
        self.doc.alterar_objetos(self.cena.slide, [o], [antes], [o.estado()], tr("Remover o corte"))

    def _trocar_arquivo(self) -> None:
        o = self._imagem_selecionada()
        if o is None:
            return
        pasta = str(Path(o.props.get("arquivo", "")).parent) if o.props.get("arquivo") else ""
        novo, _ = QFileDialog.getOpenFileName(self, tr("Trocar arquivo"), pasta,
                                              servico_imagens.filtro_dialogo())
        if novo:
            def trocar(obj):
                obj.props["arquivo"] = os.path.normpath(novo)
                obj.props["pagina"] = 1
            self._aplicar([o], trocar, tr("Trocar arquivo da imagem"), None)

    def _recarregar_arquivo(self) -> None:
        o = self._imagem_selecionada()
        if o is not None:
            servico_imagens.instancia().recarregar(o.props.get("arquivo", ""))

    def _mostrar_na_pasta(self) -> None:
        o = self._imagem_selecionada()
        if o is not None and o.props.get("arquivo"):
            arq = os.path.normpath(o.props["arquivo"])
            if os.path.exists(arq):
                subprocess.Popen(["explorer", "/select,", arq])
            elif os.path.isdir(os.path.dirname(arq)):
                subprocess.Popen(["explorer", os.path.dirname(arq)])

    # ------------------------------------------------------------- editing
    def _aplicar(self, objs, mudar, texto: str, chave) -> None:
        if not objs:
            return
        antes = [o.estado() for o in objs]
        for o in objs:
            mudar(o)
        self.doc.alterar_objetos(self.cena.slide, objs, antes, [o.estado() for o in objs],
                                 tr(texto), chave)

    def _editar_geom(self, campo: str, valor: float) -> None:
        if self._atualizando:
            return
        sel = self._selecionados()
        if len(sel) == 1:
            self._aplicar(sel, lambda o: setattr(o, campo, valor), tr("Alterar posição/tamanho"),
                          ("geom", campo, sel[0].id))

    def _editar_prop(self, nome: str, valor, tipos) -> None:
        """Changes a property in all the selected objects of the given `tipos`."""
        if self._atualizando:
            return
        tipos = (tipos,) if isinstance(tipos, str) else tipos
        sel = [o for o in self._selecionados() if o.tipo in tipos]

        def mudar(o) -> None:
            if valor is None:
                o.props.pop(nome, None)
            else:
                o.props[nome] = valor
        self._aplicar(sel, mudar, f"Alterar {nome}",
                      ("prop", nome, tuple(o.id for o in sel)))

    def _alternar_degrade(self, ligado: bool) -> None:
        if self._atualizando:
            return
        cor = self.bt_degrade.cor.name() if self.bt_degrade.cor.name() != "#000000" else "#ffffff"
        self._editar_prop("degrade", cor if ligado else None, ("forma",))
        self.atualizar()

    def _alternar_sombra(self, ligada: bool) -> None:
        if self._atualizando:
            return
        self._editar_prop("sombra", True if ligada else None, ("forma", "imagem"))
        self.atualizar()

    def _escolher_cor(self, nome: str, botao: _BotaoCor, tipos) -> None:
        cor = QColorDialog.getColor(botao.cor, self, tr("Escolher cor"))
        if cor.isValid():
            self._editar_prop(nome, cor.name(), tipos)
            self.atualizar()

    # ------------------------------------------------ properties of the slide itself
    def _preencher_seletor_mestre(self, par) -> None:
        """Lists the masters that can be edited: the general one and those of the layouts that have their own."""
        a = self.doc.apres
        self.cb_mestre.blockSignals(True)
        self.cb_mestre.clear()
        self.cb_mestre.addItem(tr("Mestre geral (todos os slides)"), a.mestre)
        for chave, e in a.estilos.items():
            if e.mestre is not None:
                self.cb_mestre.addItem(tr("Estilo: {nome}", nome=e.nome), e.mestre)
        for i in range(self.cb_mestre.count()):
            if self.cb_mestre.itemData(i) is self.cena.slide:
                self.cb_mestre.setCurrentIndex(i)
        self.cb_mestre.blockSignals(False)
        self.lbl_mestre.setText(tr("Aparece só nos slides com esse estilo (no lugar do mestre geral).") if par else
                                tr("Aparece atrás dos slides que não têm mestre próprio do estilo."))

    def _escolher_mestre(self, i: int) -> None:
        mestre = self.cb_mestre.itemData(i)
        if mestre is not None and not self._atualizando:
            self.cena.trocar_mestre(mestre)

    def _escolher_fundo_slide(self) -> None:
        slide = self.cena.slide
        cor = QColorDialog.getColor(self.bt_fundo_slide.cor, self, tr("Fundo deste slide"))
        if slide is not None and cor.isValid():
            self.doc.alterar_slide(slide, tr("Fundo do slide"), fundo=cor.name())

    def _alternar_fundo_tema(self, usar_tema: bool) -> None:
        slide = self.cena.slide
        if self._atualizando or slide is None:
            return
        fundo = None if usar_tema else self.doc.apres.tema.fundo
        self.doc.alterar_slide(slide, tr("Fundo do slide"), fundo=fundo)

    def _alternar_mostrar_mestre(self, mostrar: bool) -> None:
        slide = self.cena.slide
        if self._atualizando or slide is None:
            return
        self.doc.alterar_slide(slide, tr("Elementos do mestre"), sem_mestre=not mostrar)

    def _alternar_fechado(self, fechado: bool) -> None:
        """Closes/opens a path. When closed for the first time it gets a default fill."""
        if self._atualizando:
            return
        sel = [o for o in self._selecionados() if o.tipo == "caminho"]

        def mudar(o):
            o.props["fechado"] = fechado
            if fechado and not o.props.get("preenchimento"):
                o.props["preenchimento"] = self._ultimo_fundo
        self._aplicar(sel, mudar, tr("Fechar figura") if fechado else tr("Abrir figura"),
                      ("fechar", tuple(o.id for o in sel)))
        self.atualizar()

    def _editar_legenda(self, **mudancas) -> None:
        if self._atualizando:
            return
        sel = [o for o in self._selecionados() if o.tipo in elementos_auto.ROTULOS]
        if not sel:
            return

        def mudar(o):
            o.props["legenda"] = {**elementos_auto.LEGENDA_PADRAO, **(o.props.get("legenda") or {}), **mudancas}

        antes_h = [o.estado() for o in sel]
        self._aplicar(sel, mudar, tr("Legenda"), None)
        if [o.estado() for o in sel] != antes_h:
            for s in self.doc.apres.slides:                       # the numbers of the other captions may have changed
                self.doc.slide_mudou.emit(s)
        self.atualizar()

    def _escolher_cor_legenda(self) -> None:
        cor = QColorDialog.getColor(self.bt_cor_legenda.cor, self, tr("Cor do texto da legenda"))
        if cor.isValid():
            self._editar_legenda(cor=cor.name())

    def _mostrar_largura_coluna(self) -> None:
        sel = [o for o in self._selecionados() if o.tipo == "tabela"]
        if len(sel) == 1 and not self._atualizando:
            self._atualizando = True
            try:
                self.sp_larg_col.setValue(tabela.larguras(sel[0])[self.sp_col.value() - 1])
            finally:
                self._atualizando = False

    def _editar_largura_coluna(self, valor: float) -> None:
        if self._atualizando:
            return
        sel = [o for o in self._selecionados() if o.tipo == "tabela"]
        if len(sel) == 1:
            i = self.sp_col.value() - 1
            self._aplicar(sel, lambda o: tabela.definir_largura_coluna(o, i, valor), tr("Largura da coluna"), None)
            self.atualizar()

    def _aplicar_estilo_tabela(self) -> None:
        nome = self.cb_estilo_tab.currentData()
        sel = [o for o in self._selecionados() if o.tipo == "tabela"]
        if nome and sel and not self._atualizando:
            self._aplicar(sel, lambda o: tabela.aplicar_estilo_pronto(o, nome), tr("Estilo {nome}", nome=nome), None)
            self.atualizar()

    def _mudar_tamanho_tabela(self) -> None:
        if self._atualizando:
            return
        sel = [o for o in self._selecionados() if o.tipo == "tabela"]
        if len(sel) != 1:
            return
        l, c = self.sp_linhas.value(), self.sp_colunas.value()
        self._aplicar(sel, lambda o: tabela.redimensionar(o, l, c), tr("Tamanho da tabela"), None)
        self.atualizar()

    def _alternar_sem_contorno(self, sem: bool) -> None:
        if self._atualizando:
            return
        self._editar_prop("sem_contorno", bool(sem), ESTILIVEIS)
        self.atualizar()

    def _alternar_sem_fundo(self, sem_fundo: bool) -> None:
        if self._atualizando:
            return
        self._editar_prop("preenchimento", "" if sem_fundo else self._ultimo_fundo, ESTILIVEIS)
        self.atualizar()
