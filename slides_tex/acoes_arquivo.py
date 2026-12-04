"""File actions of the main window: new, open, save and export PDF."""

from __future__ import annotations

import os
import shutil
import time
import uuid
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QEventLoop, QObject, QRunnable, Qt, QThreadPool, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QDesktopServices, QKeySequence
from PySide6.QtWidgets import (QApplication, QFileDialog, QInputDialog, QMenu, QMessageBox, QProgressDialog,
                               QToolButton)

from . import AUTOR, exportar, idioma, modelos, pasta_projeto, projeto, recentes, recuperacao, tabela, tutorial, versoes
from .dialogo_projeto import DialogoNovoProjeto
from .config import pasta_automatica
from . import texto_rico as T
from .modelo import Apresentacao, tem_texto
from .idioma import N_, tr

NOME_PADRAO = N_("Sem título")      # (also the name of the folder of an unsaved project)


class _SlideUnico:
    """Fake presentation with a single slide (for `pasta_projeto.reunir_arquivos` per slide)."""

    def __init__(self, slide) -> None:
        self._s = slide

    def todos_os_slides(self):
        return [self._s]


def inserir_pasta_colados() -> Path:
    from .inserir import pasta_colados
    return pasta_colados()


ESPERA_VIGIA_SLX_MS = 500    # how often it checks whether the .slx changed on disk
ESPERA_SALVAR_MS = 2000      # idle time after a change before saving by itself


class _SinaisPdf(QObject):
    ok = Signal()
    erro = Signal(str)


class _TarefaPdf(QRunnable):
    """Runs the PDF's XeLaTeX in a background thread."""

    def __init__(self, preparo: exportar.Preparo, destino: str) -> None:
        super().__init__()
        self.preparo, self.destino = preparo, destino
        self.sinais = _SinaisPdf()
        self.setAutoDelete(False)

    def run(self) -> None:
        try:
            exportar.compilar(self.preparo, self.destino)
        except exportar.ErroExportacao as e:
            self.sinais.erro.emit(str(e))
        except Exception as e:  # never let the thread die silently
            self.sinais.erro.emit(f"Erro inesperado: {e}")
        else:
            self.sinais.ok.emit()


class AcoesArquivo:
    """Mixin of JanelaPrincipal (uses self.doc, self.cena, self._cfg, self._acao)."""

    caminho: Path | None = None

    # ---------------------------------------------------------------- creation
    def _criar_acoes_arquivo(self) -> None:
        self.caminho = None
        self.a_novo_proj = self._acao("novo", tr("Novo"), tr("Novo projeto (uma pasta com o arquivo .slx e as figuras)"),
                                      QKeySequence.New, self._novo_projeto_dialogo)
        self.a_abrir = self._acao("abrir", tr("Abrir"), tr("Abrir um projeto (escolha a pasta dele)"), QKeySequence.Open,
                                  self._abrir_dialogo)
        self.a_salvar = self._acao("salvar", tr("Salvar"), tr("Salvar"), QKeySequence.Save, self._salvar)
        self.a_salvar_como = self._acao("salvar_como", tr("Salvar como"), tr("Salvar como…"), "Ctrl+Shift+S",
                                        self._salvar_como)
        self.a_pdf = self._acao("pdf", tr("Exportar PDF"), tr("Exportar para PDF (LaTeX)"), "Ctrl+E",
                                self._exportar_pdf)
        # version history (File menu): copies kept by `versoes.guardar` when opening/saving
        self.a_versoes = QAction(tr("Histórico de versões…"), self)
        self.a_versoes.setShortcut(QKeySequence("Ctrl+Alt+Shift+H"))
        self.a_versoes.triggered.connect(lambda _c=False: self.abrir_historico())
        self.addAction(self.a_versoes)
        self.a_tamanho_slide = QAction(tr("Tamanho do slide…"), self)
        self.a_tamanho_slide.triggered.connect(lambda _c=False: self.escolher_tamanho_slide())
        # Help menu: the tutorial project (copied to the documents folder the first time)
        self.a_tutorial = QAction(tr("Tutorial"), self)
        self.a_tutorial.setToolTip(tr("Abre um projeto que mostra as funcionalidades do PowerTeX"))
        self.a_tutorial.triggered.connect(lambda _c=False: self.abrir_tutorial())
        self.doc.undo_stack.cleanChanged.connect(lambda _c: self._atualizar_titulo())
        self._tarefa_pdf: _TarefaPdf | None = None
        # periodic backup copy (only while there are unsaved changes)
        self._sessao = uuid.uuid4().hex[:12]
        self._timer_autosalvar = QTimer(self, interval=recuperacao.INTERVALO_AUTOSALVAR_MS)
        self._timer_autosalvar.timeout.connect(self._autosalvar)
        self._timer_autosalvar.start()
        # automatic saving into the file itself
        self._auto_criado = False            # was the file created by itself (no name chosen yet)?
        self._bak_feitos: set[str] = set()   # files that already got a .bak in this session
        self._cancelar_espera = False         # "Skip" button of the wait for the texts
        self._erro_auto = ""
        self.a_auto = QAction(tr("Salvar automaticamente"), self)
        self.a_auto.setCheckable(True)
        self.a_auto.setChecked(self._cfg.value("autosalvar", True, type=bool))
        self.a_auto.setToolTip(tr("Grava as alterações no arquivo sozinho, poucos segundos depois de cada mudança"))
        self.a_auto.toggled.connect(self._ao_alternar_autosalvar)
        # watches the .slx: if it changes OUTSIDE the program (another editor, Claude Code...), the slide follows
        self._assin_slx: tuple | None = None          # (date, size) of the file the last time we read/wrote it
        self._candidato_slx: tuple | None = None      # change seen once; only counts if it repeats (stable file)
        self.decidir_recarga = None                   # optional (tests): () -> "recarregar" | "manter"
        self._timer_slx = QTimer(self, interval=ESPERA_VIGIA_SLX_MS)
        self._timer_slx.timeout.connect(self._vigiar_slx)
        self._timer_slx.start()
        self._timer_salvar_auto = QTimer(self, singleShot=True, interval=ESPERA_SALVAR_MS)
        self._timer_salvar_auto.timeout.connect(self.salvar_automatico)
        self.doc.undo_stack.indexChanged.connect(lambda _i: self._agendar_salvar_auto())
        self.doc.undo_stack.cleanChanged.connect(lambda _c: self._atualizar_rotulo_salvo())
        self._atualizar_titulo()

    # ------------------------------------------------------ automatic saving
    def _criar_botao_salvar(self) -> QToolButton:
        """"Save" button: clicking saves; the arrow turns automatic saving on/off."""
        menu = QMenu(tr(self))
        menu.addAction(self.a_auto)
        bt = QToolButton()
        bt.setDefaultAction(self.a_salvar)
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.MenuButtonPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    def _ao_alternar_autosalvar(self, ligado: bool) -> None:
        self._cfg.setValue("autosalvar", ligado)
        self._erro_auto = ""
        if ligado:
            self._agendar_salvar_auto()
        else:
            self._timer_salvar_auto.stop()
        self._atualizar_rotulo_salvo()

    def _agendar_salvar_auto(self) -> None:
        try:
            if self.a_auto.isChecked() and not self.doc.undo_stack.isClean():
                self._timer_salvar_auto.start()      # restarts: only saves after a while without changes
        except RuntimeError:                         # window being closed
            return
        self._atualizar_rotulo_salvo()

    def _atualizar_rotulo_salvo(self) -> None:
        try:
            limpo = self.doc.undo_stack.isClean()
            if self._erro_auto:
                texto = self._erro_auto
            elif not limpo:
                texto = tr("Salvando…") if self.a_auto.isChecked() else tr("Alterações não salvas")
            else:
                texto = tr("Salvo") if self.caminho else ""
            self.lbl_salvo.setText(tr(texto))
            self.lbl_salvo.setToolTip(str(self.caminho) if self.caminho else "")
        except (RuntimeError, AttributeError):    # window being built or closed
            pass

    def _nome_livre_automatico(self) -> Path:
        """File of a new project: each one gets its own folder (`Sem título 2\\Sem título 2.slx`)."""
        base = pasta_automatica()
        nome, n = NOME_PADRAO, 2
        while (base / nome).exists():
            nome = f"{NOME_PADRAO} {n}"
            n += 1
        return base / nome / (nome + projeto.EXTENSAO)

    def reunir_arquivos_na_pasta(self) -> int:
        """Copies into the project folder the images/PDFs that are still outside it (old projects).
        A single undo step. Returns how many files were brought in."""
        pasta = self.garantir_pasta_projeto()
        self.cena.terminar_edicao()
        pasta_cola = inserir_pasta_colados()
        n = 0
        self.doc.undo_stack.beginMacro(tr("Reunir arquivos na pasta"))
        try:
            for slide in self.doc.apres.todos_os_slides():
                objs = [o for o in slide.objetos if o.tipo == "imagem"]
                antes = [o.estado() for o in objs]
                try:
                    n += pasta_projeto.reunir_arquivos(
                        _SlideUnico(slide), pasta, None, ignorar=pasta_cola)
                except OSError as e:
                    QMessageBox.warning(self, tr("Arquivos do projeto"), tr("Não foi possível copiar todos os arquivos:\n{e}", e=e))
                self.doc.alterar_objetos(slide, objs, antes, [o.estado() for o in objs], tr("Reunir arquivos"))
        finally:
            self.doc.undo_stack.endMacro()
        self.statusBar().showMessage(
            tr("{n} arquivo(s) copiado(s) para a pasta do projeto.", n=n) if n else tr("Todos os arquivos já estão na pasta do projeto."),
            6000)
        return n

    def garantir_pasta_projeto(self) -> Path:
        """Folder of the current project; if the document has no file yet, creates the project (in Documents)."""
        if self.caminho is None:
            destino = self._nome_livre_automatico()
            destino.parent.mkdir(parents=True, exist_ok=True)
            projeto.salvar(self.doc.apres, destino)
            self.caminho, self._auto_criado = destino, True
            recentes.adicionar(str(destino))
            self.doc.undo_stack.setClean()
            self._lembrar_slx()
            self._atualizar_titulo()
        return self.caminho.parent

    def salvar_automatico(self) -> bool:
        """Writes the project file (creates one in Documents/PowerTeX if it has no name yet).
        Silent: errors become a warning in the status bar. Returns True if the project is saved."""
        if self.doc.undo_stack.isClean():
            return True
        if not self.a_auto.isChecked():
            return False
        if self.cena.editor is not None:                  # typing: tries again later
            self._timer_salvar_auto.start()
            return False
        if self._mudou_por_fora():                         # the file changed outside the program: the watcher decides (does not overwrite)
            return False
        novo = self.caminho is None
        try:
            destino = self._nome_livre_automatico() if novo else self.caminho
            destino.parent.mkdir(parents=True, exist_ok=True)
            if str(destino) not in self._bak_feitos:      # 1st time in this session: keeps the original
                self._bak_feitos.add(str(destino))
                if destino.exists():
                    shutil.copy2(destino, destino.with_name(destino.name + ".bak"))
            projeto.salvar(self.doc.apres, destino)
        except (projeto.ErroProjeto, OSError) as e:
            self._erro_auto = tr("Não foi possível salvar automaticamente")
            self.statusBar().showMessage(tr("Salvamento automático falhou: {v1}", v1=str(e).splitlines()[-1]), 8000)
            self._atualizar_rotulo_salvo()
            return False
        self._erro_auto = ""
        if novo:
            self.caminho = destino
            self._auto_criado = True
            recentes.adicionar(str(destino))
        self.doc.undo_stack.setClean()
        self._lembrar_slx()
        self._limpar_recuperacao()
        self._atualizar_titulo()
        self._atualizar_rotulo_salvo()
        return True

    # ------------------------------------------------------ the .slx changed outside the program
    @staticmethod
    def _assinatura_slx(caminho: Path | None) -> tuple | None:
        try:
            st = os.stat(caminho)
            return (st.st_mtime_ns, st.st_size)
        except (OSError, TypeError):
            return None

    def _lembrar_slx(self) -> None:
        """Remembers how the file is now (after reading/writing): later changes different from this came from outside."""
        self._assin_slx = self._assinatura_slx(self.caminho)
        self._candidato_slx = None
        self._guardar_versao()

    # ------------------------------------------------------ version history
    def _guardar_versao(self, forcar: bool = False, motivo: str = "") -> None:
        """Keeps a copy of the file in the version history (at most one per `versoes.INTERVALO`, unless `forcar`).
        Never gets in the way: a failure only shows in the status bar."""
        if self.caminho is None:
            return
        try:
            versoes.guardar(self.caminho, forcar=forcar, motivo=motivo)
        except OSError as e:
            self.statusBar().showMessage(tr("Não foi possível guardar a versão: {e}", e=e), 6000)

    def escolher_tamanho_slide(self) -> bool:
        """File ▸ Slide size…: changes the size of the open presentation (one undo step)."""
        from .dialogo_tamanho import DialogoTamanho
        a = self.doc.apres
        dlg = DialogoTamanho(a.largura, a.altura, self)
        if not dlg.exec():
            return False
        largura, altura = dlg.tamanho()
        if abs(largura - a.largura) < 0.5 and abs(altura - a.altura) < 0.5:
            return False
        self.cena.terminar_edicao()
        self.doc.mudar_tamanho_slide(largura, altura, dlg.modo())
        self.statusBar().showMessage(tr("Tamanho do slide: {w} × {h} pt (Ctrl+Z desfaz)", w=round(largura), h=round(altura)), 6000)
        return True

    def abrir_tutorial(self) -> bool:
        """Help ▸ Tutorial: copies the tutorial (current language) to Documents/PowerTeX, if needed, and opens it."""
        try:
            slx = tutorial.preparar(pasta_automatica(), idioma.atual())
        except OSError as e:
            QMessageBox.critical(self, tr("Não foi possível abrir"), str(e))
            return False
        return self.abrir_arquivo(str(slx))

    def abrir_historico(self) -> None:
        """File ▸ Version history…"""
        from .dialogo_versoes import DialogoVersoes
        if self.caminho is None:
            QMessageBox.information(self, tr("Histórico de versões"),
                                    tr("Salve o projeto primeiro: o histórico fica guardado na pasta dele."))
            return
        if not self.doc.undo_stack.isClean():
            self._salvar()                        # the newest state goes to the history too
        self._guardar_versao()
        dlg = DialogoVersoes(self.caminho, self)
        dlg.restaurar_pedido.connect(self.restaurar_versao)
        dlg.exec()

    def restaurar_versao(self, versao: str) -> bool:
        """Puts the version file in place of the project (keeping the current state in the history first)."""
        if self.caminho is None:
            return False
        if not self.doc.undo_stack.isClean() and not self._salvar():
            return False
        self._guardar_versao(forcar=True, motivo=versoes.MOTIVO_RESTAURAR)
        try:
            shutil.copyfile(versao, self.caminho)
        except OSError as e:
            QMessageBox.critical(self, tr("Não foi possível restaurar"), str(e))
            return False
        atual = self.doc.atual
        ok = self.abrir_arquivo(str(self.caminho), perguntar=False)
        if ok and self.doc.apres.slides:
            self.doc.definir_atual(min(atual, len(self.doc.apres.slides) - 1))
            self.statusBar().showMessage(tr("Versão restaurada. A anterior ficou no histórico."), 6000)
        return ok

    def _mudou_por_fora(self) -> bool:
        atual = self._assinatura_slx(self.caminho)
        return self.caminho is not None and self._assin_slx is not None and atual is not None and atual != self._assin_slx

    def _vigiar_slx(self) -> None:
        if self.caminho is None or self._assin_slx is None or self.cena.editor is not None:
            return                                         # no file, or typing a text: do not interrupt
        atual = self._assinatura_slx(self.caminho)
        if atual is None or atual == self._assin_slx:
            self._candidato_slx = None
            return
        if self._candidato_slx != atual:                   # saw a change: waits for the file to stop changing
            self._candidato_slx = atual
            return
        self._candidato_slx = None
        self.recarregar_do_disco(atual)

    def recarregar_do_disco(self, assinatura: tuple | None = None) -> bool:
        """Reads the .slx again and replaces what is open. If there are unsaved changes here, asks."""
        assinatura = assinatura or self._assinatura_slx(self.caminho)
        if not self.doc.undo_stack.isClean():
            escolha = (self.decidir_recarga or self._perguntar_recarga)()
            if escolha != "recarregar":
                self._assin_slx = assinatura               # keeps what is open (will overwrite the file when saving)
                self._agendar_salvar_auto()
                return False
        try:
            apres = projeto.abrir(self.caminho)
        except projeto.ErroProjeto as e:
            self._assin_slx = assinatura                   # (broken file / still being written: tries when it changes again)
            self.statusBar().showMessage(tr("O arquivo mudou fora do programa, mas não pôde ser lido: {e}",
                                            e=str(e).splitlines()[-1]), 8000)
            return False
        indice = self.doc.atual
        self.cena.terminar_edicao()
        self.doc.substituir(apres)
        self.doc.definir_atual(min(indice, len(apres.slides) - 1))
        self.doc.undo_stack.setClean()
        self._assin_slx = assinatura
        self._limpar_recuperacao()
        self._atualizar_titulo()
        self.statusBar().showMessage(tr("O arquivo foi alterado fora do programa: o slide foi atualizado."), 6000)
        return True

    def _perguntar_recarga(self) -> str:
        caixa = QMessageBox(self)
        caixa.setIcon(QMessageBox.Question)
        caixa.setWindowTitle(tr("Arquivo alterado fora do programa"))
        caixa.setText(tr("“{name}” foi alterado fora do programa, e você também tem alterações ainda não salvas.", name=self.caminho.name))
        caixa.setInformativeText(tr("Recarregar usa a versão do arquivo e descarta as suas alterações não salvas. "
                                 "Manter as minhas vai sobrescrever o arquivo na próxima gravação."))
        rec = caixa.addButton(tr("Recarregar do arquivo"), QMessageBox.AcceptRole)
        caixa.addButton(tr("Manter as minhas"), QMessageBox.RejectRole)
        caixa.exec()
        return "recarregar" if caixa.clickedButton() is rec else "manter"

    # ------------------------------------------------------ recent files and recovery
    def _criar_botao_abrir(self) -> QToolButton:
        """"Open" button: clicking opens the chooser; the arrow lists the recent files."""
        menu = QMenu(tr(self))
        menu.aboutToShow.connect(lambda: self._preencher_recentes(menu))
        bt = QToolButton()
        bt.setDefaultAction(self.a_abrir)
        bt.setMenu(menu)
        bt.setPopupMode(QToolButton.MenuButtonPopup)
        bt.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
        bt.setIconSize(self.barra.iconSize())
        return bt

    def _preencher_recentes(self, menu: QMenu) -> None:
        menu.clear()
        menu.addAction(tr("Abrir arquivo .slx…"), lambda: self.abrir_arquivo())
        menu.addSeparator()
        itens = recentes.lista()
        if not itens:
            menu.addAction(tr("(nenhum arquivo recente)")).setEnabled(False)
        for c in itens:
            acao = menu.addAction(f"{Path(c).name}    —    {Path(c).parent}")
            acao.triggered.connect(lambda _c=False, c=c: self.abrir_arquivo(c))
        menu.addSeparator()
        menu.addAction(tr("Limpar lista"), recentes.limpar)

    def _autosalvar(self) -> None:
        """Writes the backup copy if there are unsaved changes (deletes it if there are none)."""
        try:
            if self.doc.undo_stack.isClean():
                recuperacao.remover_sessao(self._sessao)
            else:
                recuperacao.salvar_sessao(self._sessao, self.doc.apres,
                                          str(self.caminho) if self.caminho else None, self.nome_projeto())
        except (OSError, RuntimeError):
            pass          # the backup copy must never get in the way of the work

    def _limpar_recuperacao(self) -> None:
        recuperacao.remover_sessao(self._sessao)

    def _perguntar_recuperacao(self, sessao: recuperacao.Sessao, quando: str) -> str:
        caixa = QMessageBox(self)
        caixa.setIcon(QMessageBox.Question)
        caixa.setWindowTitle(tr("Recuperar trabalho não salvo"))
        caixa.setText(tr("O programa foi fechado sem salvar “{nome}”.\nExiste uma cópia de segurança de {quando}. "
                         "Deseja recuperá-la?", nome=tr(sessao.nome), quando=quando))
        rec = caixa.addButton(tr("Recuperar"), QMessageBox.AcceptRole)
        desc = caixa.addButton(tr("Descartar"), QMessageBox.DestructiveRole)
        caixa.addButton(tr("Agora não"), QMessageBox.RejectRole)
        caixa.exec()
        return "recuperar" if caixa.clickedButton() is rec else (
            "descartar" if caixa.clickedButton() is desc else "depois")

    def oferecer_recuperacao(self, decidir=None) -> bool:
        """If a previous session ended without saving, offers to recover the backup copy.

        `decidir(sessao, quando)` returns "recuperar", "descartar" or "depois" (in the tests).
        Returns True if something was recovered."""
        pend = recuperacao.pendentes(ignorar=self._sessao)
        if not pend:
            return False
        s = pend[0]
        quando = datetime.fromtimestamp(s.hora).strftime(tr("%d/%m/%Y às %H:%M"))
        escolha = (decidir or self._perguntar_recuperacao)(s, quando)
        if escolha == "descartar":
            recuperacao.remover_sessao(s.id)
            return False
        if escolha != "recuperar":
            return False
        try:
            apres = projeto.abrir(s.arquivo)
        except projeto.ErroProjeto as e:
            QMessageBox.warning(self, tr("Não foi possível recuperar"), str(e))
            recuperacao.remover_sessao(s.id)
            return False
        self.cena.terminar_edicao()
        self.doc.substituir(apres)
        self.caminho = Path(s.original) if s.original else None
        self._auto_criado = False
        self.doc.undo_stack.resetClean()          # stays "with unsaved changes"
        self._atualizar_titulo()
        recuperacao.remover_sessao(s.id)
        self._autosalvar()                        # the copy now belongs to this session
        if hasattr(self, "tela_inicial"):
            self.esconder_tela_inicial()
        return True

    def nome_projeto(self) -> str:
        return self.caminho.stem if self.caminho else tr(NOME_PADRAO)

    def _atualizar_titulo(self) -> None:
        try:
            self.setWindowTitle(tr("{v1}[*] - PowerTeX - by {autor}", v1=self.nome_projeto(), autor=AUTOR))
            self.setWindowModified(not self.doc.undo_stack.isClean())
            self._atualizar_rotulo_salvo()
            self.painel_arquivos.definir_pasta(self.caminho.parent if self.caminho else None)
        except RuntimeError:   # window being closed
            pass

    # ------------------------------------------------------------ new / open
    def _confirmar_descartar(self) -> bool:
        """If there are unsaved changes, asks what to do. False = cancel the operation."""
        self.cena.terminar_edicao()
        if self.doc.undo_stack.isClean():
            return True
        if self.salvar_automatico():                 # with automatic saving on there is nothing to ask
            return True
        r = QMessageBox.question(
            self, tr("Alterações não salvas"),
            tr("Salvar as alterações em “{v1}”?", v1=self.nome_projeto()),
            QMessageBox.Save | QMessageBox.Discard | QMessageBox.Cancel, QMessageBox.Save)
        if r == QMessageBox.Save:
            return self._salvar()
        return r == QMessageBox.Discard

    # ---------------------------------------------- project = folder (as in Overleaf)
    def _abrir_dialogo(self) -> None:
        """"Open": chooses the project FOLDER (the .slx is found inside it)."""
        inicio = self._cfg.value("pasta_projetos", "", type=str)
        pasta = QFileDialog.getExistingDirectory(self, tr("Abrir projeto — escolha a pasta dele"), inicio)
        if pasta:
            self.abrir_pasta(pasta)

    def abrir_pasta(self, pasta: str, escolher=None) -> bool:
        """Opens the project of a folder. If there are several .slx, asks which one (`escolher(lista)` in the tests);
        if there is none, offers to create a new project right there."""
        pasta = Path(pasta)
        slx = sorted(pasta.glob("*" + projeto.EXTENSAO))
        if not slx:
            r = QMessageBox.question(self, tr("Pasta sem projeto"),
                                     tr("Não há arquivo de projeto (.slx) em\n{pasta}\n\nCriar um projeto novo nessa pasta?", pasta=pasta))
            if r != QMessageBox.Yes:
                return False
            return self.criar_projeto(pasta.parent, pasta.name, "", pasta_existente=True)
        if len(slx) == 1:
            alvo = slx[0]
        else:
            igual = [c for c in slx if c.stem == pasta.name]
            if igual:
                alvo = igual[0]
            else:
                nomes = [c.name for c in slx]
                if escolher is not None:
                    nome = escolher(nomes)
                else:
                    nome, ok = QInputDialog.getItem(self, tr("Qual projeto?"), tr("Há mais de um projeto nessa pasta:"), nomes, 0, False)
                    nome = nome if ok else None
                if not nome:
                    return False
                alvo = pasta / nome
        return self.abrir_arquivo(str(alvo))

    def _novo_projeto_dialogo(self) -> None:
        if not self._confirmar_descartar():
            return
        inicio = self._cfg.value("pasta_novos_projetos", "", type=str) or str(pasta_automatica())
        dlg = DialogoNovoProjeto(inicio, modelos.listar(), self)
        if dlg.exec():
            self._cfg.setValue("pasta_novos_projetos", dlg.pasta_pai())
            self.criar_projeto(dlg.pasta_pai(), dlg.nome(), dlg.modelo(), tamanho=dlg.tamanho())

    def criar_projeto(self, pasta_pai, nome: str, modelo: str = "", pasta_existente: bool = False,
                      tamanho: tuple[float, float] | None = None) -> bool:
        """Creates the folder `<pasta_pai>/<nome>/` with `<nome>.slx` (applying the `modelo`, if any) and opens it.
        `tamanho` = slide width and height in pt (None = 16:9, 960 × 540)."""
        pasta = Path(pasta_pai) / nome
        if not pasta_existente and pasta.exists() and any(pasta.iterdir()):
            QMessageBox.warning(self, tr("Pasta já existe"), tr("A pasta já existe e não está vazia:\n{pasta}\n\n"
                                                                "Escolha outro nome ou use Abrir para abri-la.", pasta=pasta))
            return False
        try:
            pasta.mkdir(parents=True, exist_ok=True)
            apres = Apresentacao()
            if tamanho:
                apres.largura, apres.altura = float(tamanho[0]), float(tamanho[1])
            if modelo:
                modelos.aplicar_arquivo(apres, modelo)
            destino = pasta / (nome + projeto.EXTENSAO)
            projeto.salvar(apres, destino)
        except (OSError, projeto.ErroProjeto) as e:
            QMessageBox.critical(self, tr("Não foi possível criar o projeto"), str(e))
            return False
        return self.abrir_arquivo(str(destino), perguntar=False)

    def _novo(self) -> None:
        if not self._confirmar_descartar():
            return
        self.doc.substituir(Apresentacao())
        self.caminho = None
        self._auto_criado = False
        self.doc.undo_stack.setClean()
        self._limpar_recuperacao()
        self._atualizar_titulo()

    def abrir_arquivo(self, caminho: str | None = None, perguntar: bool = True) -> bool:
        if not self._confirmar_descartar():
            return False
        if caminho is None:
            caminho, _ = QFileDialog.getOpenFileName(
                self, tr("Abrir apresentação"), self._cfg.value("pasta_projetos", "", type=str),
                tr(projeto.FILTRO_DIALOGO))
            if not caminho:
                return False
        try:
            apres = projeto.abrir(caminho)
        except projeto.ErroProjeto as e:
            QMessageBox.critical(self, tr("Não foi possível abrir"), str(e))
            return False
        suspeitos = projeto.comandos_suspeitos(apres)
        if suspeitos and perguntar:
            r = QMessageBox.warning(
                self, tr("Comandos LaTeX incomuns"),
                tr("Este arquivo contém comandos LaTeX que podem ler arquivos do seu computador:\n\n{lista}\n\n"
                   "Só abra se você confia em quem o enviou.\nAbrir mesmo assim?", lista=", ".join(sorted(suspeitos))),
                QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
            if r != QMessageBox.Yes:
                return False
        self.doc.substituir(apres)
        self.caminho = Path(caminho)
        self._auto_criado = False
        self._cfg.setValue("pasta_projetos", str(self.caminho.parent))
        self.doc.undo_stack.setClean()
        recentes.adicionar(str(self.caminho))
        self._limpar_recuperacao()
        self._lembrar_slx()
        self._atualizar_titulo()
        if hasattr(self, "tela_inicial"):
            self.esconder_tela_inicial()
        return True

    # ------------------------------------------------------------------ save
    def _salvar(self) -> bool:
        if self.caminho is None:
            return self._salvar_como()
        self.cena.terminar_edicao()
        try:
            projeto.salvar(self.doc.apres, self.caminho)
        except projeto.ErroProjeto as e:
            QMessageBox.critical(self, tr("Não foi possível salvar"), str(e))
            return False
        self.doc.undo_stack.setClean()
        recentes.adicionar(str(self.caminho))
        self._lembrar_slx()
        self._limpar_recuperacao()           # saved: the backup copy is no longer needed
        self._atualizar_titulo()
        self.statusBar().showMessage(tr("Salvo em {caminho}", caminho=self.caminho), 5000)
        return True

    def _salvar_como(self) -> bool:
        pasta = self._cfg.value("pasta_projetos", "", type=str)
        sugestao = str(Path(pasta) / (self.nome_projeto() + projeto.EXTENSAO)) if pasta else self.nome_projeto()
        caminho, _ = QFileDialog.getSaveFileName(self, tr("Salvar apresentação"), sugestao,
                                                 tr(projeto.FILTRO_DIALOGO))
        if not caminho:
            return False
        if not caminho.lower().endswith(projeto.EXTENSAO):
            caminho += projeto.EXTENSAO
        antigo, era_auto = self.caminho, self._auto_criado
        self.caminho = Path(caminho)
        self._cfg.setValue("pasta_projetos", str(self.caminho.parent))
        if antigo is None or antigo.parent.resolve() != self.caminho.parent.resolve():
            try:        # the project is a folder: images and PDFs go along to the new folder
                pasta_projeto.reunir_arquivos(self.doc.apres, self.caminho.parent,
                                              antigo.parent if antigo else None, ignorar=inserir_pasta_colados())
            except OSError as e:
                QMessageBox.warning(self, tr("Arquivos do projeto"), tr("Não foi possível copiar todos os arquivos:\n{e}", e=e))
        if self._salvar():
            self._auto_criado = False
            if era_auto and antigo and antigo != self.caminho:       # the draft ("Sem título" folder) no longer exists
                if pasta_projeto.esta_dentro(antigo, pasta_automatica()) and antigo.parent != pasta_automatica():
                    shutil.rmtree(antigo.parent, ignore_errors=True)
            return True
        self.caminho, self._auto_criado = antigo, era_auto           # failed: stays as it was
        return False

    def closeEvent(self, ev) -> None:
        if self._confirmar_descartar():
            self._timer_autosalvar.stop()
            self._limpar_recuperacao()       # closed on purpose: nothing to recover
            ev.accept()
        else:
            ev.ignore()

    # ---------------------------------------------------------- export PDF
    def _aguardar_textos(self, limite: float = 60.0) -> bool:
        """Waits for LaTeX to finish rendering all the text boxes of all the slides.
        Returns False if the time limit ran out (what is left shows with the Qt preview)."""
        for s in self.doc.apres.todos_os_slides():
            self.doc.atualizar_textos(s)
        t0 = time.time()
        while self.doc.textos.ocupado() and time.time() - t0 < limite and not self._cancelar_espera:
            QApplication.processEvents(QEventLoop.AllEvents, 100)
            time.sleep(0.02)
        return not self.doc.textos.ocupado()

    def _erros_de_texto(self, indices: list[int] | None = None) -> list[str]:
        """LaTeX errors in the texts (only in the chosen slides and in the masters, if `indices` is given)."""
        erros = []
        a = self.doc.apres
        for i, s in enumerate(a.todos_os_slides(), start=1):
            if indices is not None and s in a.slides and (i - 1) not in indices:
                continue
            nome = "Slide mestre" if s is a.mestre else f"Slide {i}"
            for obj in s.objetos:
                for o in tabela.itens_de_texto(obj):
                    if not T.esta_vazio(o.props["paragrafos"]):
                        e = self.doc.textos.erro(o)
                        if e:
                            erros.append(f"{nome}: {e.splitlines()[0]}")
        return erros

    def _aguardar_textos_com_aviso(self, limite: float = 60.0) -> None:
        """Like `_aguardar_textos`, but shows a small "Rendering…" window (with a Skip button) if it takes long."""
        for s in self.doc.apres.todos_os_slides():
            self.doc.atualizar_textos(s)
        self._cancelar_espera = False
        dlg = None
        if self.doc.textos.ocupado():
            dlg = QProgressDialog(tr("Renderizando os textos com LaTeX…"), tr("Pular"), 0, 0, self)
            dlg.setWindowModality(Qt.WindowModal)
            dlg.canceled.connect(lambda: setattr(self, "_cancelar_espera", True))
            dlg.show()
        try:
            self._aguardar_textos(limite)
        finally:                      # the dialog must never get stuck on the screen
            if dlg:
                dlg.close()
                dlg.deleteLater()
            self._cancelar_espera = False

    def _preparar_exportacao(self, silencioso: bool = False, indices: list[int] | None = None,
                             animacoes_pdf: str = "cliques") -> exportar.Preparo | None:
        self.cena.terminar_edicao()
        if silencioso:
            self._aguardar_textos(180.0)
        else:
            self._aguardar_textos_com_aviso(180.0)
        erros = self._erros_de_texto(indices)
        if erros:
            msg = tr("Corrija os erros de LaTeX antes de exportar:\n\n{erros}", erros="\n".join(erros))
            if silencioso:
                raise exportar.ErroExportacao(msg)
            QMessageBox.critical(self, tr("Erro no texto"), tr(msg))
            return None
        return exportar.preparar(self.doc.apres, indices, animacoes_pdf)

    def exportar_pdf_para(self, destino: str, indices: list[int] | None = None,
                          animacoes_pdf: str = "cliques") -> exportar.Preparo:
        """Exports synchronously (no dialogs). Raises ErroExportacao if it fails.
        `indices` = only these slides (0, 1, 2...); None = all. `animacoes_pdf`: "cliques" (one page per
        click) or "completo" (only the complete slide)."""
        prep = self._preparar_exportacao(silencioso=True, indices=indices, animacoes_pdf=animacoes_pdf)
        exportar.compilar(prep, destino)
        return prep

    def _exportar_pdf(self) -> None:
        self._exportar_pdf_de(None)

    def exportar_pdf_slides(self) -> None:
        """File ▸ Export PDF (specific slides)…: asks which slides (all, the current one or a range)."""
        from .dialogo_exportar import DialogoExportarSlides
        self.cena.terminar_edicao()
        dlg = DialogoExportarSlides(len(self.doc.apres.slides), self.doc.atual, self)
        if dlg.exec():
            self._exportar_pdf_de(dlg.indices())

    def exportar_slide_atual(self, i: int | None = None) -> None:
        """Exports a single slide (the current one, if `i` is not given) to PDF."""
        self._exportar_pdf_de([self.doc.atual if i is None else i])

    def _perguntar_animacoes_pdf(self, indices: list[int] | None) -> str | None:
        """If the slides to export have animations, asks how they go into the PDF (remembering the last choice).
        None = cancelled."""
        from . import animacoes
        from .dialogo_exportar import DialogoAnimacoesPdf
        a = self.doc.apres
        if not exportar.tem_animacoes(a, indices):
            return animacoes.PDF_CLIQUES
        extras = sum(animacoes.numero_de_cliques(s) for k, s in enumerate(a.slides) if indices is None or k in indices)
        padrao = self._cfg.value("pdf_animacoes", animacoes.PDF_CLIQUES, type=str)
        dlg = DialogoAnimacoesPdf(padrao, extras, self)
        if not dlg.exec():
            return None
        self._cfg.setValue("pdf_animacoes", dlg.modo())
        return dlg.modo()

    def _exportar_pdf_de(self, indices: list[int] | None) -> None:
        """Asks for the file and exports the PDF (`indices` = only these slides; None = the whole presentation)."""
        self.cena.terminar_edicao()
        modo = self._perguntar_animacoes_pdf(indices)
        if modo is None:
            return
        # always the folder of the .slx; the last folder used only serves a project not saved yet
        pasta = str(self.caminho.parent) if self.caminho else self._cfg.value("pasta_pdf", "", type=str)
        nome = self.nome_projeto() + ("" if indices is None else f" (slides {exportar.resumo_de_slides(indices).replace(', ', ',')})")
        sugestao = str(Path(pasta) / (nome + ".pdf")) if pasta else nome + ".pdf"
        destino, _ = QFileDialog.getSaveFileName(self, tr("Exportar PDF"), sugestao, "PDF (*.pdf)")
        if not destino:
            return
        if not destino.lower().endswith(".pdf"):
            destino += ".pdf"
        self._cfg.setValue("pasta_pdf", str(Path(destino).parent))
        prep = self._preparar_exportacao(indices=indices, animacoes_pdf=modo)
        if prep is None:
            return
        dlg = QProgressDialog(tr("Gerando o PDF com LaTeX…"), "", 0, 0, self)
        dlg.setCancelButton(None)
        dlg.setWindowModality(Qt.WindowModal)
        dlg.show()
        self._tarefa_pdf = _TarefaPdf(prep, destino)
        self._tarefa_pdf.sinais.ok.connect(lambda: self._pdf_pronto(dlg, destino, prep.avisos))
        self._tarefa_pdf.sinais.erro.connect(lambda m: self._pdf_falhou(dlg, m))
        QThreadPool.globalInstance().start(self._tarefa_pdf)

    def _pdf_falhou(self, dlg: QProgressDialog, msg: str) -> None:
        dlg.close()
        QMessageBox.critical(self, tr("Não foi possível exportar"), tr(msg))

    def _pdf_pronto(self, dlg: QProgressDialog, destino: str, avisos: list[str]) -> None:
        dlg.close()
        caixa = QMessageBox(self)
        caixa.setIcon(QMessageBox.Warning if avisos else QMessageBox.Information)
        caixa.setWindowTitle(tr("PDF exportado"))
        caixa.setText(tr("PDF gerado:\n{destino}", destino=destino))
        if avisos:
            caixa.setInformativeText(tr("Atenção:\n{avisos}", avisos="\n".join(avisos)))
        abrir = caixa.addButton(tr("Abrir PDF"), QMessageBox.AcceptRole)
        pasta = caixa.addButton(tr("Mostrar na pasta"), QMessageBox.ActionRole)
        caixa.addButton(tr("Fechar"), QMessageBox.RejectRole)
        caixa.exec()
        if caixa.clickedButton() is abrir:
            QDesktopServices.openUrl(QUrl.fromLocalFile(destino))
        elif caixa.clickedButton() is pasta:
            import subprocess
            subprocess.Popen(["explorer", "/select,", str(Path(destino))])
