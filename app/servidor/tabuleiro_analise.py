"""Tabuleiro de análise (subfase 8.1): conferir uma posição montada à mão e pedir a avaliação do computador.

- `conferir_fen`: a posição tem de ser legal (as regras do python-chess: um rei de cada cor, peões fora da primeira
  e da última fileira, o rei de quem não tem a vez fora de xeque, roque e en passant possíveis…). Cada problema
  vira uma frase em português para o professor consertar a posição.
- `avaliar`: só quando o professor pede (a tela esconde por padrão). Usa a `Calculadora` do chat (5.2): o Stockfish
  do app com MultiPV 3, profundidade 14 e teto de 2,5 s, com o cache das últimas posições.
"""

import chess
import chess.engine

from . import analise as an
from .chat_professor import Calculadora, Linha
from .explicacoes_ia import _avaliacao
from .partidas import fim_pelas_regras

# Os problemas de uma posição, na ordem em que aparecem para o professor
PROBLEMAS = [
    (chess.STATUS_EMPTY, "O tabuleiro está vazio."),
    (chess.STATUS_NO_WHITE_KING, "Falta o rei branco."),
    (chess.STATUS_NO_BLACK_KING, "Falta o rei preto."),
    (chess.STATUS_TOO_MANY_KINGS, "Há mais de um rei da mesma cor."),
    (chess.STATUS_TOO_MANY_WHITE_PAWNS, "As brancas têm mais de 8 peões."),
    (chess.STATUS_TOO_MANY_BLACK_PAWNS, "As pretas têm mais de 8 peões."),
    (chess.STATUS_PAWNS_ON_BACKRANK, "Há um peão na primeira ou na última fileira (ali ele já teria sido promovido)."),
    (chess.STATUS_TOO_MANY_WHITE_PIECES, "As brancas têm mais de 16 peças."),
    (chess.STATUS_TOO_MANY_BLACK_PIECES, "As pretas têm mais de 16 peças."),
    (chess.STATUS_OPPOSITE_CHECK, "O rei de quem não tem a vez está em xeque: na partida, quem tem a vez capturaria "
                                  "o rei. Troque a vez ou mude as peças."),
    (chess.STATUS_TOO_MANY_CHECKERS, "O rei está em xeque por mais de duas peças, o que não acontece numa partida."),
    (chess.STATUS_IMPOSSIBLE_CHECK, "Esse xeque não pode ter acontecido com um lance só (confira as peças que dão "
                                    "xeque)."),
    (chess.STATUS_BAD_CASTLING_RIGHTS, "Um roque marcado não é possível: o rei e a torre daquele lado precisam "
                                       "estar nas casas iniciais."),
    (chess.STATUS_INVALID_EP_SQUARE, "A casa de en passant não vale nesta posição."),
]


def conferir_fen(fen: str) -> dict:
    """{ok, fen (como o python-chess escreve), problemas: [frases], fim (texto, se a posição já terminou)}."""
    texto = " ".join((fen or "").split())
    if not texto:
        return {"ok": False, "fen": "", "problemas": ["Escreva ou cole um FEN."], "fim": None}
    try:
        board = chess.Board(texto)
    except ValueError:
        return {"ok": False, "fen": texto, "fim": None, "problemas": [
            "Esse FEN não está no formato certo. Exemplo: rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"]}
    status = board.status()
    problemas = [frase for marca, frase in PROBLEMAS if status & marca]
    if status & chess.STATUS_EMPTY:
        problemas = problemas[:1]  # sem nenhuma peça, "falta o rei" é óbvio
    if status and not problemas:
        problemas = ["Esta posição não vale pelas regras do xadrez."]
    fim = None
    if not problemas:
        terminou = fim_pelas_regras(board)
        if terminou:
            fim = ("Xeque-mate: a partida já terminou nesta posição." if terminou[1] == "xeque-mate"
                   else f"Empate ({terminou[1]}): a partida já terminou nesta posição.")
    return {"ok": not problemas, "fen": board.fen(), "problemas": problemas, "fim": fim}


def _sans(board: chess.Board, lances: list[chess.Move]) -> list[str]:
    copia = board.copy(stack=False)
    sans = []
    for lance in lances:
        if not copia.is_legal(lance):
            break
        sans.append(copia.san(lance))
        copia.push(lance)
    return sans


def _branco(score: chess.engine.PovScore) -> tuple[int | None, int | None]:
    branco = score.white()
    if branco.is_mate():
        return None, branco.mate()
    return branco.score(), None


def _linha_publica(board: chess.Board, linha: Linha) -> dict:
    cp, mate = _branco(linha.score)
    sans = _sans(board, linha.pv)
    return {"cp": cp, "mate": mate, "uci": [m.uci() for m in linha.pv[:len(sans)]], "san": sans,
            "win_brancas": round(an.win_do_score(linha.score.white()), 1), "texto": _avaliacao(cp, mate)}


def avaliar(calc: Calculadora, fen: str) -> dict:
    """A avaliação e os melhores lances (até 3) da posição, do ponto de vista das brancas."""
    conferida = conferir_fen(fen)
    if not conferida["ok"]:
        return {"ok": False, "problemas": conferida["problemas"]}
    board = chess.Board(conferida["fen"])
    terminou = fim_pelas_regras(board)
    if terminou:
        mate = terminou[1] == "xeque-mate"
        # Mate no tabuleiro: quem tem a vez perdeu (do ponto de vista das brancas, 0 = "#")
        return {"ok": True, "fen": board.fen(), "fim": conferida["fim"], "linhas": [],
                "avaliacao": {"cp": None if mate else 0, "mate": 0 if mate else None,
                              "win_brancas": (0.0 if board.turn == chess.WHITE else 100.0) if mate else 50.0,
                              "texto": "xeque-mate no tabuleiro" if mate else "empate pelas regras"}}
    linhas = [_linha_publica(board, linha) for linha in calc.melhores(board)]
    if not linhas:
        return {"ok": True, "fen": board.fen(), "fim": None, "linhas": [], "avaliacao": None}
    principal = linhas[0]
    return {"ok": True, "fen": board.fen(), "fim": None, "linhas": linhas,
            "avaliacao": {k: principal[k] for k in ("cp", "mate", "win_brancas", "texto")}}
