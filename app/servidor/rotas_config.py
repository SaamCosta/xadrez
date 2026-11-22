"""Rotas da tela de Configurações (subfase 5.1): a IA (provedores, chaves, ordem, liga/desliga) e a análise.

As chaves chegam por aqui (coladas na tela) e vão direto para dados/config.json. Nenhuma resposta
devolve a chave: só "configurada" e os 4 últimos caracteres (ia.publico).
"""

from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel

from . import ia
from .analise import PROFUNDIDADE_PADRAO
from .config import TAMANHOS_FONTE, atualizar_config, carregar_config, fonte_valida
from .importacao_partidas import publico_config
from .partidas import ErroPartida

PROFUNDIDADES = (10, 12, 14, 16, 18, 20)


class MudancaProvedor(BaseModel):
    chave: str | None = None  # vazia ou ausente = manter a que está gravada
    apagar_chave: bool = False
    modelo: str | None = None


class MudancaIA(BaseModel):
    ligada: bool | None = None
    ordem: list[str] | None = None
    tempo_limite_s: int | None = None
    provedores: dict[str, MudancaProvedor] | None = None


class MudancaAnalise(BaseModel):
    automatica: bool | None = None
    profundidade: int | None = None


class MudancaInterface(BaseModel):
    fonte: str


class PedidoTeste(BaseModel):
    provedor: str
    chave: str | None = None  # a chave digitada e ainda não salva (opcional)
    modelo: str | None = None


def _analise_publica(analise: dict) -> dict:
    profundidade = analise.get("profundidade")
    return {
        "automatica": analise.get("automatica", True) is not False,
        "profundidade": profundidade if profundidade in PROFUNDIDADES else PROFUNDIDADE_PADRAO,
        "tempo_por_lance_s": analise.get("tempo_por_lance_s"),
        "profundidades": list(PROFUNDIDADES),
    }


def criar_rotas_config(arquivo_config: Path, cliente: ia.ClienteIA) -> APIRouter:
    rotas = APIRouter(prefix="/api/config")

    def tudo(config: dict) -> dict:
        return {"ia": ia.publico(config.get("ia")), "analise": _analise_publica(config.get("analise") or {}),
                "importacao": publico_config(config.get("importacao")),
                "interface": {"fonte": fonte_valida(config), "tamanhos": TAMANHOS_FONTE}}

    @rotas.get("")
    def ver() -> dict:
        return tudo(carregar_config(arquivo_config))

    @rotas.post("/ia")
    def mudar_ia(pedido: MudancaIA) -> dict:
        mudancas = pedido.model_dump(exclude_none=True)

        def mudar(config: dict) -> None:
            config["ia"] = ia.aplicar_mudancas(config.get("ia"), mudancas)
        try:
            return tudo(atualizar_config(arquivo_config, mudar))
        except ia.ErroConfigIA as erro:
            raise ErroPartida(str(erro)) from None

    @rotas.post("/ia/testar")
    def testar(pedido: PedidoTeste) -> dict:
        try:
            return cliente.testar(pedido.provedor, pedido.chave or None, (pedido.modelo or "").strip() or None)
        except ia.ErroConfigIA as erro:
            return {"ok": False, "mensagem": str(erro)}

    @rotas.post("/analise")
    def mudar_analise(pedido: MudancaAnalise) -> dict:
        if pedido.profundidade is not None and pedido.profundidade not in PROFUNDIDADES:
            raise ErroPartida("Profundidade inválida.")

        def mudar(config: dict) -> None:
            if pedido.automatica is not None:
                config["analise"]["automatica"] = pedido.automatica
            if pedido.profundidade is not None:
                config["analise"]["profundidade"] = pedido.profundidade
        return tudo(atualizar_config(arquivo_config, mudar))

    @rotas.get("/interface")
    def ver_interface() -> dict:
        # Pedido leve, feito por toda tela ao abrir o app (sem ler a IA nem as contas)
        return {"fonte": fonte_valida(carregar_config(arquivo_config)), "tamanhos": TAMANHOS_FONTE}

    @rotas.post("/interface")
    def mudar_interface(pedido: MudancaInterface) -> dict:
        if pedido.fonte not in TAMANHOS_FONTE:
            raise ErroPartida("Tamanho de letra inválido.")

        def mudar(config: dict) -> None:
            config.setdefault("interface", {})["fonte"] = pedido.fonte
        return tudo(atualizar_config(arquivo_config, mudar))

    return rotas
