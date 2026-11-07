import pytest

from app.servidor.caminhos import STOCKFISH
from app.servidor.stockfish import identificar


def test_executavel_inexistente(tmp_path):
    assert identificar(tmp_path / "nao_existe.exe") is None


@pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")
def test_stockfish_instalado_responde_uci():
    nome = identificar()
    assert nome and nome.startswith("Stockfish")
