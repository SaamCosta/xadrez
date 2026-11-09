"""Resolver puzzles (3.2): escolhe o puzzle de cada modo e confere os lances do jogador.

O servidor é a autoridade: a tela não recebe a solução antes do fim. Cada puzzle aberto vira uma
`Tentativa` na memória (só as últimas ficam guardadas).

- Lance certo = o lance da solução, ou **qualquer lance que dá xeque-mate**. Num puzzle de mate, um
  lance diferente também vale se o Stockfish (com PRIORIDADE_PARTIDA) confirmar que o mate continua
  forçado em, no máximo, os lances que faltavam; daí em diante a resposta do adversário e os lances
  seguintes do jogador são conferidos pelo Stockfish.
- Lance errado: "não é esse", a peça volta e o jogador pode tentar de novo, mas o puzzle já conta como
  erro. A dica (a peça a mover) e "ver solução" também contam como erro.
- O resultado é gravado (rating, revisão, tentativa) uma vez: no primeiro erro ou ao resolver sem erro.
"""

import itertools
import logging
import random
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import chess
import chess.engine

from . import puzzles
from .motor import PRIORIDADE_PARTIDA, Motor, MotorIndisponivel
from .partidas import ErroPartida
from .progresso_puzzles import ProgressoPuzzles
from .temas import TEMAS, e_descritivo, info_do_tema

log = logging.getLogger(__name__)

LIMITE_STOCKFISH = chess.engine.Limit(depth=18, time=1.5)
MAXIMO_TENTATIVAS = 30  # tentativas guardadas na memória


def _san_da_linha(board: chess.Board, lances: list[chess.Move]) -> list[str]:
    board = board.copy()
    sans = []
    for lance in lances:
        sans.append(board.san(lance))
        board.push(lance)
    return sans


def ordem_do_tema(tema: str, escolhido: str | None = None) -> int:
    """Ordem dos temas no fim do puzzle: o tema escolhido no modo "Por tema", as táticas e os mates com
    nome, depois "mate em N", os finais, o "xeque-mate" genérico e, por último, os descritivos."""
    if tema == escolhido:
        return 0
    if e_descritivo(tema):
        return 9
    grupo = info_do_tema(tema)["grupo"]
    if tema == "mate":
        return 5
    if tema.startswith("mateIn"):
        return 2
    return {"tatica": 1, "mate": 1, "final": 3}.get(grupo, 4)


def termina_em_mate(puzzle: dict) -> bool:
    board = chess.Board(puzzle["fen"])
    for uci in puzzle["solucao"]:
        board.push_uci(uci)
    return board.is_checkmate()


@dataclass
class Tentativa:
    id: int
    puzzle: dict
    modo: str
    tema: str | None
    primeira: bool
    board: chess.Board = field(init=False)
    solucao: list[chess.Move] = field(init=False)
    de_mate: bool = field(init=False)
    na_linha: bool = True        # False depois de um mate alternativo aceito
    linha_motor: list[chess.Move] = field(default_factory=list)  # fora da linha: o que o Stockfish espera
    erros: int = 0
    dica: bool = False
    viu_solucao: bool = False
    terminou: bool = False
    registro: dict | None = None  # o que ProgressoPuzzles.registrar devolveu
    trava: threading.Lock = field(default_factory=threading.Lock)

    def __post_init__(self):
        self.board = chess.Board(self.puzzle["fen"])
        self.solucao = [chess.Move.from_uci(uci) for uci in self.puzzle["solucao"]]
        self.de_mate = "mate" in self.puzzle["temas"] or termina_em_mate(self.puzzle)

    @property
    def feitos(self) -> int:
        return len(self.board.move_stack)

    @property
    def errou(self) -> bool:
        return self.erros > 0 or self.dica or self.viu_solucao

    def lances_restantes_do_jogador(self) -> int:
        """Quantos lances do jogador ainda faltavam pela solução (contando o da vez)."""
        return self.puzzle["lances_jogador"] - self.feitos // 2


class TreinoPuzzles:
    def __init__(self, arquivo_puzzles: Path, progresso: ProgressoPuzzles, motor: Motor | None,
                 sorteio: random.Random | None = None):
        self.arquivo = arquivo_puzzles
        self.progresso = progresso
        self.motor = motor
        self.sorteio = sorteio or random.Random()
        self._tentativas: OrderedDict[int, Tentativa] = OrderedDict()
        self._ids = itertools.count(1)
        self._trava = threading.Lock()

    # ---- Escolher o puzzle -------------------------------------------------------------------

    def proximo(self, modo: str, tema: str | None = None) -> dict:
        if not puzzles.banco_valido(self.arquivo):
            raise ErroPartida("Os puzzles ainda não foram baixados. Volte à tela de Puzzles para baixar.", 409)
        vistos = self.progresso.vistos()
        if modo == "revisao":
            puzzle = self._proximo_da_revisao()
            tema = None
        elif modo in ("nivel", "tema"):
            if modo == "tema" and (tema not in TEMAS or e_descritivo(tema)):
                raise ErroPartida("Tema desconhecido.")
            if modo == "nivel":
                tema = None
            puzzle_id = puzzles.escolher(self.arquivo, self.progresso.rating().valor, vistos, tema, self.sorteio)
            puzzle = puzzles.ler_puzzle(self.arquivo, puzzle_id) if puzzle_id else None
            if puzzle is None:
                raise ErroPartida("Não há puzzles deste tema no banco.", 404)
        else:
            raise ErroPartida("Modo desconhecido.")
        return self._abrir(puzzle, modo, tema, primeira=puzzle["id"] not in vistos)

    def abrir(self, puzzle_id: str, modo: str = "nivel", tema: str | None = None) -> dict:
        """Abre um puzzle escolhido pelo id (usado nos testes)."""
        puzzle = puzzles.ler_puzzle(self.arquivo, puzzle_id)
        if puzzle is None:
            raise ErroPartida("Puzzle não encontrado.", 404)
        return self._abrir(puzzle, modo, tema, primeira=puzzle_id not in self.progresso.vistos())

    def _abrir(self, puzzle: dict, modo: str, tema: str | None, primeira: bool) -> dict:
        with self._trava:
            tentativa = Tentativa(next(self._ids), puzzle, modo, tema, primeira)
            self._tentativas[tentativa.id] = tentativa
            while len(self._tentativas) > MAXIMO_TENTATIVAS:
                self._tentativas.popitem(last=False)
        return self._inicio(tentativa)

    def _proximo_da_revisao(self) -> dict:
        for puzzle_id in self.progresso.revisoes_pendentes():
            puzzle = puzzles.ler_puzzle(self.arquivo, puzzle_id)
            if puzzle:
                return puzzle
            log.info("O puzzle %s não existe mais no banco; saiu da revisão", puzzle_id)
            self.progresso.tirar_da_revisao(puzzle_id)
        raise ErroPartida("Nenhum puzzle para revisar hoje. Muito bem!", 404)

    def _inicio(self, t: Tentativa) -> dict:
        p = t.puzzle
        antes = chess.Board(p["fen_antes"])
        return {
            "tentativa": t.id,
            "modo": t.modo,
            "tema": {"tema": t.tema, "nome": TEMAS[t.tema]["nome"]} if t.tema else None,
            "primeira": t.primeira,
            "puzzle": {
                "id": p["id"],
                "fen_antes": p["fen_antes"],
                "lance_adversario": p["lance_adversario"],
                "lance_adversario_san": antes.san(chess.Move.from_uci(p["lance_adversario"])),
                "fen": p["fen"],
                "cor": p["cor"],
                "lances_jogador": p["lances_jogador"],
            },
        }

    def tentativa(self, tentativa_id: int) -> Tentativa:
        with self._trava:
            t = self._tentativas.get(tentativa_id)
        if t is None:
            raise ErroPartida("Este puzzle não está mais aberto. Abra outro.", 404)
        return t

    # ---- Lances ------------------------------------------------------------------------------

    def lance(self, tentativa_id: int, uci: str) -> dict:
        t = self.tentativa(tentativa_id)
        with t.trava:
            if t.terminou:
                raise ErroPartida("Este puzzle já terminou.", 409)
            try:
                lance = chess.Move.from_uci(uci)
            except (ValueError, TypeError):
                raise ErroPartida("Lance em formato inválido.") from None
            if not t.board.is_legal(lance):
                raise ErroPartida("Esse lance não é permitido pelas regras.")
            san = t.board.san(lance)
            resposta = self._conferir(t, lance)
            if resposta is False:
                t.erros += 1
                self._registrar(t)
                return {"certo": False, "uci": uci, "san": san, "terminou": False, "fim": None}
            alternativo = not t.na_linha
            t.board.push(lance)
            if resposta is None:
                return {"certo": True, "uci": uci, "san": san, "alternativo": alternativo, "resposta": None,
                        "terminou": True, "fim": self._terminar(t, concluiu=True)}
            resposta_san = t.board.san(resposta)
            t.board.push(resposta)
            return {"certo": True, "uci": uci, "san": san, "alternativo": alternativo,
                    "resposta": {"uci": resposta.uci(), "san": resposta_san}, "terminou": False, "fim": None}

    def _conferir(self, t: Tentativa, lance: chess.Move) -> chess.Move | None | bool:
        """False = errado; None = certo e o puzzle acabou; um lance = certo, e essa é a resposta do adversário."""
        depois = t.board.copy()
        depois.push(lance)
        if depois.is_checkmate():
            return None
        k = t.feitos
        if t.na_linha and k < len(t.solucao) and lance == t.solucao[k]:
            return t.solucao[k + 1] if k + 1 < len(t.solucao) else None
        if not t.de_mate:
            return False
        return self._mate_alternativo(t, depois)

    def _mate_alternativo(self, t: Tentativa, depois: chess.Board) -> chess.Move | bool:
        """Num puzzle de mate, o lance vale se o mate continua forçado sem demorar mais que a solução."""
        restantes = t.lances_restantes_do_jogador() - 1
        if restantes < 1 or self.motor is None:
            return False
        try:
            info = self.motor.analisar(depois, LIMITE_STOCKFISH, jogo=f"puzzle-{t.id}", prioridade=PRIORIDADE_PARTIDA)
        except MotorIndisponivel:
            log.warning("Sem o Stockfish para conferir um lance alternativo no puzzle %s", t.puzzle["id"])
            return False
        if not info:
            return False
        nota = info[0]["score"].pov(depois.turn)
        if not nota.is_mate() or nota.mate() >= 0 or -nota.mate() > restantes:
            return False
        t.na_linha = False
        t.linha_motor = list(info[0]["pv"])
        return t.linha_motor[0]

    # ---- Dica e solução --------------------------------------------------------------------------

    def _lance_esperado(self, t: Tentativa) -> chess.Move:
        if t.na_linha:
            return t.solucao[t.feitos]
        # Fora da linha: a linha do Stockfish gravada quando o lance alternativo foi aceito
        # (a resposta do adversário, depois o lance do jogador)
        if len(t.linha_motor) >= 2 and t.board.move_stack[-1] == t.linha_motor[0]:
            return t.linha_motor[1]
        if self.motor is None:
            raise ErroPartida("O motor de xadrez não está disponível para dar a dica.", 503)
        info = self.motor.analisar(t.board, LIMITE_STOCKFISH, jogo=f"puzzle-{t.id}", prioridade=PRIORIDADE_PARTIDA)
        return info[0]["pv"][0]

    def dica(self, tentativa_id: int) -> dict:
        t = self.tentativa(tentativa_id)
        with t.trava:
            if t.terminou:
                raise ErroPartida("Este puzzle já terminou.", 409)
            lance = self._lance_esperado(t)
            t.dica = True
            self._registrar(t)
            peca = t.board.piece_at(lance.from_square)
        return {"casa": chess.square_name(lance.from_square), "peca": chess.piece_name(peca.piece_type)}

    def solucao(self, tentativa_id: int) -> dict:
        """Os lances que faltam (da posição atual, se o jogador está na linha; senão, do começo)."""
        t = self.tentativa(tentativa_id)
        with t.trava:
            if t.terminou:
                raise ErroPartida("Este puzzle já terminou.", 409)
            t.viu_solucao = True
            self._registrar(t)
            reiniciar = not t.na_linha
            if reiniciar:
                t.board = chess.Board(t.puzzle["fen"])
                t.na_linha = True
            faltam = t.solucao[t.feitos:]
            sans = _san_da_linha(t.board, faltam)
            for lance in faltam:
                t.board.push(lance)
            lances = [{"uci": lance.uci(), "san": san} for lance, san in zip(faltam, sans)]
            return {"reiniciar": reiniciar, "lances": lances, "fim": self._terminar(t, concluiu=False)}

    # ---- Resultado -------------------------------------------------------------------------------

    def _registrar(self, t: Tentativa) -> None:
        if t.registro is None:
            t.registro = self.progresso.registrar(t.puzzle, t.modo, t.tema, t.primeira, acertou=not t.errou)

    def _terminar(self, t: Tentativa, concluiu: bool) -> dict:
        self._registrar(t)
        t.terminou = True
        self.progresso.completar(t.registro["id"], t.erros, t.dica, t.viu_solucao, concluiu)
        return self.fim(t)

    def fim(self, t: Tentativa) -> dict:
        p = t.puzzle
        rating = t.registro["rating"] if t.registro else None
        temas = [{**info_do_tema(tema), "descritivo": e_descritivo(tema)} for tema in p["temas"]]
        temas.sort(key=lambda tema: ordem_do_tema(tema["tema"], t.tema))
        return {
            "acertou": not t.errou,
            "erros": t.erros,
            "dica": t.dica,
            "viu_solucao": t.viu_solucao,
            "rating": {
                "antes": round(rating["antes"].valor),
                "depois": round(rating["depois"].valor),
                "diferenca": round(rating["depois"].valor) - round(rating["antes"].valor),
                "provisorio": rating["depois"].provisorio,
            } if rating else None,
            "revisao": t.registro["revisao"] if t.registro else None,
            "puzzle": {
                "id": p["id"],
                "rating": p["rating"],
                "cor": p["cor"],
                "temas": [{"tema": tm["tema"], "nome": tm["nome"], "descricao": tm["descricao"],
                           "descritivo": tm["descritivo"]} for tm in temas],
                "fen_antes": p["fen_antes"],
                "fen": p["fen"],
                "lance_adversario": p["lance_adversario"],
                "solucao": p["solucao"],
                "solucao_san": _san_da_linha(chess.Board(p["fen"]), t.solucao),
            },
            "painel": self.progresso.painel(),
        }

    # ---- Listas -----------------------------------------------------------------------------------

    def por_tema(self) -> list[dict]:
        """Os temas que dá para escolher (sem os descritivos), com quantos puzzles há e a taxa de acerto."""
        quantidades = puzzles.contar_temas(self.arquivo)
        acertos = self.progresso.acertos_por_tema()
        lista = []
        for tema, info in TEMAS.items():
            if e_descritivo(tema) or not quantidades.get(tema):
                continue
            feito = acertos.get(tema, {"tentativas": 0, "acertos": 0})
            lista.append({"tema": tema, "nome": info["nome"], "descricao": info["descricao"], "grupo": info["grupo"],
                          "basico": info["basico"], "quantidade": quantidades[tema], **feito})
        return lista

