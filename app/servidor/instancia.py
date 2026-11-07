"""Instância única: se o app já estiver aberto, não abre outro (evita dois processos no mesmo banco).

Usa uma trava de arquivo do Windows (msvcrt.locking) em dados/app.lock. Se o processo
morrer, o Windows solta a trava sozinho, então não sobra trava "presa".
"""

import ctypes
import json
import logging
import msvcrt
import os
from ctypes import wintypes
from pathlib import Path

log = logging.getLogger(__name__)


class Trava:
    def __init__(self, arquivo: Path):
        self.arquivo = arquivo
        self._handle = None

    def adquirir(self) -> bool:
        """Tenta pegar a trava. Devolve False se outra instância já a tem."""
        self.arquivo.parent.mkdir(parents=True, exist_ok=True)
        handle = open(self.arquivo, "a+b")
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            handle.close()
            return False
        self._handle = handle
        return True

    def liberar(self) -> None:
        if self._handle is None:
            return
        try:
            self._handle.seek(0)
            msvcrt.locking(self._handle.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass
        self._handle.close()
        self._handle = None


def gravar_info(arquivo: Path, porta: int) -> None:
    arquivo.write_text(json.dumps({"pid": os.getpid(), "porta": porta}), encoding="utf-8")


def ler_info(arquivo: Path) -> dict:
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def encontrar_janela(pid: int, titulo: str = "Xadrez") -> int | None:
    """Procura uma janela visível do processo `pid` com o título exato. Devolve o HWND ou None."""
    user32 = ctypes.windll.user32
    encontrada = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def verificar(hwnd, _):
        dono = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(dono))
        if dono.value != pid or not user32.IsWindowVisible(hwnd):
            return True
        buffer = ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, buffer, 256)
        if buffer.value == titulo:
            encontrada.append(hwnd)
            return False
        return True

    user32.EnumWindows(verificar, 0)
    return encontrada[0] if encontrada else None


def trazer_para_frente(pid: int, titulo: str = "Xadrez") -> bool:
    """Traz para a frente a janela do app que já está aberto."""
    hwnd = encontrar_janela(pid, titulo)
    if hwnd is None:
        return False
    SW_RESTORE = 9
    ctypes.windll.user32.ShowWindow(hwnd, SW_RESTORE)
    ctypes.windll.user32.SetForegroundWindow(hwnd)
    return True


def mensagem(texto: str, titulo: str = "Xadrez", erro: bool = False) -> None:
    MB_ICONINFORMATION, MB_ICONERROR = 0x40, 0x10
    ctypes.windll.user32.MessageBoxW(None, texto, titulo, MB_ICONERROR if erro else MB_ICONINFORMATION)
