"""Rotas do Tabuleiro de análise, de Minhas posições e dos arquivos PGN (subfase 8.1).

- `POST /api/analise/conferir` ({fen}): a posição montada vale pelas regras? (as frases dos problemas)
- `POST /api/analise/avaliar` ({fen}): a avaliação e os 3 melhores lances (só quando o professor pede)
- `POST /api/pgn/ler` ({texto}): as partidas de um texto PGN, para abrir no tabuleiro
- `POST /api/pgn/importar` ({texto, dono, nome}): as partidas terminadas vão para Minhas partidas (origem `pgn`)
- `POST /api/pgn/salvar` ({texto, nome}) e `POST /api/partidas/{id}/pgn/salvar`: um .pgn na área de trabalho
- `POST /api/pgn/abrir-pasta`: mostra no Explorador a pasta do último .pgn salvo
- `GET/POST /api/posicoes`, `GET/POST /api/posicoes/{id}`, `POST /api/posicoes/{id}/apagar`: Minhas posições
- `POST /api/janela/tela-cheia` ({ligar}): a tela cheia da janela do pywebview (modo apresentação)
"""

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel, Field

from . import arquivos_pgn, janela
from .chat_professor import Calculadora
from .partidas import ErroPartida, Partidas
from .posicoes import Posicoes
from .relatorio import area_de_trabalho
from .tabuleiro_analise import avaliar, conferir_fen

log = logging.getLogger(__name__)


class PedidoFen(BaseModel):
    fen: str = Field(max_length=120)


class PedidoTexto(BaseModel):
    texto: str = Field(max_length=arquivos_pgn.MAXIMO_TEXTO + 1000)


class PedidoSalvar(BaseModel):
    texto: str = Field(max_length=200_000)
    nome: str = Field(default="", max_length=120)


class PedidoImportar(BaseModel):
    texto: str = Field(max_length=arquivos_pgn.MAXIMO_TEXTO + 1000)
    dono: str = "outros"   # "meu" | "outros"
    nome: str = Field(default="", max_length=80)


class PedidoPosicao(BaseModel):
    titulo: str | None = Field(default=None, max_length=500)
    anotacao: str | None = Field(default=None, max_length=10_000)
    pasta: str | None = Field(default=None, max_length=500)
    fen: str | None = Field(default=None, max_length=120)
    orientacao: str | None = Field(default=None, max_length=10)
    desenhos: list[dict] | None = Field(default=None, max_length=200)


class PedidoTelaCheia(BaseModel):
    ligar: bool


def criar_rotas_professor(partidas: Partidas, calc: Calculadora, dados: Path,
                          ao_importar: Callable[[list[int]], None] = lambda ids: None,
                          abrir_pasta: Callable[[Path], object] | None = None,
                          pasta_pgn: Path | None = None, agora: Callable[[], datetime] = datetime.now,
                          tela_cheia: Callable[[bool], bool | None] = janela.tela_cheia) -> APIRouter:
    """`pasta_pgn`: onde salvar os .pgn (padrão: a área de trabalho; sem ela, a pasta de dados; os testes usam
    outra). `abrir_pasta`: o Explorador (os testes passam uma função falsa). `ao_importar`: a análise automática
    das partidas novas. `tela_cheia`: a da janela (os testes trocam)."""
    rotas = APIRouter(prefix="/api")
    posicoes = Posicoes(partidas)
    ultimo: dict = {}

    def pasta_de_saida() -> tuple[Path, str]:
        if pasta_pgn is not None:
            return pasta_pgn, "na pasta escolhida"
        mesa = area_de_trabalho()
        return (mesa, "na área de trabalho") if mesa else (dados, "na pasta dados do app")

    def gravar(texto: str, nome: str) -> dict:
        pasta, onde = pasta_de_saida()
        try:
            arquivo = arquivos_pgn.salvar(texto, nome, pasta)
        except OSError:
            log.exception("Não foi possível salvar o PGN")
            raise ErroPartida("Não foi possível gravar o arquivo. Confira se há espaço no disco e tente de novo.",
                              500) from None
        ultimo["arquivo"] = arquivo
        log.info("PGN salvo (%d bytes)", arquivo.stat().st_size)
        return {"nome": arquivo.name, "onde": onde}

    # ---- Tabuleiro de análise -------------------------------------------------------------------

    @rotas.post("/analise/conferir")
    def conferir(pedido: PedidoFen) -> dict:
        return conferir_fen(pedido.fen)

    @rotas.post("/analise/avaliar")
    def avaliar_posicao(pedido: PedidoFen) -> dict:
        return avaliar(calc, pedido.fen)

    # ---- PGN ------------------------------------------------------------------------------------

    @rotas.post("/pgn/ler")
    def ler(pedido: PedidoTexto) -> dict:
        lido = arquivos_pgn.ler_texto(pedido.texto)
        return {"partidas": [arquivos_pgn.publico(p, i) for i, p in enumerate(lido["partidas"])],
                "mais": lido["mais"], "maximo": arquivos_pgn.MAXIMO_PARTIDAS}

    @rotas.post("/pgn/importar")
    def importar(pedido: PedidoImportar) -> dict:
        resumo = arquivos_pgn.importar(partidas, pedido.texto, pedido.dono, pedido.nome)
        if resumo["ids"]:
            try:
                ao_importar(resumo["ids"])
            except Exception:
                log.exception("Não foi possível pôr as partidas do PGN na fila de análise")
        return resumo

    @rotas.post("/pgn/salvar")
    def salvar(pedido: PedidoSalvar) -> dict:
        texto = arquivos_pgn.conferir_texto(pedido.texto)
        nome = pedido.nome or f"Xadrez - análise {agora().strftime('%Y-%m-%d %H%M%S')}"
        return gravar(texto, nome)

    @rotas.post("/partidas/{partida_id}/pgn/salvar")
    def salvar_partida(partida_id: int) -> dict:
        partida = partidas.obter(partida_id)
        texto = partida.pgn()
        e = partida.estado()
        adv = e["adversario"]
        if adv.get("de_outros"):
            quem = f"{adv.get('conta') or 'Brancas'} x {adv.get('nome') or 'Pretas'}"
        elif adv.get("humano"):
            quem = f"contra {adv.get('nome') or 'adversário'}"
        else:
            quem = f"contra o nível {e['nivel']['numero']}" if e.get("nivel") else "contra o computador"
        nome = f"Xadrez - partida {partida_id} - {quem} - {e['iniciada_em'][:10]}"
        return gravar(texto, nome)

    @rotas.post("/pgn/abrir-pasta")
    def abrir() -> dict:
        arquivo = ultimo.get("arquivo")
        if arquivo is None or not arquivo.is_file():
            raise ErroPartida("Salve um arquivo primeiro.", 409)
        try:
            (abrir_pasta or _abrir_no_explorador)(arquivo.parent)
        except OSError:
            log.exception("Não foi possível abrir a pasta do PGN")
            raise ErroPartida("Não foi possível abrir a pasta. Procure o arquivo na área de trabalho.") from None
        return {"ok": True}

    # ---- Minhas posições --------------------------------------------------------------------------

    @rotas.get("/posicoes")
    def listar(pasta: str | None = None) -> dict:
        return posicoes.listar(pasta)

    @rotas.get("/posicoes/{posicao_id}")
    def obter(posicao_id: int) -> dict:
        return {"posicao": posicoes.obter(posicao_id)}

    @rotas.post("/posicoes")
    def criar(pedido: PedidoPosicao) -> dict:
        return {"posicao": posicoes.criar(pedido.model_dump())}

    @rotas.post("/posicoes/{posicao_id}")
    def atualizar(posicao_id: int, pedido: PedidoPosicao) -> dict:
        mudancas = {k: v for k, v in pedido.model_dump().items() if v is not None}
        return {"posicao": posicoes.atualizar(posicao_id, mudancas)}

    @rotas.post("/posicoes/{posicao_id}/apagar")
    def apagar(posicao_id: int) -> dict:
        posicoes.apagar(posicao_id)
        return {"ok": True}

    # ---- Modo apresentação ------------------------------------------------------------------------

    @rotas.post("/janela/tela-cheia")
    def alternar_tela_cheia(pedido: PedidoTelaCheia) -> dict:
        try:
            cheia = tela_cheia(pedido.ligar)
        except Exception:
            log.exception("Não foi possível mudar a tela cheia da janela")
            cheia = None
        return {"nativa": cheia is not None, "cheia": bool(cheia)}

    return rotas


def _abrir_no_explorador(pasta: Path) -> None:
    from .rotas_backup import abrir_no_explorador
    abrir_no_explorador(pasta)
