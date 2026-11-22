"""Rotas da API do painel de progresso (/api/progresso, 5.4)."""

import logging
import time

from fastapi import APIRouter

from .progresso import Progresso

log = logging.getLogger(__name__)


def criar_rotas_progresso(progresso: Progresso) -> APIRouter:
    rotas = APIRouter(prefix="/api/progresso")

    @rotas.get("")
    def painel() -> dict:
        """O painel inteiro: ratings, gráficos, erros mais comuns, estudo, dias e o plano de hoje."""
        inicio = time.perf_counter()
        resposta = progresso.painel()
        log.debug("Painel de progresso montado em %.0f ms", 1000 * (time.perf_counter() - inicio))
        return resposta

    @rotas.get("/plano")
    def plano() -> dict:
        """Só o "O que fazer hoje" e a sequência de dias (para a tela inicial)."""
        return {"plano": progresso.plano(), "dias": progresso.dias_de_estudo()}

    return rotas
