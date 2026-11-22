"""Rotas do chat com o professor (subfase 5.2).

- Revisão: GET/POST /api/partidas/{id}/chat (o histórico fica no banco, ligado à partida e à posição).
- Treinos: POST /api/professor/perguntar (nada é gravado; o histórico vem da tela).

A pergunta nunca vai para o log, e uma pergunta com cara de chave de API é recusada antes de tudo.
"""

from fastapi import APIRouter
from pydantic import BaseModel, Field

from .chat_professor import ChatProfessor


class PerguntaPartida(BaseModel):
    ply: int                  # a posição depois de quantos lances (0 = a inicial)
    pergunta: str = Field(max_length=2000)
    tentativa: bool = False   # feita no "Tentar de novo" (a posição de antes do lance ply + 1)


class ParDoHistorico(BaseModel):
    pergunta: str = Field(max_length=2000)
    resposta: str = Field(max_length=5000)


class PerguntaTreino(BaseModel):
    tipo: str                 # puzzle | licao | abertura | final
    fen: str = Field(max_length=120)
    pergunta: str = Field(max_length=2000)
    sessao: int | None = None     # a tentativa/sessão do treino (o servidor confere que nada está em andamento)
    abertura: str | None = None   # no Aprender das aberturas (sem sessão)
    historico: list[ParDoHistorico] = Field(default_factory=list, max_length=20)


def criar_rotas_chat(chat: ChatProfessor) -> APIRouter:
    rotas = APIRouter()

    @rotas.get("/api/partidas/{partida_id}/chat")
    def historico(partida_id: int) -> dict:
        """O estado da IA e todas as perguntas e respostas desta partida (na ordem)."""
        return chat.historico(partida_id)

    @rotas.post("/api/partidas/{partida_id}/chat")
    def perguntar_partida(partida_id: int, pedido: PerguntaPartida) -> dict:
        """`ok: true` + `conversa` (gravada) ou `ok: false` + `erro` amigável (IA desligada, sem resposta…)."""
        return chat.perguntar_partida(partida_id, pedido.ply, pedido.pergunta, pedido.tentativa)

    @rotas.post("/api/professor/perguntar")
    def perguntar_treino(pedido: PerguntaTreino) -> dict:
        return chat.perguntar_treino(pedido.tipo, pedido.fen, pedido.pergunta,
                                     [p.model_dump() for p in pedido.historico], pedido.sessao, pedido.abertura)

    return rotas
