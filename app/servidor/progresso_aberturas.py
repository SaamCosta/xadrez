"""Progresso do jogador no treino de aberturas (4.3), gravado no dados/xadrez.db.

- `aberturas_posicoes` (migração 5): a repetição espaçada POR POSIÇÃO. Cada posição do repertório em
  que o jogador tem a vez é um "cartão": respondida pela primeira vez, volta em 1 dia; acertada quando
  a data chegou, volta em 3, depois 7, depois 14 dias; acertada no de 14, está dominada (sai da
  revisão). Errada em qualquer momento (praticando ou revisando), recomeça em 1 dia. Acertar ANTES da
  data não muda nada (praticar a mesma linha cinco vezes no mesmo dia não "domina" a posição).
- `aberturas_linhas` (migração 5): o que já foi feito em cada linha (vista no Aprender, quantas vezes
  praticada e quantas sem erro).
- `aberturas_progresso` (migração 1): o resumo de cada abertura: `status` (`iniciada`, `aprendida`,
  `praticada`, `dominada`), `estrelas` (0 a 3), `ultimo_em`, `proxima_revisao` (a mais próxima das
  posições) e o total de `acertos` e `erros`.

`agora` pode ser trocado nos testes (datas adiantadas).
"""

import sqlite3
import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from .banco import conectar, marcar_dia, migrar

INTERVALOS_DIAS = (1, 3, 7, 14)
STATUS_POR_ESTRELAS = {0: "iniciada", 1: "aprendida", 2: "praticada", 3: "dominada"}


def proximo_intervalo(intervalo: int | None, proxima: date | None, hoje: date, acertou: bool) -> tuple[int, bool]:
    """(intervalo em dias, agendar?) depois de uma resposta. `agendar=False` = a data não muda.

    `intervalo` e `proxima` são os gravados (None/None = posição nova; 14/None = dominada)."""
    if not acertou:
        return INTERVALOS_DIAS[0], True
    if intervalo is None:
        return INTERVALOS_DIAS[0], True          # primeira vez: confere amanhã
    if proxima is None or proxima > hoje:
        return intervalo, False                  # dominada, ou ainda não era dia de revisar
    seguintes = [dias for dias in INTERVALOS_DIAS if dias > intervalo]
    return (seguintes[0], True) if seguintes else (INTERVALOS_DIAS[-1], False)


class ProgressoAberturas:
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

    def _consultar(self, sql: str, parametros: tuple = ()) -> list[sqlite3.Row]:
        with self._trava:
            return self._banco().execute(sql, parametros).fetchall()

    def fechar(self) -> None:
        with self._trava:
            if self._conexao is not None:
                self._conexao.close()
                self._conexao = None

    def hoje(self) -> date:
        return self.agora().date()

    def _quando(self) -> str:
        return self.agora().isoformat(timespec="seconds")

    # ---- Posições (repetição espaçada) ---------------------------------------------------------

    def registrar_posicao(self, abertura: str, posicao: str, acertou: bool) -> dict:
        """Grava uma resposta do jogador numa posição do repertório e devolve a nova situação."""
        hoje = self.hoje()
        with self._trava:
            conexao = self._banco()
            linha = conexao.execute("SELECT intervalo_dias, proxima_revisao FROM aberturas_posicoes "
                                    "WHERE abertura = ? AND posicao = ?", (abertura, posicao)).fetchone()
            intervalo_antes = linha["intervalo_dias"] if linha else None
            proxima_antes = date.fromisoformat(linha["proxima_revisao"]) if linha and linha["proxima_revisao"] else None
            intervalo, agendar = proximo_intervalo(intervalo_antes, proxima_antes, hoje, acertou)
            vencida = proxima_antes is not None and proxima_antes <= hoje
            if agendar:
                proxima = hoje + timedelta(days=intervalo)
            elif acertou and vencida:
                proxima = None                       # acertou a de 14 dias: dominada
            else:
                proxima = proxima_antes
            with conexao:
                conexao.execute(
                    "INSERT INTO aberturas_posicoes (abertura, posicao, acertos, erros, ultimo_em, proxima_revisao, "
                    "intervalo_dias) VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (abertura, posicao) DO UPDATE SET "
                    "acertos = acertos + excluded.acertos, erros = erros + excluded.erros, "
                    "ultimo_em = excluded.ultimo_em, proxima_revisao = excluded.proxima_revisao, "
                    "intervalo_dias = excluded.intervalo_dias",
                    (abertura, posicao, int(acertou), int(not acertou), self._quando(),
                     proxima.isoformat() if proxima else None, intervalo))
                conexao.execute(
                    "INSERT INTO aberturas_progresso (id, status, ultimo_em, acertos, erros) VALUES (?, 'iniciada', ?, ?, ?) "
                    "ON CONFLICT (id) DO UPDATE SET ultimo_em = excluded.ultimo_em, "
                    "acertos = acertos + excluded.acertos, erros = erros + excluded.erros",
                    (abertura, self._quando(), int(acertou), int(not acertou)))
                self._atualizar_proxima(conexao, abertura)
                marcar_dia(conexao, "abertura", self._quando())
        return {
            "nova": linha is None, "vencida": vencida, "intervalo": intervalo,
            "proxima": proxima.isoformat() if proxima else None,
            "dominada": proxima is None, "mudou": agendar or (acertou and vencida),
        }

    @staticmethod
    def _atualizar_proxima(conexao: sqlite3.Connection, abertura: str) -> None:
        conexao.execute("UPDATE aberturas_progresso SET proxima_revisao = (SELECT MIN(proxima_revisao) FROM "
                        "aberturas_posicoes WHERE abertura = ?) WHERE id = ?", (abertura, abertura))

    def posicoes(self, abertura: str) -> dict[str, dict]:
        linhas = self._consultar("SELECT posicao, acertos, erros, ultimo_em, proxima_revisao, intervalo_dias "
                                 "FROM aberturas_posicoes WHERE abertura = ?", (abertura,))
        return {linha["posicao"]: dict(linha) for linha in linhas}

    def revisoes_pendentes(self, abertura: str | None = None) -> list[tuple[str, str]]:
        """(abertura, posição) das posições cuja data chegou, as mais atrasadas primeiro."""
        filtro = "AND abertura = ?" if abertura else ""
        parametros = (self.hoje().isoformat(),) + ((abertura,) if abertura else ())
        linhas = self._consultar(
            "SELECT abertura, posicao FROM aberturas_posicoes WHERE proxima_revisao IS NOT NULL "
            f"AND proxima_revisao <= ? {filtro} ORDER BY proxima_revisao, ultimo_em, posicao", parametros)
        return [(linha["abertura"], linha["posicao"]) for linha in linhas]

    def tirar_da_revisao(self, abertura: str, posicao: str) -> None:
        """Para uma posição que saiu do repertório (o conteúdo mudou)."""
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute("UPDATE aberturas_posicoes SET proxima_revisao = NULL, intervalo_dias = NULL "
                                "WHERE abertura = ? AND posicao = ?", (abertura, posicao))
                self._atualizar_proxima(conexao, abertura)

    def resumo_revisao(self) -> dict:
        hoje = self.hoje().isoformat()
        linha = self._consultar(
            "SELECT SUM(proxima_revisao <= ?) AS pendentes, COUNT(proxima_revisao) AS na_fila, "
            "MIN(CASE WHEN proxima_revisao > ? THEN proxima_revisao END) AS proxima "
            "FROM aberturas_posicoes WHERE proxima_revisao IS NOT NULL", (hoje, hoje))[0]
        return {"pendentes": linha["pendentes"] or 0, "na_fila": linha["na_fila"] or 0, "proxima": linha["proxima"],
                "data": hoje}

    # ---- Linhas ----------------------------------------------------------------------------------

    def linhas(self, abertura: str) -> dict[str, dict]:
        linhas = self._consultar("SELECT linha, vista_em, praticada_em, praticas, sem_erro FROM aberturas_linhas "
                                 "WHERE abertura = ?", (abertura,))
        return {linha["linha"]: dict(linha) for linha in linhas}

    def marcar_vista(self, abertura: str, linha: str) -> None:
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute(
                    "INSERT INTO aberturas_linhas (abertura, linha, vista_em) VALUES (?, ?, ?) "
                    "ON CONFLICT (abertura, linha) DO UPDATE SET vista_em = COALESCE(vista_em, excluded.vista_em)",
                    (abertura, linha, self._quando()))
                marcar_dia(conexao, "abertura", self._quando())

    def registrar_pratica(self, abertura: str, linha: str, sem_erro: bool) -> None:
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute(
                    "INSERT INTO aberturas_linhas (abertura, linha, praticada_em, praticas, sem_erro) "
                    "VALUES (?, ?, ?, 1, ?) ON CONFLICT (abertura, linha) DO UPDATE SET "
                    "praticada_em = excluded.praticada_em, praticas = praticas + 1, "
                    "sem_erro = sem_erro + excluded.sem_erro", (abertura, linha, self._quando(), int(sem_erro)))
                marcar_dia(conexao, "abertura", self._quando())

    # ---- Resumo de cada abertura -------------------------------------------------------------------

    def aberturas(self) -> dict[str, dict]:
        linhas = self._consultar("SELECT id, status, estrelas, ultimo_em, proxima_revisao, acertos, erros "
                                 "FROM aberturas_progresso")
        return {linha["id"]: dict(linha) for linha in linhas}

    def gravar_estrelas(self, abertura: str, estrelas: int) -> None:
        """As estrelas (e o status) de uma abertura; nunca diminuem."""
        with self._trava:
            conexao = self._banco()
            antes = conexao.execute("SELECT estrelas FROM aberturas_progresso WHERE id = ?", (abertura,)).fetchone()
            melhor = max(estrelas, antes["estrelas"] if antes else 0)
            with conexao:
                conexao.execute(
                    "INSERT INTO aberturas_progresso (id, status, estrelas, ultimo_em) VALUES (?, ?, ?, ?) "
                    "ON CONFLICT (id) DO UPDATE SET status = excluded.status, estrelas = excluded.estrelas, "
                    "ultimo_em = excluded.ultimo_em",
                    (abertura, STATUS_POR_ESTRELAS[melhor], melhor, self._quando()))
