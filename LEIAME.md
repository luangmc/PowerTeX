<h1 align="center">PowerTeX</h1>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="slides_tex/logo/powertex_branco.svg">
    <img src="slides_tex/logo/powertex.svg" width="180" alt="Logo do PowerTeX">
  </picture>
</p>

<p align="center"><b>Slides com LaTeX de verdade, montados com o mouse.</b></p>

<p align="center">
  <a href="https://github.com/luangmc/PowerTeX/releases/latest"><img src="https://img.shields.io/github/v/release/luangmc/PowerTeX?label=vers%C3%A3o&color=2563eb" alt="Versão mais recente"></a>
  <img src="https://img.shields.io/github/languages/top/luangmc/PowerTeX?logo=python&logoColor=white&color=3776AB" alt="Linguagem: Python">
  <img src="https://img.shields.io/badge/sistema-Windows%2010%20%7C%2011-0078D4" alt="Sistema: Windows 10 | 11">
  <a href="https://miktex.org/download"><img src="https://img.shields.io/badge/LaTeX-XeLaTeX%20%28MiKTeX%29-008080?logo=latex&logoColor=white" alt="LaTeX: XeLaTeX (MiKTeX)"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/licen%C3%A7a-MIT-yellow" alt="Licença: MIT"></a>
  <img src="https://img.shields.io/badge/estado-alfa-orange" alt="Estado: alfa">
</p>

<p align="center">
  O PowerTeX é um editor de slides para Windows. Você posiciona caixas de texto, equações, imagens, PDFs, formas e
  tabelas no slide com o mouse, e todo o texto é composto pelo <b>LaTeX (XeLaTeX)</b>. O resultado sai em PDF vetorial
  com a qualidade do LaTeX: o que você vê na tela é o que sai no PDF.
</p>

<p align="center"><i>Read in English: <a href="README.md">README.md</a></i></p>

<p align="center">
  <img src="docs/imagens/capa.png" width="49%" alt="Capa do tutorial do PowerTeX">
  <img src="docs/imagens/formulas.png" width="49%" alt="Fórmulas compostas pelo LaTeX">
  <img src="docs/imagens/formas.png" width="49%" alt="Formas e conectores">
  <img src="docs/imagens/tabelas.png" width="49%" alt="Tabelas e blocos de teorema">
</p>

## Monte os slides com um assistente de IA

O arquivo do projeto é texto simples: você pode pedir a um assistente de IA, como o Claude Code, que monte a
apresentação, e os slides aparecem no PowerTeX assim que cada um é salvo:

<p align="center">
  <img src="docs/imagens/demo.gif" width="100%" alt="Um assistente de IA montando uma apresentação no PowerTeX, slide por slide">
</p>

O assistente só precisa do [LLM_INSTRUCTIONS.md](LLM_INSTRUCTIONS.md), o guia do formato do arquivo.

## Funcionalidades

**Texto e fórmulas**
- Todo texto é compilado pelo XeLaTeX: fórmulas com `$...$` no meio do texto e `$$...$$` em destaque, com qualquer fonte instalada no computador.
- Mais de 120 fontes do LaTeX (Roboto, Lato, Montserrat, EB Garamond, Fira Sans...) em *Mais fontes*: o MiKTeX baixa sozinho a que você escolher.
- Edição direto no slide: negrito, itálico, sublinhado, cores, sobrescrito/subscrito, links (clicáveis no PDF).
- Listas com marcadores e numeradas, em níveis, com recuos e espaçamento entre linhas e parágrafos.
- O texto pode encolher sozinho para caber na caixa.
- **Inserir > Código LaTeX…** transforma código do Beamer (`itemize`, `enumerate`, blocos, teoremas, `columns`, `figure`, tabelas booktabs) em objetos do slide.

**Imagens, formas e tabelas**
- Imagens e **PDFs vinculados ao arquivo original**: regrave a figura e o slide atualiza sozinho; o PDF continua vetorial na exportação. Também EPS, SVG e GIFs animados (com busca no GIPHY).
- Cortar imagens, recortar no formato de uma forma, sombra.
- Formas, linhas, setas, polígonos, curvas, chaves e colchetes; degradê, transparência, espelhar; conectores que acompanham as formas em que estão presos.
- Tabelas (inclusive no estilo booktabs) e blocos prontos como os do Beamer (bloco, alerta, exemplo, teorema, definição…), com legendas "Figura n" / "Tabela n" automáticas.
- Agrupar, camadas, alinhar e distribuir, guias inteligentes, régua e grade, travar, copiar posição e tamanho, localizar e substituir.

**Apresentar e exportar**
- Apresentação em tela cheia com ponteiro laser, caneta, marca-texto e borracha.
- Animações (aparecer, esmaecer, deslizar, zoom), ao clicar, junto ou depois da anterior. No PDF cada clique vira uma página, como no Beamer, ou só o slide completo.
- Exportar todos os slides ou só alguns; ocultar slides; numeração.
- Exportar pela linha de comando (sem janela): `PowerTeX.exe --exportar projeto.slx saida.pdf --png pasta`.

**Modelos e segurança**
- Modelos (`.slxt`) com tema, slide mestre, estilos de slide e blocos; o modelo **PowerTeX** vem com o programa.
- Qualquer tamanho de slide: 16:9, 4:3, 16:10, A4 ou personalizado, e dá para mudar depois.
- Salvamento automático, **histórico de versões** (volte a qualquer versão anterior) e recuperação se o programa fechar sem querer.
- O arquivo do projeto (`.slx`) é texto JSON: pode ser editado por scripts ou por um assistente de IA, e o programa aberto recarrega na hora. Veja [LLM_INSTRUCTIONS.md](LLM_INSTRUCTIONS.md).
- Interface em português ou inglês (Exibir > Idioma).

## Instalação

O PowerTeX roda no **Windows 10 ou 11**.

1. Instale o **[MiKTeX](https://miktex.org/download)** (o LaTeX que o PowerTeX usa). O instalador padrão já traz
   tudo o que o PowerTeX precisa.
2. Baixe `PowerTeX-x.y.z-windows.zip` na **[página de Releases](https://github.com/luangmc/PowerTeX/releases/latest)**.
3. Descompacte onde quiser e abra `PowerTeX\PowerTeX.exe` (a pasta inteira precisa ficar junta).

Na primeira vez que você digitar um texto, o MiKTeX pode pedir para instalar alguns pacotes do LaTeX: aceite (ou
ligue "instalar pacotes que faltam automaticamente" no MiKTeX). Se algo não funcionar, rode
`PowerTeX.exe --autoteste resultado.txt` e veja o relatório: ele diz o que está faltando.

## Para começar

Abra **Ajuda > Tutorial** (ou o botão **Tutorial** da tela inicial). É um projeto comum que mostra todas as
funcionalidades; edite à vontade. Aperte **F1** para ver os atalhos e dicas.

## Onde ficam os arquivos

- Seus projetos: onde você os criar (cada projeto é uma pasta com o arquivo `.slx` e as figuras).
  O tutorial e os projetos ainda não salvos ficam em `Documentos\PowerTeX`.
- Cache, cópias de recuperação e prints colados: `%LOCALAPPDATA%\PowerTeX` (a pasta `cache` pode ser apagada sem medo).
- Configurações: registro do Windows, `HKCU\Software\PowerTeX`.

## Licença

O PowerTeX é distribuído sob a [licença MIT](LICENSE).

Feito por Luan Gomes Mattosinhos de Carvalho ([github.com/luangmc](https://github.com/luangmc)).
