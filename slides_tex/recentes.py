"""List of recently opened files."""

from __future__ import annotations

import os

from .config import configuracoes

MAXIMO = 20


def _norm(caminho: str) -> str:
    return os.path.normpath(os.path.abspath(caminho))


def todos() -> list[str]:
    v = configuracoes().value("arquivos_recentes", [])
    return [v] if isinstance(v, str) else list(v or [])


def lista() -> list[str]:
    """Recent files that still exist, from the newest to the oldest."""
    return [c for c in todos() if os.path.isfile(c)]


def adicionar(caminho: str) -> None:
    c = _norm(caminho)
    restantes = [x for x in todos() if os.path.normcase(x) != os.path.normcase(c)]
    configuracoes().setValue("arquivos_recentes", ([c] + restantes)[:MAXIMO])


def remover(caminho: str) -> None:
    """Removes a file from the list (the file itself is not deleted)."""
    c = os.path.normcase(_norm(caminho))
    configuracoes().setValue("arquivos_recentes", [x for x in todos() if os.path.normcase(_norm(x)) != c])


def limpar() -> None:
    configuracoes().setValue("arquivos_recentes", [])
