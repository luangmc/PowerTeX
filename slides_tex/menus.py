"""Menu bar (File, Edit, View, Insert, Format, Slide, Arrange, Help).

The items are the same actions (QAction) as the toolbars: changing the state of one changes the other.
The toolbars become compact shortcuts (icons only).
"""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import QMenu, QToolButton

from .idioma import N_
from .modelo import FORMAS_ABERTAS, FORMAS_FECHADAS, GRUPOS_FORMAS, NOME_FORMA


def _atalho(texto: str, atalho: str) -> str:
    return f"{texto}\t{atalho}"


def criar_menus(j) -> None:
    """Creates the menu bar of the main window `j` and makes the toolbars compact."""
    mb = j.menuBar()
    fmt = j.barra_fmt

    # ------------------------------------------------------------------ File
    m = mb.addMenu(tr("&Arquivo"))
    m.addAction(j.a_tela_inicial)
    m.addSeparator()
    m.addAction(j.a_novo_proj)
    m.addAction(j.a_abrir)
    m.addAction(tr("Abrir arquivo .slx…"), lambda: j.abrir_arquivo())
    recentes = m.addMenu(tr("Abrir recente"))
    recentes.aboutToShow.connect(lambda: j._preencher_recentes(recentes))
    m.addSeparator()
    m.addAction(j.a_salvar)
    m.addAction(j.a_salvar_como)
    m.addAction(j.a_auto)
    m.addAction(j.a_versoes)
    m.addSeparator()
    m.addAction(j.a_pdf)
    m.addAction(tr("Exportar PDF (slides específicos)…"), lambda: j.exportar_pdf_slides())
    m.addSeparator()
    m.addAction(j.a_tema_apres)
    m.addAction(j.a_tamanho_slide)
    modelo = m.addMenu(tr("Modelo"))
    modelo.aboutToShow.connect(lambda: j._preencher_menu_modelos(modelo))
    m.addSeparator()
    m.addAction(tr("Sair"), j.close)

    # ------------------------------------------------------------------ Edit
    m = mb.addMenu(tr("&Editar"))
    for a in (j.a_desfazer, j.a_refazer):
        m.addAction(a)
    m.addSeparator()
    for a in (j.a_recortar, j.a_copiar):
        m.addAction(a)
    m.addAction(_atalho(tr("Colar"), "Ctrl+V"), j._colar)
    m.addAction(j.a_colar_simples)
    m.addAction(j.a_duplicar)
    m.addAction(j.a_excluir)
    m.addSeparator()
    m.addAction(j.a_sel_tudo)
    m.addAction(j.a_localizar)

    # ------------------------------------------------------------------ View
    m = mb.addMenu(tr("E&xibir"))
    m.addAction(j.a_apresentar_inicio)
    m.addAction(j.a_apresentar)
    m.addAction(j.a_visao_grade)
    m.addSeparator()
    m.addAction(_atalho(tr("Ajustar ao slide"), "Ctrl+0"), j.visao.ajustar)
    m.addAction(_atalho(tr("Aumentar o zoom"), "Ctrl++"), lambda: j.controle_zoom.passo(+1))
    m.addAction(_atalho(tr("Diminuir o zoom"), "Ctrl+−"), lambda: j.controle_zoom.passo(-1))
    m.addSeparator()
    m.addAction(j.a_arquivos)
    m.addAction(j.a_propriedades)
    m.addAction(j.a_animacoes)
    m.addAction(j.a_guias)
    m.addAction(j.a_reguas)
    j.registrar_menu_grade(m.addMenu(tr("Grade")))
    m.addAction(j.a_tema)
    j.registrar_menu_idioma(m.addMenu(tr("Idioma (Language)")))

    # ------------------------------------------------------------------ Insert
    m = mb.addMenu(tr("&Inserir"))
    m.addAction(j.ferramentas["texto"])
    m.addAction(j.a_imagem)
    m.addAction(j.a_giphy)
    tabela = m.addMenu(tr("Tabela"))
    for linhas, colunas in ((2, 2), (3, 3), (4, 3), (5, 4), (6, 5)):
        tabela.addAction(tr("{linhas} × {colunas}", linhas=linhas, colunas=colunas), lambda l=linhas, c=colunas: j.inserir_tabela(l, c))
    tabela.addSeparator()
    tabela.addAction(tr("Outro tamanho…"), j._inserir_tabela_perguntando)
    j.registrar_menu_blocos(m.addMenu(tr("Bloco")))
    m.addAction(j.a_link)
    m.addAction(j.a_animar_selecao)
    m.addAction(tr("Código LaTeX…"), lambda: j.inserir_codigo_latex())
    formas = m.addMenu(tr("Forma"))
    for f in FORMAS_FECHADAS:
        formas.addAction(j.ferramentas[f])
    formas.addSeparator()
    for g, fs in GRUPOS_FORMAS + ((N_("Chaves, colchetes e parênteses"), FORMAS_ABERTAS),):
        sub = formas.addMenu(tr(g))
        for f in fs:
            sub.addAction(j.ferramentas[f])
    linhas_m = m.addMenu(tr("Linha e seta"))
    for f in ("linha", "seta", "seta_dupla", "poligono", "curva"):
        linhas_m.addAction(j.ferramentas[f])
    m.addSeparator()
    m.addAction(_atalho(tr("Novo slide"), "Ctrl+M"), j.doc.novo_slide)
    m.addAction(j.a_numeracao)

    # ------------------------------------------------------------------ Format
    m = mb.addMenu(tr("F&ormatar"))
    for a in (fmt.a_b, fmt.a_i, fmt.a_u, fmt.a_sup, fmt.a_sub):
        m.addAction(a)
    m.addAction(fmt.a_maior)
    m.addAction(fmt.a_menor)
    m.addSeparator()
    alin = m.addMenu(tr("Alinhamento"))
    for a in fmt.a_alin.values():
        alin.addAction(a)
    m.addAction(tr("Cortar imagem"), lambda: j.cortar_imagem_selecionada())
    m.addAction(tr("Converter comandos LaTeX do texto"), lambda: j.converter_latex_selecao())
    valin = m.addMenu(tr("Alinhamento vertical"))
    for a in fmt.a_valin.values():
        valin.addAction(a)
    listas = m.addMenu(tr("Marcadores e numeração"))
    listas.addAction(fmt.a_marc)
    listas.addAction(fmt.a_num)
    m.addMenu(fmt.montar_menu_espacamento(m)).setText(tr("Espaçamento entre linhas e parágrafos"))
    m.addSeparator()
    j.registrar_menu_estilos(m.addMenu(tr("Estilo do slide")))

    # ------------------------------------------------------------------ Slide
    m = mb.addMenu(tr("&Slide"))
    m.addAction(_atalho(tr("Novo slide"), "Ctrl+M"), j.doc.novo_slide)
    m.addAction(tr("Duplicar o slide"), lambda: j.doc.duplicar_slide(j.doc.atual))
    m.addAction(tr("Copiar slide"), lambda: j.miniaturas.copiar_slide())
    m.addAction(tr("Colar slide (depois do atual)"), lambda: j.miniaturas.colar_slide())
    m.addAction(tr("Excluir o slide"), lambda: j.doc.remover_slide(j.doc.atual) if len(j.doc.apres.slides) > 1 else None)
    m.addAction(tr("Ocultar/mostrar o slide"), lambda: j.doc.ocultar_slide(j.doc.atual))
    m.addSeparator()
    j.registrar_menu_estilos(m.addMenu(tr("Estilo do slide")))
    m.addAction(tr("Atualizar o estilo com as caixas deste slide"), lambda: j.atualizar_estilo_do_slide())
    m.addAction(j.a_numeracao)
    m.addAction(j.a_mestre)
    m.addAction(j.a_tema_apres)

    # ------------------------------------------------------------------ Arrange
    m = mb.addMenu(tr("&Organizar"))
    ordem = m.addMenu(tr("Ordem"))
    for a in j.a_ordem.values():
        ordem.addAction(a)
    m.addAction(j.a_agrupar)
    m.addAction(j.a_desagrupar)
    m.addAction(j.a_copiar_geom)
    m.addAction(j.a_colar_geom)
    al = m.addMenu(tr("Alinhar"))
    for a in j.a_alinhar.values():
        al.addAction(a)
    di = m.addMenu(tr("Distribuir"))
    for a in j.a_distribuir.values():
        di.addAction(a)
    es = m.addMenu(tr("Espelhar"))
    for a in j.a_espelhar.values():
        es.addAction(a)
    m.addAction(j.a_travar)

    # ------------------------------------------------------------------ Help
    m = mb.addMenu(tr("A&juda"))
    m.addAction(j.a_ajuda)
    m.addAction(j.a_tutorial)

    # ------------------------------------------------- shortcut bars: icons only, compact
    j.barra.setToolButtonStyle(Qt.ToolButtonIconOnly)
    j.barra.setIconSize(QSize(22, 22))
    for bt in j.barra.findChildren(QToolButton):
        bt.setToolButtonStyle(Qt.ToolButtonIconOnly)
        bt.setIconSize(QSize(22, 22))
    j.bt_apresentar.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)       # the present button keeps its text
    criar_pesquisa(j)


# ====================================================================== search in the menus (Alt+/)
import unicodedata

from PySide6.QtCore import QStringListModel
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QCompleter, QHBoxLayout, QLineEdit, QWidget
from .idioma import tr

# words the user may type to find an item (besides its name and the menu it is in)
SINONIMOS = {
    "numerar": "numeração numero número página paginação pagina contagem slides fonte cor tamanho do número",
    "tamanho da fonte": "aumentar diminuir fonte maior menor letra",
    "tamanho do slide": "configuração da página configurar página page setup proporção formato 4:3 16:9 16:10 a4 widescreen dimensões resolução tamanho",
    "histórico de versões": "versão versoes versões controle de versão backup restaurar voltar antigo anterior recuperar history",
    "tela inicial": "início inicio boas-vindas welcome recentes projetos abrir começar comecar",
    "painel de propriedades": "ocultar esconder painel direita lateral menu da direita",
    "link": "hiperlink hyperlink endereço endereco url site href",
    "posição e tamanho": "medidas igualar mesmo tamanho mesma posição copiar formato geometria imagem figura",
    "estilo do slide": "layout capa título titulo subtítulo subtitulo seção secao",
    "modelo": "template tema aparência aparencia",
    "tema": "cores fundo fonte aparência aparencia",
    "mestre": "master fundo fixo todos os slides",
    "tabela": "grade linhas colunas células celulas",
    "imagem": "figura foto pdf",
    "gifs e stickers": "gif sticker figurinha animado animada animação meme giphy internet pesquisar buscar web",
    "caixa de texto": "texto escrever",
    "forma": "retângulo retangulo círculo circulo elipse losango triângulo triangulo chave chaves colchete colchetes parêntese parenteses estrela seta grossa balão balao fala nuvem coração coracao pentágono hexágono octógono cruz raio trapézio paralelogramo chevron",
    "visão em grade (todos os slides)": "classificador organizar reordenar ordem dos slides miniaturas todos grid sorter",
    "régua": "regua ruler medidas centímetros ocultar esconder tirar remover sumir hide",
    "mostrar grade": "grid quadriculado linhas grade encaixar alinhar",
    "localizar e substituir": "procurar buscar pesquisar achar encontrar trocar substituir find replace texto palavra",
    "colar sem formatação": "texto simples puro plain paste colar só o texto limpar formatação",
    "ocultar/mostrar o slide": "esconder pular slide oculto skip invisível apresentação",
    "travar posição e tamanho": "bloquear trancar fixar cadeado lock prender destravar desbloquear",
    "espelhar": "inverter virar flip refletir espelho horizontal vertical",
    "sobrescrito": "expoente elevado superscript índice indice subscrito subscript potência potencia",
    "linha e seta": "seta polígono poligono curva",
    "espaçamento": "entrelinha entre linhas parágrafo paragrafo",
    "marcadores": "lista bullets numerada",
    "exportar": "pdf imprimir salvar como pdf",
    "apresentar": "slideshow tela cheia projetar",
    "zoom": "ampliar reduzir aproximar",
    "claro/escuro": "tema escuro dark modo noturno",
    "desfazer": "undo voltar",
    "refazer": "redo",
    "painel de arquivos": "pasta projeto explorador",
    "animar": "animação animacao animações animacoes movimento transição transicao aparecer surgir sumir "
              "efeito clique entrada saída saida pause beamer overlay uncover",
    "animação": "animar movimento aparecer surgir efeito clique entrada saída saida pause beamer overlay",
    "salvar automaticamente": "autosave automático automatico",
    "duplicar": "copiar cópia copia",
    "excluir": "apagar deletar remover",
    "alinhar": "alinhamento centralizar",
}


def _sem_acento(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn").lower()


def _percorrer(menu: QMenu, caminho: list[str], saida: list[tuple[str, object]]) -> None:
    for a in menu.actions():
        if a.isSeparator():
            continue
        texto = a.text().split("\t")[0].replace("&", "").strip()
        if not texto:
            continue
        if a.menu() is not None:
            _percorrer(a.menu(), caminho + [texto], saida)
        else:
            saida.append((" ▸ ".join(caminho + [texto]), a))


class BuscaMenus(QLineEdit):
    """"Search the menus" box: type a term (e.g. numbering) and choose the item to run it."""

    def __init__(self, janela) -> None:
        super().__init__()
        self.janela = janela
        self.setPlaceholderText(tr("Pesquisar nos menus (Alt+/)"))
        self.setClearButtonEnabled(True)
        self.setFixedWidth(300)
        self.setToolTip(tr("Procure uma função ou termo (ex.: numeração, tabela, espaçamento) e aperte Enter"))
        self._acoes: dict[str, object] = {}
        self._modelo = QStringListModel(self)
        self._compl = QCompleter(self._modelo, self)
        self._compl.setCaseSensitivity(Qt.CaseInsensitive)
        self._compl.setFilterMode(Qt.MatchContains)
        self._compl.setMaxVisibleItems(12)
        self.setCompleter(self._compl)
        self._compl.activated[str].connect(self.executar)
        self.returnPressed.connect(self._enter)
        self.reconstruir()

    def reconstruir(self) -> None:
        """Reads the menu items again (call it after building/changing the menus)."""
        itens: list[tuple[str, object]] = []
        for a in self.janela.menuBar().actions():
            if a.menu() is not None:
                _percorrer(a.menu(), [a.text().replace("&", "")], itens)
        self._acoes = {}
        exibicao = []
        for caminho, acao in itens:
            if caminho in self._acoes:
                continue
            self._acoes[caminho] = acao
            exibicao.append(caminho)
        self._modelo.setStringList(exibicao)
        self._indice = {c: _sem_acento(c + " " + self._extras(c)) for c in exibicao}

    @staticmethod
    def _extras(caminho: str) -> str:
        baixo = caminho.lower()
        return " ".join(v for k, v in SINONIMOS.items() if k in baixo)

    def procurar(self, termo: str) -> list[str]:
        """Menu items that match the term (ignoring accents and case)."""
        palavras = _sem_acento(termo).split()
        if not palavras:
            return []
        return [c for c, chave in self._indice.items() if all(p in chave for p in palavras)]

    def keyPressEvent(self, ev) -> None:
        super().keyPressEvent(ev)
        if ev.key() not in (Qt.Key_Return, Qt.Key_Enter, Qt.Key_Escape, Qt.Key_Up, Qt.Key_Down):
            self._atualizar_lista()

    def _atualizar_lista(self) -> None:
        achados = self.procurar(self.text())
        self._modelo.setStringList(achados if self.text().strip() else list(self._acoes))
        self._compl.setCompletionPrefix("")
        if achados:
            self._compl.complete()

    def _enter(self) -> None:
        achados = self.procurar(self.text())
        if achados:
            self.executar(achados[0])

    def executar(self, caminho: str) -> None:
        acao = self._acoes.get(caminho)
        self.clear()
        self.clearFocus()
        self.janela.visao.setFocus()
        if acao is not None and acao.isEnabled():
            acao.trigger()
        elif acao is not None:
            self.janela.statusBar().showMessage(tr("“{caminho}” não está disponível agora.", caminho=caminho), 4000)


def criar_pesquisa(j) -> BuscaMenus:
    busca = BuscaMenus(j)
    caixa = QWidget()                                   # container with margins: the box does not touch the edge of the window
    lay = QHBoxLayout(caixa)
    lay.setContentsMargins(8, 1, 14, 1)
    lay.addWidget(busca)
    j.menuBar().setCornerWidget(caixa, Qt.TopRightCorner)
    j._caixa_busca = caixa                              # (keeps the reference: otherwise Python deletes the box)
    j.busca_menus = busca
    atalho = QShortcut(QKeySequence("Alt+/"), j)
    atalho.activated.connect(lambda: (busca.setFocus(), busca.selectAll()))
    return busca
