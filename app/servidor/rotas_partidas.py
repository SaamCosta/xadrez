"""Rotas da API para jogar contra o computador (/api/niveis e /api/partidas)."""

import logging
import threading
import time
from pathlib import Path
from typing import Literal

from fastapi import APIRouter
from pydantic import BaseModel

from .adversario import NIVEIS, escolher_lance, responder_empate
from .config import carregar_config, salvar_config
from .motor import Motor
from .partidas import ErroPartida, Partida, Partidas

log = logging.getLogger(__name__)


class PedidoNovaPartida(BaseModel):
    nivel: int
    cor: Literal["brancas", "pretas", "sorteio"]
    modo: Literal["treino", "livre"]
    lembrar: bool = True  # guarda a escolha para a próxima "Nova partida" (a revanche não guarda)


class PedidoLance(BaseModel):
    uci: str


def criar_rotas(motor: Motor, arquivo_config: Path, pensar: bool = True) -> APIRouter:
    """`pensar=False` tira a pausa de "pensamento" do computador (usado nos testes)."""
    rotas = APIRouter(prefix="/api")
    partidas = Partidas()
    trava_config = threading.Lock()

    def lembrar_escolha(pedido: PedidoNovaPartida) -> None:
        with trava_config:
            config = carregar_config(arquivo_config)
            config["nova_partida"] = pedido.model_dump(exclude={"lembrar"})
            salvar_config(arquivo_config, config)

    @rotas.get("/niveis")
    def listar_niveis() -> dict:
        return {
            "niveis": [
                {"numero": n.numero, "nome": n.nome, "elo": n.elo, "descricao": n.descricao}
                for n in NIVEIS.values()
            ],
            "ultima_escolha": carregar_config(arquivo_config)["nova_partida"],
        }

    @rotas.post("/partidas")
    def nova_partida(pedido: PedidoNovaPartida) -> dict:
        partida = partidas.criar(pedido.nivel, pedido.cor, pedido.modo)
        if pedido.lembrar:
            try:
                lembrar_escolha(pedido)
            except OSError:
                log.exception("Não foi possível guardar a escolha da nova partida")
        log.info("Partida %d: nível %d, jogador com as %s, modo %s",
                 partida.id, partida.nivel, partida.estado()["cor_jogador"], partida.modo)
        return partida.estado()

    @rotas.get("/partidas/{partida_id}")
    def ver_partida(partida_id: int) -> dict:
        return partidas.obter(partida_id).estado()

    @rotas.post("/partidas/{partida_id}/lance")
    def lance_do_jogador(partida_id: int, pedido: PedidoLance) -> dict:
        partida = partidas.obter(partida_id)
        with partida.trava:
            partida.jogar_lance_do_jogador(pedido.uci)
            registrar_fim(partida)
            return partida.estado()

    @rotas.post("/partidas/{partida_id}/computador")
    def lance_do_computador(partida_id: int) -> dict:
        partida = partidas.obter(partida_id)
        with partida.trava:
            partida.exigir_em_andamento()
            if partida.board.turn != partida.cor_computador:
                raise ErroPartida("Agora é a sua vez.", 409)
            inicio = time.monotonic()
            escolha = escolher_lance(motor, partida.board, partida.nivel, partida.rng, jogo=partida.id)
            san = partida.board.san(escolha.lance)
            log.debug("Partida %d: computador jogou %s (%s%s)", partida.id, san, escolha.origem,
                      f", cegueira: {escolha.cegueira}" if escolha.cegueira else "")
            restante = escolha.pensar_s - (time.monotonic() - inicio)
            if pensar and restante > 0:
                time.sleep(restante)
            partida.jogar_lance_do_computador(escolha.lance)
            registrar_fim(partida)
            return {**partida.estado(), "lance_computador": {"uci": escolha.lance.uci(), "san": san}}

    @rotas.post("/partidas/{partida_id}/desistir")
    def desistir(partida_id: int) -> dict:
        partida = partidas.obter(partida_id)
        with partida.trava:
            partida.desistir()
            registrar_fim(partida)
            return partida.estado()

    @rotas.post("/partidas/{partida_id}/empate")
    def oferecer_empate(partida_id: int) -> dict:
        partida = partidas.obter(partida_id)
        with partida.trava:
            partida.exigir_em_andamento()
            if not partida.vez_do_jogador:
                raise ErroPartida("Ofereça o empate na sua vez de jogar.", 409)
            aceito, mensagem = responder_empate(motor, partida.board, partida.cor_computador, jogo=partida.id)
            if aceito:
                partida.encerrar("1/2-1/2", "empate combinado")
                registrar_fim(partida)
            return {"aceito": aceito, "mensagem": mensagem, "estado": partida.estado()}

    return rotas


def registrar_fim(partida: Partida) -> None:
    if partida.fim:
        log.info("Partida %d terminou: %s (%s) em %d lances", partida.id, partida.fim["resultado"],
                 partida.fim["motivo"], len(partida.board.move_stack))

