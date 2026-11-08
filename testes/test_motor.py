import os
import signal
import threading
import time

import chess
import chess.engine
import pytest

from app.servidor.caminhos import STOCKFISH
from app.servidor.motor import Motor, MotorIndisponivel

RAPIDO = chess.engine.Limit(depth=6)


def test_sem_executavel_avisa_de_forma_amigavel(tmp_path):
    motor = Motor(tmp_path / "nao_existe.exe")
    assert not motor.disponivel
    with pytest.raises(MotorIndisponivel, match="instalar.bat"):
        motor.analisar(chess.Board(), RAPIDO)
    motor.encerrar()


def test_analisa_com_varias_linhas(motor):
    infos = motor.analisar(chess.Board(), RAPIDO, multipv=5)
    assert len(infos) == 5
    lances = [info["pv"][0] for info in infos]
    assert len(set(lances)) == 5
    assert all(lance in chess.Board().legal_moves for lance in lances)


def test_multipv_maior_que_os_lances_legais(motor):
    board = chess.Board("7k/8/8/8/8/8/8/K7 w - - 0 1")  # o rei branco tem 3 lances
    infos = motor.analisar(board, RAPIDO, multipv=40)
    assert len(infos) == 3


def test_jogar_com_forca_limitada(motor):
    board = chess.Board()
    lance = motor.jogar(board, chess.engine.Limit(time=0.1), {"UCI_LimitStrength": True, "UCI_Elo": 1500})
    assert lance in board.legal_moves


def test_fila_atende_pedidos_simultaneos(motor):
    resultados = []
    erros = []

    def pedir():
        try:
            resultados.append(motor.analisar(chess.Board(), RAPIDO, multipv=2))
        except Exception as erro:  # noqa: BLE001
            erros.append(erro)

    threads = [threading.Thread(target=pedir) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=60)
    assert not erros
    assert len(resultados) == 6 and all(len(r) == 2 for r in resultados)


@pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")
def test_reabre_o_motor_se_o_processo_morrer():
    motor = Motor()
    try:
        motor.analisar(chess.Board(), RAPIDO)
        pid = motor._engine.transport.get_pid()
        os.kill(pid, signal.SIGTERM)  # no Windows, encerra o processo na hora
        infos = motor.analisar(chess.Board(), RAPIDO)  # deve reabrir sozinho
        assert infos and infos[0]["pv"]
        assert motor.reinicios >= 1
        assert motor._engine.transport.get_pid() != pid
    finally:
        motor.encerrar()


@pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")
def test_encerrar_fecha_o_processo():
    motor = Motor()
    motor.analisar(chess.Board(), RAPIDO)
    processo = motor._engine.transport
    motor.encerrar()
    assert motor._engine is None
    assert processo.get_returncode() is not None
    with pytest.raises(MotorIndisponivel):
        motor.analisar(chess.Board(), RAPIDO)


def test_pedidos_da_partida_passam_na_frente_da_analise(motor):
    from app.servidor.motor import PRIORIDADE_ANALISE, PRIORIDADE_PARTIDA

    ordem = []
    liberar = threading.Event()
    comecou = threading.Event()

    def ocupar(engine):
        comecou.set()
        liberar.wait(10)

    def anotar(nome):
        def tarefa(engine):
            ordem.append(nome)
        return tarefa

    ocupada = threading.Thread(target=motor.executar, args=(ocupar, 30))
    ocupada.start()
    comecou.wait(10)
    # Com o motor ocupado, chegam duas posições da análise e depois um pedido da partida
    threads = [threading.Thread(target=motor.executar, args=(anotar(nome), 30, prioridade))
               for nome, prioridade in (("analise1", PRIORIDADE_ANALISE), ("analise2", PRIORIDADE_ANALISE),
                                        ("partida", PRIORIDADE_PARTIDA))]
    for t in threads:
        t.start()
        time.sleep(0.05)  # garante a ordem de chegada
    liberar.set()
    for t in [ocupada, *threads]:
        t.join(timeout=30)
    assert ordem == ["partida", "analise1", "analise2"]
