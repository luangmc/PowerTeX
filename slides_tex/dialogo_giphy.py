""""GIFs and stickers (GIPHY)" window: searches GIPHY, shows the previews moving and downloads the chosen one.

Without a GIPHY key, shows the steps to create one (free) and a field to paste it.
When a GIF is chosen, it is downloaded to `<dados>/giphy/` and the window closes with `arquivo_escolhido` filled in;
the caller inserts the file on the slide (which copies it into the project folder, like any image).
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QMovie
from PySide6.QtNetwork import QNetworkAccessManager, QNetworkReply, QNetworkRequest
from PySide6.QtWidgets import (QDialog, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QStackedWidget, QTabBar, QVBoxLayout, QWidget)

from . import giphy
from .config import pasta_dados
from .idioma import tr

LARGURA_CELULA = 168
ALTURA_CELULA = 120
ESPACO = 8
ESPERA_DIGITAR_MS = 450
TEMPO_LIMITE_MS = 20000


def pasta_downloads() -> Path:
    p = pasta_dados() / "giphy"
    p.mkdir(parents=True, exist_ok=True)
    return p


class _Celula(QLabel):
    """A preview (small moving GIF). Click = choose."""
    clicada = Signal(object)

    def __init__(self, resultado: giphy.Resultado) -> None:
        super().__init__()
        self.resultado = resultado
        self.setFixedSize(LARGURA_CELULA, ALTURA_CELULA)
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(resultado.titulo or "GIF")
        self.setObjectName("celula")
        self.setText("…")
        self._buffer: QBuffer | None = None
        self._filme: QMovie | None = None

    def mostrar(self, dados: bytes) -> None:
        self._buffer = QBuffer(self)
        self._buffer.setData(QByteArray(dados))
        self._buffer.open(QIODevice.ReadOnly)
        filme = QMovie(self._buffer, QByteArray(b"gif"), self)
        if not filme.isValid():
            self.setText(tr("(prévia indisponível)"))
            return
        filme.jumpToFrame(0)
        tam = filme.currentImage().size()
        if tam.width() > 0 and tam.height() > 0:
            filme.setScaledSize(tam.scaled(QSize(LARGURA_CELULA - 8, ALTURA_CELULA - 8), Qt.KeepAspectRatio))
        self._filme = filme
        self.setMovie(filme)
        filme.start()

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.LeftButton:
            self.clicada.emit(self.resultado)


class DialogoGiphy(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("GIFs e stickers (GIPHY)"))
        self.resize(780, 620)
        self.arquivo_escolhido: Path | None = None
        self.rede = QNetworkAccessManager(self)
        self._geracao = 0                  # each new search invalidates the late answers of the previous one
        self._offset = 0
        self._total = 0
        self._baixando = False
        self.paginas = QStackedWidget()
        self.paginas.addWidget(self._pagina_chave())
        self.paginas.addWidget(self._pagina_busca())
        lay = QVBoxLayout(self)
        lay.addWidget(self.paginas)
        self.setStyleSheet("QLabel#celula { background: rgba(128,128,128,40); border-radius: 6px; }"
                           "QLabel#celula:hover { background: rgba(26,115,232,60); }")
        self._timer_busca = QTimer(self, singleShot=True, interval=ESPERA_DIGITAR_MS)
        self._timer_busca.timeout.connect(self.buscar)
        if giphy.chave():
            self.paginas.setCurrentIndex(1)
            QTimer.singleShot(0, self.buscar)
        else:
            self.paginas.setCurrentIndex(0)

    # ------------------------------------------------------------ pages
    def _pagina_chave(self) -> QWidget:
        w = QWidget()
        titulo = QLabel(tr("<h3>Para procurar GIFs e stickers, o GIPHY pede uma chave (é gratuita)</h3>"))
        passos = QLabel(
            tr("<ol>"
            "<li>Clique em <b>Abrir o site do GIPHY</b>. Se ele pedir para entrar, clique em <b>Create Account</b> "
            "(criar conta, com e-mail e senha) ou faça login; depois clique <b>de novo</b> em <b>Abrir o site do GIPHY</b>.</li>"
            "<li>Deve aparecer a criação da chave (se não aparecer, clique em <b>Create an API Key</b>).</li>"
            "<li>Se perguntar entre <b>API</b> e <b>SDK</b>, escolha <b>API</b> e avance (<b>Next Step</b>). "
            "Dê um nome qualquer (ex.: <i>PowerTeX</i>), aceite os termos e confirme.</li>"
            "<li>Copie a chave que aparece na lista (<b>Your API Keys</b>: um código de letras e números) e cole aqui embaixo.</li>"
            "</ol>"
            "<p>Você só faz isso uma vez. A chave fica guardada neste computador; o PowerTeX manda ao GIPHY "
            "apenas a chave e o que você procurar.</p>"))
        passos.setWordWrap(True)
        passos.setTextFormat(Qt.RichText)
        bt_site = QPushButton(tr("Abrir o site do GIPHY"))
        bt_site.clicked.connect(lambda: QDesktopServices.openUrl(QUrl(giphy.SITE_CHAVE)))
        self.ed_chave = QLineEdit()
        self.ed_chave.setPlaceholderText(tr("Cole aqui a API Key do GIPHY"))
        self.ed_chave.setText(giphy.chave())
        self.bt_salvar_chave = QPushButton(tr("Salvar e começar"))
        self.bt_salvar_chave.setDefault(True)
        self.bt_salvar_chave.clicked.connect(self.salvar_chave)
        self.lbl_chave = QLabel("")
        self.lbl_chave.setWordWrap(True)
        linha = QHBoxLayout()
        linha.addWidget(self.ed_chave, 1)
        linha.addWidget(self.bt_salvar_chave)
        lay = QVBoxLayout(w)
        lay.addWidget(titulo)
        lay.addWidget(passos)
        lay.addWidget(bt_site, 0, Qt.AlignLeft)
        lay.addSpacing(10)
        lay.addLayout(linha)
        lay.addWidget(self.lbl_chave)
        lay.addStretch(1)
        return w

    def _pagina_busca(self) -> QWidget:
        w = QWidget()
        self.abas = QTabBar()
        for t in giphy.TIPOS:
            self.abas.addTab(tr(giphy.NOME_TIPO[t]))
        self.abas.currentChanged.connect(lambda _i: self.buscar())
        self.ed_busca = QLineEdit()
        self.ed_busca.setPlaceholderText(tr("Procurar no GIPHY (ex.: aplausos, física, obrigado)…"))
        self.ed_busca.setClearButtonEnabled(True)
        self.ed_busca.textChanged.connect(lambda _t: self._timer_busca.start())
        self.ed_busca.returnPressed.connect(self.buscar)
        topo = QHBoxLayout()
        topo.addWidget(self.abas)
        topo.addWidget(self.ed_busca, 1)

        self.grade_w = QWidget()
        self.grade = QGridLayout(self.grade_w)
        self.grade.setSpacing(ESPACO)
        self.grade.setAlignment(Qt.AlignTop | Qt.AlignLeft)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(self.grade_w)
        self.rolagem = rolagem
        self._colunas = 4
        self.bt_mais = QPushButton(tr("Mostrar mais"))
        self.bt_mais.clicked.connect(lambda: self.buscar(continuar=True))

        self.lbl_status = QLabel("")
        self.lbl_status.setWordWrap(True)
        bt_trocar = QPushButton(tr("Trocar chave"))
        bt_trocar.setFlat(True)
        bt_trocar.clicked.connect(lambda: self.paginas.setCurrentIndex(0))
        selo = QLabel(tr("<b>Powered by GIPHY</b>"))
        selo.setToolTip(tr("GIFs e stickers fornecidos pelo GIPHY (giphy.com)"))
        rodape = QHBoxLayout()
        rodape.addWidget(self.lbl_status, 1)
        rodape.addWidget(bt_trocar)
        rodape.addWidget(selo)

        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(topo)
        lay.addWidget(rolagem, 1)
        lay.addWidget(self.bt_mais, 0, Qt.AlignHCenter)
        lay.addLayout(rodape)
        return w

    # ------------------------------------------------------------ network
    def _get(self, url: str) -> QNetworkReply:
        req = QNetworkRequest(QUrl(url))
        req.setHeader(QNetworkRequest.UserAgentHeader, "PowerTeX")
        req.setTransferTimeout(TEMPO_LIMITE_MS)
        return self.rede.get(req)

    @staticmethod
    def _http(resp: QNetworkReply) -> int:
        return int(resp.attribute(QNetworkRequest.HttpStatusCodeAttribute) or 0)

    @staticmethod
    def _sem_rede(resp: QNetworkReply) -> bool:
        return resp.error() != QNetworkReply.NoError and DialogoGiphy._http(resp) == 0

    # ------------------------------------------------------------ key
    def salvar_chave(self) -> None:
        valor = self.ed_chave.text().strip()
        if not valor:
            self.lbl_chave.setText(tr("Cole a chave no campo acima."))
            return
        self.lbl_chave.setText(tr("Conferindo a chave…"))
        self.bt_salvar_chave.setEnabled(False)
        resp = self._get(giphy.url_busca("gifs", "", valor, 0, 1))
        resp.finished.connect(lambda: self._chave_conferida(resp, valor))

    def _chave_conferida(self, resp: QNetworkReply, valor: str) -> None:
        self.bt_salvar_chave.setEnabled(True)
        codigo = self._http(resp)
        resp.deleteLater()
        if self._sem_rede(resp):
            self.lbl_chave.setText(tr("Sem conexão com o GIPHY. Confira a internet e tente de novo."))
            return
        if codigo != 200:
            self.lbl_chave.setText(giphy.erro_da_resposta(codigo, None))
            return
        giphy.definir_chave(valor)
        self.lbl_chave.setText("")
        self.paginas.setCurrentIndex(1)
        self.buscar()

    # ------------------------------------------------------------ search
    @property
    def tipo(self) -> str:
        return giphy.TIPOS[max(0, self.abas.currentIndex())]

    def _limpar_grade(self) -> None:
        while self.grade.count():
            it = self.grade.takeAt(0)
            if it.widget() is not None:
                it.widget().deleteLater()

    def buscar(self, continuar: bool = False) -> None:
        self._timer_busca.stop()
        if not continuar:
            self._geracao += 1
            self._offset = 0
            self._limpar_grade()
        termo = self.ed_busca.text()
        self.lbl_status.setText(tr("Procurando…") if termo.strip() else tr("Mais populares agora…"))
        self.bt_mais.setVisible(False)
        geracao = self._geracao
        resp = self._get(giphy.url_busca(self.tipo, termo, giphy.chave(), self._offset))
        resp.finished.connect(lambda: self._resultados(resp, geracao))

    def _resultados(self, resp: QNetworkReply, geracao: int) -> None:
        resp.deleteLater()
        if geracao != self._geracao:
            return                                      # answer of an old search
        codigo = self._http(resp)
        dados_brutos = bytes(resp.readAll())
        try:
            dados = json.loads(dados_brutos.decode("utf-8")) if dados_brutos else {}
        except ValueError:
            dados = {}
        if self._sem_rede(resp):
            self.lbl_status.setText(tr("Sem conexão com o GIPHY. Confira a internet e tente de novo."))
            return
        if codigo != 200:
            self.lbl_status.setText(giphy.erro_da_resposta(codigo, dados))
            return
        resultados, total = giphy.interpretar(dados)
        self._total = total
        inicio = self.grade.count()
        for k, r in enumerate(resultados):
            c = _Celula(r)
            c.clicada.connect(self.escolher)
            n = inicio + k
            self.grade.addWidget(c, n // self._colunas, n % self._colunas)
            pr = self._get(r.previa)
            pr.finished.connect(lambda pr=pr, c=c, g=geracao: self._previa(pr, c, g))
        self._offset += len(resultados)
        if not self.grade.count():
            self.lbl_status.setText(tr("Nada encontrado. Tente outra palavra (em inglês costuma ter mais resultados)."))
        else:
            self.lbl_status.setText(tr("Clique num GIF para colocá-lo no slide."))
        self.bt_mais.setVisible(bool(resultados) and self._offset < self._total)

    def _previa(self, resp: QNetworkReply, celula: _Celula, geracao: int) -> None:
        resp.deleteLater()
        if geracao != self._geracao:
            return
        try:
            if resp.error() == QNetworkReply.NoError:
                celula.mostrar(bytes(resp.readAll()))
            else:
                celula.setText(tr("(prévia indisponível)"))
        except RuntimeError:          # the cell was already deleted (new search)
            pass

    def _colunas_que_cabem(self) -> int:
        largura = self.rolagem.viewport().width() - 2 * ESPACO
        return max(2, largura // (LARGURA_CELULA + ESPACO))

    def resizeEvent(self, ev) -> None:
        super().resizeEvent(ev)
        n = self._colunas_que_cabem()
        if n != self._colunas:                         # rearranges the previews for the new width
            self._colunas = n
            celulas = self.celulas()
            for c in celulas:
                self.grade.removeWidget(c)
            for k, c in enumerate(celulas):
                self.grade.addWidget(c, k // n, k % n)

    def celulas(self) -> list[_Celula]:
        return [self.grade.itemAt(i).widget() for i in range(self.grade.count())
                if isinstance(self.grade.itemAt(i).widget(), _Celula)]

    # ------------------------------------------------------------ choosing
    def escolher(self, r: giphy.Resultado) -> None:
        if self._baixando:
            return
        self._baixando = True
        self.lbl_status.setText(tr("Baixando o GIF…"))
        tipo = self.tipo
        resp = self._get(r.arquivo)
        resp.finished.connect(lambda: self._baixado(resp, r, tipo))

    def _baixado(self, resp: QNetworkReply, r: giphy.Resultado, tipo: str) -> None:
        self._baixando = False
        resp.deleteLater()
        if resp.error() != QNetworkReply.NoError:
            self.lbl_status.setText(tr("Não foi possível baixar esse GIF. Tente de novo ou escolha outro."))
            return
        destino = pasta_downloads() / giphy.nome_do_arquivo(r, tipo)
        try:
            destino.write_bytes(bytes(resp.readAll()))
        except OSError as e:
            self.lbl_status.setText(tr("Não foi possível gravar o GIF: {e}", e=e))
            return
        self.arquivo_escolhido = destino
        self.accept()
