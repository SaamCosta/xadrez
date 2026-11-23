"""Rotas das fichas de exercícios para imprimir (subfase 8.2).

- `GET /api/fichas`: as fichas feitas (as mais novas primeiro)
- `POST /api/fichas/contar` (parâmetros): quantos puzzles passam nos filtros (a tela avisa antes de gerar)
- `POST /api/fichas` ({parametros, substituir?}): gera e grava uma ficha com um código novo
- `GET /api/fichas/{codigo}`: uma ficha pelo código ("K7Q-2MX", "k7q2mx"…)
- `POST /api/fichas/{codigo}/impressa`: a tela avisa que mandou imprimir (a ficha não é mais trocada pelo "Sortear")
- `POST /api/fichas/{codigo}/pdf`: grava o PDF da ficha e o do gabarito na área de trabalho (pelo Edge sem janela)
- `POST /api/fichas/abrir-pasta`: mostra no Explorador a pasta do último PDF
- `POST /api/fichas/{codigo}/apagar`
- `GET /ficha/{codigo}?parte=tudo|exercicios|gabarito`: a página da ficha (HTML pronto para imprimir)
"""

import logging
from concurrent.futures import ThreadPoolExecutor
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

from . import janela
from .chat_professor import Calculadora
from .ficha_pagina import pagina
from .fichas import ErroFicha, Fichas, caminho_livre, contar_puzzles, gerar_pdf, nome_do_arquivo, validar_parametros
from .partidas import Partidas
from .relatorio import area_de_trabalho

log = logging.getLogger(__name__)


class Parametros(BaseModel):
    origem: str = Field(max_length=20)
    titulo: str = Field(default="", max_length=300)
    turma: str = Field(default="", max_length=300)
    orientacao: str = Field(default="quem_joga", max_length=20)
    tema: str | None = Field(default=None, max_length=60)
    rating_min: int = 600
    rating_max: int = 900
    quantidade: int = 8
    quem_joga: str = Field(default="tanto_faz", max_length=20)
    max_lances: int = 0
    pasta: str | None = Field(default=None, max_length=200)
    ids: list[int] | None = Field(default=None, max_length=100)
    resposta: str = Field(default="anotacao", max_length=20)


class PedidoFicha(BaseModel):
    parametros: Parametros
    substituir: str | None = Field(default=None, max_length=20)


def criar_rotas_fichas(partidas: Partidas, arquivo_puzzles: Path, calc: Calculadora | None, dados: Path,
                       pasta_pdf: Path | None = None, abrir_pasta: Callable[[Path], object] | None = None,
                       edge: Callable[[], str | None] = janela.caminho_edge,
                       fazer_pdf: Callable[[str, Path, str], None] | None = None) -> APIRouter:
    """`pasta_pdf`: onde gravar os PDFs (padrão: a área de trabalho; sem ela, a pasta de dados; os testes usam outra).
    `edge`: onde está o Edge (os testes podem dizer que não há). `fazer_pdf`: o Edge sem janela (trocável)."""
    rotas = APIRouter()
    fichas = Fichas(partidas, arquivo_puzzles, calc)
    ultimo: dict = {}

    def pasta_de_saida() -> tuple[Path, str]:
        if pasta_pdf is not None:
            return pasta_pdf, "na pasta escolhida"
        mesa = area_de_trabalho()
        return (mesa, "na área de trabalho") if mesa else (dados, "na pasta dados do app")

    @rotas.get("/api/fichas")
    def listar() -> dict:
        return fichas.listar()

    @rotas.post("/api/fichas/contar")
    def contar(pedido: Parametros) -> dict:
        params = validar_parametros(pedido.model_dump())
        if params["origem"] != "puzzles":
            raise ErroFicha("Só os puzzles do banco são contados.")
        return {"quantos": contar_puzzles(arquivo_puzzles, params)}

    @rotas.post("/api/fichas")
    def gerar(pedido: PedidoFicha) -> dict:
        return {"ficha": fichas.gerar(pedido.parametros.model_dump(), substituir=pedido.substituir)}

    @rotas.post("/api/fichas/abrir-pasta")
    def abrir() -> dict:
        arquivo = ultimo.get("arquivo")
        if arquivo is None or not arquivo.is_file():
            raise ErroFicha("Salve um PDF primeiro.", 409)
        try:
            (abrir_pasta or _abrir_no_explorador)(arquivo.parent)
        except OSError:
            log.exception("Não foi possível abrir a pasta do PDF")
            raise ErroFicha("Não foi possível abrir a pasta. Procure o arquivo na área de trabalho.") from None
        return {"ok": True}

    @rotas.get("/api/fichas/{codigo}")
    def obter(codigo: str) -> dict:
        return {"ficha": fichas.obter(codigo)}

    @rotas.post("/api/fichas/{codigo}/impressa")
    def impressa(codigo: str) -> dict:
        fichas.marcar_impressa(codigo)
        return {"ok": True}

    @rotas.post("/api/fichas/{codigo}/apagar")
    def apagar(codigo: str) -> dict:
        fichas.apagar(codigo)
        return {"ok": True}

    @rotas.post("/api/fichas/{codigo}/pdf")
    def pdf(codigo: str) -> dict:
        ficha = fichas.obter(codigo)
        caminho = edge()
        if not caminho:
            raise ErroFicha("O Microsoft Edge não foi encontrado para criar o PDF. Use \"Imprimir\" e escolha "
                            "\"Microsoft Print to PDF\".", 409)
        pasta, onde = pasta_de_saida()
        try:
            pasta.mkdir(parents=True, exist_ok=True)
        except OSError:
            log.exception("Não foi possível criar a pasta dos PDFs")
            raise ErroFicha("Não foi possível gravar o PDF nessa pasta.", 500) from None
        destinos = [caminho_livre(pasta, nome_do_arquivo(ficha, parte), ".pdf") for parte in ("exercicios", "gabarito")]
        # Os dois PDFs ao mesmo tempo (dois Edge sem janela): cada um leva uns 5 s, quase todo para o Edge abrir
        with ThreadPoolExecutor(max_workers=2) as fila:
            tarefas = [fila.submit(fazer_pdf or gerar_pdf, pagina(ficha, parte), destino, caminho)
                       for parte, destino in zip(("exercicios", "gabarito"), destinos)]
            try:
                for tarefa in tarefas:
                    tarefa.result()
            except OSError:
                log.exception("Não foi possível gravar o PDF")
                raise ErroFicha("Não foi possível gravar o PDF. Confira se há espaço no disco e tente de novo.",
                                500) from None
        ultimo["arquivo"] = destinos[0]
        nomes = [d.name for d in destinos]
        fichas.marcar_impressa(codigo)
        log.info("PDF da ficha salvo (%d arquivos)", len(nomes))
        return {"nomes": nomes, "onde": onde}

    @rotas.get("/ficha/{codigo}", response_class=HTMLResponse)
    def ver(codigo: str, parte: str = "tudo") -> HTMLResponse:
        parte = parte if parte in ("tudo", "exercicios", "gabarito") else "tudo"
        try:
            ficha = fichas.obter(codigo)
        except ErroFicha as erro:
            return HTMLResponse(f"<!doctype html><meta charset='utf-8'><p>{erro.mensagem}</p>", status_code=erro.status)
        return HTMLResponse(pagina(ficha, parte))

    return rotas


def _abrir_no_explorador(pasta: Path) -> None:
    from .rotas_backup import abrir_no_explorador
    abrir_no_explorador(pasta)
