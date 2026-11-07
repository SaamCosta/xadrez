from app.servidor.instancia import Trava, gravar_info, ler_info


def test_segunda_trava_falha_ate_a_primeira_soltar(tmp_path):
    arquivo = tmp_path / "app.lock"
    primeira, segunda = Trava(arquivo), Trava(arquivo)
    assert primeira.adquirir()
    assert not segunda.adquirir()
    primeira.liberar()
    assert segunda.adquirir()
    segunda.liberar()


def test_info_da_instancia(tmp_path):
    arquivo = tmp_path / "app.pid"
    gravar_info(arquivo, 12345)
    info = ler_info(arquivo)
    assert info["porta"] == 12345 and info["pid"] > 0
    assert ler_info(tmp_path / "nao_existe") == {}
