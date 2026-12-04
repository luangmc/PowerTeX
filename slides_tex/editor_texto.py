"""Text editor directly on the slide (double click on a text box).

While editing, the text is shown by Qt itself (with bold, colors, etc.);
equations show as raw code (`$x^2$`). When finished, the content is
converted back to the paragraph model (texto_rico.py) and LaTeX
renders the final version.
"""

from __future__ import annotations

import copy

from PySide6.QtCore import QEvent, QPointF, QRectF, Qt, QUrl, Signal
from PySide6.QtGui import (QColor, QDesktopServices, QFont, QPainter, QPen, QPolygonF, QTextBlockFormat, QTextCharFormat, QTextCursor,
                           QTextFormat, QTextListFormat)
from PySide6.QtWidgets import QGraphicsItem, QGraphicsTextItem

from . import texto_rico as T
from .modelo import (K_MIN, MARGEM_TEXTO_FORMA, Objeto, deslocamento_valin, largura_do_texto, valin_de,
                     y_do_texto)

# Qt only keeps whole font sizes in pixels; the exact value (e.g. 10.5) goes here
_PROP_TAMANHO = int(QTextFormat.UserProperty) + 1
# paragraph indentation (pt) kept in the block format: the model's value, not what Qt shows
_PROP_RECUO = {"recuo": int(QTextFormat.UserProperty) + 2, "suspenso": int(QTextFormat.UserProperty) + 3,
               "primeira": int(QTextFormat.UserProperty) + 4}


def aplicar_recuos_ao_bloco(bf: QTextBlockFormat, par: dict, tam: float, tipo: str | None, nivel: int,
                            escala: float = 1.0) -> None:
    """Puts the paragraph indentation (`recuo`, `suspenso`, `primeira`) in the block format, as Qt shows it.
    The list bullet is not Qt's: `pintar_marcadores` draws it at `recuo − suspenso`."""
    for k, prop in _PROP_RECUO.items():
        if par.get(k) is not None:
            bf.setProperty(prop, float(par[k]))
        else:
            bf.setProperty(prop, None)
    if par.get("recuo") is not None:
        automatico = tam * T.RECUO_LISTA * (nivel + 1) if tipo else 0.0
        bf.setLeftMargin(float(par["recuo"]) * escala - automatico)       # (Qt adds the list margin to this)
    if par.get("primeira") is not None and not tipo:
        bf.setTextIndent(float(par["primeira"]) * escala)

_ALIN_QT = {"e": Qt.AlignLeft, "c": Qt.AlignHCenter, "d": Qt.AlignRight, "j": Qt.AlignJustify}
_QT_ALIN = {int(v.value): k for k, v in _ALIN_QT.items()}


# list style per kind and level: • ◦ ▪  /  1. a. i.
_ESTILO_LISTA = {"marcador": (QTextListFormat.ListDisc, QTextListFormat.ListCircle, QTextListFormat.ListSquare),
                 "numero": (QTextListFormat.ListDecimal, QTextListFormat.ListLowerAlpha, QTextListFormat.ListLowerRoman)}
_ESTILOS_NUMERO = {QTextListFormat.ListDecimal, QTextListFormat.ListLowerAlpha, QTextListFormat.ListLowerRoman}
# Qt handles the list structure (Enter, Tab, indentation), but does NOT draw the bullet ("undefined" style):
# `pintar_marcadores` draws it, like LaTeX (color, triangle, position). The kind is kept in a list property.
_PROP_TIPO_LISTA = int(QTextFormat.UserProperty) + 6
_PROP_LINHA = int(QTextFormat.UserProperty) + 5          # line spacing (multiplier) of the paragraph


def _lista_de_bloco(bloco) -> str | None:
    """"marcador" (bullet), "numero" (numbered) or None (plain paragraph)."""
    tl = bloco.textList()
    if tl is None:
        return None
    tipo = tl.format().property(_PROP_TIPO_LISTA)
    if tipo in T.LISTAS:
        return tipo
    return "numero" if tl.format().style() in _ESTILOS_NUMERO else "marcador"


def _nivel_de_bloco(bloco) -> int:
    tl = bloco.textList()
    return max(0, tl.format().indent() - 1) if tl is not None else 0


def _formato_lista(tipo: str, nivel: int = 0) -> QTextListFormat:
    f = QTextListFormat()
    f.setStyle(QTextListFormat.ListStyleUndefined)           # no Qt bullet (see `pintar_marcadores`)
    f.setIndent(nivel + 1)
    f.setProperty(_PROP_TIPO_LISTA, tipo)
    return f


def aplicar_listas(doc, estados: list) -> None:
    """Puts each block of the document in the right list. `estados`: [(kind | None, level)] one per block.
    Consecutive items of the same kind and level form a list; an item of a lower level restarts the sub-lists;
    a plain paragraph ends all of them (the same rule as LaTeX numbering)."""
    blocos = []
    b = doc.begin()
    while b.isValid():
        blocos.append(b)
        b = b.next()
    for b in blocos:                                        # limpa
        tl = b.textList()
        if tl is not None:
            tl.remove(b)
            bf = b.blockFormat()
            bf.setIndent(0)
            QTextCursor(b).setBlockFormat(bf)
    abertas: dict[int, tuple] = {}                          # level -> (kind, QTextList)
    for b, (tipo, nivel) in zip(blocos, estados):
        if tipo is None:
            abertas.clear()
            continue
        for k in [k for k in abertas if k > nivel]:
            del abertas[k]
        atual = abertas.get(nivel)
        if atual is not None and atual[0] == tipo:
            atual[1].add(b)
        else:
            abertas[nivel] = (tipo, QTextCursor(b).createList(_formato_lista(tipo, nivel)))


def _alin_de_bloco(bf: QTextBlockFormat) -> str:
    return _QT_ALIN.get(int(bf.alignment().value) & 0x1F, "e") if bf.hasProperty(QTextFormat.BlockAlignment) else "e"


_QT_POS = {"sup": QTextCharFormat.AlignSuperScript, "sub": QTextCharFormat.AlignSubScript}


def formato_de_run(run: dict, padrao: dict) -> QTextCharFormat:
    """Formatting of a piece of the model -> QTextCharFormat (only what differs from the default)."""
    f = QTextCharFormat()
    if run.get("b"):
        f.setFontWeight(QFont.Bold)
    if run.get("i"):
        f.setFontItalic(True)
    if run.get("u"):
        f.setFontUnderline(True)
    if run.get("pos") in _QT_POS:
        f.setVerticalAlignment(_QT_POS[run["pos"]])
    if run.get("cor"):
        f.setForeground(QColor(run["cor"]))
    if run.get("fonte"):
        f.setFontFamilies([run["fonte"]])
    if run.get("tam"):
        definir_tamanho(f, float(run["tam"]))
    if run.get("link"):                              # link: blue and underlined (as in the PDF), with the address kept in the anchor
        f.setAnchor(True)
        f.setAnchorHref(run["link"])
        f.setFontUnderline(True)
        if not run.get("cor"):
            f.setForeground(QColor(T.LINK_COR))
    return f


def definir_tamanho(f: QTextCharFormat, tam: float) -> None:
    f.setProperty(QTextFormat.FontPixelSize, max(1, int(round(tam))))
    f.setProperty(_PROP_TAMANHO, float(tam))


def aplicar_linha_ao_bloco(bf: QTextBlockFormat, tam: float, linha: float = 1.0) -> None:
    """Line height equal to LaTeX's (`ENTRELINHA` × size × line spacing), instead of the font's natural height
    (LaTeX fonts have a much larger natural height). The multiplier is kept to go back to the model."""
    bf.setLineHeight(tam * T.ENTRELINHA * linha, int(QTextBlockFormat.LineHeightTypes.FixedHeight.value))
    bf.setProperty(_PROP_LINHA, None if abs(linha - 1.0) < 1e-6 else float(linha))


def tamanho_do_bloco(bloco, tam_padrao: float) -> float:
    """Largest font size (px = pt) of the pieces of the paragraph, or the default if it is empty."""
    maior = 0.0
    it = bloco.begin()
    while not it.atEnd():
        f = it.fragment()
        if f.isValid() and f.text():
            cf = f.charFormat()
            maior = max(maior, float(cf.property(_PROP_TAMANHO)) if cf.hasProperty(_PROP_TAMANHO) else tam_padrao)
        it += 1
    return maior or tam_padrao


def padrao_de(props: dict) -> dict:
    """Default font, size, color and alignment of a text box."""
    return {"fonte": props.get("fonte") or T.FONTE_PADRAO,
            "tamanho": float(props.get("tamanho") or T.TAMANHO_PADRAO),
            "cor": props.get("cor") or T.COR_PADRAO,
            "alin": props.get("alin") or T.ALINHAMENTO_PADRAO}


def preencher_documento(doc, props: dict, cor_explicita: bool = False, escala: float = 1.0,
                        simbolos: bool = False) -> None:
    """Fills a QTextDocument with the formatted text of the model (paragraphs and pieces).

    `cor_explicita`: gives the text color to each piece (to draw without depending on a
    "default brush"); the editor does not need it, as it uses `setDefaultTextColor`.
    `simbolos`: shows each $...$ with its approximate look (± α x₂), not as code (preview only, not while typing).
    """
    if simbolos:
        from . import previa_matematica
        props = {**props, "paragrafos": previa_matematica.paragrafos(props["paragrafos"])}
    pad = padrao_de(props)
    fonte = QFont(pad["fonte"])
    fonte.setPixelSize(max(1, int(round(pad["tamanho"] * escala))))
    doc.setDefaultFont(fonte)
    doc.setIndentWidth(pad["tamanho"] * escala * T.RECUO_LISTA)      # the same indentation as LaTeX
    doc.clear()
    cur = QTextCursor(doc)
    primeiro = True
    estados = []
    for par in props["paragrafos"]:
        bf = QTextBlockFormat()
        bf.setAlignment(_ALIN_QT[par.get("alin") or pad["alin"]])
        tam_par = max([pad["tamanho"]] + [float(r["tam"]) for r in par["runs"] if r.get("tam")]) * escala
        aplicar_linha_ao_bloco(bf, tam_par, float(par.get("linha") or 1.0))
        if par.get("antes"):
            bf.setTopMargin(float(par["antes"]) * escala)
        if par.get("depois"):
            bf.setBottomMargin(float(par["depois"]) * escala)
        tipo = par.get("lista") if par.get("lista") in T.LISTAS else None
        nivel = min(T.NIVEL_MAX, int(par.get("nivel") or 0)) if tipo else 0
        aplicar_recuos_ao_bloco(bf, par, pad["tamanho"] * escala, tipo, nivel, escala)
        if primeiro:
            cur.setBlockFormat(bf)
            primeiro = False
        else:
            cur.insertBlock(bf)
        estados.append((tipo, nivel))
        if not par["runs"] and props.get("fmt_vazio"):         # placeholder: what is typed already comes out formatted
            cur.setBlockCharFormat(formato_de_run(props["fmt_vazio"], pad))
        for r in par["runs"]:
            f = formato_de_run(r, pad)
            if escala != 1.0 and r.get("tam"):
                definir_tamanho(f, float(r["tam"]) * escala)
            if cor_explicita and not r.get("cor"):
                f.setForeground(QColor(pad["cor"]))
            cur.insertText(r["t"], f)
    if any(t for t, _ in estados):
        aplicar_listas(doc, estados)


def pintar_marcadores(p, doc, props: dict, escala: float = 1.0) -> None:
    """Draws the bullets and numbers of the lists of `doc` like LaTeX: at position `recuo − suspenso`, on the baseline
    of the item's 1st line, with the theme's color (`cor_marcador`) and shape (`marcador`: dot or triangle)."""
    pad = padrao_de(props)
    cor = QColor(props.get("cor_marcador") or pad["cor"])
    triangulo = props.get("marcador") == "triangulo"
    base_tam = pad["tamanho"] * escala
    cont, tipos = [0] * (T.NIVEL_MAX + 1), [None] * (T.NIVEL_MAX + 1)
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    b = doc.begin()
    while b.isValid():
        tipo = _lista_de_bloco(b)
        if tipo is None:
            cont, tipos = [0] * (T.NIVEL_MAX + 1), [None] * (T.NIVEL_MAX + 1)
            b = b.next()
            continue
        nivel = min(T.NIVEL_MAX, max(0, _nivel_de_bloco(b)))
        for k in range(nivel + 1, T.NIVEL_MAX + 1):
            cont[k], tipos[k] = 0, None
        if tipos[nivel] != tipo:
            cont[nivel], tipos[nivel] = 0, tipo
        cont[nivel] += 1
        lay = b.layout()
        if lay is not None and lay.lineCount() > 0:
            linha = lay.lineAt(0)
            base = lay.position().y() + linha.y() + linha.ascent()
            tam = tamanho_do_bloco(b, pad["tamanho"]) if escala == 1.0 else base_tam
            bf = b.blockFormat()
            automatico = base_tam * T.RECUO_LISTA
            v_recuo, v_susp = bf.property(_PROP_RECUO["recuo"]), bf.property(_PROP_RECUO["suspenso"])
            recuo = float(v_recuo) * escala if v_recuo is not None else automatico * (nivel + 1)
            suspenso = float(v_susp) * escala if v_susp is not None else automatico
            x = recuo - suspenso
            p.setPen(Qt.NoPen)
            p.setBrush(cor)
            if tipo == "numero":
                fonte = QFont(pad["fonte"])
                fonte.setPixelSize(max(1, int(round(tam))))
                p.setFont(fonte)
                p.setPen(cor)
                p.drawText(QPointF(x, base), T.rotulo_de_lista("numero", nivel, cont[nivel]))
            elif triangulo:
                k = tam * (1.0 if nivel < 2 else 0.72)
                meio = base - 0.33 * tam
                p.drawPolygon(QPolygonF([QPointF(x, meio - 0.28 * k), QPointF(x, meio + 0.28 * k), QPointF(x + 0.5 * k, meio)]))
            elif nivel == 0:
                d = 0.36 * tam
                p.drawEllipse(QPointF(x + d / 2, base - 0.34 * tam), d / 2, d / 2)
            elif nivel == 1:
                d = 0.34 * tam
                p.setPen(QPen(cor, 0.05 * tam))
                p.setBrush(Qt.NoBrush)
                p.drawEllipse(QPointF(x + d / 2, base - 0.33 * tam), d / 2, d / 2)
            else:
                lado = 0.25 * tam
                p.drawRect(QRectF(x, base - 0.30 * tam - lado / 2, lado, lado))
        b = b.next()
    p.restore()


_PREVIAS: dict[tuple, "QTextDocument"] = {}


def documento_previa(props: dict, largura: float, escala: float = 1.0):
    """QTextDocument (cached) with the formatted text laid out at the given width.

    It is the "preview" shown on the slide while LaTeX has not finished rendering yet:
    shows the current state at once (alignment, bold, color...), still without the equations.
    """
    chave = (repr(props), round(largura, 1), round(escala, 3))
    doc = _PREVIAS.get(chave)
    if doc is None:
        from PySide6.QtGui import QTextDocument
        doc = QTextDocument()
        doc.setDocumentMargin(0)
        preencher_documento(doc, props, cor_explicita=True, escala=escala, simbolos=True)
        doc.setTextWidth(largura)
        if len(_PREVIAS) >= 64:                    # small cache: drops the oldest
            _PREVIAS.pop(next(iter(_PREVIAS)))
        _PREVIAS[chave] = doc
    return doc


def altura_previa(props: dict, largura: float, escala: float = 1.0) -> float:
    return documento_previa(props, largura, escala).size().height()


def _altura_qt(props: dict, largura: float, escala: float) -> float:
    from PySide6.QtGui import QTextDocument      # no cache: called several times with different scales
    doc = QTextDocument()
    doc.setDocumentMargin(0)
    preencher_documento(doc, props, escala=escala, simbolos=True)
    doc.setTextWidth(largura)
    return doc.size().height()


def escala_para_caber(props: dict, largura: float, altura: float) -> float:
    """Largest scale (K_MIN..1) at which the text, laid out by Qt, fits in `altura`.
    It is only a quick estimate: the text service checks the result with real LaTeX."""
    if _altura_qt(props, largura, 1.0) <= altura:
        return 1.0
    if _altura_qt(props, largura, K_MIN) > altura:
        return K_MIN
    baixo, alto = K_MIN, 1.0
    for _ in range(10):
        meio = (baixo + alto) / 2
        if _altura_qt(props, largura, meio) <= altura:
            baixo = meio
        else:
            alto = meio
    return round(baixo, 3)


class EditorTexto(QGraphicsTextItem):
    """Child item of the text box, taking exactly its area."""

    formato_mudou = Signal()   # cursor/selection changed: update the formatting bar
    encerrar = Signal(bool)    # True = confirm, False = cancel (Esc with nothing changed)
    navegar = Signal(int)      # table cell: Tab (+1) / Shift+Tab (-1)

    def __init__(self, pai: QGraphicsItem, obj: Objeto) -> None:
        super().__init__(pai)
        self.obj = obj
        self.celula_tabela = False          # True when editing a table cell (Tab changes cell)
        self.area_celula: tuple[float, float, float] | None = None   # cell: (x, y, height) of the text area
        self._selecao_salva: tuple[int, int] | None = None
        self.original = copy.deepcopy(obj.props)
        self.setTextInteractionFlags(Qt.TextEditorInteraction)
        self.setTextWidth(largura_do_texto(obj))   # shape: the width minus the margins
        self.document().setDocumentMargin(0)
        self.document().contentsChanged.connect(self.formato_mudou)
        self.document().contentsChanged.connect(self._reposicionar)
        self._carregar(obj.props)
        self._reposicionar()
        c = self.textCursor()
        c.movePosition(QTextCursor.End)
        self.setTextCursor(c)
        self.setFocus(Qt.OtherFocusReason)

    def _reposicionar(self) -> None:
        """Position of the text in the box: side margin in shapes and vertical alignment (top / middle / bottom).
        In a table cell, the position is the cell's (`area_celula` = x, y and height of the text area)."""
        altura = self.document().size().height()
        if self.area_celula is not None:
            x, y, area = self.area_celula
            self.setPos(x, y + deslocamento_valin(valin_de(self.obj), area, altura))
        elif self.obj.tipo == "forma":
            self.setPos(MARGEM_TEXTO_FORMA, y_do_texto(self.obj, altura))
        elif self.obj.tipo == "texto":
            self.setPos(0.0, y_do_texto(self.obj, altura))

    # ---------------------------------------------------------------- modelo -> Qt
    def _padrao(self, props: dict) -> dict:
        return padrao_de(props)

    def paint(self, painter, option, widget=None) -> None:
        super().paint(painter, option, widget)
        pintar_marcadores(painter, self.document(), self.obj.props)

    def _carregar(self, props: dict) -> None:
        doc = self.document()
        self.setDefaultTextColor(QColor(padrao_de(props)["cor"]))
        preencher_documento(doc, props)
        doc.setModified(False)
        doc.clearUndoRedoStacks()

    # ---------------------------------------------------------------- Qt -> modelo
    def paragrafos(self) -> list[dict]:
        pad = self._padrao(self.obj.props)
        saida = []
        bloco = self.document().begin()
        while bloco.isValid():
            alin = _alin_de_bloco(bloco.blockFormat())
            lista = _lista_de_bloco(bloco)
            runs = []
            it = bloco.begin()
            while not it.atEnd():
                frag = it.fragment()
                if frag.isValid() and frag.text():
                    runs.append({"t": frag.text(), **self._atributos(frag.charFormat(), pad)})
                it += 1
            par = {"alin": None if alin == pad["alin"] else alin, "runs": runs}
            if lista:
                par["lista"] = lista
                if _nivel_de_bloco(bloco) > 0:
                    par["nivel"] = _nivel_de_bloco(bloco)
            bf = bloco.blockFormat()
            if bf.property(_PROP_LINHA) is not None:
                par["linha"] = round(float(bf.property(_PROP_LINHA)), 2)
            if bf.topMargin() > 0:
                par["antes"] = round(bf.topMargin(), 1)
            if bf.bottomMargin() > 0:
                par["depois"] = round(bf.bottomMargin(), 1)
            for k, prop in _PROP_RECUO.items():
                v = bf.property(prop)
                if v is not None:
                    par[k] = round(float(v), 2)
            saida.append(par)
            bloco = bloco.next()
        return T.normalizar(saida)

    @staticmethod
    def _atributos(f: QTextCharFormat, pad: dict) -> dict:
        a: dict = {}
        if f.hasProperty(QTextFormat.FontWeight) and f.fontWeight() >= QFont.DemiBold:
            a["b"] = True
        if f.fontItalic():
            a["i"] = True
        if f.fontUnderline():
            a["u"] = True
        va = f.verticalAlignment()
        for nome, qt in _QT_POS.items():
            if va == qt:
                a["pos"] = nome
        if f.hasProperty(QTextFormat.ForegroundBrush):
            cor = f.foreground().color().name()
            if cor.lower() != pad["cor"].lower():
                a["cor"] = cor
        fam = f.fontFamilies()
        nome = (fam[0] if isinstance(fam, (list, tuple)) and fam else None) or (
            f.fontFamily() if f.hasProperty(QTextFormat.FontFamily) else None)
        if nome and nome != pad["fonte"]:
            a["fonte"] = nome
        if f.hasProperty(_PROP_TAMANHO):
            tam = float(f.property(_PROP_TAMANHO))
            if abs(tam - pad["tamanho"]) > 0.01:
                a["tam"] = tam
        if f.isAnchor() and f.anchorHref():            # the blue and the underline of the link come from the link itself (they are not separate formatting)
            a["link"] = f.anchorHref()
            a.pop("u", None)
            if a.get("cor", "").lower() == T.LINK_COR:
                a.pop("cor")
        return a

    def mudou(self) -> bool:
        return self.paragrafos() != T.normalizar(self.original["paragrafos"])

    # ----------------------------------------------------------------- formatar
    def aplicar(self, **kw) -> None:
        """Applies formatting to the selection (or to what is typed next)."""
        f = QTextCharFormat()
        if "b" in kw:
            f.setFontWeight(QFont.Bold if kw["b"] else QFont.Normal)
        if "i" in kw:
            f.setFontItalic(bool(kw["i"]))
        if "u" in kw:
            f.setFontUnderline(bool(kw["u"]))
        if "pos" in kw:
            f.setVerticalAlignment(_QT_POS.get(kw["pos"], QTextCharFormat.AlignNormal))
        if "cor" in kw:
            f.setForeground(QColor(kw["cor"]))
        if "fonte" in kw:
            f.setFontFamilies([kw["fonte"]])
        if "tam" in kw:
            definir_tamanho(f, float(kw["tam"]))
        c = self._cursor_com_selecao()
        c.mergeCharFormat(f)
        if "tam" in kw:                                  # the line height follows the largest size of the paragraph
            self._reajustar_linhas(self._blocos_da_selecao())
        self.setTextCursor(c)
        self.formato_mudou.emit()

    def colar_sem_formatacao(self, texto: str) -> None:
        """Inserts `texto` as plain text, with the formatting at the cursor (Ctrl+Shift+V)."""
        texto = texto.replace("\r\n", "\n").replace("\r", "\n")
        if not texto:
            return
        c = self.textCursor()
        fmt = c.charFormat()
        c.beginEditBlock()
        c.insertText(texto, fmt)
        c.endEditBlock()
        self.setTextCursor(c)
        self.formato_mudou.emit()

    def mudar_tamanho(self, delta: float) -> None:
        """Increases/decreases the size of the selection by `delta` pt, piece by piece (keeps the differences between them).
        Without a selection: changes the size of what is typed next."""
        pad = self._padrao(self.obj.props)

        def novo(tam: float) -> float:
            return round(max(T.TAMANHO_MIN, min(T.TAMANHO_MAX, tam + delta)), 1)

        c = self._cursor_com_selecao()
        if not c.hasSelection():
            self.aplicar(tam=novo(float(self.formato_atual()["tam"])))
            return
        ini, fim = sorted((c.anchor(), c.position()))
        trechos = []                                     # (start, end, current size) of each selected piece
        b = self.document().findBlock(ini)
        while b.isValid() and b.position() <= fim:
            it = b.begin()
            while not it.atEnd():
                fr = it.fragment()
                a, z = max(ini, fr.position()), min(fim, fr.position() + fr.length())
                if a < z:
                    trechos.append((a, z, float(self._atributos(fr.charFormat(), pad).get("tam", pad["tamanho"]))))
                it += 1
            b = b.next()
        c.beginEditBlock()
        for a, z, tam in trechos:
            cur = QTextCursor(self.document())
            cur.setPosition(a)
            cur.setPosition(z, QTextCursor.KeepAnchor)
            f = QTextCharFormat()
            definir_tamanho(f, novo(tam))
            cur.mergeCharFormat(f)
        c.endEditBlock()
        self._reajustar_linhas(self._blocos_da_selecao())
        self.setTextCursor(c)
        self.formato_mudou.emit()

    # ----------------------------------------------------------------- links
    def _alcance_do_link(self, pos: int) -> tuple[int, int, str] | None:
        """(start, end, address) of the link containing position `pos` (or ending at it), joining neighboring pieces of the same link."""
        bloco = self.document().findBlock(pos)
        partes: list[tuple[int, int, str]] = []
        it = bloco.begin()
        while not it.atEnd():
            fr = it.fragment()
            f = fr.charFormat()
            if fr.isValid() and f.isAnchor() and f.anchorHref():
                ini, fim, url = fr.position(), fr.position() + fr.length(), f.anchorHref()
                if partes and partes[-1][1] == ini and partes[-1][2] == url:
                    partes[-1] = (partes[-1][0], fim, url)
                else:
                    partes.append((ini, fim, url))
            it += 1
        return next((p for p in partes if p[0] <= pos <= p[1]), None)

    def link_atual(self) -> tuple[str, str]:
        """(address, text) of the link under the cursor/selection; ("", selected text) if there is no link."""
        c = self._cursor_com_selecao()
        if c.hasSelection():
            ini = min(c.anchor(), c.position())
            alc = self._alcance_do_link(ini + 1)
            return (alc[2] if alc else ""), c.selectedText()
        alc = self._alcance_do_link(c.position())
        if alc:
            c.setPosition(alc[0])
            c.setPosition(alc[1], QTextCursor.KeepAnchor)
            return alc[2], c.selectedText()
        return "", ""

    def definir_link(self, url: str, texto: str = "") -> None:
        """Makes the selection (or the link under the cursor) a link to `url`; without a selection inserts `texto` (or the address itself).
        An empty `url` removes the link."""
        pad = self._padrao(self.obj.props)
        c = self._cursor_com_selecao()
        if not c.hasSelection():
            alc = self._alcance_do_link(c.position())
            if alc:
                c.setPosition(alc[0])
                c.setPosition(alc[1], QTextCursor.KeepAnchor)
            elif url:
                novo = texto or url.strip()               # (the text shown is what was typed; the address is completed below)
                c.insertText(novo)
                c.setPosition(c.position() - len(novo), QTextCursor.KeepAnchor)
        url = T.normalizar_url(url)
        c.beginEditBlock()
        f = QTextCharFormat()
        if url:
            f.setAnchor(True)
            f.setAnchorHref(url)
            f.setFontUnderline(True)
            f.setForeground(QColor(T.LINK_COR))
        else:
            f.setAnchor(False)
            f.setAnchorHref("")
            f.setFontUnderline(False)
            f.setForeground(QColor(pad["cor"]))
        if c.hasSelection():
            c.mergeCharFormat(f)
        c.endEditBlock()
        fim = max(c.anchor(), c.position())
        c.clearSelection()
        c.setPosition(fim)
        sem_link = c.charFormat()                  # what is typed after the link does not continue the link
        sem_link.setAnchor(False)
        sem_link.setAnchorHref("")
        sem_link.setFontUnderline(False)
        sem_link.setForeground(QColor(pad["cor"]))
        c.setCharFormat(sem_link)
        self.setTextCursor(c)
        self.formato_mudou.emit()

    def mousePressEvent(self, ev) -> None:
        """Ctrl + click on a link opens the address in the browser (a plain click only places the cursor)."""
        if ev.button() == Qt.LeftButton and ev.modifiers() & Qt.ControlModifier:
            href = self.document().documentLayout().anchorAt(ev.pos())
            if href:
                QDesktopServices.openUrl(QUrl(T.normalizar_url(href)))
                ev.accept()
                return
        super().mousePressEvent(ev)

    def _reajustar_linhas(self, blocos: list) -> None:
        tam = self._padrao(self.obj.props)["tamanho"]
        for b in blocos:
            bf = b.blockFormat()
            aplicar_linha_ao_bloco(bf, tamanho_do_bloco(b, tam), float(bf.property(_PROP_LINHA) or 1.0))
            QTextCursor(b).setBlockFormat(bf)

    def _cursor_com_selecao(self) -> QTextCursor:
        """Current cursor; if the focus left the editor (e.g. went to a list in the
        toolbar) Qt clears the selection, so we restore the saved one."""
        c = self.textCursor()
        if not c.hasSelection() and self._selecao_salva:
            ancora, pos = self._selecao_salva
            n = self.document().characterCount()
            if ancora < n and pos < n:
                c.setPosition(ancora)
                c.setPosition(pos, QTextCursor.KeepAnchor)
        return c

    def focusOutEvent(self, ev) -> None:
        c = self.textCursor()
        self._selecao_salva = (c.anchor(), c.position()) if c.hasSelection() else None
        super().focusOutEvent(ev)

    def focusInEvent(self, ev) -> None:
        super().focusInEvent(ev)
        if self._selecao_salva:  # comes back with the selection the user had made
            self.setTextCursor(self._cursor_com_selecao())
        self._selecao_salva = None

    def alinhar(self, alin: str) -> None:
        c = self._cursor_com_selecao()
        bf = QTextBlockFormat()
        bf.setAlignment(_ALIN_QT[alin])
        c.mergeBlockFormat(bf)
        self.setTextCursor(c)
        self.formato_mudou.emit()

    def _blocos_da_selecao(self) -> list:
        c = self._cursor_com_selecao()
        ini, fim = sorted((c.anchor(), c.position()))
        doc = self.document()
        blocos, b = [], doc.findBlock(ini)
        while b.isValid() and b.position() <= fim:
            blocos.append(b)
            b = b.next()
        return blocos

    def _estados_de_lista(self) -> list:
        saida, b = [], self.document().begin()
        while b.isValid():
            saida.append((_lista_de_bloco(b), _nivel_de_bloco(b)))
            b = b.next()
        return saida

    def _aplicar_estados(self, estados: list) -> None:
        c = self._cursor_com_selecao()
        pos, ancora = c.position(), c.anchor()
        c.beginEditBlock()
        aplicar_listas(self.document(), estados)
        c.endEditBlock()
        c = self.textCursor()
        c.setPosition(ancora)
        c.setPosition(pos, QTextCursor.KeepAnchor)
        self.setTextCursor(c)
        self.formato_mudou.emit()

    def alternar_lista(self, tipo: str) -> None:
        """Turns the list (bulleted or numbered) on/off in the paragraphs of the selection."""
        idx = [b.blockNumber() for b in self._blocos_da_selecao()]
        if not idx:
            return
        estados = self._estados_de_lista()
        tirar = all(estados[i][0] == tipo for i in idx)
        for i in idx:
            estados[i] = (None, 0) if tirar else (tipo, estados[i][1] if estados[i][0] else 0)
        self._aplicar_estados(estados)

    def alterar_nivel(self, delta: int) -> None:
        """Tab / Shift+Tab on a list item: becomes a sub-item (or goes back one level)."""
        idx = [b.blockNumber() for b in self._blocos_da_selecao()]
        estados = self._estados_de_lista()
        passos = {}
        for i in idx:
            tipo, nivel = estados[i]
            if tipo is None:
                continue
            novo = max(0, min(T.NIVEL_MAX, nivel + delta))     # any item can be indented (up to level 3)
            estados[i] = (tipo, novo)
            if novo != nivel:
                passos[i] = novo - nivel
        self._aplicar_estados(estados)
        self._deslocar_recuos(passos)

    def _deslocar_recuos(self, passos: dict) -> None:
        """Items with their own indentation (e.g. the body of the templates) do not follow the automatic one per level: the
        indentation moves along, one step per level, otherwise Tab would change the bullet but not the text."""
        if not passos:
            return
        pad = self._padrao(self.obj.props)
        passo = pad["tamanho"] * T.RECUO_LISTA
        c = self._cursor_com_selecao()
        c.beginEditBlock()
        for i, d in passos.items():
            b = self.document().findBlockByNumber(i)
            bf = b.blockFormat()
            v_recuo = bf.property(_PROP_RECUO["recuo"])
            if v_recuo is None:
                continue
            par = {k: float(bf.property(p)) for k, p in _PROP_RECUO.items() if bf.property(p) is not None}
            suspenso = par.get("suspenso", passo)
            par["recuo"] = round(max(suspenso, float(v_recuo) + d * passo), 2)
            bf.setLeftMargin(0.0)
            aplicar_recuos_ao_bloco(bf, par, pad["tamanho"], _lista_de_bloco(b), _nivel_de_bloco(b))
            QTextCursor(b).setBlockFormat(bf)
        c.endEditBlock()
        self.setTextCursor(self._cursor_com_selecao())
        self.formato_mudou.emit()

    def definir_espacamento(self, linha: float | None = None, antes: float | None = None,
                            depois: float | None = None) -> None:
        """Line spacing (multiplier) and before/after the paragraph (pt), in the paragraphs of the selection."""
        c = self._cursor_com_selecao()
        c.beginEditBlock()
        for b in self._blocos_da_selecao():
            bf = b.blockFormat()
            if linha is not None:
                aplicar_linha_ao_bloco(bf, tamanho_do_bloco(b, self._padrao(self.obj.props)["tamanho"]), linha)
            if antes is not None:
                bf.setTopMargin(antes)
            if depois is not None:
                bf.setBottomMargin(depois)
            QTextCursor(b).setBlockFormat(bf)
        c.endEditBlock()
        self.setTextCursor(self._cursor_com_selecao())
        self.formato_mudou.emit()

    def definir_recuo(self, **valores) -> None:
        """Indentation (pt) of the paragraphs of the selection: `recuo`, `suspenso`, `primeira`; `None` leaves it and
        `T.RECUO_AUTOMATICO` goes back to automatic."""
        c = self._cursor_com_selecao()
        c.beginEditBlock()
        tam = self._padrao(self.obj.props)["tamanho"]
        for b in self._blocos_da_selecao():
            par = {k: (float(b.blockFormat().property(p)) if b.blockFormat().property(p) is not None else None)
                   for k, p in _PROP_RECUO.items()}
            par = {k: v for k, v in par.items() if v is not None}
            T.aplicar_recuo_ao_paragrafo(par, **valores)
            bf = b.blockFormat()
            bf.setLeftMargin(0.0)
            bf.setTextIndent(0.0)
            aplicar_recuos_ao_bloco(bf, par, tam, _lista_de_bloco(b), _nivel_de_bloco(b))
            QTextCursor(b).setBlockFormat(bf)
        c.endEditBlock()
        self.setTextCursor(self._cursor_com_selecao())
        self.formato_mudou.emit()

    def recuo_atual(self) -> dict:
        """Indentation of the cursor's paragraph (`T.RECUO_AUTOMATICO` = automatic), for the dialog."""
        bf = self._cursor_com_selecao().block().blockFormat()
        return {k: float(bf.property(p)) if bf.property(p) is not None else T.RECUO_AUTOMATICO for k, p in _PROP_RECUO.items()}

    def formato_atual(self) -> dict:
        """Effective formatting at the cursor, for the toolbar."""
        pad = self._padrao(self.obj.props)
        c = self._cursor_com_selecao()
        f = c.charFormat()
        a = self._atributos(f, pad)
        return {"b": a.get("b", False), "i": a.get("i", False), "u": a.get("u", False), "pos": a.get("pos"),
                "cor": a.get("cor", pad["cor"]), "fonte": a.get("fonte", pad["fonte"]),
                "tam": a.get("tam", pad["tamanho"]),
                "alin": _alin_de_bloco(c.blockFormat()), "lista": _lista_de_bloco(c.block())}

    # ------------------------------------------------------------------- eventos
    def keyPressEvent(self, ev) -> None:
        if ev.key() == Qt.Key_Escape:
            self.encerrar.emit(True)
            ev.accept()
            return
        if ev.text() and ev.text().isprintable() and not ev.modifiers() & (Qt.ControlModifier | Qt.AltModifier):
            self._sair_do_link()
        super().keyPressEvent(ev)
        self.formato_mudou.emit()

    def _sair_do_link(self) -> None:
        """Cursor at the end of a link: what is typed next does not continue the link."""
        c = self.textCursor()
        if c.hasSelection() or not c.charFormat().isAnchor():
            return
        depois = QTextCursor(c)
        depois.movePosition(QTextCursor.Right, QTextCursor.KeepAnchor)
        if depois.hasSelection() and depois.charFormat().isAnchor() and depois.charFormat().anchorHref() == c.charFormat().anchorHref():
            return                                    # in the middle of the link: continues the link
        pad = self._padrao(self.obj.props)
        f = c.charFormat()
        f.setAnchor(False)
        f.setAnchorHref("")
        f.setFontUnderline(False)
        f.setForeground(QColor(pad["cor"]))
        c.setCharFormat(f)
        self.setTextCursor(c)

    def mouseReleaseEvent(self, ev) -> None:
        super().mouseReleaseEvent(ev)
        self.formato_mudou.emit()

    def sceneEvent(self, ev) -> bool:
        # Qt sends Tab/Shift+Tab straight to the text control (without going through keyPressEvent): we intercept
        # here so that, on a list item, Tab creates a sub-item (and never writes a tab character).
        if (self.celula_tabela and ev.type() == QEvent.KeyPress and ev.key() in (Qt.Key_Tab, Qt.Key_Backtab)):
            ev.accept()
            self.navegar.emit(1 if ev.key() == Qt.Key_Tab else -1)
            return True
        if (ev.type() in (QEvent.KeyPress, QEvent.KeyRelease) and ev.key() in (Qt.Key_Tab, Qt.Key_Backtab)
                and _lista_de_bloco(self.textCursor().block())):
            ev.accept()
            if ev.type() == QEvent.KeyPress:           # Tab = sub-item; Shift+Tab = back one level
                self.alterar_nivel(1 if ev.key() == Qt.Key_Tab else -1)
            return True
        return super().sceneEvent(ev)
