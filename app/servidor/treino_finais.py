"""Treino de finais (4.4): o jogador joga uma posição de final contra o Stockfish com força máxima.

O servidor é a autoridade, como nas lições e nas aberturas:
- Cada tentativa é uma `Sessao` na memória (as 20 últimas), com UMA posição sorteada do final (de
  preferência diferente da última que o jogador viu, para ele não decorar).
- Os objetivos são conferidos pelas mesmas contas do "jogar até" das lições
  (`treino_licoes.depois_do_jogador` / `depois_do_adversario`): `mate`, `promover` e `empatar`. Aqui o
  adversário é sempre o Stockfish, que devolve também a avaliação: com ela o servidor percebe na hora
  quando a vitória escapou (virou empate) ou, no "empatar", quando a posição ficou perdida.
- Dica em degraus: as frases da técnica (uma por vez) e, depois, a seta do Stockfish (cada pedido é uma
  seta nova). Cumprir o objetivo com a seta vale 1 estrela, mas não conta para o "dominado".
- Ao terminar (cumpriu ou falhou), o resultado é gravado uma vez em `ProgressoFinais`. Recomeçar
  ("Tentar de novo" ou "Outra posição") no meio de uma tentativa, depois de algum lance, conta como falha.
"""

import itertools
import logging
import random
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import chess
import chess.engine

from . import finais
from .ajudas import material
from .motor import PRIORIDADE_PARTIDA, Motor, MotorIndisponivel
from .partidas import ErroPartida
from .progresso_finais import SUCESSOS_PARA_DOMINAR, ProgressoFinais
from .treino_licoes import LIMITE_DICA, PECAS, depois_do_adversario, depois_do_jogador

log = logging.getLogger(__name__)

MAXIMO_SESSOES = 20
LIMITE_ADVERSARIO = chess.engine.Limit(time=0.3)   # força máxima: medido na 4.4 (ver ROADMAP, seção 4)
MATE_CP = 100_000


@dataclass
class Sessao:
    id: int
    final: dict
    indice: int                       # qual das posições do final
    board: chess.Board
    saldo_inicial: int = 0
    lances_jogador: int = 0
    promovida: int | None = None
    sans: list[str] = field(default_factory=list)
    nivel_dica: int = 0               # quantas dicas já foram pedidas nesta tentativa
    usou_seta: bool = False
    situacao: str = "jogando"         # jogando | cumpriu | falhou
    mensagem: str = ""
    resultado: dict | None = None     # o que foi gravado no progresso
    trava: threading.Lock = field(default_factory=threading.Lock)

    @property
    def passo(self) -> dict:
        """O formato que as contas do "jogar até" esperam."""
        return {"objetivo": self.final["objetivo"]}

    @property
    def terminou(self) -> bool:
        return self.situacao != "jogando"


class TreinoFinais:
    def __init__(self, progresso: ProgressoFinais, motor: Motor | None, pasta: Path = finais.PASTA,
                 sorteio: random.Random | None = None, titulos_licoes: Callable[[], dict[str, str]] | None = None):
        self.progresso = progresso
        self.titulos_licoes = titulos_licoes    # {id: título} das lições, para os pré-requisitos
        self.motor = motor
        self.pasta = pasta
        self.sorteio = sorteio or random.Random()
        self._conteudo: finais.Finais | None = None
        self._sessoes: OrderedDict[int, Sessao] = OrderedDict()
        self._ultima: dict[str, int] = {}     # a última posição sorteada de cada final
        self._ids = itertools.count(1)
        self._trava = threading.Lock()

    # ---- Conteúdo e lista ------------------------------------------------------------------------

    @property
    def conteudo(self) -> finais.Finais:
        if self._conteudo is None:
            try:
                self._conteudo = finais.carregar(self.pasta)
            except finais.ErroConteudo as erro:
                log.error("%s", erro)
                raise ErroPartida("Os finais estão com um problema no conteúdo. Os detalhes foram gravados no log.",
                                  500) from erro
        return self._conteudo

    def _final(self, final_id: str) -> dict:
        final = self.conteudo.finais.get(final_id)
        if final is None:
            raise ErroPartida("Final não encontrado.", 404)
        return final

    @staticmethod
    def _progresso_publico(linha: dict) -> dict:
        return {"status": linha["status"], "estrelas": linha["estrelas"], "ultimo_em": linha["ultimo_em"],
                "sucessos_seguidos": linha["sucessos_seguidos"], "tentativas": linha["tentativas"],
                "para_dominar": SUCESSOS_PARA_DOMINAR}

    def lista(self) -> dict:
        """Os grupos de finais com o progresso de cada um."""
        conteudo = self.conteudo
        feitos = self.progresso.todos()
        grupos = []
        for grupo in conteudo.grupos:
            itens = []
            for final_id in grupo["finais"]:
                final = conteudo.finais[final_id]
                linha = feitos.get(final_id) or self.progresso.um(final_id)
                itens.append({**finais.publico(final), "progresso": self._progresso_publico(linha)})
            grupos.append({"titulo": grupo["titulo"], "descricao": grupo["descricao"], "finais": itens})
        dominados = sum(1 for i in conteudo.ordem if feitos.get(i, {}).get("status") == "dominado")
        return {
            "grupos": grupos,
            "total": {
                "finais": len(conteudo.ordem), "dominados": dominados,
                "estrelas": sum(feitos[i]["estrelas"] for i in conteudo.ordem if i in feitos),
                "estrelas_max": 3 * len(conteudo.ordem),
            },
        }

    # ---- Sessões -----------------------------------------------------------------------------------

    def sessao(self, sessao_id: int) -> Sessao:
        with self._trava:
            s = self._sessoes.get(sessao_id)
        if s is None:
            raise ErroPartida("Este treino não está mais aberto. Comece de novo pela lista de finais.", 404)
        return s

    def _sortear(self, final: dict) -> int:
        """Uma posição ao acaso, de preferência diferente da última deste final."""
        indices = list(range(len(final["posicoes"])))
        ultima = self._ultima.get(final["id"])
        if ultima is not None and len(indices) > 1:
            indices.remove(ultima)
        return self.sorteio.choice(indices)

    def abrir(self, final_id: str, mesma_de: int | None = None, anterior: int | None = None) -> dict:
        """Começa uma tentativa. `mesma_de`: repete a posição dessa sessão ("Tentar de novo");
        `anterior`: a sessão que o jogador estava jogando ("Outra posição"). Se ela ficou pela metade
        (com algum lance e sem terminar), conta como falha."""
        final = self._final(final_id)
        indice = None
        for velha_id in {mesma_de, anterior} - {None}:
            with self._trava:
                velha = self._sessoes.get(velha_id)
            if velha is None or velha.final["id"] != final_id:
                continue
            with velha.trava:
                if velha_id == mesma_de:
                    indice = velha.indice
                if not velha.terminou and velha.lances_jogador > 0:
                    velha.situacao = "falhou"
                    velha.mensagem = "Você recomeçou no meio da tentativa."
                    velha.resultado = self.progresso.registrar(final_id, sucesso=False)
        if indice is None:
            indice = self._sortear(final)
        self._ultima[final_id] = indice
        board = chess.Board(final["posicoes"][indice]["fen"])
        s = Sessao(next(self._ids), final, indice, board, saldo_inicial=material(board, board.turn))
        with self._trava:
            self._sessoes[s.id] = s
            while len(self._sessoes) > MAXIMO_SESSOES:
                self._sessoes.popitem(last=False)
        self.progresso.comecar(final_id)
        return {"final": self._publico(final), "progresso": self._progresso_publico(self.progresso.um(final_id)),
                "estado": self._estado(s)}

    def _publico(self, final: dict) -> dict:
        """O final para a tela, com os pré-requisitos pelo título (os que não existem na trilha ficam de fora)."""
        try:
            titulos = self.titulos_licoes() if self.titulos_licoes else {}
        except Exception:   # as lições com problema não podem impedir o treino de finais
            log.exception("Não foi possível ler os títulos das lições")
            titulos = {}
        return {**finais.publico(final),
                "licoes": [{"id": i, "titulo": titulos[i]} for i in final["licoes"] if i in titulos]}

    def _estado(self, s: Sessao) -> dict:
        posicao = s.final["posicoes"][s.indice]
        dicas = s.final["dicas"]
        return {
            "sessao": s.id, "final": s.final["id"], "posicao": s.indice + 1, "posicoes": len(s.final["posicoes"]),
            "cor": posicao["cor"], "fen_inicial": posicao["fen"], "fen": s.board.fen(), "sans": list(s.sans),
            "jogo": {"lances": s.lances_jogador, "limite": s.final["objetivo"]["lances"], "situacao": s.situacao,
                     "mensagem": s.mensagem},
            "dicas": s.nivel_dica, "usou_seta": s.usou_seta,
            "proxima_dica": "texto" if s.nivel_dica < len(dicas) else "seta",
            "terminou": s.terminou, "resultado": s.resultado,
        }

    # ---- Lances ------------------------------------------------------------------------------------

    def lance(self, sessao_id: int, uci: str) -> dict:
        s = self.sessao(sessao_id)
        with s.trava:
            if s.terminou:
                raise ErroPartida("Esta tentativa já terminou. Tente de novo ou escolha outra posição.", 409)
            try:
                lance = chess.Move.from_uci(uci)
            except (ValueError, TypeError):
                raise ErroPartida("Lance em formato inválido.") from None
            if not s.board.is_legal(lance):
                raise ErroPartida("Esse lance não é permitido pelas regras.")
            san = s.board.san(lance)
            s.board.push(lance)
            s.lances_jogador += 1
            if lance.promotion:
                s.promovida = lance.to_square
            resultado = depois_do_jogador(s.passo, s.board, lance, s.lances_jogador, s.saldo_inicial)
            resposta = None
            if resultado is None:
                try:
                    lance_adversario, avaliacao = self._lance_do_adversario(s)
                except MotorIndisponivel:
                    s.board.pop()
                    s.lances_jogador -= 1
                    s.promovida = None
                    raise
                resposta = {"uci": lance_adversario.uci(), "san": s.board.san(lance_adversario)}
                s.board.push(lance_adversario)
                resultado = depois_do_adversario(s.passo, s.board, s.lances_jogador, s.saldo_inicial, s.promovida,
                                                 avaliacao)
                s.promovida = None
            s.sans.append(san)
            if resposta:
                s.sans.append(resposta["san"])
            situacao, mensagem = resultado or ("jogando", "")
            if situacao != "jogando":
                s.situacao = situacao
                s.mensagem = mensagem
                if situacao == "cumpriu" and s.final["acerto"]:
                    s.mensagem = f"{mensagem} {s.final['acerto']}"
                s.resultado = self.progresso.registrar(s.final["id"], sucesso=situacao == "cumpriu",
                                                       com_seta=s.usou_seta)
            return {"uci": lance.uci(), "san": san, "resposta": resposta, "situacao": s.situacao,
                    "mensagem": s.mensagem, "estado": self._estado(s)}

    def _lance_do_adversario(self, s: Sessao) -> tuple[chess.Move, int]:
        """O lance do Stockfish (força máxima) e a avaliação da posição, do ponto de vista do jogador."""
        if self.motor is None:
            raise MotorIndisponivel("O Stockfish não foi encontrado. Rode o instalar.bat.")
        info = self.motor.analisar(s.board, LIMITE_ADVERSARIO, jogo=f"final-{s.id}", prioridade=PRIORIDADE_PARTIDA)
        if not info:
            raise MotorIndisponivel("O motor não devolveu nenhum lance.")
        nota = info[0]["score"].pov(not s.board.turn).score(mate_score=MATE_CP)
        return info[0]["pv"][0], nota

    # ---- Dica --------------------------------------------------------------------------------------

    def dica(self, sessao_id: int) -> dict:
        """Primeiro as frases da técnica, uma de cada vez; depois, a seta do Stockfish."""
        s = self.sessao(sessao_id)
        with s.trava:
            if s.terminou:
                raise ErroPartida("Não há dica para esta posição agora.", 409)
            dicas = s.final["dicas"]
            if s.nivel_dica < len(dicas):
                texto = dicas[s.nivel_dica]
                s.nivel_dica += 1
                return {"tipo": "texto", "texto": texto, "estado": self._estado(s)}
            if self.motor is None:
                raise MotorIndisponivel("O Stockfish não foi encontrado. Rode o instalar.bat.")
            info = self.motor.analisar(s.board, LIMITE_DICA, jogo=f"final-{s.id}", prioridade=PRIORIDADE_PARTIDA)
            lance = info[0]["pv"][0]
            s.nivel_dica += 1
            s.usou_seta = True
            peca = s.board.piece_at(lance.from_square)
            return {"tipo": "lance", "de": chess.square_name(lance.from_square),
                    "para": chess.square_name(lance.to_square), "peca": PECAS[peca.piece_type],
                    "estado": self._estado(s)}
