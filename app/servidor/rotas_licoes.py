"""Rotas da API das lições (/api/licoes): a trilha e a condução de cada lição (4.1)."""

from fastapi import APIRouter
from pydantic import BaseModel

from .treino_licoes import TreinoLicoes


class PedidoAbrir(BaseModel):
    recomecar: bool = False


class PedidoLance(BaseModel):
    uci: str


class PedidoQuiz(BaseModel):
    opcao: int


def criar_rotas_licoes(treino: TreinoLicoes) -> APIRouter:
    rotas = APIRouter(prefix="/api/licoes")

    @rotas.get("")
    def trilha() -> dict:
        """Os módulos e as lições, com a situação e as estrelas de cada uma."""
        return treino.trilha()

    @rotas.post("/{licao_id}/abrir")
    def abrir(licao_id: str, pedido: PedidoAbrir | None = None) -> dict:
        """Abre a lição (ou continua a que ficou aberta). Os passos vêm sem as respostas."""
        return treino.abrir(licao_id, recomecar=bool(pedido and pedido.recomecar))

    @rotas.post("/sessoes/{sessao_id}/avancar")
    def avancar(sessao_id: int) -> dict:
        return treino.avancar(sessao_id)

    @rotas.post("/sessoes/{sessao_id}/lance")
    def lance(sessao_id: int, pedido: PedidoLance) -> dict:
        return treino.lance(sessao_id, pedido.uci)

    @rotas.post("/sessoes/{sessao_id}/quiz")
    def quiz(sessao_id: int, pedido: PedidoQuiz) -> dict:
        return treino.quiz(sessao_id, pedido.opcao)

    @rotas.post("/sessoes/{sessao_id}/dica")
    def dica(sessao_id: int) -> dict:
        return treino.dica(sessao_id)

    @rotas.post("/sessoes/{sessao_id}/reiniciar")
    def reiniciar(sessao_id: int) -> dict:
        return treino.reiniciar(sessao_id)

    @rotas.post("/sessoes/{sessao_id}/pular")
    def pular(sessao_id: int) -> dict:
        return treino.pular(sessao_id)

    return rotas
