"""Built-in self-test: checks that the program (and the machine's LaTeX) work.

Usage:  PowerTeX.exe --autoteste [output_file.txt]
        python -m slides_tex --autoteste
Useful to validate the generated executable and the MiKTeX installation. Writes the
result to the file (default: autoteste.txt in the data folder) and returns 0 if
everything is fine. The report stays in Portuguese.
"""

from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtPdf import QPdfDocument
from PySide6.QtWidgets import QApplication

from . import __version__
from .config import pasta_dados
from . import modelos
from .janela_principal import JanelaPrincipal
from .modelo import Objeto


def executar(saida: str | None = None) -> int:
    linhas: list[str] = [f"PowerTeX {__version__} — autoteste"]
    ok = True

    def conferir(nome: str, condicao: bool, detalhe: str = "") -> None:
        nonlocal ok
        ok = ok and condicao
        linhas.append(f"[{'ok' if condicao else 'FALHA'}] {nome}" + (f"  ({detalhe})" if detalhe else ""))

    for prog in ("xelatex", "dvisvgm"):
        conferir(f"{prog} encontrado no PATH", shutil.which(prog) is not None, shutil.which(prog) or "instale o MiKTeX")

    prontos = [c for n, c in modelos.listar() if n.startswith("Modelo: ")]
    try:
        lidos = [modelos.ler(c) for c in prontos]
    except modelos.ErroModelo as e:
        lidos, linhas_erro = [], str(e)
    else:
        linhas_erro = ""
    conferir("os modelos que vêm com o programa (ex.: PowerTeX) abrem", bool(prontos) and len(lidos) == len(prontos),
             f"{len(lidos)} modelo(s)" + (f"; {linhas_erro}" if linhas_erro else ""))

    from PySide6.QtGui import QImageReader, QMovie
    formatos = {bytes(f).decode() for f in QImageReader.supportedImageFormats()}
    conferir("lê GIF e WebP (inclusive animados)", {"gif", "webp"} <= formatos and b"gif" in QMovie.supportedFormats(),
             ", ".join(sorted(formatos & {"gif", "webp"})))
    try:
        from PySide6.QtNetwork import QNetworkAccessManager, QSslSocket
        QNetworkAccessManager()
        rede, https = True, bool(QSslSocket.supportsSsl())
    except Exception:          # (the packager may have left out the network module)
        rede, https = False, False
    conferir("módulo de internet (busca de GIFs no GIPHY)", rede)
    conferir("conexão segura (https) para o GIPHY", https)
    from .traducoes_en import EN
    conferir("tradução para o inglês incluída", len(EN) > 100, f"{len(EN)} textos")

    j = JanelaPrincipal()
    j.show()
    app = QApplication.instance()
    app.processEvents()
    doc = j.doc
    caixa = Objeto.novo("texto", 100, 100, 500, tema=doc.apres.tema)
    caixa.props["paragrafos"] = [{"alin": None, "runs": [{"t": "Autoteste: "}, {"t": "$E=mc^2$"}]}]
    forma = Objeto.novo("elipse", 100, 250, 300, 160, tema=doc.apres.tema)
    doc.slide_atual.objetos += [caixa, forma]
    doc.slide_mudou.emit(doc.slide_atual)

    t0 = time.time()
    while time.time() - t0 < 120:
        doc.atualizar_textos(doc.slide_atual)
        app.processEvents()
        if not doc.textos.ocupado():
            break
        time.sleep(0.05)
    erro = doc.textos.erro(caixa)
    conferir("o LaTeX renderiza texto e equação", doc.textos.melhor(caixa) is not None and erro is None,
             f"{time.time() - t0:.1f} s" + (f"; erro: {erro}" if erro else ""))

    pdf_saida = Path(tempfile.mkdtemp(prefix="slides_tex_autoteste_")) / "teste.pdf"
    try:
        j.exportar_pdf_para(str(pdf_saida))
        pdf = QPdfDocument()
        pdf.load(str(pdf_saida))
        tam = pdf.pagePointSize(0)
        conferir("exporta um PDF de 1 página 960×540", pdf.pageCount() == 1 and abs(tam.width() - 960) < 1
                 and abs(tam.height() - 540) < 1, f"{pdf.pageCount()} pág., {tam.width():.0f}×{tam.height():.0f}")
        r = pdf.render(0, QSize(960, 540))
        img = QImage(r.size(), QImage.Format_RGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        p.drawImage(0, 0, r)
        p.end()
        c = img.pixelColor(250, 330)            # center of the ellipse
        conferir("o PDF desenha a forma (elipse azul-clara)", abs(c.red() - 207) < 15 and abs(c.blue() - 255) < 15,
                 c.name())
        conferir("o PDF tem o texto selecionável", "Autoteste" in pdf.getAllText(0).text())
    except Exception as e:  # noqa: BLE001 — we want the full report, whatever the error
        conferir("exportar PDF", False, str(e)[:300])

    j.cena.terminar_edicao()
    linhas.append("RESULTADO: " + ("TUDO OK" if ok else "HÁ PROBLEMAS"))
    destino = Path(saida) if saida else pasta_dados() / "autoteste.txt"
    try:
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_text("\n".join(linhas) + "\n", encoding="utf-8")
    except OSError:
        pass
    import sys
    if sys.stdout is not None:
        print("\n".join(linhas))
    return 0 if ok else 1
