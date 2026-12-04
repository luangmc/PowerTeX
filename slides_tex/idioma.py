"""Interface language (Portuguese or English).

Every text shown to the user goes through `tr()`. The Portuguese text itself is the key; the English version
comes from `traducoes_en.EN`. A text missing from the table is shown in Portuguese (nothing breaks).

The language is read once, when the program starts (`config` key "idioma"); changing it in View ▸ Language
takes effect the next time the program is opened.

    tr("Salvar")                         -> "Save" (in English)
    tr("Slide {n} de {total}", n=3, total=12)
"""

from __future__ import annotations

IDIOMAS = {"pt": "Português", "en": "English"}
PADRAO = "pt"

_atual: str | None = None          # language of this session (fixed when the program starts)


def N_(texto: str) -> str:
    """Marks a text kept in a list/table as translatable (it is translated with tr() where it is shown).
    Does nothing by itself."""
    return texto


def escolhido() -> str:
    """Language saved in the settings (the one the program will use the next time it opens)."""
    from .config import configuracoes           # (imported here: this module must not need Qt to be loaded)
    v = str(configuracoes().value("idioma", PADRAO, type=str) or PADRAO)
    return v if v in IDIOMAS else PADRAO


def atual() -> str:
    """Language of this session."""
    global _atual
    if _atual is None:
        _atual = escolhido()
    return _atual


def definir(idioma: str) -> None:
    """Save the language for the next time the program opens."""
    if idioma in IDIOMAS:
        from .config import configuracoes
        configuracoes().setValue("idioma", idioma)


def usar_agora(idioma: str | None) -> None:
    """Switch the language of this session right away (tests and tools; the window must be built afterwards).
    None = read again from the settings."""
    global _atual
    _atual = idioma if idioma in IDIOMAS else None


def tabela() -> dict[str, str]:
    if atual() == "en":
        from .traducoes_en import EN
        return EN
    return {}


def tr(texto: str, **campos) -> str:
    """Text in the interface language; `campos` fill the {placeholders}. Anything that is not a str (or is not
    in the table, like a file name) is returned unchanged."""
    if not isinstance(texto, str):
        return texto
    t = tabela().get(texto, texto) if texto else texto
    if campos:
        try:
            return t.format(**campos)
        except (KeyError, IndexError, ValueError):     # broken translation: falls back to the original text
            return texto.format(**campos)
    return t
