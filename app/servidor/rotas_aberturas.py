"""Rotas da API do treino de aberturas (/api/aberturas): o repertório, Aprender, Praticar e a revisão (4.3)."""

from fastapi import APIRouter
from pydantic import BaseModel

from .treino_aberturas import TreinoAberturas


class PedidoPraticar(BaseModel):
    linha: int | None = None
    nova: bool = False      # sortear outra linha mesmo com uma em andamento


class PedidoRevisar(BaseModel):
    abertura: str | None = None


class PedidoLance(BaseModel):
    uci: str


def criar_rotas_aberturas(treino: TreinoAberturas) -> APIRouter:
    rotas = APIRouter(prefix="/api/aberturas")

    @rotas.get("")
    def lista() -> dict:
        """As aberturas do repertório, com o progresso de cada uma e a revisão do dia."""
        return treino.lista()

    @rotas.post("/revisao")
    def revisar(pedido: PedidoRevisar | None = None) -> dict:
        """Começa a revisão das posições cuja data chegou (de todas as aberturas ou de uma)."""
        return treino.revisar(pedido.abertura if pedido else None)

    @rotas.post("/sessoes/{sessao_id}/lance")
    def lance(sessao_id: int, pedido: PedidoLance) -> dict:
        return treino.lance(sessao_id, pedido.uci)

    @rotas.post("/sessoes/{sessao_id}/revelar")
    def revelar(sessao_id: int) -> dict:
        return treino.revelar(sessao_id)

    @rotas.post("/sessoes/{sessao_id}/avancar")
    def avancar(sessao_id: int) -> dict:
        return treino.avancar(sessao_id)

    @rotas.get("/{abertura_id}")
    def detalhe(abertura_id: str) -> dict:
        """A abertura inteira (plano, linhas e explicações), para o modo Aprender."""
        return treino.detalhe(abertura_id)

    @rotas.post("/{abertura_id}/linhas/{indice}/vista")
    def vista(abertura_id: str, indice: int) -> dict:
        return treino.marcar_vista(abertura_id, indice)

    @rotas.post("/{abertura_id}/praticar")
    def praticar(abertura_id: str, pedido: PedidoPraticar | None = None) -> dict:
        """Começa um treino (ou continua o que estava em andamento): o servidor sorteia a linha e só manda os
        lances já jogados."""
        return treino.praticar(abertura_id, pedido.linha if pedido else None, nova=bool(pedido and pedido.nova))

    return rotas
