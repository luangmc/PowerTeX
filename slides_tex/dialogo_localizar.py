""""Find and replace" dialog (Ctrl+H; Ctrl+F opens it on the "find" field). It stays open (not modal) beside the slides."""

from __future__ import annotations

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import (QCheckBox, QDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                               QVBoxLayout)

from . import localizar as L
from . import tabela
from .idioma import tr


class DialogoLocalizar(QDialog):
    """Uses the main window (`janela.doc`, `janela.cena`) to go to each match and to replace."""

    def __init__(self, janela) -> None:
        super().__init__(janela)
        self.j = janela
        self.setWindowTitle(tr("Localizar e substituir"))
        self.setMinimumWidth(420)
        self.atual: L.Ocorrencia | None = None        # match being shown

        self.ed_busca = QLineEdit()
        self.ed_novo = QLineEdit()
        self.ck_caso = QCheckBox(tr("Diferenciar maiúsculas e minúsculas"))
        self.ck_palavra = QCheckBox(tr("Só palavras inteiras"))
        self.lbl = QLabel(" ")
        self.lbl.setWordWrap(True)
        form = QFormLayout()
        form.addRow(tr("Localizar"), self.ed_busca)
        form.addRow(tr("Substituir por"), self.ed_novo)
        form.addRow(self.ck_caso)
        form.addRow(self.ck_palavra)

        self.bt_proximo = QPushButton(tr("Localizar próximo"))
        self.bt_substituir = QPushButton(tr("Substituir"))
        self.bt_tudo = QPushButton(tr("Substituir tudo"))
        self.bt_fechar = QPushButton(tr("Fechar"))
        self.bt_proximo.setDefault(True)
        self.bt_proximo.clicked.connect(lambda _c=False: self.localizar_proximo())
        self.bt_substituir.clicked.connect(lambda _c=False: self.substituir())
        self.bt_tudo.clicked.connect(lambda _c=False: self.substituir_tudo())
        self.bt_fechar.clicked.connect(self.close)
        botoes = QHBoxLayout()
        for b in (self.bt_proximo, self.bt_substituir, self.bt_tudo):
            botoes.addWidget(b)
        botoes.addStretch(1)
        botoes.addWidget(self.bt_fechar)

        lay = QVBoxLayout(self)
        lay.addLayout(form)
        lay.addWidget(self.lbl)
        lay.addLayout(botoes)
        for w in (self.ed_busca, self.ck_caso, self.ck_palavra):
            (w.textChanged if isinstance(w, QLineEdit) else w.toggled).connect(self._mudou_busca)

    def _mudou_busca(self, *_a) -> None:
        self.atual = None
        self.lbl.setText(" ")

    def _opcoes(self) -> tuple[str, bool, bool]:
        return self.ed_busca.text(), self.ck_caso.isChecked(), self.ck_palavra.isChecked()

    # ------------------------------------------------------------ find
    def localizar_proximo(self, depois_de: L.Ocorrencia | None = None) -> L.Ocorrencia | None:
        busca, caso, palavra = self._opcoes()
        if not busca:
            return None
        self.j.cena.terminar_edicao()
        ref = depois_de if depois_de is not None else self.atual
        oc = L.proxima(self.j.doc.apres, busca, caso, palavra, ref, self.j.doc.atual)
        self.atual = oc
        if oc is None:
            self.lbl.setText(tr("Nada encontrado."))
            return None
        total = len(L.todas(self.j.doc.apres, busca, caso, palavra))
        self.lbl.setText(tr("Slide {n} · {total} ocorrência(s) na apresentação", n=oc.slide + 1, total=total))
        self._mostrar(oc)
        return oc

    def _mostrar(self, oc: L.Ocorrencia) -> None:
        """Goes to the slide and selects the match in the text editor."""
        doc, cena = self.j.doc, self.j.cena
        doc.definir_atual(oc.slide)
        achado = L.props_de(doc.apres, oc)
        if achado is None:
            return
        o, _pr = achado
        if oc.celula is None:
            cena.iniciar_edicao(o)
        else:
            r, c = divmod(oc.celula, tabela.n_colunas(o))
            cena.iniciar_edicao_celula(o, r, c)
        ed = cena.editor
        if ed is not None:
            cur = ed.textCursor()
            cur.setPosition(min(oc.inicio, ed.document().characterCount() - 1))
            cur.setPosition(min(oc.fim, ed.document().characterCount() - 1), QTextCursor.KeepAnchor)
            ed.setTextCursor(cur)

    # ------------------------------------------------------------ replace
    def _ainda_vale(self, oc: L.Ocorrencia) -> tuple | None:
        """(object, props) if the match is still there (the text may have changed meanwhile)."""
        busca, caso, palavra = self._opcoes()
        achado = L.props_de(self.j.doc.apres, oc)
        if achado is None:
            return None
        texto = L.T.texto_plano(achado[1]["paragrafos"])
        return achado if (oc.inicio, oc.fim) in L.intervalos(texto, busca, caso, palavra) else None

    def substituir(self) -> None:
        """Replaces the match being shown and goes to the next one."""
        self.j.cena.terminar_edicao()
        oc = self.atual
        achado = self._ainda_vale(oc) if oc is not None else None
        if achado is None:
            self.localizar_proximo()
            return
        o, pr = achado
        novo = self.ed_novo.text()
        antes = o.estado()
        L.substituir_intervalo(pr, oc.inicio, oc.fim, novo)
        slide = self.j.doc.apres.slides[oc.slide]
        self.j.doc.alterar_objetos(slide, [o], [antes], [o.estado()], tr("Substituir"))
        self.atual = None
        ref = L.Ocorrencia(oc.slide, oc.obj, oc.celula, oc.inicio + len(novo) - 1, oc.inicio + len(novo))
        if self.localizar_proximo(ref) is None:
            self.lbl.setText(tr("Substituído. Não há mais ocorrências."))

    def substituir_tudo(self) -> int:
        busca, caso, palavra = self._opcoes()
        if not busca:
            return 0
        self.j.cena.terminar_edicao()
        doc = self.j.doc
        novo = self.ed_novo.text()
        total = 0
        doc.undo_stack.beginMacro(tr("Substituir tudo"))
        try:
            for slide in doc.apres.slides:
                for o in slide.objetos:
                    antes = o.estado()
                    n = 0
                    if o.tipo == "tabela":
                        for cel in o.props.get("celulas", []):
                            n += L.substituir_tudo(cel, busca, novo, caso, palavra)
                    elif L.tem_texto(o):
                        n += L.substituir_tudo(o.props, busca, novo, caso, palavra)
                    if n:
                        doc.alterar_objetos(slide, [o], [antes], [o.estado()], tr("Substituir tudo"))
                        total += n
        finally:
            doc.undo_stack.endMacro()
        self.atual = None
        self.lbl.setText(tr("{n} substituição(ões).", n=total) if total else tr("Nada encontrado."))
        return total
