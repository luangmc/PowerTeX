"""Service that renders the text boxes with LaTeX in the background.

Flow: the interface calls `consultar(obj)` (fast, never blocks):
  - if the SVG of this version of the text already exists, returns it at once;
  - otherwise schedules the compilation (waiting a few ms, joining several
    requests into a single batch) and returns None. When it finishes, emits `pronto`.
Meanwhile, `melhor(obj)` returns the object's last known SVG (so the text
does not flicker or disappear during recompilation).
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, QThreadPool, QTimer, Signal
from PySide6.QtSvg import QSvgRenderer

from . import editor_texto
from . import latex_render as L
from . import tabela
from . import texto_rico as T
from .config import pasta_dados
from .modelo import K_MIN, Objeto, ajuste_de, altura_do_texto, largura_do_texto
from .idioma import tr

ESPERA_MS = 60            # short wait before compiling (joins requests of the same moment)
ESPERA_ARRASTO_MS = 300   # while dragging/resizing: waits longer, as the request changes at every movement
TENTATIVAS_AJUSTE = 5     # how many times the "shrink text" fitting refines the scale by checking with LaTeX


@dataclass
class Info:
    caminho: Path
    w: float
    h: float
    _renderer: QSvgRenderer | None = field(default=None, repr=False)

    def renderer(self) -> QSvgRenderer:
        if self._renderer is None:
            self._renderer = QSvgRenderer(str(self.caminho))
        return self._renderer


class _Lote(QRunnable):
    """Compiles a batch of fragments in a background thread."""

    class _Sinais(QObject):
        terminou = Signal(object)   # list of (key, result)

    def __init__(self, itens: list[tuple[str, str, float]], obsoletas: set) -> None:
        super().__init__()
        self.itens = itens                 # (chave, corpo, largura)
        self.obsoletas = obsoletas         # keys nobody wants anymore (the service's set, shared)
        self.sinais = _Lote._Sinais()
        self.setAutoDelete(False)

    def run(self) -> None:
        # the queue may have waited while the user kept changing things: what was already replaced is not compiled
        validos = [it for it in self.itens if it[0] not in self.obsoletas]
        try:
            res = L.render_lote([(corpo, w) for _, corpo, w in validos]) if validos else []
        except Exception as e:  # never let the thread die silently
            res = [L.LatexError(tr("Falha inesperada: {e}", e=e))] * len(validos)
        por_chave = {it[0]: r for it, r in zip(validos, res)}
        try:
            self.sinais.terminou.emit([(chave, por_chave.get(chave)) for chave, _, _ in self.itens])   # None = descartada
        except RuntimeError:            # the program closed while this was compiling: nobody to tell
            pass


class ServicoTexto(QObject):
    pronto = Signal(str)   # key that became ready (or failed)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._prontos: dict[str, Info] = {}
        self._erros: dict[str, str] = {}
        self._ultimo: dict[str, Info] = {}          # object id -> last known SVG
        self._pendentes: dict[str, tuple[str, float]] = {}   # chave -> (corpo, largura)
        self._em_andamento: set[str] = set()
        self._memo: dict[str, tuple] = {}  # id -> (signature, key, body, w, scale, fitting context)
        # "shrink text to fit" fitting: scale chosen for each request (text + width + height)
        self._k_fixo: dict[str, float] = self._ler_escalas()   # confirmed by LaTeX (kept on disk)
        self._k_prev: dict[str, float] = {}                    # only estimated by Qt
        self._tentativas: dict[str, int] = {}
        self._ver: dict[str, tuple] = {}            # key -> context, to check the height when it is ready
        self._conferidos: set[str] = set()
        self._versao = 0                            # changes when a scale is refined (invalidates the memoization)
        self._pedido_do_objeto: dict[str, str] = {}  # object id -> key of its last request
        self._donos: dict[str, set[str]] = {}        # key -> ids of the objects that want it
        self._obsoletas: set[str] = set()            # keys replaced before compiling (the thread skips them)
        self._lotes: list[_Lote] = []
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(2)
        self._timer = QTimer(self, singleShot=True, interval=ESPERA_MS)
        self._timer.timeout.connect(self._disparar)

    # ------------------------------------------------------------- consultas
    # ---------------------------------------------------- scales of the "reduzir" fitting
    @staticmethod
    def _arquivo_escalas() -> Path:
        pasta = pasta_dados() / "cache"
        pasta.mkdir(parents=True, exist_ok=True)
        return pasta / "escalas.json"

    def _ler_escalas(self) -> dict[str, float]:
        try:
            d = json.loads(self._arquivo_escalas().read_text(encoding="utf-8"))
            return {k: float(v) for k, v in d.items()}
        except (OSError, ValueError, AttributeError):
            return {}

    def _gravar_escalas(self) -> None:
        try:
            if len(self._k_fixo) > 2000:                 # does not let the file grow forever
                for k in list(self._k_fixo)[:500]:
                    del self._k_fixo[k]
            self._arquivo_escalas().write_text(json.dumps(self._k_fixo), encoding="utf-8")
        except OSError:
            pass

    @staticmethod
    def _id_pedido(o: Objeto, w: float, altura: float) -> str:
        return hashlib.sha1(repr((round(w, 2), round(altura, 2), o.props)).encode("utf-8")).hexdigest()[:20]

    def _escolher_escala(self, o: Objeto, w: float):
        """(scale, context) of the object. Context = (request id, available height) or None."""
        if ajuste_de(o) != "reduzir" or T.esta_vazio(o.props["paragrafos"]):
            return 1.0, None
        altura = altura_do_texto(o)
        pid = self._id_pedido(o, w, altura)
        k = self._k_fixo.get(pid) or self._k_prev.get(pid)
        if k is None:
            k = editor_texto.escala_para_caber(o.props, w, altura)      # instant estimate (Qt)
            if len(self._k_prev) > 400:
                self._k_prev.pop(next(iter(self._k_prev)))
            self._k_prev[pid] = k
        return k, (pid, altura)

    def _preparar(self, o: Objeto) -> tuple[str, str, float]:
        """(key, LaTeX body, width) of the object, memoized."""
        assinatura = (o.w, o.h, repr(o.props), o.tipo, self._versao)
        m = self._memo.get(o.id)
        if m and m[0] == assinatura:
            return m[1], m[2], m[3]
        w = largura_do_texto(o)          # text box: the whole width; shape: without the margins
        k, ctx = self._escolher_escala(o, w)
        corpo = T.latex_corpo(o.props, w, k)
        chave = L.chave_de(corpo, w)
        self._memo[o.id] = (assinatura, chave, corpo, w, k, ctx)
        return chave, corpo, w

    def invalidar(self) -> None:
        """Forgets the memoized LaTeX of every object (e.g. a font got installed: its fontspec command changes)."""
        self._versao += 1

    def escala(self, o: Objeto) -> float:
        """Scale (1.0 = normal size) at which the object's text is laid out ("reduzir" fitting)."""
        self._preparar(o)
        return self._memo[o.id][4]

    def _conferir(self, chave: str, info: "Info", ctx: tuple) -> None:
        """Did the shrunk text end up taller than the space? Then it shrinks a little more and compiles again."""
        if chave in self._conferidos:
            return
        self._conferidos.add(chave)
        o, pid, altura, k, w = ctx
        if info.h <= altura + 0.6:
            if self._k_fixo.get(pid) != k:
                self._k_fixo[pid] = k              # confirmed: remembers it for the next time the project opens
                self._gravar_escalas()
            return
        tent = self._tentativas.get(pid, 0)
        if k <= K_MIN * 1.02 or tent >= TENTATIVAS_AJUSTE:
            return
        self._tentativas[pid] = tent + 1
        novo = max(K_MIN, round(k * min(0.985, max(0.8, (altura / info.h) ** 0.5)), 3))
        self._k_prev[pid] = novo
        self._k_fixo.pop(pid, None)
        self._versao += 1
        corpo = T.latex_corpo(o.props, w, novo)
        nova = L.chave_de(corpo, w)
        if nova not in self._prontos and nova not in self._pendentes and nova not in self._em_andamento:
            self._pendentes[nova] = (corpo, w)
            self._ver[nova] = (o, pid, altura, novo, w)
            self._timer.start(ESPERA_MS)

    def chave(self, o: Objeto) -> str:
        return self._preparar(o)[0]

    def exato(self, o: Objeto) -> Info | None:
        """Only the result that matches EXACTLY the current state (never an old one)."""
        if T.esta_vazio(o.props["paragrafos"]):
            return None
        return self._prontos.get(self._preparar(o)[0])

    def aquecer(self) -> None:
        """Compiles some fragment in the background when the program opens: so the 1st
        real rendering already finds MiKTeX "warm" (files in the disk cache)."""
        corpo = T.latex_corpo(T.props_texto_padrao("aquecendo"), 200.0)
        self._pendentes[L.chave_de(corpo, 200.0)] = (corpo, 200.0)
        self._timer.start(ESPERA_MS)

    def consultar(self, o: Objeto, espera_ms: int | None = None) -> Info | None:
        """Exact result for the current state of the object, or None (and schedules it).

        `espera_ms`: waiting time before compiling (to join consecutive requests);
        the default is short, and whoever changes the text continuously (dragging) asks for more."""
        if T.esta_vazio(o.props["paragrafos"]):
            return None
        chave, corpo, w = self._preparar(o)
        self._substituir_pedido(o.id, chave)
        self._obsoletas.discard(chave)                 # (wanted again: e.g. undo)
        info = self._prontos.get(chave)
        if info is None:
            caminho = L.consultar_cache(corpo, w)
            if caminho is not None:
                info = Info(caminho, *L.tamanho_svg(caminho))
                self._prontos[chave] = info
        ctx = self._memo[o.id][5]
        if info is not None:
            self._ultimo[o.id] = info
            if ctx is not None and chave not in self._conferidos:
                self._conferir(chave, info, (o, ctx[0], ctx[1], self._memo[o.id][4], w))
            return info
        if chave not in self._erros and chave not in self._em_andamento:
            novo = chave not in self._pendentes
            self._pendentes[chave] = (corpo, w)
            if ctx is not None:
                self._ver[chave] = (o, ctx[0], ctx[1], self._memo[o.id][4], w)
            # the wait (debounce) only restarts when a NEW request arrives; repeating the question about the
            # same text must not postpone the rendering forever
            if novo or not self._timer.isActive():
                self._timer.start(ESPERA_MS if espera_ms is None else espera_ms)
        return None

    def _substituir_pedido(self, id_obj: str, chave: str) -> None:
        """The object now wants `chave`: if its previous request has not even started compiling and nobody else
        wants it, it is dropped (intermediate versions of a text being changed are not worth the wait)."""
        antiga = self._pedido_do_objeto.get(id_obj)
        if antiga == chave:
            return
        self._pedido_do_objeto[id_obj] = chave
        self._donos.setdefault(chave, set()).add(id_obj)
        if antiga is not None:
            donos = self._donos.get(antiga, set())
            donos.discard(id_obj)
            if not donos:
                self._donos.pop(antiga, None)
                if antiga in self._pendentes:
                    del self._pendentes[antiga]
                    self._ver.pop(antiga, None)
                elif antiga in self._em_andamento:
                    self._obsoletas.add(antiga)

    def melhor(self, o: Objeto) -> Info | None:
        """Exact result if there is one; otherwise the last known (may be outdated)."""
        if T.esta_vazio(o.props["paragrafos"]):
            return None
        return self._prontos.get(self._preparar(o)[0]) or self._ultimo.get(o.id)

    def erro(self, o: Objeto) -> str | None:
        return self._erros.get(self._preparar(o)[0])

    def compilando(self, o: Objeto) -> bool:
        if T.esta_vazio(o.props["paragrafos"]):
            return False
        chave = self._preparar(o)[0]
        return chave in self._pendentes or chave in self._em_andamento

    # ---------------------------------------------------------- compilation
    def _disparar(self) -> None:
        if not self._pendentes:
            return
        itens = [(chave, corpo, w) for chave, (corpo, w) in self._pendentes.items()]
        self._pendentes.clear()
        self._em_andamento.update(chave for chave, _, _ in itens)
        lote = _Lote(itens, self._obsoletas)
        lote.sinais.terminou.connect(self._ao_terminar)
        self._lotes.append(lote)
        self._pool.start(lote)

    def _ao_terminar(self, resultados: list) -> None:
        # first frees ALL the keys: if something fails while processing one, the others (and
        # "ocupado()") must not stay stuck forever
        for chave, _ in resultados:
            self._em_andamento.discard(chave)
            self._donos.pop(chave, None)
        for chave, r in resultados:
            self._obsoletas.discard(chave)
            if r is None:                                   # dropped: nobody wanted it anymore
                continue
            try:
                if isinstance(r, L.LatexError):
                    self._erros[chave] = str(r)
                else:
                    self._prontos[chave] = Info(r.svg_path, *L.tamanho_svg(r.svg_path))
                    ctx = self._ver.pop(chave, None)
                    if ctx is not None:
                        self._conferir(chave, self._prontos[chave], ctx)
            except Exception as e:  # noqa: BLE001 - never block the queue because of a bad result
                self._prontos.pop(chave, None)
                self._erros[chave] = tr("Falha ao processar o resultado do LaTeX: {e}", e=e)
        self._lotes = [lt for lt in self._lotes
                       if any(k in self._em_andamento for k, _, _ in lt.itens)]
        for chave, _ in resultados:
            self.pronto.emit(chave)

    def ocupado(self) -> bool:
        return bool(self._pendentes or self._em_andamento)


def alturas_da_tabela(o: Objeto) -> list[float]:
    """Current height of each row of a table (text already rendered, or the Qt preview)."""
    sv = instancia()

    def altura_texto(cel: Objeto) -> float:
        if T.esta_vazio(cel.props["paragrafos"]):
            return float(cel.props.get("tamanho", 20.0)) * T.ENTRELINHA * len(cel.props["paragrafos"])
        info = sv.exato(cel)
        return info.h if info is not None else editor_texto.altura_previa(cel.props, cel.w)

    return tabela.alturas(o, altura_texto)


_instancia: ServicoTexto | None = None


def instancia() -> ServicoTexto:
    """Single service of the program (a QApplication must exist)."""
    global _instancia
    if _instancia is None:
        _instancia = ServicoTexto()
    return _instancia
