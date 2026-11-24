"""Caminhos do projeto. Tudo fica dentro da pasta do app."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
WEB = RAIZ / "app" / "web"
CONTEUDO = RAIZ / "app" / "conteudo"
STOCKFISH = RAIZ / "engines" / "stockfish" / "stockfish.exe"
DADOS = RAIZ / "dados"


def arquivos_de_dados(dados: Path = DADOS, perfil: Path | None = None) -> dict[str, Path]:
    """Caminhos dos arquivos dentro de uma pasta de dados (permite usar outra pasta nos testes).

    `perfil` (8.3): a pasta do perfil (dados/perfis/<id>), onde ficam o banco e as preferências dele; o resto
    (puzzles, logs, a trava, o navegador da janela e o config.json de fora) é da instalação."""
    perfil = Path(perfil) if perfil is not None else Path(dados)
    return {
        "banco": perfil / "xadrez.db",
        "puzzles": dados / "puzzles.db",
        "config": perfil / "config.json",
        "config_de_fora": dados / "config.json",
        "logs": dados / "logs",
        "trava": dados / "app.lock",
        "instancia": dados / "app.pid",
        "webview": dados / "webview",
        "edge": dados / "edge",
    }
