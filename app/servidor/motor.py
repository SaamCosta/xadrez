"""Processo persistente do Stockfish, com fila de pedidos.

Um único processo atende o app inteiro. Os pedidos entram numa fila e são
executados um de cada vez por uma thread própria (o protocolo UCI não aceita
duas buscas ao mesmo tempo). A fila tem prioridade: os pedidos das partidas
(PRIORIDADE_PARTIDA) passam na frente dos da análise (PRIORIDADE_ANALISE), que
pede uma posição por vez; assim uma análise longa não trava o jogo.

- O processo é aberto na primeira vez que for preciso, sem janela de console.
- Cada busca tem um tempo limite. Se o processo travar ou cair, ele é
  reaberto e o pedido é repetido uma vez.
- encerrar() fecha o processo (chamado quando a janela do app fecha).
"""

import itertools
import logging
import queue
import threading
from collections.abc import Callable
from concurrent.futures import Future
from pathlib import Path
from typing import Any, TypeVar

import chess
import chess.engine

from .caminhos import STOCKFISH
from .stockfish import SEM_JANELA

log = logging.getLogger(__name__)

T = TypeVar("T")

# Folga somada ao tempo da busca antes de considerar que o motor travou
FOLGA_S = 15.0
# Toda busca tem um teto de tempo, mesmo quando o limite é por profundidade
TETO_BUSCA_S = 10.0
OPCOES_PADRAO = {"Threads": 1, "Hash": 64}
# Menor número = atendido antes (dentro da mesma prioridade, na ordem de chegada)
PRIORIDADE_PARTIDA = 0
PRIORIDADE_ANALISE = 1
_ENCERRAR = 99  # o aviso de encerramento vai para o fim da fila


class MotorIndisponivel(RuntimeError):
    """O Stockfish não existe ou não responde, mesmo depois de reaberto."""


class Motor:
    def __init__(self, exe: Path = STOCKFISH, opcoes: dict | None = None):
        self.exe = Path(exe)
        self.opcoes = {**OPCOES_PADRAO, **(opcoes or {})}
        self._engine: chess.engine.SimpleEngine | None = None
        self._fila: queue.PriorityQueue = queue.PriorityQueue()
        self._ordem = itertools.count()
        self._thread: threading.Thread | None = None
        self._trava = threading.Lock()
        self._encerrado = False
        self.reinicios = 0

    @property
    def disponivel(self) -> bool:
        return self.exe.is_file()

    # ---- Pedidos -------------------------------------------------------------

    def executar(self, tarefa: Callable[[chess.engine.SimpleEngine], T], tempo_limite: float | None = None,
                 prioridade: int = PRIORIDADE_PARTIDA) -> T:
        """Põe a tarefa na fila e espera o resultado. A tarefa recebe o SimpleEngine."""
        if self._encerrado:
            raise MotorIndisponivel("O motor de xadrez já foi encerrado.")
        self._garantir_thread()
        futuro: Future = Future()
        self._fila.put((prioridade, next(self._ordem), (tarefa, futuro)))
        try:
            return futuro.result(timeout=tempo_limite)
        except TimeoutError as erro:
            futuro.cancel()
            raise MotorIndisponivel("O motor de xadrez demorou demais para responder.") from erro

    def analisar(self, board: chess.Board, limite: chess.engine.Limit, multipv: int = 1,
                 opcoes: dict | None = None, jogo: object = None,
                 prioridade: int = PRIORIDADE_PARTIDA) -> list[chess.engine.InfoDict]:
        """Analisa a posição e devolve as `multipv` melhores linhas (a melhor primeiro).

        `jogo` identifica a partida: quando muda, o motor recebe "ucinewgame" e limpa a memória
        (hash) da partida anterior. Assim uma partida não influencia a outra.
        """
        posicao = board.copy()
        limite = _com_teto(limite)

        def tarefa(engine):
            infos = engine.analyse(posicao, limite, multipv=multipv, options=opcoes or {}, game=jogo)
            return [info for info in infos if info.get("pv")]

        return self.executar(tarefa, _espera(limite), prioridade)

    def jogar(self, board: chess.Board, limite: chess.engine.Limit, opcoes: dict | None = None,
              jogo: object = None) -> chess.Move:
        """Pede um lance ao motor (usado pelos níveis que jogam com a força limitada do Stockfish)."""
        posicao = board.copy()
        limite = _com_teto(limite)

        def tarefa(engine):
            resultado = engine.play(posicao, limite, options=opcoes or {}, game=jogo)
            if resultado.move is None:
                raise MotorIndisponivel("O motor não devolveu nenhum lance.")
            return resultado.move

        return self.executar(tarefa, _espera(limite))

    def encerrar(self) -> None:
        """Fecha o processo do Stockfish e a thread da fila."""
        self._encerrado = True
        with self._trava:
            thread = self._thread
        if thread is not None and thread.is_alive():
            self._fila.put((_ENCERRAR, next(self._ordem), None))
            thread.join(timeout=10)
        else:
            self._fechar_engine()

    # ---- Thread da fila --------------------------------------------------------

    def _garantir_thread(self) -> None:
        with self._trava:
            if self._thread is None or not self._thread.is_alive():
                self._thread = threading.Thread(target=self._trabalhar, name="motor-stockfish", daemon=True)
                self._thread.start()

    def _trabalhar(self) -> None:
        while True:
            item = self._fila.get()[2]
            if item is None:
                break
            tarefa, futuro = item
            if not futuro.set_running_or_notify_cancel():
                continue  # quem pediu desistiu de esperar
            try:
                futuro.set_result(self._rodar(tarefa))
            except BaseException as erro:  # noqa: BLE001 - o erro volta para quem pediu
                futuro.set_exception(erro)
        self._fechar_engine()
        # Pedidos que chegaram depois do encerramento não ficam esperando para sempre
        while True:
            try:
                item = self._fila.get_nowait()[2]
            except queue.Empty:
                break
            if item is not None and item[1].set_running_or_notify_cancel():
                item[1].set_exception(MotorIndisponivel("O motor de xadrez foi encerrado."))

    def _rodar(self, tarefa: Callable[[chess.engine.SimpleEngine], Any]) -> Any:
        for tentativa in (1, 2):
            engine = self._abrir()
            try:
                return tarefa(engine)
            except (chess.engine.EngineTerminatedError, TimeoutError) as erro:
                log.warning("O Stockfish parou de responder (%s); reabrindo (tentativa %d)", erro, tentativa)
                self._fechar_engine()
                self.reinicios += 1
                if tentativa == 2:
                    raise MotorIndisponivel("O motor de xadrez parou de responder.") from erro
        raise AssertionError("inalcançável")

    def _abrir(self) -> chess.engine.SimpleEngine:
        if self._engine is not None:
            return self._engine
        if not self.exe.is_file():
            raise MotorIndisponivel("O Stockfish não foi encontrado. Rode o instalar.bat.")
        try:
            engine = chess.engine.SimpleEngine.popen_uci(str(self.exe), timeout=FOLGA_S, creationflags=SEM_JANELA)
            engine.configure(self.opcoes)
        except (OSError, chess.engine.EngineError, chess.engine.EngineTerminatedError, TimeoutError) as erro:
            log.exception("Não foi possível abrir o Stockfish")
            raise MotorIndisponivel("Não foi possível abrir o Stockfish.") from erro
        log.info("Stockfish aberto: %s", engine.id.get("name", "?"))
        self._engine = engine
        return engine

    def _fechar_engine(self) -> None:
        engine, self._engine = self._engine, None
        if engine is None:
            return
        try:
            engine.quit()
        except Exception:  # noqa: BLE001 - o processo pode já ter morrido
            try:
                engine.close()
            except Exception:  # noqa: BLE001
                pass
        log.info("Stockfish fechado")


def _com_teto(limite: chess.engine.Limit) -> chess.engine.Limit:
    """Garante um tempo máximo na busca; sem ele o python-chess esperaria para sempre."""
    if limite.time is not None:
        return limite
    return chess.engine.Limit(depth=limite.depth, nodes=limite.nodes, mate=limite.mate, time=TETO_BUSCA_S)


def _espera(limite: chess.engine.Limit) -> float:
    """Quanto quem pediu espera, no máximo, contando a fila e um possível reinício."""
    return 2 * (limite.time + FOLGA_S)
