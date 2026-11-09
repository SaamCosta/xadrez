"""Rotas da API dos puzzles (/api/puzzles). 3.1: o banco, a importação e os temas.
3.2: o painel (rating, hoje, sequência, revisão), a lista por tema e a resolução dos puzzles."""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from . import puzzles
from .importacao_puzzles import TAMANHO_APROXIMADO_MB, TOTAL_ALVO, ImportadorPuzzles
from .temas import GRUPOS, lista_de_temas
from .treino_puzzles import TreinoPuzzles


class PedidoProximo(BaseModel):
    modo: Literal["nivel", "tema", "revisao"]
    tema: str | None = None


class PedidoLance(BaseModel):
    uci: str


def criar_rotas_puzzles(arquivo_banco: Path, importador: ImportadorPuzzles, treino: TreinoPuzzles) -> APIRouter:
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

    @rotas.get("/painel")
    def painel() -> dict:
        """Rating de puzzles, puzzles de hoje, sequência de dias e revisões pendentes."""
        return {"banco": puzzles.banco_valido(arquivo_banco), **treino.progresso.painel()}

    @rotas.get("/por-tema")
    def por_tema() -> dict:
        """Os temas que dá para escolher, com quantos puzzles há e a taxa de acerto do jogador em cada um."""
        return {"grupos": GRUPOS, "temas": treino.por_tema()}

    @rotas.get("/historico")
    def historico() -> dict:
        return {"historico": treino.progresso.historico()}

    @rotas.post("/proximo")
    def proximo(pedido: PedidoProximo) -> dict:
        return treino.proximo(pedido.modo, pedido.tema)

    @rotas.post("/tentativas/{tentativa_id}/lance")
    def lance(tentativa_id: int, pedido: PedidoLance) -> dict:
        return treino.lance(tentativa_id, pedido.uci)

    @rotas.post("/tentativas/{tentativa_id}/dica")
    def dica(tentativa_id: int) -> dict:
        return treino.dica(tentativa_id)

    @rotas.post("/tentativas/{tentativa_id}/solucao")
    def solucao(tentativa_id: int) -> dict:
        return treino.solucao(tentativa_id)

    return rotas
