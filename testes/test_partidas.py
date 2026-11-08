import json
import random

import chess
import pytest
from fastapi.testclient import TestClient

from app.servidor.caminhos import STOCKFISH
from app.servidor.main import criar_app
from app.servidor.partidas import ErroPartida, Partidas, fim_pelas_regras

precisa_stockfish = pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")


# ---- Regras de fim de jogo -------------------------------------------------------------------

def test_fim_pelas_regras():
    assert fim_pelas_regras(chess.Board()) is None
    mate = chess.Board()
    for san in ["f3", "e5", "g4", "Qh4#"]:
        mate.push_san(san)
    assert fim_pelas_regras(mate) == ("0-1", "xeque-mate")
    assert fim_pelas_regras(chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")) == ("1/2-1/2", "afogamento")
    assert fim_pelas_regras(chess.Board("8/8/4k3/8/8/3NK3/8/8 w - - 0 1")) == ("1/2-1/2", "material insuficiente")
    assert fim_pelas_regras(chess.Board("4k3/8/8/8/8/8/4P3/4K2R w - - 100 80")) == ("1/2-1/2", "50 lances")
    repeticao = chess.Board()
    for san in ["Nf3", "Nf6", "Ng1", "Ng8"] * 2:
        repeticao.push_san(san)
    assert fim_pelas_regras(repeticao) == ("1/2-1/2", "repetição")


def test_vencedor_conforme_a_cor_do_jogador():
    partidas = Partidas()
    p = partidas.criar(1, "pretas", "treino")
    for uci in ["f2f3", "e7e5", "g2g4"]:
        if p.board.turn == p.cor_jogador:
            p.jogar_lance_do_jogador(uci)
        else:
            p.jogar_lance_do_computador(chess.Move.from_uci(uci))
    p.jogar_lance_do_jogador("d8h4")
    assert p.fim["resultado"] == "0-1" and p.fim["motivo"] == "xeque-mate"
    assert p.fim["vencedor"] == "jogador" and p.fim["titulo"] == "Você venceu!"
    with pytest.raises(ErroPartida, match="já terminou"):
        p.desistir()


def test_lances_invalidos_e_fora_de_vez():
    partidas = Partidas()
    p = partidas.criar(3, "brancas", "livre")
    with pytest.raises(ErroPartida, match="não é permitido"):
        p.jogar_lance_do_jogador("e2e5")
    with pytest.raises(ErroPartida, match="formato"):
        p.jogar_lance_do_jogador("xyz")
    p.jogar_lance_do_jogador("e2e4")
    with pytest.raises(ErroPartida, match="vez do computador"):
        p.jogar_lance_do_jogador("d2d4")
    p.desistir()
    assert p.fim["resultado"] == "0-1" and p.fim["vencedor"] == "computador"
    assert p.estado()["lances"] == [{"uci": "e2e4", "san": "e4"}]


def test_sorteio_e_validacao_na_criacao():
    partidas = Partidas()
    cores = {partidas.criar(1, "sorteio", "treino", rng=random.Random(i)).cor_jogador for i in range(20)}
    assert cores == {chess.WHITE, chess.BLACK}
    for args in [(9, "brancas", "treino"), (1, "verde", "treino"), (1, "brancas", "rapido"),
                 (1, "brancas", "treino", "2+1")]:
        with pytest.raises(ErroPartida):
            partidas.criar(*args)
    with pytest.raises(ErroPartida) as erro:
        partidas.obter(999)
    assert erro.value.status == 404


# ---- API ----------------------------------------------------------------------------------

@pytest.fixture
def cliente(tmp_path):
    app = criar_app(dados=tmp_path / "dados", pensar=False)
    with TestClient(app) as c:
        c.config = tmp_path / "dados" / "config.json"
        yield c


def test_api_niveis_e_ultima_escolha(cliente):
    corpo = cliente.get("/api/niveis").json()
    assert [n["numero"] for n in corpo["niveis"]] == list(range(1, 9))
    assert corpo["ultima_escolha"] == {"nivel": 1, "cor": "brancas", "modo": "treino", "relogio": None}
    assert corpo["relogios"] == ["30+0", "15+10", "10+5", "10+0", "5+3", "3+2", "1+0"]
    pedido = {"nivel": 4, "cor": "sorteio", "modo": "livre", "relogio": "5+3"}
    assert cliente.post("/api/partidas", json=pedido).status_code == 200
    assert cliente.get("/api/niveis").json()["ultima_escolha"] == pedido
    assert json.loads(cliente.config.read_text(encoding="utf-8"))["nova_partida"]["nivel"] == 4
    # A revanche não muda a escolha guardada
    cliente.post("/api/partidas", json={"nivel": 2, "cor": "pretas", "modo": "treino", "lembrar": False})
    assert cliente.get("/api/niveis").json()["ultima_escolha"]["nivel"] == 4


def test_api_erros_amigaveis(cliente):
    assert cliente.post("/api/partidas", json={"nivel": 1, "cor": "azul", "modo": "treino"}).json() == {
        "erro": "Pedido inválido."}
    resposta = cliente.get("/api/partidas/42")
    assert resposta.status_code == 404 and "não encontrada" in resposta.json()["erro"]
    partida = cliente.post("/api/partidas", json={"nivel": 1, "cor": "brancas", "modo": "treino"}).json()
    resposta = cliente.post(f"/api/partidas/{partida['id']}/lance", json={"uci": "e2e5"})
    assert resposta.status_code == 400 and resposta.json()["erro"] == "Esse lance não é permitido pelas regras."
    resposta = cliente.post(f"/api/partidas/{partida['id']}/computador")
    assert resposta.status_code == 409


def test_api_sem_stockfish_avisa(tmp_path):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe", pensar=False)
    with TestClient(app) as c:
        # Nível 8: sempre usa o motor (os outros abririam pelo livro, sem o Stockfish)
        partida = c.post("/api/partidas", json={"nivel": 8, "cor": "pretas", "modo": "treino"}).json()
        resposta = c.post(f"/api/partidas/{partida['id']}/computador")
    assert resposta.status_code == 503 and "instalar.bat" in resposta.json()["erro"]


@precisa_stockfish
@pytest.mark.parametrize("nivel", [1, 4, 8])
@pytest.mark.parametrize("cor", ["brancas", "pretas"])
def test_api_partida_completa_ate_o_fim(cliente, nivel, cor):
    """O jogador faz lances aleatórios; a partida tem de terminar por uma regra, sem erros."""
    partida = cliente.post("/api/partidas", json={"nivel": nivel, "cor": cor, "modo": "treino"}).json()
    pid = partida["id"]
    rng = random.Random(nivel)
    estado = partida
    for _ in range(1500):  # o nível 1 às vezes "passeia" num final ganho até a regra dos 50 lances
        if estado["fim"]:
            break
        if estado["vez_do_jogador"]:
            board = chess.Board(estado["fen"])
            uci = rng.choice(list(board.legal_moves)).uci()
            estado = cliente.post(f"/api/partidas/{pid}/lance", json={"uci": uci}).json()
        else:
            estado = cliente.post(f"/api/partidas/{pid}/computador").json()
            assert "lance_computador" in estado
    assert estado["fim"], "a partida deveria ter terminado"
    assert estado["fim"]["motivo"] in {"xeque-mate", "afogamento", "material insuficiente", "repetição", "50 lances"}
    assert estado["cor_jogador"] == cor
    # Depois do fim, nada mais vale
    assert cliente.post(f"/api/partidas/{pid}/desistir").status_code == 409


@precisa_stockfish
def test_api_desistencia_e_empate(cliente):
    partida = cliente.post("/api/partidas", json={"nivel": 2, "cor": "brancas", "modo": "livre"}).json()
    pid = partida["id"]
    resposta = cliente.post(f"/api/partidas/{pid}/empate").json()
    assert resposta["aceito"] is False and "lance 20" in resposta["mensagem"]
    assert resposta["estado"]["fim"] is None
    estado = cliente.post(f"/api/partidas/{pid}/desistir").json()
    assert estado["fim"]["motivo"] == "desistência"
    assert estado["fim"]["resultado"] == "0-1" and estado["fim"]["vencedor"] == "computador"


@precisa_stockfish
def test_api_computador_comeca_quando_jogador_tem_as_pretas(cliente):
    partida = cliente.post("/api/partidas", json={"nivel": 1, "cor": "pretas", "modo": "treino"}).json()
    assert partida["vez_do_jogador"] is False
    estado = cliente.post(f"/api/partidas/{partida['id']}/computador").json()
    assert len(estado["lances"]) == 1 and estado["vez_do_jogador"] is True
    assert estado["lance_computador"]["san"] in {"e4", "d4", "c4", "Nf3"}  # do livro
