import chess
import pytest

from app.servidor import ajudas as aj


def tabuleiro(*sans, fen=None):
    board = chess.Board(fen) if fen else chess.Board()
    for san in sans:
        board.push_san(san)
    return board


# ---- Tabela por nível e ajustes --------------------------------------------------------------

def test_padrao_por_nivel_e_modo():
    assert aj.padrao(1, "treino") == {"aviso": "sempre", "penduradas": "sempre", "ameaca": "sempre",
                                      "dicas": aj.ILIMITADO, "desfazer": aj.ILIMITADO}
    assert aj.padrao(4, "treino") == {"aviso": "grandes", "penduradas": "pedir", "ameaca": "pedir",
                                      "dicas": 3, "desfazer": 3}
    assert aj.padrao(6, "treino") == {**aj.NENHUMA, "dicas": 1}
    assert aj.padrao(8, "treino") == aj.NENHUMA
    for nivel in range(1, 9):
        assert aj.padrao(nivel, "livre") == aj.NENHUMA


def test_validar_ajustes():
    config = aj.padrao(3, "treino")
    assert aj.validar(config) == config
    with pytest.raises(ValueError):
        aj.validar({**config, "dicas": 2})
    with pytest.raises(ValueError):
        aj.validar({**config, "aviso": "talvez"})
    with pytest.raises(ValueError):
        aj.validar({k: v for k, v in config.items() if k != "desfazer"})


def test_restantes():
    config = aj.padrao(3, "treino")
    assert aj.restantes(config, {"dicas": 1}, "dicas") == 2
    assert aj.restantes(config, {"dicas": 5}, "dicas") == 0
    assert aj.restantes(aj.padrao(1, "treino"), {"dicas": 50}, "dicas") is None


# ---- Peças em perigo (sem motor) -----------------------------------------------------------------

def test_pecas_em_perigo():
    # Cavalo de f3 atacado por peão; bispo de b5 atacado e sem defesa; torre de h1 defendida pelo rei
    board = chess.Board("4k3/n7/8/1B6/4p3/5N2/8/6KR w - - 0 1")
    assert aj.pecas_em_perigo(board, chess.WHITE) == ["b5", "f3"]
    assert aj.pecas_em_perigo(chess.Board(), chess.WHITE) == []


# ---- Frases da dica (sem motor) ----------------------------------------------------------------

def test_frases_da_dica():
    mate = tabuleiro("e4", "e5", "Bc4", "Nc6", "Qh5", "Nf6")
    assert aj.frase_da_dica(mate, chess.Move.from_uci("h5f7")) == "Há um xeque-mate! Jogue Dxf7#."
    dama_solta = chess.Board("4k3/8/8/3q4/8/8/8/3QK3 w - - 0 1")
    assert "capture a dama em d5 (Dxd5)" in aj.frase_da_dica(dama_solta, chess.Move.from_uci("d1d5"))
    roque = tabuleiro("e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5")
    assert "roque" in aj.frase_da_dica(roque, chess.Move.from_uci("e1g1"))
    assert "Desenvolva" in aj.frase_da_dica(tabuleiro("e4", "e5"), chess.Move.from_uci("g1f3"))
    promocao = chess.Board("8/4P3/8/8/8/8/k7/4K3 w - - 0 1")
    assert aj.frase_da_dica(promocao, chess.Move.from_uci("e7e8q")) == "Promova o peão: e8=D."
    perigo = chess.Board("4k3/8/8/8/4p3/5N2/8/4K3 w - - 0 1")
    assert "Seu cavalo em f3 está em perigo" in aj.frase_da_dica(perigo, chess.Move.from_uci("f3d4"))


# ---- Com o Stockfish ------------------------------------------------------------------------------

def test_aviso_entrega_a_dama(motor):
    board = tabuleiro("e4", "e5", "Qh5", "Nc6")
    for modo in ("sempre", "grandes"):
        aviso = aj.aviso_do_lance(motor, board, chess.Move.from_uci("h5e5"), modo)
        assert aviso and not aviso["mate"]
        assert "sua dama em e5 (Cxe5)" in aviso["texto"]
    assert aj.aviso_do_lance(motor, board, chess.Move.from_uci("h5e5"), "nao") is None


def test_aviso_so_para_perdas_grandes(motor):
    board = tabuleiro("e4", "e5", "Nf3", "Nc6")
    bispo = chess.Move.from_uci("f1a6")  # Ba6?? bxa6: entrega o bispo
    assert aj.aviso_do_lance(motor, board, bispo, "sempre") is not None
    assert aj.aviso_do_lance(motor, board, bispo, "grandes") is None
    # Um lance normal não gera aviso
    assert aj.aviso_do_lance(motor, board, chess.Move.from_uci("f1c4"), "sempre") is None
    # Entregar a torre é uma perda grande, mesmo numa posição que continua boa
    torre = chess.Board("4k3/1p6/8/8/8/8/PP6/2R1K3 w - - 0 1")
    aviso = aj.aviso_do_lance(motor, torre, chess.Move.from_uci("c1c6"), "grandes")
    assert aviso and "sua torre em c6 (bxc6)" in aviso["texto"]


def test_aviso_de_mate(motor):
    board = tabuleiro("f3", "e5")
    aviso = aj.aviso_do_lance(motor, board, chess.Move.from_uci("g2g4"), "grandes")
    assert aviso["mate"] and "Dh4#" in aviso["texto"]


def test_ameaca(motor):
    # Pretas a jogar: a dama de h5 e o bispo de c4 ameaçam mate em f7
    board = tabuleiro("e4", "e5", "Bc4", "Nc6", "Qh5")
    resultado = aj.ameaca(motor, board)
    assert resultado["uci"] == "h5f7" and resultado["mate"]
    assert "xeque-mate" in resultado["texto"] and "Dxf7#" in resultado["texto"]
    # Depois de 1.e4, nada ameaçado
    assert aj.ameaca(motor, tabuleiro("e4"))["uci"] is None
    # Cavalo de f3 atacado pelo peão: a ameaça é capturá-lo
    atacado = chess.Board("r1bqkbnr/pppp1ppp/2n5/8/4p3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 4")
    resultado = aj.ameaca(motor, atacado)
    assert resultado["uci"] == "e4f3" and "seu cavalo em f3" in resultado["texto"]
    # Em xeque, a ajuda manda cuidar do rei
    xeque = tabuleiro("e4", "f5", "Qh5")
    assert "xeque" in aj.ameaca(motor, xeque)["texto"]


def test_dica_mostra_o_mate(motor):
    board = tabuleiro("e4", "e5", "Bc4", "Nc6", "Qh5", "Nf6")
    resultado = aj.dica(motor, board)
    assert resultado["uci"] == "h5f7" and resultado["texto"].startswith("Há um xeque-mate")


def test_cache_evita_repetir_a_conta(motor):
    board = tabuleiro("e4", "e5")
    cache = {}
    aj.dica(motor, board, cache=cache)
    chamadas = []
    original = motor.analisar
    motor.analisar = lambda *a, **k: chamadas.append(1) or original(*a, **k)
    try:
        aj.dica(motor, board, cache=cache)
    finally:
        del motor.analisar
    assert chamadas == []
