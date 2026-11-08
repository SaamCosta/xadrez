"""Rotas da API da análise de partidas (/api/partidas/{id}/analise)."""

from fastapi import APIRouter
from pydantic import BaseModel

from .analise import Analisador


class PedidoAnalise(BaseModel):
    refazer: bool = False  # analisar de novo, mesmo que já exista uma análise gravada


class PedidoTentativa(BaseModel):
    ply: int  # o lance da partida que o jogador está tentando melhorar (1 = primeiro lance)
    uci: str  # o lance que ele tentou


def criar_rotas_analise(analisador: Analisador) -> APIRouter:
    rotas = APIRouter(prefix="/api/partidas/{partida_id}/analise")

    @rotas.get("")
    def ver_analise(partida_id: int) -> dict:
        """Situação (na fila, analisando, com o progresso…) e, se houver, a análise gravada."""
        return analisador.situacao(partida_id)

    @rotas.post("")
    def analisar(partida_id: int, pedido: PedidoAnalise | None = None) -> dict:
        analisador.agendar(partida_id, refazer=bool(pedido and pedido.refazer))
        return analisador.situacao(partida_id)

    @rotas.post("/cancelar")
    def cancelar(partida_id: int) -> dict:
        analisador.cancelar(partida_id)
        return analisador.situacao(partida_id)

    @rotas.post("/tentativa")
    def tentar(partida_id: int, pedido: PedidoTentativa) -> dict:
        """"Tentar de novo" na revisão: o lance tentado seria bom? (conferido com o Stockfish)."""
        return analisador.tentar(partida_id, pedido.ply, pedido.uci)

    return rotas
