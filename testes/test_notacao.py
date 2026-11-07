import chess
import pytest

from app.servidor.notacao import lances_para_pt, pt_para_san, san_para_pt, texto_lances_pt


@pytest.mark.parametrize(
    "san, esperado",
    [
        ("e4", "e4"),
        ("Nf3", "Cf3"),
        ("Qxd5+", "Dxd5+"),
        ("Kxe2", "Rxe2"),
        ("Rad1", "Tad1"),
        ("Bb5", "Bb5"),
        ("bxc3", "bxc3"),  # coluna b não é bispo
        ("Nbd7", "Cbd7"),  # coluna b de desambiguação
        ("R1e2", "T1e2"),
        ("e8=Q#", "e8=D#"),
        ("exf8=N+", "exf8=C+"),
        ("b8=R", "b8=T"),
        ("O-O", "O-O"),
        ("O-O-O+", "O-O-O+"),
    ],
)
def test_san_para_pt(san, esperado):
    assert san_para_pt(san) == esperado


@pytest.mark.parametrize("san", ["Nf3", "Qxd5+", "Kxe2", "Rad1", "Bb5", "e8=Q#", "O-O", "bxc3", "Nbd7"])
def test_ida_e_volta(san):
    assert pt_para_san(san_para_pt(san)) == san


def test_lances_em_portugues_sao_aceitos_pelo_python_chess():
    tabuleiro = chess.Board()
    for lance_pt in ["e4", "e5", "Cf3", "Cc6", "Bb5", "a6", "Ba4", "Cf6", "O-O"]:
        tabuleiro.push_san(pt_para_san(lance_pt))
    assert tabuleiro.fen().startswith("r1bqkb1r/1ppp1ppp/p1n2n2/4p3/B3P3/5N2/PPPP1PPP/RNBQ1RK1")


def test_todos_os_lances_de_uma_partida_convertem():
    # Partida com roque, en passant, promoção e mate (a mesma jogada no teste da interface)
    lances = "e4 h6 e5 d5 exd6 h5 dxc7 h4 cxb8=Q Rh6 Qxa8 Rg6 Nf3 Rg4 Bb5+ Qd7 O-O Rg6 Qxc8#".split()
    tabuleiro = chess.Board()
    for san in lances:
        tabuleiro.push_san(san)
    assert tabuleiro.is_checkmate()
    assert lances_para_pt(lances)[8:12] == ["cxb8=D", "Th6", "Dxa8", "Tg6"]
    assert lances_para_pt(lances)[-1] == "Dxc8#"


def test_texto_numerado():
    assert texto_lances_pt(["e4", "e5", "Nf3"]) == "1. e4 e5 2. Cf3"
    assert texto_lances_pt(["Nc6", "Bb5"], primeiro_lance=2, brancas_comecam=False) == "2... Cc6 3. Bb5"
