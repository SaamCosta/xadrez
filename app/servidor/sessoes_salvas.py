"""Sessões dos treinos gravadas no banco (7.1): fechar o app no meio de uma lição, de um final ou de uma
linha de abertura e abrir de novo continua do mesmo ponto.

Tabela `sessoes_treino` (migração 10): uma linha por treino em andamento, com a chave
- `licao` + o id da lição;
- `final` + o id do final;
- `abertura` + `praticar:<id da abertura>` ou `revisao:<id da abertura>` (`revisao:*` = todas).

`estado` é um JSON com o que a sessão precisa para continuar (ver `para_json` de cada treino) e `versao`
é uma impressão digital do conteúdo usado (a lição, o final ou a linha). Se o conteúdo mudou numa versão
nova do app (ou foi removido), a sessão salva é descartada e o treino recomeça do início: o que já foi
gravado no progresso (estrelas, posições respondidas, tentativas) continua lá. Ver a seção 4 do ROADMAP.

As sessões continuam vivendo na memória enquanto o app está aberto; o banco é só a cópia que sobrevive
a fechar e abrir. Uma sessão terminada (ou recomeçada) sai do banco.
"""

import hashlib
import json
import logging
import sqlite3
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .banco import conectar, migrar

log = logging.getLogger(__name__)

TIPOS = ("licao", "final", "abertura")


def impressao(conteudo: object) -> str:
    """Uma impressão digital curta do conteúdo (muda se qualquer coisa do conteúdo mudar)."""
    texto = json.dumps(conteudo, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()[:16]


class SessoesSalvas:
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

    def salvar(self, tipo: str, chave: str, versao: str, estado: dict) -> None:
        """Grava (ou troca) a sessão em andamento. Uma falha aqui não pode atrapalhar o treino."""
        try:
            texto = json.dumps(estado, ensure_ascii=False)
            with self._trava:
                conexao = self._banco()
                with conexao:
                    conexao.execute(
                        "INSERT INTO sessoes_treino (tipo, chave, versao, estado, atualizada_em) VALUES (?, ?, ?, ?, ?) "
                        "ON CONFLICT (tipo, chave) DO UPDATE SET versao = excluded.versao, estado = excluded.estado, "
                        "atualizada_em = excluded.atualizada_em",
                        (tipo, chave, versao, texto, self.agora().isoformat(timespec="seconds")))
        except (sqlite3.Error, TypeError, ValueError):
            log.exception("Não foi possível gravar a sessão %s %s", tipo, chave)

    def ler(self, tipo: str, chave: str) -> tuple[str, dict] | None:
        """(versao, estado) da sessão salva, ou None. Um estado ilegível é apagado."""
        try:
            with self._trava:
                linha = self._banco().execute("SELECT versao, estado FROM sessoes_treino WHERE tipo = ? AND chave = ?",
                                              (tipo, chave)).fetchone()
        except sqlite3.Error:
            log.exception("Não foi possível ler a sessão %s %s", tipo, chave)
            return None
        if linha is None:
            return None
        try:
            estado = json.loads(linha["estado"])
            if not isinstance(estado, dict):
                raise ValueError("estado não é um objeto")
        except ValueError:
            log.warning("Sessão salva ilegível (%s %s): descartada", tipo, chave)
            self.apagar(tipo, chave)
            return None
        return linha["versao"], estado

    def apagar(self, tipo: str, chave: str) -> None:
        try:
            with self._trava:
                conexao = self._banco()
                with conexao:
                    conexao.execute("DELETE FROM sessoes_treino WHERE tipo = ? AND chave = ?", (tipo, chave))
        except sqlite3.Error:
            log.exception("Não foi possível apagar a sessão %s %s", tipo, chave)

    def chaves(self, tipo: str) -> list[str]:
        with self._trava:
            linhas = self._banco().execute("SELECT chave FROM sessoes_treino WHERE tipo = ? ORDER BY chave",
                                           (tipo,)).fetchall()
        return [linha["chave"] for linha in linhas]
