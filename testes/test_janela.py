from types import SimpleNamespace

from app.servidor.janela import TAMANHO_MINIMO, Geometria

TELA = SimpleNamespace(x=0, y=0, width=1366, height=768)
AREA = (0, 0, 1366, 728)  # sem a barra de tarefas


def test_primeira_vez_cabe_na_area_util_e_centraliza(tmp_path):
    g = Geometria(tmp_path / "config.json")
    g.ajustar_a_tela([TELA], AREA)
    assert g.largura <= 1366 and g.altura <= 728
    assert g.y + g.altura <= 728
    assert g.x == (1366 - g.largura) // 2


def test_posicao_fora_da_tela_e_descartada(tmp_path):
    g = Geometria(tmp_path / "config.json")
    g.largura, g.altura, g.x, g.y = 1000, 700, 5000, 5000
    g.ajustar_a_tela([TELA], AREA)
    assert (g.x, g.y) == (183, 14)


def test_tamanho_minimo_e_salvo(tmp_path):
    arquivo = tmp_path / "config.json"
    g = Geometria(arquivo)
    g.largura, g.altura = 100, 100
    g.ajustar_a_tela([TELA], AREA)
    assert (g.largura, g.altura) == TAMANHO_MINIMO
    g.ao_redimensionar(1100, 700)
    g.ao_mover(10, 20)
    g.ao_maximizar()
    g.ao_redimensionar(1366, 728)  # maximizada: não substitui o tamanho normal
    g.salvar()
    salvo = Geometria(arquivo)
    assert (salvo.largura, salvo.altura, salvo.x, salvo.y, salvo.maximizada) == (1100, 700, 10, 20, True)


def test_tela_pequena_com_escala_alta_cabe_inteira(tmp_path):
    """1366×768 com escala de 125% e de 150%: a área útil em pixels lógicos é menor que o mínimo (7.2)."""
    for area in ((0, 0, 1093, 582), (0, 0, 911, 485)):
        g = Geometria(tmp_path / "config.json")
        g.ajustar_a_tela([SimpleNamespace(x=0, y=0, width=area[2], height=area[3] + 30)], area)
        assert g.largura <= area[2] and g.altura <= area[3]
        assert g.minimo[0] <= area[2] and g.minimo[1] <= area[3]
        assert g.y >= 0 and g.y + g.altura <= area[3]
    # Numa tela grande o mínimo continua o de sempre
    g = Geometria(tmp_path / "config.json")
    g.ajustar_a_tela([TELA], AREA)
    assert g.minimo == TAMANHO_MINIMO
