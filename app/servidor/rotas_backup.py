"""Rotas dos backups (subfase 6.1): a lista, "Fazer backup agora" e "Abrir a pasta dos backups".

Restaurar não tem rota: só com o app fechado, pelo restaurar_backup.bat (ver backup.py).
"""

import logging
import os
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter

from . import backup
from .partidas import ErroPartida

log = logging.getLogger(__name__)


def _abrir_no_explorador(pasta: Path) -> None:
    os.startfile(pasta)  # noqa: S606 (só a pasta de backups do próprio app)


def criar_rotas_backup(servico: backup.ServicoBackup,
                       abrir_pasta: Callable[[Path], object] | None = None) -> APIRouter:
    rotas = APIRouter(prefix="/api/backups")
    abrir_pasta = abrir_pasta or _abrir_no_explorador

    def situacao(criado: dict | None = None) -> dict:
        lista = backup.listar(servico.dados)
        return {
            "backups": [backup.publico(b) for b in lista],
            "manter_diarios": backup.MANTER_DIARIOS,
            "manter_outros": backup.MANTER_OUTROS,
            "erro_diario": servico.ultimo_erro,
            "criado": backup.publico(criado) if criado else None,
        }

    @rotas.get("")
    def ver() -> dict:
        return situacao()

    @rotas.post("")
    def fazer_agora() -> dict:
        try:
            criado = servico.agora_manual()
        except backup.ErroBackup as erro:
            raise ErroPartida(str(erro)) from None
        return situacao(criado)

    @rotas.post("/abrir-pasta")
    def abrir() -> dict:
        pasta = backup.pasta_backups(servico.dados)
        pasta.mkdir(parents=True, exist_ok=True)
        try:
            abrir_pasta(pasta)
        except OSError:
            log.exception("Não foi possível abrir a pasta dos backups")
            raise ErroPartida("Não foi possível abrir a pasta. Ela fica em dados\\backups, na pasta do app.") from None
        return {"ok": True}

    return rotas
