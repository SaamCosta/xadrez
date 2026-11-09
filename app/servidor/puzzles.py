"""Banco de puzzles (dados/puzzles.db), separado do banco do usuário (dados/xadrez.db).

O banco é refeito inteiro a cada importação (`importacao_puzzles.py`): é gravado num arquivo
temporário e só troca o antigo no fim. Por isso não tem migrações: `PRAGMA user_version` guarda a
versão do formato (`VERSAO_FORMATO`) e um banco de outro formato é tratado como "não importado".
O progresso do jogador nos puzzles fica no xadrez.db (subfase 3.2).

Formato do Lichess: a FEN é a posição ANTES do lance do adversário, e o primeiro lance de `Moves` é
do adversário. Aqui isso já vem resolvido:
- `fen` é a posição em que o jogador está na vez (depois do lance do adversário);
- `solucao` são os lances a partir de `fen`; o primeiro é do jogador;
- `fen_antes` + `lance_adversario` servem para animar o lance do adversário antes de começar.
"""

import random
import sqlite3
from pathlib import Path

from .temas import e_descritivo, info_do_tema

VERSAO_FORMATO = 1

ESQUEMA = """
CREATE TABLE puzzles (
    id                  TEXT PRIMARY KEY,      -- PuzzleId do Lichess (lichess.org/training/{id})
    fen                 TEXT NOT NULL,         -- posição com o jogador na vez (já depois do lance do adversário)
    solucao             TEXT NOT NULL,         -- lances em UCI a partir de fen, separados por espaço (o 1º é do jogador)
    fen_antes           TEXT NOT NULL,         -- posição original do Lichess (antes do lance do adversário)
    lance_adversario    TEXT NOT NULL,         -- o lance do adversário (UCI) que leva de fen_antes a fen
    cor                 TEXT NOT NULL CHECK (cor IN ('brancas', 'pretas')),  -- cor do jogador
    lances_jogador      INTEGER NOT NULL,      -- quantos lances o jogador precisa achar
    rating              INTEGER NOT NULL,
    rating_desvio       INTEGER NOT NULL,
    popularidade        INTEGER NOT NULL,      -- de -100 a 100 (votos no Lichess)
    jogadas             INTEGER NOT NULL,      -- quantas vezes foi jogado no Lichess
    temas               TEXT NOT NULL,         -- temas do Lichess, separados por espaço
    url_partida         TEXT,
    aberturas           TEXT
);
CREATE TABLE puzzles_temas (
    tema        TEXT NOT NULL,
    rating      INTEGER NOT NULL,              -- repetido aqui para o índice (tema, rating)
    puzzle_id   TEXT NOT NULL REFERENCES puzzles (id),
    PRIMARY KEY (tema, rating, puzzle_id)
) WITHOUT ROWID;
CREATE TABLE info (
    chave   TEXT PRIMARY KEY,
    valor   TEXT
);
"""

INDICES = """
CREATE INDEX idx_puzzles_rating ON puzzles (rating);
CREATE INDEX idx_puzzles_temas_puzzle ON puzzles_temas (puzzle_id);
"""

# Faixas de rating usadas na seleção e nos resumos (a primeira inclui os puzzles abaixo de 400)
RATING_MINIMO = 400
RATING_MAXIMO = 2600
LARGURA_FAIXA = 200
FAIXAS: list[tuple[int, int]] = [(inicio, inicio + LARGURA_FAIXA - 1)
                                 for inicio in range(RATING_MINIMO, RATING_MAXIMO, LARGURA_FAIXA)]


def indice_da_faixa(rating: int) -> int | None:
    """Faixa do rating (0 = 400–599). Abaixo de 400 entra na primeira; de 2600 em diante, em nenhuma."""
    if rating >= RATING_MAXIMO:
        return None
    return max(0, (rating - RATING_MINIMO) // LARGURA_FAIXA)


def conectar(arquivo: Path | str) -> sqlite3.Connection:
    """Conexão curta (abrir, ler, fechar): enquanto houver uma aberta, a importação não consegue trocar o
    arquivo no Windows."""
    conexao = sqlite3.connect(arquivo)
    conexao.row_factory = sqlite3.Row
    return conexao


def banco_valido(arquivo: Path) -> bool:
    if not arquivo.is_file():
        return False
    try:
        conexao = conectar(arquivo)
        try:
            versao = conexao.execute("PRAGMA user_version").fetchone()[0]
            if versao != VERSAO_FORMATO:
                return False
            return conexao.execute("SELECT 1 FROM puzzles LIMIT 1").fetchone() is not None
        finally:
            conexao.close()
    except sqlite3.Error:
        return False


def _puzzle(linha: sqlite3.Row) -> dict:
    puzzle = dict(linha)
    puzzle["solucao"] = puzzle["solucao"].split()
    puzzle["temas"] = puzzle["temas"].split()
    puzzle["aberturas"] = puzzle["aberturas"].split() if puzzle["aberturas"] else []
    return puzzle


def ler_puzzle(arquivo: Path, puzzle_id: str) -> dict | None:
    if not banco_valido(arquivo):
        return None
    conexao = conectar(arquivo)
    try:
        linha = conexao.execute("SELECT * FROM puzzles WHERE id = ?", (puzzle_id,)).fetchone()
    finally:
        conexao.close()
    return _puzzle(linha) if linha else None


# Subfase 3.2: larguras (para cada lado do rating do jogador) tentadas em ordem até achar puzzles que o
# jogador ainda não viu. Nas faixas baixas faltam puzzles de alguns temas (cravada, espeto, peça presa).
LARGURAS_BUSCA = (75, 150, 300, 600, 1200, 3000)


def escolher(arquivo: Path, alvo: float, vistos: set[str], tema: str | None = None,
             sorteio: random.Random | None = None) -> str | None:
    """Sorteia o id de um puzzle perto do rating `alvo` (e do `tema`, se houver) que não esteja em `vistos`.
    Alarga a faixa até achar; se o jogador já viu todos, repete um. None se não houver nenhum."""
    if not banco_valido(arquivo):
        return None
    sorteio = sorteio or random.Random()
    if tema:
        sql = "SELECT puzzle_id FROM puzzles_temas WHERE tema = ? AND rating BETWEEN ? AND ?"
    else:
        sql = "SELECT id FROM puzzles WHERE rating BETWEEN ? AND ?"
    conexao = conectar(arquivo)
    try:
        ids: list[str] = []
        for largura in LARGURAS_BUSCA:
            faixa = (round(alvo) - largura, round(alvo) + largura)
            ids = [linha[0] for linha in conexao.execute(sql, ((tema,) if tema else ()) + faixa)]
            novos = [puzzle_id for puzzle_id in ids if puzzle_id not in vistos]
            if novos:
                return sorteio.choice(novos)
    finally:
        conexao.close()
    return sorteio.choice(ids) if ids else None


def contar_temas(arquivo: Path) -> dict[str, int]:
    """Quantos puzzles há de cada tema ({} se o banco não existir)."""
    if not banco_valido(arquivo):
        return {}
    conexao = conectar(arquivo)
    try:
        return dict(conexao.execute("SELECT tema, COUNT(*) FROM puzzles_temas GROUP BY tema").fetchall())
    finally:
        conexao.close()


def resumo(arquivo: Path) -> dict:
    """Quantos puzzles há, de quando é a importação, a distribuição por faixa de rating e por tema."""
    if not banco_valido(arquivo):
        return {"existe": False}
    conexao = conectar(arquivo)
    try:
        info = {linha["chave"]: linha["valor"] for linha in conexao.execute("SELECT chave, valor FROM info")}
        total = conexao.execute("SELECT COUNT(*) FROM puzzles").fetchone()[0]
        por_faixa = {indice: 0 for indice in range(len(FAIXAS))}
        consulta = "SELECT (MAX(rating, ?) - ?) / ? AS faixa, COUNT(*) FROM puzzles GROUP BY faixa"
        for faixa, quantidade in conexao.execute(consulta, (RATING_MINIMO, RATING_MINIMO, LARGURA_FAIXA)):
            if faixa in por_faixa:
                por_faixa[faixa] = quantidade
        temas = conexao.execute("SELECT tema, COUNT(*) FROM puzzles_temas GROUP BY tema").fetchall()
    finally:
        conexao.close()
    lista_temas = [{**info_do_tema(tema), "quantidade": quantidade, "descritivo": e_descritivo(tema)}
                   for tema, quantidade in temas]
    lista_temas.sort(key=lambda tema: -tema["quantidade"])
    return {
        "existe": True,
        "total": total,
        "importado_em": info.get("importado_em"),
        "versao_lichess": info.get("versao_lichess"),
        "tamanho_mb": round(arquivo.stat().st_size / 2**20, 1),
        "faixas": [{"de": de, "ate": ate, "quantidade": por_faixa[indice]}
                   for indice, (de, ate) in enumerate(FAIXAS)],
        "temas": lista_temas,
    }
