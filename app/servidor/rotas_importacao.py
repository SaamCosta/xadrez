"""Rotas da importação de partidas do Lichess e do Chess.com (subfase 5.3).

- `GET  /api/importacao`: as contas gravadas e a situação da importação (progresso de cada site).
- `POST /api/importacao`: começa a importar (`{"sites": ["lichess"]}` escolhe; sem nada, todos os que têm usuário).
- `POST /api/importacao/cancelar`.
- `POST /api/config/importacao`: grava os nomes de usuário (`{"lichess": "nome", "chesscom": ""}`; vazio apaga).
- `POST /api/partidas/{id}/abrir-link`: abre a partida importada no site, no navegador do sistema.
"""

import logging
import webbrowser
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from .config import atualizar_config
from .importacao_partidas import SITES, ImportadorPartidas, normalizar_config, publico_config, validar_usuario
from .partidas import ErroPartida, Partidas

log = logging.getLogger(__name__)

# Só os endereços dos dois sites podem ser abertos pelo "Ver no site"
INICIOS_DE_LINK = ("https://lichess.org/", "https://www.chess.com/")


class PedidoImportar(BaseModel):
    sites: list[str] | None = None


class MudancaContas(BaseModel):
    lichess: str | None = None
    chesscom: str | None = None


def criar_rotas_importacao(importador: ImportadorPartidas, partidas: Partidas, arquivo_config: Path,
                           abrir_no_navegador: Callable[[str], object] = webbrowser.open) -> APIRouter:
    """`abrir_no_navegador`: troca o navegador do sistema por uma função falsa (testes)."""
    rotas = APIRouter(prefix="/api")

    @rotas.get("/importacao")
    def situacao() -> dict:
        return importador.situacao()

    @rotas.post("/importacao")
    def importar(pedido: PedidoImportar | None = None) -> dict:
        sites = pedido.sites if pedido else None
        if sites is not None and any(s not in SITES for s in sites):
            raise ErroPartida("Site desconhecido.")
        return importador.iniciar(sites)

    @rotas.post("/importacao/cancelar")
    def cancelar() -> dict:
        return importador.cancelar()

    @rotas.post("/config/importacao")
    def mudar_contas(pedido: MudancaContas) -> dict:
        mudancas = pedido.model_dump(exclude_none=True)
        try:
            limpas = {site: validar_usuario(nome) for site, nome in mudancas.items()}
        except ValueError as erro:
            raise ErroPartida(str(erro)) from None

        def mudar(config: dict) -> None:
            importacao = normalizar_config(config.get("importacao"))
            for site, usuario in limpas.items():
                if importacao[site]["usuario"].lower() != usuario.lower():
                    # Outra conta: a próxima importação começa do zero (as partidas já importadas ficam)
                    importacao[site] = {"usuario": usuario, "desde": None, "ultima_em": None}
                else:
                    importacao[site]["usuario"] = usuario
            config["importacao"] = importacao
        config = atualizar_config(arquivo_config, mudar)
        log.info("Contas para importar partidas: %s", ", ".join(
            f"{SITES[s]} {'configurado' if c['usuario'] else 'vazio'}" for s, c in config["importacao"].items()))
        return {"contas": publico_config(config["importacao"])}

    @rotas.post("/partidas/{partida_id}/abrir-link")
    def abrir_link(partida_id: int) -> dict:
        linhas = partidas.consultar("SELECT link FROM partidas WHERE id = ? AND modo = 'importada'", (partida_id,))
        if not linhas:
            raise ErroPartida("Partida importada não encontrada.", 404)
        link = linhas[0]["link"]
        if not link or not link.startswith(INICIOS_DE_LINK):
            raise ErroPartida("Esta partida não tem um link para abrir.", 404)
        try:
            abrir_no_navegador(link)
        except Exception:
            log.exception("Não foi possível abrir o navegador")
            raise ErroPartida("Não foi possível abrir o navegador.", 500) from None
        return {"ok": True, "link": link}

    return rotas
