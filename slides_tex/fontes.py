"""List of fonts offered to the user.

By default a set of common fonts is shown (those that are installed), plus Montserrat (a LaTeX font).
With "More fonts…" the user can add any other font: one of the computer or one of the LaTeX catalog
(`fontes_latex`), which MiKTeX downloads by itself when it is chosen or when a document uses it.
The chosen ones are saved.
"""

from __future__ import annotations

import shutil
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, QProcess, QSettings, Qt, Signal
from PySide6.QtGui import QFont, QFontDatabase
from PySide6.QtWidgets import (QApplication, QComboBox, QDialog, QDialogButtonBox, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QProgressDialog, QStyle,
                               QTabWidget, QVBoxLayout, QWidget)

from . import fontes_latex
from .config import configuracoes
from .idioma import N_, tr

# Default set (only the installed ones are used). "Latin Modern Roman" is the LaTeX font.
PADRAO = ["Arial", "Calibri", "Cambria", "Century Gothic", "Comic Sans MS", "Consolas",
          "Courier New", "Georgia", "Impact", "Palatino Linotype", "Segoe UI", "Tahoma",
          "Times New Roman", "Trebuchet MS", "Verdana", "Latin Modern Roman", "Latin Modern Sans"]
SEMPRE = {"Latin Modern Roman", "Latin Modern Sans"}   # comes with MiKTeX, even if not installed in Windows
LATEX_PADRAO = ["Montserrat"]                          # LaTeX catalog fonts always offered (installed when used)

NOMES_CATEGORIAS = {"sans": N_("Sem serifa"), "serif": N_("Com serifa"), "mono": N_("Monoespaçada"),
                    "deco": N_("Decorativa")}

# LaTeX fonts (Latin Modern) the editor also needs to see: XeLaTeX finds them by itself, Qt only if they are registered.
ARQUIVOS_LATEX = ("lmsans10-regular", "lmsans10-bold", "lmsans10-oblique", "lmsans10-boldoblique",
                  "lmroman10-regular", "lmroman10-bold", "lmroman10-italic", "lmroman10-bolditalic",
                  "lmmono10-regular", "lmmono10-italic")


def pasta_fontes_latex() -> Path | None:
    """Folder of MiKTeX's Latin Modern fonts (found from xelatex), or None if not found."""
    exe = shutil.which("xelatex")
    if exe:
        for pai in Path(exe).resolve().parents:
            p = pai / "fonts" / "opentype" / "public" / "lm"
            if p.is_dir():
                return p
    return None


_registradas: set[str] = set()


def registrar_no_qt(nome: str) -> bool:
    """Makes an installed LaTeX catalog font visible to Qt (editor, preview), under the name used in the program.
    False if it is not an installed catalog font."""
    if nome in _registradas:
        return True
    arqs = fontes_latex.arquivos(nome)
    if not arqs:
        return False
    familias: list[str] = []
    for estilo, arq in arqs.items():
        i = QFontDatabase.addApplicationFont(str(arq))
        if i >= 0:
            fams = QFontDatabase.applicationFontFamilies(i)
            if estilo == "regular":
                familias = fams + familias
            else:
                familias += fams
    if familias and nome not in familias:
        # the font calls itself something else inside the file (e.g. "Roboto Condensed" → "Roboto Condensed Light"…)
        QFont.insertSubstitution(nome, familias[0])
    _registradas.add(nome)
    return True


def registrar_fontes_do_latex() -> int:
    """Makes the LaTeX fonts available to Qt (Latin Modern and the installed catalog fonts offered in the list),
    so the text being edited shows in the same font as the PDF. Returns how many fonts/files were registered."""
    n = 0
    for nome in LATEX_PADRAO + extras():
        if fontes_latex.no_catalogo(nome) and registrar_no_qt(nome):
            n += 1
    pasta = pasta_fontes_latex()
    if pasta is None:
        return n
    for nome in ARQUIVOS_LATEX:
        arq = pasta / (nome + ".otf")
        if arq.is_file() and QFontDatabase.addApplicationFont(str(arq)) >= 0:
            n += 1
    return n


def _cfg() -> QSettings:
    return configuracoes()


def extras() -> list[str]:
    v = _cfg().value("fontes_extras", [])
    return [v] if isinstance(v, str) else list(v or [])


def adicionar_extra(nome: str) -> None:
    lista = extras()
    if nome not in lista and nome not in PADRAO and nome not in LATEX_PADRAO:
        lista.append(nome)
        _cfg().setValue("fontes_extras", lista)


def disponiveis() -> list[str]:
    """Fonts offered in the list: installed default set + LaTeX defaults + chosen extras."""
    instaladas = set(QFontDatabase.families())
    base = [f for f in PADRAO if f in instaladas or f in SEMPRE]
    base += [f for f in LATEX_PADRAO if f not in base]
    return base + [f for f in extras() if f not in base]


class InstaladorFontes(QObject):
    """Installs the MiKTeX packages of LaTeX catalog fonts in the background (one installation at a time;
    requests made meanwhile wait in line). `terminou(ok, names, message)` at the end of each one."""

    terminou = Signal(bool, list, str)
    comecou = Signal(list)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._proc: QProcess | None = None
        self._nomes: list[str] = []
        self._fila: list[str] = []

    def ocupado(self) -> bool:
        return self._proc is not None

    def instalando(self) -> list[str]:
        return list(self._nomes) + list(self._fila)

    def instalar(self, nomes) -> bool:
        """Starts (or queues) the installation of the missing fonts among `nomes`. False if there is nothing to do."""
        falta = [n for n in fontes_latex.faltando(nomes) if n not in self._nomes and n not in self._fila]
        if not falta:
            return bool(set(nomes) & set(self.instalando()))
        if self._proc is not None:
            self._fila += falta
            return True
        return self._iniciar(falta)

    def _iniciar(self, nomes: list[str]) -> bool:
        cmd = fontes_latex.comando_instalar(fontes_latex.pacotes_de(nomes))
        if cmd is None:
            self.terminou.emit(False, nomes, tr("O gerenciador de pacotes do MiKTeX não foi encontrado."))
            return False
        self._nomes = nomes
        self._proc = QProcess(self)
        self._proc.setProcessChannelMode(QProcess.MergedChannels)
        self._proc.finished.connect(self._ao_terminar)
        self._proc.errorOccurred.connect(self._ao_erro)
        self._proc.start(cmd[0], cmd[1:])
        self.comecou.emit(list(nomes))
        return True

    def _ao_erro(self, erro) -> None:
        if erro == QProcess.FailedToStart:
            self._ao_terminar(-1, None)

    def _ao_terminar(self, codigo: int, _status) -> None:
        proc, nomes = self._proc, self._nomes
        if proc is None:
            return
        saida = bytes(proc.readAll()).decode("utf-8", "replace").strip()
        proc.deleteLater()
        self._proc, self._nomes = None, []
        fontes_latex.esquecer_raizes()
        falta = fontes_latex.faltando(nomes)
        for n in nomes:
            if n not in falta:
                registrar_no_qt(n)
        ok = codigo == 0 and not falta
        self.terminou.emit(ok, nomes, "" if ok else (saida[-500:] or tr("O MiKTeX não conseguiu instalar o pacote.")))
        if self._fila:
            fila, self._fila = self._fila, []
            pendentes = fontes_latex.faltando(fila)
            if pendentes:
                self._iniciar(pendentes)

    def esperar(self, nomes, parent: QWidget | None = None) -> tuple[bool, str]:
        """Installs `nomes` showing a progress window and waits (the interface keeps responding)."""
        resultado = [True, ""]
        if not fontes_latex.faltando(nomes):
            return True, ""
        laco = QEventLoop()

        def fim(ok: bool, quais: list, msg: str) -> None:
            if set(quais) & set(nomes):
                resultado[0], resultado[1] = ok and not fontes_latex.faltando(nomes), msg
                if not fontes_latex.faltando(nomes) or not ok:
                    laco.quit()

        self.terminou.connect(fim)
        progresso = QProgressDialog(tr("Baixando a fonte {nome} do MiKTeX…", nome=", ".join(nomes)), "", 0, 0, parent)
        progresso.setWindowTitle(tr("Instalando fonte"))
        progresso.setCancelButton(None)
        progresso.setWindowModality(Qt.WindowModal)
        progresso.setMinimumDuration(0)
        progresso.show()
        try:
            if self.instalar(nomes) and fontes_latex.faltando(nomes):
                laco.exec()
            elif fontes_latex.faltando(nomes):
                resultado[0] = False
        finally:
            self.terminou.disconnect(fim)
            progresso.close()
        return resultado[0], resultado[1]


_instalador: InstaladorFontes | None = None


def instalador() -> InstaladorFontes:
    """The program's single font installer (MiKTeX does not like two installations at once)."""
    global _instalador
    if _instalador is None:
        _instalador = InstaladorFontes(QApplication.instance())
    return _instalador


class DialogoFontes(QDialog):
    """Choose a font: one installed in the computer or one of the LaTeX (MiKTeX) catalog."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Mais fontes"))
        self.resize(500, 580)
        self.filtro = QLineEdit()
        self.filtro.setPlaceholderText(tr("Buscar fonte…"))
        self.abas = QTabWidget()

        # LaTeX catalog
        pag_latex = QWidget()
        lay_l = QVBoxLayout(pag_latex)
        self.cb_categoria = QComboBox()
        self.cb_categoria.addItem(tr("Todas"), "")
        for chave in fontes_latex.CATEGORIAS:
            self.cb_categoria.addItem(tr(NOMES_CATEGORIAS[chave]), chave)
        linha = QHBoxLayout()
        linha.addWidget(QLabel(tr("Tipo:")))
        linha.addWidget(self.cb_categoria, 1)
        lay_l.addLayout(linha)
        self.lista_latex = QListWidget()
        self.lista_latex.setObjectName("fontes")      # (font names: not translated)
        lay_l.addWidget(self.lista_latex, 1)
        aviso = QLabel(tr("As fontes com a seta ainda não estão no seu computador: o MiKTeX as baixa quando "
                          "você escolhe uma (precisa de internet). Elas ficam iguais no editor e no PDF."))
        aviso.setWordWrap(True)
        lay_l.addWidget(aviso)
        self._icone_ok = self.style().standardIcon(QStyle.SP_DialogApplyButton)
        self._icone_baixar = self.style().standardIcon(QStyle.SP_ArrowDown)

        # computer fonts
        pag_pc = QWidget()
        lay_p = QVBoxLayout(pag_pc)
        lay_p.addWidget(QLabel(tr("Fontes instaladas no seu computador:")))
        self.lista = QListWidget()
        self.lista.setObjectName("fontes")
        self.todas = sorted(QFontDatabase.families())
        lay_p.addWidget(self.lista, 1)

        self.abas.addTab(pag_latex, tr("Fontes do LaTeX"))
        self.abas.addTab(pag_pc, tr("Fontes do computador"))
        self.previa = QLabel()
        self.previa.setAlignment(Qt.AlignCenter)
        self.previa.setMinimumHeight(54)
        self.previa.setWordWrap(True)

        botoes = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        botoes.accepted.connect(self.accept)
        botoes.rejected.connect(self.reject)
        lay = QVBoxLayout(self)
        lay.addWidget(self.filtro)
        lay.addWidget(self.abas, 1)
        lay.addWidget(self.previa)
        lay.addWidget(botoes)
        self.filtro.textChanged.connect(self._filtrar)
        self.cb_categoria.currentIndexChanged.connect(lambda _i: self._filtrar(self.filtro.text()))
        self.abas.currentChanged.connect(lambda _i: self._mostrar_previa())
        for lista in (self.lista, self.lista_latex):
            lista.itemDoubleClicked.connect(lambda _i: self.accept())
            lista.currentItemChanged.connect(lambda *_a: self._mostrar_previa())
        self._filtrar("")

    def _filtrar(self, texto: str) -> None:
        texto = texto.lower()
        self.lista.clear()
        self.lista.addItems([f for f in self.todas if texto in f.lower()])
        cat = self.cb_categoria.currentData()
        self.lista_latex.clear()
        for nome in fontes_latex.CATALOGO:          # (already in display order: each family, then its weights)
            if texto in nome.lower() and (not cat or fontes_latex.categoria_de(nome) == cat):
                ok = fontes_latex.instalada(nome)
                it = QListWidgetItem(self._icone_ok if ok else self._icone_baixar, nome)
                it.setData(Qt.UserRole, nome)
                it.setToolTip(tr("Instalada") if ok else
                              tr("Será baixada do MiKTeX (pacote {pacote})", pacote=fontes_latex.pacote_de(nome)))
                self.lista_latex.addItem(it)
        self._mostrar_previa()

    def _lista_atual(self) -> QListWidget:
        return self.lista_latex if self.abas.currentIndex() == 0 else self.lista

    def _mostrar_previa(self) -> None:
        nome = self.escolhida()
        if not nome:
            self.previa.setText("")
            return
        if self._lista_atual() is self.lista_latex and not registrar_no_qt(nome):
            self.previa.setFont(QFont())
            self.previa.setText(tr("(a prévia aparece depois de instalar)"))
            return
        f = QFont(nome)
        f.setPointSizeF(15)
        self.previa.setFont(f)
        self.previa.setText(tr("{nome}: AaBbCc 0123 áçõ", nome=nome))

    def escolhida(self) -> str | None:
        it = self._lista_atual().currentItem()
        if it is None:
            return None
        return it.data(Qt.UserRole) or it.text()

    def accept(self) -> None:
        nome = self.escolhida()
        if not nome:
            return
        if self._lista_atual() is self.lista_latex and not fontes_latex.instalada(nome):
            ok, msg = instalador().esperar([nome], self)
            if not ok:
                QMessageBox.warning(self, tr("Mais fontes"),
                                    tr("Não foi possível instalar a fonte {nome} pelo MiKTeX. Confira a internet "
                                       "e tente de novo.\n\n{erro}", nome=nome, erro=msg))
                self._filtrar(self.filtro.text())
                return
            registrar_no_qt(nome)
        super().accept()
