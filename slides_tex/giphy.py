"""Search of animated GIFs and stickers on GIPHY (no Qt; the search window is in `dialogo_giphy.py`).

GIPHY requires an API key (free) created by the user at developers.giphy.com; it is kept in the program
settings (`chave()`/`definir_chave()`). The search sends GIPHY only the key and the searched term.
The terms of use ask for the "Powered by GIPHY" mark on the search screen.

`SLIDES_TEX_GIPHY_URL` changes the API address (the tests use a fake local server).
"""

from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass
from urllib.parse import urlencode

from .config import configuracoes
from .idioma import N_, tr

API = os.environ.get("SLIDES_TEX_GIPHY_URL", "https://api.giphy.com/v1").rstrip("/")
SITE_CHAVE = "https://developers.giphy.com/dashboard/?create=true"    # already opens the key creation (after signing in)
POR_PAGINA = 24
CLASSIFICACAO = "g"        # only content for all audiences (presentations)
IDIOMA = "pt"
TIPOS = ("gifs", "stickers")
NOME_TIPO = {"gifs": "GIFs", "stickers": "Stickers"}

# versions of the file, from the preferred to the fallback
PREVIAS = ("fixed_width_downsampled", "fixed_width", "fixed_width_small", "preview_gif", "downsized", "original")
ARQUIVOS = ("downsized_medium", "downsized_large", "original", "downsized", "fixed_width")


@dataclass
class Resultado:
    id: str
    titulo: str
    previa: str          # small GIF for the list
    arquivo: str         # GIF for the slide
    largura: int
    altura: int


def chave() -> str:
    return str(configuracoes().value("giphy_chave", "", type=str) or "").strip()


def definir_chave(valor: str) -> None:
    configuracoes().setValue("giphy_chave", (valor or "").strip())


def url_busca(tipo: str, termo: str, api_chave: str, offset: int = 0, limite: int = POR_PAGINA) -> str:
    """Search address (empty `termo` = the most popular right now)."""
    tipo = tipo if tipo in TIPOS else "gifs"
    params = {"api_key": api_chave, "limit": limite, "offset": offset, "rating": CLASSIFICACAO}
    if termo.strip():
        params.update(q=termo.strip(), lang=IDIOMA)
        return f"{API}/{tipo}/search?{urlencode(params)}"
    return f"{API}/{tipo}/trending?{urlencode(params)}"


def _int(v) -> int:
    try:
        return int(v)
    except (TypeError, ValueError):
        return 0


def interpretar(dados: dict) -> tuple[list[Resultado], int]:
    """GIPHY answer -> (results, total number of results). Items without the needed versions are skipped."""
    saida: list[Resultado] = []
    for item in (dados or {}).get("data") or []:
        imgs = item.get("images") or {}
        previa = next((imgs[k]["url"] for k in PREVIAS if (imgs.get(k) or {}).get("url")), "")
        versao = next((imgs[k] for k in ARQUIVOS if (imgs.get(k) or {}).get("url")), None)
        if not previa or versao is None or not item.get("id"):
            continue
        saida.append(Resultado(str(item["id"]), str(item.get("title") or "").strip(), previa, versao["url"],
                               _int(versao.get("width")), _int(versao.get("height"))))
    total = _int(((dados or {}).get("pagination") or {}).get("total_count")) or len(saida)
    return saida, total


def erro_da_resposta(codigo_http: int, dados: dict | None) -> str:
    """Message for the user from a GIPHY error answer."""
    if codigo_http in (401, 403):
        return tr("A chave do GIPHY não foi aceita. Confira se copiou a chave inteira (botão “Trocar chave”).")
    if codigo_http == 429:
        return tr("Muitas buscas em pouco tempo (limite da chave gratuita do GIPHY). Espere um pouco e tente de novo.")
    msg = ((dados or {}).get("meta") or {}).get("msg") or ""
    return tr("O GIPHY respondeu com erro ({codigo}).", codigo=f"{codigo_http}: {msg}" if msg else codigo_http)


def nome_do_arquivo(r: Resultado, tipo: str) -> str:
    """Readable name for the downloaded GIF, e.g. "giphy_sticker_gato-feliz_abc123.gif"."""
    base = unicodedata.normalize("NFKD", r.titulo).encode("ascii", "ignore").decode("ascii").lower()
    base = re.sub(r"[^a-z0-9]+", "-", base).strip("-")[:40] or "animacao"
    pref = "giphy_sticker" if tipo == "stickers" else "giphy"
    ident = re.sub(r"[^A-Za-z0-9]", "", r.id)[:20] or "x"
    return f"{pref}_{base}_{ident}.gif"
