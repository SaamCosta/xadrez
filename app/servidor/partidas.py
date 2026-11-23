"""Partidas contra o computador.

O servidor é a autoridade das regras: todo lance do jogador é conferido aqui
(python-chess) antes de valer. Também é ele quem conta o tempo (relogio.py).

Cada lance é gravado na tabela `partidas` (PGN, relógios e ajudas usadas), então
fechar o app no meio não perde nada. As partidas em andamento ficam também na
memória, para responder rápido; uma partida salva é carregada do banco quando
for aberta de novo.
"""

import io
import json
import logging
import random
import sqlite3
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import chess
import chess.pgn

from . import ajudas as aj
from .adversario import nivel as obter_nivel
from .banco import conectar, migrar
from .relogio import Relogio, ler_controle

log = logging.getLogger(__name__)

CORES = {"brancas": chess.WHITE, "pretas": chess.BLACK}
NOME_COR = {chess.WHITE: "brancas", chess.BLACK: "pretas"}
MODOS = ("treino", "livre")
USADAS_ZERO = {"dicas": 0, "desfazer": 0, "avisos": 0, "penduradas": 0, "ameaca": 0}


class ErroPartida(Exception):
    """Pedido que não vale nesta partida (lance ilegal, não é a vez etc.). Vira uma mensagem amigável."""

    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def agora_texto() -> str:
    return datetime.now().isoformat(timespec="seconds")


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
    ("tempo", "computador"): "Seu tempo acabou. Com relógio, é preciso cuidar do tempo também!",
    ("tempo", "jogador"): "O tempo do computador acabou. Vitória no relógio!",
    ("tempo", None): "O tempo acabou, mas o outro lado não tinha peças para dar xeque-mate. "
                     "Pelas regras, isso é empate.",
}

# Valor da tag Termination do PGN (padrão usado por Lichess e Chess.com)
TERMINACAO_PGN = {"tempo": "time forfeit"}

# Partidas importadas (subfase 5.3): o adversário é uma pessoa
TITULOS_IMPORTADA = {"jogador": "Você venceu!", "computador": "O adversário venceu", None: "Empate"}

TEXTOS_FIM_IMPORTADA = {
    ("xeque-mate", "jogador"): "Xeque-mate! O rei do adversário ficou atacado sem nenhuma saída.",
    ("xeque-mate", "computador"): "Xeque-mate: seu rei ficou atacado sem nenhuma saída.",
    ("desistência", "jogador"): "O adversário desistiu.",
    ("desistência", "computador"): "Você desistiu.",
    ("empate combinado", None): "Os dois combinaram o empate.",
    ("tempo", "computador"): "Seu tempo acabou.",
    ("tempo", "jogador"): "O tempo do adversário acabou.",
    ("abandono", "jogador"): "O adversário abandonou a partida (saiu ou não voltou a jogar).",
    ("abandono", "computador"): "Você abandonou a partida (saiu ou não voltou a jogar).",
}

# Partidas entre outras pessoas (8.1, de um arquivo PGN): o texto não fala de "você"
TEXTOS_FIM_DE_OUTROS = {
    "xeque-mate": "Xeque-mate: o rei ficou atacado sem nenhuma saída.",
    "tempo": "O tempo de um dos lados acabou.",
    "abandono": "Um dos lados abandonou a partida.",
}

# Nome de cada site de onde vêm as partidas
# "pgn" (8.1): partidas abertas de um arquivo PGN (do usuário ou de outras pessoas, para estudar)
NOME_ORIGEM = {"app": "este app", "lichess": "Lichess", "chesscom": "Chess.com", "pgn": "arquivo PGN"}
ORIGENS = tuple(NOME_ORIGEM)
# O ritmo que o site dá à partida (speed do Lichess, time_class do Chess.com), em português
NOME_RITMO = {"ultraBullet": "ultrabullet", "bullet": "bullet", "blitz": "blitz", "rapid": "rápida",
              "classical": "clássica", "daily": "diária", "correspondence": "por correspondência"}


def texto_ritmo(ritmo: str | None, base_s: int | None, incremento_s: int | None) -> str:
    """"blitz 3+2", "rápida 10+0", "diária" (sem relógio de partida: dias por lance)."""
    nome = NOME_RITMO.get(ritmo or "", ritmo or "")
    if base_s is None:
        return nome
    minutos = base_s / 60
    relogio = f"{minutos:g}+{incremento_s or 0}" if minutos >= 1 else f"{base_s}s+{incremento_s or 0}"
    return f"{nome} {relogio}".strip()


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


def vitoria_de(cor: chess.Color) -> str:
    return "1-0" if cor == chess.WHITE else "0-1"


def posicao_inicial(fen: str | None) -> chess.Board:
    """O tabuleiro de uma partida nova: a posição inicial normal ou uma posição dada ("Jogar daqui").

    A contagem da regra dos 50 lances recomeça do zero (é uma partida nova); o número do lance continua.
    """
    if not fen:
        return chess.Board()
    try:
        board = chess.Board(fen)
    except ValueError:
        raise ErroPartida("Posição inválida.") from None
    if not board.is_valid():
        raise ErroPartida("Essa posição não é válida pelas regras.")
    board.halfmove_clock = 0
    if fim_pelas_regras(board):
        raise ErroPartida("Essa posição já terminou a partida (xeque-mate, afogamento ou falta de material).")
    return board


# ---- Partida ---------------------------------------------------------------------------

@dataclass
class Partida:
    id: int
    nivel: int | None  # None nas partidas importadas (o adversário é uma pessoa)
    cor_jogador: chess.Color
    modo: str
    board: chess.Board = field(default_factory=chess.Board)
    iniciada_em: str = field(default_factory=agora_texto)
    fim: dict | None = None
    relogio: Relogio | None = None
    ajudas: dict = field(default_factory=dict)  # configuração das ajudas (ver ajudas.py)
    usadas: dict = field(default_factory=lambda: dict(USADAS_ZERO))
    rng: random.Random = field(default_factory=random.Random)
    trava: threading.Lock = field(default_factory=threading.Lock)
    # Contas do Stockfish já feitas nesta partida (ajudas), por posição
    cache: dict = field(default_factory=dict, repr=False)
    # Partida importada (5.3): origem, adversário, ratings, conta, link, ritmo e o PGN original do site
    externa: dict | None = None

    def __post_init__(self):
        if not self.ajudas and self.externa is None:
            self.ajudas = aj.padrao(self.nivel, self.modo)

    @property
    def cor_computador(self) -> chess.Color:
        return not self.cor_jogador

    @property
    def vez_do_jogador(self) -> bool:
        return self.fim is None and self.board.turn == self.cor_jogador

    @property
    def em_andamento(self) -> bool:
        return self.fim is None

    def _vencedor(self, resultado: str) -> str | None:
        if resultado == "1/2-1/2":
            return None
        venceu_brancas = resultado == "1-0"
        return "jogador" if venceu_brancas == (self.cor_jogador == chess.WHITE) else "computador"

    def encerrar(self, resultado: str, motivo: str, terminada_em: str | None = None) -> None:
        vencedor = self._vencedor(resultado)
        if self.relogio:
            self.relogio.parar()
        de_outros = bool(self.externa and self.externa.get("de_outros"))
        if de_outros:
            # Partida entre outras pessoas (8.1): quem venceu pela cor, sem "você"
            texto = TEXTOS_FIM_DE_OUTROS.get(motivo, "") if vencedor else TEXTOS_FIM.get((motivo, None), "")
            titulo = {None: "Empate"}.get(vencedor) or (
                "As brancas venceram" if resultado == "1-0" else "As pretas venceram")
        elif self.externa:
            texto = TEXTOS_FIM_IMPORTADA.get((motivo, vencedor)) or (
                TEXTOS_FIM.get((motivo, None), "") if vencedor is None else "")
            titulo = TITULOS_IMPORTADA[vencedor]
        else:
            texto = TEXTOS_FIM.get((motivo, vencedor), "")
            titulo = TITULOS[vencedor]
        self.fim = {
            "resultado": resultado,
            "motivo": motivo,
            "vencedor": vencedor,
            "titulo": titulo,
            "texto": texto,
            "terminada_em": terminada_em or agora_texto(),
        }

    def conferir_fim(self) -> None:
        fim = fim_pelas_regras(self.board)
        if fim:
            self.encerrar(*fim)

    def conferir_tempo(self) -> bool:
        """Encerra a partida se o tempo de quem está jogando acabou. Devolve True se encerrou agora."""
        relogio = self.relogio
        if self.fim or not relogio or relogio.correndo is None or not relogio.esgotou(relogio.correndo):
            return False
        sem_tempo = relogio.correndo
        relogio.restante_ms[sem_tempo] = 0
        # Quem ficou sem tempo perde, a não ser que o outro lado não tenha como dar mate
        if self.board.has_insufficient_material(not sem_tempo):
            self.encerrar("1/2-1/2", "tempo")
        else:
            self.encerrar(vitoria_de(not sem_tempo), "tempo")
        return True

    def exigir_em_andamento(self) -> None:
        if self.fim is not None:
            raise ErroPartida("Esta partida já terminou.", 409)

    def _empurrar(self, lance: chess.Move) -> None:
        cor = self.board.turn
        plies = len(self.board.move_stack)
        self.board.push(lance)
        if self.relogio:
            self.relogio.apertar(cor, plies)
        self.conferir_fim()

    def jogar_lance_do_jogador(self, uci: str) -> chess.Move | None:
        """Confere e joga o lance. Devolve None se o tempo do jogador já tinha acabado (a partida terminou)."""
        self.exigir_em_andamento()
        if self.board.turn != self.cor_jogador:
            raise ErroPartida("Agora é a vez do computador. Espere ele jogar.", 409)
        try:
            lance = chess.Move.from_uci(uci)
        except (ValueError, TypeError):
            raise ErroPartida("Lance em formato inválido.") from None
        if not self.board.is_legal(lance):
            raise ErroPartida("Esse lance não é permitido pelas regras.")
        if self.conferir_tempo():
            return None
        self._empurrar(lance)
        return lance

    def jogar_lance_do_computador(self, lance: chess.Move) -> bool:
        """Joga o lance do computador. Devolve False se o tempo dele acabou antes (a partida terminou)."""
        self.exigir_em_andamento()
        if self.board.turn != self.cor_computador:
            raise ErroPartida("Agora é a sua vez.", 409)
        if not self.board.is_legal(lance):
            raise RuntimeError(f"O adversário escolheu um lance ilegal: {lance}")
        if self.conferir_tempo():
            return False
        self._empurrar(lance)
        return True

    def desistir(self) -> None:
        self.exigir_em_andamento()
        self.encerrar(vitoria_de(self.cor_computador), "desistência")

    # ---- Ajudas ---------------------------------------------------------------------------

    def exigir_ajuda(self, tipo: str) -> None:
        """Confere se a ajuda pode ser usada agora (modo, nível/ajuste, quantidade e vez)."""
        self.exigir_em_andamento()
        if self.modo != "treino":
            raise ErroPartida("No modo Livre não há ajudas.", 409)
        if tipo == "desfazer" and self.relogio:
            raise ErroPartida("Com relógio, não dá para desfazer lances.", 409)
        valor = self.ajudas[tipo]
        if valor in ("nao", 0):
            raise ErroPartida("Essa ajuda está desligada nesta partida. Dá para ligá-la na engrenagem ⚙.", 409)
        if tipo in ("dicas", "desfazer") and aj.restantes(self.ajudas, self.usadas, tipo) == 0:
            nome = "dicas" if tipo == "dicas" else "desfazer"
            raise ErroPartida(f"Você já usou todas as ajudas de {nome} desta partida.", 409)
        if not self.vez_do_jogador:
            raise ErroPartida("Use as ajudas na sua vez de jogar.", 409)

    def registrar_uso(self, tipo: str) -> None:
        self.usadas[tipo] = self.usadas.get(tipo, 0) + 1

    def ajustar_ajudas(self, config: dict) -> None:
        self.exigir_em_andamento()
        if self.modo != "treino":
            raise ErroPartida("No modo Livre não há ajudas.", 409)
        try:
            self.ajudas = aj.validar(config)
        except ValueError:
            raise ErroPartida("Ajuste de ajudas inválido.") from None

    def desfazer(self) -> None:
        """Volta o último lance do jogador (e a resposta do computador, se houver)."""
        self.exigir_ajuda("desfazer")
        pilha = self.board.move_stack
        # Quantos meios-lances voltar para chegar de novo à vez do jogador, antes do último lance dele
        voltar = 2 if self.board.turn == self.cor_jogador else 1
        if len(pilha) < voltar:
            raise ErroPartida("Ainda não há nenhum lance seu para desfazer.", 409)
        for _ in range(voltar):
            self.board.pop()
        self.registrar_uso("desfazer")

    def resumo_ajudas(self) -> dict:
        if self.externa:
            return {"ativas": False, "config": {}, "padrao": {}, "usadas": {}, "restantes": {},
                    "desfazer_bloqueado": True, "pode_desfazer": False}
        treino = self.modo == "treino"
        return {
            "ativas": treino,
            "config": dict(self.ajudas),
            "padrao": aj.padrao(self.nivel, self.modo),
            "usadas": dict(self.usadas),
            "restantes": {tipo: aj.restantes(self.ajudas, self.usadas, tipo) for tipo in ("dicas", "desfazer")},
            "desfazer_bloqueado": self.relogio is not None,
            "pode_desfazer": treino and self.relogio is None and self.fim is None
                             and aj.restantes(self.ajudas, self.usadas, "desfazer") != 0
                             and len(self.lances_do_jogador()) > 0,
        }

    def lances_do_jogador(self) -> list[chess.Move]:
        primeiro = 0 if self.board.root().turn == self.cor_jogador else 1
        return self.board.move_stack[primeiro::2]

    # ---- Estado e PGN ---------------------------------------------------------------------

    def lances(self) -> list[dict]:
        board = self.board.root()
        lista = []
        for lance in self.board.move_stack:
            lista.append({"uci": lance.uci(), "san": board.san(lance)})
            board.push(lance)
        return lista

    def estado(self) -> dict:
        return {
            "id": self.id,
            "nivel": _nivel_publico(self.nivel),
            "modo": self.modo,
            "origem": self.externa["origem"] if self.externa else "app",
            "adversario": adversario_publico(self.externa, self.nivel),
            "cor_jogador": NOME_COR[self.cor_jogador],
            "iniciada_em": self.iniciada_em,
            "fen_inicial": self.board.root().fen(),
            "fen": self.board.fen(),
            "lances": self.lances(),
            "vez": NOME_COR[self.board.turn],
            "vez_do_jogador": self.vez_do_jogador,
            "xeque": self.board.is_check(),
            "numero_lance": self.board.fullmove_number,
            "relogio": self.relogio.estado() if self.relogio else None,
            "ajudas": self.resumo_ajudas(),
            "fim": self.fim,
        }

    def nome_computador(self) -> str:
        n = obter_nivel(self.nivel)
        return f"Computador nível {n.numero} ({n.nome})"

    def texto_ajudas_usadas(self) -> str:
        if self.modo != "treino":
            return "nenhuma (modo livre)"
        nomes = {"dicas": "dicas", "desfazer": "desfazer", "avisos": "avisos de lance",
                 "penduradas": "peças em perigo", "ameaca": "ameaças"}
        partes = [f"{nomes[t]}: {self.usadas.get(t, 0)}" for t in nomes if self.usadas.get(t, 0)]
        return ", ".join(partes) or "nenhuma"

    def pgn(self) -> str:
        if self.externa:
            return self.externa["pgn"]  # o PGN do site, como veio (com os relógios e as tags de lá)
        jogo = chess.pgn.Game.from_board(self.board)
        h = jogo.headers
        h["Event"] = f"Partida contra o computador ({'Treino' if self.modo == 'treino' else 'Livre'})"
        h["Site"] = "Xadrez (app local)"
        h["Date"] = self.iniciada_em[:10].replace("-", ".")
        h["Round"] = "-"
        voce, computador = "Você", self.nome_computador()
        h["White"], h["Black"] = (voce, computador) if self.cor_jogador == chess.WHITE else (computador, voce)
        h["Result"] = self.fim["resultado"] if self.fim else "*"
        h["TimeControl"] = f"{self.relogio.base_s}+{self.relogio.incremento_s}" if self.relogio else "-"
        h["Nivel"] = str(self.nivel)
        h["Modo"] = self.modo
        h["Ajudas"] = self.texto_ajudas_usadas()
        if self.fim:
            h["Termination"] = TERMINACAO_PGN.get(self.fim["motivo"], "normal")
            h["MotivoFim"] = self.fim["motivo"]
        if self.relogio:
            for no, ms in zip(jogo.mainline(), self.relogio.historico_ms):
                no.set_clock(ms / 1000)
        return str(jogo)


def _nivel_publico(nivel: int | None) -> dict | None:
    if nivel is None:
        return None
    n = obter_nivel(nivel)
    return {"numero": n.numero, "nome": n.nome, "elo": n.elo}


def adversario_publico(externa: dict | None, nivel: int | None) -> dict:
    """Quem jogou contra o usuário, para as telas: o computador (nível) ou uma pessoa (nome e rating)."""
    if not externa:
        n = obter_nivel(nivel) if nivel is not None else None
        return {"humano": False, "nome": f"Computador nível {n.numero} ({n.nome})" if n else "Computador",
                "rating": None, "jogador_rating": None, "site": None, "link": None, "ritmo": None, "conta": None}
    # Numa partida de outras pessoas (8.1), `conta` = o nome das brancas e `nome` = o das pretas
    return {"humano": True, "nome": externa.get("adversario") or "Adversário",
            "rating": externa.get("adversario_rating"), "jogador_rating": externa.get("jogador_rating"),
            "site": NOME_ORIGEM.get(externa["origem"], externa["origem"]), "link": externa.get("link"),
            "ritmo": externa.get("ritmo"), "conta": externa.get("conta"),
            "de_outros": bool(externa.get("de_outros"))}


def _externa_da_linha(linha) -> dict | None:
    if linha["modo"] != "importada":
        return None
    return {"origem": linha["origem"], "adversario": linha["adversario"],
            "adversario_rating": linha["adversario_rating"], "jogador_rating": linha["jogador_rating"],
            "conta": linha["conta"], "link": linha["link"], "ritmo": linha["ritmo"], "pgn": linha["pgn"],
            "de_outros": _de_outros(linha)}


def _de_outros(linha) -> bool:
    """Partida entre outras pessoas, importada de um PGN para estudar (8.1)."""
    try:
        return bool(linha["de_outros"])
    except (IndexError, KeyError):
        return False


def lados_da_partida(linha) -> dict:
    """Quem é quem numa partida (para a análise, as frases e a IA): a cor do jogador e, do adversário, o texto
    que as frases usam ("o computador" ou "o adversário") e se é uma pessoa. `linha`: a linha de `partidas`."""
    cor = chess.BLACK if linha["cor_jogador"] == "pretas" else chess.WHITE
    humano = linha["modo"] == "importada"
    return {"cor": cor, "humano": humano, "adversario": "o adversário" if humano else "o computador",
            "origem": linha["origem"], "nivel": linha["nivel"],
            "adversario_rating": linha["adversario_rating"] if humano else None,
            "jogador_rating": linha["jogador_rating"] if humano else None,
            "ritmo": linha["ritmo"] if humano else None,
            "tempo_base_s": linha["tempo_base_s"], "incremento_s": linha["incremento_s"],
            "de_outros": _de_outros(linha)}


def ler_pgn(pgn: str, fen_inicial: str | None) -> chess.Board:
    """Reconstrói o tabuleiro (com o histórico de lances) a partir do PGN salvo."""
    board = chess.Board(fen_inicial) if fen_inicial else chess.Board()
    jogo = chess.pgn.read_game(io.StringIO(pgn)) if pgn.strip() else None
    if jogo is not None:
        for lance in jogo.mainline_moves():
            board.push(lance)
    return board


# ---- Coleção de partidas (memória + banco) ---------------------------------------------------

FILTROS_RESULTADO = {
    "vitorias": "((resultado = '1-0' AND cor_jogador = 'brancas') OR (resultado = '0-1' AND cor_jogador = 'pretas'))"
                " AND de_outros = 0",
    "derrotas": "((resultado = '0-1' AND cor_jogador = 'brancas') OR (resultado = '1-0' AND cor_jogador = 'pretas'))"
                " AND de_outros = 0",
    "empates": "resultado = '1/2-1/2'",
    "andamento": "resultado = '*'",
}


class Partidas:
    """As partidas contra o computador: as em andamento ficam na memória e tudo é gravado no banco.

    `arquivo=None` usa um banco só na memória (testes).
    """

    def __init__(self, arquivo: Path | None = None, agora: Callable[[], float] = time.monotonic):
        self.arquivo = arquivo
        self.agora = agora
        self._abertas: dict[int, Partida] = {}
        self._trava = threading.Lock()  # protege _abertas e a conexão
        self._conexao: sqlite3.Connection | None = None

    # ---- Banco --------------------------------------------------------------------------

    def _banco(self) -> sqlite3.Connection:
        if self._conexao is None:
            conexao = conectar(self.arquivo or ":memory:", compartilhada=True)
            migrar(conexao)
            self._conexao = conexao
        return self._conexao

    def executar(self, sql: str, parametros: tuple | dict = ()) -> sqlite3.Cursor:
        with self._trava:
            conexao = self._banco()
            with conexao:
                return conexao.execute(sql, parametros)

    def consultar(self, sql: str, parametros: tuple | dict = ()) -> list[sqlite3.Row]:
        with self._trava:
            return self._banco().execute(sql, parametros).fetchall()

    @contextmanager
    def transacao(self) -> Iterator[sqlite3.Connection]:
        """A conexão, travada, numa transação só (vários comandos que valem juntos)."""
        with self._trava:
            conexao = self._banco()
            with conexao:
                yield conexao

    def fechar(self) -> None:
        with self._trava:
            if self._conexao is not None:
                self._conexao.close()
                self._conexao = None

    # ---- Criar, obter e salvar ---------------------------------------------------------------

    def criar(self, nivel: int, cor: str, modo: str, controle: str | None = None,
              rng: random.Random | None = None, fen: str | None = None) -> Partida:
        """Partida nova. `fen` começa de uma posição dada (o "Jogar daqui" da revisão)."""
        try:
            obter_nivel(nivel)
        except ValueError:
            raise ErroPartida("Nível inválido.") from None
        if modo not in MODOS:
            raise ErroPartida("Modo inválido.")
        try:
            tempo = ler_controle(controle)
        except ValueError:
            raise ErroPartida("Controle de tempo inválido.") from None
        rng = rng or random.Random()
        if cor == "sorteio":
            cor = rng.choice(list(CORES))
        if cor not in CORES:
            raise ErroPartida("Cor inválida.")
        board = posicao_inicial(fen)
        self._apagar_vazias()
        relogio = Relogio(*tempo, agora=self.agora) if tempo else None
        partida = Partida(0, nivel, CORES[cor], modo, board=board, relogio=relogio, rng=rng)
        cursor = self.executar(
            "INSERT INTO partidas (iniciada_em, modo, nivel, cor_jogador, tempo_base_s, incremento_s, fen_inicial,"
            " origem) VALUES (?, ?, ?, ?, ?, ?, ?, 'app')",
            (partida.iniciada_em, modo, nivel, cor, tempo[0] if tempo else None, tempo[1] if tempo else None,
             partida.board.fen()),
        )
        partida.id = cursor.lastrowid
        self.salvar(partida)
        with self._trava:
            self._abertas[partida.id] = partida
        return partida

    def _apagar_vazias(self) -> None:
        """Partidas em andamento sem nenhum lance não guardam nada: somem quando outra começa."""
        linhas = self.consultar("SELECT id FROM partidas WHERE resultado = '*' AND lances = 0 AND origem = 'app'")
        for linha in linhas:
            with self._trava:
                aberta = self._abertas.get(linha["id"])
                if aberta is not None and aberta.board.move_stack:
                    continue
                self._abertas.pop(linha["id"], None)
            self.executar("DELETE FROM partidas WHERE id = ? AND lances = 0", (linha["id"],))

    def obter(self, partida_id: int) -> Partida:
        with self._trava:
            partida = self._abertas.get(partida_id)
        if partida is not None:
            return partida
        linhas = self.consultar("SELECT * FROM partidas WHERE id = ? AND ((origem = 'app' AND modo IN ('treino', 'livre'))"
                                " OR modo = 'importada')", (partida_id,))
        if not linhas:
            raise ErroPartida("Partida não encontrada.", 404)
        partida = self._de_linha(linhas[0])
        if partida.em_andamento:
            with self._trava:
                # Outra requisição pode ter carregado a mesma partida ao mesmo tempo
                partida = self._abertas.setdefault(partida_id, partida)
        return partida

    def _de_linha(self, linha: sqlite3.Row) -> Partida:
        board = ler_pgn(linha["pgn"], linha["fen_inicial"])
        relogio = None
        if linha["relogios"]:
            relogio = Relogio.de_json(json.loads(linha["relogios"]), agora=self.agora)
        elif linha["tempo_base_s"]:
            relogio = Relogio(linha["tempo_base_s"], linha["incremento_s"] or 0, agora=self.agora)
        dados_ajudas = json.loads(linha["ajudas"]) if linha["ajudas"] else {}
        externa = _externa_da_linha(linha)
        if externa:
            relogio = None  # o relógio de uma partida importada é o do site (fica nos comentários do PGN)
        partida = Partida(
            linha["id"], linha["nivel"], CORES[linha["cor_jogador"]], linha["modo"], board=board,
            iniciada_em=linha["iniciada_em"], relogio=relogio,
            ajudas=dados_ajudas.get("config") or {}, usadas={**USADAS_ZERO, **dados_ajudas.get("usadas", {})},
            externa=externa,
        )
        if linha["resultado"] != "*":
            partida.encerrar(linha["resultado"], linha["motivo_fim"] or "", linha["terminada_em"])
        elif relogio and len(board.move_stack) >= 2:
            # Continua de onde parou: o tempo de quem tem a vez volta a correr agora
            relogio.correr(board.turn)
        return partida

    def salvar(self, partida: Partida) -> None:
        """Grava o estado atual da partida (chamado depois de cada lance)."""
        fim = partida.fim or {}
        self.executar(
            "UPDATE partidas SET pgn = ?, relogios = ?, ajudas = ?, lances = ?, resultado = ?, motivo_fim = ?,"
            " terminada_em = ?, atualizada_em = ? WHERE id = ?",
            (
                partida.pgn(),
                json.dumps(partida.relogio.para_json()) if partida.relogio else None,
                json.dumps({"config": partida.ajudas, "usadas": partida.usadas}),
                len(partida.board.move_stack),
                fim.get("resultado", "*"),
                fim.get("motivo"),
                fim.get("terminada_em"),
                agora_texto(),
                partida.id,
            ),
        )
        if partida.fim:
            with self._trava:
                self._abertas.pop(partida.id, None)

    def salvar_abertas(self) -> None:
        """Ao fechar o app: grava o tempo que passou nas partidas em andamento."""
        with self._trava:
            abertas = list(self._abertas.values())
        for partida in abertas:
            pegou = partida.trava.acquire(timeout=3)
            try:
                partida.conferir_tempo()
                self.salvar(partida)
            except Exception:
                log.exception("Não foi possível salvar a partida %d ao fechar", partida.id)
            finally:
                if pegou:
                    partida.trava.release()

    # ---- Listas -------------------------------------------------------------------------------

    def listar(self, resultado: str = "", nivel: int | None = None, modo: str = "", limite: int = 500,
               origem: str = "") -> list[dict]:
        """`origem`: "app" (só as jogadas aqui), "lichess", "chesscom" ou "" (todas).
        Os filtros de nível e de modo só existem nas partidas do app."""
        condicoes = ["((origem = 'app' AND modo IN ('treino', 'livre')) OR modo = 'importada')", "lances > 0"]
        parametros: list = []
        if origem:
            if origem not in ORIGENS:
                raise ErroPartida("Filtro de origem inválido.")
            condicoes.append("origem = ?")
            parametros.append(origem)
        if resultado:
            if resultado not in FILTROS_RESULTADO:
                raise ErroPartida("Filtro de resultado inválido.")
            condicoes.append(FILTROS_RESULTADO[resultado])
        if nivel:
            condicoes.append("nivel = ?")
            parametros.append(nivel)
        if modo:
            if modo not in MODOS:
                raise ErroPartida("Filtro de modo inválido.")
            condicoes.append("modo = ?")
            parametros.append(modo)
        linhas = self.consultar(
            f"SELECT id, iniciada_em, terminada_em, modo, nivel, cor_jogador, tempo_base_s, incremento_s, resultado,"
            f" motivo_fim, lances, precisao_brancas, precisao_pretas, origem, adversario, adversario_rating,"
            f" jogador_rating, conta, link, ritmo, de_outros, '' AS pgn FROM partidas"
            f" LEFT JOIN analises_partidas ON analises_partidas.partida_id = partidas.id"
            f" WHERE {' AND '.join(condicoes)} ORDER BY iniciada_em DESC, id DESC LIMIT ?",
            (*parametros, limite),
        )
        return [self._resumo(linha) for linha in linhas]

    def em_andamento(self) -> dict | None:
        """A partida em andamento mais recente (para "Continuar partida em andamento?")."""
        linhas = self.listar(resultado="andamento", limite=1, origem="app")
        return linhas[0] if linhas else None

    @staticmethod
    def _resumo(linha: sqlite3.Row) -> dict:
        cor = CORES[linha["cor_jogador"]]
        resultado = linha["resultado"]
        if resultado == "*":
            vencedor = None
        elif resultado == "1/2-1/2":
            vencedor = "empate"
        else:
            vencedor = "jogador" if (resultado == "1-0") == (cor == chess.WHITE) else "computador"
        base = linha["tempo_base_s"]
        precisao = linha["precisao_brancas"] if cor == chess.WHITE else linha["precisao_pretas"]
        return {
            "id": linha["id"],
            "iniciada_em": linha["iniciada_em"],
            "terminada_em": linha["terminada_em"],
            "modo": linha["modo"],
            "nivel": _nivel_publico(linha["nivel"]),
            "origem": linha["origem"],
            "adversario": adversario_publico(_externa_da_linha(linha), linha["nivel"]),
            "cor_jogador": linha["cor_jogador"],
            "relogio": f"{base // 60}+{linha['incremento_s'] or 0}" if base else None,
            "resultado": resultado,
            "motivo_fim": linha["motivo_fim"],
            "vencedor": vencedor,
            "em_andamento": resultado == "*",
            "de_outros": _de_outros(linha),
            "lances": (linha["lances"] + 1) // 2,
            # Precisão do jogador na análise (subfase 2.1); None = ainda não analisada
            "precisao": round(precisao, 1) if precisao is not None else None,
        }

    # ---- Partidas importadas (subfase 5.3) -------------------------------------------------------

    COLUNAS_IMPORTADA = ("iniciada_em", "terminada_em", "cor_jogador", "tempo_base_s", "incremento_s", "resultado",
                         "motivo_fim", "fen_inicial", "pgn", "lances", "origem", "id_externo", "adversario",
                         "adversario_rating", "jogador_rating", "conta", "link", "ritmo", "de_outros")

    def gravar_importada(self, dados: dict) -> int | None:
        """Grava uma partida importada. Devolve o id novo, ou None se ela já estava no banco
        (o índice único (origem, id_externo) impede a partida repetida)."""
        colunas = self.COLUNAS_IMPORTADA
        cursor = self.executar(
            f"INSERT OR IGNORE INTO partidas (modo, nivel, analisada, atualizada_em, {', '.join(colunas)})"
            f" VALUES ('importada', NULL, 0, ?, {', '.join('?' * len(colunas))})",
            (agora_texto(), *(int(dados.get(c) or 0) if c == "de_outros" else dados.get(c) for c in colunas)),
        )
        return cursor.lastrowid if cursor.rowcount else None

    def ids_externos(self, origem: str, ids: list[str]) -> set[str]:
        """Quais destes ids do site já estão no banco."""
        if not ids:
            return set()
        achados: set[str] = set()
        for inicio in range(0, len(ids), 500):
            parte = ids[inicio:inicio + 500]
            linhas = self.consultar(f"SELECT id_externo FROM partidas WHERE origem = ? AND id_externo IN"
                                    f" ({', '.join('?' * len(parte))})", (origem, *parte))
            achados |= {linha["id_externo"] for linha in linhas}
        return achados

    def lados(self, partida_id: int) -> dict:
        """Quem é quem na partida (ver `lados_da_partida`)."""
        linhas = self.consultar("SELECT * FROM partidas WHERE id = ?", (partida_id,))
        if not linhas:
            raise ErroPartida("Partida não encontrada.", 404)
        return lados_da_partida(linhas[0])

    def para_analise(self, partida_id: int) -> sqlite3.Row:
        """Os dados de uma partida terminada que a análise precisa (PGN, posição inicial e cores)."""
        linhas = self.consultar("SELECT id, pgn, fen_inicial, resultado, lances, cor_jogador FROM partidas WHERE id = ?",
                                (partida_id,))
        if not linhas:
            raise ErroPartida("Partida não encontrada.", 404)
        linha = linhas[0]
        if linha["resultado"] == "*":
            raise ErroPartida("Termine a partida antes de analisá-la.", 409)
        if not linha["lances"]:
            raise ErroPartida("Esta partida não tem lances para analisar.", 409)
        return linha
