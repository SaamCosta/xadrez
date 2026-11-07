import shutil
import subprocess
from pathlib import Path

import pytest

TESTE_JS = Path(__file__).parent / "js" / "notacao.test.mjs"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node não instalado; teste do front-end ignorado")
def test_notacao_do_front_end():
    resultado = subprocess.run(["node", str(TESTE_JS)], capture_output=True, text=True, timeout=60)
    assert resultado.returncode == 0, resultado.stderr
