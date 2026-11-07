"""Pequeno livro de aberturas comuns, usado pelos níveis 1 a 6 nos primeiros lances.

Serve para o computador abrir como uma pessoa abriria (1.e4, 1.d4, desenvolver
as peças), em vez de lances estranhos que o motor raso às vezes escolhe.
Cada linha é uma sequência de lances em SAN (inglês), a partir da posição inicial.
Uma linha que aparece mais vezes em LINHAS tem mais chance de ser escolhida.
"""

import random
from functools import lru_cache

import chess

LINHAS = [
    # 1.e4 e5
    "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d3 d6 O-O O-O",
    "e4 e5 Nf3 Nc6 Bc4 Nf6 d3 Be7 O-O O-O",
    "e4 e5 Nf3 Nc6 Bc4 Bc5 O-O Nf6 d3 d6",
    "e4 e5 Nf3 Nc6 Bb5 a6 Ba4 Nf6 O-O Be7 Re1 b5 Bb3 d6",
    "e4 e5 Nf3 Nc6 Bb5 Nf6 O-O Nxe4 d4 Nd6",
    "e4 e5 Nf3 Nc6 d4 exd4 Nxd4 Nf6 Nxc6 bxc6",
    "e4 e5 Nf3 Nc6 Nc3 Nf6 Bb5 Bb4 O-O O-O",
    "e4 e5 Nf3 d6 d4 Nf6 Nc3 Nbd7",
    "e4 e5 Nc3 Nf6 Nf3 Nc6 d4 exd4",
    "e4 e5 Bc4 Nf6 d3 c6 Nf3 d5",
    # 1.e4, outras respostas
    "e4 c5 Nf3 d6 d4 cxd4 Nxd4 Nf6 Nc3 a6",
    "e4 c5 Nf3 Nc6 d4 cxd4 Nxd4 Nf6 Nc3 e5",
    "e4 c5 Nc3 Nc6 g3 g6 Bg2 Bg7 d3 d6",
    "e4 e6 d4 d5 Nc3 Nf6 Bg5 Be7 e5 Nfd7",
    "e4 e6 d4 d5 Nd2 Nf6 e5 Nfd7",
    "e4 c6 d4 d5 Nc3 dxe4 Nxe4 Bf5 Ng3 Bg6",
    "e4 d5 exd5 Qxd5 Nc3 Qa5 d4 Nf6 Nf3 Bf5",
    "e4 Nf6 e5 Nd5 d4 d6 Nf3 Bg4",
    "e4 d6 d4 Nf6 Nc3 g6 Nf3 Bg7",
    # 1.d4
    "d4 d5 c4 e6 Nc3 Nf6 Bg5 Be7 e3 O-O Nf3 Nbd7",
    "d4 d5 c4 c6 Nf3 Nf6 Nc3 dxc4",
    "d4 d5 c4 dxc4 Nf3 Nf6 e3 e6 Bxc4 c5",
    "d4 d5 Nf3 Nf6 Bf4 e6 e3 c5 c3 Nc6",
    "d4 d5 Bf4 Nf6 e3 e6 Nf3 Bd6",
    "d4 Nf6 c4 e6 Nc3 Bb4 e3 O-O Bd3 d5",
    "d4 Nf6 c4 g6 Nc3 Bg7 e4 d6 Nf3 O-O",
    "d4 Nf6 c4 e6 Nf3 d5 Nc3 Be7",
    "d4 Nf6 Nf3 g6 Bf4 Bg7 e3 O-O",
    "d4 Nf6 Bf4 d5 e3 c5 c3 Nc6",
    # 1.c4 e 1.Nf3
    "c4 e5 Nc3 Nf6 Nf3 Nc6 g3 d5",
    "c4 Nf6 Nc3 e6 e4 d5",
    "Nf3 d5 d4 Nf6 c4 e6 Nc3 Be7",
    "Nf3 Nf6 c4 g6 Nc3 Bg7 e4 d6",
]


@lru_cache(maxsize=1)
def _arvore() -> dict[tuple[str, ...], list[str]]:
    """Mapeia a sequência de lances já jogados (UCI) para os próximos lances do livro."""
    arvore: dict[tuple[str, ...], list[str]] = {}
    for linha in LINHAS:
        board = chess.Board()
        jogados: list[str] = []
        for san in linha.split():
            lance = board.parse_san(san)  # erro aqui = linha do livro escrita errada
            arvore.setdefault(tuple(jogados), []).append(lance.uci())
            jogados.append(lance.uci())
            board.push(lance)
    return arvore


def lance_do_livro(board: chess.Board, rng: random.Random) -> chess.Move | None:
    """Sorteia um lance do livro para a posição, se a partida seguiu uma linha conhecida."""
    if board.root() != chess.Board():
        return None  # partida que não começou da posição inicial
    opcoes = _arvore().get(tuple(lance.uci() for lance in board.move_stack))
    if not opcoes:
        return None
    lance = chess.Move.from_uci(rng.choice(opcoes))
    return lance if board.is_legal(lance) else None
