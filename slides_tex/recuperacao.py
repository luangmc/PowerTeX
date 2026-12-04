"""Automatic backup and recovery of unsaved work.

While there are unsaved changes, the program periodically writes a backup
copy in `<dados>/recuperacao`. When saving or closing normally the copy is
deleted; if the program closes unexpectedly it is left over and, the next time
the program opens, it is offered to the user.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path

from . import projeto
from .config import pasta_dados
from .modelo import Apresentacao

INTERVALO_AUTOSALVAR_MS = 60_000      # how often the backup copy is written


def pasta() -> Path:
    p = pasta_dados() / "recuperacao"
    p.mkdir(parents=True, exist_ok=True)
    return p


@dataclass
class Sessao:
    id: str
    arquivo: Path            # the copy (.slx)
    meta: Path               # the .json with the details
    original: str | None     # path of the project that was open (None = not named yet)
    nome: str
    hora: float              # when the copy was written


def salvar_sessao(sessao_id: str, apres: Apresentacao, original: str | None, nome: str) -> None:
    p = pasta()
    projeto.salvar(apres, p / f"{sessao_id}.slx")
    (p / f"{sessao_id}.json").write_text(
        json.dumps({"original": original, "nome": nome, "hora": time.time()}, ensure_ascii=False),
        encoding="utf-8")


def remover_sessao(sessao_id: str) -> None:
    for sufixo in (".slx", ".json"):
        (pasta() / f"{sessao_id}{sufixo}").unlink(missing_ok=True)


def pendentes(ignorar: str | None = None) -> list[Sessao]:
    """Backup copies left by previous sessions, from the newest to the oldest."""
    achadas = []
    for meta in pasta().glob("*.json"):
        sid = meta.stem
        arq = meta.with_suffix(".slx")
        if sid == ignorar or not arq.exists():
            continue
        try:
            d = json.loads(meta.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        achadas.append(Sessao(sid, arq, meta, d.get("original"), d.get("nome") or "Sem título",
                              float(d.get("hora", arq.stat().st_mtime))))
    return sorted(achadas, key=lambda s: s.hora, reverse=True)
