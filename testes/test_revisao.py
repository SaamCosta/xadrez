"""Revisão (subfase 2.2): "Jogar daqui" (partida a partir de uma posição) e "Tentar de novo"."""

import json

import chess
import pytest
from fastapi.testclient import TestClient

from app.servidor import analise as an
from app.servidor.caminhos import STOCKFISH
from app.servidor.main import criar_app
from app.servidor.partidas import ErroPartida, Partidas, posicao_inicial

from test_analise import RAPIDO, esperar, partida_salva

precisa_stockfish = pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")

# Depois de 1.e4 e5 2.Cf3 Cc6 3.Bc4: vez das pretas, lance 3, e a regra dos 50 lances "andando"
FEN_ITALIANA = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 7 3"
FEN_MATE = "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3"  # mate do louco: brancas levaram mate


# ---- Jogar daqui -------------------------------------------------------------------------------

def test_posicao_inicial():
    assert posicao_inicial(None) == chess.Board()
    board = posicao_inicial(FEN_ITALIANA)
    assert board.turn == chess.BLACK and board.fullmove_number == 3
    assert board.halfmove_clock == 0  # partida nova: a contagem dos 50 lances recomeça
    for fen in ("isso não é FEN", "8/8/8/8/8/8/8/8 w - - 0 1"):
        with pytest.raises(ErroPartida):
            posicao_inicial(fen)
    with pytest.raises(ErroPartida, match="já terminou"):
        posicao_inicial(FEN_MATE)
    with pytest.raises(ErroPartida, match="já terminou"):
        posicao_inicial("8/8/4k3/8/8/4K3/8/8 w - - 0 1")  # só os reis


def test_partida_a_partir_de_uma_posicao_e_salva_e_volta(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    partidas = Partidas(arquivo)
    partida = partidas.criar(3, "brancas", "treino", fen=FEN_ITALIANA)
    estado = partida.estado()
    assert estado["fen_inicial"].startswith("r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 0 3")
    assert not estado["vez_do_jogador"]  # as pretas (computador) jogam primeiro
    partida.jogar_lance_do_computador(chess.Move.from_uci("g8f6"))
    partida.jogar_lance_do_jogador("d2d3")
    partidas.salvar(partida)
    pgn = partida.pgn()
    assert '[FEN "' in pgn and '[SetUp "1"]' in pgn
    assert partidas.consultar("SELECT fen_inicial FROM partidas WHERE id = ?", (partida.id,))[0][0] == estado["fen_inicial"]
    partidas.fechar()

    # Abrindo de novo (como depois de fechar o app): a mesma posição e os mesmos lances
    outra = Partidas(arquivo)
    volta = outra.obter(partida.id)
    assert [lance["san"] for lance in volta.lances()] == ["Nf6", "d3"]
    assert volta.board.fen() == partida.board.fen()
    assert volta.lances_do_jogador() == [chess.Move.from_uci("d2d3")]
    outra.fechar()


@precisa_stockfish
def test_api_jogar_daqui(tmp_path):
    dados = tmp_path / "dados"
    with TestClient(criar_app(dados=dados, pensar=False)) as c:
        resposta = c.post("/api/partidas", json={"nivel": 2, "cor": "brancas", "modo": "treino", "fen": FEN_ITALIANA,
                                                 "lembrar": False})
        assert resposta.status_code == 200
        estado = resposta.json()
        assert estado["vez"] == "pretas" and not estado["vez_do_jogador"]
        depois = c.post(f"/api/partidas/{estado['id']}/computador").json()
        assert len(depois["lances"]) == 1 and depois["vez_do_jogador"]
        # Posições que não servem viram uma mensagem amigável
        for fen in (FEN_MATE, "lixo"):
            ruim = c.post("/api/partidas", json={"nivel": 2, "cor": "brancas", "modo": "treino", "fen": fen})
            assert ruim.status_code == 400 and ruim.json()["erro"]
        # A posição não vai para a "última escolha" da Nova partida
        c.post("/api/partidas", json={"nivel": 4, "cor": "pretas", "modo": "livre", "fen": FEN_ITALIANA})
        config = json.loads((dados / "config.json").read_text(encoding="utf-8"))
        assert config["nova_partida"]["nivel"] == 4 and "fen" not in config["nova_partida"]


@precisa_stockfish
def test_analise_de_partida_que_comecou_numa_posicao(motor):
    partidas = Partidas()
    analisador = an.Analisador(motor, partidas, lambda: RAPIDO)
    try:
        partida = partidas.criar(1, "pretas", "livre", fen=FEN_ITALIANA)
        partida.jogar_lance_do_jogador("d8h4")  # 3...Dh4?? entrega a dama ao cavalo de f3
        partida.jogar_lance_do_computador(chess.Move.from_uci("f3h4"))
        partida.desistir()
        partidas.salvar(partida)
        analisador.agendar(partida.id)
        analise = esperar(analisador, partida.id)["analise"]
        assert [l["cor"] for l in analise["lances"]] == ["pretas", "brancas"]
        assert analise["lances"][0]["classificacao"] == "capivarada"
        assert analise["precisao"]["pretas"] is not None
    finally:
        analisador.encerrar()
        partidas.fechar()


# ---- Tentar de novo ------------------------------------------------------------------------------

@precisa_stockfish
def test_tentar_de_novo(motor):
    partidas = Partidas()
    analisador = an.Analisador(motor, partidas, lambda: RAPIDO)
    try:
        pid = partida_salva(partidas, "e4 e5 Nf3 Qh4 Nxh4", "1-0")
        analisador.agendar(pid)
        lance = esperar(analisador, pid)["analise"]["lances"][3]  # 2...Dh4??
        assert lance["classificacao"] == "capivarada"

        melhor = analisador.tentar(pid, 4, lance["melhor_uci"])
        assert melhor["melhor"] and melhor["acertou"] and melhor["classificacao"] == "melhor"

        bom = analisador.tentar(pid, 4, "b8c6")  # 2...Cc6, o lance normal
        assert bom["acertou"] and bom["classificacao"] in ("melhor", "bom") and bom["san"] == "Nc6"

        ruim = analisador.tentar(pid, 4, "d8g5")  # 2...Dg5?? também entrega a dama
        assert not ruim["acertou"] and ruim["classificacao"] == "capivarada" and not ruim["melhorou"]
        # 2.3: a explicação conta o que a resposta do adversário mostra, sem revelar o melhor lance
        assert "dama" in ruim["explicacao"] and "Cxg5" in ruim["explicacao"]
        assert melhor["explicacao"] == "" and bom["explicacao"] == ""

        igual = analisador.tentar(pid, 4, "d8h4")
        assert igual["igual_ao_jogado"] and not igual["acertou"] and igual["classificacao"] == "capivarada"

        with pytest.raises(ErroPartida):
            analisador.tentar(pid, 4, "e8e6")  # ilegal
        with pytest.raises(ErroPartida):
            analisador.tentar(pid, 4, "xyz")
        with pytest.raises(ErroPartida) as erro:
            analisador.tentar(pid, 99, "b8c6")
        assert erro.value.status == 404
    finally:
        analisador.encerrar()
        partidas.fechar()


@precisa_stockfish
def test_api_tentativa(tmp_path):
    dados = tmp_path / "dados"
    dados.mkdir()
    (dados / "config.json").write_text(json.dumps({"analise": {"profundidade": 10}}), encoding="utf-8")
    with TestClient(criar_app(dados=dados, pensar=False)) as c:
        pid = partida_salva(c.app.state.partidas, "e4 e5 Nf3 Qh4 Nxh4", "1-0")
        sem_analise = c.post(f"/api/partidas/{pid}/analise/tentativa", json={"ply": 4, "uci": "b8c6"})
        assert sem_analise.status_code == 404 and "Analise" in sem_analise.json()["erro"]
        c.post(f"/api/partidas/{pid}/analise")
        esperar(c.app.state.analisador, pid)
        resposta = c.post(f"/api/partidas/{pid}/analise/tentativa", json={"ply": 4, "uci": "b8c6"})
        assert resposta.status_code == 200 and resposta.json()["acertou"]
        ilegal = c.post(f"/api/partidas/{pid}/analise/tentativa", json={"ply": 4, "uci": "e1e3"})
        assert ilegal.status_code == 400
