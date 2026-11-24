"""Servidor local (FastAPI): serve a interface em app/web/ e a API em /api/."""

import logging
import mimetypes
import threading
from collections.abc import Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException

from . import VERSAO, aberturas, backup, finais, licoes, stockfish
from .analise import Analisador
from .banco import preparar_banco
from .caminhos import DADOS, STOCKFISH, WEB, arquivos_de_dados
from .chat_professor import ChatProfessor
from .config import carregar_config
from .explicacoes_ia import ExplicacoesIA
from .ia import ClienteIA
from .importacao_partidas import ANALISAR_AO_IMPORTAR, ImportadorPartidas
from .importacao_puzzles import ImportadorPuzzles
from .licoes_professor import LicoesImportadas, ListasProfessor
from .logs import configurar_logs
from .motor import Motor, MotorIndisponivel
from .partidas import ErroPartida, Partidas
from .primeiro_uso import ARQUIVO_NOVIDADES, PrimeiroUso
from .progresso import Progresso
from .progresso_aberturas import ProgressoAberturas
from .progresso_finais import ProgressoFinais
from .progresso_licoes import ProgressoLicoes
from .progresso_puzzles import ProgressoPuzzles
from .rotas_aberturas import criar_rotas_aberturas
from .rotas_analise import criar_rotas_analise
from .rotas_backup import abrir_no_explorador, criar_rotas_backup
from .rotas_chat import criar_rotas_chat
from .rotas_config import criar_rotas_config
from .rotas_fichas import criar_rotas_fichas
from .rotas_finais import criar_rotas_finais
from .rotas_ia import criar_rotas_ia
from .rotas_importacao import criar_rotas_importacao
from .rotas_licoes import criar_rotas_licoes
from .rotas_licoes_professor import criar_rotas_licoes_professor
from .rotas_partidas import criar_rotas
from .rotas_primeiro_uso import criar_rotas_primeiro_uso
from .rotas_professor import criar_rotas_professor
from .rotas_progresso import criar_rotas_progresso
from .rotas_puzzles import criar_rotas_puzzles
from .rotas_sobre import criar_rotas_sobre
from .sessoes_salvas import SessoesSalvas
from .treino_aberturas import TreinoAberturas
from .treino_finais import TreinoFinais
from .treino_licoes import TreinoLicoes
from .treino_puzzles import TreinoPuzzles

log = logging.getLogger(__name__)

# No Windows o registro às vezes diz que .js é "text/plain", e aí o navegador recusa os módulos ES
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")
mimetypes.add_type("text/css", ".css")


class InfoStockfish:
    """Descobre uma vez, em segundo plano, se o Stockfish existe e responde."""

    def __init__(self, exe: Path):
        self.exe = exe
        self.nome: str | None = None
        self._pronto = threading.Event()

    def iniciar(self) -> None:
        threading.Thread(target=self._verificar, name="verificar-stockfish", daemon=True).start()

    def _verificar(self) -> None:
        try:
            self.nome = stockfish.identificar(self.exe)
            if self.nome:
                log.info("Motor encontrado: %s", self.nome)
            else:
                log.warning("Stockfish não encontrado ou sem resposta em %s", self.exe)
        finally:
            self._pronto.set()

    def resumo(self, espera: float = 10) -> dict:
        self._pronto.wait(espera)
        return {
            "encontrado": self.nome is not None,
            "nome": self.nome,
            "verificado": self._pronto.is_set(),
        }


@dataclass
class Compartilhados:
    """O que é da instalação e não de um perfil (8.3): o backup diário (leva todos os perfis), a importação do
    puzzles.db (um para todos) e a verificação do Stockfish."""
    backup: backup.ServicoBackup
    importador: ImportadorPuzzles
    info_stockfish: InfoStockfish


def criar_app(dados: Path = DADOS, exe_stockfish: Path = STOCKFISH, pensar: bool = True,
              importador: ImportadorPuzzles | None = None,
              agora: Callable[[], datetime] = datetime.now, pasta_licoes: Path = licoes.PASTA,
              pasta_aberturas: Path = aberturas.PASTA, pasta_finais: Path = finais.PASTA,
              transporte_ia: httpx.BaseTransport | None = None,
              transporte_importacao: httpx.BaseTransport | None = None,
              abrir_no_navegador: Callable[[str], object] | None = None,
              abrir_pasta: Callable[[Path], object] | None = None,
              pasta_relatorio: Path | None = None, arquivo_novidades: Path = ARQUIVO_NOVIDADES,
              pasta_pgn: Path | None = None, tela_cheia: Callable[[bool], bool | None] | None = None,
              pasta_fichas: Path | None = None, edge_pdf: Callable[[], str | None] | None = None,
              pasta_perfil: Path | None = None, compartilhados: Compartilhados | None = None,
              pasta_licoes_professor: Path | None = None) -> FastAPI:
    """`pensar=False` tira a pausa de "pensamento" do computador (usado nos testes).
    `importador`: a importação de puzzles (os testes passam uma com um download falso).
    `agora`: a data e hora do progresso dos puzzles (os testes adiantam a data).
    `pasta_licoes`: onde estão as lições (os testes usam um conteúdo pequeno).
    `pasta_aberturas`: onde está o repertório de aberturas (idem).
    `pasta_finais`: onde estão os finais (idem).
    `transporte_ia`: troca a rede dos provedores de IA por uma falsa (os testes não usam a internet).
    `transporte_importacao`: o mesmo para o Lichess e o Chess.com (importar partidas).
    `abrir_no_navegador`: troca o "Ver no site" (navegador do sistema) por uma função falsa.
    `abrir_pasta`: troca o "Abrir a pasta dos backups" (Explorador do Windows) por uma função falsa
    (vale também para o "Mostrar o arquivo" do relatório de problema).
    `pasta_relatorio`: onde gravar o relatório de problema (padrão: a área de trabalho; os testes usam outra).
    `arquivo_novidades`: o NOVIDADES.md da janela "Novidades da versão X" (os testes usam outro).
    `pasta_pgn`: onde salvar os .pgn exportados (padrão: a área de trabalho; os testes usam outra).
    `tela_cheia`: a tela cheia da janela do modo apresentação (os testes passam uma função falsa).
    `pasta_fichas`: onde gravar os PDFs das fichas de exercícios (padrão: a área de trabalho; os testes usam outra).
    `edge_pdf`: onde está o Edge que cria os PDFs das fichas (os testes podem dizer que não há).
    `pasta_perfil` (8.3): a pasta do perfil (dados/perfis/<id>), com o banco e as preferências dele; sem ela, o
    banco e o config.json ficam direto em `dados` (como antes da 8.3 e nos testes).
    `compartilhados` (8.3): o que é da instalação e não do perfil (o backup diário, a importação de puzzles e
    a verificação do Stockfish); quem os criou (`perfis_app.AppPerfis`) é quem os abre e fecha.
    `pasta_licoes_professor` (8.4): onde salvar os .xadrez-licao (padrão: a área de trabalho; os testes usam outra)."""
    arquivos = arquivos_de_dados(dados, perfil=pasta_perfil)
    info_stockfish = compartilhados.info_stockfish if compartilhados else InfoStockfish(exe_stockfish)
    if compartilhados:
        importador = compartilhados.importador
    # O processo do Stockfish só abre quando for preciso (na primeira partida)
    motor = Motor(exe_stockfish)
    partidas = Partidas(arquivos["banco"])

    def config_analise() -> dict:
        return carregar_config(arquivos["config"])["analise"]

    analisador = Analisador(motor, partidas, config_analise)
    cliente_ia = ClienteIA(lambda: carregar_config(arquivos["config"])["ia"], transporte=transporte_ia)
    explicacoes_ia = ExplicacoesIA(partidas, cliente_ia)
    importador = importador or ImportadorPuzzles(dados)
    progresso_puzzles = ProgressoPuzzles(arquivos["banco"], agora=agora)
    treino = TreinoPuzzles(arquivos["puzzles"], progresso_puzzles, motor)
    # As sessões dos treinos em andamento, gravadas no banco para continuar depois de fechar o app (7.1)
    sessoes = SessoesSalvas(arquivos["banco"], agora=agora)
    progresso_licoes = ProgressoLicoes(arquivos["banco"], agora=agora)
    # As lições dos professores (8.4): as importadas pelo aluno e as listas que o professor monta (banco do perfil)
    licoes_importadas = LicoesImportadas(arquivos["banco"], agora=agora)
    listas_professor = ListasProfessor(arquivos["banco"], motor, agora=agora)
    treino_licoes = TreinoLicoes(progresso_licoes, motor, pasta_licoes, arquivo_puzzles=arquivos["puzzles"],
                                 puzzles_vistos=progresso_puzzles.vistos, sessoes=sessoes,
                                 importadas=licoes_importadas)
    progresso_aberturas = ProgressoAberturas(arquivos["banco"], agora=agora)
    treino_aberturas = TreinoAberturas(progresso_aberturas, pasta_aberturas, sessoes=sessoes)
    progresso_finais = ProgressoFinais(arquivos["banco"], agora=agora)
    treino_finais = TreinoFinais(progresso_finais, motor, pasta_finais, titulos_licoes=lambda: {
        licao_id: licao["titulo"] for licao_id, licao in treino_licoes.conteudo.licoes.items()}, sessoes=sessoes)
    # Boas-vindas e Novidades (7.3): quem ainda não tem nada no banco é um usuário novo
    primeiro_uso = PrimeiroUso(arquivos["config"], lambda sql: partidas.consultar(sql)[0][0],
                               arquivo_novidades=arquivo_novidades, agora=agora)
    progresso = Progresso(partidas, progresso_puzzles, treino_licoes, treino_aberturas, treino_finais,
                          arquivos["puzzles"], agora=agora, nivel_inicial=primeiro_uso.nivel_inicial)
    chat = ChatProfessor(partidas, cliente_ia, motor, treinos={
        "puzzle": treino, "licao": treino_licoes, "abertura": treino_aberturas, "final": treino_finais})

    def analisar_ao_terminar(partida_id: int) -> None:
        if config_analise().get("automatica", True):
            analisador.agendar(partida_id)

    def analisar_importadas(ids: list[int]) -> None:
        """Partidas importadas podem ser centenas: com a análise automática ligada, só as mais recentes."""
        if not config_analise().get("automatica", True):
            return
        recentes = partidas.consultar(
            f"SELECT id FROM partidas WHERE id IN ({', '.join('?' * len(ids))}) ORDER BY iniciada_em DESC LIMIT ?",
            (*ids, ANALISAR_AO_IMPORTAR))
        for linha in recentes:
            analisador.agendar(linha["id"])

    servico_backup = compartilhados.backup if compartilhados else backup.ServicoBackup(dados, agora=agora)

    importador_partidas = ImportadorPartidas(partidas, arquivos["config"], transporte=transporte_importacao,
                                             ao_importar=analisar_importadas)

    # Funções chamadas ao encerrar o servidor, nesta ordem: gravar o tempo das partidas
    # em andamento, parar a análise e a importação de puzzles, fechar o processo do Stockfish e o banco.
    # Com perfis (8.3), o backup diário e a importação de puzzles são da instalação: quem fecha é a casca.
    ao_encerrar: list[Callable[[], None]] = ([] if compartilhados else [servico_backup.encerrar]) + [
        partidas.salvar_abertas, importador_partidas.encerrar, analisador.encerrar] + (
        [] if compartilhados else [importador.encerrar]) + [
        motor.encerrar, partidas.fechar, progresso_puzzles.fechar, progresso_licoes.fechar,
        progresso_aberturas.fechar, progresso_finais.fechar, sessoes.fechar, licoes_importadas.fechar,
        listas_professor.fechar]

    def iniciar() -> None:
        configurar_logs(arquivos["logs"])
        log.info("Iniciando o servidor do Xadrez %s", VERSAO)
        # Antes de uma migração nova, uma cópia do banco como estava (é pequeno: poucos ms)
        backup.antes_de_atualizar(dados, agora, banco=arquivos["banco"])
        app.state.versao_esquema = preparar_banco(arquivos["banco"])
        if not compartilhados:
            info_stockfish.iniciar()
            # O backup do dia roda numa thread: não atrasa a janela
            servico_backup.iniciar()

    def encerrar() -> None:
        log.info("Encerrando o servidor" if not compartilhados else "Fechando o perfil")
        for funcao in ao_encerrar:
            try:
                funcao()
            except Exception:
                log.exception("Erro ao encerrar %s", funcao)

    @asynccontextmanager
    async def ciclo_de_vida(app: FastAPI):
        iniciar()
        yield
        encerrar()

    app = FastAPI(title="Xadrez", version=VERSAO, lifespan=ciclo_de_vida, docs_url=None, redoc_url=None)
    app.state.iniciar = iniciar
    app.state.encerrar = encerrar
    app.state.arquivos = arquivos
    app.state.ao_encerrar = ao_encerrar
    app.state.motor = motor
    app.state.partidas = partidas
    app.state.analisador = analisador
    app.state.importador = importador
    app.state.treino_puzzles = treino
    app.state.treino_licoes = treino_licoes
    app.state.treino_aberturas = treino_aberturas
    app.state.treino_finais = treino_finais
    app.state.cliente_ia = cliente_ia
    app.state.chat = chat
    app.state.importador_partidas = importador_partidas
    app.state.progresso = progresso
    app.state.backup = servico_backup

    @app.middleware("http")
    async def sem_cache(request: Request, chamar_proximo):
        # A janela guarda cache; sem isto, uma atualização do app poderia mostrar arquivos antigos
        resposta = await chamar_proximo(request)
        resposta.headers["Cache-Control"] = "no-cache"
        return resposta

    @app.exception_handler(ErroPartida)
    async def erro_da_partida(request: Request, erro: ErroPartida):
        return JSONResponse(status_code=erro.status, content={"erro": erro.mensagem})

    @app.exception_handler(MotorIndisponivel)
    async def motor_indisponivel(request: Request, erro: MotorIndisponivel):
        log.error("Motor indisponível em %s: %s", request.url.path, erro)
        return JSONResponse(status_code=503, content={"erro": str(erro)})

    @app.exception_handler(RequestValidationError)
    async def pedido_invalido(request: Request, erro: RequestValidationError):
        # Só onde e por quê: o valor recebido pode ser uma chave de API (tela de Configurações)
        problemas = [{"onde": e.get("loc"), "tipo": e.get("type")} for e in erro.errors()]
        log.warning("Pedido inválido em %s: %s", request.url.path, problemas)
        return JSONResponse(status_code=422, content={"erro": "Pedido inválido."})

    @app.exception_handler(HTTPException)
    async def erro_http(request: Request, erro: HTTPException):
        return JSONResponse(status_code=erro.status_code, content={"erro": str(erro.detail)})

    @app.exception_handler(Exception)
    async def erro_inesperado(request: Request, erro: Exception):
        log.exception("Erro em %s %s", request.method, request.url.path)
        return JSONResponse(
            status_code=500,
            content={"erro": "Algo deu errado no app. Os detalhes foram gravados no log."},
        )

    @app.get("/api/saude")
    def saude() -> dict:
        return {
            "app": "Xadrez",
            "versao": VERSAO,
            "banco": {"versao_esquema": getattr(app.state, "versao_esquema", None)},
            "stockfish": info_stockfish.resumo(),
        }

    app.include_router(criar_rotas(motor, arquivos["config"], partidas, pensar=pensar,
                                   ao_terminar=analisar_ao_terminar))
    app.include_router(criar_rotas_analise(analisador))
    app.include_router(criar_rotas_puzzles(arquivos["puzzles"], importador, treino))
    app.include_router(criar_rotas_licoes(treino_licoes))
    app.include_router(criar_rotas_licoes_professor(listas_professor, licoes_importadas, treino_licoes, dados,
                                                    pasta_arquivos=pasta_licoes_professor, abrir_pasta=abrir_pasta))
    app.include_router(criar_rotas_aberturas(treino_aberturas))
    app.include_router(criar_rotas_finais(treino_finais))
    app.include_router(criar_rotas_config(arquivos["config"], cliente_ia))
    app.include_router(criar_rotas_ia(explicacoes_ia))
    app.include_router(criar_rotas_chat(chat))
    rotas_importacao = (criar_rotas_importacao(importador_partidas, partidas, arquivos["config"])
                        if abrir_no_navegador is None else
                        criar_rotas_importacao(importador_partidas, partidas, arquivos["config"], abrir_no_navegador))
    app.include_router(rotas_importacao)
    app.include_router(criar_rotas_progresso(progresso))
    app.include_router(criar_rotas_primeiro_uso(primeiro_uso))
    extras_professor = {"tela_cheia": tela_cheia} if tela_cheia else {}
    app.include_router(criar_rotas_professor(partidas, chat.calc, dados, ao_importar=analisar_importadas,
                                             abrir_pasta=abrir_pasta, pasta_pgn=pasta_pgn, agora=agora,
                                             **extras_professor))
    extras_fichas = {"edge": edge_pdf} if edge_pdf else {}
    app.include_router(criar_rotas_fichas(partidas, arquivos["puzzles"], chat.calc, dados, pasta_pdf=pasta_fichas,
                                          abrir_pasta=abrir_pasta, **extras_fichas))
    app.include_router(criar_rotas_backup(servico_backup, abrir_pasta))
    app.include_router(criar_rotas_sobre(
        dados, exe_stockfish, versao_banco=lambda: getattr(app.state, "versao_esquema", None),
        nome_motor=lambda: info_stockfish.resumo(espera=3)["nome"], abrir_pasta=abrir_pasta or abrir_no_explorador,
        agora=agora, pasta_relatorio=pasta_relatorio))
    app.mount("/", StaticFiles(directory=WEB, html=True), name="web")
    return app
