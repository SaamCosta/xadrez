"""O app instalado pelo pacote dos amigos (7.2): Python embutido, arquivos "baixados da internet" e o
banco de puzzles que vem pronto.

- O Windows marca cada arquivo extraído de um .zip baixado com a "marca da internet" (o fluxo alternativo
  `Zone.Identifier`). O .NET Framework se recusa a carregar uma DLL com essa marca, e o pythonnet (que o
  pywebview usa para a janela) quebra: medido na 7.2, "Failed to resolve Python.Runtime.Loader.Initialize".
  `desbloquear` tira a marca (o mesmo que "Desbloquear" nas Propriedades do arquivo).
- O pacote leva `inicial/puzzles.db`; `preparar_puzzles` o leva para `dados/` na primeira vez.
"""

from __future__ import annotations

import logging
import os
import sys
from pathlib import Path

from . import puzzles
from .caminhos import RAIZ

log = logging.getLogger(__name__)

PUZZLES_DO_PACOTE = RAIZ / "inicial" / "puzzles.db"
MARCA_DA_INTERNET = "Zone.Identifier"
# As pastas com DLLs do .NET que o pywebview carrega (desbloqueadas a cada abertura, por garantia)
PASTAS_DO_NET = ("pythonnet", "clr_loader", "webview")


def python_embutido() -> bool:
    """O app está rodando no Python embutido do pacote (e não numa .venv nem num Python instalado)."""
    return any(Path(sys.base_prefix).glob("python*._pth"))


def desbloquear(pasta: Path) -> int:
    """Tira a marca da internet de todos os arquivos da pasta (e das subpastas). Devolve quantos tinham."""
    tirados = 0
    for raiz, _pastas, arquivos in os.walk(pasta):
        for nome in arquivos:
            try:
                os.remove(os.path.join(raiz, nome) + ":" + MARCA_DA_INTERNET)
                tirados += 1
            except FileNotFoundError:
                continue
            except OSError:
                # Sem NTFS (pendrive em FAT) não há fluxos alternativos; sem permissão não há o que fazer
                continue
    return tirados


def desbloquear_dlls_da_janela() -> int:
    """Por garantia, a cada abertura: tira a marca das DLLs que o pywebview carrega (rápido: poucas pastas)."""
    tirados = 0
    for caminho in sys.path:
        for nome in PASTAS_DO_NET:
            pasta = Path(caminho) / nome
            if pasta.is_dir():
                tirados += desbloquear(pasta)
    if tirados:
        log.info("Marca da internet tirada de %s arquivo(s) da janela", tirados)
    return tirados


def preparar_puzzles(dados: Path, do_pacote: Path = PUZZLES_DO_PACOTE) -> str:
    """Leva o puzzles.db do pacote para a pasta de dados, se lá não houver um válido.

    Devolve "movido", "ja_tinha" (o de dados/ fica; o do pacote também, para uma reinstalação) ou
    "sem_pacote". O arquivo é movido (mesmo disco: instantâneo e sem ocupar o dobro)."""
    destino = dados / "puzzles.db"
    if puzzles.banco_valido(destino):
        return "ja_tinha"
    if not puzzles.banco_valido(do_pacote):
        return "sem_pacote"
    dados.mkdir(parents=True, exist_ok=True)
    destino.unlink(missing_ok=True)
    os.replace(do_pacote, destino)
    log.info("Banco de puzzles do pacote levado para a pasta de dados")
    return "movido"
