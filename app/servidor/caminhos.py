"""Caminhos do projeto. Tudo fica dentro da pasta do app."""

from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent.parent
WEB = RAIZ / "app" / "web"
CONTEUDO = RAIZ / "app" / "conteudo"
STOCKFISH = RAIZ / "engines" / "stockfish" / "stockfish.exe"
DADOS = RAIZ / "dados"


def arquivos_de_dados(dados: Path = DADOS) -> dict[str, Path]:
    """Caminhos dos arquivos dentro de uma pasta de dados (permite usar outra pasta nos testes)."""
    return {
        "banco": dados / "xadrez.db",
        "puzzles": dados / "puzzles.db",
        "config": dados / "config.json",
        "logs": dados / "logs",
        "trava": dados / "app.lock",
        "instancia": dados / "app.pid",
        "webview": dados / "webview",
        "edge": dados / "edge",
    }
