"""Localiza o Stockfish em engines/stockfish/ e confere se ele responde ao protocolo UCI.

O processo persistente do motor (fila de pedidos, níveis) fica para o motor.py, na subfase 1.2.
"""

import subprocess
from pathlib import Path

from .caminhos import STOCKFISH

# Sem isso, abrir um programa de console a partir do pythonw.exe mostra uma janela preta
SEM_JANELA = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def identificar(exe: Path = STOCKFISH, tempo_limite: float = 20) -> str | None:
    """Devolve o nome do motor (ex.: "Stockfish 19") se ele responder "uciok"; senão None."""
    if not exe.is_file():
        return None
    try:
        resultado = subprocess.run(
            [str(exe)],
            input="uci\nquit\n",
            capture_output=True,
            text=True,
            timeout=tempo_limite,
            creationflags=SEM_JANELA,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    if "uciok" not in resultado.stdout:
        return None
    for linha in resultado.stdout.splitlines():
        if linha.startswith("id name "):
            return linha.removeprefix("id name ").strip()
    return "Stockfish"
