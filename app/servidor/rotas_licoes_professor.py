"""Rotas das lições e listas do professor (subfase 8.4).

O professor (as listas que ele monta):
- `GET /api/listas` e `POST /api/listas` ({titulo, resumo, autor}): as listas e uma nova
- `GET /api/listas/{id}`, `POST /api/listas/{id}` (só o que veio), `POST /api/listas/{id}/apagar`
- `POST /api/listas/{id}/conferir`: as regras e as respostas pelo Stockfish ({ok, problemas})
- `POST /api/listas/{id}/arquivo`: confere e salva o .xadrez-licao na área de trabalho (nunca sobrescreve)
- `POST /api/listas/{id}/experimentar`: confere e importa neste perfil, para fazer como aluno
- `POST /api/listas/abrir-pasta`: mostra no Explorador a pasta do último arquivo salvo

O aluno (as lições importadas; a condução é a das lições, `/api/licoes/prof:<uid>/abrir` e as sessões):
- `GET /api/licoes-professor`: as lições importadas, com a situação e as estrelas
- `POST /api/licoes-professor/importar` ({texto}): o texto do arquivo, lido na tela pelo FileReader
- `POST /api/licoes-professor/{id}/remover`
"""

import logging
from collections.abc import Callable
from pathlib import Path

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .licoes_professor import MAX_BYTES, LicoesImportadas, ListasProfessor, salvar_arquivo, texto_do_arquivo
from .partidas import ErroPartida
from .relatorio import area_de_trabalho
from .treino_licoes import TreinoLicoes

log = logging.getLogger(__name__)


class PedidoLista(BaseModel):
    titulo: str | None = Field(default=None, max_length=500)
    resumo: str | None = Field(default=None, max_length=2000)
    autor: str | None = Field(default=None, max_length=500)
    exercicios: list[dict] | None = Field(default=None, max_length=40)


class PedidoImportar(BaseModel):
    texto: str = Field(max_length=MAX_BYTES + 1000)


def criar_rotas_licoes_professor(listas: ListasProfessor, importadas: LicoesImportadas, treino: TreinoLicoes,
                                 dados: Path, pasta_arquivos: Path | None = None,
                                 abrir_pasta: Callable[[Path], object] | None = None) -> APIRouter:
    """`pasta_arquivos`: onde salvar os .xadrez-licao (padrão: a área de trabalho; sem ela, a pasta de dados; os
    testes usam outra). `abrir_pasta`: o Explorador (os testes passam uma função falsa)."""
    rotas = APIRouter(prefix="/api")
    ultimo: dict = {}

    def pasta_de_saida() -> tuple[Path, str]:
        if pasta_arquivos is not None:
            return pasta_arquivos, "na pasta escolhida"
        mesa = area_de_trabalho()
        return (mesa, "na área de trabalho") if mesa else (dados, "na pasta dados do app")

    # ---- O professor --------------------------------------------------------------------------------

    @rotas.get("/listas")
    def listar() -> dict:
        return {"listas": listas.listar()}

    @rotas.post("/listas")
    def criar(pedido: PedidoLista) -> dict:
        return {"lista": listas.criar(pedido.model_dump(exclude_none=True))}

    @rotas.post("/listas/abrir-pasta")
    def abrir() -> dict:
        arquivo = ultimo.get("arquivo")
        if arquivo is None or not arquivo.is_file():
            raise ErroPartida("Salve um arquivo primeiro.", 409)
        try:
            (abrir_pasta or _abrir_no_explorador)(arquivo.parent)
        except OSError:
            log.exception("Não foi possível abrir a pasta da lição")
            raise ErroPartida("Não foi possível abrir a pasta. Procure o arquivo na área de trabalho.") from None
        return {"ok": True}

    @rotas.get("/listas/{lista_id}")
    def obter(lista_id: int) -> dict:
        return {"lista": listas.obter(lista_id)}

    @rotas.post("/listas/{lista_id}")
    def atualizar(lista_id: int, pedido: PedidoLista) -> dict:
        return {"lista": listas.atualizar(lista_id, pedido.model_dump(exclude_none=True))}

    @rotas.post("/listas/{lista_id}/apagar")
    def apagar(lista_id: int) -> dict:
        listas.apagar(lista_id)
        return {"ok": True}

    @rotas.post("/listas/{lista_id}/conferir")
    def conferir(lista_id: int) -> dict:
        resultado = listas.conferir(lista_id)
        return {"ok": resultado["ok"], "problemas": resultado["problemas"]}

    @rotas.post("/listas/{lista_id}/arquivo")
    def salvar(lista_id: int) -> dict:
        resultado = listas.conferir(lista_id)
        if not resultado["ok"]:
            return {"ok": False, "problemas": resultado["problemas"]}
        limpo = resultado["arquivo"]
        pasta, onde = pasta_de_saida()
        try:
            arquivo = salvar_arquivo(texto_do_arquivo(limpo), limpo["titulo"], pasta)
        except OSError:
            log.exception("Não foi possível salvar a lição")
            raise ErroPartida("Não foi possível gravar o arquivo. Confira se há espaço no disco e tente de novo.",
                              500) from None
        ultimo["arquivo"] = arquivo
        listas.marcar_salva(lista_id)
        log.info("Lição do professor salva (%d exercícios, %d bytes)", len(limpo["passos"]), arquivo.stat().st_size)
        return {"ok": True, "problemas": [], "nome": arquivo.name, "onde": onde}

    @rotas.post("/listas/{lista_id}/experimentar")
    def experimentar(lista_id: int) -> dict:
        resultado = listas.conferir(lista_id)
        if not resultado["ok"]:
            return {"ok": False, "problemas": resultado["problemas"]}
        importada = importadas.importar(texto_do_arquivo(resultado["arquivo"]))
        if importada["situacao"] != "igual":
            treino.esquecer(importada["id"])
        return {"ok": True, "problemas": [], "licao": importada}

    # ---- O aluno ------------------------------------------------------------------------------------

    @rotas.get("/licoes-professor")
    def lista_importadas() -> dict:
        return importadas.listar()

    @rotas.post("/licoes-professor/importar")
    def importar(pedido: PedidoImportar) -> dict:
        importada = importadas.importar(pedido.texto)
        if importada["situacao"] != "igual":
            treino.esquecer(importada["id"])   # uma sessão na memória da versão antiga não continua
        return {"licao": importada}

    @rotas.post("/licoes-professor/{licao_id}/remover")
    def remover(licao_id: str) -> dict:
        importadas.remover(licao_id)
        treino.esquecer(licao_id if licao_id.startswith("prof:") else f"prof:{licao_id}")
        return {"ok": True}

    return rotas


def _abrir_no_explorador(pasta: Path) -> None:
    from .rotas_backup import abrir_no_explorador
    abrir_no_explorador(pasta)
