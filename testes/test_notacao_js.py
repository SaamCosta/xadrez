import shutil
import subprocess
from pathlib import Path

import pytest

PASTA_JS = Path(__file__).parent / "js"


@pytest.mark.skipif(shutil.which("node") is None, reason="Node não instalado; teste do front-end ignorado")
@pytest.mark.parametrize("arquivo", ["notacao.test.mjs", "revisao.test.mjs", "puzzles.test.mjs", "licoes.test.mjs",
                                     "aberturas.test.mjs", "finais.test.mjs", "ia.test.mjs",
                                     "chat.test.mjs", "partidas.test.mjs", "progresso.test.mjs",
                                     "config.test.mjs", "boas-vindas.test.mjs", "analise.test.mjs",
                                     "fichas.test.mjs", "perfis.test.mjs", "listas.test.mjs"])
def test_modulos_do_front_end(arquivo):
    resultado = subprocess.run(["node", str(PASTA_JS / arquivo)], capture_output=True, text=True, timeout=60)
    assert resultado.returncode == 0, resultado.stderr
