"""Rotas da API dos puzzles (/api/puzzles). Na 3.1: o banco, a importação e os temas."""

from pathlib import Path

from fastapi import APIRouter

from . import puzzles
from .importacao_puzzles import TAMANHO_APROXIMADO_MB, TOTAL_ALVO, ImportadorPuzzles
from .temas import GRUPOS, lista_de_temas


def criar_rotas_puzzles(arquivo_banco: Path, importador: ImportadorPuzzles) -> APIRouter:
    rotas = APIRouter(prefix="/api/puzzles")

    def banco() -> dict:
        return {
            **puzzles.resumo(arquivo_banco),
            "importacao": importador.situacao(),
            "download_mb": TAMANHO_APROXIMADO_MB,
            "total_alvo": TOTAL_ALVO,
        }

    @rotas.get("/banco")
    def ver_banco() -> dict:
        """Se o banco existe, a distribuição por rating e por tema, e a situação da importação."""
        return banco()

    @rotas.post("/importar")
    def importar() -> dict:
        importador.iniciar()
        return banco()

    @rotas.post("/importar/cancelar")
    def cancelar() -> dict:
        importador.cancelar()
        return banco()

    @rotas.get("/temas")
    def temas() -> dict:
        """A tabela de tradução dos temas (nome, descrição, grupo e os motivos da 2.3 ligados a cada um)."""
        return {"grupos": GRUPOS, "temas": lista_de_temas()}

    return rotas
