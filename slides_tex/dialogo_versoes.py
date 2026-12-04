"""File ▸ Version history…: list of the versions kept by `versoes.py`, with the slides of the chosen one.

"Restore" puts the chosen version in place of the project (the current state is kept as a version first, so a
restore can be undone by restoring that one); "Save a copy…" writes it as another `.slx`.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFileDialog, QHBoxLayout, QLabel, QListView, QListWidget,
                               QListWidgetItem, QMessageBox, QPushButton, QSplitter, QVBoxLayout, QWidget)

from . import projeto, servico_texto, versoes
from .desenho import renderizar_slide
from .idioma import tr
from .modelo import tem_texto

LARGURA_PREVIA = 200


def rotulo_data(d: datetime, agora: datetime | None = None) -> str:
    agora = agora or datetime.now()
    hora = d.strftime("%H:%M")
    if d.date() == agora.date():
        return tr("Hoje, {hora}", hora=hora)
    if d.date() == (agora - timedelta(days=1)).date():
        return tr("Ontem, {hora}", hora=hora)
    return d.strftime("%d/%m/%Y %H:%M")


class DialogoVersoes(QDialog):
    restaurar_pedido = Signal(str)        # path of the version to restore (the window does the work)

    def __init__(self, slx: str | Path, parent=None) -> None:
        super().__init__(parent)
        self.slx = Path(slx)
        self.setWindowTitle(tr("Histórico de versões: {nome}", nome=self.slx.stem))
        self.resize(980, 620)
        self.lista = QListWidget()
        self.lista.setMinimumWidth(240)
        self.previa = QListWidget()
        self.previa.setViewMode(QListView.IconMode)
        self.previa.setResizeMode(QListView.Adjust)
        self.previa.setMovement(QListView.Static)
        self.previa.setSpacing(8)
        self.previa.setSelectionMode(QListWidget.NoSelection)
        self.previa.setStyleSheet("QListWidget { background: palette(window); }")     # white slides stand out
        self.info = QLabel()
        self.info.setWordWrap(True)
        direita = QWidget()
        dl = QVBoxLayout(direita)
        dl.setContentsMargins(0, 0, 0, 0)
        dl.addWidget(self.info)
        dl.addWidget(self.previa, 1)
        div = QSplitter()
        div.addWidget(self.lista)
        div.addWidget(direita)
        div.setStretchFactor(1, 1)
        div.setSizes([260, 720])
        explica = QLabel(tr("O PowerTeX guarda uma versão quando o projeto é aberto e, enquanto você edita, no máximo "
                            "uma a cada 5 minutos. As antigas vão sendo afinadas: todas da última hora, uma por hora "
                            "no último dia, uma por dia no último mês e uma por semana depois. As imagens não são "
                            "copiadas: a versão usa os arquivos que estão hoje na pasta do projeto."))
        explica.setWordWrap(True)
        explica.setObjectName("cinza")
        explica.setStyleSheet("color: palette(placeholder-text);")
        self.bt_restaurar = QPushButton(tr("Restaurar esta versão"))
        self.bt_copia = QPushButton(tr("Salvar uma cópia…"))
        self.bt_restaurar.clicked.connect(self._restaurar)
        self.bt_copia.clicked.connect(self._salvar_copia)
        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        botoes.rejected.connect(self.reject)
        linha = QHBoxLayout()
        linha.addWidget(self.bt_restaurar)
        linha.addWidget(self.bt_copia)
        linha.addStretch(1)
        linha.addWidget(botoes)
        lay = QVBoxLayout(self)
        lay.addWidget(div, 1)
        lay.addWidget(explica)
        lay.addLayout(linha)
        self._apres = None
        self._redesenhar = QTimer(self, singleShot=True, interval=1500)     # once the LaTeX of the texts is ready
        self._redesenhar.timeout.connect(self._desenhar_previa)
        self.lista.currentRowChanged.connect(self._ao_escolher)
        self.recarregar()

    # ------------------------------------------------------------------ list
    def recarregar(self) -> None:
        self.versoes = versoes.listar(self.slx)
        try:
            atual = self.slx.read_bytes()
        except OSError:
            atual = b""
        self.lista.clear()
        for v in self.versoes:
            texto = rotulo_data(v.data)
            if v.motivo == versoes.MOTIVO_RESTAURAR:
                texto += "\n" + tr("(antes de restaurar outra)")
            try:
                if v.caminho.read_bytes() == atual:
                    texto += "\n" + tr("(igual à versão atual)")
            except OSError:
                pass
            it = QListWidgetItem(texto)
            it.setSizeHint(QSize(0, 44))
            self.lista.addItem(it)
        vazio = not self.versoes
        if vazio:
            self.info.setText(tr("Ainda não há versões guardadas deste projeto. Elas aparecem conforme você edita."))
            self.previa.clear()
        self.bt_restaurar.setEnabled(not vazio)
        self.bt_copia.setEnabled(not vazio)
        if not vazio:
            self.lista.setCurrentRow(0)

    def versao_escolhida(self) -> versoes.Versao | None:
        i = self.lista.currentRow()
        return self.versoes[i] if 0 <= i < len(self.versoes) else None

    def _ao_escolher(self, _i: int) -> None:
        v = self.versao_escolhida()
        self._apres = None
        if v is None:
            return
        try:
            self._apres = projeto.abrir(v.caminho, base=self.slx.parent)
        except projeto.ErroProjeto as e:
            self.info.setText(tr("Não foi possível ler esta versão:\n{e}", e=e))
            self.previa.clear()
            self.bt_restaurar.setEnabled(False)
            return
        try:
            igual = v.caminho.read_bytes() == self.slx.read_bytes()
        except OSError:
            igual = False
        self.bt_restaurar.setEnabled(not igual)
        self.bt_restaurar.setToolTip(tr("Esta versão é igual ao projeto como está agora.") if igual else "")
        n = len(self._apres.slides)
        self.info.setText(tr("{data}: {n} slide(s)", data=rotulo_data(v.data), n=n))
        servico = servico_texto.instancia()
        for s in self._apres.todos_os_slides():
            for o in s.objetos:
                if tem_texto(o):
                    servico.consultar(o)
        self._desenhar_previa()
        self._redesenhar.start()

    def _desenhar_previa(self) -> None:
        self.previa.clear()
        a = self._apres
        if a is None:
            return
        altura = round(LARGURA_PREVIA * a.altura / a.largura)
        self.previa.setIconSize(QSize(LARGURA_PREVIA, altura))
        for i, s in enumerate(a.slides):
            pm = renderizar_slide(s, a, LARGURA_PREVIA * 2)
            p = QPainter(pm)
            p.setPen(QPen(QColor(128, 128, 128), 2))
            p.drawRect(QRectF(1, 1, pm.width() - 2, pm.height() - 2))
            p.end()
            self.previa.addItem(QListWidgetItem(QIcon(pm), str(i + 1)))

    # ------------------------------------------------------------------ actions
    def _restaurar(self) -> None:
        v = self.versao_escolhida()
        if v is None:
            return
        r = QMessageBox.question(self, tr("Restaurar versão"),
                                 tr("Trocar o projeto pela versão de {data}?\n\nO projeto como está agora fica guardado "
                                    "no histórico (dá para voltar a ele).", data=rotulo_data(v.data)),
                                 QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if r == QMessageBox.Yes:
            self.restaurar_pedido.emit(str(v.caminho))
            self.recarregar()

    def _salvar_copia(self) -> None:
        v = self.versao_escolhida()
        if v is None or self._apres is None:
            return
        sugestao = self.slx.with_name(f"{self.slx.stem} ({v.data.strftime('%Y-%m-%d %H-%M')}){projeto.EXTENSAO}")
        destino, _ = QFileDialog.getSaveFileName(self, tr("Salvar uma cópia da versão"), str(sugestao),
                                                 tr(projeto.FILTRO_DIALOGO))
        if not destino:
            return
        try:
            projeto.salvar(projeto.abrir(v.caminho, base=self.slx.parent), destino)
        except projeto.ErroProjeto as e:
            QMessageBox.critical(self, tr("Não foi possível salvar"), str(e))
            return
        QMessageBox.information(self, tr("Cópia salva"), tr("A versão foi salva em:\n{destino}", destino=destino))
