"""Minhas posições (subfase 8.1): as posições que o professor salva para reabrir na aula.

Cada posição tem título, anotação, pasta (texto livre; "" = sem pasta), o FEN (legal: `conferir_fen`), o lado
de baixo do tabuleiro e as setas e círculos desenhados (a lista de formas do chessground, conferida aqui).
Tabela `posicoes` (migração 11). Usa a conexão compartilhada de `Partidas` (mesma trava).
"""

import json
import re

from .partidas import ErroPartida, Partidas, agora_texto
from .tabuleiro_analise import conferir_fen

MAX_TITULO = 80
MAX_ANOTACAO = 2000
MAX_PASTA = 40
MAX_DESENHOS = 64
PINCEIS = {"green", "red", "blue", "yellow", "paleGreen", "paleRed", "paleBlue", "paleGrey"}
CASA = re.compile(r"^[a-h][1-8]$")


def _texto(valor, maximo: int, linhas: bool = False) -> str:
    """Uma linha (espaços juntados) ou, com `linhas`, um texto com quebras de linha (a anotação)."""
    texto = str(valor or "")
    if linhas:
        return "\n".join(" ".join(l.split()) for l in texto.strip().splitlines())[:maximo].strip()
    return " ".join(texto.split())[:maximo]


def limpar_desenhos(desenhos) -> list[dict]:
    """Só as formas que o chessground entende: {orig: casa, dest?: casa, brush: cor}. O resto é ignorado."""
    if not isinstance(desenhos, list):
        return []
    limpos = []
    for forma in desenhos[:MAX_DESENHOS]:
        if not isinstance(forma, dict) or not CASA.match(str(forma.get("orig", ""))):
            continue
        item = {"orig": forma["orig"], "brush": forma.get("brush") if forma.get("brush") in PINCEIS else "green"}
        if forma.get("dest") is not None:
            if not CASA.match(str(forma["dest"])):
                continue
            if forma["dest"] != forma["orig"]:
                item["dest"] = forma["dest"]
        limpos.append(item)
    return limpos


def _publica(linha) -> dict:
    return {"id": linha["id"], "titulo": linha["titulo"], "anotacao": linha["anotacao"], "pasta": linha["pasta"],
            "fen": linha["fen"], "orientacao": linha["orientacao"],
            "desenhos": limpar_desenhos(json.loads(linha["desenhos"] or "[]")),
            "criada_em": linha["criada_em"], "atualizada_em": linha["atualizada_em"]}


class Posicoes:
    def __init__(self, partidas: Partidas):
        self.partidas = partidas

    def _validar(self, dados: dict, parcial: bool = False) -> dict:
        campos: dict = {}
        if not parcial or "titulo" in dados:
            titulo = _texto(dados.get("titulo"), MAX_TITULO)
            if not titulo:
                raise ErroPartida("Dê um título à posição (por exemplo, \"Garfo de cavalo — aula 3\").")
            campos["titulo"] = titulo
        if not parcial or "anotacao" in dados:
            campos["anotacao"] = _texto(dados.get("anotacao"), MAX_ANOTACAO, linhas=True)
        if not parcial or "pasta" in dados:
            campos["pasta"] = _texto(dados.get("pasta"), MAX_PASTA)
        if not parcial or "fen" in dados:
            conferida = conferir_fen(str(dados.get("fen") or ""))
            if not conferida["ok"]:
                raise ErroPartida("A posição não vale pelas regras: " + " ".join(conferida["problemas"]))
            campos["fen"] = conferida["fen"]
        if not parcial or "orientacao" in dados:
            campos["orientacao"] = "pretas" if dados.get("orientacao") == "pretas" else "brancas"
        if not parcial or "desenhos" in dados:
            campos["desenhos"] = json.dumps(limpar_desenhos(dados.get("desenhos")), ensure_ascii=False)
        return campos

    def listar(self, pasta: str | None = None) -> dict:
        """As posições (de uma pasta, se pedida; as mais novas primeiro) e todas as pastas com a contagem."""
        if pasta is None:
            linhas = self.partidas.consultar("SELECT * FROM posicoes ORDER BY atualizada_em DESC, id DESC")
        else:
            linhas = self.partidas.consultar("SELECT * FROM posicoes WHERE pasta = ? ORDER BY atualizada_em DESC,"
                                             " id DESC", (_texto(pasta, MAX_PASTA),))
        pastas = self.partidas.consultar("SELECT pasta, COUNT(*) AS n FROM posicoes GROUP BY pasta"
                                         " ORDER BY pasta = '', pasta COLLATE NOCASE")
        total = self.partidas.consultar("SELECT COUNT(*) FROM posicoes")[0][0]
        return {"posicoes": [_publica(l) for l in linhas], "total": total,
                "pastas": [{"nome": l["pasta"], "quantas": l["n"]} for l in pastas]}

    def obter(self, posicao_id: int) -> dict:
        linhas = self.partidas.consultar("SELECT * FROM posicoes WHERE id = ?", (posicao_id,))
        if not linhas:
            raise ErroPartida("Posição não encontrada.", 404)
        return _publica(linhas[0])

    def criar(self, dados: dict) -> dict:
        campos = self._validar(dados)
        agora = agora_texto()
        cursor = self.partidas.executar(
            "INSERT INTO posicoes (titulo, anotacao, pasta, fen, orientacao, desenhos, criada_em, atualizada_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (campos["titulo"], campos["anotacao"], campos["pasta"], campos["fen"], campos["orientacao"],
             campos["desenhos"], agora, agora))
        return self.obter(cursor.lastrowid)

    def atualizar(self, posicao_id: int, dados: dict) -> dict:
        self.obter(posicao_id)
        campos = self._validar(dados, parcial=True)
        if campos:
            sets = ", ".join(f"{c} = ?" for c in campos)
            self.partidas.executar(f"UPDATE posicoes SET {sets}, atualizada_em = ? WHERE id = ?",
                                   (*campos.values(), agora_texto(), posicao_id))
        return self.obter(posicao_id)

    def apagar(self, posicao_id: int) -> None:
        self.obter(posicao_id)
        self.partidas.executar("DELETE FROM posicoes WHERE id = ?", (posicao_id,))
