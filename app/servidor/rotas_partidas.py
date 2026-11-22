"""Rotas da API para jogar contra o computador (/api/niveis e /api/partidas)."""

import logging
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Literal

import chess
from fastapi import APIRouter
from pydantic import BaseModel

from . import ajudas as aj
from .adversario import NIVEIS, escolher_lance, responder_empate
from .config import carregar_config, salvar_config
from .motor import Motor, MotorIndisponivel
from .notacao import san_para_pt
from .partidas import ErroPartida, Partida, Partidas
from .relogio import PREDEFINICOES, sem_contar, tempo_do_computador

log = logging.getLogger(__name__)

# Com relógio, lances de livro e lances únicos saem mais rápido que os pensados
RAPIDEZ_COM_RELOGIO = {"livro": 0.35, "unico": 0.25}


class PedidoNovaPartida(BaseModel):
    nivel: int
    cor: Literal["brancas", "pretas", "sorteio"]
    modo: Literal["treino", "livre"]
    relogio: str | None = None  # "3+2", "10+0"… ou None (sem relógio)
    lembrar: bool = True  # guarda a escolha para a próxima "Nova partida" (a revanche não guarda)
    fen: str | None = None  # começar de uma posição ("Jogar daqui", na revisão); None = posição inicial


class PedidoLance(BaseModel):
    uci: str


class PedidoAjustes(BaseModel):
    aviso: str
    penduradas: str
    ameaca: str
    dicas: int
    desfazer: int


def criar_rotas(motor: Motor, arquivo_config: Path, partidas: Partidas, pensar: bool = True,
                ao_terminar: Callable[[int], None] | None = None) -> APIRouter:
    """`pensar=False` tira a pausa de "pensamento" do computador (usado nos testes).
    `ao_terminar(id)` é chamado uma vez quando uma partida termina (a análise automática)."""
    rotas = APIRouter(prefix="/api")
    trava_config = threading.Lock()
    fins_registrados: set[int] = set()

    def lembrar_escolha(pedido: PedidoNovaPartida) -> None:
        with trava_config:
            config = carregar_config(arquivo_config)
            config["nova_partida"] = pedido.model_dump(exclude={"lembrar", "fen"})
            salvar_config(arquivo_config, config)

    @contextmanager
    def usar(partida_id: int) -> Iterator[Partida]:
        """A partida, travada para este pedido. Antes de tudo, confere se o tempo de alguém acabou."""
        partida = partidas.obter(partida_id)
        with partida.trava:
            if partida.conferir_tempo():
                salvar(partida)
            yield partida

    def salvar(partida: Partida) -> None:
        partidas.salvar(partida)
        if partida.fim and partida.id not in fins_registrados:
            fins_registrados.add(partida.id)
            log.info("Partida %d terminou: %s (%s) em %d lances", partida.id, partida.fim["resultado"],
                     partida.fim["motivo"], len(partida.board.move_stack))
            if ao_terminar and partida.board.move_stack:
                try:
                    ao_terminar(partida.id)
                except Exception:
                    log.exception("Não foi possível pôr a partida %d na fila de análise", partida.id)

    def estado(partida: Partida) -> dict:
        """O estado da partida com as ajudas automáticas (as que o nível mostra sem pedir)."""
        resposta = partida.estado()
        resposta["ajudas"]["automaticas"] = ajudas_automaticas(partida)
        return resposta

    def ajudas_automaticas(partida: Partida) -> dict:
        if partida.modo != "treino" or not partida.vez_do_jogador:
            return {}
        automaticas = {}
        cor = partida.cor_jogador
        if partida.ajudas["penduradas"] == "sempre":
            automaticas["penduradas"] = aj.pecas_em_perigo(partida.board, cor)
        pilha = partida.board.move_stack
        if partida.ajudas["ameaca"] == "sempre" and pilha:
            try:
                with sem_contar(partida.relogio):  # o tempo dessa conta não é do jogador
                    automaticas["ameaca"] = aj.ameaca(motor, partida.board, partida.id, partida.cache)
            except MotorIndisponivel:
                log.warning("Partida %d: sem o motor para calcular a ameaça", partida.id)
        return automaticas

    # ---- Nova partida e listas --------------------------------------------------------------

    @rotas.get("/niveis")
    def listar_niveis() -> dict:
        return {
            "niveis": [
                {"numero": n.numero, "nome": n.nome, "elo": n.elo, "descricao": n.descricao,
                 "ajudas": aj.padrao(n.numero, "treino")}
                for n in NIVEIS.values()
            ],
            "relogios": list(PREDEFINICOES),
            "ultima_escolha": carregar_config(arquivo_config)["nova_partida"],
        }

    @rotas.post("/partidas")
    def nova_partida(pedido: PedidoNovaPartida) -> dict:
        partida = partidas.criar(pedido.nivel, pedido.cor, pedido.modo, pedido.relogio, fen=pedido.fen)
        if pedido.lembrar:
            try:
                lembrar_escolha(pedido)
            except OSError:
                log.exception("Não foi possível guardar a escolha da nova partida")
        log.info("Partida %d: nível %d, jogador com as %s, modo %s, relógio %s%s", partida.id, partida.nivel,
                 partida.estado()["cor_jogador"], partida.modo, pedido.relogio or "nenhum",
                 f", a partir de {pedido.fen}" if pedido.fen else "")
        return estado(partida)

    @rotas.get("/partidas")
    def listar_partidas(resultado: str = "", nivel: int | None = None, modo: str = "", origem: str = "") -> dict:
        return {"partidas": partidas.listar(resultado, nivel, modo, origem=origem)}

    @rotas.get("/partidas/em-andamento")
    def partida_em_andamento() -> dict:
        return {"partida": partidas.em_andamento()}

    # ---- Jogo -----------------------------------------------------------------------------

    @rotas.get("/partidas/{partida_id}")
    def ver_partida(partida_id: int) -> dict:
        with usar(partida_id) as partida:
            return estado(partida)

    @rotas.get("/partidas/{partida_id}/pgn")
    def ver_pgn(partida_id: int) -> dict:
        with usar(partida_id) as partida:
            return {"pgn": partida.pgn()}

    @rotas.post("/partidas/{partida_id}/lance")
    def lance_do_jogador(partida_id: int, pedido: PedidoLance) -> dict:
        with usar(partida_id) as partida:
            partida.jogar_lance_do_jogador(pedido.uci)
            salvar(partida)
            return estado(partida)

    @rotas.post("/partidas/{partida_id}/computador")
    def lance_do_computador(partida_id: int) -> dict:
        with usar(partida_id) as partida:
            partida.exigir_em_andamento()
            if partida.board.turn != partida.cor_computador:
                raise ErroPartida("Agora é a sua vez.", 409)
            inicio = time.monotonic()
            relogio = partida.relogio
            correndo = relogio is not None and relogio.correndo == partida.cor_computador
            restante_s = relogio.restante(partida.cor_computador) / 1000 if correndo else 0
            tempo_max = tempo_do_computador(restante_s, relogio.incremento_s, 1.0) if correndo else None
            escolha = escolher_lance(motor, partida.board, partida.nivel, partida.rng, jogo=partida.id,
                                     tempo_max_s=tempo_max)
            san = partida.board.san(escolha.lance)
            log.debug("Partida %d: computador jogou %s (%s%s)", partida.id, san, escolha.origem,
                      f", cegueira: {escolha.cegueira}" if escolha.cegueira else "")
            if correndo:
                # Com relógio, o computador gasta uma parte proporcional do tempo que tem
                fator = partida.rng.uniform(0.5, 1.6) * RAPIDEZ_COM_RELOGIO.get(escolha.origem, 1.0)
                alvo = tempo_do_computador(restante_s, relogio.incremento_s, fator)
            else:
                alvo = escolha.pensar_s
            pausa = alvo - (time.monotonic() - inicio)
            if pensar and pausa > 0:
                time.sleep(pausa)
            jogou = partida.jogar_lance_do_computador(escolha.lance)
            salvar(partida)
            resposta = estado(partida)
            if jogou:
                resposta["lance_computador"] = {"uci": escolha.lance.uci(), "san": san}
            return resposta

    @rotas.post("/partidas/{partida_id}/desistir")
    def desistir(partida_id: int) -> dict:
        with usar(partida_id) as partida:
            partida.desistir()
            salvar(partida)
            return estado(partida)

    @rotas.post("/partidas/{partida_id}/empate")
    def oferecer_empate(partida_id: int) -> dict:
        with usar(partida_id) as partida:
            partida.exigir_em_andamento()
            if not partida.vez_do_jogador:
                raise ErroPartida("Ofereça o empate na sua vez de jogar.", 409)
            aceito, mensagem = responder_empate(motor, partida.board, partida.cor_computador, jogo=partida.id)
            if aceito:
                partida.encerrar("1/2-1/2", "empate combinado")
                salvar(partida)
            return {"aceito": aceito, "mensagem": mensagem, "estado": estado(partida)}

    # ---- Ajudas (modo Treino) --------------------------------------------------------------

    @rotas.post("/partidas/{partida_id}/conferir-lance")
    def conferir_lance(partida_id: int, pedido: PedidoLance) -> dict:
        """Antes de jogar: o lance entrega peça? (aviso com opção de confirmar ou voltar)."""
        with usar(partida_id) as partida:
            modo_aviso = partida.ajudas["aviso"]
            if partida.modo != "treino" or modo_aviso == "nao" or not partida.vez_do_jogador:
                return {"aviso": None}
            try:
                lance = chess.Move.from_uci(pedido.uci)
            except ValueError:
                raise ErroPartida("Lance em formato inválido.") from None
            with sem_contar(partida.relogio):
                aviso = aj.aviso_do_lance(motor, partida.board, lance, modo_aviso, partida.id, partida.cache)
            if aviso:
                partida.registrar_uso("avisos")
                salvar(partida)
            return {"aviso": aviso}

    @rotas.post("/partidas/{partida_id}/ajuda/{tipo}")
    def pedir_ajuda(partida_id: int, tipo: Literal["dica", "penduradas", "ameaca"]) -> dict:
        with usar(partida_id) as partida:
            chave = "dicas" if tipo == "dica" else tipo
            partida.exigir_ajuda(chave)
            board = partida.board
            # Pedir de novo na mesma posição não gasta outra ajuda
            ja_pedida = (chave, board.fen()) in partida.cache
            with sem_contar(partida.relogio):
                if tipo == "dica":
                    ajuda = aj.dica(motor, board, partida.id, partida.cache)
                    ajuda["san_pt"] = san_para_pt(ajuda["san"])
                elif tipo == "penduradas":
                    casas = aj.pecas_em_perigo(board, partida.cor_jogador)
                    ajuda = {"casas": casas,
                             "texto": "Nenhuma peça sua está em perigo agora." if not casas else
                             "Marcadas em vermelho: suas peças atacadas e sem defesa suficiente."}
                else:
                    ajuda = aj.ameaca(motor, board, partida.id, partida.cache)
            if not ja_pedida:
                partida.cache[(chave, board.fen())] = True
                partida.registrar_uso(chave)
                salvar(partida)
            return {"ajuda": ajuda, "estado": estado(partida)}

    @rotas.post("/partidas/{partida_id}/desfazer")
    def desfazer(partida_id: int) -> dict:
        with usar(partida_id) as partida:
            partida.desfazer()
            salvar(partida)
            log.info("Partida %d: lance desfeito", partida.id)
            return estado(partida)

    @rotas.post("/partidas/{partida_id}/ajudas")
    def ajustar_ajudas(partida_id: int, pedido: PedidoAjustes) -> dict:
        with usar(partida_id) as partida:
            partida.ajustar_ajudas(pedido.model_dump())
            salvar(partida)
            return estado(partida)

    return rotas

