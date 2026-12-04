"""Export the presentation to PDF, using real LaTeX.

Each slide becomes a page of the presentation's width x height (in bp). The
objects are placed at absolute coordinates with TikZ:
- text: the SAME LaTeX code used in the editor (so the PDF is identical to the screen)
  and real text in the PDF (selectable and searchable);
- images and PDFs: included with `\\includegraphics` — PDFs go in as **vectors**;
- rectangles: TikZ nodes.

Animations: in "cliques" mode (default) an animated slide becomes one page per click, each with what is
visible at that point (like Beamer overlays); with "completo", only the final page (after the last click).

XeLaTeX runs without shell-escape. The step that uses Qt (converting SVG
etc.) is `preparar`, in the interface thread; `compilar` only runs programs and can
go to a background thread.
"""

from __future__ import annotations

import shutil
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRectF
from PySide6.QtGui import QImage, QPageSize, QPainter, QPdfWriter
from PySide6.QtSvg import QSvgRenderer

from . import geometria as G
from .config import pasta_dados
from . import animacoes, elementos_auto, servico_imagens, servico_texto, tabela
from . import texto_rico as T
from .latex_render import LatexError, _extrair_erro, _run
from .modelo import (MARGEM_TEXTO_FORMA, Apresentacao, Objeto, degrade_de, espessura_do_contorno, largura_do_texto, opacidade_de,
                     mascara_de, retangulo_completo, sombra_de,
                     valin_de)
from .idioma import tr

PASTA_TRABALHO = pasta_dados() / "exportacao"        # temporary files of the last export

PREAMBULO = r"""\documentclass{article}
\usepackage{fontspec}
\usepackage{amsmath,amssymb}
\usepackage{unicode-math}
\usepackage{xcolor}
\usepackage[normalem]{ulem}
\usepackage{graphicx}
\usepackage{tikz}
\usepackage[hidelinks,unicode]{hyperref}
\newcommand{\pxlink}[2]{\href{#1}{#2}}
\pagestyle{empty}
\setlength{\parindent}{0pt}
\hoffset=-1in \voffset=-1in
\begin{document}
"""


class ErroExportacao(Exception):
    """Failure generating the PDF (the message can be shown to the user)."""


@dataclass
class Preparo:
    pasta: Path
    tex: str
    avisos: list[str] = field(default_factory=list)
    paginas: list[tuple[int, int, int]] = field(default_factory=list)   # (slide no., step, no. of clicks) of each page


def _num(x: float) -> str:
    return f"{x:.3f}".rstrip("0").rstrip(".") or "0"


def _cor(c: str) -> str:
    """Color "#rrggbb" in TikZ color syntax."""
    h = c.lstrip("#")[:6].ljust(6, "0")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return "{rgb,255:red,%d;green,%d;blue,%d}" % (r, g, b)


class _Gerador:
    def __init__(self, apres: Apresentacao, pasta: Path, indices: list[int] | None = None,
                 modo_animacoes: str = animacoes.PDF_CLIQUES) -> None:
        self.apres, self.pasta = apres, pasta
        self.modo_animacoes = modo_animacoes
        self.paginas: list[tuple[int, int, int]] = []
        self.indices = None if indices is None else set(indices)      # slides to export (0, 1, 2...); None = all
        self.avisos: list[str] = []
        self._imagens: dict[str, str] = {}     # original path -> name in the working directory
        self._falhas: set[str] = set()         # images that exist but could not be used (already warned)

    # ------------------------------------------------------------- imagens
    def _arquivo_de_trabalho(self, origem: str) -> str | None:
        """Copies/converts the image to a safe name (no spaces or symbols)."""
        if origem in self._imagens:
            return self._imagens[origem]
        tipo = servico_imagens.tipo_do_arquivo(origem)
        n = len(self._imagens) + 1
        ext = Path(origem).suffix.lower()
        try:
            if tipo == "svg":                  # SVG -> vector PDF through Qt
                nome = f"img{n}.pdf"
                self._svg_para_pdf(origem, self.pasta / nome)
            elif tipo == "eps":                # EPS -> vector PDF (conversion cached by the image service)
                pdf = servico_imagens.instancia().pdf_de_eps(origem)
                if pdf is None:
                    raise OSError(servico_imagens.instancia().erro_eps(origem) or tr("não foi possível converter o EPS"))
                nome = f"img{n}.pdf"
                shutil.copyfile(pdf, self.pasta / nome)
            elif ext in (".png", ".jpg", ".jpeg", ".pdf"):
                nome = f"img{n}{'.jpg' if ext == '.jpeg' else ext}"
                shutil.copyfile(origem, self.pasta / nome)
            else:                              # gif, bmp, webp, tiff -> PNG
                nome = f"img{n}.png"
                img = QImage(origem)
                if img.isNull() or not img.save(str(self.pasta / nome), "PNG"):
                    raise OSError(tr("formato não pôde ser convertido"))
        except OSError as e:
            self.avisos.append(tr("Não foi possível usar a imagem {origem}: {e}", origem=origem, e=e))
            self._falhas.add(origem)
            return None
        self._imagens[origem] = nome
        return nome

    @staticmethod
    def _svg_para_pdf(origem: str, destino: Path) -> None:
        r = QSvgRenderer(origem)
        tam = servico_imagens.tamanho_svg(r)
        w = QPdfWriter(str(destino))
        w.setResolution(72)                    # 1 unidade = 1 pt
        w.setPageSize(QPageSize(tam, QPageSize.Point))
        w.setPageMargins(QMarginsF(0, 0, 0, 0))
        p = QPainter(w)
        r.render(p, QRectF(0, 0, tam.width(), tam.height()))
        p.end()

    # -------------------------------------------------------------- objetos
    def _no(self, o: Objeto, opcoes: str, conteudo: str) -> str:
        cx = o.x + o.w / 2
        cy = self.apres.altura - (o.y + o.h / 2)     # TikZ has the y axis pointing up
        rot = f",rotate={_num(-o.rotacao)}" if abs(o.rotacao) > 0.001 else ""
        return (f"\\node[anchor=center,inner sep=0pt,outer sep=0pt{rot}{opcoes}] "
                f"at ({_num(cx)}bp,{_num(cy)}bp) {{{conteudo}}};\n")

    # TikZ coordinates (y axis up) of a local point (x, y down) of the object
    def _ponto(self, o: Objeto, px: float, py: float) -> str:
        return f"({_num(o.x + px)}bp,{_num(self.apres.altura - (o.y + py))}bp)"

    def _trajeto(self, o: Objeto, traco: list) -> str:
        """TikZ path of a stroke of commands M/L/C (geometria) in local coordinates."""
        t = ""
        for cmd in traco:
            if cmd[0] == "M":
                t += self._ponto(o, *cmd[1])
            elif cmd[0] == "L":
                t += " -- " + self._ponto(o, *cmd[1])
            else:
                t += (f" .. controls {self._ponto(o, *cmd[1])} and {self._ponto(o, *cmd[2])}"
                      f" .. {self._ponto(o, *cmd[3])}")
        return t

    def _espelho(self, o: Objeto, corpo: str) -> str:
        """Mirrors `corpo` inside the object box (flags `espelhar_h`/`espelhar_v`), before the rotation."""
        sx = -1 if o.props.get("espelhar_h") else 1
        sy = -1 if o.props.get("espelhar_v") else 1
        if sx == 1 and sy == 1:
            return corpo
        cx = o.x + o.w / 2
        cy = self.apres.altura - (o.y + o.h / 2)
        return (f"\\begin{{scope}}[cm={{{sx},0,0,{sy},({_num((1 - sx) * cx)}bp,{_num((1 - sy) * cy)}bp)}}]\n"
                f"{corpo}\\end{{scope}}\n")

    def _escopo(self, o: Objeto, corpo: str) -> str:
        """Wraps the drawing in a scope rotated around the center of the object."""
        if abs(o.rotacao) <= 0.001:
            return corpo
        centro = self._ponto(o, o.w / 2, o.h / 2)
        return (f"\\begin{{scope}}[rotate around={{{_num(-o.rotacao)}:{centro}}}]\n"
                f"{corpo}\\end{{scope}}\n")

    @staticmethod
    def _estilo(pr: dict) -> str:
        """TikZ options for fill, outline and dash style."""
        esp = espessura_do_contorno(pr)
        fill = f"fill={_cor(pr['preenchimento'])}" if pr.get("preenchimento") else "fill=none"
        if esp <= 0:
            return f"{fill},draw=none"
        borda = f"draw={_cor(pr.get('contorno', '#000000'))},line width={_num(esp)}bp,line join=miter"
        padrao = G.padrao_tracejado(pr.get("tracejado", "continuo"), esp)
        if padrao:
            borda += f",dash pattern=on {_num(padrao[0])}bp off {_num(padrao[1])}bp"
        return f"{fill},{borda}"

    def _geometria_forma(self, o: Objeto) -> tuple[list[tuple[str, str]], bool]:
        """([(extra options, TikZ path)], open?) of a shape, in slide coordinates (before the rotation)."""
        pr = o.props
        forma = pr.get("forma", "retangulo")
        tracos = G.tracos_da_forma_aberta(forma, o.w, o.h, espessura_do_contorno(pr))
        if tracos is not None:
            return [("", self._trajeto(o, traco)) for traco in tracos], True
        curva = G.trajeto_da_forma_curva(forma, o.w, o.h)
        poligono = G.poligono_da_forma(forma, o.w, o.h)
        if curva is not None:
            return [("", f"{self._trajeto(o, curva)} -- cycle")], False
        if poligono:
            return [("", " -- ".join(self._ponto(o, x, y) for x, y in poligono) + " -- cycle")], False
        if forma == "elipse":
            return [("", f"{self._ponto(o, o.w / 2, o.h / 2)} ellipse ({_num(o.w / 2)}bp and {_num(o.h / 2)}bp)")], False
        raio = min(float(pr.get("raio", 18)), o.w / 2, o.h / 2) if forma == "retarredondado" else 0
        cantos = f",rounded corners={_num(raio)}bp" if raio > 0 else ""
        return [(cantos, f"{self._ponto(o, 0, o.h)} rectangle {self._ponto(o, o.w, 0)}")], False

    def _rotacao_canvas(self, o: Objeto, corpo: str) -> str:
        """Like `_escopo`, but rotating the PDF canvas: a shading (gradient) then turns with the shape, as on screen."""
        if abs(o.rotacao) <= 0.001:
            return corpo
        centro = self._ponto(o, o.w / 2, o.h / 2)
        return (f"\\begin{{scope}}[transform canvas={{rotate around={{{_num(-o.rotacao)}:{centro}}}}}]\n"
                f"{corpo}\\end{{scope}}\n")

    def _sombra(self, o: Objeto, geo: list[tuple[str, str]] | None, aberta: bool = False) -> str:
        """Shadow (same outline, shadow color, moved to the bottom right of the page)."""
        s = sombra_de(o)
        if s is None:
            return ""
        cor = _cor(s["cor"])
        if geo is None:                                   # image: its frame (or the outline of its shape)
            mascara = mascara_de(o)
            if mascara is not None:
                desenho = "".join(f"\\fill[fill={cor}{extra}] {g};\n" for extra, g in self._geometria_forma(mascara)[0])
            else:
                desenho = f"\\fill[fill={cor}] {self._ponto(o, 0, o.h)} rectangle {self._ponto(o, o.w, 0)};\n"
        else:
            pr = o.props
            esp = espessura_do_contorno(pr)
            cheia = bool(pr.get("preenchimento")) and not aberta
            estilo = (f"fill={cor}" if cheia else "fill=none") + (
                f",draw={cor},line width={_num(esp)}bp,line join=miter" if esp > 0 else ",draw=none")
            desenho = "".join(f"\\path[{estilo}{extra}] {g};\n" for extra, g in geo)
        d = s["dist"]
        return (f"\\begin{{scope}}[shift={{({_num(d)}bp,{_num(-d)}bp)}},opacity={_num(s['opacidade'])}]\n"
                f"{self._escopo(o, self._espelho(o, desenho))}\\end{{scope}}\n")

    def _forma(self, o: Objeto, numero_slide: int) -> str:
        pr = o.props
        geo, aberta = self._geometria_forma(o)
        estilo = self._estilo({**pr, "preenchimento": ""} if aberta else pr)
        dg = degrade_de(o)
        if dg is not None and not aberta:                 # gradient: from the fill color to color 2
            c1, c2, direcao = dg
            cores = (f"left color={_cor(c1)},right color={_cor(c2)}" if direcao == "h"
                     else f"top color={_cor(c1)},bottom color={_cor(c2)}")
            estilo = estilo.replace(f"fill={_cor(c1)}", cores)
        desenho = "".join(f"\\path[{estilo}{extra}] {g};\n" for extra, g in geo)
        desenho = self._espelho(o, desenho)          # the shape is mirrored, its text is not
        if dg is not None and not aberta:
            saida = self._sombra(o, geo, aberta) + self._rotacao_canvas(o, desenho)
            texto = ""
        else:
            saida = self._sombra(o, geo, aberta)
            texto = desenho
        if not T.esta_vazio(pr["paragrafos"]):
            # text centered in the shape, with the same width/margins as the editor (and rotates along)
            largura = largura_do_texto(o)
            corpo = T.latex_corpo(pr, largura, servico_texto.instancia().escala(o))
            texto += self._no_do_texto(o, largura, corpo, MARGEM_TEXTO_FORMA)
        return saida + (self._escopo(o, texto) if texto else "")

    def _no_do_texto(self, o: Objeto, largura: float, corpo: str, margem_v: float) -> str:
        """TikZ node with the text of a box/shape, at the requested vertical alignment (top, middle or bottom).
        `transform shape`: without it TikZ rotates the node position but leaves the text straight."""
        v = valin_de(o)
        ancora = {"t": "north", "m": "center", "b": "south"}[v]
        y = {"t": margem_v, "m": o.h / 2, "b": o.h - margem_v}[v]
        return (f"\\node[anchor={ancora},inner sep=0pt,outer sep=0pt,transform shape] at "
                f"{self._ponto(o, o.w / 2, y)} "
                f"{{\\begin{{minipage}}[t]{{{largura:.2f}bp}}\n{corpo}\n\\end{{minipage}}}};\n")

    def _tabela(self, o: Objeto, numero_slide: int) -> str:
        pr = o.props
        hs = servico_texto.alturas_da_tabela(o)
        P = lambda x, y: self._ponto(o, x, y)      # noqa: E731
        d = ""
        for cor, (x, y, w, h) in tabela.faixas(o, hs):
            d += f"\\fill[fill={_cor(cor)}] {P(x, y)} rectangle {P(x + w, y + h)};\n"
        for r in range(tabela.n_linhas(o)):
            for c in range(tabela.n_colunas(o)):
                if tabela.coberta(o, r, c):
                    continue
                cel = tabela.celula_obj(o, r, c)
                if T.esta_vazio(cel.props["paragrafos"]):
                    continue
                x, y, _w, h_cel = tabela.retangulo(o, hs, r, c)
                corpo = T.latex_corpo(cel.props, cel.w)
                m = tabela.margem(o)
                v = valin_de(cel)
                ancora, yy = {"t": ("north west", y + m), "m": ("west", y + h_cel / 2), "b": ("south west", y + h_cel - m)}[v]
                d += (f"\\node[anchor={ancora},inner sep=0pt,outer sep=0pt,transform shape] at "
                      f"{P(x + m, yy)} "
                      f"{{\\begin{{minipage}}[t]{{{cel.w:.2f}bp}}\n{corpo}\n\\end{{minipage}}}};\n")
        esp = espessura_do_contorno(pr)
        if esp > 0:
            estilo = f"draw={_cor(pr.get('contorno', '#444444'))},line width={_num(esp)}bp,line join=miter"
            for x1, y1, x2, y2 in tabela.grade(o, hs):
                d += f"\\draw[{estilo}] {P(x1, y1)} -- {P(x2, y2)};\n"
        return self._escopo(o, d)

    def _caminho(self, o: Objeto, numero_slide: int) -> str:
        pr = o.props
        pts = G.pontos_locais(pr["pontos"], o.w, o.h)
        if len(pts) < 2:
            return ""
        esp = espessura_do_contorno(pr)
        fechado, curva = bool(pr.get("fechado")), bool(pr.get("curva"))
        P = lambda q: self._ponto(o, q[0], q[1])      # noqa: E731

        def trajeto(ps: list, fecha: bool) -> str:
            if curva:
                segs = G.segmentos_bezier(ps, fecha)
                t = P(segs[0][0])
                for k, (_, c1, c2, p1) in enumerate(segs):
                    destino = "cycle" if fecha and k == len(segs) - 1 else P(p1)
                    t += f" .. controls {P(c1)} and {P(c2)} .. {destino}"
                return t
            return " -- ".join(P(q) for q in ps) + (" -- cycle" if fecha else "")

        if fechado:
            return self._escopo(o, f"\\path[{self._estilo(pr)}] {trajeto(pts, True)};\n")
        if esp <= 0:
            return ""
        ini, fim = pr.get("seta_ini", "nenhuma"), pr.get("seta_fim", "nenhuma")
        novos, d_ini, d_fim = G.caminho_com_recuo(pts, False, curva, ini, fim, esp)
        cor = _cor(pr.get("contorno", "#000000"))
        corpo = f"\\path[{self._estilo({**pr, 'preenchimento': ''})}] {trajeto(novos, False)};\n"
        for ponta, extremo, d in ((ini, pts[0], d_ini), (fim, pts[-1], d_fim)):
            desc = G.desenho_da_ponta(ponta, extremo, d, esp)
            if desc is None:
                continue
            if desc[0] == "preenchido":
                corpo += f"\\fill[fill={cor}] " + " -- ".join(P(q) for q in desc[1]) + " -- cycle;\n"
            elif desc[0] == "circulo":
                corpo += f"\\fill[fill={cor}] {P(desc[1])} circle ({_num(desc[2])}bp);\n"
            else:
                corpo += (f"\\draw[draw={cor},line width={_num(esp)}bp,line join=miter] "
                          + " -- ".join(P(q) for q in desc[1]) + ";\n")
        return self._escopo(o, corpo)

    def _texto(self, o: Objeto, numero_slide: int) -> str:
        if T.esta_vazio(o.props["paragrafos"]):
            return ""
        corpo = T.latex_corpo(o.props, o.w, servico_texto.instancia().escala(o))
        return self._escopo(o, self._no_do_texto(o, o.w, corpo, 0.0))

    def _imagem(self, o: Objeto, numero_slide: int) -> str:
        return self._sombra(o, None) + self._imagem_sem_sombra(o, numero_slide)

    def _imagem_sem_sombra(self, o: Objeto, numero_slide: int) -> str:
        origem = o.props.get("arquivo", "")
        tipo = servico_imagens.tipo_do_arquivo(origem) if origem else None
        nome = self._arquivo_de_trabalho(origem) if tipo and servico_imagens.instancia().existe(origem) else None
        if nome is None:
            if origem in self._falhas:
                pass
            elif origem and tipo is not None:
                self.avisos.append(tr("Slide {numero_slide}: arquivo não encontrado: {origem}", numero_slide=numero_slide, origem=origem))
            elif origem:
                self.avisos.append(tr("Slide {numero_slide}: formato não suportado: {origem}", numero_slide=numero_slide, origem=origem))
            else:
                self.avisos.append(tr("Slide {numero_slide}: imagem sem arquivo.", numero_slide=numero_slide))
            msg = tr("Arquivo não encontrado") if origem else tr("Imagem sem arquivo")
            return self._no(o, f",rectangle,minimum width={_num(o.w)}bp,minimum height={_num(o.h)}bp,"
                               "draw=red,dashed,fill=gray!15,text=red,align=center,text width=%sbp" % _num(o.w * 0.9),
                            msg)
        pagina = f",page={int(o.props.get('pagina', 1))}" if nome.endswith(".pdf") else ""
        x, y, fw, fh = retangulo_completo(o)
        eh, ev = bool(o.props.get("espelhar_h")), bool(o.props.get("espelhar_v"))

        def grafico(w: float, h: float) -> str:
            g = f"\\includegraphics[width={_num(w)}bp,height={_num(h)}bp{pagina}]{{{nome}}}"
            return f"\\scalebox{{{-1 if eh else 1}}}[{-1 if ev else 1}]{{{g}}}" if eh or ev else g
        mascara = mascara_de(o)
        if (x, y, fw, fh) != (0.0, 0.0, o.w, o.h) or mascara is not None:
            # with crop: the whole image, clipped by the frame; with a shape: clipped by its outline
            if eh:                                              # mirrored: the image also goes to the other side
                x = o.w - x - fw
            if ev:
                y = o.h - y - fh
            figura = (f"\\node[anchor=north west,inner sep=0pt,outer sep=0pt,transform shape] at {self._ponto(o, x, y)} "
                      f"{{{grafico(fw, fh)}}};\n")
            if mascara is not None:
                extra, g = self._geometria_forma(mascara)[0][0]
                corte = f"\\clip[{extra.lstrip(',')}] {g};\n" if extra else f"\\clip {g};\n"
            else:
                corte = f"\\clip {self._ponto(o, 0, 0)} rectangle {self._ponto(o, o.w, o.h)};\n"
            return self._escopo(o, f"\\begin{{scope}}\n{corte}{figura}\\end{{scope}}\n")
        return self._no(o, "", grafico(o.w, o.h))

    # --------------------------------------------------------------- slides
    def _codigo(self, o: Objeto, i: int) -> str:
        codigo = self._codigo_objeto(o, i)
        op = opacidade_de(o)
        if codigo and op < 1.0:       # transparency: the same as QPainter.setOpacity (each stroke/fill/text/image)
            codigo = f"\\begin{{scope}}[opacity={_num(op)}]\n{codigo}\\end{{scope}}\n"
        return codigo

    def _codigo_objeto(self, o: Objeto, i: int) -> str:
        if o.tipo == "forma":
            return self._forma(o, i)
        if o.tipo == "caminho":
            return self._caminho(o, i)
        if o.tipo == "texto":
            return self._texto(o, i)
        if o.tipo == "imagem":
            return self._imagem(o, i)
        if o.tipo == "tabela":
            return self._tabela(o, i)
        return ""

    def gerar(self) -> str:
        a = self.apres
        partes = [PREAMBULO]
        for i, slide in enumerate(a.slides, start=1):
            if self.indices is not None and (i - 1) not in self.indices:
                continue
            # background (of the slide or the theme) and, behind the slide objects, the master elements.
            # Each item carries the id of whoever decides whether it shows (None = always; caption = its object).
            itens: list[tuple[str | None, str]] = [
                (None, f"\\fill[fill={_cor(a.fundo_de(slide))}] (0,0) rectangle "
                       f"({_num(a.largura)},{_num(a.altura)});\n")]
            atras = a.mestre_de(slide)
            itens += [(None, self._codigo(o, i)) for o in (atras.objetos if atras is not None else [])]
            itens += [(o.id, self._codigo(o, i)) for o in slide.objetos]
            for o in elementos_auto.objetos_automaticos(a, slide):          # slide number, captions...
                itens.append((animacoes.dono_de(o.id), self._texto(o, i)))
            n = animacoes.numero_de_cliques(slide)
            etapas = range(n + 1) if self.modo_animacoes == animacoes.PDF_CLIQUES else [n]
            for etapa in etapas:
                estado = animacoes.visiveis_na_etapa(slide, etapa)
                objs = [cod for dono, cod in itens if dono is None or animacoes.visivel(estado, dono)]
                self.paginas.append((i, etapa, n))
                rotulo = f"slide {i}" + (f", clique {etapa} de {n}" if n else "")
                partes.append(
                    f"% ---- {rotulo}\n"
                    f"\\shipout\\vbox{{\\special{{papersize={_num(a.largura)}bp,{_num(a.altura)}bp}}"
                    f"\\hbox{{\\begin{{tikzpicture}}[x=1bp,y=1bp]\n"
                    f"\\useasboundingbox (0,0) rectangle ({_num(a.largura)},{_num(a.altura)});\n"
                    + "".join(objs) +
                    "\\end{tikzpicture}}}\n")
        partes.append("\\end{document}\n")
        return "".join(partes)


def intervalo_de_slides(texto: str, total: int) -> list[int]:
    """Slides chosen in a text like "1-3, 5, 8-" (from 1 to `total`; "-4" = from the beginning to 4; empty or "todos" = all).
    Returns the indices (0, 1, 2...) in order and without repeats. Raises ErroExportacao if the text makes no sense."""
    texto = (texto or "").strip().lower()
    if texto in ("", "todos", "todo", "tudo"):
        return list(range(total))
    escolhidos: set[int] = set()
    for parte in texto.replace(";", ",").split(","):
        parte = parte.strip()
        if not parte:
            continue
        try:
            if "-" in parte:
                a, b = (x.strip() for x in parte.split("-", 1))
                ini, fim = (int(a) if a else 1), (int(b) if b else total)
            else:
                ini = fim = int(parte)
        except ValueError:
            raise ErroExportacao(tr("Não entendi “{parte}”. Use números e intervalos, como 1-3, 5, 8-.", parte=parte)) from None
        if ini > fim:
            raise ErroExportacao(tr("O intervalo “{parte}” está ao contrário (use {fim}-{ini}).", parte=parte, fim=fim, ini=ini))
        if ini < 1 or fim > total:
            raise ErroExportacao(tr("O slide {v1} não existe: a apresentação tem {total} slide(s).", v1=ini if ini < 1 else fim, total=total))
        escolhidos.update(range(ini - 1, fim))
    if not escolhidos:
        raise ErroExportacao(tr("Nenhum slide escolhido."))
    return sorted(escolhidos)


def resumo_de_slides(indices: list[int]) -> str:
    """[0, 1, 2, 4] -> "1-3, 5" (to show to the user and for the file name)."""
    partes, i, ordem = [], 0, sorted(indices)
    while i < len(ordem):
        j = i
        while j + 1 < len(ordem) and ordem[j + 1] == ordem[j] + 1:
            j += 1
        partes.append(str(ordem[i] + 1) if i == j else f"{ordem[i] + 1}-{ordem[j] + 1}")
        i = j + 1
    return ", ".join(partes)


def preparar(apres: Apresentacao, indices: list[int] | None = None,
             animacoes_pdf: str = animacoes.PDF_CLIQUES) -> Preparo:
    """Generates the .tex and copies/converts the images into the working folder (interface thread).
    `indices` = only these slides (0, 1, 2...), in presentation order; None = all.
    `animacoes_pdf`: "cliques" = one page per click on animated slides; "completo" = only the complete slide."""
    if indices is None:                    # the whole presentation: without the hidden slides
        indices = indices_visiveis(apres)
    shutil.rmtree(PASTA_TRABALHO, ignore_errors=True)
    PASTA_TRABALHO.mkdir(parents=True, exist_ok=True)
    g = _Gerador(apres, PASTA_TRABALHO, indices, animacoes_pdf)
    tex = g.gerar()
    (PASTA_TRABALHO / "slides.tex").write_text(tex, encoding="utf-8")
    return Preparo(PASTA_TRABALHO, tex, g.avisos, g.paginas)


def indices_visiveis(apres: Apresentacao) -> list[int]:
    """Indices of the slides that are not hidden (all of them if every slide is hidden)."""
    vis = [k for k, s in enumerate(apres.slides) if not s.oculto]
    return vis or list(range(len(apres.slides)))


def tem_animacoes(apres: Apresentacao, indices: list[int] | None = None) -> bool:
    """Does any of the chosen slides (None = all but the hidden ones) have animations?"""
    if indices is None:
        indices = indices_visiveis(apres)
    return any(animacoes.tem_animacoes(s) for k, s in enumerate(apres.slides) if indices is None or k in indices)


def compilar(preparo: Preparo, destino: str | Path) -> None:
    """Runs XeLaTeX and copies the PDF to `destino`. Safe for a background thread."""
    try:
        r = _run(["xelatex", "-no-shell-escape", "-interaction=nonstopmode", "-halt-on-error",
                  "slides.tex"], preparo.pasta)
    except LatexError as e:
        raise ErroExportacao(str(e)) from e
    pdf = preparo.pasta / "slides.pdf"
    if r.returncode != 0 or not pdf.exists():
        raise ErroExportacao(tr("O LaTeX encontrou um erro ao gerar o PDF:\n\n{erro}\n\n(arquivos de depuração em {pasta})",
                                erro=_extrair_erro(r.stdout), pasta=preparo.pasta))
    try:
        shutil.copyfile(pdf, destino)
    except OSError as e:
        raise ErroExportacao(tr("Não foi possível gravar o PDF em\n{destino}\n\n{e}\n\n"
                                "Se ele estiver aberto em outro programa, feche-o e tente de novo.", destino=destino, e=e)) from e
