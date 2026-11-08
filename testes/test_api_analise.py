"""API da análise (subfase 2.1): análise automática ao fim da partida, sob demanda e cancelamento."""

import json
import time

import pytest
from fastapi.testclient import TestClient

from app.servidor.caminhos import STOCKFISH
from app.servidor.main import criar_app

pytestmark = pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")


def abrir(dados, automatica=True):
    dados.mkdir(parents=True, exist_ok=True)
    config = {"analise": {"automatica": automatica, "profundidade": 10}}
    (dados / "config.json").write_text(json.dumps(config), encoding="utf-8")
    return TestClient(criar_app(dados=dados, pensar=False))


def partida_terminada(cliente) -> int:
    estado = cliente.post("/api/partidas", json={"nivel": 1, "cor": "brancas", "modo": "livre"}).json()
    pid = estado["id"]
    assert cliente.post(f"/api/partidas/{pid}/lance", json={"uci": "e2e4"}).status_code == 200
    assert cliente.post(f"/api/partidas/{pid}/computador").status_code == 200
    assert cliente.post(f"/api/partidas/{pid}/lance", json={"uci": "d1h5"}).status_code == 200
    assert cliente.post(f"/api/partidas/{pid}/desistir").status_code == 200
    return pid


def esperar(cliente, pid, limite_s=60):
    fim = time.monotonic() + limite_s
    while time.monotonic() < fim:
        corpo = cliente.get(f"/api/partidas/{pid}/analise").json()
        if corpo["estado"] in ("concluida", "cancelada", "erro"):
            return corpo
        time.sleep(0.1)
    raise AssertionError("a análise não terminou")


def test_analisa_sozinha_ao_terminar(tmp_path):
    with abrir(tmp_path / "dados") as c:
        pid = partida_terminada(c)
        corpo = esperar(c, pid)
        assert corpo["estado"] == "concluida"
        analise = corpo["analise"]
        assert len(analise["lances"]) == 3 and analise["profundidade"] == 10
        assert set(analise["contagens"]["brancas"]) >= {"melhor", "bom", "imprecisao", "erro", "capivarada",
                                                        "mate_perdido", "mate_permitido"}
        assert analise["precisao"]["brancas"] is not None
        lista = c.get("/api/partidas").json()["partidas"]
        assert lista[0]["precisao"] == analise["precisao"]["brancas"]


def test_sob_demanda_e_cancelar(tmp_path):
    with abrir(tmp_path / "dados", automatica=False) as c:
        pid = partida_terminada(c)
        assert c.get(f"/api/partidas/{pid}/analise").json()["estado"] == "nenhuma"
        corpo = c.post(f"/api/partidas/{pid}/analise/cancelar").json()
        assert corpo["estado"] == "nenhuma"
        assert c.post(f"/api/partidas/{pid}/analise").json()["estado"] in ("na_fila", "analisando", "concluida")
        assert esperar(c, pid)["estado"] == "concluida"
        # Refazer
        assert c.post(f"/api/partidas/{pid}/analise", json={"refazer": True}).status_code == 200
        assert esperar(c, pid)["estado"] == "concluida"


def test_partida_em_andamento_nao_e_analisada(tmp_path):
    with abrir(tmp_path / "dados") as c:
        pid = c.post("/api/partidas", json={"nivel": 1, "cor": "brancas", "modo": "livre"}).json()["id"]
        c.post(f"/api/partidas/{pid}/lance", json={"uci": "e2e4"})
        resposta = c.post(f"/api/partidas/{pid}/analise")
        assert resposta.status_code == 409 and "Termine" in resposta.json()["erro"]
        assert c.post("/api/partidas/999/analise").status_code == 404
