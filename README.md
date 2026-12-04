<h1 align="center">PowerTeX</h1>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="slides_tex/logo/powertex_branco.svg">
    <img src="slides_tex/logo/powertex.svg" width="180" alt="PowerTeX logo">
  </picture>
</p>

<p align="center"><b>Slides with real LaTeX, built with the mouse.</b></p>

<p align="center">
  <a href="https://github.com/luangmc/PowerTeX/releases/latest"><img src="https://img.shields.io/github/v/release/luangmc/PowerTeX?label=release&color=2563eb" alt="Latest release"></a>
  <img src="https://img.shields.io/github/languages/top/luangmc/PowerTeX?logo=python&logoColor=white&color=3776AB" alt="Language: Python">
  <img src="https://img.shields.io/badge/platform-Windows%2010%20%7C%2011-0078D4" alt="Platform: Windows 10 | 11">
  <a href="https://miktex.org/download"><img src="https://img.shields.io/badge/LaTeX-XeLaTeX%20%28MiKTeX%29-008080?logo=latex&logoColor=white" alt="LaTeX: XeLaTeX (MiKTeX)"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-yellow" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/status-early%20alpha-orange" alt="Status: early alpha">
</p>

<p align="center">
  PowerTeX is a desktop slide editor for Windows. You place text boxes, equations, images, PDFs, shapes and tables
  on the slide with the mouse, and every piece of text is typeset by <b>LaTeX (XeLaTeX)</b>. The result is exported
  as a vector PDF with the quality of LaTeX: what you see on screen is what you get in the PDF.
</p>

<p align="center"><i>Leia em português: <a href="LEIAME.md">LEIAME.md</a></i></p>

<p align="center">
  <img src="docs/imagens/capa.png" width="49%" alt="Title slide of the PowerTeX tutorial">
  <img src="docs/imagens/formulas.png" width="49%" alt="Formulas typeset by LaTeX">
  <img src="docs/imagens/formas.png" width="49%" alt="Shapes and connectors">
  <img src="docs/imagens/tabelas.png" width="49%" alt="Tables and theorem blocks">
</p>

## Build slides with an AI assistant

The project file is plain text, so you can ask an AI assistant such as Claude Code to build the presentation for you,
and the slides show up in PowerTeX as soon as each one is saved:

<p align="center">
  <img src="docs/imagens/demo.gif" width="100%" alt="An AI assistant building a PowerTeX presentation, slide by slide">
</p>

The assistant only needs [LLM_INSTRUCTIONS.md](LLM_INSTRUCTIONS.md), the guide to the file format.

## Features

**Text and formulas**
- All text is compiled by XeLaTeX: inline math with `$...$`, displayed math with `$$...$$`, any font installed on your computer.
- More than 120 LaTeX fonts (Roboto, Lato, Montserrat, EB Garamond, Fira Sans...) in *More fonts*: MiKTeX downloads the one you pick automatically.
- Rich text editing right on the slide: bold, italic, underline, colors, superscript/subscript, links (clickable in the PDF).
- Bulleted and numbered lists with levels, indentation, line and paragraph spacing.
- The text can shrink automatically to fit its box.
- **Insert > LaTeX code…** turns Beamer code (`itemize`, `enumerate`, blocks, theorems, `columns`, `figure`, booktabs tables) into slide objects.

**Images, shapes and tables**
- Images and **PDFs linked to the original file**: save the figure again and the slide updates by itself; PDFs stay vector in the export. Also EPS, SVG and animated GIFs (with GIPHY search).
- Crop images, clip them to a shape, add shadows.
- Shapes, lines, arrows, polygons, curves, braces and brackets; gradients, transparency, flipping; connectors that follow the shapes they are attached to.
- Tables (including a booktabs style) and ready-made blocks like Beamer's (block, alert, example, theorem, definition…), with automatic "Figure n" / "Table n" captions.
- Grouping, layers, align and distribute, smart guides, ruler and grid, lock, copy position and size, find and replace.

**Presenting and exporting**
- Full-screen presentation with laser pointer, pen, highlighter and eraser.
- Animations (appear, fade, slide, zoom), on click, with or after the previous one. In the PDF each click becomes a page, as in Beamer, or only the complete slide.
- Export all slides or only some of them; hide slides; slide numbers.
- Command line export (no window): `PowerTeX.exe --exportar project.slx output.pdf --png folder`.

**Templates and safety**
- Templates (`.slxt`) with theme, master slide, slide layouts and blocks; the **PowerTeX** template comes with the program.
- Any slide size: 16:9, 4:3, 16:10, A4 or custom, and it can be changed later.
- Automatic saving, **version history** (go back to any earlier version) and recovery after a crash.
- The project file (`.slx`) is plain JSON text: it can be edited by scripts or by an AI assistant, and the open program reloads it right away. See [LLM_INSTRUCTIONS.md](LLM_INSTRUCTIONS.md).
- Interface in English or Portuguese (View > Language (Idioma)).

## Installation

PowerTeX runs on **Windows 10 or 11**.

1. Install **[MiKTeX](https://miktex.org/download)** (the LaTeX that PowerTeX uses). The default installer already
   brings everything PowerTeX needs.
2. Download `PowerTeX-x.y.z-windows.zip` from the **[Releases page](https://github.com/luangmc/PowerTeX/releases/latest)**.
3. Extract it anywhere and open `PowerTeX\PowerTeX.exe` (keep the whole folder together).

The first time you type text, MiKTeX may ask to install a few LaTeX packages: allow it (or turn on "install missing
packages on the fly" in MiKTeX). If something does not work, run `PowerTeX.exe --autoteste result.txt` and look at the
report: it says what is missing.

## Getting started

Open **Help > Tutorial** (or the **Tutorial** button on the start screen). It is a regular project that shows every
feature; edit it freely. Press **F1** for shortcuts and tips.

## Where the program keeps its files

- Your projects: wherever you create them (each project is a folder with the `.slx` file and its figures).
  The tutorial and projects not saved yet go to `Documents\PowerTeX`.
- Cache, recovery copies and pasted screenshots: `%LOCALAPPDATA%\PowerTeX` (the `cache` folder can be deleted at any time).
- Settings: Windows registry, `HKCU\Software\PowerTeX`.

## License

PowerTeX is released under the [MIT License](LICENSE).

Made by Luan Gomes Mattosinhos de Carvalho ([github.com/luangmc](https://github.com/luangmc)).
