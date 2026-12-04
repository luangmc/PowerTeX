"""Start screen (like the "Welcome" page of VS Code): shown when the program opens, covering the window, with
"Start" (new project, open, blank presentation) and the list of recent projects (with search).

It is a child widget of the main window placed above everything; the window decides what each request does
(signals below) and hides it when a project is opened (`JanelaPrincipal.esconder_tela_inicial`).
Esc or "Blank presentation" close the screen and leave the editor as it is.
"""

from __future__ import annotations

import os
import subprocess
import time
import unicodedata
from pathlib import Path

from PySide6.QtCore import QEvent, QObject, QSize, Qt, Signal
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import (QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QMenu, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from . import AUTOR, GITHUB, NOME, __version__, recentes
from .icones import icone
from .idioma import tr

PAPEL_CAMINHO = Qt.UserRole + 1
TAMANHO_LOGO = 76           # logo beside the name (px)
MIN_PARA_BUSCA = 6          # the search box appears when there are at least this many recent projects


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()


def quando(segundos_atras: float, data: float) -> str:
    """"agora há pouco", "há 5 min", "há 3 h", "ontem", "há 4 dias" or the date (dd/mm/yyyy)."""
    s = max(0.0, segundos_atras)
    if s < 90:
        return tr("agora há pouco")
    if s < 3600:
        return tr("há {n} min", n=int(s // 60))
    if s < 86400:
        return tr("há {n} h", n=int(s // 3600))
    if s < 2 * 86400:
        return tr("ontem")
    if s < 7 * 86400:
        return tr("há {n} dias", n=int(s // 86400))
    return time.strftime(tr("%d/%m/%Y"), time.localtime(data))


class _RotuloEncurtado(QLabel):
    """Label that shortens the text in the middle with "…" when it does not fit (long folder paths)."""

    def __init__(self, texto: str) -> None:
        super().__init__(texto)
        self._completo = texto
        self.setMinimumWidth(10)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)     # a long path does not widen the list

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        self.setText(self.fontMetrics().elidedText(self._completo, Qt.ElideMiddle, max(10, self.width())))


class _LinhaRecente(QWidget):
    """A project in the list: name in bold, folder below (gray) and how long ago it was changed."""

    def __init__(self, caminho: str) -> None:
        super().__init__()
        p = Path(caminho)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)       # the click goes to the list
        nome = QLabel(tr(p.stem))
        f = nome.font()
        f.setPointSizeF(f.pointSizeF() * 1.12)
        f.setBold(True)
        nome.setFont(f)
        pasta = _RotuloEncurtado(str(p.parent))
        pasta.setObjectName("cinza")
        try:
            data = os.path.getmtime(caminho)
            tempo = QLabel(quando(time.time() - data, data))
        except OSError:
            tempo = QLabel("")
        tempo.setObjectName("cinza")
        tempo.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        topo = QHBoxLayout()
        topo.setContentsMargins(0, 0, 0, 0)
        topo.addWidget(nome, 1)
        topo.addWidget(tempo)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 7, 12, 7)
        lay.setSpacing(1)
        lay.addLayout(topo)
        lay.addWidget(pasta)
        self.setToolTip(tr(caminho))


class TelaInicial(QWidget):
    abrir_pedido = Signal(str)        # path of a recent .slx
    novo_pedido = Signal()
    abrir_dialogo_pedido = Signal()
    em_branco_pedido = Signal()
    tutorial_pedido = Signal()
    mostrar_ao_abrir_mudou = Signal(bool)

    def __init__(self, janela: QWidget, mostrar_ao_abrir: bool = True) -> None:
        super().__init__(janela)
        self.setObjectName("telaInicial")
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setAutoFillBackground(True)
        self.setFocusPolicy(Qt.StrongFocus)

        titulo = QLabel(tr(NOME))
        ft = titulo.font()
        ft.setPointSizeF(ft.pointSizeF() * 2.6)
        ft.setBold(True)
        titulo.setFont(ft)
        sub = QLabel(tr("Slides com LaTeX de verdade  ·  versão {version__}", version__=__version__))
        sub.setObjectName("cinza")
        # the logo, beside the name (white version on a dark theme)
        self.logo = QLabel()
        self.logo.setObjectName("logo")
        self._mostrar_logo()

        # --- start
        col_esq = QVBoxLayout()
        col_esq.setSpacing(4)
        col_esq.addWidget(self._secao(tr("Começar")))
        self.bt_novo = self._botao("novo", tr("Novo projeto…"), tr("Cria uma pasta com o arquivo .slx (Ctrl+N)"), self.novo_pedido)
        self.bt_abrir = self._botao("abrir", tr("Abrir projeto…"), tr("Escolha a pasta de um projeto (Ctrl+O)"),
                                    self.abrir_dialogo_pedido)
        self.bt_branco = self._botao("novo_slide", tr("Apresentação em branco"),
                                     tr("Começa sem projeto (dá para salvar depois). Esc"), self.em_branco_pedido)
        self.bt_tutorial = self._botao("ajuda", tr("Tutorial"), tr("Abre um projeto que mostra as funcionalidades do PowerTeX"),
                                       self.tutorial_pedido)
        for b in (self.bt_novo, self.bt_abrir, self.bt_branco, self.bt_tutorial):
            col_esq.addWidget(b)
        col_esq.addStretch(1)

        # --- recent
        col_dir = QVBoxLayout()
        col_dir.setSpacing(6)
        col_dir.addWidget(self._secao(tr("Recentes")))
        self.busca = QLineEdit()
        self.busca.setPlaceholderText(tr("Procurar nos projetos recentes…"))
        self.busca.setClearButtonEnabled(True)
        self.busca.textChanged.connect(self._filtrar)
        self.busca.installEventFilter(self)
        self.lista = QListWidget()
        self.lista.setFrameShape(QFrame.NoFrame)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.lista.setVerticalScrollMode(QListWidget.ScrollPerPixel)
        self.lista.setContextMenuPolicy(Qt.CustomContextMenu)
        self.lista.customContextMenuRequested.connect(self._menu_recente)
        self.lista.itemActivated.connect(self._abrir_item)
        self.lista.itemClicked.connect(self._abrir_item)
        self.vazio = QLabel(tr("Nenhum projeto aberto recentemente.\nUse “Novo projeto” ou “Abrir projeto”."))
        self.vazio.setObjectName("cinza")
        self.vazio.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.nada_achado = QLabel(tr("Nenhum projeto recente com esse nome."))
        self.nada_achado.setObjectName("cinza")
        col_dir.addWidget(self.busca)
        col_dir.addWidget(self.lista, 1)
        col_dir.addWidget(self.vazio, 1)
        col_dir.addWidget(self.nada_achado)

        colunas = QHBoxLayout()
        colunas.setSpacing(48)
        colunas.addLayout(col_esq, 2)
        colunas.addLayout(col_dir, 5)

        self.ck_mostrar = QCheckBox(tr("Mostrar esta tela ao abrir o PowerTeX"))
        self.ck_mostrar.setChecked(mostrar_ao_abrir)
        self.ck_mostrar.toggled.connect(self.mostrar_ao_abrir_mudou)

        miolo = QWidget()
        miolo.setObjectName("miolo")
        miolo.setMaximumWidth(1000)
        lm = QVBoxLayout(miolo)
        lm.setContentsMargins(40, 36, 40, 24)
        lm.setSpacing(6)
        cabeca = QHBoxLayout()
        cabeca.setSpacing(16)
        cabeca.addWidget(self.logo, 0, Qt.AlignVCenter)
        nomes = QVBoxLayout()
        nomes.setSpacing(2)
        nomes.addStretch(1)
        nomes.addWidget(titulo)
        nomes.addWidget(sub)
        nomes.addStretch(1)
        cabeca.addLayout(nomes, 1)
        lm.addLayout(cabeca)
        lm.addSpacing(28)
        lm.addLayout(colunas, 1)
        lm.addSpacing(12)
        rodape = QHBoxLayout()
        rodape.addWidget(self.ck_mostrar)
        rodape.addStretch(1)
        # the author's signature, with the link to the GitHub page
        endereco = GITHUB.replace("https://", "")
        self.assinatura = QLabel(tr("by {autor}", autor=AUTOR) + f' · <a href="{GITHUB}">{endereco}</a>')
        self.assinatura.setTextFormat(Qt.RichText)
        self.assinatura.setOpenExternalLinks(True)
        self.assinatura.setObjectName("assinatura")
        rodape.addWidget(self.assinatura)
        lm.addLayout(rodape)

        externo = QHBoxLayout(self)
        externo.setContentsMargins(0, 0, 0, 0)
        externo.addStretch(1)
        externo.addWidget(miolo, 100)
        externo.addStretch(1)

        self.setStyleSheet("""
            #telaInicial { background: palette(window); }
            QLabel#cinza { color: palette(placeholder-text); }
            QLabel#assinatura { color: palette(placeholder-text); font-style: italic; }
            QLabel#secao { color: palette(placeholder-text); font-weight: bold; letter-spacing: 1px; }
            QPushButton#acao { text-align: left; padding: 9px 12px; border: none; border-radius: 6px;
                               background: transparent; color: palette(highlight); font-size: 11pt; }
            QPushButton#acao:hover { background: palette(base); }
            QListWidget { background: transparent; outline: none; }
            QListWidget::item { border-radius: 6px; margin: 1px 0; }
            QListWidget::item:hover { background: palette(base); }
            QListWidget::item:selected { background: palette(base); color: palette(text); }
        """)
        janela.installEventFilter(self)
        self.atualizar()
        self.hide()

    # ------------------------------------------------------------ building
    def _mostrar_logo(self) -> None:
        from .icone_app import logo
        fundo = self.palette().color(self.palette().ColorRole.Window)
        self.logo.setPixmap(logo(TAMANHO_LOGO, escuro=fundo.lightness() < 128, razao_pixel=self.devicePixelRatioF()))
        self.logo.setFixedSize(TAMANHO_LOGO, TAMANHO_LOGO)

    def changeEvent(self, ev) -> None:
        super().changeEvent(ev)
        if ev.type() == QEvent.PaletteChange and hasattr(self, "logo"):      # light/dark theme switched
            self._mostrar_logo()

    @staticmethod
    def _secao(texto: str) -> QLabel:
        lb = QLabel(texto.upper())
        lb.setObjectName("secao")
        return lb

    def _botao(self, nome_icone: str, texto: str, dica: str, sinal) -> QPushButton:
        b = QPushButton("  " + texto)
        b.setProperty("nome_icone", nome_icone)
        b.setIcon(icone(nome_icone, self.palette().color(QPalette.Highlight)))
        b.setIconSize(QSize(22, 22))
        b.setObjectName("acao")
        b.setToolTip(tr(dica))
        b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(sinal)
        return b

    def atualizar(self) -> None:
        """Rebuilds the list with the recent projects that still exist."""
        self.lista.clear()
        for c in recentes.lista():
            it = QListWidgetItem()
            it.setData(PAPEL_CAMINHO, c)
            linha = _LinhaRecente(c)
            it.setSizeHint(linha.sizeHint())
            self.lista.addItem(it)
            self.lista.setItemWidget(it, linha)
        n = self.lista.count()
        self.busca.setVisible(n >= MIN_PARA_BUSCA)
        self.lista.setVisible(n > 0)
        self.vazio.setVisible(n == 0)
        self._filtrar(self.busca.text())

    def _filtrar(self, texto: str) -> None:
        termo = _sem_acento(texto.strip())
        visiveis = 0
        for i in range(self.lista.count()):
            it = self.lista.item(i)
            c = it.data(PAPEL_CAMINHO)
            mostra = not termo or termo in _sem_acento(Path(c).stem) or termo in _sem_acento(c)
            it.setHidden(not mostra)
            visiveis += mostra
        self.nada_achado.setVisible(self.lista.count() > 0 and visiveis == 0)
        primeiro = next((self.lista.item(i) for i in range(self.lista.count()) if not self.lista.item(i).isHidden()), None)
        self.lista.setCurrentItem(primeiro if termo else None)

    def caminhos_visiveis(self) -> list[str]:
        return [self.lista.item(i).data(PAPEL_CAMINHO) for i in range(self.lista.count()) if not self.lista.item(i).isHidden()]

    # ------------------------------------------------------------ actions
    def _abrir_item(self, it: QListWidgetItem) -> None:
        if it is not None:
            self.abrir_pedido.emit(it.data(PAPEL_CAMINHO))

    def _menu_recente(self, pos) -> None:
        it = self.lista.itemAt(pos)
        if it is None:
            return
        c = it.data(PAPEL_CAMINHO)
        menu = QMenu(tr(self))
        menu.addAction(tr("Abrir"), lambda: self.abrir_pedido.emit(c))
        menu.addAction(tr("Mostrar na pasta"), lambda: subprocess.Popen(["explorer", "/select,", str(Path(c))]))
        menu.addSeparator()
        menu.addAction(tr("Tirar da lista"), lambda: self.remover(c))
        menu.exec(self.lista.viewport().mapToGlobal(pos))

    def remover(self, caminho: str) -> None:
        """Removes the project from the recent list (the file stays where it is)."""
        recentes.remover(caminho)
        self.atualizar()

    # ------------------------------------------------------------ showing
    def mostrar(self) -> None:
        cor = self.palette().color(QPalette.Highlight)          # (the light/dark theme may have changed)
        for b in (self.bt_novo, self.bt_abrir, self.bt_branco, self.bt_tutorial):
            b.setIcon(icone(b.property("nome_icone"), cor))
        self.atualizar()
        self.busca.clear()
        self.setGeometry(self.parentWidget().rect())
        self.show()
        self.raise_()
        (self.busca if self.busca.isVisible() else self).setFocus()

    def eventFilter(self, obj: QObject, ev: QEvent) -> bool:
        if obj is self.parentWidget() and ev.type() == QEvent.Resize and self.isVisible():
            self.setGeometry(self.parentWidget().rect())          # follows the window
        elif obj is self.busca and ev.type() == QEvent.KeyPress:
            if ev.key() in (Qt.Key_Down, Qt.Key_Up):              # arrow keys in the search box move through the list
                self.lista.setFocus()
                self.keyPressEvent(ev)
                return True
            if ev.key() in (Qt.Key_Return, Qt.Key_Enter):         # Enter opens the first match
                vis = self.caminhos_visiveis()
                it = self.lista.currentItem()
                if it is not None and not it.isHidden():
                    self._abrir_item(it)
                elif vis:
                    self.abrir_pedido.emit(vis[0])
                return True
            if ev.key() == Qt.Key_Escape:
                if self.busca.text():
                    self.busca.clear()
                else:
                    self.em_branco_pedido.emit()
                return True
        return super().eventFilter(obj, ev)

    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key_Escape:
            self.em_branco_pedido.emit()
        elif ev.key() in (Qt.Key_Down, Qt.Key_Up) and self.lista.count():
            QListWidget.keyPressEvent(self.lista, ev)
            if self.lista.currentItem() is None:
                self.lista.setCurrentRow(0)
            self.lista.setFocus()
        elif ev.key() in (Qt.Key_Return, Qt.Key_Enter) and self.lista.currentItem() is not None:
            self._abrir_item(self.lista.currentItem())
        elif ev.text() and ev.text().isprintable() and self.busca.isVisible():     # typing already searches
            self.busca.setFocus()
            self.busca.setText(self.busca.text() + ev.text())
        else:
            super().keyPressEvent(ev)
