"""Presentation mode: the slide in full screen, with navigation, laser and drawing on top of the slide.

When the mouse passes over the bottom-left corner a small three-dot button appears; clicking it opens the
toolbar (with a smooth animation) and it only stays open while the mouse is over it: when the
mouse leaves, it also closes with an animation.
Keys: → ↓ PgDn Space Enter N = next · ← ↑ PgUp Backspace P = previous · Home/End = first/last ·
L = laser · D = pen · H = highlighter · E = eraser · C = clears the drawings of the slide ·
Esc = back to the cursor (if a tool is on) or exits · Q = exits.
Mouse: left click = next (with pen/highlighter/eraser: draws/erases) · wheel = next/previous ·
holding the right button = laser. Moving the mouse shows a toolbar at the bottom (cursor, laser, pen,
highlighter, eraser, colors, clear, exit). After the last slide an end screen appears; a click exits.
The drawings are kept per slide while the presentation lasts.
Animations (animacoes.py): each "next" first plays the slide's next click; only after the last one does it move
to the next slide. "Previous" undoes a click (without effect); from the start of a slide it goes back to the previous one already complete.
A click during an effect finishes it at once.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass, field

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QRect, QRectF, Qt, QTimer, QVariantAnimation, Signal
from PySide6.QtGui import QColor, QCursor, QFont, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PySide6.QtWidgets import QButtonGroup, QGraphicsOpacityEffect, QHBoxLayout, QPushButton, QWidget

from . import animacoes as A
from . import servico_imagens
from .desenho import pintar_pagina
from .documento import Documento
from .idioma import N_, tr
from .idioma import tr

RAIO_LASER_PX = 9.0
OCULTAR_CURSOR_MS = 2500     # hides the mouse cursor (and the toolbar) after it stays still
LARGURA_CANETA = 4.0         # in slide points
LARGURA_MARCA_TEXTO = 22.0
RAIO_BORRACHA_PX = 16.0
ZONA_CANTO_PX = 110          # bottom-left corner: the mouse there makes the three dots appear
ESCONDER_BARRA_MS = 250      # the bar closes (animated) right after the mouse leaves it and the three dots
DURACAO_ANIMACAO_MS = 220
MIN_DIST_PONTO_SLIDE = 1.2   # stroke points closer than this (in slide points) are ignored
DURACAO_RASTRO_S = 0.2       # how long the laser trail takes to fade (short)
DISTANCIA_MIN_RASTRO_PX = 2.0
CORES = ("#e53935", "#1e88e5", "#43a047", "#212121", "#ffffff", "#fdd835")
FERRAMENTAS = (("cursor", N_("Cursor"), N_("Cursor normal")), ("laser", N_("Laser"), N_("Ponteiro laser (L)")),
               ("caneta", N_("Caneta"), N_("Desenhar no slide (D)")), ("marca_texto", N_("Marca-texto"), N_("Marca-texto (H)")),
               ("borracha", N_("Borracha"), N_("Apagar traços (E)")))


@dataclass
class Traco:
    cor: str
    largura: float                       # in slide points
    marca_texto: bool
    pontos: list[tuple[float, float]] = field(default_factory=list)      # in slide coordinates


class BotaoPontos(QWidget):
    """The small round three-dot button: clicking it opens/closes the toolbar."""
    clicado = Signal()

    def __init__(self, pai: QWidget) -> None:
        super().__init__(pai)
        self.j = pai
        self.setFixedSize(40, 40)
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(tr("Ferramentas da apresentação"))
        self._sobre = False

    def paintEvent(self, _ev) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(32, 33, 36, 235 if self._sobre else 200))
        p.drawEllipse(self.rect().adjusted(1, 1, -1, -1))
        p.setBrush(QColor("#e8eaed"))
        for dy in (-8, 0, 8):                      # three vertical dots
            p.drawEllipse(QPointF(self.width() / 2, self.height() / 2 + dy), 2.6, 2.6)

    def enterEvent(self, ev) -> None:
        self._sobre = True
        self.update()
        self.j.sobre_controles(True)
        super().enterEvent(ev)

    def leaveEvent(self, ev) -> None:
        self._sobre = False
        self.update()
        self.j.sobre_controles(False)
        super().leaveEvent(ev)

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.LeftButton:
            self.clicado.emit()
            ev.accept()


class BarraFerramentas(QWidget):
    """Presentation toolbar (opens next to the three-dot button)."""

    def __init__(self, janela: "JanelaApresentacao", pai: QWidget) -> None:
        super().__init__(pai)
        self.j = janela
        self.setAttribute(Qt.WA_StyledBackground, True)
        self.setStyleSheet("""
            BarraFerramentas { background: rgba(32,33,36,215); border-radius: 12px; }
            QPushButton { color: #e8eaed; background: transparent; border: 1px solid transparent; border-radius: 8px;
                          padding: 5px 10px; font-size: 13px; }
            QPushButton:hover { background: rgba(255,255,255,40); }
            QPushButton:checked { background: rgba(138,180,248,90); border-color: #8ab4f8; }
        """)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(10, 6, 10, 6)
        lay.setSpacing(4)
        self.botoes: dict[str, QPushButton] = {}
        grupo = QButtonGroup(self)
        for chave, texto, dica in FERRAMENTAS:
            b = QPushButton(tr(texto))
            b.setCheckable(True)
            b.setToolTip(tr(dica))
            b.setFocusPolicy(Qt.NoFocus)
            b.clicked.connect(lambda _c=False, c=chave: janela.definir_ferramenta(c))
            grupo.addButton(b)
            lay.addWidget(b)
            self.botoes[chave] = b
        lay.addSpacing(8)
        self.cores: dict[str, QPushButton] = {}
        for cor in CORES:
            b = QPushButton()
            b.setFixedSize(22, 22)
            b.setCheckable(True)
            b.setFocusPolicy(Qt.NoFocus)
            b.setToolTip(tr("Cor do traço"))
            b.setStyleSheet(f"QPushButton {{ background: {cor}; border: 2px solid #5f6368; border-radius: 11px; padding: 0; }}"
                            "QPushButton:checked { border: 3px solid #8ab4f8; }")
            b.clicked.connect(lambda _c=False, c=cor: janela.definir_cor(c))
            lay.addWidget(b)
            self.cores[cor] = b
        lay.addSpacing(8)
        limpar = QPushButton(tr("Limpar"))
        limpar.setToolTip(tr("Apaga os desenhos deste slide (C)"))
        limpar.setFocusPolicy(Qt.NoFocus)
        limpar.clicked.connect(janela.limpar_desenhos)
        sair = QPushButton(tr("Sair"))
        sair.setFocusPolicy(Qt.NoFocus)
        sair.clicked.connect(janela.sair)
        lay.addWidget(limpar)
        lay.addWidget(sair)
        self.sincronizar()

    def sincronizar(self) -> None:
        for chave, b in self.botoes.items():
            b.setChecked(chave == self.j.ferramenta)
        for cor, b in self.cores.items():
            b.setChecked(cor == self.j.cor)

    def enterEvent(self, ev) -> None:
        self.j.sobre_controles(True)
        super().enterEvent(ev)

    def leaveEvent(self, ev) -> None:
        self.j.sobre_controles(False)
        super().leaveEvent(ev)


class JanelaApresentacao(QWidget):
    encerrada = Signal(int)      # emitted when leaving, with the index of the slide where it stopped

    def __init__(self, doc: Documento, inicio: int = 0) -> None:
        super().__init__(None, Qt.Window | Qt.FramelessWindowHint)
        self.doc = doc
        self.atual = max(0, min(inicio, len(doc.apres.slides) - 1))
        if doc.apres.slides and doc.apres.slides[self.atual].oculto:      # starts at the next slide that is not hidden
            vis = self._visiveis()
            self.atual = next((k for k in vis if k > self.atual), None) or next(
                (k for k in reversed(vis) if k < self.atual), self.atual)
        self.etapa = 0                   # how many animation clicks were already given on the current slide
        self._anim_inicio: float | None = None     # moment the running effect started (None = still)
        self._t_anim = QTimer(self, interval=15)
        self._t_anim.timeout.connect(self._passo_animacao)
        self.fim = False                 # showing the "End of the presentation" screen
        self.ferramenta = "cursor"       # cursor | laser | caneta | marca_texto | borracha
        self.laser_fixo = False          # laser tool on (L key / bar button)
        self.laser_botao = False         # right button held
        self.cor = CORES[0]
        self.tracos: dict[int, list[Traco]] = {}       # slide index -> drawings
        self._tracando: Traco | None = None
        self._rastro: list[tuple[QPointF, float]] = []      # laser tips (position, moment) for the trail
        self._ultimo_apagar: QPointF | None = None
        self._regiao_laser = QRect()                       # last region repainted by the laser (only it is redrawn)
        self._cursor_aplicado: tuple | None = None         # avoids recreating/applying the same cursor at every movement
        self._camada: QPixmap | None = None                # finished strokes, already drawn (cache)
        self._camada_chave: tuple | None = None
        self._versao_tracos = 0
        self._cursores: dict[tuple, QCursor] = {}
        self.mouse: QPointF | None = None
        self.ocultar_ms = OCULTAR_CURSOR_MS
        self._cache: QPixmap | None = None
        self._cache_chave: tuple | None = None
        self._saindo = False
        self.setWindowTitle(tr("Apresentação"))
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAutoFillBackground(False)
        self.animacao_ms = DURACAO_ANIMACAO_MS           # (the tests set 0 to not wait)
        self.pontos = BotaoPontos(self)                  # three-dot button, only shows when the mouse moves
        self.recipiente = QWidget(self)                  # clips the bar while it opens/closes
        self.barra = BarraFerramentas(self, self.recipiente)
        self.barra_aberta = False
        self._ef_pontos = QGraphicsOpacityEffect(self.pontos)
        self._ef_pontos.setOpacity(0.0)
        self.pontos.setGraphicsEffect(self._ef_pontos)
        self._ef_barra = QGraphicsOpacityEffect(self.recipiente)
        self.recipiente.setGraphicsEffect(self._ef_barra)
        self.pontos.hide()
        self.recipiente.hide()
        self.recipiente.setCursor(Qt.ArrowCursor)         # over the bar the cursor is the normal arrow
        self._sobre_controles = False
        self.pontos.clicado.connect(self.alternar_barra)
        self._anim_pontos = QVariantAnimation(self, duration=self.animacao_ms)
        self._anim_pontos.valueChanged.connect(self._ef_pontos.setOpacity)
        self._anim_pontos.finished.connect(self._fim_anim_pontos)
        self._anim_barra = QVariantAnimation(self, duration=self.animacao_ms)
        self._anim_barra.setEasingCurve(QEasingCurve.OutCubic)
        self._anim_barra.valueChanged.connect(self._passo_anim_barra)
        self._anim_barra.finished.connect(self._fim_anim_barra)
        self._t_cursor = QTimer(self, singleShot=True)
        self._t_cursor.timeout.connect(self._esconder_cursor)
        self._t_barra = QTimer(self, singleShot=True)
        self._t_barra.timeout.connect(self._fechar_barra_por_ausencia)
        self._t_rastro = QTimer(self, interval=8)
        self._t_rastro.timeout.connect(self._passo_rastro)
        doc.slide_mudou.connect(self._ao_slide_mudar)
        servico_imagens.instancia().quadro.connect(self._ao_quadro_gif)

    # ---------------------------------------------------------------- life cycle
    def iniciar(self, tela=None) -> None:
        if tela is not None:
            self.setScreen(tela)
            self.setGeometry(tela.geometry())
        self.showFullScreen()
        self.activateWindow()
        self.raise_()
        self.setFocus()
        self._atualizar_cursor()
        self._t_cursor.start(self.ocultar_ms)       # (the three dots only appear when the mouse moves)
        self._tocar_etapa(0)                        # animations that play by themselves when the slide is reached

    def sair(self) -> None:
        if self._saindo:
            return
        self._saindo = True
        self._t_anim.stop()
        for sinal, slot in ((self.doc.slide_mudou, self._ao_slide_mudar),
                            (servico_imagens.instancia().quadro, self._ao_quadro_gif)):
            try:
                sinal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        self.encerrada.emit(self.atual)
        self.close()

    # ---------------------------------------------------------------- ferramentas
    def definir_ferramenta(self, nome: str) -> None:
        self.ferramenta = nome
        self.laser_fixo = nome == "laser"
        self._tracando = None
        self._rastro.clear()
        self._cursor_aplicado = None
        self.barra.sincronizar()
        self._atualizar_cursor()
        self._t_cursor.start(self.ocultar_ms)
        self.update()

    def alternar_ferramenta(self, nome: str) -> None:
        self.definir_ferramenta("cursor" if self.ferramenta == nome else nome)

    def definir_cor(self, cor: str) -> None:
        self.cor = cor
        if self.ferramenta not in ("caneta", "marca_texto"):
            self.definir_ferramenta("caneta")
        self.barra.sincronizar()
        self._atualizar_cursor()

    def desenhando(self) -> bool:
        return self.ferramenta in ("caneta", "marca_texto")

    def limpar_desenhos(self) -> None:
        self.tracos.pop(self.atual, None)
        self._invalidar_tracos()
        self.update()

    # ---------------------------------------------------------------- dots and toolbar
    def _posicionar_controles(self) -> None:
        d = self.pontos
        d.move(16, self.height() - 16 - d.height())
        self.barra.adjustSize()
        h = self.barra.height()
        self.recipiente.setFixedHeight(h)
        self.recipiente.move(d.x() + d.width() + 8, d.y() + (d.height() - h) // 2)
        if self.barra_aberta:
            self.recipiente.setFixedWidth(self.barra.width())

    def _animar(self, anim: QVariantAnimation, de: float, para: float) -> None:
        anim.stop()
        anim.setDuration(self.animacao_ms)
        anim.setStartValue(float(de))
        anim.setEndValue(float(para))
        if self.animacao_ms <= 0:
            anim.valueChanged.emit(float(para))
            anim.finished.emit()
        else:
            anim.start()

    def mostrar_pontos(self, mostrar: bool) -> None:
        """Makes the three-dot button appear/disappear (with a fade)."""
        if mostrar == self.pontos.isVisible() and (mostrar or self._anim_pontos.state() == QVariantAnimation.Stopped):
            if mostrar:
                self._posicionar_controles()
            return
        self._posicionar_controles()
        if mostrar:
            self.pontos.show()
            self.pontos.raise_()
        self._animar(self._anim_pontos, self._ef_pontos.opacity(), 1.0 if mostrar else 0.0)

    def _fim_anim_pontos(self) -> None:
        if self._ef_pontos.opacity() <= 0.01:
            self.pontos.hide()

    def sobre_controles(self, sobre: bool) -> None:
        """The mouse entered/left the dots button or the bar: there the laser disappears (the window does not receive
        the mouse movement over them, so the dot would stay "frozen" at the edge)."""
        self._sobre_controles = sobre
        if sobre:
            self._rastro.clear()
            self._t_barra.stop()                           # came back over the bar/dots: does not close
            self._t_cursor.start(self.ocultar_ms)
        elif self.barra_aberta:
            self._t_barra.start(ESCONDER_BARRA_MS)         # left: closes in a moment (gives time to go from the dots to the bar)
        self._atualizar_laser()

    def _fechar_barra_por_ausencia(self) -> None:
        """The mouse left the bar: it closes (animated) and, if the mouse is not in the corner, the dots disappear too."""
        if self._sobre_controles:
            return
        self.abrir_barra(False)
        canto = QRect(0, self.height() - ZONA_CANTO_PX, ZONA_CANTO_PX, ZONA_CANTO_PX)
        if self.mouse is None or not canto.contains(self.mouse.toPoint()):
            self.mostrar_pontos(False)

    def alternar_barra(self) -> None:
        self.abrir_barra(not self.barra_aberta)

    def abrir_barra(self, abrir: bool) -> None:
        """Opens/closes the toolbar with a smooth animation (grows from the button)."""
        if abrir == self.barra_aberta:
            return
        self.barra_aberta = abrir
        self._t_barra.stop()
        self.barra.sincronizar()
        self._posicionar_controles()
        if abrir:
            self.recipiente.setFixedWidth(1 if self.animacao_ms else self.barra.width())
            self.recipiente.show()
            self.recipiente.raise_()
            if not self._sobre_controles:                   # (opened by keyboard/test, without the mouse over it)
                self._t_barra.start(ESCONDER_BARRA_MS * 8)
        self._animar(self._anim_barra, 0.0 if abrir else 1.0, 1.0 if abrir else 0.0)

    def _passo_anim_barra(self, v) -> None:
        v = float(v)
        self.recipiente.setFixedWidth(max(1, int(self.barra.width() * v)))
        self._ef_barra.setOpacity(v)

    def _fim_anim_barra(self) -> None:
        if not self.barra_aberta:
            self.recipiente.hide()

    # ---------------------------------------------------------------- navigation
    @property
    def total(self) -> int:
        return len(self.doc.apres.slides)

    def _visiveis(self) -> list[int]:
        """Slides shown in the presentation (the hidden ones are skipped; all of them if every one is hidden)."""
        vis = [k for k, s in enumerate(self.doc.apres.slides) if not s.oculto]
        return vis or list(range(self.total))

    @property
    def slide(self):
        return self.doc.apres.slides[self.atual]

    @property
    def cliques(self) -> int:
        """Animation clicks of the current slide."""
        return A.numero_de_cliques(self.slide)

    @property
    def animando(self) -> bool:
        return self._anim_inicio is not None

    def ir_para(self, i: int, etapa: int = 0) -> None:
        """Goes to slide `i` showing it at `etapa` (0 = as it starts; -1 = complete, after the last click)."""
        i = max(0, min(i, self.total - 1))
        n = A.numero_de_cliques(self.doc.apres.slides[i])
        etapa_final = n if etapa < 0 else max(0, min(etapa, n))
        if i != self.atual or self.fim or etapa_final != self.etapa:
            self._parar_animacao()
            self.atual, self.fim, self.etapa = i, False, etapa_final
            self._cache = None
            self._tracando = None
            if etapa == 0:
                self._tocar_etapa(0)
            self.update()

    def proximo(self) -> None:
        if self.fim:
            self.sair()
        elif self.animando:
            self._parar_animacao()                 # a click during the effect finishes it at once
        elif self.etapa < self.cliques:
            self.etapa += 1
            self._cache = None
            self._tocar_etapa(self.etapa)
            self.update()
        elif (seguinte := next((k for k in self._visiveis() if k > self.atual), None)) is None:
            self.fim = True
            self._cache = None
            self.update()
        else:
            self.ir_para(seguinte)

    def anterior(self) -> None:
        if self.fim:
            self.fim = False
            self._cache = None
            self.update()
        elif self.etapa > 0:
            self._parar_animacao()
            self.etapa -= 1
            self._cache = None
            self.update()
        else:
            anterior = next((k for k in reversed(self._visiveis()) if k < self.atual), None)
            if anterior is not None:
                self.ir_para(anterior, etapa=-1)

    # ------------------------------------------------------------------ animations
    def _tocar_etapa(self, etapa: int) -> None:
        """Starts the effects of `etapa` of the current slide (if any has a duration)."""
        self._parar_animacao()
        if A.duracao_da_etapa(self.slide, etapa) > 0:
            self._anim_inicio = time.monotonic()
            self._t_anim.start()

    def _parar_animacao(self) -> None:
        if self._anim_inicio is not None:
            self._anim_inicio = None
            self._t_anim.stop()
            self.update()

    def _passo_animacao(self) -> None:
        if self._anim_inicio is None:
            self._t_anim.stop()
            return
        if time.monotonic() - self._anim_inicio >= A.duracao_da_etapa(self.slide, self.etapa):
            self._parar_animacao()
        self.update()

    def aspectos_agora(self) -> dict:
        """How each animated object of the current slide looks right now."""
        a = self.doc.apres
        if self._anim_inicio is not None:
            return A.aspectos_no_instante(self.slide, self.etapa, time.monotonic() - self._anim_inicio,
                                          a.largura, a.altura)
        return A.aspectos_da_etapa(self.slide, self.etapa)

    def _ao_quadro_gif(self, caminho: str) -> None:
        """An animated GIF of the current slide changed frame: redraws the page."""
        if self.fim or self._saindo:
            return
        a = self.doc.apres
        atras = a.mestre_de(self.slide)
        objs = self.slide.objetos + (atras.objetos if atras is not None else [])
        if any(o.tipo == "imagem" and o.props.get("arquivo") == caminho for o in objs):
            self._cache = None
            self.update()

    def _ao_slide_mudar(self, _slide) -> None:
        self._cache = None            # the text of some slide finished rendering
        self.update()

    # ------------------------------------------------------------------ desenho
    def _escala_e_deslocamento(self) -> tuple[float, float, float]:
        a = self.doc.apres
        s = min(self.width() / a.largura, self.height() / a.altura)
        return s, (self.width() - a.largura * s) / 2, (self.height() - a.altura * s) / 2

    def _para_slide(self, pos: QPointF) -> tuple[float, float]:
        s, ox, oy = self._escala_e_deslocamento()
        return (pos.x() - ox) / s, (pos.y() - oy) / s

    def _renderizar(self) -> QPixmap:
        a = self.doc.apres
        dpr = self.devicePixelRatioF()
        pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
        pm.setDevicePixelRatio(dpr)
        pm.fill(Qt.black)
        p = QPainter(pm)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        s, ox, oy = self._escala_e_deslocamento()
        p.translate(ox, oy)
        p.scale(s, s)
        p.setClipRect(QRectF(0, 0, a.largura, a.altura))
        pintar_pagina(p, a, a.slides[self.atual], A.aspectos_da_etapa(a.slides[self.atual], self.etapa))
        p.end()
        return pm

    def _pintar_animando(self, p: QPainter) -> None:
        """A frame of the running effect (drawn directly, not stored)."""
        a = self.doc.apres
        p.fillRect(self.rect(), Qt.black)
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        s, ox, oy = self._escala_e_deslocamento()
        p.translate(ox, oy)
        p.scale(s, s)
        p.setClipRect(QRectF(0, 0, a.largura, a.altura), Qt.IntersectClip)
        pintar_pagina(p, a, self.slide, self.aspectos_agora())
        p.restore()

    def paintEvent(self, ev) -> None:
        p = QPainter(self)
        p.setClipRect(ev.rect())             # only paints the region that needs it (the laser changes little of the screen)
        if self.fim:
            p.fillRect(self.rect(), Qt.black)
            f = QFont("Arial")
            f.setPixelSize(max(14, self.height() // 22))
            p.setFont(f)
            p.setPen(QColor("#b0b0b0"))
            p.drawText(self.rect(), int(Qt.AlignCenter), tr("Fim da apresentação\nClique para sair"))
            return
        if self.animando:
            self._pintar_animando(p)
        else:
            chave = (self.atual, self.etapa, self.width(), self.height(), self.devicePixelRatioF())
            if self._cache is None or self._cache_chave != chave:
                self._cache, self._cache_chave = self._renderizar(), chave
            p.drawPixmap(0, 0, self._cache)
        self._pintar_tracos(p)
        self._pintar_rastro(p)
        if self.laser_visivel() and self.mouse is not None:
            self._desenhar_laser(p, self.mouse)

    def _pintar_rastro(self, p: QPainter) -> None:
        """Laser trail: a red line that fades behind the pointer."""
        agora = time.monotonic()
        pts = [(q, t) for q, t in self._rastro if agora - t < DURACAO_RASTRO_S]
        if len(pts) < 2:
            return
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        for (q1, t1), (q2, _t2) in zip(pts, pts[1:]):
            idade = (agora - t1) / DURACAO_RASTRO_S                    # 0 = novo, 1 = quase sumindo
            cor = QColor(255, 40, 40, int(210 * (1 - idade)))
            pen = QPen(cor, 1.5 + 5.0 * (1 - idade))
            pen.setCapStyle(Qt.RoundCap)
            p.setPen(pen)
            p.drawLine(q1, q2)
        p.restore()

    def _passo_rastro(self) -> None:
        agora = time.monotonic()
        self._rastro = [(q, t) for q, t in self._rastro if agora - t < DURACAO_RASTRO_S]
        if not self._rastro:
            self._t_rastro.stop()
        self._atualizar_laser()

    def _regiao_do_laser(self) -> QRect:
        """Rectangle around the trail and the laser dot (with room for the glow)."""
        pts = [q for q, _t in self._rastro]
        if self.laser_visivel() and self.mouse is not None:
            pts.append(self.mouse)
        if not pts:
            return QRect()
        m = int(RAIO_LASER_PX * 2.6) + 8
        xs, ys = [q.x() for q in pts], [q.y() for q in pts]
        return QRect(int(min(xs)) - m, int(min(ys)) - m, int(max(xs) - min(xs)) + 2 * m, int(max(ys) - min(ys)) + 2 * m)

    def _atualizar_laser(self) -> None:
        """Repaints only the region where the laser was and where it is now."""
        atual = self._regiao_do_laser()
        total = atual.united(self._regiao_laser) if not self._regiao_laser.isNull() else atual
        self._regiao_laser = atual
        if total.isNull():
            self.update()
        else:
            self.update(total)

    @staticmethod
    def _pintar_um_traco(p: QPainter, t: Traco) -> None:
        """A stroke: a single path with round ends (the highlighter too: no square ends and no
        darkening where the stroke crosses itself). A tap without dragging becomes a circle."""
        cor = QColor(t.cor)
        if t.marca_texto:
            cor.setAlpha(105)
        if len(t.pontos) == 1:
            x, y = t.pontos[0]
            p.setPen(Qt.NoPen)
            p.setBrush(cor)
            p.drawEllipse(QPointF(x, y), t.largura / 2, t.largura / 2)
            return
        pen = QPen(cor, t.largura)
        pen.setCapStyle(Qt.RoundCap)
        pen.setJoinStyle(Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        caminho = QPainterPath(QPointF(*t.pontos[0]))
        for x, y in t.pontos[1:]:
            caminho.lineTo(x, y)
        p.drawPath(caminho)

    def _transformar_para_slide(self, p: QPainter) -> None:
        a = self.doc.apres
        s, ox, oy = self._escala_e_deslocamento()
        p.translate(ox, oy)
        p.scale(s, s)
        p.setClipRect(QRectF(0, 0, a.largura, a.altura))

    def _camada_tracos(self) -> QPixmap | None:
        """The slide's finished strokes, drawn only once on a transparent image (keeps live drawing
        smooth: at each movement only the current stroke is redrawn)."""
        feitos = [t for t in self.tracos.get(self.atual, []) if t is not self._tracando]
        if not feitos:
            return None
        chave = (self.atual, self.width(), self.height(), self.devicePixelRatioF(), self._versao_tracos)
        if self._camada is None or self._camada_chave != chave:
            dpr = self.devicePixelRatioF()
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)
            q = QPainter(pm)
            q.setRenderHint(QPainter.Antialiasing)
            self._transformar_para_slide(q)
            for t in feitos:
                self._pintar_um_traco(q, t)
            q.end()
            self._camada, self._camada_chave = pm, chave
        return self._camada

    def _pintar_tracos(self, p: QPainter) -> None:
        camada = self._camada_tracos()
        if camada is not None:
            p.drawPixmap(0, 0, camada)
        if self._tracando is not None:
            p.save()
            p.setRenderHint(QPainter.Antialiasing)
            self._transformar_para_slide(p)
            self._pintar_um_traco(p, self._tracando)
            p.restore()

    def _invalidar_tracos(self) -> None:
        self._versao_tracos += 1
        self._camada = None

    def _regiao_do_traco(self, t: Traco, ultimos: int = 3) -> QRect:
        """Screen region of the last points of the stroke (to repaint only what changed)."""
        s, ox, oy = self._escala_e_deslocamento()
        pts = t.pontos[-ultimos:]
        xs, ys = [ox + x * s for x, _ in pts], [oy + y * s for _, y in pts]
        m = int(t.largura * s / 2) + 4
        return QRect(int(min(xs)) - m, int(min(ys)) - m, int(max(xs) - min(xs)) + 2 * m, int(max(ys) - min(ys)) + 2 * m)

    def laser_visivel(self) -> bool:
        return (self.laser_fixo or self.laser_botao) and not self._sobre_controles

    @staticmethod
    def _desenhar_laser(p: QPainter, pos: QPointF) -> None:
        brilho = QRadialGradient(pos, RAIO_LASER_PX * 2.6)
        brilho.setColorAt(0.0, QColor(255, 40, 40, 200))
        brilho.setColorAt(0.4, QColor(255, 40, 40, 90))
        brilho.setColorAt(1.0, QColor(255, 40, 40, 0))
        p.setPen(Qt.NoPen)
        p.setBrush(brilho)
        p.drawEllipse(pos, RAIO_LASER_PX * 2.6, RAIO_LASER_PX * 2.6)
        p.setBrush(QColor(255, 30, 30))
        p.drawEllipse(pos, RAIO_LASER_PX * 0.55, RAIO_LASER_PX * 0.55)

    # ------------------------------------------------------------------ cursor e barra
    def _cursor_da_ferramenta(self) -> QCursor | None:
        """Tool's own cursor: circle of the stroke color (pen/highlighter), hollow circle
        (eraser), none (laser: the red dot is the cursor). None = the normal system cursor."""
        f = self.ferramenta
        if f == "laser":
            return QCursor(Qt.BlankCursor)
        if f not in ("caneta", "marca_texto", "borracha"):
            return None
        s, _ox, _oy = self._escala_e_deslocamento()
        if f == "borracha":
            d = int(RAIO_BORRACHA_PX * 2)
        elif f == "marca_texto":
            d = max(14, int(LARGURA_MARCA_TEXTO * s))
        else:
            d = max(4, int(round(LARGURA_CANETA * s)))        # exactly the stroke thickness on screen
        lado = d + 6
        pm = QPixmap(lado, lado)
        pm.fill(Qt.transparent)
        q = QPainter(pm)
        q.setRenderHint(QPainter.Antialiasing)
        centro = QPointF(lado / 2, lado / 2)
        if f == "borracha":
            q.setPen(QPen(QColor(30, 30, 30, 230), 3))
            q.setBrush(Qt.NoBrush)
            q.drawEllipse(centro, d / 2, d / 2)
            q.setPen(QPen(QColor(255, 255, 255, 240), 1.5))
            q.drawEllipse(centro, d / 2, d / 2)
        else:
            cor = QColor(self.cor)
            cor.setAlpha(150 if f == "marca_texto" else 255)
            q.setPen(QPen(QColor(255, 255, 255, 230) if self.cor != "#ffffff" else QColor(90, 90, 90), 1.0))
            q.setBrush(cor)
            q.drawEllipse(centro, d / 2, d / 2)
        q.end()
        return QCursor(pm, lado // 2, lado // 2)

    def _aplicar_cursor(self, chave: tuple, fabrica) -> None:
        """Sets cursor `chave` (only if it changed; cursors already created are kept)."""
        if chave == self._cursor_aplicado:
            return
        self._cursor_aplicado = chave
        if chave == ("normal",):
            self.unsetCursor()
            return
        c = self._cursores.get(chave)
        if c is None:
            c = self._cursores[chave] = fabrica()
        self.setCursor(c)

    def _atualizar_cursor(self) -> None:
        if self.laser_botao:
            self._aplicar_cursor(("branco",), lambda: QCursor(Qt.BlankCursor))
            return
        f = self.ferramenta
        if f == "laser":
            self._aplicar_cursor(("branco",), lambda: QCursor(Qt.BlankCursor))
        elif f in ("caneta", "marca_texto", "borracha"):
            s, _ox, _oy = self._escala_e_deslocamento()
            self._aplicar_cursor((f, self.cor, round(s, 2)), self._cursor_da_ferramenta)
        else:
            self._aplicar_cursor(("normal",), lambda: None)

    def _agendar_ocultar_cursor(self) -> None:
        self._atualizar_cursor()
        self._t_cursor.start(self.ocultar_ms)

    def _pontinhos_no_canto(self, pos: QPointF) -> None:
        """The three dots only appear when the mouse passes over the bottom-left corner; leaving it they disappear
        (unless the bar is open or the mouse is over them)."""
        canto = QRect(0, self.height() - ZONA_CANTO_PX, ZONA_CANTO_PX, ZONA_CANTO_PX)
        if canto.contains(pos.toPoint()):
            self.mostrar_pontos(True)
        elif not self.barra_aberta and not self._sobre_controles:
            self.mostrar_pontos(False)

    def _esconder_cursor(self) -> None:
        """The mouse stopped: hides the cursor (if it is the normal one) and the three dots, unless the bar is in use."""
        if self.barra_aberta or self.pontos.underMouse():
            self._t_cursor.start(self.ocultar_ms)
            return
        self.mostrar_pontos(False)
        if self.ferramenta == "cursor" and not self.laser_botao:
            self._aplicar_cursor(("branco",), lambda: QCursor(Qt.BlankCursor))

    # ------------------------------------------------------------------ desenhar / apagar
    def _comecar_traco(self, pos: QPointF) -> None:
        marca = self.ferramenta == "marca_texto"
        t = Traco(self.cor if not (marca and self.cor == "#ffffff") else "#fdd835",
                  LARGURA_MARCA_TEXTO if marca else LARGURA_CANETA, marca, [self._para_slide(pos)])
        self.tracos.setdefault(self.atual, []).append(t)
        self._tracando = t
        self._camada = None

    def _apagar_em(self, pos: QPointF) -> None:
        """Eraser: removes only the pieces of the strokes inside the circle (the strokes are cut)."""
        a = self._ultimo_apagar
        self._ultimo_apagar = pos
        pontos = [pos]
        if a is not None:                          # fills the path between two positions (fast mouse)
            d = math.hypot(pos.x() - a.x(), pos.y() - a.y())
            n = int(d / (RAIO_BORRACHA_PX / 2))
            pontos = [QPointF(a.x() + (pos.x() - a.x()) * k / (n + 1), a.y() + (pos.y() - a.y()) * k / (n + 1))
                      for k in range(1, n + 1)] + [pos]
        s, _ox, _oy = self._escala_e_deslocamento()
        raio = RAIO_BORRACHA_PX / s
        centros = [self._para_slide(q) for q in pontos]
        lista = self.tracos.get(self.atual, [])
        novos: list[Traco] = []
        mudou = False
        for t in lista:
            densos = _amostra(t.pontos, passo=max(1.0, raio / 3))
            dentro = [any(math.hypot(x - cx, y - cy) <= raio for cx, cy in centros) for x, y in densos]
            if not any(dentro):
                novos.append(t)
                continue
            mudou = True
            trecho: list[tuple[float, float]] = []
            for ponto, apagado in zip(densos, dentro):
                if apagado:
                    if trecho:
                        novos.append(Traco(t.cor, t.largura, t.marca_texto, trecho))
                    trecho = []
                else:
                    trecho.append(ponto)
            if trecho:
                novos.append(Traco(t.cor, t.largura, t.marca_texto, trecho))
        if mudou:
            self.tracos[self.atual] = novos
            self._invalidar_tracos()
            self.update()

    # ------------------------------------------------------------------- eventos
    def keyPressEvent(self, ev) -> None:
        k = ev.key()
        if k == Qt.Key_Escape:
            if self.ferramenta != "cursor":
                self.definir_ferramenta("cursor")
            else:
                self.sair()
        elif k == Qt.Key_Q:
            self.sair()
        elif k in (Qt.Key_Right, Qt.Key_Down, Qt.Key_PageDown, Qt.Key_Space, Qt.Key_Return,
                   Qt.Key_Enter, Qt.Key_N):
            self.proximo()
        elif k in (Qt.Key_Left, Qt.Key_Up, Qt.Key_PageUp, Qt.Key_Backspace, Qt.Key_P):
            self.anterior()
        elif k == Qt.Key_Home:
            self.ir_para(self._visiveis()[0])
        elif k == Qt.Key_End:
            self.ir_para(self._visiveis()[-1])
        elif k == Qt.Key_L:
            self.alternar_ferramenta("laser")
        elif k == Qt.Key_D:
            self.alternar_ferramenta("caneta")
        elif k == Qt.Key_H:
            self.alternar_ferramenta("marca_texto")
        elif k == Qt.Key_E:
            self.alternar_ferramenta("borracha")
        elif k == Qt.Key_C:
            self.limpar_desenhos()
        else:
            super().keyPressEvent(ev)

    def mousePressEvent(self, ev) -> None:
        if ev.button() == Qt.RightButton:
            self.laser_botao = True
            self.mouse = ev.position()
            self._atualizar_cursor()
            self._atualizar_laser()
        elif ev.button() == Qt.LeftButton:
            if self.fim:
                self.proximo()
            elif self.desenhando():
                self._comecar_traco(ev.position())
                self.update()
            elif self.ferramenta == "borracha":
                self._ultimo_apagar = None
                self._apagar_em(ev.position())
            else:
                self.proximo()                      # (also with the laser on: it is only a pointer, the click moves the slide forward)

    def mouseReleaseEvent(self, ev) -> None:
        if ev.button() == Qt.RightButton:
            self.laser_botao = False
            self._atualizar_cursor()
            self._atualizar_laser()
        elif ev.button() == Qt.LeftButton:
            if self._tracando is not None:
                self._tracando = None
                self._invalidar_tracos()          # the finished stroke goes into the layer of finished strokes
                self.update()
            self._ultimo_apagar = None

    def mouseMoveEvent(self, ev) -> None:
        self.mouse = ev.position()
        if self._tracando is not None and ev.buttons() & Qt.LeftButton:
            novo = self._para_slide(ev.position())
            ult = self._tracando.pontos[-1]
            if math.hypot(novo[0] - ult[0], novo[1] - ult[1]) >= MIN_DIST_PONTO_SLIDE:     # ignora pontos colados
                self._tracando.pontos.append(novo)
                self.update(self._regiao_do_traco(self._tracando))
        elif self.ferramenta == "borracha" and ev.buttons() & Qt.LeftButton:
            self._apagar_em(ev.position())
        elif self.laser_visivel():
            pos = ev.position()
            if (not self._rastro or math.hypot(pos.x() - self._rastro[-1][0].x(), pos.y() - self._rastro[-1][0].y())
                    >= DISTANCIA_MIN_RASTRO_PX):
                self._rastro.append((pos, time.monotonic()))
            if not self._t_rastro.isActive():
                self._t_rastro.start()
            self._atualizar_laser()
        self._agendar_ocultar_cursor()
        self._pontinhos_no_canto(ev.position())

    def wheelEvent(self, ev) -> None:
        if ev.angleDelta().y() < 0:
            self.proximo()
        elif ev.angleDelta().y() > 0:
            self.anterior()

    def resizeEvent(self, ev) -> None:
        self._cache = None
        self._invalidar_tracos()
        self._posicionar_controles()
        self._atualizar_cursor()
        super().resizeEvent(ev)

    def closeEvent(self, ev) -> None:
        self.sair()
        super().closeEvent(ev)


def _amostra(pontos: list[tuple[float, float]], passo: float = 6.0) -> list[tuple[float, float]]:
    """Stroke points with the long pieces subdivided (so the eraser finds strokes made of long segments)."""
    if len(pontos) < 2:
        return list(pontos)
    saida = [pontos[0]]
    for (x1, y1), (x2, y2) in zip(pontos, pontos[1:]):
        n = max(1, int(math.hypot(x2 - x1, y2 - y1) / passo))
        saida += [(x1 + (x2 - x1) * k / n, y1 + (y2 - y1) * k / n) for k in range(1, n + 1)]
    return saida
