"""API da subfase 1.3: relógio, ajudas, desfazer, lista de partidas e continuar depois de fechar."""

import chess
import pytest
from fastapi.testclient import TestClient

from app.servidor.caminhos import STOCKFISH
from app.servidor.main import criar_app

precisa_stockfish = pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")


class TempoFalso:
    def __init__(self):
        self.t = 100.0

    def __call__(self):
        return self.t

    def passar(self, segundos):
        self.t += segundos


def abrir(dados, tempo=None):
    app = criar_app(dados=dados, pensar=False)
    if tempo:
        app.state.partidas.agora = tempo
    return TestClient(app)


def nova(cliente, **pedido):
    corpo = {"nivel": 1, "cor": "brancas", "modo": "treino", **pedido}
    resposta = cliente.post("/api/partidas", json=corpo)
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def lance(cliente, pid, uci):
    resposta = cliente.post(f"/api/partidas/{pid}/lance", json={"uci": uci})
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def computador(cliente, pid):
    resposta = cliente.post(f"/api/partidas/{pid}/computador")
    assert resposta.status_code == 200, resposta.text
    return resposta.json()


def test_controle_invalido(tmp_path):
    with abrir(tmp_path / "dados") as c:
        resposta = c.post("/api/partidas", json={"nivel": 1, "cor": "brancas", "modo": "treino", "relogio": "2+1"})
    assert resposta.status_code == 400 and "tempo" in resposta.json()["erro"]


@precisa_stockfish
def test_partida_3_mais_2_termina_por_tempo(tmp_path):
    tempo = TempoFalso()
    with abrir(tmp_path / "dados", tempo) as c:
        estado = nova(c, relogio="3+2", modo="livre")
        pid = estado["id"]
        assert estado["relogio"] == {"base_s": 180, "incremento_s": 2, "texto": "3+2",
                                     "brancas_ms": 180_000, "pretas_ms": 180_000, "correndo": None}
        lance(c, pid, "e2e4")
        estado = computador(c, pid)
        assert estado["relogio"]["correndo"] == "brancas"
        tempo.passar(20)
        estado = lance(c, pid, "g1f3")
        assert estado["relogio"]["brancas_ms"] == 180_000 - 20_000 + 2_000
        assert estado["relogio"]["correndo"] == "pretas"
        estado = computador(c, pid)  # o computador gasta tempo de verdade (aqui, só o da conta)
        assert 170_000 < estado["relogio"]["pretas_ms"] <= 182_000
        tempo.passar(200)  # o jogador "esquece" do relógio
        estado = c.get(f"/api/partidas/{pid}").json()
        assert estado["fim"]["motivo"] == "tempo" and estado["fim"]["vencedor"] == "computador"
        assert estado["relogio"]["brancas_ms"] == 0 and estado["relogio"]["correndo"] is None
        # Um lance atrasado não vale mais
        assert c.post(f"/api/partidas/{pid}/lance", json={"uci": "d2d4"}).status_code == 409
        lista = c.get("/api/partidas").json()["partidas"]
        assert lista[0]["id"] == pid and lista[0]["relogio"] == "3+2" and lista[0]["motivo_fim"] == "tempo"
        pgn = c.get(f"/api/partidas/{pid}/pgn").json()["pgn"]
        assert '[TimeControl "180+2"]' in pgn and '[Termination "time forfeit"]' in pgn and "[%clk" in pgn


@precisa_stockfish
def test_fechar_e_continuar(tmp_path):
    dados = tmp_path / "dados"
    with abrir(dados) as c:
        pid = nova(c, nivel=2, cor="pretas", relogio="10+5")["id"]
        computador(c, pid)
        primeiro = c.get(f"/api/partidas/{pid}").json()["lances"][0]["uci"]
        lance(c, pid, "e7e5" if primeiro != "e2e3" else "d7d5")
        computador(c, pid)
        antes = c.get(f"/api/partidas/{pid}").json()
    # O app fechou; abre de novo
    with abrir(dados) as c:
        andamento = c.get("/api/partidas/em-andamento").json()["partida"]
        assert andamento["id"] == pid and andamento["nivel"]["numero"] == 2 and andamento["cor_jogador"] == "pretas"
        depois = c.get(f"/api/partidas/{pid}").json()
        assert depois["lances"] == antes["lances"] and depois["vez_do_jogador"]
        assert depois["relogio"]["texto"] == "10+5" and depois["relogio"]["correndo"] == "pretas"
        assert abs(depois["relogio"]["pretas_ms"] - antes["relogio"]["pretas_ms"]) < 2_000
        uci = next(iter(chess.Board(depois["fen"]).legal_moves)).uci()
        assert lance(c, pid, uci)["lances"][-1]["uci"] == uci


@precisa_stockfish
def test_ajudas_do_nivel_1_no_treino(tmp_path):
    with abrir(tmp_path / "dados") as c:
        estado = nova(c)
        pid = estado["id"]
        ajudas = estado["ajudas"]
        assert ajudas["ativas"] and ajudas["config"]["aviso"] == "sempre" and ajudas["restantes"]["dicas"] is None
        lance(c, pid, "e2e4")
        estado = computador(c, pid)
        automaticas = estado["ajudas"]["automaticas"]
        assert isinstance(automaticas["penduradas"], list) and "texto" in automaticas["ameaca"]
        # Dica: pedir duas vezes na mesma posição conta uma só
        dica = c.post(f"/api/partidas/{pid}/ajuda/dica").json()
        assert dica["ajuda"]["uci"] and dica["ajuda"]["texto"]
        dica2 = c.post(f"/api/partidas/{pid}/ajuda/dica").json()
        assert dica2["ajuda"] == dica["ajuda"] and dica2["estado"]["ajudas"]["usadas"]["dicas"] == 1
        # Desfazer volta o lance do jogador e a resposta
        estado = c.post(f"/api/partidas/{pid}/desfazer").json()
        assert estado["lances"] == [] and estado["ajudas"]["usadas"]["desfazer"] == 1


@precisa_stockfish
def test_aviso_de_lance_que_entrega_peca(tmp_path):
    with abrir(tmp_path / "dados") as c:
        pid = nova(c, nivel=3)["id"]
        partidas = c.app.state.partidas
        partida = partidas.obter(pid)
        for san in ["e4", "e5", "Qh5", "Nc6"]:
            partida.board.push_san(san)
        # Nível 3: só perdas grandes. Qxe5+?? entrega a dama; Ba6?? (só um bispo) não gera aviso
        aviso = c.post(f"/api/partidas/{pid}/conferir-lance", json={"uci": "h5e5"}).json()["aviso"]
        assert aviso and "sua dama" in aviso["texto"]
        assert c.post(f"/api/partidas/{pid}/conferir-lance", json={"uci": "f1a6"}).json()["aviso"] is None
        assert c.get(f"/api/partidas/{pid}").json()["ajudas"]["usadas"]["avisos"] == 1
        # Nível 3: peças em perigo e ameaça só ao pedir (e contam como ajuda usada)
        estado = c.get(f"/api/partidas/{pid}").json()
        assert estado["ajudas"]["automaticas"] == {}
        resposta = c.post(f"/api/partidas/{pid}/ajuda/penduradas").json()
        assert resposta["ajuda"]["casas"] == [] and "Nenhuma" in resposta["ajuda"]["texto"]
        resposta = c.post(f"/api/partidas/{pid}/ajuda/ameaca").json()
        assert "texto" in resposta["ajuda"]
        usadas = resposta["estado"]["ajudas"]["usadas"]
        assert usadas["penduradas"] == 1 and usadas["ameaca"] == 1


@precisa_stockfish
def test_livre_nao_tem_ajudas(tmp_path):
    with abrir(tmp_path / "dados") as c:
        estado = nova(c, modo="livre")
        pid = estado["id"]
        assert estado["ajudas"]["ativas"] is False and estado["ajudas"]["automaticas"] == {}
        assert c.post(f"/api/partidas/{pid}/conferir-lance", json={"uci": "e2e4"}).json() == {"aviso": None}
        for tipo in ("dica", "penduradas", "ameaca"):
            assert c.post(f"/api/partidas/{pid}/ajuda/{tipo}").status_code == 409
        assert c.post(f"/api/partidas/{pid}/desfazer").status_code == 409
        config = {"aviso": "sempre", "penduradas": "sempre", "ameaca": "sempre", "dicas": -1, "desfazer": -1}
        assert c.post(f"/api/partidas/{pid}/ajudas", json=config).status_code == 409


def test_engrenagem_ajusta_as_ajudas(tmp_path):
    with abrir(tmp_path / "dados") as c:
        pid = nova(c, nivel=7)["id"]
        assert c.post(f"/api/partidas/{pid}/ajuda/dica").status_code == 409
        config = {"aviso": "grandes", "penduradas": "pedir", "ameaca": "nao", "dicas": 3, "desfazer": 1}
        estado = c.post(f"/api/partidas/{pid}/ajudas", json=config).json()
        assert estado["ajudas"]["config"] == config and estado["ajudas"]["padrao"]["dicas"] == 0
        assert estado["ajudas"]["restantes"] == {"dicas": 3, "desfazer": 1}
        ruim = {**config, "dicas": 4}
        assert c.post(f"/api/partidas/{pid}/ajudas", json=ruim).status_code == 400
