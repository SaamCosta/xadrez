"""Progresso do jogador no treino de finais (4.4), gravado na tabela `finais_progresso` do dados/xadrez.db.

A tabela existe desde a migração 1 (sem mudança de esquema): uma linha por final que o jogador já abriu.
- `tentativas`: quantas vezes uma posição do final foi começada (abrir, "Tentar de novo", "Outra posição").
- `sucessos_seguidos`: quantas vezes seguidas o jogador cumpriu o objetivo SEM a seta do computador.
  Falhar (ou desistir no meio) volta a zero; cumprir usando a seta também volta a zero (a dica em
  texto, que só explica a técnica, não atrapalha).
- `estrelas` (nunca diminuem): 1 = cumpriu o objetivo (mesmo com a seta); 2 = cumpriu sem a seta;
  3 = dominado (3 sucessos seguidos sem a seta).
- `status`: `novo` (padrão da tabela), `tentado`, `vencido` (cumpriu pelo menos uma vez) ou `dominado`.
- `ultimo_em`: a última vez que o jogador treinou o final.

`agora` pode ser trocado nos testes.
"""

import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .banco import conectar, marcar_dia, migrar

SUCESSOS_PARA_DOMINAR = 3


def estrelas_do_resultado(sucesso: bool, com_seta: bool, seguidos: int) -> int:
    """As estrelas que uma tentativa vale (o gravado fica com o máximo)."""
    if seguidos >= SUCESSOS_PARA_DOMINAR:
        return 3
    if sucesso:
        return 1 if com_seta else 2
    return 0


def status_por(estrelas: int, tentou: bool) -> str:
    if estrelas >= 3:
        return "dominado"
    if estrelas >= 1:
        return "vencido"
    return "tentado" if tentou else "novo"


class ProgressoFinais:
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
        """{id: {status, estrelas, ultimo_em, sucessos_seguidos, tentativas}} dos finais já abertos."""
        with self._trava:
            linhas = self._banco().execute(
                "SELECT id, status, estrelas, ultimo_em, sucessos_seguidos, tentativas FROM finais_progresso").fetchall()
        return {linha["id"]: dict(linha) for linha in linhas}

    def um(self, final_id: str) -> dict:
        return self.todos().get(final_id) or {"id": final_id, "status": "novo", "estrelas": 0, "ultimo_em": None,
                                              "sucessos_seguidos": 0, "tentativas": 0}

    def comecar(self, final_id: str) -> None:
        """O jogador começou uma posição do final: conta uma tentativa."""
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute(
                    "INSERT INTO finais_progresso (id, status, ultimo_em, tentativas) VALUES (?, 'tentado', ?, 1) "
                    "ON CONFLICT (id) DO UPDATE SET tentativas = tentativas + 1, ultimo_em = excluded.ultimo_em, "
                    "status = CASE WHEN status = 'novo' THEN 'tentado' ELSE status END",
                    (final_id, self._quando()))
                marcar_dia(conexao, "final", self._quando())

    def registrar(self, final_id: str, sucesso: bool, com_seta: bool = False) -> dict:
        """Grava o resultado de uma tentativa e devolve o antes e o depois."""
        with self._trava:
            conexao = self._banco()
            antes = self.um(final_id)
            seguidos = antes["sucessos_seguidos"] + 1 if sucesso and not com_seta else 0
            estrelas = max(antes["estrelas"], estrelas_do_resultado(sucesso, com_seta, seguidos))
            status = status_por(estrelas, tentou=True)
            with conexao:
                conexao.execute(
                    "INSERT INTO finais_progresso (id, status, estrelas, ultimo_em, sucessos_seguidos, tentativas) "
                    "VALUES (?, ?, ?, ?, ?, 1) "
                    "ON CONFLICT (id) DO UPDATE SET status = excluded.status, estrelas = excluded.estrelas, "
                    "ultimo_em = excluded.ultimo_em, sucessos_seguidos = excluded.sucessos_seguidos",
                    (final_id, status, estrelas, self._quando(), seguidos))
                marcar_dia(conexao, "final", self._quando())
        return {
            "sucesso": sucesso, "com_seta": com_seta, "sucessos_seguidos": seguidos,
            "sucessos_antes": antes["sucessos_seguidos"],
            "para_dominar": SUCESSOS_PARA_DOMINAR, "estrelas": estrelas, "estrelas_antes": antes["estrelas"],
            "status": status, "status_antes": antes["status"],
            "dominou_agora": status == "dominado" and antes["status"] != "dominado",
        }
