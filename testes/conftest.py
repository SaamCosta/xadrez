import sys
from pathlib import Path

# Permite "import app..." nos testes
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from app.servidor.caminhos import STOCKFISH  # noqa: E402


@pytest.fixture(scope="session")
def motor():
    """Um processo do Stockfish compartilhado pelos testes (é o que o app faz)."""
    if not STOCKFISH.is_file():
        pytest.skip("Stockfish não instalado (rode o instalar.bat)")
    from app.servidor.motor import Motor

    m = Motor()
    yield m
    m.encerrar()
