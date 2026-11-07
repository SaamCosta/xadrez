import random
import statistics

import chess
import chess.engine
import pytest

from app.servidor.adversario import (
    MATE_CP, MINIMO_GANHA, NIVEIS, Candidato, analisar_candidatos, capturas_vantajosas,
    escolher_entre, escolher_lance, nivel, pecas_penduradas, responder_empate, win_pct,
)

# Posições de meio-jogo (geradas por autojogo do nível 5). Metade é espelhada para ter as pretas jogando.
POSICOES = [
    "r1bqkb1r/pp2pp2/2n2n2/3pB1pp/3P4/2P5/PP1NBPPP/R2QK1NR w KQkq - 0 9",
    "r1bqkbr1/pp2pp2/8/3pP2n/6pp/1NP5/PPQNBPPP/R3K2R w KQq - 1 14",
    "r1b1kb1r/pppnqp2/3p2pp/4p3/3PP1n1/2N2N2/PPP1BPPP/R1BQK2R w KQkq - 2 9",
    "r1bqkb1r/ppp2p2/5npp/4p3/4P3/2N5/PPP1BPPP/R1BQK2R w KQkq - 2 14",
    "1rbqk2r/1p2ppbp/p1np1np1/2p5/P3P3/2NP1NPP/1PP2PB1/R1BQK2R w KQk - 0 9",
    "1rq1k2r/4ppbp/p2p1np1/1bpP4/1n2P3/2N1BNPP/1PPQ1PB1/R3K2R w KQk - 0 14",
    "rn1qk2r/pp1b1ppp/3b1n2/1B1pp3/2P5/3P1N2/PP1B1PPP/RN1QK2R w KQkq - 3 9",
    "r1b1k2r/p2p1ppp/2pb1n2/q3p3/4PP2/2NB4/PPP3PP/R1BQK2R w KQkq - 3 9",
    "r2qkb1r/pp1npppp/2p2n2/5b2/2NP4/2N5/PPP1BPPP/R1BQK2R w KQkq - 2 9",
    "r3kb1r/1pqnpppp/p1p2n2/8/P1NP4/2N5/1PP2PPP/R1BQK2R w KQkq - 1 14",
]
# As brancas podem capturar de graça o cavalo de g4 (hxg4)
PECA_SOLTA = "r1bqkb1r/pppp1ppp/2n5/4p3/2B1P1n1/5N1P/PPPP1PP1/RNBQK2R w KQkq - 0 5"
# O cavalo branco de c3 está atacado pelo peão de b4 e precisa sair
PECA_ATACADA = "rnbqkbnr/p1pppppp/8/8/1p2P3/2N5/PPPP1PPP/R1BQKBNR w KQkq - 0 3"


def posicoes_de_teste():
    return [chess.Board(fen).mirror() if i % 2 else chess.Board(fen) for i, fen in enumerate(POSICOES)]


# ---- Sem Stockfish -------------------------------------------------------------------------

def test_tabela_de_niveis():
    assert sorted(NIVEIS) == list(range(1, 9))
    humanos = [NIVEIS[n] for n in range(1, 8)]
    # Quanto mais alto o nível, menos aleatório escolhe e menos lances ruins aceita
    assert all(a.temperatura > b.temperatura for a, b in zip(humanos, humanos[1:]))
    assert all(a.perda_maxima > b.perda_maxima for a, b in zip(humanos, humanos[1:]))
    # Cegueira tática só nos níveis 1 a 3
    assert all(n.p_ignora_ameaca > 0 and n.p_ignora_captura > 0 for n in humanos[:3])
    assert all(n.p_ignora_ameaca == 0 and n.p_ignora_captura == 0 for n in humanos[3:])
    assert NIVEIS[8].tempo_motor > 0 and NIVEIS[8].uci_elo is None  # Stockfish com força total
    with pytest.raises(ValueError):
        nivel(9)


def test_win_pct():
    assert win_pct(0) == pytest.approx(50)
    assert win_pct(300) > 70 and win_pct(-300) < 30
    assert win_pct(MATE_CP) > 99.9


def test_pecas_penduradas():
    board = chess.Board(PECA_ATACADA)
    # O cavalo de c3 é defendido, mas atacado por um peão: perde 3 - 1 = 2
    assert pecas_penduradas(board, chess.WHITE) == {chess.C3: 2}
    assert pecas_penduradas(chess.Board(), chess.WHITE) == {}
    # Cavalo preto de g4 atacado pelo peão de h3 e sem defesa
    assert pecas_penduradas(chess.Board(PECA_SOLTA), chess.BLACK) == {chess.G4: 3}


def test_capturas_vantajosas():
    board = chess.Board(PECA_SOLTA)
    assert capturas_vantajosas(board) == {chess.Move.from_uci("h3g4"): 3}
    assert capturas_vantajosas(chess.Board()) == {}


def _candidatos_falsos():
    """Lances da posição inicial com avaliações inventadas: e4 é o melhor e os outros pioram aos poucos."""
    board = chess.Board()
    lances = sorted(board.legal_moves, key=lambda m: m.uci())
    lances.remove(chess.Move.from_uci("e2e4"))
    candidatos = [Candidato(chess.Move.from_uci("e2e4"), 30)]
    candidatos += [Candidato(lance, 30 - 40 * (i + 1)) for i, lance in enumerate(lances)]
    return board, candidatos


def test_niveis_baixos_escolhem_lances_piores():
    board, candidatos = _candidatos_falsos()
    melhor = candidatos[0].win
    perda = {c.lance: melhor - c.win for c in candidatos}
    medias = {}
    for numero in range(1, 8):
        rng = random.Random(numero)
        escolhas = [escolher_entre(candidatos, board, NIVEIS[numero], rng)[0] for _ in range(400)]
        medias[numero] = statistics.mean(perda[e] for e in escolhas)
    assert all(medias[n] > medias[n + 1] for n in range(1, 7)), medias


def test_posicao_ganha_nao_e_jogada_fora():
    board, _ = _candidatos_falsos()
    lances = list(board.legal_moves)
    # Um lance mantém a vitória; todos os outros a jogariam fora
    candidatos = [Candidato(lances[0], 900)] + [Candidato(m, -100) for m in lances[1:]]
    rng = random.Random(1)
    for _ in range(200):
        lance, _cegueira = escolher_entre(candidatos, board, NIVEIS[1], rng)
        assert win_pct(next(c.cp for c in candidatos if c.lance == lance)) >= MINIMO_GANHA


# ---- Com Stockfish ------------------------------------------------------------------------

@pytest.mark.parametrize("numero", range(1, 9))
def test_cada_nivel_devolve_lance_legal(motor, numero):
    rng = random.Random(numero)
    posicoes = [
        chess.Board(),  # livro de aberturas
        chess.Board(POSICOES[0]),
        chess.Board(POSICOES[1]).mirror(),  # pretas jogam
        chess.Board("8/8/8/4k3/8/8/4P3/4K3 w - - 0 1"),  # final
        chess.Board("7k/8/8/8/8/8/6R1/K5R1 b - - 0 1"),  # só um lance legal
        chess.Board(PECA_SOLTA),
    ]
    for board in posicoes:
        escolha = escolher_lance(motor, board, numero, rng)
        assert escolha.lance in board.legal_moves
        assert 0.5 <= escolha.pensar_s <= 2.5


def test_niveis_baixos_usam_o_livro_na_abertura(motor):
    board = chess.Board()
    escolha = escolher_lance(motor, board, 1, random.Random(3))
    assert escolha.origem == "livro"
    assert board.san(escolha.lance) in {"e4", "d4", "c4", "Nf3"}


def _perdas_por_nivel(motor):
    """Para cada nível 1-6, a perda de win% (contra uma análise mais funda) dos lances que ele escolhe."""
    perdas = {n: [] for n in range(1, 7)}
    for board in posicoes_de_teste():
        total = board.legal_moves.count()
        infos = motor.analisar(board, chess.engine.Limit(depth=10), multipv=total, jogo=object())
        referencia = {i["pv"][0]: win_pct(i["score"].pov(board.turn).score(mate_score=MATE_CP)) for i in infos}
        melhor = max(referencia.values())
        for numero in perdas:
            # jogo=object(): cada análise começa com a memória do motor limpa, para o teste ser repetível
            candidatos = analisar_candidatos(motor, board, NIVEIS[numero], jogo=object())
            rng = random.Random(numero)
            for _ in range(150):
                lance, _cegueira = escolher_entre(candidatos, board, NIVEIS[numero], rng)
                perdas[numero].append(melhor - referencia[lance])
    return perdas


def test_estatistico_niveis_baixos_erram_mais(motor):
    perdas = _perdas_por_nivel(motor)
    media = {n: statistics.mean(p) for n, p in perdas.items()}
    capivaradas = {n: sum(x >= 20 for x in p) / len(p) for n, p in perdas.items()}
    print("perda média de win% por nível:", {n: round(m, 1) for n, m in media.items()})
    print("capivaradas (perda >= 20) por nível:", {n: round(c, 3) for n, c in capivaradas.items()})
    assert media[1] > media[2] > media[3] > media[6]
    assert media[4] > media[6] and media[5] > media[6]
    assert media[1] > 2 * media[3]
    assert capivaradas[1] >= 0.06  # o iniciante entrega material com frequência
    assert capivaradas[6] <= 0.01  # o forte quase nunca


def _frequencia(motor, fen, numero, condicao, vezes=300):
    board = chess.Board(fen)
    candidatos = analisar_candidatos(motor, board, NIVEIS[numero], jogo=object())
    rng = random.Random(numero)
    acertos = 0
    for _ in range(vezes):
        lance, _cegueira = escolher_entre(candidatos, board, NIVEIS[numero], rng)
        acertos += condicao(board, lance)
    return acertos / vezes


def test_estatistico_iniciante_nao_ve_peca_solta(motor):
    captura = chess.Move.from_uci("h3g4")
    freq = {n: _frequencia(motor, PECA_SOLTA, n, lambda b, m: m == captura) for n in range(1, 7)}
    print("captura a peça solta:", freq)
    assert 0.2 <= freq[1] <= 0.75  # muitas vezes não vê
    assert freq[2] >= 0.65  # já captura na maioria das vezes
    assert freq[2] > freq[1] + 0.1
    assert freq[3] >= 0.8  # o nível 3 ainda deixa passar de vez em quando
    assert all(freq[n] >= 0.9 for n in (4, 5, 6))


def test_estatistico_iniciante_esquece_peca_atacada(motor):
    def deixou_pendurada(board, lance):
        depois = board.copy()
        depois.push(lance)
        return chess.C3 in pecas_penduradas(depois, chess.WHITE)

    freq = {n: _frequencia(motor, PECA_ATACADA, n, deixou_pendurada) for n in range(1, 7)}
    print("deixa o cavalo atacado:", freq)
    assert freq[1] >= 0.2
    assert freq[1] > freq[3]
    assert freq[6] <= 0.02


def test_empate_antes_do_lance_20_e_recusado(motor):
    aceito, mensagem = responder_empate(motor, chess.Board(), chess.BLACK)
    assert not aceito and "lance 20" in mensagem


def test_empate_em_posicao_igual_e_aceito(motor):
    # Final de reis e peões simétrico, depois do lance 20
    board = chess.Board("8/5kpp/8/8/8/8/5KPP/8 w - - 0 40")
    assert responder_empate(motor, board, chess.BLACK)[0]
    # Com uma dama a mais, o computador recusa
    board = chess.Board("8/5kpp/8/8/8/8/5KPP/3q4 w - - 0 40")
    aceito, mensagem = responder_empate(motor, board, chess.BLACK)
    assert not aceito and "melhor" in mensagem
