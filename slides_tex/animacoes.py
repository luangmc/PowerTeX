"""Slide animations: elements that appear or disappear on each click.

No Qt. Each slide keeps `Slide.animacoes`, a list in playing order; each animation is a dict:

    {"obj": object id, "tipo": "entrada" (entrance) | "saida" (exit),
     "efeito": "aparecer" (appear) | "esmaecer" (fade) | "deslizar" (slide) | "zoom",
     "direcao": "esquerda" | "direita" | "cima" | "baixo"   (only "deslizar": where it comes from / goes to),
     "inicio": "clique" | "com" | "depois",                 (on click / with previous / after previous)
     "duracao": seconds}

Steps: step 0 is the slide as it looks when it is reached; each click moves one step forward. "com" and
"depois" animations go into the same step as the previous one (the first of the slide, if not "on click", plays by
itself when the slide is reached).
In the PDF each step becomes a page (like Beamer overlays), or only the last one goes in ("complete slide" option).
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from .idioma import N_, tr

TIPOS = ("entrada", "saida")
NOME_TIPO = {"entrada": N_("Entrada"), "saida": N_("Saída")}
EFEITOS = ("aparecer", "esmaecer", "deslizar", "zoom")
NOME_EFEITO = {"aparecer": N_("Aparecer"), "esmaecer": N_("Esmaecer"), "deslizar": N_("Deslizar"), "zoom": N_("Zoom")}
DIRECOES = ("esquerda", "direita", "cima", "baixo")
NOME_DIRECAO_ENTRADA = {"esquerda": N_("da esquerda"), "direita": N_("da direita"), "cima": N_("de cima"), "baixo": N_("de baixo")}
NOME_DIRECAO_SAIDA = {"esquerda": N_("para a esquerda"), "direita": N_("para a direita"), "cima": N_("para cima"),
                      "baixo": N_("para baixo")}
INICIOS = ("clique", "com", "depois")
NOME_INICIO = {"clique": N_("Ao clicar"), "com": N_("Junto com a anterior"), "depois": N_("Depois da anterior")}
DURACAO_PADRAO = 0.5
DURACAO_MAX = 10.0

# PDF export modes
PDF_CLIQUES = "cliques"        # one page per click (like Beamer)
PDF_COMPLETO = "completo"      # only the complete slide (as it looks after the last click)
MODOS_PDF = (PDF_CLIQUES, PDF_COMPLETO)


def nova(obj_id: str, tipo: str = "entrada", efeito: str = "esmaecer", inicio: str = "clique",
         direcao: str = "esquerda", duracao: float = DURACAO_PADRAO) -> dict:
    return {"obj": obj_id, "tipo": tipo, "efeito": efeito, "direcao": direcao, "inicio": inicio,
            "duracao": float(duracao)}


def normalizar(a: dict) -> dict | None:
    """Animation read from a file (maybe written by hand): fills in what is missing and drops what makes no sense.
    None if it does not even say the object."""
    if not isinstance(a, dict) or not a.get("obj"):
        return None
    try:
        dur = float(a.get("duracao", DURACAO_PADRAO))
    except (TypeError, ValueError):
        dur = DURACAO_PADRAO
    return {"obj": str(a["obj"]),
            "tipo": a.get("tipo") if a.get("tipo") in TIPOS else "entrada",
            "efeito": a.get("efeito") if a.get("efeito") in EFEITOS else "aparecer",
            "direcao": a.get("direcao") if a.get("direcao") in DIRECOES else "esquerda",
            "inicio": a.get("inicio") if a.get("inicio") in INICIOS else "clique",
            "duracao": max(0.0, min(DURACAO_MAX, dur))}


def de_lista(lista) -> list[dict]:
    return [n for n in (normalizar(a) for a in (lista or [])) if n is not None]


def validas(slide) -> list[dict]:
    """The slide's animations whose object still exists (a deleted object leaves its animation "dormant": if the
    deletion is undone, it comes back)."""
    ids = {o.id for o in slide.objetos}
    return [a for a in getattr(slide, "animacoes", None) or [] if a.get("obj") in ids]


def para_salvar(slide) -> list[dict]:
    return [dict(a) for a in validas(slide)]


def remapear(animacoes: list[dict], mapa: dict[str, str]) -> list[dict]:
    """Copy of the animations with the object ids swapped (a duplicated/pasted slide gets new ids)."""
    return [{**a, "obj": mapa[a["obj"]]} for a in animacoes if a.get("obj") in mapa]


def duracao(a: dict) -> float:
    return 0.0 if a.get("efeito") == "aparecer" else max(0.0, float(a.get("duracao", DURACAO_PADRAO)))


# ------------------------------------------------------------------- steps
def etapa_de_cada(anims: list[dict]) -> list[int]:
    """Step (0, 1, 2…) in which each animation plays: each "on click" opens a new step."""
    etapa, saida = 0, []
    for a in anims:
        if a.get("inicio", "clique") == "clique":
            etapa += 1
        saida.append(etapa)
    return saida


def numero_de_cliques(slide) -> int:
    """How many clicks the slide needs before moving to the next one."""
    es = etapa_de_cada(validas(slide))
    return max(es) if es else 0


def tem_animacoes(slide) -> bool:
    return bool(validas(slide))


def rotulos(slide) -> dict[str, list[tuple[int, str]]]:
    """To show in the editor: object id -> [(click number, kind)...] (0 = plays by itself when the slide is reached)."""
    anims = validas(slide)
    saida: dict[str, list[tuple[int, str]]] = {}
    for a, e in zip(anims, etapa_de_cada(anims)):
        saida.setdefault(a["obj"], []).append((e, a["tipo"]))
    return saida


def _visivel_antes(anims: list[dict], obj_id: str) -> bool:
    """Visible before any animation? Yes, unless its first animation is an entrance."""
    primeira = next((a for a in anims if a["obj"] == obj_id), None)
    return primeira is None or primeira["tipo"] != "entrada"


def visiveis_na_etapa(slide, etapa: int) -> dict[str, bool]:
    """object id -> visible? after all the animations up to `etapa` (inclusive) are complete.
    Objects without animation are not in the dictionary (they are always visible)."""
    anims = validas(slide)
    estado = {a["obj"]: _visivel_antes(anims, a["obj"]) for a in anims}
    for a, e in zip(anims, etapa_de_cada(anims)):
        if e <= etapa:
            estado[a["obj"]] = a["tipo"] == "entrada"
    return estado


def dono_de(obj_id: str) -> str:
    """Automatic elements tied to an object (the caption "leg:<id>") follow the object's visibility."""
    return obj_id[4:] if obj_id.startswith("leg:") else obj_id


def visivel(estado: dict[str, bool], obj_id: str) -> bool:
    return estado.get(dono_de(obj_id), True)


# ------------------------------------------------------------- timeline
@dataclass
class Trecho:
    """An animation inside the step being played: starts at `inicio` and lasts `duracao` (seconds)."""
    anim: dict
    inicio: float
    duracao: float

    @property
    def fim(self) -> float:
        return self.inicio + self.duracao


def linha_do_tempo(slide, etapa: int) -> list[Trecho]:
    """The animations of `etapa`, with the moment each one starts (in seconds, from the click)."""
    anims = validas(slide)
    trechos: list[Trecho] = []
    for a, e in zip(anims, etapa_de_cada(anims)):
        if e != etapa:
            continue
        if not trechos or a["inicio"] == "clique":
            ini = 0.0
        elif a["inicio"] == "com":
            ini = trechos[-1].inicio
        else:                                  # "depois": when the previous one ends
            ini = trechos[-1].fim
        trechos.append(Trecho(a, ini, duracao(a)))
    return trechos


def duracao_da_etapa(slide, etapa: int) -> float:
    return max((t.fim for t in linha_do_tempo(slide, etapa)), default=0.0)


@dataclass
class Aspecto:
    """How to draw an object at a moment of the animation."""
    opacidade: float = 1.0
    dx: float = 0.0          # offset (pt)
    dy: float = 0.0
    escala: float = 1.0      # around the center of the object

    @property
    def neutro(self) -> bool:
        return self.opacidade >= 1.0 and self.dx == 0 and self.dy == 0 and self.escala == 1.0


def _suave(u: float) -> float:
    """Slowing down at the end (like Qt's OutCubic)."""
    return 1 - (1 - u) ** 3


def _distancia_fora(o, direcao: str, largura: float, altura: float) -> tuple[float, float]:
    """Offset that takes the object out of the slide through side `direcao` (with rotation, uses the box that
    contains it)."""
    r = math.radians(getattr(o, "rotacao", 0.0) or 0.0)
    w = abs(o.w * math.cos(r)) + abs(o.h * math.sin(r))
    h = abs(o.w * math.sin(r)) + abs(o.h * math.cos(r))
    cx, cy = o.x + o.w / 2, o.y + o.h / 2
    if direcao == "esquerda":
        return -(cx + w / 2) - 2, 0.0
    if direcao == "direita":
        return largura - (cx - w / 2) + 2, 0.0
    if direcao == "cima":
        return 0.0, -(cy + h / 2) - 2
    return 0.0, altura - (cy - h / 2) + 2


def aspecto(a: dict, o, u: float, largura: float, altura: float) -> Aspecto | None:
    """Look of object `o` with animation `a` at `u` (0 = start, 1 = end). None = invisible."""
    u = max(0.0, min(1.0, u))
    entrada = a["tipo"] == "entrada"
    ef = a["efeito"]
    if ef == "aparecer":
        return Aspecto() if entrada else None
    if u >= 1:                                   # finished
        return Aspecto() if entrada else None
    if u <= 0 and not entrada:                   # exit that has not moved yet
        return Aspecto()
    if ef == "esmaecer":
        v = u if entrada else 1 - u
        return Aspecto(opacidade=v) if v > 0 else None
    if ef == "zoom":                             # grows from the center (entrance) / shrinks until it disappears (exit)
        k = _suave(u) if entrada else 1 - u * u * u
        return Aspecto(opacidade=min(1.0, k * 1.5), escala=max(0.01, k)) if k > 0 else None
    # slide: comes from outside the slide slowing down (entrance) or leaves through it speeding up (exit)
    fx, fy = _distancia_fora(o, a.get("direcao", "esquerda"), largura, altura)
    falta = 1 - _suave(u) if entrada else u * u * u
    return Aspecto(dx=fx * falta, dy=fy * falta)


def aspectos_no_instante(slide, etapa: int, t: float, largura: float, altura: float,
                         objetos: dict | None = None) -> dict[str, Aspecto | None]:
    """Look of the animated objects `t` seconds after the click that started `etapa`.
    Objects not in the dictionary: normal drawing. Value None = invisible."""
    objetos = objetos if objetos is not None else {o.id: o for o in slide.objetos}
    estado = visiveis_na_etapa(slide, etapa - 1)
    saida: dict[str, Aspecto | None] = {k: (Aspecto() if vis else None) for k, vis in estado.items()}
    for tr in linha_do_tempo(slide, etapa):
        o = objetos.get(tr.anim["obj"])
        if o is None or t < tr.inicio:
            continue                         # not started yet: stays as it was
        u = 1.0 if tr.duracao <= 0 else (t - tr.inicio) / tr.duracao
        saida[o.id] = aspecto(tr.anim, o, u, largura, altura)
    return saida


def aspectos_da_etapa(slide, etapa: int) -> dict[str, Aspecto | None]:
    """Final (still) look of the animated objects in `etapa`."""
    return {k: (Aspecto() if v else None) for k, v in visiveis_na_etapa(slide, etapa).items()}


# ------------------------------------------------------------------- description
def descricao(a: dict) -> str:
    """Short text of the animation, like "Entrada: Deslizar da esquerda" (in the interface language)."""
    ef = tr(NOME_EFEITO.get(a["efeito"], a["efeito"]))
    if a["efeito"] == "deslizar":
        nomes = NOME_DIRECAO_ENTRADA if a["tipo"] == "entrada" else NOME_DIRECAO_SAIDA
        ef = tr("{efeito} {direcao}", efeito=ef, direcao=tr(nomes.get(a.get("direcao", "esquerda"), "")))
    return tr("{tipo}: {efeito}", tipo=tr(NOME_TIPO.get(a["tipo"], a["tipo"])), efeito=ef)
