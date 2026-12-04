""""Files" panel: tree of the project folder (as in Overleaf / VS Code).

- dragging a file from the tree onto the slide inserts the image/PDF;
- dropping outside files (from Explorer) on the tree copies them into the project folder; if a file with the same
  name already exists, asks "Replace / Keep both / Cancel" (the slide updates by itself);
- right click: insert, replace with another file, show in Explorer, new folder.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable

from PySide6.QtCore import QDir, QModelIndex, Qt, Signal
from PySide6.QtWidgets import (QAbstractItemView, QFileDialog, QFileSystemModel, QInputDialog, QLabel, QMenu, QMessageBox,
                               QTreeView, QVBoxLayout, QWidget)

from . import pasta_projeto, servico_imagens
from .idioma import tr


def perguntar_conflito(nome: str, parent=None) -> str:
    """"substituir", "manter" (both) or "cancelar" when a file with this name already exists."""
    caixa = QMessageBox(parent)
    caixa.setIcon(QMessageBox.Question)
    caixa.setWindowTitle(tr("Arquivo já existe"))
    caixa.setText(tr("Já existe “{nome}” na pasta do projeto.", nome=nome))
    caixa.setInformativeText(tr("Substituir atualiza todos os slides que usam esse arquivo."))
    sub = caixa.addButton(tr("Substituir"), QMessageBox.AcceptRole)
    manter = caixa.addButton(tr("Manter os dois"), QMessageBox.ActionRole)
    caixa.addButton(tr("Cancelar"), QMessageBox.RejectRole)
    caixa.exec()
    return "substituir" if caixa.clickedButton() is sub else ("manter" if caixa.clickedButton() is manter else "cancelar")


class _Arvore(QTreeView):
    soltou = Signal(list, str)          # outside paths, destination folder (copy)
    moveu = Signal(list, str)           # paths inside the project, destination folder (move)

    def _pasta_em(self, pos) -> str:
        ix = self.indexAt(pos)
        m = self.model()
        if not ix.isValid():
            return m.rootPath()
        return m.filePath(ix) if m.isDir(ix) else str(Path(m.filePath(ix)).parent)

    def _externos(self, mime) -> list[str]:
        return [u.toLocalFile() for u in mime.urls() if u.isLocalFile()] if mime.hasUrls() else []

    def _aceita(self, ev) -> bool:
        return bool(self._externos(ev.mimeData()))          # from outside (copies) or from inside the project (moves)

    def dragEnterEvent(self, ev) -> None:
        ev.acceptProposedAction() if self._aceita(ev) else super().dragEnterEvent(ev)

    def dragMoveEvent(self, ev) -> None:
        ev.acceptProposedAction() if self._aceita(ev) else super().dragMoveEvent(ev)

    def dropEvent(self, ev) -> None:
        if self._aceita(ev):
            raiz = self.model().rootPath()
            todos = self._externos(ev.mimeData())
            fora = [c for c in todos if not pasta_projeto.esta_dentro(c, raiz)]
            dentro = [c for c in todos if pasta_projeto.esta_dentro(c, raiz)]
            destino = self._pasta_em(ev.position().toPoint())
            ev.setDropAction(Qt.MoveAction if dentro and not fora else Qt.CopyAction)
            ev.accept()
            if fora:
                self.soltou.emit(fora, destino)
            if dentro:
                self.moveu.emit(dentro, destino)
        else:
            ev.ignore()


class PainelArquivos(QWidget):
    inserir_pedido = Signal(list)            # paths to insert on the slide
    arquivos_copiados = Signal(list)         # paths (already inside the folder) created/replaced
    reunir_pedido = Signal()                 # copy into the folder the images that are outside it
    arquivos_movidos = Signal(list)          # [(old path, new path)] after moving files/folders

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.perguntar: Callable[[str], str] = lambda nome: perguntar_conflito(nome, self)
        self.setMinimumWidth(180)
        self.rotulo = QLabel(tr("Sem projeto"))
        self.rotulo.setWordWrap(True)
        self.modelo = QFileSystemModel(self)
        self.modelo.setFilter(QDir.AllDirs | QDir.Files | QDir.NoDotAndDotDot)
        self.modelo.setReadOnly(True)
        self.arvore = _Arvore()
        self.arvore.setModel(self.modelo)
        for col in (1, 2, 3):
            self.arvore.hideColumn(col)
        self.arvore.setHeaderHidden(True)
        self.arvore.setDragEnabled(True)
        self.arvore.setAcceptDrops(True)
        self.arvore.setDragDropMode(QAbstractItemView.DragDrop)
        self.arvore.setSelectionMode(QAbstractItemView.ExtendedSelection)      # Ctrl/Shift select several
        self.arvore.setContextMenuPolicy(Qt.CustomContextMenu)
        self.arvore.customContextMenuRequested.connect(self._menu)
        self.arvore.doubleClicked.connect(self._duplo_clique)
        self.arvore.soltou.connect(self.copiar_para)
        self.arvore.moveu.connect(self.mover_para)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        lay.addWidget(self.rotulo)
        lay.addWidget(self.arvore)
        self._pasta: Path | None = None

    # ----------------------------------------------------------------- folder
    def definir_pasta(self, pasta: Path | None) -> None:
        if pasta == self._pasta:
            return
        self._pasta = pasta
        if pasta is None:
            self.rotulo.setText(tr("Sem projeto"))
            self.arvore.setRootIndex(QModelIndex())
            return
        self.rotulo.setText(tr("Pasta do projeto: {name}", name=pasta.name))
        self.rotulo.setToolTip(str(pasta))
        raiz = self.modelo.setRootPath(str(pasta))
        self.arvore.setRootIndex(raiz)

    @property
    def pasta(self) -> Path | None:
        return self._pasta

    # ----------------------------------------------------------- copy/replace
    def copiar_para(self, caminhos: list, pasta_destino: str | None = None) -> list[str]:
        """Copies outside files into the project folder, asking when a name repeats.
        Returns the final paths (inside the folder)."""
        if self._pasta is None:
            return []
        destino_dir = Path(pasta_destino) if pasta_destino else self._pasta
        feitos: list[str] = []
        for origem in map(Path, caminhos):
            if not origem.is_file():
                continue
            alvo = destino_dir / origem.name
            try:
                if alvo.exists():
                    escolha = self.perguntar(origem.name)
                    if escolha == "cancelar":
                        continue
                    if escolha == "manter":
                        alvo = Path(pasta_projeto.trazer_para_pasta(origem, destino_dir))
                    else:
                        shutil.copy2(origem, alvo)
                        servico_imagens.instancia().recarregar(str(alvo))
                else:
                    destino_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(origem, alvo)
            except OSError as e:
                QMessageBox.warning(self, tr("Não foi possível copiar"), f"{origem.name}\n\n{e}")
                continue
            feitos.append(str(alvo))
        if feitos:
            self.arquivos_copiados.emit(feitos)
        return feitos

    def selecionados(self) -> list[str]:
        """Paths of the items selected in the tree (Ctrl/Shift), without repeats and without items inside folders also selected."""
        sel = [self.modelo.filePath(ix) for ix in self.arvore.selectionModel().selectedRows(0)]
        return [c for c in sel if not any(o != c and pasta_projeto.esta_dentro(c, o) and Path(o).is_dir() for o in sel)]

    @staticmethod
    def _nome_livre(destino: Path) -> Path:
        n, cand = 2, destino
        while cand.exists():
            cand = destino.with_name(f"{destino.stem} ({n}){destino.suffix}")
            n += 1
        return cand

    def mover_para(self, origens: list, pasta_destino: str | None = None) -> list[tuple[str, str]]:
        """Moves project files/folders to another project folder (dragging in the tree). If a file with the name already
        exists, asks. Returns [(old, new)] and tells the window to update the images."""
        if self._pasta is None:
            return []
        destino = Path(pasta_destino) if pasta_destino else self._pasta
        pares: list[tuple[str, str]] = []
        for o in map(Path, origens):
            if not o.exists() or o.parent.resolve() == destino.resolve():
                continue
            if o.is_dir() and (destino.resolve() == o.resolve() or pasta_projeto.esta_dentro(destino, o)):
                continue                                       # a folder does not go inside itself
            alvo = destino / o.name
            try:
                if alvo.exists():
                    escolha = "manter" if o.is_dir() or alvo.is_dir() else self.perguntar(o.name)
                    if escolha == "cancelar":
                        continue
                    if escolha == "manter":
                        alvo = self._nome_livre(alvo)
                    else:
                        os.replace(o, alvo)
                        pares.append((str(o), str(alvo)))
                        continue
                destino.mkdir(parents=True, exist_ok=True)
                shutil.move(str(o), str(alvo))
            except OSError as e:
                QMessageBox.warning(self, tr("Não foi possível mover"), f"{o.name}\n\n{e}")
                continue
            pares.append((str(o), str(alvo)))
        if pares:
            self.arquivos_movidos.emit(pares)
        return pares

    def substituir(self, alvo: str, novo: str) -> bool:
        """Replaces the content of `alvo` with that of `novo` (the name of `alvo` is kept)."""
        try:
            shutil.copy2(novo, alvo)
        except OSError as e:
            QMessageBox.warning(self, tr("Não foi possível substituir"), str(e))
            return False
        servico_imagens.instancia().recarregar(alvo)
        self.arquivos_copiados.emit([alvo])
        return True

    # ------------------------------------------------------------------ menu
    def _caminho(self, ix: QModelIndex) -> str:
        return self.modelo.filePath(ix)

    def _duplo_clique(self, ix: QModelIndex) -> None:
        c = self._caminho(ix)
        if Path(c).is_file() and servico_imagens.tipo_do_arquivo(c):
            self.inserir_pedido.emit([c])

    def montar_menu(self, ix: QModelIndex) -> QMenu:
        menu = QMenu(tr(self))
        imagens = [c for c in self.selecionados() if Path(c).is_file() and servico_imagens.tipo_do_arquivo(c)]
        if len(self.selecionados()) > 1 and imagens:
            menu.addAction(tr("Inserir {v1} arquivos no slide", v1=len(imagens)), lambda: self.inserir_pedido.emit(imagens))
            menu.addSeparator()
        c = self._caminho(ix) if ix.isValid() else str(self._pasta or "")
        eh_arquivo = ix.isValid() and Path(c).is_file()
        if eh_arquivo and servico_imagens.tipo_do_arquivo(c):
            menu.addAction(tr("Inserir no slide"), lambda: self.inserir_pedido.emit([c]))
            menu.addAction(tr("Substituir por outro arquivo…"), lambda: self._escolher_substituto(c))
        menu.addAction(tr("Reunir arquivos do projeto na pasta"), self.reunir_pedido.emit)
        if c:
            menu.addAction(tr("Mostrar no Explorer"), lambda: self._mostrar(c))
            pasta = c if not eh_arquivo else str(Path(c).parent)
            menu.addAction(tr("Nova pasta…"), lambda: self._nova_pasta(pasta))
        return menu

    def _menu(self, pos) -> None:
        if self._pasta is None:
            return
        ix = self.arvore.indexAt(pos)
        if ix.isValid() and not self.arvore.selectionModel().isSelected(ix):      # right click on an item outside the selection
            self.arvore.setCurrentIndex(ix)
        self.montar_menu(ix).exec(self.arvore.viewport().mapToGlobal(pos))

    def _escolher_substituto(self, alvo: str) -> None:
        novo, _ = QFileDialog.getOpenFileName(self, tr("Substituir por"), str(Path(alvo).parent))
        if novo:
            self.substituir(alvo, novo)

    @staticmethod
    def _mostrar(c: str) -> None:
        subprocess.Popen(["explorer", "/select,", str(Path(c))] if Path(c).is_file() else ["explorer", str(Path(c))])

    def _nova_pasta(self, pasta: str) -> None:
        nome, ok = QInputDialog.getText(self, tr("Nova pasta"), tr("Nome da pasta:"))
        if ok and nome.strip():
            (Path(pasta) / nome.strip()).mkdir(parents=True, exist_ok=True)
