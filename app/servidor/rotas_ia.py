"""Rotas das explicações da IA na revisão (subfase 5.1): /api/partidas/{id}/ia."""

from fastapi import APIRouter
from pydantic import BaseModel

from .explicacoes_ia import ExplicacoesIA


class PedidoExplicacao(BaseModel):
    ply: int  # o lance da partida (1 = primeiro lance)
    refazer: bool = False  # pedir de novo, mesmo que haja uma explicação guardada


class PedidoResumo(BaseModel):
    refazer: bool = False


def criar_rotas_ia(explicacoes: ExplicacoesIA) -> APIRouter:
    rotas = APIRouter(prefix="/api/partidas/{partida_id}/ia")

    @rotas.get("")
    def guardadas(partida_id: int) -> dict:
        """O estado da IA (ligada, quantos provedores têm chave) e as explicações já feitas que ainda valem."""
        return explicacoes.guardadas(partida_id)

    @rotas.post("/explicar")
    def explicar(partida_id: int, pedido: PedidoExplicacao) -> dict:
        return explicacoes.explicar(partida_id, pedido.ply, pedido.refazer)

    @rotas.post("/resumo")
    def resumir(partida_id: int, pedido: PedidoResumo | None = None) -> dict:
        return explicacoes.resumir(partida_id, bool(pedido and pedido.refazer))

    return rotas
