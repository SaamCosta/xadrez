"""Rating Glicko-2 (3.2): o exemplo do artigo do Glickman e o comportamento usado nos puzzles."""

import pytest

from app.servidor import glicko2
from app.servidor.glicko2 import Rating, atualizar, envelhecer


def test_exemplo_do_artigo_do_glickman():
    # "Example of the Glicko-2 system" (2013): 1500/200/0,06 contra três adversários, τ = 0,5
    novo = atualizar(Rating(1500, 200, 0.06), [(1400, 30, 1), (1550, 100, 0), (1700, 300, 0)], tau=0.5,
                     limitar=False)
    assert novo.valor == pytest.approx(1464.06, abs=0.01)
    assert novo.rd == pytest.approx(151.52, abs=0.01)
    assert novo.volatilidade == pytest.approx(0.05999, abs=0.00001)


def test_comeca_em_800_e_provisorio():
    inicial = Rating()
    assert (inicial.valor, inicial.rd, inicial.volatilidade) == (800, 350, 0.06)
    assert inicial.provisorio


def test_vitoria_sobe_derrota_desce():
    inicial = Rating()
    venceu = atualizar(inicial, [(800, 75, 1)])
    perdeu = atualizar(inicial, [(800, 75, 0)])
    assert venceu.valor > 800 > perdeu.valor
    # Contra um puzzle do mesmo rating, a subida e a descida são simétricas
    assert venceu.valor - 800 == pytest.approx(800 - perdeu.valor, abs=0.01)
    # A incerteza cai depois de cada puzzle
    assert venceu.rd < 350 and perdeu.rd < 350


def test_puzzle_dificil_vale_mais():
    inicial = Rating(1000, 100, 0.06)
    facil = atualizar(inicial, [(700, 75, 1)])
    dificil = atualizar(inicial, [(1300, 75, 1)])
    assert dificil.valor - 1000 > facil.valor - 1000 > 0
    # Errar um fácil custa mais que errar um difícil
    assert 1000 - atualizar(inicial, [(700, 75, 0)]).valor > 1000 - atualizar(inicial, [(1300, 75, 0)]).valor


def test_rating_estabiliza_e_deixa_de_ser_provisorio():
    rating = Rating()
    for n in range(40):
        rating = atualizar(rating, [(900, 75, 1 if n % 2 else 0)])
    assert not rating.provisorio
    assert rating.rd >= glicko2.RD_MINIMO
    assert 750 < rating.valor < 1050


def test_pisos_e_teto():
    muito_baixo = Rating(120, 60, 0.06)
    for _ in range(10):
        muito_baixo = atualizar(muito_baixo, [(1500, 75, 0)])
    assert muito_baixo.valor >= glicko2.RATING_MINIMO
    assert atualizar(Rating(1000, 46, 0.06), [(1000, 75, 1)]).rd >= glicko2.RD_MINIMO


def test_dias_parados_aumentam_a_incerteza():
    rating = Rating(1000, 60, 0.06)
    assert envelhecer(rating, 0) == rating
    um_mes = envelhecer(rating, 30)
    assert um_mes.valor == 1000 and um_mes.rd > 60
    assert envelhecer(rating, 100000).rd == glicko2.RD_MAXIMO
    # Sem jogos no período, só o desvio cresce
    assert atualizar(rating, []).rd > 60 and atualizar(rating, []).valor == 1000
