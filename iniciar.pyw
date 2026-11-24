"""Abre o app de xadrez sem janela de terminal.

Executado pelo atalho da área de trabalho com python\\pythonw.exe (o Python embutido do pacote
dos amigos) ou, no desenvolvimento, com .venv\\Scripts\\pythonw.exe.
Sobe o servidor local numa porta livre, abre a janela e, quando ela fecha,
encerra o servidor (e, com ele, o Stockfish).
"""

import ctypes
import logging
import os
import socket
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent
os.chdir(RAIZ)
sys.path.insert(0, str(RAIZ))
# O Python embutido do pacote vem sem gravar o __pycache__ (pensado para pastas só de leitura): sem isso ele
# recompilaria todos os fontes a cada abertura (medido na 7.2: ~0,8 s a mais). A pasta do app é gravável.
sys.dont_write_bytecode = False

# O pythonw.exe não tem console: sys.stdout/stderr são None e qualquer print quebraria
if sys.stdout is None or sys.stderr is None:
    nulo = open(os.devnull, "w", encoding="utf-8")
    sys.stdout = sys.stdout or nulo
    sys.stderr = sys.stderr or nulo

import uvicorn  # noqa: E402

from app.servidor.caminhos import DADOS, arquivos_de_dados  # noqa: E402
from app.servidor.instancia import Trava, gravar_info, ler_info, mensagem, trazer_para_frente  # noqa: E402
from app.servidor.janela import abrir_janela, registrar_tempo_de_abertura  # noqa: E402
from app.servidor.logs import configurar_logs  # noqa: E402
from app.servidor.perfis_app import criar_app_perfis  # noqa: E402
from app.servidor.pacote import desbloquear_dlls_da_janela, python_embutido  # noqa: E402

log = logging.getLogger("iniciar")


def registrar_erros_no_log() -> None:
    def no_log(tipo, valor, rastro):
        log.critical("Erro não tratado", exc_info=(tipo, valor, rastro))

    sys.excepthook = no_log
    threading.excepthook = lambda args: log.critical(
        "Erro não tratado na thread %s", args.thread.name if args.thread else "?",
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
    )


def abrir_socket_livre() -> socket.socket:
    """Reserva uma porta livre em 127.0.0.1 (só acessível neste computador)."""
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.bind(("127.0.0.1", 0))
    return sock


def subir_servidor(sock: socket.socket) -> tuple[uvicorn.Server, threading.Thread]:
    config = uvicorn.Config(
        criar_app_perfis(DADOS),
        log_config=None,  # usa os logs do app (dados/logs/app.log)
        access_log=False,
        lifespan="on",
    )
    servidor = uvicorn.Server(config)
    thread = threading.Thread(target=servidor.run, kwargs={"sockets": [sock]}, name="servidor", daemon=True)
    thread.start()
    limite = time.monotonic() + 20
    while not servidor.started:
        if not thread.is_alive() or time.monotonic() > limite:
            raise RuntimeError("O servidor local não conseguiu iniciar.")
        time.sleep(0.05)
    return servidor, thread


def main() -> int:
    arquivos = arquivos_de_dados(DADOS)
    configurar_logs(arquivos["logs"])
    registrar_erros_no_log()

    # Agrupa a janela na barra de tarefas como "Xadrez", e não junto com o Python
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("Xadrez.App")
    except Exception:
        pass

    trava = Trava(arquivos["trava"])
    if not trava.adquirir():
        info = ler_info(arquivos["instancia"])
        log.info("O app já está aberto (pid %s); trazendo a janela para a frente", info.get("pid"))
        if not (info.get("pid") and trazer_para_frente(info["pid"])):
            mensagem("O Xadrez já está aberto.")
        return 0

    servidor = None
    thread = None
    try:
        sock = abrir_socket_livre()
        porta = sock.getsockname()[1]
        servidor, thread = subir_servidor(sock)
        gravar_info(arquivos["instancia"], porta)
        url = f"http://127.0.0.1:{porta}/"
        log.info("Servidor em %s", url)
        registrar_tempo_de_abertura("Servidor pronto")
        if python_embutido():
            # Pacote dos amigos: sem isso, DLLs com a "marca da internet" impedem a janela (ver pacote.py)
            desbloquear_dlls_da_janela()
        abrir_janela(url, arquivos)
        log.info("Janela fechada")
        return 0
    except Exception as erro:
        log.exception("Falha ao abrir o app")
        mensagem(f"Não foi possível abrir o Xadrez.\n\n{erro}\n\nDetalhes em dados\\logs\\app.log", erro=True)
        return 1
    finally:
        if servidor is not None:
            servidor.should_exit = True
            thread.join(timeout=10)
        trava.liberar()
        arquivos["instancia"].unlink(missing_ok=True)
        log.info("App encerrado")
        logging.shutdown()


if __name__ == "__main__":
    codigo = main()
    # O pythonnet (usado pelo pywebview) às vezes segura o processo vivo; os._exit garante o fim
    os._exit(codigo)
