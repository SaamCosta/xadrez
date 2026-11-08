"""Subfase 2.1: análise de partidas (classificação, precisão, fila em segundo plano)."""

import time

import chess
import chess.engine
import chess.pgn
import pytest

from app.servidor import analise as an
from app.servidor.partidas import ErroPartida, Partidas

Cp, Mate, MateGiven, PovScore = chess.engine.Cp, chess.engine.Mate, chess.engine.MateGiven, chess.engine.PovScore
BRANCAS, PRETAS = chess.WHITE, chess.BLACK
RAPIDO = {"profundidade": 12}


def branco(score):
    return PovScore(score, BRANCAS)


def tabuleiro(sans: str, fen: str | None = None) -> chess.Board:
    board = chess.Board(fen) if fen else chess.Board()
    for san in sans.split():
        board.push_san(san)
    return board


# ---- Contas -----------------------------------------------------------------------------

def test_classe_pela_perda_usa_os_limites():
    assert an.classe_pela_perda(0) == "bom"
    assert an.classe_pela_perda(4.99) == "bom"
    assert an.classe_pela_perda(5) == "imprecisao"
    assert an.classe_pela_perda(10) == "erro"
    assert an.classe_pela_perda(19.9) == "erro"
    assert an.classe_pela_perda(20) == "capivarada"


def test_mate_vale_o_mesmo_que_o_teto_de_centipeoes():
    assert an.win_do_score(Mate(3)) == pytest.approx(an.win_do_score(Cp(1000)))
    assert an.win_do_score(Cp(5000)) == pytest.approx(an.win_do_score(Cp(1000)))
    assert an.win_do_score(Mate(-2)) == pytest.approx(100 - an.win_do_score(Cp(1000)))
    assert an.win_do_score(Cp(0)) == pytest.approx(50)


def test_precisao_do_lance():
    assert an.precisao_do_lance(60, 60) == 100
    assert an.precisao_do_lance(60, 70) == 100
    assert 95 < an.precisao_do_lance(60, 59) < 100
    assert an.precisao_do_lance(90, 10) < 5
    perdas = [an.precisao_do_lance(80, 80 - p) for p in (1, 5, 10, 20, 40)]
    assert perdas == sorted(perdas, reverse=True)


def test_precisao_da_partida():
    assert an.precisao_da_partida([50]) == {"brancas": None, "pretas": None}
    assert an.precisao_da_partida([50] * 21) == {"brancas": pytest.approx(100), "pretas": pytest.approx(100)}
    # As pretas entregam a partida no lance 6 (meio-lance 12): só elas perdem precisão
    wins = [52] * 12 + [95] * 9
    precisao = an.precisao_da_partida(wins)
    assert precisao["brancas"] == pytest.approx(100)
    assert precisao["pretas"] < 80
    # Partida que começa com as pretas: o primeiro lance é delas
    precisao = an.precisao_da_partida([50, 90, 90], brancas_comecam=False)
    assert precisao["pretas"] < 20 and precisao["brancas"] == pytest.approx(100)


def test_classificar_mate_perdido_e_permitido():
    # Tinha mate em 2 e jogou um lance que ainda ganha muito: imprecisão (no mínimo) e mate perdido
    c = an.classificar(branco(Mate(2)), branco(Cp(950)), BRANCAS, foi_o_melhor=False)
    assert c.mate_perdido and not c.mate_permitido and c.classe == "imprecisao"
    # Continuou com mate (só mais longo): não é mate perdido
    c = an.classificar(branco(Mate(2)), branco(Mate(4)), BRANCAS, foi_o_melhor=False)
    assert not c.mate_perdido and c.classe == "bom"
    # Deu o mate: mate 0 do lado de quem jogou
    c = an.classificar(branco(Mate(1)), PovScore(MateGiven, BRANCAS), BRANCAS, foi_o_melhor=False)
    assert not c.mate_perdido and c.perda == 0
    # Posição igual e as pretas deixam mate: capivarada e mate permitido
    c = an.classificar(branco(Cp(10)), branco(Mate(1)), PRETAS, foi_o_melhor=False)
    assert c.mate_permitido and c.classe == "capivarada"
    # O lance do motor é sempre "melhor", sem marcas
    c = an.classificar(branco(Mate(5)), branco(Cp(900)), BRANCAS, foi_o_melhor=True)
    assert c.classe == "melhor" and not c.mate_perdido


def test_resumo_conta_por_cor():
    lances = [
        an.LanceAnalisado(1, "", chess.Move.null(), "", branco(Cp(0)), branco(Cp(0)), None, "",
                          an.Classificacao(0, "melhor", 100), BRANCAS),
        an.LanceAnalisado(2, "", chess.Move.null(), "", branco(Cp(0)), branco(Mate(1)), None, "",
                          an.Classificacao(50, "capivarada", 5, mate_permitido=True), PRETAS),
    ]
    resumo = an.resumir(lances)
    assert resumo["contagens"]["brancas"]["melhor"] == 1
    assert resumo["contagens"]["pretas"]["capivarada"] == 1
    assert resumo["contagens"]["pretas"]["mate_permitido"] == 1
    assert resumo["precisao"]["brancas"] > resumo["precisao"]["pretas"]


def test_limite_da_config():
    assert an.limite_da_config({}).depth == an.PROFUNDIDADE_PADRAO
    assert an.limite_da_config({"profundidade": 18}).depth == 18
    assert an.limite_da_config({"profundidade": 99}).depth == an.PROFUNDIDADE_PADRAO
    limite = an.limite_da_config({"profundidade": 18, "tempo_por_lance_s": 0.5})
    assert limite.depth is None and limite.time == 0.5


# ---- Partidas conhecidas (com o Stockfish) ---------------------------------------------------

def analisar(motor, sans, fen=None, config=None):
    limite = an.limite_da_config(config or {})
    return {a.ply: a for a in an.analisar_lances(motor, tabuleiro(sans, fen), limite)}


def test_dama_entregue_e_capivarada(motor):
    lances = analisar(motor, "e4 e5 Nf3 Qh4 Nxh4")
    assert lances[4].classificacao.classe == "capivarada"  # 2...Dh4?? entrega a dama
    assert lances[5].classificacao.classe == "melhor"  # 3.Cxh4
    assert lances[1].classificacao.classe in ("melhor", "bom")


def test_mate_pastor_mate_permitido(motor):
    lances = analisar(motor, "e4 e5 Bc4 Nc6 Qh5 Nf6 Qxf7#")
    cf6 = lances[6].classificacao
    assert cf6.classe == "capivarada" and cf6.mate_permitido
    assert lances[7].classificacao.classe == "melhor"
    assert lances[7].depois.pov(BRANCAS).is_mate()
    assert not any(a.classificacao.mate_permitido for ply, a in lances.items() if ply != 6)


def test_mate_perdido(motor):
    # Ta8# dava mate; h3 deixa o mate escapar
    lances = analisar(motor, "h3", fen="6k1/5ppp/8/7n/8/8/5PPP/R5K1 w - - 0 1")
    c = lances[1].classificacao
    assert c.mate_perdido
    assert c.classe in ("imprecisao", "erro", "capivarada")
    assert lances[1].melhor == chess.Move.from_uci("a1a8")


def test_partida_da_opera(motor):
    """Morphy x Duque de Brunswick e Conde Isouard (1858): as brancas jogam quase perfeito,
    mesmo com a vantagem enorme (onde os centipeões do Stockfish 19 "achatam")."""
    sans = ("e4 e5 Nf3 d6 d4 Bg4 dxe5 Bxf3 Qxf3 dxe5 Bc4 Nf6 Qb3 Qe7 Nc3 c6 Bg5 b5 Nxb5 cxb5 Bxb5+ Nbd7 "
            "O-O-O Rd8 Rxd7 Rxd7 Rd1 Qe6 Bxd7+ Nxd7 Qb8+ Nxb8 Rd8#")
    lances = analisar(motor, sans)
    brancas = [a for a in lances.values() if a.cor == BRANCAS]
    pretas = [a for a in lances.values() if a.cor == PRETAS]
    assert not any(a.classificacao.classe in ("erro", "capivarada") for a in brancas)
    assert any(a.classificacao.classe in ("imprecisao", "erro", "capivarada") for a in pretas)
    resumo = an.resumir(list(lances.values()))
    assert resumo["precisao"]["brancas"] > 90
    assert resumo["precisao"]["brancas"] > resumo["precisao"]["pretas"]


# ---- Analisador (fila em segundo plano + banco) ----------------------------------------------

def partida_salva(partidas: Partidas, sans: str, resultado: str = "0-1") -> int:
    board = tabuleiro(sans)
    pgn = str(chess.pgn.Game.from_board(board))
    cursor = partidas.executar(
        "INSERT INTO partidas (iniciada_em, terminada_em, modo, nivel, cor_jogador, resultado, motivo_fim, fen_inicial,"
        " pgn, lances) VALUES ('2026-11-08T10:00:00', '2026-11-08T10:05:00', 'treino', 1, 'brancas', ?,"
        " 'desistência', ?, ?, ?)",
        (resultado, chess.STARTING_FEN, pgn, len(board.move_stack)),
    )
    return cursor.lastrowid


def esperar(analisador, pid, estados=("concluida", "cancelada", "erro"), limite_s=90):
    fim = time.monotonic() + limite_s
    while time.monotonic() < fim:
        situacao = analisador.situacao(pid)
        if situacao["estado"] in estados:
            return situacao
        time.sleep(0.05)
    raise AssertionError(f"a análise não terminou: {analisador.situacao(pid)}")


def test_analisador_grava_e_usa_o_cache(motor):
    partidas = Partidas()
    analisador = an.Analisador(motor, partidas, lambda: RAPIDO)
    try:
        pid = partida_salva(partidas, "e4 e5 Nf3 Qh4 Nxh4", "1-0")
        assert analisador.situacao(pid)["estado"] == "nenhuma"
        assert analisador.agendar(pid)["estado"] in ("na_fila", "analisando")
        situacao = esperar(analisador, pid)
        assert situacao["estado"] == "concluida", situacao
        analise = situacao["analise"]
        assert analise["profundidade"] == 12
        assert [l["classificacao"] for l in analise["lances"]][3] == "capivarada"
        assert analise["lances"][3]["san"] == "Qh4" and analise["lances"][3]["melhor_san"]
        assert analise["contagens"]["pretas"]["capivarada"] == 1
        assert analise["precisao"]["brancas"] > analise["precisao"]["pretas"]
        assert analise["lances"][3]["win_depois"] > 90  # win% das brancas depois de Dh4??
        # Marcada como analisada e com a precisão do jogador na lista
        assert partidas.consultar("SELECT analisada FROM partidas WHERE id = ?", (pid,))[0][0] == 1
        assert partidas.listar()[0]["precisao"] == analise["precisao"]["brancas"]
        # De novo: vem do cache, sem analisar outra vez
        assert analisador.agendar(pid)["estado"] == "concluida"
        # Refazer analisa de novo e substitui (sem duplicar lances); o resultado se repete
        analisador.agendar(pid, refazer=True)
        refeita = esperar(analisador, pid)
        assert refeita["estado"] == "concluida"
        assert refeita["analise"]["precisao"] == analise["precisao"]
        assert [l["aval_depois"] for l in refeita["analise"]["lances"]] == [l["aval_depois"] for l in analise["lances"]]
        assert partidas.consultar("SELECT COUNT(*) FROM analises_lances WHERE partida_id = ?", (pid,))[0][0] == 5
    finally:
        analisador.encerrar()
        partidas.fechar()


def test_analisador_cancela(motor):
    partidas = Partidas()
    # Tempo fixo por posição, para dar tempo de cancelar no meio
    analisador = an.Analisador(motor, partidas, lambda: {"tempo_por_lance_s": 0.3})
    try:
        pid = partida_salva(partidas, "e4 e5 Nf3 Nc6 Bc4 Bc5 c3 Nf6 d4 exd4 cxd4 Bb4+ Nc3 Nxe4 O-O Bxc3")
        analisador.agendar(pid)
        esperar(analisador, pid, estados=("analisando",))
        while analisador.situacao(pid)["feitos"] < 1:
            time.sleep(0.05)
        analisador.cancelar(pid)
        situacao = esperar(analisador, pid)
        assert situacao["estado"] == "cancelada" and situacao["analise"] is None
        assert partidas.consultar("SELECT COUNT(*) FROM analises_lances")[0][0] == 0
    finally:
        analisador.encerrar()
        partidas.fechar()


def test_analisador_recusa_partida_em_andamento_ou_sem_lances(motor):
    partidas = Partidas()
    analisador = an.Analisador(motor, partidas, lambda: RAPIDO)
    try:
        andamento = partida_salva(partidas, "e4 e5", "*")
        with pytest.raises(ErroPartida, match="Termine"):
            analisador.agendar(andamento)
        vazia = partida_salva(partidas, "", "1-0")
        with pytest.raises(ErroPartida, match="lances"):
            analisador.agendar(vazia)
        with pytest.raises(ErroPartida) as erro:
            analisador.agendar(999)
        assert erro.value.status == 404
    finally:
        analisador.encerrar()
        partidas.fechar()


def test_sem_stockfish_a_analise_avisa(tmp_path):
    from app.servidor.motor import Motor

    motor = Motor(tmp_path / "nao_existe.exe")
    partidas = Partidas()
    analisador = an.Analisador(motor, partidas, lambda: RAPIDO)
    try:
        pid = partida_salva(partidas, "e4 e5", "1-0")
        analisador.agendar(pid)
        situacao = esperar(analisador, pid)
        assert situacao["estado"] == "erro" and "instalar.bat" in situacao["mensagem"]
    finally:
        analisador.encerrar()
        motor.encerrar()
        partidas.fechar()
