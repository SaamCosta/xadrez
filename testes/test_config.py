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
