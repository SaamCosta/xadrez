"""Progresso do jogador nos puzzles (3.2), gravado no dados/xadrez.db (o puzzles.db é só leitura).

- `ratings` (tipo `puzzles`) + `historico_ratings`: o rating de puzzles em Glicko-2 (glicko2.py).
  Só a PRIMEIRA vez que o jogador vê um puzzle muda o rating (como no Lichess).
- `puzzles_progresso`: um registro por puzzle visto, com a repetição dos erros: um puzzle errado volta
  em 1 dia; acertado na revisão, volta em 3, depois 7, depois 14; acertado no de 14, sai da revisão.
  Errado de novo, recomeça em 1.
- `puzzles_tentativas` (migração 4): cada tentativa, para o "hoje", a sequência de dias e a taxa de
  acerto por tema.

`agora` pode ser trocado nos testes (datas adiantadas).
"""

import logging
import sqlite3
import threading
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from . import glicko2
from .banco import conectar, migrar

log = logging.getLogger(__name__)

INTERVALOS_DIAS = (1, 3, 7, 14)
MODOS = ("nivel", "tema", "revisao")


def proximo_intervalo(intervalo: int | None, acertou: bool) -> int | None:
    """Intervalo (dias) até a próxima revisão. None = fora da revisão.

    Errou: volta em 1 dia. Acertou um puzzle que estava na revisão: o próximo intervalo da lista
    (o último, 14, tira o puzzle da revisão). Acertou um puzzle que não estava na revisão: nada muda."""
    if not acertou:
        return INTERVALOS_DIAS[0]
    if intervalo is None:
        return None
    seguintes = [dias for dias in INTERVALOS_DIAS if dias > intervalo]
    return seguintes[0] if seguintes else None


def sequencia_de_dias(datas: list[date], hoje: date) -> dict:
    """Dias seguidos com pelo menos um puzzle, contando até hoje (ou até ontem, se hoje ainda não teve)."""
    dias = set(datas)
    hoje_feito = hoje in dias
    dia = hoje if hoje_feito else hoje - timedelta(days=1)
    total = 0
    while dia in dias:
        total += 1
        dia -= timedelta(days=1)
    return {"dias": total, "hoje_feito": hoje_feito}


class ProgressoPuzzles:
    def __init__(self, arquivo: Path | str | None = None, agora: Callable[[], datetime] = datetime.now):
        self.arquivo = arquivo or ":memory:"
        self.agora = agora
        self._trava = threading.RLock()
        self._conexao: sqlite3.Connection | None = None

    # ---- Banco --------------------------------------------------------------------------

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

    # ---- Rating -------------------------------------------------------------------------

    def _rating_gravado(self) -> tuple[glicko2.Rating, date | None]:
        linhas = self._consultar("SELECT valor, rd, volatilidade, atualizado_em FROM ratings WHERE tipo = 'puzzles'")
        if not linhas:
            return glicko2.Rating(), None
        linha = linhas[0]
        return glicko2.Rating(linha["valor"], linha["rd"], linha["volatilidade"]), date.fromisoformat(
            linha["atualizado_em"][:10])

    def rating(self) -> glicko2.Rating:
        """O rating atual, com a incerteza aumentada pelos dias sem puzzles."""
        atual, quando = self._rating_gravado()
        return glicko2.envelhecer(atual, (self.hoje() - quando).days) if quando else atual

    def _atualizar_rating(self, conexao: sqlite3.Connection, rating_puzzle: int, rd_puzzle: int,
                          acertou: bool) -> tuple[glicko2.Rating, glicko2.Rating]:
        antes = self.rating()
        depois = glicko2.atualizar(antes, [(rating_puzzle, rd_puzzle, 1.0 if acertou else 0.0)])
        quando = self.agora().isoformat(timespec="seconds")
        conexao.execute(
            "INSERT INTO ratings (tipo, valor, rd, volatilidade, atualizado_em) VALUES ('puzzles', ?, ?, ?, ?) "
            "ON CONFLICT (tipo) DO UPDATE SET valor = excluded.valor, rd = excluded.rd, "
            "volatilidade = excluded.volatilidade, atualizado_em = excluded.atualizado_em",
            (depois.valor, depois.rd, depois.volatilidade, quando))
        conexao.execute("INSERT INTO historico_ratings (tipo, valor, rd, registrado_em) VALUES ('puzzles', ?, ?, ?)",
                        (depois.valor, depois.rd, quando))
        return antes, depois

    # ---- Puzzles vistos e revisão ---------------------------------------------------------

    def vistos(self) -> set[str]:
        return {linha[0] for linha in self._consultar("SELECT puzzle_id FROM puzzles_progresso")}

    def revisoes_pendentes(self) -> list[str]:
        """Puzzles que já devem ser revisados (a data chegou), os mais atrasados primeiro."""
        linhas = self._consultar(
            "SELECT puzzle_id FROM puzzles_progresso WHERE proxima_revisao IS NOT NULL AND proxima_revisao <= ? "
            "ORDER BY proxima_revisao, ultimo_em", (self.hoje().isoformat(),))
        return [linha[0] for linha in linhas]

    def tirar_da_revisao(self, puzzle_id: str) -> None:
        """Para um puzzle que não existe mais no banco (o usuário baixou os puzzles de novo)."""
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute("UPDATE puzzles_progresso SET proxima_revisao = NULL, intervalo_dias = NULL "
                                "WHERE puzzle_id = ?", (puzzle_id,))

    def resumo_revisao(self) -> dict:
        hoje = self.hoje().isoformat()
        linha = self._consultar(
            "SELECT SUM(proxima_revisao <= ?) AS pendentes, COUNT(proxima_revisao) AS na_fila, "
            "MIN(CASE WHEN proxima_revisao > ? THEN proxima_revisao END) AS proxima "
            "FROM puzzles_progresso WHERE proxima_revisao IS NOT NULL", (hoje, hoje))[0]
        return {"pendentes": linha["pendentes"] or 0, "na_fila": linha["na_fila"] or 0, "proxima": linha["proxima"]}

    # ---- Registrar uma tentativa ------------------------------------------------------------

    def registrar(self, puzzle: dict, modo: str, tema: str | None, primeira: bool, acertou: bool) -> dict:
        """Grava o resultado de um puzzle: o rating (só na primeira vez), a revisão e a tentativa.

        Chamado uma vez por tentativa: no primeiro erro (ou dica, ou "ver solução") ou ao resolver sem erro.
        Devolve o id da tentativa, o rating antes/depois (ou None) e a próxima revisão."""
        if modo not in MODOS:
            raise ValueError(f"modo desconhecido: {modo}")
        agora = self.agora()
        hoje = agora.date()
        quando = agora.isoformat(timespec="seconds")
        with self._trava:
            conexao = self._banco()
            with conexao:
                rating = None
                if primeira:
                    antes, depois = self._atualizar_rating(conexao, puzzle["rating"], puzzle["rating_desvio"], acertou)
                    rating = {"antes": antes, "depois": depois}
                linha = conexao.execute("SELECT intervalo_dias FROM puzzles_progresso WHERE puzzle_id = ?",
                                        (puzzle["id"],)).fetchone()
                intervalo = proximo_intervalo(linha["intervalo_dias"] if linha else None, acertou)
                proxima = (hoje + timedelta(days=intervalo)).isoformat() if intervalo else None
                conexao.execute(
                    "INSERT INTO puzzles_progresso (puzzle_id, tentativas, acertos, ultimo_em, proxima_revisao, "
                    "intervalo_dias) VALUES (?, 1, ?, ?, ?, ?) ON CONFLICT (puzzle_id) DO UPDATE SET "
                    "tentativas = tentativas + 1, acertos = acertos + excluded.acertos, ultimo_em = excluded.ultimo_em, "
                    "proxima_revisao = excluded.proxima_revisao, intervalo_dias = excluded.intervalo_dias",
                    (puzzle["id"], int(acertou), quando, proxima, intervalo))
                cursor = conexao.execute(
                    "INSERT INTO puzzles_tentativas (puzzle_id, feita_em, data, modo, tema, primeira, acertou, "
                    "rating_puzzle, temas, rating_antes, rating_depois) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (puzzle["id"], quando, hoje.isoformat(), modo, tema, int(primeira), int(acertou), puzzle["rating"],
                     " ".join(puzzle["temas"]), rating["antes"].valor if rating else None,
                     rating["depois"].valor if rating else None))
        saiu = linha is not None and linha["intervalo_dias"] is not None and intervalo is None
        return {"id": cursor.lastrowid, "rating": rating,
                "revisao": {"proxima": proxima, "intervalo": intervalo, "saiu": saiu}}

    def completar(self, tentativa_id: int, erros: int, dica: bool, viu_solucao: bool, concluiu: bool) -> None:
        """Os detalhes da tentativa, gravados quando o puzzle termina (depois do registro)."""
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute("UPDATE puzzles_tentativas SET erros = ?, dica = ?, viu_solucao = ?, concluiu = ? "
                                "WHERE id = ?", (erros, int(dica), int(viu_solucao), int(concluiu), tentativa_id))

    # ---- Painel -----------------------------------------------------------------------------

    def hoje_e_sequencia(self) -> dict:
        hoje = self.hoje()
        datas = [date.fromisoformat(linha[0]) for linha in self._consultar(
            "SELECT DISTINCT data FROM puzzles_tentativas")]
        linha = self._consultar("SELECT COUNT(*) AS feitos, SUM(acertou) AS certos FROM puzzles_tentativas "
                                "WHERE data = ?", (hoje.isoformat(),))[0]
        return {"hoje": {"feitos": linha["feitos"], "certos": linha["certos"] or 0},
                "sequencia": sequencia_de_dias(datas, hoje)}

    def painel(self) -> dict:
        rating = self.rating()
        jogos = self._consultar("SELECT COUNT(*) FROM historico_ratings WHERE tipo = 'puzzles'")[0][0]
        return {
            "data": self.hoje().isoformat(),
            "rating": {"valor": round(rating.valor), "rd": round(rating.rd), "provisorio": rating.provisorio,
                       "jogos": jogos},
            **self.hoje_e_sequencia(),
            "revisao": self.resumo_revisao(),
        }

    def acertos_por_tema(self) -> dict[str, dict]:
        """Por tema: quantos puzzles o jogador viu pela primeira vez e quantos acertou de primeira."""
        contagem: dict[str, dict] = {}
        for linha in self._consultar("SELECT temas, acertou FROM puzzles_tentativas WHERE primeira = 1"):
            for tema in linha["temas"].split():
                item = contagem.setdefault(tema, {"tentativas": 0, "acertos": 0})
                item["tentativas"] += 1
                item["acertos"] += linha["acertou"]
        return contagem

    def historico(self, limite: int = 100) -> list[dict]:
        linhas = self._consultar("SELECT valor, rd, registrado_em FROM historico_ratings WHERE tipo = 'puzzles' "
                                 "ORDER BY id DESC LIMIT ?", (limite,))
        return [{"valor": round(l["valor"]), "rd": round(l["rd"]), "em": l["registrado_em"]} for l in reversed(linhas)]
