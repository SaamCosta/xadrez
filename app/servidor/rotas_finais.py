"""Rotas da API do treino de finais (/api/finais), 4.4."""

from fastapi import APIRouter
from pydantic import BaseModel

from .treino_finais import TreinoFinais


class PedidoAbrir(BaseModel):
    mesma_de: int | None = None    # "Tentar de novo": a mesma posição desta sessão
    anterior: int | None = None    # "Outra posição": a sessão que estava aberta


class PedidoLance(BaseModel):
    uci: str


def criar_rotas_finais(treino: TreinoFinais) -> APIRouter:
    rotas = APIRouter(prefix="/api/finais")

    @rotas.get("")
    def lista() -> dict:
        """Os grupos de finais com o progresso de cada um."""
        return treino.lista()

    @rotas.post("/{final_id}/abrir")
    def abrir(final_id: str, pedido: PedidoAbrir | None = None) -> dict:
        """Começa uma tentativa numa posição sorteada (ou na mesma de antes)."""
        pedido = pedido or PedidoAbrir()
        return treino.abrir(final_id, mesma_de=pedido.mesma_de, anterior=pedido.anterior)

    @rotas.post("/sessoes/{sessao_id}/lance")
    def lance(sessao_id: int, pedido: PedidoLance) -> dict:
        return treino.lance(sessao_id, pedido.uci)

    @rotas.post("/sessoes/{sessao_id}/dica")
    def dica(sessao_id: int) -> dict:
        return treino.dica(sessao_id)

    return rotas
