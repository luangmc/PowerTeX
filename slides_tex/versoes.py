"""Version history of a project (no Qt).

Copies of the `.slx` are kept in `<project folder>/.versoes/<file name>/AAAAMMDD-HHMMSS[_motivo].slx` (a hidden folder,
so it travels with the project). A copy is made when the project is opened and when it is saved, at most one every
`INTERVALO` (and only if something changed). Older versions are thinned out: all of the last hour, one per hour in the
last day, one per day in the last month, one per week before that. Only the `.slx` is copied: images stay in the
project folder (a version shows the image files as they are now).
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

PASTA = ".versoes"
INTERVALO = timedelta(minutes=5)          # at most one automatic version per this time
MOTIVO_RESTAURAR = "antes_de_restaurar"   # copy made just before restoring an old version
_NOME = re.compile(r"^(\d{8}-\d{6})(?:_([a-z_]+))?\.slx$")


@dataclass
class Versao:
    caminho: Path
    data: datetime
    motivo: str = ""          # "" = automatic; MOTIVO_RESTAURAR = the state before a restore


def pasta_de(slx: str | Path) -> Path:
    slx = Path(slx)
    return slx.parent / PASTA / slx.stem


def listar(slx: str | Path) -> list[Versao]:
    """Versions of the project, newest first."""
    pasta = pasta_de(slx)
    if not pasta.is_dir():
        return []
    vs = []
    for arq in pasta.iterdir():
        m = _NOME.match(arq.name)
        if m and arq.is_file():
            try:
                vs.append(Versao(arq, datetime.strptime(m.group(1), "%Y%m%d-%H%M%S"), m.group(2) or ""))
            except ValueError:
                pass
    vs.sort(key=lambda v: v.data, reverse=True)
    return vs


def _ocultar(pasta: Path) -> None:
    """Hides the folder in Windows Explorer (and in the program's Files panel)."""
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.kernel32.SetFileAttributesW(str(pasta), 0x02)
        except (OSError, AttributeError):
            pass


def guardar(slx: str | Path, agora: datetime | None = None, forcar: bool = False, motivo: str = "") -> Path | None:
    """Keeps a copy of the `.slx` as it is on disk now. Without `forcar`, does nothing if the newest version is the
    same or younger than `INTERVALO`. Returns the new version (None = none made). Thins out the old ones."""
    slx = Path(slx)
    if not slx.is_file():
        return None
    agora = (agora or datetime.now()).replace(microsecond=0)
    dados = slx.read_bytes()
    existentes = listar(slx)
    if existentes:
        ultima = existentes[0]
        try:
            igual = ultima.caminho.read_bytes() == dados
        except OSError:
            igual = False
        if igual:
            return None
        if not forcar and INTERVALO and agora - ultima.data < INTERVALO:
            return None
    pasta = pasta_de(slx)
    raiz = slx.parent / PASTA
    novo_dir = not raiz.exists()
    pasta.mkdir(parents=True, exist_ok=True)
    if novo_dir:
        _ocultar(raiz)
    datas = {v.data for v in existentes}
    while agora in datas:                        # two in the same second: the next free second
        agora += timedelta(seconds=1)
    destino = pasta / (agora.strftime("%Y%m%d-%H%M%S") + (f"_{motivo}" if motivo else "") + ".slx")
    destino.write_bytes(dados)
    afinar(slx, agora)
    return destino


def quais_manter(datas: list[datetime], agora: datetime) -> set[datetime]:
    """Which versions stay: all of the last hour; the newest of each hour in the last day; of each day in the last
    30 days; of each week before that. The newest of all always stays."""
    manter: set[datetime] = set()
    vistos: set[tuple] = set()
    for d in sorted(datas, reverse=True):
        idade = agora - d
        if idade < timedelta(hours=1):
            manter.add(d)
            continue
        if idade < timedelta(days=1):
            chave = ("h", d.year, d.month, d.day, d.hour)
        elif idade < timedelta(days=30):
            chave = ("d", d.year, d.month, d.day)
        else:
            ano, semana, _ = d.isocalendar()
            chave = ("s", ano, semana)
        if chave not in vistos:
            vistos.add(chave)
            manter.add(d)
    if datas:
        manter.add(max(datas))
    return manter


def afinar(slx: str | Path, agora: datetime | None = None) -> int:
    """Deletes the versions `quais_manter` does not keep. Returns how many were deleted."""
    vs = listar(slx)
    manter = quais_manter([v.data for v in vs], agora or datetime.now())
    apagadas = 0
    for v in vs:
        if v.data not in manter:
            try:
                v.caminho.unlink()
                apagadas += 1
            except OSError:
                pass
    return apagadas
