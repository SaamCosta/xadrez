import chess
import pytest

from app.servidor.relogio import Relogio, ler_controle, tempo_do_computador


class TempoFalso:
    """Relógio controlado pelo teste (no lugar do time.monotonic)."""

    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def passar(self, segundos):
        self.t += segundos


def test_ler_controle():
    assert ler_controle(None) is None
    assert ler_controle("") is None
    assert ler_controle("3+2") == (180, 2)
    assert ler_controle("15+10") == (900, 10)
    with pytest.raises(ValueError):
        ler_controle("2+1")


def test_primeiro_lance_de_cada_lado_nao_gasta_tempo():
    t = TempoFalso()
    r = Relogio(180, 2, t)
    t.passar(30)
    r.apertar(chess.WHITE, 0)  # 1. e4: ainda não corre
    assert r.correndo is None
    t.passar(30)
    r.apertar(chess.BLACK, 1)  # 1... e5: agora corre o tempo das brancas
    assert r.restante(chess.WHITE) == 180_000 and r.restante(chess.BLACK) == 180_000
    assert r.correndo == chess.WHITE
    t.passar(10)
    assert r.restante(chess.WHITE) == 170_000


def test_apertar_desconta_e_soma_incremento():
    t = TempoFalso()
    r = Relogio(180, 2, t)
    r.apertar(chess.WHITE, 0)
    r.apertar(chess.BLACK, 1)
    t.passar(5)
    r.apertar(chess.WHITE, 2)
    assert r.restante(chess.WHITE) == 177_000  # 180 - 5 + 2
    assert r.correndo == chess.BLACK
    t.passar(3.5)
    assert r.restante(chess.BLACK) == 176_500
    r.apertar(chess.BLACK, 3)
    assert r.restante(chess.BLACK) == 178_500
    assert r.historico_ms == [180_000, 180_000, 177_000, 178_500]


def test_esgotou_e_nunca_fica_negativo():
    t = TempoFalso()
    r = Relogio(60, 0, t)
    r.apertar(chess.WHITE, 0)
    r.apertar(chess.BLACK, 1)
    t.passar(59.9)
    assert not r.esgotou(chess.WHITE)
    t.passar(0.2)
    assert r.esgotou(chess.WHITE) and r.restante(chess.WHITE) == 0
    assert not r.esgotou(chess.BLACK)


def test_gravar_e_continuar_de_onde_parou():
    t = TempoFalso()
    r = Relogio(300, 3, t)
    r.apertar(chess.WHITE, 0)
    r.apertar(chess.BLACK, 1)
    t.passar(20)
    dados = r.para_json()  # o app fechou aqui
    assert dados["brancas_ms"] == 280_000
    t.passar(3600)  # uma hora fechado não conta
    novo = Relogio.de_json(dados, t)
    novo.correr(chess.WHITE)
    assert novo.restante(chess.WHITE) == 280_000
    t.passar(1)
    assert novo.restante(chess.WHITE) == 279_000


def test_sem_contar_devolve_o_tempo_do_app():
    t = TempoFalso()
    r = Relogio(60, 0, t)
    r.apertar(chess.WHITE, 0)
    r.apertar(chess.BLACK, 1)
    t.passar(5)  # o jogador pensa 5 s
    with r.sem_contar():
        t.passar(0.4)  # conta do servidor (ajuda): não é tempo do jogador
    assert r.restante(chess.WHITE) == 55_000
    t.passar(1)
    assert r.restante(chess.WHITE) == 54_000


def test_tempo_do_computador_e_proporcional():
    rapido = tempo_do_computador(60, 0, 1.0)
    medio = tempo_do_computador(180, 2, 1.0)
    longo = tempo_do_computador(900, 10, 1.0)
    assert rapido < medio < longo <= 12
    # Nunca arrisca o tempo: no máximo 15% do que resta
    for restante in (3, 5, 10, 30):
        assert tempo_do_computador(restante, 0, 1.6) <= restante * 0.15 + 1e-9
    assert tempo_do_computador(1.5, 0, 1.0) == 0.1
