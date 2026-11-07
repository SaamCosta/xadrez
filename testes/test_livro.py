import random

import chess

from app.servidor.livro import LINHAS, _arvore, lance_do_livro


def test_todas_as_linhas_sao_legais():
    for linha in LINHAS:
        board = chess.Board()
        for san in linha.split():
            board.push_san(san)  # erro aqui = linha escrita errada
    assert _arvore()[()]  # há lances para a posição inicial


def test_segue_a_linha_jogada():
    board = chess.Board()
    for san in ["e4", "e5", "Nf3"]:
        board.push_san(san)
    rng = random.Random(0)
    respostas = {board.san(lance_do_livro(board, rng)) for _ in range(50)}
    assert respostas <= {"Nc6", "d6"}
    assert "Nc6" in respostas


def test_fora_do_livro_devolve_none():
    board = chess.Board()
    board.push_san("a4")
    assert lance_do_livro(board, random.Random(0)) is None
    # Partida que não começou da posição inicial
    assert lance_do_livro(chess.Board("8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"), random.Random(0)) is None
