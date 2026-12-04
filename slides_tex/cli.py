"""Command line: export a project to PDF (and PNG images of the slides) without opening the window.

    PowerTeX.exe --exportar projeto.slx saida.pdf [--png pasta] [--log arquivo.txt] [--slides 1-3,5] [--animacoes cliques|completo]
    python -m slides_tex --exportar projeto.slx saida.pdf [--png pasta] [--log arquivo.txt] [--slides 1-3,5] [--animacoes cliques|completo]

Used to check a `.slx` edited from outside (for example by Claude Code): produces the real PDF
(the same as the normal export) and, with `--png`, one image per slide (`slide_01.png`...) to look at the result.
The report (LaTeX errors, missing files...) goes to the screen and to the log file
(by default `<saida>.log.txt`). With `--slides 1-3,5` only those slides go into the PDF (the PNGs keep the original slide number).
Slides with animations: by default (`--animacoes cliques`) each click becomes a PDF page and the PNGs of that slide
carry the click number (`slide_03_0.png`, `slide_03_1.png`...: 0 = before the first click); with
`--animacoes completo` only the complete slide goes in (after the last click) and the PNG is `slide_03.png`.
Exit code: 0 = ok; 1 = content error (LaTeX/export); 2 = could not open the project.
The report stays in Portuguese (it is read by Claude Code and by the tests).
"""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication

from . import animacoes, elementos_auto, exportar, fontes_latex, projeto, tabela
from . import texto_rico as T
from .documento import Documento

LIMITE_RENDER_S = 300.0
LARGURA_PNG = 1280


USO = ("uso: --exportar projeto.slx saida.pdf [--png pasta] [--log arquivo.txt] [--slides 1-3,5] "
       "[--animacoes cliques|completo]")


def _argumentos(args: list[str]) -> tuple[Path, Path, Path | None, Path | None, str | None, str]:
    pos: list[str] = []
    png = log = slides = None
    modo = animacoes.PDF_CLIQUES
    i = 0
    while i < len(args):
        if args[i] == "--png" and i + 1 < len(args):
            png = Path(args[i + 1])
            i += 2
        elif args[i] == "--log" and i + 1 < len(args):
            log = Path(args[i + 1])
            i += 2
        elif args[i] == "--slides" and i + 1 < len(args):
            slides = args[i + 1]
            i += 2
        elif args[i] == "--animacoes" and i + 1 < len(args):
            modo = args[i + 1].strip().lower()
            if modo not in animacoes.MODOS_PDF:
                raise ValueError(f"--animacoes deve ser 'cliques' ou 'completo' (veio '{args[i + 1]}')")
            i += 2
        else:
            pos.append(args[i])
            i += 1
    if len(pos) < 2:
        raise ValueError(USO)
    return Path(pos[0]), Path(pos[1]), png, log, slides, modo


def exportar_pdf(entrada: Path, saida: Path, pasta_png: Path | None = None,
                 slides: str | None = None, modo_animacoes: str = animacoes.PDF_CLIQUES) -> tuple[int, list[str]]:
    """Exports `entrada` (.slx) to `saida` (PDF). Returns (exit code, report lines).
    `slides` = only these slides, in a text like "1-3,5" (None = all)."""
    rel: list[str] = []
    try:
        apres = projeto.abrir(entrada)
    except projeto.ErroProjeto as e:
        return 2, [f"ERRO: {e}"]
    try:
        indices = None if not slides else exportar.intervalo_de_slides(slides, len(apres.slides))
    except exportar.ErroExportacao as e:
        return 2, [f"ERRO: --slides: {e}"]
    falta = fontes_latex.faltando(fontes_latex.usadas_em(apres))   # LaTeX catalog fonts: MiKTeX downloads them
    if falta:
        ok, msg = fontes_latex.instalar(falta)
        rel.append(("OK: fontes instaladas pelo MiKTeX: " if ok else "AVISO: não foi possível instalar as fontes: ")
                   + ", ".join(falta) + ("" if ok else f" ({msg.splitlines()[-1] if msg else ''})"))
    suspeitos = projeto.comandos_suspeitos(apres)
    if suspeitos:
        rel.append("AVISO: comandos LaTeX incomuns no projeto: " + ", ".join(sorted(suspeitos)))
    doc = Documento()
    doc.substituir(apres)
    for s in apres.todos_os_slides():
        doc.atualizar_textos(s)
    t0 = time.time()
    while doc.textos.ocupado() and time.time() - t0 < LIMITE_RENDER_S:
        QApplication.processEvents()
        time.sleep(0.02)
    if doc.textos.ocupado():
        rel.append("ERRO: o LaTeX não terminou de renderizar os textos a tempo.")
        return 1, rel
    erros = []
    for i, s in enumerate(apres.todos_os_slides(), start=1):
        if indices is not None and s in apres.slides and (i - 1) not in indices:
            continue
        nome = "Slide mestre" if s is apres.mestre else f"Slide {i}"
        itens = [c for o in s.objetos for c in tabela.itens_de_texto(o)] + elementos_auto.objetos_automaticos(apres, s)
        for o in itens:
            if not T.esta_vazio(o.props["paragrafos"]):
                e = doc.textos.erro(o)
                if e:
                    erros.append(f"{nome}: {e.splitlines()[0]}")
    if erros:
        rel += ["ERRO de LaTeX (corrija o texto e exporte de novo):"] + [f"  - {e}" for e in erros]
        return 1, rel
    try:
        prep = exportar.preparar(apres, indices, modo_animacoes)
        saida.parent.mkdir(parents=True, exist_ok=True)
        exportar.compilar(prep, str(saida))
    except exportar.ErroExportacao as e:
        rel.append(f"ERRO ao gerar o PDF: {e}")
        return 1, rel
    rel += [f"AVISO: {a}" for a in prep.avisos]
    n_slides = len(apres.slides) if indices is None else len(indices)
    extra = f", {len(prep.paginas)} página(s) com os cliques das animações" if len(prep.paginas) != n_slides else ""
    rel.append(f"OK: PDF gerado em {saida} ({n_slides} slide(s){extra})")
    if pasta_png is not None:
        nomes = [f"slide_{n:02d}" + (f"_{e}" if total and modo_animacoes == animacoes.PDF_CLIQUES else "")
                 for n, e, total in prep.paginas]
        rel += _gerar_pngs(saida, pasta_png, nomes)
    return 0, rel


def _gerar_pngs(pdf_caminho: Path, pasta: Path, nomes: list[str] | None = None) -> list[str]:
    """One PNG per PDF page; `nomes` = the name of each page, without ".png" (default: slide_01, slide_02...)."""
    pdf = QPdfDocument()
    pdf.load(str(pdf_caminho))
    pasta.mkdir(parents=True, exist_ok=True)
    saida = []
    for i in range(pdf.pageCount()):
        tam = pdf.pagePointSize(i)
        alt = max(1, round(LARGURA_PNG * tam.height() / tam.width()))
        img = pdf.render(i, QSize(LARGURA_PNG, alt))
        fundo = QImage(img.size(), QImage.Format_RGB32)
        fundo.fill(QColor("white"))
        p = QPainter(fundo)
        p.drawImage(0, 0, img)
        p.end()
        destino = pasta / ((nomes[i] if nomes and i < len(nomes) else f"slide_{i + 1:02d}") + ".png")
        fundo.save(str(destino))
        saida.append(f"PNG: {destino}")
    return saida


def executar(args: list[str]) -> int:
    """Handles `--exportar ...` (args = what comes after --exportar)."""
    try:
        entrada, saida, png, log, slides, modo = _argumentos(args)
    except ValueError as e:
        codigo, rel = 2, [f"ERRO: {e}"]
        log = None
    else:
        codigo, rel = exportar_pdf(entrada, saida, png, slides, modo)
        log = log or saida.with_name(saida.name + ".log.txt")
    texto = "\n".join(rel) + f"\nCódigo de saída: {codigo}\n"
    print(texto)
    if log is not None:
        try:
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(texto, encoding="utf-8")
        except OSError:
            pass
    return codigo
