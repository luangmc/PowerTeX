"""Templates: theme + master slide + slide numbering, kept in `.slxt` files (JSON).

A template does NOT carry the user's slides: only the "look" (theme, what goes behind every slide,
numbering). The user's templates are in `<dados>/modelos`; the ready-made themes show as built-in
templates ("predefinido:<name>").
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import os
from pathlib import Path

from . import temas
from .config import pasta_dados
from .inserir import pasta_colados
from .modelo import ALTURA_PADRAO, LARGURA_PADRAO, Apresentacao, Estilo, Slide
from .tamanho_slide import adaptar_moldura as adaptar_ao_tamanho, escalar_objetos  # noqa: F401 (also used by the tests)
from .idioma import tr

EXTENSAO = ".slxt"
PREFIXO_PRONTO = "predefinido:"


class ErroModelo(Exception):
    pass


def pasta() -> Path:
    p = pasta_dados() / "modelos"
    p.mkdir(parents=True, exist_ok=True)
    return p


def pasta_prontos() -> Path:
    """Templates that come with the program (`.slxt` files inside `slides_tex/modelos_prontos`)."""
    return Path(__file__).resolve().parent / "modelos_prontos"


def rotulo(nome: str) -> str:
    """Menu label of an item of `listar()` in the interface language ("Tema: Escuro" -> "Theme: Dark")."""
    from .idioma import N_, tr
    for prefixo, modelo_txt in (("Modelo: ", N_("Modelo: {nome}")), ("Tema: ", N_("Tema: {nome}"))):
        if nome.startswith(prefixo):
            return tr(modelo_txt, nome=tr(nome[len(prefixo):]))
    return nome


def listar() -> list[tuple[str, str]]:
    """[(name to show, path)]: first the user's, then the ones that come with the program and the ready-made themes."""
    saida = [(f.stem, str(f)) for f in sorted(pasta().glob("*" + EXTENSAO), key=lambda f: f.stem.lower())]
    saida += [(f"Modelo: {f.stem}", str(f)) for f in sorted(pasta_prontos().glob("*" + EXTENSAO), key=lambda f: f.stem.lower())]
    saida += [(f"Tema: {nome}", PREFIXO_PRONTO + nome) for nome in temas.PREDEFINIDOS]
    return saida


def _imagens_do_modelo(d: dict):
    """Image objects (dictionaries) of the master slide and of the layout masters."""
    from .projeto import objetos_do_dict
    for o in objetos_do_dict({"mestre": d.get("mestre"), "estilos": d.get("estilos")}):
        if o.get("tipo") == "imagem":
            yield o


def para_dados(apres: Apresentacao) -> dict:
    """Template data. The images of the master/layouts (e.g. the logo) are embedded (`colados`)."""
    d = {"versao": 1, "largura": apres.largura, "altura": apres.altura,
         "tema": apres.tema.para_dict(), "mestre": apres.mestre.para_dict(),
         "numeracao": dict(getattr(apres, "numeracao", {}) or {}),
         "estilos": {k: e.para_dict() for k, e in apres.estilos.items()}}
    colados: dict[str, str] = {}
    for o in _imagens_do_modelo(d):
        arq = o["props"].get("arquivo", "")
        if arq and os.path.isfile(arq):
            dados = Path(arq).read_bytes()
            nome = f"{hashlib.sha1(dados).hexdigest()[:8]}_{os.path.basename(arq)}"
            colados[nome] = base64.b64encode(dados).decode("ascii")
            o["props"]["arquivo"] = "colados/" + nome
    if colados:
        d["colados"] = colados
    return d


def salvar(apres: Apresentacao, nome_ou_caminho: str | Path) -> Path:
    """Saves the template. A plain name goes to the program's templates folder."""
    c = Path(nome_ou_caminho)
    if c.suffix != EXTENSAO:
        c = c.with_name(c.name + EXTENSAO)
    if not c.is_absolute() and c.parent == Path("."):
        c = pasta() / c.name
    try:
        c.parent.mkdir(parents=True, exist_ok=True)
        c.write_text(json.dumps(para_dados(apres), ensure_ascii=False, indent=1), encoding="utf-8")
    except OSError as e:
        raise ErroModelo(tr("Não foi possível salvar o modelo em {c}\n\n{e}", c=c, e=e)) from e
    return c


def ler(caminho: str | Path) -> dict:
    caminho = str(caminho)
    if caminho.startswith(PREFIXO_PRONTO):
        nome = caminho[len(PREFIXO_PRONTO):]
        if nome not in temas.PREDEFINIDOS:
            raise ErroModelo(tr("Tema pronto desconhecido: {nome}", nome=nome))
        return {"versao": 1, "tema": temas.PREDEFINIDOS[nome].para_dict(), "mestre": Slide().para_dict(), "numeracao": {}}
    try:
        d = json.loads(Path(caminho).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        raise ErroModelo(tr("Não foi possível ler o modelo:\n{caminho}\n\n{e}", caminho=caminho, e=e)) from e
    if not isinstance(d, dict) or "tema" not in d:
        raise ErroModelo(tr("O arquivo não é um modelo do PowerTeX:\n{caminho}", caminho=caminho))
    return d


def aplicar_dados(apres: Apresentacao, dados: dict) -> None:
    """Puts the template's look on the presentation (replaces theme, master slide, numbering and slide layouts)."""
    dados = copy.deepcopy(dados)
    destino = pasta_colados()
    for nome, b64 in (dados.get("colados") or {}).items():            # recreates the embedded images
        arq = destino / os.path.basename(nome)
        if not arq.exists():
            arq.write_bytes(base64.b64decode(b64))
    for o in _imagens_do_modelo(dados):
        a = o["props"].get("arquivo", "")
        if a.startswith("colados/"):
            o["props"]["arquivo"] = str(destino / a.split("/", 1)[1])
    apres.tema = temas.Tema.de_dict(dados.get("tema"))
    apres.mestre = Slide.de_dict(dados["mestre"]) if dados.get("mestre") else Slide()
    apres.numeracao = dict(dados.get("numeracao") or {})
    apres.estilos = {k: Estilo.de_dict(k, e) for k, e in (dados.get("estilos") or {}).items() if isinstance(e, dict)}
    # templates are drawn for one slide size (the older ones, without the field, for 960 × 540)
    adaptar_ao_tamanho(apres, float(dados.get("largura") or LARGURA_PADRAO), float(dados.get("altura") or ALTURA_PADRAO))


def aplicar_arquivo(apres: Apresentacao, caminho: str | Path) -> None:
    aplicar_dados(apres, ler(caminho))
