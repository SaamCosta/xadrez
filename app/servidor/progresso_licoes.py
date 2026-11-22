"""Progresso do jogador nas lições (4.1), gravado na tabela `licoes_progresso` do dados/xadrez.db.

Uma linha por lição que o jogador já abriu: `status` (`iniciada` ou `concluida`), `estrelas` (o melhor
resultado, de 1 a 3), `iniciada_em` (a primeira vez), `concluida_em` (a primeira conclusão) e
`tentativas` (quantas vezes a lição foi começada). O desbloqueio não é gravado: uma lição está
liberada quando a anterior da trilha está concluída (ver treino_licoes.py).
"""

import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .banco import conectar, marcar_dia, migrar


class ProgressoLicoes:
    def __init__(self, arquivo: Path | str | None = None, agora: Callable[[], datetime] = datetime.now):
        self.arquivo = arquivo or ":memory:"
        self.agora = agora
        self._trava = threading.RLock()
        self._conexao: sqlite3.Connection | None = None

    def _banco(self) -> sqlite3.Connection:
        if self._conexao is None:
            conexao = conectar(self.arquivo, compartilhada=True)
            migrar(conexao)
            self._conexao = conexao
        return self._conexao

    def fechar(self) -> None:
        with self._trava:
            if self._conexao is not None:
                self._conexao.close()
                self._conexao = None

    def _quando(self) -> str:
        return self.agora().isoformat(timespec="seconds")

    def todos(self) -> dict[str, dict]:
        """O progresso de cada lição já aberta: {id: {status, estrelas, tentativas, ...}}."""
        with self._trava:
            linhas = self._banco().execute(
                "SELECT id, status, estrelas, iniciada_em, concluida_em, tentativas FROM licoes_progresso").fetchall()
        return {linha["id"]: dict(linha) for linha in linhas}

    def concluidas(self) -> set[str]:
        return {licao_id for licao_id, linha in self.todos().items() if linha["status"] == "concluida"}

    def iniciar(self, licao_id: str) -> None:
        """O jogador começou a lição (de novo, se já tinha feito): conta uma tentativa."""
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute(
                    "INSERT INTO licoes_progresso (id, status, iniciada_em, tentativas) VALUES (?, 'iniciada', ?, 1) "
                    "ON CONFLICT (id) DO UPDATE SET tentativas = tentativas + 1, "
                    "iniciada_em = COALESCE(iniciada_em, excluded.iniciada_em)",
                    (licao_id, self._quando()))
                marcar_dia(conexao, "licao", self._quando())

    def concluir(self, licao_id: str, estrelas: int) -> dict:
        """Grava a conclusão e fica com o melhor número de estrelas. Devolve o antes e o depois."""
        with self._trava:
            conexao = self._banco()
            antes = conexao.execute("SELECT status, estrelas FROM licoes_progresso WHERE id = ?",
                                    (licao_id,)).fetchone()
            primeira_vez = antes is None or antes["status"] != "concluida"
            estrelas_antes = antes["estrelas"] if antes else 0
            melhor = max(estrelas, estrelas_antes)
            quando = self._quando()
            with conexao:
                conexao.execute(
                    "INSERT INTO licoes_progresso (id, status, estrelas, iniciada_em, concluida_em, tentativas) "
                    "VALUES (?, 'concluida', ?, ?, ?, 1) "
                    "ON CONFLICT (id) DO UPDATE SET status = 'concluida', estrelas = excluded.estrelas, "
                    "concluida_em = COALESCE(concluida_em, excluded.concluida_em)",
                    (licao_id, melhor, quando, quando))
                marcar_dia(conexao, "licao", quando)
        return {"primeira_vez": primeira_vez, "estrelas_antes": estrelas_antes, "melhor": melhor}
