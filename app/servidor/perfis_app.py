"""A casca dos perfis (8.3): o servidor do app inteiro, que abre o app de UM perfil e troca de perfil sem
fechar o processo.

Por que trocar o app inteiro do perfil (e não fazer cada rota procurar o perfil ativo): o app de um perfil
(`main.criar_app(pasta_perfil=...)`) já junta tudo o que é daquele jogador — as conexões com o banco, as
partidas em andamento na memória, as sessões dos treinos, a fila de análise, a importação de partidas, o
processo do Stockfish e a fila dele. Trocar de perfil é **fechar** esse app (o mesmo que fechar a janela:
grava o tempo das partidas, para a análise e a importação, fecha o Stockfish e o banco) e **abrir** o do
outro perfil (o mesmo que abrir o app: backup antes de uma migração, migrações, sessões salvas). Nada de um
perfil fica aberto quando o outro está na tela, e nenhuma rota precisou mudar.

Ficam na casca, para a instalação inteira: o backup diário (leva todos os perfis), a importação do
puzzles.db, a verificação do Stockfish e as rotas `/api/perfis`. A trava `dados/app.lock` continua sendo do
`iniciar.pyw` (uma janela por instalação, com qualquer perfil).

Durante a troca, os pedidos novos esperam e a casca espera os que estão no meio (até `ESPERA_PEDIDOS_S`). As
análises que estavam na fila voltam para ela quando o perfil abre de novo (enquanto o app estiver aberto).
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from . import VERSAO, backup, perfis
from .caminhos import DADOS, STOCKFISH
from .importacao_puzzles import ImportadorPuzzles
from .logs import configurar_logs
from .main import Compartilhados, InfoStockfish, criar_app

log = logging.getLogger(__name__)

ESPERA_PEDIDOS_S = 30


class PedidoNome(BaseModel):
    nome: str = ""


class AppPerfis:
    """Um app ASGI: `/api/perfis` fica aqui; o resto vai para o app do perfil aberto."""

    def __init__(self, dados: Path = DADOS, exe_stockfish: Path = STOCKFISH,
                 agora: Callable[[], datetime] = datetime.now, importador: ImportadorPuzzles | None = None,
                 **opcoes):
        """`opcoes`: os mesmos parâmetros de `criar_app` (os testes trocam a rede, as pastas e o "pensar")."""
        self.dados = Path(dados)
        self.exe_stockfish = exe_stockfish
        self.agora = agora
        self.opcoes = opcoes
        self.compartilhados = Compartilhados(
            backup=backup.ServicoBackup(self.dados, agora=agora),
            importador=importador or ImportadorPuzzles(self.dados),
            info_stockfish=InfoStockfish(exe_stockfish))
        self.atual: FastAPI | None = None
        self.perfil_id: str | None = None
        self.escolhido = False  # alguém já escolheu o perfil nesta abertura do app?
        self.pendentes: dict[str, list[tuple[int, bool]]] = {}
        self._livre: asyncio.Event | None = None
        self._trava_troca: asyncio.Lock | None = None
        self._em_curso = 0
        self.casca = self._criar_casca()

    # ---- ASGI ---------------------------------------------------------------------------------

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] == "lifespan":
            await self._ciclo_de_vida(receive, send)
        elif scope["type"] == "http" and (scope["path"] == "/api/perfis" or scope["path"].startswith("/api/perfis/")):
            await self.casca(scope, receive, send)
        else:
            await self._repassar(scope, receive, send)

    async def _repassar(self, scope, receive, send) -> None:
        if self._livre is None:
            raise RuntimeError("O servidor ainda não abriu (o ciclo de vida não rodou).")
        await self._livre.wait()
        app = self.atual
        self._em_curso += 1
        try:
            await app(scope, receive, send)
        finally:
            self._em_curso -= 1

    async def _ciclo_de_vida(self, receive, send) -> None:
        while True:
            mensagem = await receive()
            if mensagem["type"] == "lifespan.startup":
                try:
                    await self.iniciar()
                except Exception as erro:
                    log.exception("O servidor não conseguiu abrir")
                    await send({"type": "lifespan.startup.failed", "message": str(erro)})
                    return
                await send({"type": "lifespan.startup.complete"})
            elif mensagem["type"] == "lifespan.shutdown":
                try:
                    await self.encerrar()
                finally:
                    await send({"type": "lifespan.shutdown.complete"})
                return

    async def iniciar(self) -> None:
        self._livre = asyncio.Event()
        self._trava_troca = asyncio.Lock()
        configurar_logs(self.dados / "logs")
        log.info("Iniciando o Xadrez %s com perfis", VERSAO)
        # Uma instalação de antes da 8.3 passa a ter perfis aqui (com backup e contagens conferidas)
        await run_in_threadpool(perfis.preparar, self.dados, self.agora)
        perfil_id = perfis.ultimo(self.dados)
        await run_in_threadpool(self._abrir, perfil_id)
        self.perfil_id = perfil_id
        self.escolhido = len(perfis.listar(self.dados)) <= 1
        self.compartilhados.info_stockfish.iniciar()
        # O backup do dia roda numa thread: não atrasa a janela
        self.compartilhados.backup.iniciar()
        self._livre.set()

    async def encerrar(self) -> None:
        if self.atual is not None:
            await run_in_threadpool(self._fechar)
        for funcao in (self.compartilhados.backup.encerrar, self.compartilhados.importador.encerrar):
            try:
                await run_in_threadpool(funcao)
            except Exception:
                log.exception("Erro ao encerrar %s", funcao)
        log.info("Servidor encerrado")

    # ---- Abrir e fechar o app de um perfil ------------------------------------------------------

    def _abrir(self, perfil_id: str) -> None:
        pasta = perfis.pasta_do_perfil(self.dados, perfil_id)
        pasta.mkdir(parents=True, exist_ok=True)
        app = criar_app(self.dados, exe_stockfish=self.exe_stockfish, agora=self.agora, pasta_perfil=pasta,
                        compartilhados=self.compartilhados, **self.opcoes)
        app.state.iniciar()
        app.state.perfil_id = perfil_id
        self.atual = app
        log.info("Perfil aberto: %s", perfil_id)
        for partida_id, refazer in self.pendentes.pop(perfil_id, []):
            try:
                app.state.analisador.agendar(partida_id, refazer=refazer)
            except Exception:
                log.warning("A análise da partida %d não voltou para a fila", partida_id)

    def _fechar(self) -> None:
        app, perfil_id = self.atual, self.perfil_id
        if app is None:
            return
        try:
            pendentes = app.state.analisador.pendentes()
            if pendentes and perfil_id:
                self.pendentes[perfil_id] = pendentes
        except Exception:
            log.exception("Não foi possível guardar as análises da fila")
        app.state.encerrar()
        self.atual = None

    async def trocar(self, perfil_id: str) -> None:
        perfis.obter(self.dados, perfil_id)  # confere que existe
        async with self._trava_troca:
            if perfil_id == self.perfil_id:
                self.escolhido = True
                await run_in_threadpool(perfis.marcar_ultimo, self.dados, perfil_id)
                return
            self._livre.clear()
            try:
                limite = asyncio.get_running_loop().time() + ESPERA_PEDIDOS_S
                while self._em_curso and asyncio.get_running_loop().time() < limite:
                    await asyncio.sleep(0.05)
                if self._em_curso:
                    log.warning("Trocando de perfil com %d pedido(s) ainda em andamento", self._em_curso)
                anterior = self.perfil_id
                await run_in_threadpool(self._fechar)
                try:
                    await run_in_threadpool(self._abrir, perfil_id)
                except Exception:
                    log.exception("O perfil %s não abriu; voltando para o %s", perfil_id, anterior)
                    await run_in_threadpool(self._abrir, anterior)
                    raise perfis.ErroPerfil("Não foi possível abrir esse perfil. Os detalhes foram gravados no log.",
                                            500) from None
                self.perfil_id = perfil_id
                self.escolhido = True
                await run_in_threadpool(perfis.marcar_ultimo, self.dados, perfil_id)
            finally:
                self._livre.set()

    # ---- Rotas /api/perfis -----------------------------------------------------------------------

    def situacao(self, **extras) -> dict:
        lista = perfis.listar(self.dados)
        ativo = next((p for p in lista if p["id"] == self.perfil_id), None)
        return {
            "perfis": [{"id": p["id"], "nome": p["nome"], "ativo": p["id"] == self.perfil_id} for p in lista],
            "ativo": self.perfil_id,
            "nome_ativo": ativo["nome"] if ativo else None,
            "perguntar": len(lista) > 1 and not self.escolhido,
            "maximo": perfis.MAXIMO_PERFIS,
            "tamanho_nome": perfis.TAMANHO_NOME,
            **extras,
        }

    def _criar_casca(self) -> FastAPI:
        casca = FastAPI(title="Xadrez (perfis)", version=VERSAO, docs_url=None, redoc_url=None, openapi_url=None)

        @casca.middleware("http")
        async def sem_cache(request: Request, chamar_proximo):
            resposta = await chamar_proximo(request)
            resposta.headers["Cache-Control"] = "no-cache"
            return resposta

        @casca.exception_handler(perfis.ErroPerfil)
        async def erro_do_perfil(request: Request, erro: perfis.ErroPerfil):
            return JSONResponse(status_code=erro.status, content={"erro": erro.mensagem})

        @casca.exception_handler(Exception)
        async def erro_inesperado(request: Request, erro: Exception):
            log.exception("Erro em %s %s", request.method, request.url.path)
            return JSONResponse(status_code=500,
                                content={"erro": "Algo deu errado no app. Os detalhes foram gravados no log."})

        from fastapi.exceptions import RequestValidationError

        @casca.exception_handler(RequestValidationError)
        async def pedido_invalido(request: Request, erro: RequestValidationError):
            return JSONResponse(status_code=422, content={"erro": "Pedido inválido."})

        @casca.get("/api/perfis")
        async def ver() -> dict:
            return self.situacao()

        @casca.post("/api/perfis")
        async def criar(pedido: PedidoNome) -> dict:
            async with self._trava_troca:
                criado = await run_in_threadpool(perfis.criar, self.dados, pedido.nome, self.agora)
            return self.situacao(criado={"id": criado["id"], "nome": criado["nome"]})

        @casca.post("/api/perfis/{perfil_id}/entrar")
        async def entrar(perfil_id: str) -> dict:
            await self.trocar(perfil_id)
            return self.situacao()

        @casca.post("/api/perfis/{perfil_id}/renomear")
        async def renomear(perfil_id: str, pedido: PedidoNome) -> dict:
            async with self._trava_troca:
                await run_in_threadpool(perfis.renomear, self.dados, perfil_id, pedido.nome)
            return self.situacao()

        @casca.post("/api/perfis/{perfil_id}/apagar")
        async def apagar(perfil_id: str) -> dict:
            async with self._trava_troca:
                perfis.obter(self.dados, perfil_id)
                if perfil_id == self.perfil_id:
                    raise perfis.ErroPerfil("Esse é o perfil aberto agora: entre em outro perfil antes de apagá-lo.",
                                            409)
                if len(perfis.listar(self.dados)) <= 1:
                    raise perfis.ErroPerfil("O app precisa de pelo menos um perfil.", 409)
                # Antes de apagar, um backup com todos os perfis (o restaurar_backup.bat traz o perfil de volta)
                try:
                    feito = await run_in_threadpool(self.compartilhados.backup.agora_manual, "antes-de-apagar")
                except backup.ErroBackup as erro:
                    raise perfis.ErroPerfil(f"O perfil não foi apagado: o backup antes falhou ({erro})", 500) from None
                await run_in_threadpool(perfis.apagar, self.dados, perfil_id, self.perfil_id)
                self.pendentes.pop(perfil_id, None)
            return self.situacao(backup=feito["nome"])

        return casca


def criar_app_perfis(dados: Path = DADOS, **opcoes) -> AppPerfis:
    return AppPerfis(dados, **opcoes)
