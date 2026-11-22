"""Rotas da tela "Sobre" e do "Gerar relatório de problema" (7.1), as duas em Configurações."""

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter

from . import relatorio, sobre
from .partidas import ErroPartida

log = logging.getLogger(__name__)


def criar_rotas_sobre(dados: Path, exe_stockfish: Path, versao_banco: Callable[[], int | None],
                      nome_motor: Callable[[], str | None], abrir_pasta: Callable[[Path], object],
                      agora: Callable[[], datetime] = datetime.now,
                      pasta_relatorio: Path | None = None) -> APIRouter:
    """`pasta_relatorio`: onde gravar o relatório (os testes usam uma pasta temporária; o padrão é a área
    de trabalho). `abrir_pasta`: abre a pasta do relatório no Explorador (os testes passam uma função falsa)."""
    rotas = APIRouter(prefix="/api")
    ultimo: dict[str, Path] = {}

    @rotas.get("/sobre")
    def ver_sobre() -> dict:
        return sobre.informacoes(versao_banco(), nome_motor())

    @rotas.get("/sobre/licencas/{item}")
    def licenca(item: str) -> dict:
        texto = sobre.texto_da_licenca(item)
        if texto is None:
            raise ErroPartida("O texto desta licença não foi encontrado na pasta do app.", 404)
        return {"item": item, "texto": texto}

    @rotas.post("/relatorio")
    def gerar() -> dict:
        try:
            arquivo = relatorio.gerar(dados, exe_stockfish, versao_banco(), destino=pasta_relatorio, agora=agora)
        except OSError:
            log.exception("Não foi possível gerar o relatório de problema")
            raise ErroPartida("Não foi possível gravar o relatório. Confira se há espaço no disco e tente de novo.",
                              500) from None
        ultimo["arquivo"] = arquivo
        no_desktop = pasta_relatorio is None and arquivo.parent != dados
        return {"nome": arquivo.name, "tamanho_kb": max(1, round(arquivo.stat().st_size / 1024)),
                "onde": "na área de trabalho" if no_desktop else "na pasta dados do app"}

    @rotas.post("/relatorio/abrir-pasta")
    def abrir() -> dict:
        arquivo = ultimo.get("arquivo")
        if arquivo is None or not arquivo.is_file():
            raise ErroPartida("Gere o relatório primeiro.", 409)
        try:
            abrir_pasta(arquivo.parent)
        except OSError:
            log.exception("Não foi possível abrir a pasta do relatório")
            raise ErroPartida("Não foi possível abrir a pasta. Procure o arquivo na área de trabalho.") from None
        return {"ok": True}

    return rotas
