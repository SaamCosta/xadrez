import json

from app.servidor.config import PADRAO, carregar_config, salvar_config


def test_sem_arquivo_usa_padrao(tmp_path):
    assert carregar_config(tmp_path / "config.json") == PADRAO


def test_salvar_e_carregar(tmp_path):
    arquivo = tmp_path / "config.json"
    config = carregar_config(arquivo)
    config["janela"]["largura"] = 1100
    salvar_config(arquivo, config)
    assert carregar_config(arquivo)["janela"]["largura"] == 1100


def test_chaves_novas_do_padrao_sao_mantidas(tmp_path):
    arquivo = tmp_path / "config.json"
    arquivo.write_text(json.dumps({"janela": {"largura": 1000}, "extra": 1}), encoding="utf-8")
    config = carregar_config(arquivo)
    assert config["janela"]["largura"] == 1000
    assert config["janela"]["maximizada"] is False
    assert config["extra"] == 1


def test_arquivo_corrompido_usa_padrao(tmp_path):
    arquivo = tmp_path / "config.json"
    arquivo.write_text("{ isto não é json", encoding="utf-8")
    assert carregar_config(arquivo) == PADRAO


def test_fonte_padrao_e_valor_desconhecido(tmp_path):
    from app.servidor.config import TAMANHOS_FONTE, fonte_valida

    arquivo = tmp_path / "config.json"
    assert fonte_valida(carregar_config(arquivo)) == "normal"
    arquivo.write_text(json.dumps({"interface": {"fonte": "gigante"}}), encoding="utf-8")
    assert fonte_valida(carregar_config(arquivo)) == "normal"
    assert TAMANHOS_FONTE["normal"] == 16 and min(TAMANHOS_FONTE.values()) == 14 and max(TAMANHOS_FONTE.values()) == 20


def test_api_da_fonte(tmp_path):
    from fastapi.testclient import TestClient

    from app.servidor.main import criar_app

    dados = tmp_path / "dados"
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe")
    with TestClient(app) as cliente:
        assert cliente.get("/api/config/interface").json()["fonte"] == "normal"
        assert cliente.get("/api/config").json()["interface"]["fonte"] == "normal"
        resposta = cliente.post("/api/config/interface", json={"fonte": "grande"})
        assert resposta.status_code == 200 and resposta.json()["interface"]["fonte"] == "grande"
        invalida = cliente.post("/api/config/interface", json={"fonte": "enorme"})
        assert invalida.status_code == 400 and invalida.json()["erro"] == "Tamanho de letra inválido."
        assert cliente.get("/api/config/interface").json() == {
            "fonte": "grande", "tamanhos": {"pequena": 14, "normal": 16, "grande": 18, "muito_grande": 20}}
    # Gravada no config.json (e não no navegador), sem mexer no resto
    gravado = json.loads((dados / "config.json").read_text(encoding="utf-8"))
    assert gravado["interface"] == {"fonte": "grande"}
    assert gravado["analise"]["profundidade"] == 16
