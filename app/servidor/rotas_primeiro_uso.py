"""Rotas das boas-vindas e das Novidades (subfase 7.3). Ver primeiro_uso.py."""

from fastapi import APIRouter
from pydantic import BaseModel

from .config import TAMANHOS_FONTE
from .partidas import ErroPartida
from .primeiro_uso import EXPERIENCIA, REGRAS, ErroBoasVindas, PrimeiroUso


class RespostasBoasVindas(BaseModel):
    regras: str
    experiencia: str
    fonte: str | None = None


def criar_rotas_primeiro_uso(primeiro_uso: PrimeiroUso) -> APIRouter:
    rotas = APIRouter(prefix="/api")

    @rotas.post("/inicio")
    def ao_abrir() -> dict:
        # Uma vez por abertura do app (a tela inicial): as boas-vindas e as novidades da versão nova
        return primeiro_uso.ao_abrir()

    @rotas.get("/novidades")
    def novidades() -> dict:
        return primeiro_uso.todas_as_novidades()

    @rotas.post("/novidades/vista")
    def novidades_vistas() -> dict:
        primeiro_uso.marcar_vista()
        return {"ok": True}

    @rotas.get("/boas-vindas")
    def ver() -> dict:
        return {"respostas": primeiro_uso.respostas(), "usuario_novo": primeiro_uso.usuario_novo(),
                "regras": list(REGRAS), "experiencia": list(EXPERIENCIA), "tamanhos": TAMANHOS_FONTE}

    @rotas.post("/boas-vindas")
    def responder(pedido: RespostasBoasVindas) -> dict:
        try:
            return primeiro_uso.responder(pedido.regras, pedido.experiencia, pedido.fonte)
        except ErroBoasVindas as erro:
            raise ErroPartida(str(erro)) from None

    @rotas.post("/boas-vindas/pular")
    def pular() -> dict:
        primeiro_uso.pular()
        return {"ok": True}

    return rotas
