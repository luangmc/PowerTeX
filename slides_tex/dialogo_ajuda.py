"""Ajuda: atalhos e dicas (F1)."""

from __future__ import annotations

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout

from . import __version__
from . import idioma
from .idioma import tr

HTML = """
<h2>PowerTeX {versao}</h2>
<p>Slides com <b>LaTeX de verdade</b>, montados com o mouse.</p>

<h3>Criar</h3>
<ul>
<li><b>Texto</b>: clique em <i>Texto</i> e clique/arraste no slide. Escreva equações entre cifrões:
<code>$E=mc^2$</code> (em linha) ou <code>$$\\int_0^1 x^2dx$$</code> (em destaque). Use <code>\\$</code> para um cifrão comum.</li>
<li><b>Formas e linhas</b>: botões <i>Forma</i> e <i>Linha</i> (a seta ao lado escolhe o tipo). Shift ao arrastar mantém a proporção
(círculo/quadrado) ou trava o ângulo da linha. Polígono e curva: clique ponto a ponto; clique no 1º ponto, Enter ou duplo clique termina; Esc cancela.</li>
<li><b>Imagens e PDFs</b>: botão <i>Imagem</i>, arrastar o arquivo para o slide, ou Ctrl+V. A figura fica <b>vinculada ao arquivo</b>:
se você regravar o arquivo, o slide atualiza sozinho.</li>
</ul>

<h3>Editar</h3>
<ul>
<li><b>Duplo clique</b> numa caixa ou forma edita o texto; numa linha, polígono ou curva edita os <b>pontos</b>
(duplo clique na borda cria um ponto, num ponto remove).</li>
<li><b>Alt+clique</b> escolhe um só objeto dentro de um grupo. <b>Shift</b> ao arrastar trava o movimento num eixo.
Setas movem 1 pt (com Shift, 10 pt).</li>
<li>Selecione um trecho do texto e use a barra de formatação (fonte, tamanho, negrito, cor, alinhamento).</li>
</ul>

<h3>Atalhos</h3>
<table cellpadding="3">
<tr><td><b>Ctrl+N / O / S</b></td><td>Novo / Abrir / Salvar</td><td><b>Ctrl+Shift+S</b></td><td>Salvar como</td></tr>
<tr><td><b>Ctrl+Z / Y</b></td><td>Desfazer / Refazer</td><td><b>Ctrl+E</b></td><td>Exportar PDF</td></tr>
<tr><td><b>Ctrl+C / X / V</b></td><td>Copiar / Recortar / Colar</td><td><b>Ctrl+D</b></td><td>Duplicar</td></tr>
<tr><td><b>Ctrl+A</b></td><td>Selecionar tudo</td><td><b>Delete / Backspace</b></td><td>Excluir</td></tr>
<tr><td><b>Ctrl+G</b></td><td>Agrupar</td><td><b>Ctrl+Shift+G</b></td><td>Desagrupar</td></tr>
<tr><td><b>Ctrl+PgUp / PgDn</b></td><td>Avançar / recuar uma camada</td><td><b>Ctrl+Shift+PgUp / PgDn</b></td><td>Para a frente / para trás</td></tr>
<tr><td><b>Ctrl+M</b></td><td>Novo slide</td><td><b>Ctrl + roda / Ctrl + − / +</b></td><td>Zoom (Ctrl+0: ajustar ao slide)</td></tr>
<tr><td><b>Ctrl+B / I / U</b></td><td>Negrito / itálico / sublinhado</td><td><b>Ctrl+Shift+L / E / R / J</b></td><td>Alinhar texto</td></tr>
<tr><td><b>Ctrl+K</b></td><td>Inserir link (no texto)</td><td><b>Ctrl + clique</b></td><td>Abre o link (ao editar o texto)</td></tr>
<tr><td><b>F5</b></td><td>Apresentar do início</td><td><b>Shift+F5</b></td><td>Apresentar do slide atual</td></tr>
<tr><td><b>Ctrl+Shift+. / ,</b></td><td>Aumentar / diminuir a fonte (ou as setinhas ▲▼ ao lado do tamanho)</td><td><b>Duplo clique no número do slide</b></td><td>Numeração: tamanho, fonte, cor…</td></tr>
<tr><td><b>F1</b></td><td>Esta ajuda</td><td></td><td></td></tr>
</table>

<h3>Apresentação</h3>
<p>→ ↓ Espaço Enter avançam · ← ↑ Backspace voltam · Home / End · clique avança · roda do mouse navega ·
<b>L</b> liga/desliga o <b>ponteiro laser</b> (ou segure o botão direito) · <b>D</b> caneta · <b>H</b> marca-texto ·
<b>E</b> borracha · <b>C</b> apaga os desenhos do slide · <b>Esc</b> volta ao cursor (e, de novo, sai). Leve o mouse ao canto
inferior esquerdo para ver a barra de ferramentas (cores, limpar, sair).</p>

<h3>Tela inicial</h3>
<p>Ao abrir o PowerTeX aparecem os <b>projetos recentes</b> (clique para abrir; digite para procurar) e os botões Novo projeto / Abrir projeto. <b>Esc</b> fecha a tela. Para voltar a ela: <i>Arquivo ▸ Tela inicial</i>. Dá para desligá-la no quadradinho “Mostrar esta tela ao abrir”.</p>

<h3>GIFs e stickers</h3>
<p>GIFs animados se mexem no slide e na apresentação (no PDF fica o primeiro quadro). Para procurar na internet: seta do botão <b>Imagem ▸ GIFs e stickers (GIPHY)</b> (ou Inserir). Na primeira vez o programa explica como criar a chave gratuita do GIPHY.</p>

<h3>Animações</h3>
<p>Botão <b>Animar</b>: abre o painel de animações. Selecione um objeto no slide e clique em
<i>+ Animar o objeto selecionado</i>: ele passa a <b>aparecer num clique</b> (animar de novo o mesmo objeto cria a
<b>saída</b>, que o faz sumir). No painel dá para trocar o efeito (aparecer, esmaecer, deslizar, zoom), o início
(<i>ao clicar</i>, <i>junto com a anterior</i>, <i>depois da anterior</i>) e a duração; arraste os itens para mudar a ordem.
Com o painel aberto, cada objeto animado mostra o número do clique (azul = entra, vermelho = sai).
Na apresentação cada clique toca a próxima animação; voltar desfaz um clique. Ao exportar o PDF você escolhe:
<b>uma página por clique</b> (como no Beamer) ou <b>só o slide completo</b>.</p>

<h3>Tema e slide mestre</h3>
<p><i>Tema</i> define fundo, fonte e cores dos objetos novos. <i>Mestre</i> abre o slide mestre: o que você colocar nele
(logotipo, faixa, rodapé…) aparece em <b>todos</b> os slides; com nada selecionado, o painel da direita deixa
ocultar o mestre ou trocar o fundo de um slide.</p>

<h3>Se algo der errado</h3>
<p>O programa faz uma <b>cópia de segurança a cada minuto</b> enquanto há alterações não salvas; se ele fechar sem
querer, na próxima vez oferece recuperá-la. Texto vermelho num slide = erro de LaTeX naquela caixa
(por exemplo, um <code>$</code> sem par ou um comando inexistente).</p>
"""


HTML_EN = """
<h2>PowerTeX {versao}</h2>
<p>Slides with <b>real LaTeX</b>, built with the mouse.</p>

<h3>Create</h3>
<ul>
<li><b>Text</b>: click <i>Text</i> and click/drag on the slide. Write equations between dollar signs:
<code>$E=mc^2$</code> (inline) or <code>$$\\int_0^1 x^2dx$$</code> (displayed). Use <code>\\$</code> for a plain dollar sign.</li>
<li><b>Shapes and lines</b>: <i>Shape</i> and <i>Line</i> buttons (the arrow next to them chooses the kind). Shift while dragging keeps
the proportions (circle/square) or locks the angle of the line. Polygon and curve: click point by point; clicking the 1st point,
Enter or a double click finishes; Esc cancels.</li>
<li><b>Images and PDFs</b>: <i>Image</i> button, drag the file onto the slide, or Ctrl+V. The figure stays <b>linked to the file</b>:
if you save the file again, the slide updates by itself.</li>
</ul>

<h3>Edit</h3>
<ul>
<li><b>Double click</b> on a box or shape edits its text; on a line, polygon or curve it edits the <b>points</b>
(double click on the edge creates a point, on a point removes it).</li>
<li><b>Alt+click</b> picks a single object inside a group. <b>Shift</b> while dragging locks the movement to one axis.
Arrow keys move 1 pt (with Shift, 10 pt).</li>
<li>Select part of the text and use the formatting bar (font, size, bold, color, alignment).</li>
</ul>

<h3>Shortcuts</h3>
<table cellpadding="3">
<tr><td><b>Ctrl+N / O / S</b></td><td>New / Open / Save</td><td><b>Ctrl+Shift+S</b></td><td>Save as</td></tr>
<tr><td><b>Ctrl+Z / Y</b></td><td>Undo / Redo</td><td><b>Ctrl+E</b></td><td>Export PDF</td></tr>
<tr><td><b>Ctrl+C / X / V</b></td><td>Copy / Cut / Paste</td><td><b>Ctrl+D</b></td><td>Duplicate</td></tr>
<tr><td><b>Ctrl+A</b></td><td>Select all</td><td><b>Delete / Backspace</b></td><td>Delete</td></tr>
<tr><td><b>Ctrl+G</b></td><td>Group</td><td><b>Ctrl+Shift+G</b></td><td>Ungroup</td></tr>
<tr><td><b>Ctrl+PgUp / PgDn</b></td><td>Bring forward / send backward</td><td><b>Ctrl+Shift+PgUp / PgDn</b></td><td>Bring to front / send to back</td></tr>
<tr><td><b>Ctrl+M</b></td><td>New slide</td><td><b>Ctrl + wheel / Ctrl + − / +</b></td><td>Zoom (Ctrl+0: fit to slide)</td></tr>
<tr><td><b>Ctrl+B / I / U</b></td><td>Bold / italic / underline</td><td><b>Ctrl+Shift+L / E / R / J</b></td><td>Align text</td></tr>
<tr><td><b>Ctrl+K</b></td><td>Insert link (in the text)</td><td><b>Ctrl + click</b></td><td>Opens the link (while editing the text)</td></tr>
<tr><td><b>F5</b></td><td>Present from the beginning</td><td><b>Shift+F5</b></td><td>Present from the current slide</td></tr>
<tr><td><b>Ctrl+Shift+. / ,</b></td><td>Increase / decrease the font size (or the small ▲▼ arrows next to the size)</td><td><b>Double click on the slide number</b></td><td>Numbering: size, font, color…</td></tr>
<tr><td><b>F1</b></td><td>This help</td><td></td><td></td></tr>
</table>

<h3>Presentation</h3>
<p>→ ↓ Space Enter go forward · ← ↑ Backspace go back · Home / End · click goes forward · mouse wheel navigates ·
<b>L</b> turns the <b>laser pointer</b> on/off (or hold the right button) · <b>D</b> pen · <b>H</b> highlighter ·
<b>E</b> eraser · <b>C</b> clears the drawings of the slide · <b>Esc</b> back to the cursor (and, again, exits). Move the mouse to the
bottom-left corner to see the toolbar (colors, clear, exit).</p>

<h3>Start screen</h3>
<p>When PowerTeX opens it shows the <b>recent projects</b> (click to open; type to search) and the New project / Open project buttons.
<b>Esc</b> closes the screen. To come back to it: <i>File ▸ Start screen</i>. It can be turned off in the “Show this screen when PowerTeX opens” box.</p>

<h3>GIFs and stickers</h3>
<p>Animated GIFs move on the slide and in the presentation (the PDF shows the first frame). To search the internet: arrow of the
<b>Image ▸ GIFs and stickers (GIPHY)</b> button (or Insert). The first time, the program explains how to create the free GIPHY key.</p>

<h3>Animations</h3>
<p><b>Animate</b> button: opens the animations panel. Select an object on the slide and click
<i>+ Animate the selected object</i>: it now <b>appears on a click</b> (animating the same object again creates the
<b>exit</b>, which makes it disappear). In the panel you can change the effect (appear, fade, slide, zoom), the start
(<i>on click</i>, <i>with previous</i>, <i>after previous</i>) and the duration; drag the items to change the order.
While the panel is open, each animated object shows its click number (blue = enters, red = exits).
In the presentation each click plays the next animation; going back undoes a click. When exporting the PDF you choose:
<b>one page per click</b> (as in Beamer) or <b>only the complete slide</b>.</p>

<h3>Theme and master slide</h3>
<p><i>Theme</i> sets the background, font and colors of new objects. <i>Master</i> opens the master slide: what you put on it
(logo, band, footer…) appears on <b>every</b> slide; with nothing selected, the right panel lets you
hide the master or change the background of a slide.</p>

<h3>If something goes wrong</h3>
<p>The program makes a <b>backup copy every minute</b> while there are unsaved changes; if it closes by
accident, the next time it offers to recover it. Red text on a slide = LaTeX error in that box
(for example, a <code>$</code> without its pair or a command that does not exist).</p>
"""


class DialogoAjuda(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(tr("Ajuda - PowerTeX"))
        self.resize(760, 640)
        nav = QTextBrowser()
        nav.setOpenExternalLinks(True)
        nav.setHtml((HTML_EN if idioma.atual() == "en" else HTML).format(versao=__version__))
        botoes = QDialogButtonBox(QDialogButtonBox.Close)
        botoes.rejected.connect(self.reject)
        botoes.accepted.connect(self.accept)
        lay = QVBoxLayout(self)
        lay.addWidget(nav)
        lay.addWidget(botoes)
        self.navegador = nav
