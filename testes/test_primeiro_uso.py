"""Boas-vindas e Novidades (7.3): o ponto de partida pelas respostas, o NOVIDADES.md, quem é usuário novo, a
janela de novidades só numa versão nova (e uma vez), e as respostas gravadas no config.json."""

import json

import pytest
from fastapi.testclient import TestClient

from app.servidor import VERSAO
from app.servidor.main import criar_app
from app.servidor.primeiro_uso import (ARQUIVO_NOVIDADES, ErroBoasVindas, PrimeiroUso, chave_versao, ler_novidades,
                                       novidades_entre, recomendacao)

NOVIDADES = """# Novidades do Xadrez

Texto de abertura com `## 9.9.9 — falso` no meio da linha, que não é título.

## 1.4.0 — 01/12/2026
- **Coisa nova** grande,
  que continua na linha de baixo.
- Outra coisa.

## 1.3.0 — 22/11/2026
- A versão das boas-vindas.

## 1.2.5
## Outro título qualquer
- isto não é de versão nenhuma

## 1.2.0 — 22/11/2026
- O primeiro pacote.
"""


@pytest.fixture
def arquivo_novidades(tmp_path):
    arquivo = tmp_path / "NOVIDADES.md"
    arquivo.write_text(NOVIDADES, encoding="utf-8")
    return arquivo


@pytest.fixture
def cliente(tmp_path, arquivo_novidades):
    with TestClient(criar_app(dados=tmp_path / "dados", pensar=False, arquivo_novidades=arquivo_novidades)) as c:
        yield c


def config(cliente) -> dict:
    return json.loads(cliente.app.state.arquivos["config"].read_text(encoding="utf-8"))


def inserir_partida(cliente):
    cliente.app.state.partidas.executar(
        "INSERT INTO partidas (iniciada_em, modo, nivel, cor_jogador, resultado, pgn, lances, origem)"
        " VALUES ('2026-11-20T10:00:00', 'treino', 1, 'brancas', '*', '', 0, 'app')")


def test_recomendacao_pelas_respostas():
    assert recomendacao("nao", "clube_online") == {"ponto_de_partida": "licoes", "nivel": 1}
    assert recomendacao("mais_ou_menos", "as_vezes") == {"ponto_de_partida": "licoes", "nivel": 1}
    assert recomendacao("sim", "nunca") == {"ponto_de_partida": "licoes", "nivel": 1}
    assert recomendacao("sim", "as_vezes") == {"ponto_de_partida": "puzzles", "nivel": 2}
    assert recomendacao("sim", "clube_online") == {"ponto_de_partida": "partida", "nivel": 4}
    with pytest.raises(ErroBoasVindas):
        recomendacao("talvez", "nunca")


def test_ler_novidades_e_versoes_entre(arquivo_novidades, tmp_path):
    secoes = ler_novidades(arquivo_novidades)
    assert [s["versao"] for s in secoes] == ["1.4.0", "1.3.0", "1.2.0"]   # a 1.2.5 não tem itens
    assert secoes[0]["data"] == "01/12/2026"
    assert secoes[0]["itens"] == ["**Coisa nova** grande, que continua na linha de baixo.", "Outra coisa."]
    assert [s["versao"] for s in novidades_entre(secoes, "1.2.0", "1.4.0")] == ["1.4.0", "1.3.0"]
    assert [s["versao"] for s in novidades_entre(secoes, "1.3.0", "1.3.0")] == []
    assert chave_versao("1.10.0") > chave_versao("1.9.9") and chave_versao("x") == (0,)
    assert ler_novidades(tmp_path / "nao-existe.md") == []


def test_o_novidades_do_projeto_tem_a_versao_atual():
    secoes = ler_novidades(ARQUIVO_NOVIDADES)
    assert secoes and secoes[0]["versao"] == VERSAO and secoes[0]["itens"]


def test_usuario_novo_ve_as_boas_vindas_e_nao_as_novidades(cliente):
    r = cliente.post("/api/inicio").json()
    assert r == {"boas_vindas": True, "novidades": None}
    assert config(cliente)["novidades"]["versao_vista"] == VERSAO
    assert cliente.get("/api/boas-vindas").json()["usuario_novo"] is True


def test_responder_grava_no_config_e_muda_o_plano(cliente):
    r = cliente.post("/api/boas-vindas", json={"regras": "sim", "experiencia": "clube_online", "fonte": "grande"})
    assert r.status_code == 200 and r.json() == {"ponto_de_partida": "partida", "nivel": 4}
    c = config(cliente)
    assert c["boas_vindas"]["feita"] is True and c["boas_vindas"]["pulada"] is False
    assert c["boas_vindas"]["regras"] == "sim" and c["boas_vindas"]["experiencia"] == "clube_online"
    assert c["interface"]["fonte"] == "grande" and c["nova_partida"]["nivel"] == 4
    assert cliente.post("/api/inicio").json()["boas_vindas"] is False
    # Quem ainda não jogou vê a partida contra o nível escolhido no "O que fazer hoje"
    partida = [a for a in cliente.get("/api/progresso/plano").json()["plano"] if a["tipo"] == "partida"][0]
    assert "nível 4" in partida["titulo"] and "boas-vindas" in partida["texto"]
    assert partida["link"] == "#/nova-partida?nivel=4"


def test_respostas_invalidas(cliente):
    assert cliente.post("/api/boas-vindas", json={"regras": "x", "experiencia": "nunca"}).status_code == 400
    assert cliente.post("/api/boas-vindas", json={"regras": "sim", "experiencia": "nunca",
                                                  "fonte": "gigante"}).status_code == 400
    arquivo = cliente.app.state.arquivos["config"]
    assert not arquivo.exists() or config(cliente)["boas_vindas"]["feita"] is False


def test_pular_e_pular_depois_de_responder(cliente):
    assert cliente.post("/api/boas-vindas/pular").json() == {"ok": True}
    c = config(cliente)["boas_vindas"]
    assert c["feita"] is True and c["pulada"] is True and c["regras"] is None
    assert cliente.post("/api/inicio").json()["boas_vindas"] is False
    # O plano continua com o nível 1 (pular não escolhe nível)
    partida = [a for a in cliente.get("/api/progresso/plano").json()["plano"] if a["tipo"] == "partida"][0]
    assert "nível 1" in partida["titulo"]
    # Responder (em Configurações) e depois "pular" de novo não apaga as respostas
    cliente.post("/api/boas-vindas", json={"regras": "sim", "experiencia": "as_vezes"})
    cliente.post("/api/boas-vindas/pular")
    c = config(cliente)["boas_vindas"]
    assert c["pulada"] is False and c["ponto_de_partida"] == "puzzles" and c["nivel"] == 2


def test_quem_ja_usa_o_app_nao_ve_as_boas_vindas_e_ve_as_novidades_uma_vez(cliente):
    inserir_partida(cliente)
    # Sem versao_vista e com dados = veio de uma versão anterior à 7.3: as novidades depois da 1.2.0
    r = cliente.post("/api/inicio").json()
    assert r["boas_vindas"] is False
    assert r["novidades"]["versao"] == VERSAO
    assert [v["versao"] for v in r["novidades"]["versoes"]] == ["1.4.0", "1.3.0"]
    # Enquanto a janela não for fechada, ela volta a cada abertura
    assert cliente.post("/api/inicio").json()["novidades"] is not None
    assert cliente.post("/api/novidades/vista").json() == {"ok": True}
    assert config(cliente)["novidades"]["versao_vista"] == VERSAO
    assert cliente.post("/api/inicio").json()["novidades"] is None
    # A lista inteira (Configurações → Sobre)
    todas = cliente.get("/api/novidades").json()
    assert [v["versao"] for v in todas["versoes"]] == ["1.4.0", "1.3.0", "1.2.0"]


def test_versao_nova_mostra_o_que_veio_depois_da_vista(tmp_path, arquivo_novidades):
    arquivo = tmp_path / "config.json"
    arquivo.write_text(json.dumps({"novidades": {"versao_vista": "1.2.0"}}), encoding="utf-8")
    uso = PrimeiroUso(arquivo, contar=lambda sql: 1, versao="1.4.0", arquivo_novidades=arquivo_novidades)
    r = uso.ao_abrir()
    assert [v["versao"] for v in r["novidades"]["versoes"]] == ["1.4.0", "1.3.0"]
    uso.marcar_vista()
    assert uso.ao_abrir()["novidades"] is None
    # Uma versão sem nada no NOVIDADES.md não mostra janela nenhuma, e fica marcada como vista
    uso = PrimeiroUso(arquivo, contar=lambda sql: 1, versao="1.4.1", arquivo_novidades=arquivo_novidades)
    assert uso.ao_abrir()["novidades"] is None
    assert json.loads(arquivo.read_text(encoding="utf-8"))["novidades"]["versao_vista"] == "1.4.1"
    # Um banco que não responde não mostra as boas-vindas (na dúvida, a pessoa já usa o app)
    def quebrado(sql):
        raise RuntimeError("banco fora do ar")
    assert PrimeiroUso(arquivo, contar=quebrado).usuario_novo() is False


def test_progresso_de_um_treino_tambem_conta_como_uso(cliente):
    cliente.app.state.partidas.executar(
        "INSERT INTO licoes_progresso (id, status, estrelas, tentativas) VALUES ('valor-das-pecas', 'iniciada', 0, 1)")
    assert cliente.post("/api/inicio").json()["boas_vindas"] is False
