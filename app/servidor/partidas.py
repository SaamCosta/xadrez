"""Partidas contra o computador.

O servidor é a autoridade das regras: todo lance do jogador é conferido aqui
(python-chess) antes de valer. Nesta subfase as partidas ficam só na memória;
o salvamento no banco, lance a lance, chega na subfase 1.3.
"""

import itertools
import random
import threading
from dataclasses import dataclass, field
from datetime import datetime

import chess

from .adversario import nivel as obter_nivel

CORES = {"brancas": chess.WHITE, "pretas": chess.BLACK}
NOME_COR = {chess.WHITE: "brancas", chess.BLACK: "pretas"}
MODOS = ("treino", "livre")


class ErroPartida(Exception):
    """Pedido que não vale nesta partida (lance ilegal, não é a vez etc.). Vira uma mensagem amigável."""

    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


# ---- Fim de jogo ---------------------------------------------------------------------

TITULOS = {"jogador": "Você venceu!", "computador": "O computador venceu", None: "Empate"}

TEXTOS_FIM = {
    ("xeque-mate", "jogador"): "Xeque-mate! O rei do computador ficou atacado sem nenhuma saída.",
    ("xeque-mate", "computador"): "Xeque-mate: seu rei ficou atacado sem nenhuma saída.",
    ("afogamento", None): "Afogamento: quem tinha a vez não estava em xeque, mas não tinha nenhum lance legal. "
                          "Pelas regras, isso é empate.",
    ("material insuficiente", None): "Não sobrou material para nenhum dos lados dar xeque-mate.",
    ("repetição", None): "A mesma posição apareceu três vezes. Pelas regras, isso é empate.",
    ("50 lances", None): "Foram 50 lances de cada lado sem nenhuma captura nem lance de peão. "
                         "Pelas regras, isso é empate.",
    ("desistência", "computador"): "Você desistiu. Faz parte do aprendizado: a próxima é sua!",
    ("empate combinado", None): "Você ofereceu empate e o computador aceitou.",
}


def fim_pelas_regras(board: chess.Board) -> tuple[str, str] | None:
    """(resultado, motivo) se a posição encerra a partida pelas regras; senão None.

    Repetição tripla e 50 lances encerram sozinhos (sem precisar reivindicar),
    como no tabuleiro de teste.
    """
    if board.is_checkmate():
        return ("0-1" if board.turn == chess.WHITE else "1-0"), "xeque-mate"
    if board.is_stalemate():
        return "1/2-1/2", "afogamento"
    if board.is_insufficient_material():
        return "1/2-1/2", "material insuficiente"
    if board.is_repetition(3):
        return "1/2-1/2", "repetição"
    if board.is_fifty_moves():
        return "1/2-1/2", "50 lances"
    return None


# ---- Partida ---------------------------------------------------------------------------

@dataclass
class Partida:
    id: int
    nivel: int
    cor_jogador: chess.Color
    modo: str
    board: chess.Board = field(default_factory=chess.Board)
    iniciada_em: str = field(default_factory=lambda: datetime.now().isoformat(timespec="seconds"))
    fim: dict | None = None
    rng: random.Random = field(default_factory=random.Random)
    trava: threading.Lock = field(default_factory=threading.Lock)

    @property
    def cor_computador(self) -> chess.Color:
        return not self.cor_jogador

    @property
    def vez_do_jogador(self) -> bool:
        return self.fim is None and self.board.turn == self.cor_jogador

    def _vencedor(self, resultado: str) -> str | None:
        if resultado == "1/2-1/2":
            return None
        venceu_brancas = resultado == "1-0"
        return "jogador" if venceu_brancas == (self.cor_jogador == chess.WHITE) else "computador"

    def encerrar(self, resultado: str, motivo: str) -> None:
        vencedor = self._vencedor(resultado)
        self.fim = {
            "resultado": resultado,
            "motivo": motivo,
            "vencedor": vencedor,
            "titulo": TITULOS[vencedor],
            "texto": TEXTOS_FIM.get((motivo, vencedor), ""),
            "terminada_em": datetime.now().isoformat(timespec="seconds"),
        }

    def conferir_fim(self) -> None:
        fim = fim_pelas_regras(self.board)
        if fim:
            self.encerrar(*fim)

    def exigir_em_andamento(self) -> None:
        if self.fim is not None:
            raise ErroPartida("Esta partida já terminou.", 409)

    def jogar_lance_do_jogador(self, uci: str) -> chess.Move:
        self.exigir_em_andamento()
        if self.board.turn != self.cor_jogador:
            raise ErroPartida("Agora é a vez do computador. Espere ele jogar.", 409)
        try:
            lance = chess.Move.from_uci(uci)
        except (ValueError, TypeError):
            raise ErroPartida("Lance em formato inválido.") from None
        if not self.board.is_legal(lance):
            raise ErroPartida("Esse lance não é permitido pelas regras.")
        self.board.push(lance)
        self.conferir_fim()
        return lance

    def jogar_lance_do_computador(self, lance: chess.Move) -> None:
        self.exigir_em_andamento()
        if self.board.turn != self.cor_computador:
            raise ErroPartida("Agora é a sua vez.", 409)
        if not self.board.is_legal(lance):
            raise RuntimeError(f"O adversário escolheu um lance ilegal: {lance}")
        self.board.push(lance)
        self.conferir_fim()

    def desistir(self) -> None:
        self.exigir_em_andamento()
        self.encerrar("0-1" if self.cor_jogador == chess.WHITE else "1-0", "desistência")

    def lances(self) -> list[dict]:
        board = self.board.root()
        lista = []
        for lance in self.board.move_stack:
            lista.append({"uci": lance.uci(), "san": board.san(lance)})
            board.push(lance)
        return lista

    def estado(self) -> dict:
        n = obter_nivel(self.nivel)
        return {
            "id": self.id,
            "nivel": {"numero": n.numero, "nome": n.nome, "elo": n.elo},
            "modo": self.modo,
            "cor_jogador": NOME_COR[self.cor_jogador],
            "fen_inicial": self.board.root().fen(),
            "fen": self.board.fen(),
            "lances": self.lances(),
            "vez": NOME_COR[self.board.turn],
            "vez_do_jogador": self.vez_do_jogador,
            "xeque": self.board.is_check(),
            "numero_lance": self.board.fullmove_number,
            "fim": self.fim,
        }


class Partidas:
    """As partidas abertas nesta sessão do app."""

    def __init__(self):
        self._partidas: dict[int, Partida] = {}
        self._ids = itertools.count(1)
        self._trava = threading.Lock()

    def criar(self, nivel: int, cor: str, modo: str, rng: random.Random | None = None) -> Partida:
        try:
            obter_nivel(nivel)
        except ValueError:
            raise ErroPartida("Nível inválido.") from None
        if modo not in MODOS:
            raise ErroPartida("Modo inválido.")
        rng = rng or random.Random()
        if cor == "sorteio":
            cor = rng.choice(list(CORES))
        if cor not in CORES:
            raise ErroPartida("Cor inválida.")
        with self._trava:
            partida = Partida(next(self._ids), nivel, CORES[cor], modo, rng=rng)
            self._partidas[partida.id] = partida
        return partida

    def obter(self, partida_id: int) -> Partida:
        partida = self._partidas.get(partida_id)
        if partida is None:
            raise ErroPartida("Partida não encontrada. Ela pode ter sido aberta antes de o app ser fechado.", 404)
        return partida
