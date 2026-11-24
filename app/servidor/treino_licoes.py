"""Fazer as lições (4.1): a trilha com desbloqueio e a condução de cada lição, passo a passo.

O servidor é a autoridade: a tela recebe os passos sem as respostas (licoes.publico) e manda cada
lance e cada escolha para conferir. Cada lição aberta vira uma `Sessao` na memória.

- Trilha: a primeira lição está sempre liberada; cada uma das seguintes é liberada quando a anterior
  é concluída (a ordem atravessa os módulos).
- Estrelas: falhas = erros + dicas usadas. Nenhuma falha = 3 estrelas; até 3 = 2 estrelas; mais = 1.
  Fica gravado o melhor resultado; refazer uma lição nunca tira estrelas.
- exercicio: lance errado conta um erro e devolve o retorno do erro comum (ou um retorno geral); a
  dica vai por degraus (o texto, depois a peça, depois a resposta), e cada degrau conta uma dica.
  Se a resposta dá xeque-mate, qualquer outro mate também vale.
- jogar_ate: o jogador joga contra o Stockfish até cumprir o objetivo. Falhar (afogar, estourar o
  limite de lances, perder material...) conta um erro e a posição recomeça. Depois de duas falhas dá
  para pular o passo, para ninguém ficar preso na trilha.
- quiz: opção errada conta um erro e mostra o porquê; o jogador escolhe de novo.
- puzzle (4.2): alguns puzzles do banco, sorteados pelo tema perto de um rating baixo quando o
  jogador chega ao passo. Lance certo = o da solução ou qualquer xeque-mate; lance errado conta um
  erro; a dica mostra a peça e depois o lance. Estes puzzles NÃO mexem no rating de puzzles nem
  entram na revisão dos erros (o jogador já sabe o tema, e o rating é baixo de propósito): contam só
  para as estrelas da lição. Sem o puzzles.db baixado, o passo vira um aviso e já vem resolvido.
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

from . import adversario, licoes, licoes_professor, puzzles
from .ajudas import material
from .motor import PRIORIDADE_PARTIDA, Motor, MotorIndisponivel
from .partidas import ErroPartida
from .progresso_licoes import ProgressoLicoes
from .sessoes_salvas import SessoesSalvas, impressao

log = logging.getLogger(__name__)

MAXIMO_SESSOES = 20            # lições abertas guardadas na memória
FALHAS_PARA_PULAR = 2          # falhas num "jogar até" antes de aparecer "Pular este passo"
LIMITE_2_ESTRELAS = 3          # até este número de falhas a lição vale 2 estrelas
LIMITE_ADVERSARIO = chess.engine.Limit(time=0.3)
LIMITE_DICA = chess.engine.Limit(depth=14, time=1.0)
TENTATIVAS_PUZZLE_CURTO = 6    # sorteios para achar um puzzle curto (até LANCES_PUZZLE lances do jogador)
LANCES_PUZZLE = 3
RETORNO_PUZZLE = "Não é esse. Olhe de novo para a posição e tente outro lance."
COR = {"brancas": chess.WHITE, "pretas": chess.BLACK}
PECAS = {chess.PAWN: "peão", chess.KNIGHT: "cavalo", chess.BISHOP: "bispo", chess.ROOK: "torre",
         chess.QUEEN: "dama", chess.KING: "rei"}


def estrelas_por(falhas: int) -> int:
    if falhas <= 0:
        return 3
    return 2 if falhas <= LIMITE_2_ESTRELAS else 1


# ---- Objetivos do "jogar até" (contas sem motor) ---------------------------------------------------

def _plural(n: int) -> str:
    return "1 lance" if n == 1 else f"{n} lances"


def _empate(board: chess.Board) -> str | None:
    """O motivo do empate, se a posição é um empate pelas regras."""
    if board.is_stalemate():
        return "afogamento"
    if board.is_insufficient_material():
        return "material"
    if board.is_repetition(3):
        return "repeticao"
    if board.halfmove_clock >= 100:
        return "50 lances"
    return None


TEXTOS_EMPATE = {
    "afogamento": "Afogamento: o rei adversário não está em xeque, mas não tem nenhum lance. Isso é empate! "
                  "Antes de cada lance, confira se ele ainda tem uma casa para ir (ou dê xeque).",
    "material": "Empate: não sobrou material suficiente para dar xeque-mate.",
    "repeticao": "Empate: a mesma posição se repetiu três vezes.",
    "50 lances": "Empate pela regra dos 50 lances.",
}


# "empatar" (4.4): o empate pelas regras é o objetivo cumprido
TEXTOS_EMPATE_CUMPRIDO = {
    "afogamento": "Afogamento! O rei adversário não está em xeque e não tem lance: é empate.",
    "material": "Não sobrou material para dar xeque-mate: é empate.",
    "repeticao": "A mesma posição se repetiu três vezes: é empate.",
    "50 lances": "Empate pela regra dos 50 lances.",
}
# Com a avaliação do Stockfish (finais, 4.4; do ponto de vista do jogador, em centipeões). Medido com o
# Stockfish 19 (0,3 a 0,5 s): rei e peão contra rei e torre e peão contra torre empatados ficam entre -50 e
# +15; perdidos, de -375 para baixo; rei e torre contra rei, ganho, fica perto de +400.
LIMIAR_PERDIDO = 200   # "empatar": daqui para baixo (contra o jogador) a posição está perdida
LIMIAR_GANHO = 300     # "promover": a peça nova foi capturada, mas o jogador continua ganhando
LIMIAR_ESCAPOU = 30    # "promover": até aqui (a favor do jogador) a vitória escapou (virou empate)


def depois_do_jogador(passo: dict, board: chess.Board, lance: chess.Move, lances: int,
                      saldo_inicial: int) -> tuple[str, str] | None:
    """Confere o objetivo logo depois do lance do jogador (já feito em `board`).
    Devolve ("cumpriu" | "falhou", mensagem) ou None, se o jogo continua."""
    tipo, limite = passo["objetivo"]["tipo"], passo["objetivo"]["lances"]
    cor = not board.turn
    if board.is_checkmate():
        return "cumpriu", "Xeque-mate!"
    empate = _empate(board)
    if tipo == "empatar":
        return ("cumpriu", TEXTOS_EMPATE_CUMPRIDO[empate]) if empate else None
    if tipo == "nao_perder":
        if empate:
            return "cumpriu", "A partida terminou empatada e você não perdeu material."
        if material(board, cor) < saldo_inicial:
            return "falhou", "Você ficou com menos material do que tinha no começo. Proteja as peças atacadas!"
        return None
    if empate:
        return "falhou", TEXTOS_EMPATE[empate]
    if tipo == "promover":
        if lance.promotion:
            return None  # vale se a peça nova sobreviver à resposta do adversário
        if not board.pieces(chess.PAWN, cor):
            return "falhou", "Você ficou sem peão para promover."
    if lances >= limite:
        o_que = "dar o xeque-mate" if tipo == "mate" else "promover o peão"
        return "falhou", f"Acabaram os {_plural(limite)} para {o_que}."
    return None


def depois_do_adversario(passo: dict, board: chess.Board, lances: int, saldo_inicial: int,
                         promovida: int | None, avaliacao: int | None = None) -> tuple[str, str] | None:
    """Confere o objetivo depois da resposta do adversário (já feita em `board`).
    `avaliacao` (finais): a nota do Stockfish para a posição, do ponto de vista do jogador (centipeões,
    mate = ±100000), ou None (lições: só as regras)."""
    tipo, limite = passo["objetivo"]["tipo"], passo["objetivo"]["lances"]
    cor = board.turn
    if board.is_checkmate():
        return "falhou", "Você levou xeque-mate."
    empate = _empate(board)
    if tipo == "empatar":
        if empate:
            return "cumpriu", TEXTOS_EMPATE_CUMPRIDO[empate]
        ultimo = board.peek() if board.move_stack else None
        perdido = avaliacao <= -LIMIAR_PERDIDO if avaliacao is not None else bool(ultimo and ultimo.promotion)
        if perdido:
            if ultimo and ultimo.promotion:
                return "falhou", "O peão do computador foi promovido e agora ele vence à força."
            return "falhou", "Com esse lance a posição ficou perdida: agora o computador consegue vencer à força."
        if lances >= limite:
            return "cumpriu", f"Você segurou {_plural(limite)} sem deixar a posição ficar perdida: é empate!"
        return None
    if tipo == "nao_perder":
        if empate:
            return "cumpriu", "A partida terminou empatada e você não perdeu material."
        # Perdeu material e não há como recuperar (uma recaptura, numa troca, ainda deixa continuar)
        seguro = material(board, cor) >= saldo_inicial or _recupera_material(board, saldo_inicial)
        if not seguro:
            return "falhou", "O computador ganhou material e não dá para recuperar. Proteja as peças atacadas!"
        if lances >= limite:
            return "cumpriu", f"Muito bem: {_plural(limite)} sem perder material."
        return None
    if tipo == "promover" and promovida is not None:
        peca = board.piece_at(promovida)
        if peca is not None and peca.color == cor:
            return "cumpriu", "Promoveu! O peão chegou ao outro lado e virou uma peça nova."
        if avaliacao is not None and avaliacao >= LIMIAR_GANHO:
            return "cumpriu", ("Promoveu! O computador deu uma peça pela peça nova, mas você continua com "
                               "material de sobra para vencer.")
        return "falhou", "O peão foi promovido, mas a peça nova foi capturada logo em seguida."
    # Antes do empate: com o último peão capturado, o empate por material seria a mensagem errada
    if tipo == "promover" and not board.pieces(chess.PAWN, cor):
        if avaliacao is not None and avaliacao >= LIMIAR_GANHO:
            # Ex.: na Lucena, a torre adversária captura o peão e é capturada em seguida
            return "cumpriu", ("O computador capturou o seu peão, mas teve de entregar material por ele: você fica "
                               "com o suficiente para vencer, e isso também vale.")
        return "falhou", "Seu peão foi capturado."
    if empate == "material" and board.move_stack:
        capturada = _capturada_no_ultimo_lance(board)
        if capturada is not None:
            artigo = "a" if capturada in (chess.ROOK, chess.QUEEN) else "o"
            return "falhou", (f"O computador capturou {artigo} {PECAS[capturada]}: sem material para dar xeque-mate, "
                              "é empate.")
    if empate:
        return "falhou", TEXTOS_EMPATE[empate]
    # Só no "promover": sem peões, o Stockfish encolhe a avaliação conforme a regra dos 50 lances se aproxima
    # (medido: rei e torre contra rei "virava empate" perto do 46º lance); no "mate", valem as regras
    if tipo == "promover" and avaliacao is not None and abs(avaliacao) < 100_000 and avaliacao <= LIMIAR_ESCAPOU:
        return "falhou", ("A vitória escapou: depois desse lance o computador consegue se defender e a posição "
                          "virou empate.")
    return None


def _capturada_no_ultimo_lance(board: chess.Board) -> int | None:
    """O tipo da peça capturada no último lance (ou None)."""
    ultimo = board.pop()
    try:
        if board.is_en_passant(ultimo):
            return chess.PAWN
        peca = board.piece_at(ultimo.to_square)
        return peca.piece_type if peca else None
    finally:
        board.push(ultimo)


def _recupera_material(board: chess.Board, saldo_inicial: int) -> bool:
    """O jogador tem uma captura que devolve o material (ex.: recapturar numa troca)?"""
    cor = board.turn
    for lance in board.generate_legal_captures():
        board.push(lance)
        saldo = material(board, cor)
        board.pop()
        if saldo >= saldo_inicial:
            return True
    return False


# ---- Sessão ------------------------------------------------------------------------------------------

def tabuleiro_para_json(board: chess.Board | None) -> dict | None:
    """A posição de partida e os lances feitos (o histórico conta: repetição, "lances feitos" do puzzle)."""
    if board is None:
        return None
    return {"fen": board.root().fen(), "lances": [lance.uci() for lance in board.move_stack]}


def tabuleiro_de_json(dados: dict | None) -> chess.Board | None:
    if dados is None:
        return None
    board = chess.Board(dados["fen"])
    for uci in dados["lances"]:
        lance = chess.Move.from_uci(uci)
        if not board.is_legal(lance):
            raise ValueError(f"lance ilegal na sessão salva: {uci}")
        board.push(lance)
    return board


@dataclass
class Sessao:
    id: int
    licao: dict
    passo: int = 0
    erros: int = 0
    dicas: int = 0
    terminou: bool = False
    fim: dict | None = None
    # Estado do passo atual
    resolvido: bool = False
    etapa: int = 0
    board: chess.Board | None = None
    nivel_dica: int = 0
    falhas_passo: int = 0
    lances_jogador: int = 0
    falhou: bool = False
    saldo_inicial: int = 0
    promovida: int | None = None
    # Passo "puzzle": os puzzles sorteados, qual está no tabuleiro e se ele já foi resolvido
    puzzles: list[dict] = field(default_factory=list)
    puzzle_indice: int = 0
    puzzle_feito: bool = False
    trava: threading.Lock = field(default_factory=threading.Lock)

    @property
    def atual(self) -> dict:
        return self.licao["passos"][self.passo]

    # Campos simples gravados como estão (o tabuleiro vai à parte; `promovida` só vale dentro de um lance)
    CAMPOS = ("passo", "erros", "dicas", "resolvido", "etapa", "nivel_dica", "falhas_passo", "lances_jogador",
              "falhou", "saldo_inicial", "puzzles", "puzzle_indice", "puzzle_feito")

    def para_json(self) -> dict:
        return {**{campo: getattr(self, campo) for campo in self.CAMPOS}, "tabuleiro": tabuleiro_para_json(self.board)}

    @classmethod
    def de_json(cls, sessao_id: int, licao: dict, dados: dict) -> "Sessao":
        s = cls(sessao_id, licao)
        for campo in cls.CAMPOS:
            setattr(s, campo, dados[campo])
        if not 0 <= s.passo < len(licao["passos"]):
            raise ValueError("passo fora da lição")
        s.board = tabuleiro_de_json(dados["tabuleiro"])
        return s

    def entrar_no_passo(self) -> None:
        passo = self.atual
        self.resolvido = passo["tipo"] not in licoes.INTERATIVOS
        self.etapa = 0
        self.falhas_passo = 0
        self.puzzles = []
        self.puzzle_indice = 0
        self.puzzle_feito = False
        self.recomecar_posicao()

    def recomecar_posicao(self) -> None:
        passo = self.atual
        self.nivel_dica = 0
        self.lances_jogador = 0
        self.falhou = False
        self.promovida = None
        self.board = chess.Board(passo["fen"]) if passo["tipo"] in ("exercicio", "jogar_ate") else None
        if passo["tipo"] == "jogar_ate":
            self.saldo_inicial = material(self.board, self.board.turn)


class TreinoLicoes:
    def __init__(self, progresso: ProgressoLicoes, motor: Motor | None, pasta: Path = licoes.PASTA,
                 sorteio: random.Random | None = None, arquivo_puzzles: Path | None = None,
                 puzzles_vistos: Callable[[], set[str]] | None = None, sessoes: SessoesSalvas | None = None,
                 importadas: "licoes_professor.LicoesImportadas | None" = None):
        self.progresso = progresso
        self.importadas = importadas                  # as lições dos professores (8.4): ids "prof:<uid>"
        self.sessoes = sessoes                        # as sessões gravadas no banco (7.1); None = só na memória
        self.motor = motor
        self.pasta = pasta
        self.sorteio = sorteio or random.Random()
        self.arquivo_puzzles = arquivo_puzzles        # dados/puzzles.db (pode não existir)
        self.puzzles_vistos = puzzles_vistos          # os puzzles que o jogador já viu na tela de Puzzles
        self._puzzles_usados: set[str] = set()        # os que já apareceram em lições nesta abertura do app
        self._trilha: licoes.Trilha | None = None
        self._sessoes: OrderedDict[int, Sessao] = OrderedDict()
        self._ids = itertools.count(1)
        self._trava = threading.Lock()

    # ---- Trilha ------------------------------------------------------------------------------------

    @property
    def conteudo(self) -> licoes.Trilha:
        if self._trilha is None:
            try:
                self._trilha = licoes.carregar(self.pasta)
            except licoes.ErroConteudo as erro:
                log.error("%s", erro)
                raise ErroPartida("As lições estão com um problema no conteúdo. Os detalhes foram gravados no log.",
                                  500) from erro
        return self._trilha

    def liberada(self, licao_id: str, concluidas: set[str]) -> bool:
        anterior = self.conteudo.anterior(licao_id)
        return anterior is None or anterior in concluidas or licao_id in concluidas

    def trilha(self) -> dict:
        """Os módulos e as lições, com a situação de cada uma (bloqueada, disponível, iniciada, concluída)."""
        conteudo = self.conteudo
        progresso = self.progresso.todos()
        concluidas = {i for i, linha in progresso.items() if linha["status"] == "concluida"}
        modulos = []
        proxima = None
        for modulo in conteudo.modulos:
            itens = []
            for licao_id in modulo["licoes"]:
                licao = conteudo.licoes[licao_id]
                feito = progresso.get(licao_id)
                if licao_id in concluidas:
                    situacao = "concluida"
                elif not self.liberada(licao_id, concluidas):
                    situacao = "bloqueada"
                else:
                    situacao = "iniciada" if feito else "disponivel"
                    proxima = proxima or licao_id
                itens.append({
                    "id": licao_id, "numero": conteudo.ordem.index(licao_id) + 1, "titulo": licao["titulo"],
                    "resumo": licao["resumo"], "passos": len(licao["passos"]), "situacao": situacao,
                    "estrelas": feito["estrelas"] if feito else 0,
                })
            modulos.append({
                "id": modulo["id"], "numero": modulo["numero"], "titulo": modulo["titulo"],
                "descricao": modulo["descricao"], "licoes": itens,
                "concluidas": sum(1 for item in itens if item["situacao"] == "concluida"),
            })
        total = len(conteudo.ordem)
        return {
            "modulos": modulos,
            "proxima": proxima,
            "total": {
                "licoes": total, "concluidas": len(concluidas & set(conteudo.ordem)),
                "estrelas": sum(progresso[i]["estrelas"] for i in conteudo.ordem if i in progresso),
                "estrelas_max": 3 * total,
            },
        }

    # ---- Abrir e avançar -----------------------------------------------------------------------------

    def _da_trilha(self, licao_id: str) -> tuple[dict, dict | None, bool, dict]:
        """A lição da trilha, o progresso dela, se já foi concluída e o que a tela mostra no topo."""
        conteudo = self.conteudo
        licao = conteudo.licoes.get(licao_id)
        if licao is None:
            raise ErroPartida("Lição não encontrada.", 404)
        progresso = self.progresso.todos()
        concluidas = {i for i, linha in progresso.items() if linha["status"] == "concluida"}
        if not self.liberada(licao_id, concluidas):
            anterior = conteudo.licoes[conteudo.anterior(licao_id)]["titulo"]
            raise ErroPartida(f'Esta lição ainda está bloqueada. Conclua antes a lição "{anterior}".', 409)
        modulo = next(m for m in conteudo.modulos if m["id"] == licao["modulo"])
        topo = {"numero": conteudo.ordem.index(licao_id) + 1,
                "modulo": {"numero": modulo["numero"], "titulo": modulo["titulo"]}, "professor": None}
        return licao, progresso.get(licao_id), licao_id in concluidas, topo

    def _do_professor(self, licao_id: str) -> tuple[dict, dict | None, bool, dict]:
        """Uma lição importada de um arquivo do professor (8.4): sem trilha nem desbloqueio."""
        licao = self.importadas.licao(licao_id) if self.importadas else None
        if licao is None:
            raise ErroPartida("Esta lição do professor não está mais aqui. Importe o arquivo de novo.", 404)
        feito = self.importadas.progresso(licao_id)
        topo = {"numero": None, "modulo": None, "professor": {"autor": licao["autor"]}}
        return licao, feito, bool(feito and feito["status"] == "concluida"), topo

    def _iniciar_progresso(self, licao_id: str) -> None:
        if licoes_professor.e_do_professor(licao_id):
            self.importadas.iniciar(licao_id)
        else:
            self.progresso.iniciar(licao_id)

    def esquecer(self, licao_id: str) -> None:
        """Tira da memória as sessões de uma lição (a lição do professor removida)."""
        with self._trava:
            for antiga in [s for s in self._sessoes.values() if s.licao["id"] == licao_id]:
                del self._sessoes[antiga.id]

    def abrir(self, licao_id: str, recomecar: bool = False) -> dict:
        if licoes_professor.e_do_professor(licao_id):
            licao, feito, ja_concluida, topo = self._do_professor(licao_id)
        else:
            licao, feito, ja_concluida, topo = self._da_trilha(licao_id)
        aviso = None
        with self._trava:
            sessao = None if recomecar else next(
                (s for s in reversed(self._sessoes.values()) if s.licao["id"] == licao_id and not s.terminou), None)
            if sessao is None and not recomecar:
                sessao, aviso = self._restaurar(licao)
                if sessao is not None:
                    self._guardar(sessao)
            continuando = sessao is not None and (sessao.passo > 0 or self._comecou_o_passo(sessao))
            if sessao is None:
                for antiga in [s for s in self._sessoes.values() if s.licao["id"] == licao_id]:
                    del self._sessoes[antiga.id]
                sessao = Sessao(next(self._ids), licao)
                self._entrar(sessao)
                self._guardar(sessao)
                self._iniciar_progresso(licao_id)
                self._salvar(sessao)
        return {
            "licao": {
                "id": licao_id, "titulo": licao["titulo"], "resumo": licao["resumo"], **topo,
                "passos": [licoes.publico(passo) for passo in licao["passos"]],
            },
            "continuando": continuando,
            "aviso": aviso,
            "ja_concluida": ja_concluida,
            "estrelas": feito["estrelas"] if feito else 0,
            "estado": self._estado(sessao),
        }

    def sessao(self, sessao_id: int) -> Sessao:
        with self._trava:
            s = self._sessoes.get(sessao_id)
        if s is None:
            raise ErroPartida("Esta lição não está mais aberta. Abra de novo pela trilha.", 404)
        return s

    # ---- Sessões gravadas no banco (7.1) -------------------------------------------------------------

    def _guardar(self, sessao: Sessao) -> None:
        """Na memória (chamado com self._trava)."""
        self._sessoes[sessao.id] = sessao
        while len(self._sessoes) > MAXIMO_SESSOES:
            self._sessoes.popitem(last=False)

    @staticmethod
    def _comecou_o_passo(s: Sessao) -> bool:
        """Já fez alguma coisa na lição (para a tela dizer "continuando")."""
        return bool(s.erros or s.dicas or s.etapa or s.lances_jogador or s.puzzle_indice or s.puzzle_feito
                    or s.falhas_passo)

    def _salvar(self, s: Sessao) -> None:
        """Grava a sessão depois de cada mudança; a lição terminada sai do banco."""
        if self.sessoes is None:
            return
        if s.terminou:
            self.sessoes.apagar("licao", s.licao["id"])
        else:
            self.sessoes.salvar("licao", s.licao["id"], impressao(s.licao), s.para_json())

    def _restaurar(self, licao: dict) -> tuple[Sessao | None, str | None]:
        """A sessão gravada desta lição (depois de fechar e abrir o app), se o conteúdo ainda for o mesmo."""
        if self.sessoes is None:
            return None, None
        salva = self.sessoes.ler("licao", licao["id"])
        if salva is None:
            return None, None
        versao, dados = salva
        if versao != impressao(licao):
            log.info("Lição %s mudou desde a sessão salva: recomeça do início", licao["id"])
            self.sessoes.apagar("licao", licao["id"])
            if licoes_professor.e_do_professor(licao["id"]):
                return None, "O professor mandou uma versão nova desta lição, por isso ela recomeçou do início."
            return None, "Esta lição mudou numa versão nova do app, por isso ela recomeçou do início."
        try:
            return Sessao.de_json(next(self._ids), licao, dados), None
        except (KeyError, TypeError, ValueError, IndexError):
            log.warning("Sessão salva da lição %s não pôde ser lida: recomeça do início", licao["id"], exc_info=True)
            self.sessoes.apagar("licao", licao["id"])
            return None, None

    def _estado(self, s: Sessao) -> dict:
        passo = s.atual
        tipo = passo["tipo"]
        estado = {
            "sessao": s.id, "passo": s.passo, "total": len(s.licao["passos"]), "erros": s.erros, "dicas": s.dicas,
            "resolvido": s.resolvido, "terminou": s.terminou,
            "fen": s.board.fen() if s.board else passo["fen"],
        }
        if tipo == "exercicio":
            estado["etapa"] = s.etapa
            estado["pergunta"] = passo["etapas"][s.etapa]["pergunta"]
            estado["proxima_dica"] = None if s.resolvido else self._degraus(s)[min(s.nivel_dica, 2)]
        if tipo == "puzzle":
            estado["puzzle"] = self._estado_do_puzzle(s)
            if not s.puzzles:   # sem o banco, ou o banco não tem puzzle novo deste tema (a tela diz qual dos dois)
                estado["puzzle"]["banco"] = self.arquivo_puzzles is not None and puzzles.banco_valido(self.arquivo_puzzles)
            estado["pergunta"] = self._pergunta_do_puzzle(s)
        if tipo == "jogar_ate":
            estado["jogo"] = {
                "lances": s.lances_jogador, "limite": passo["objetivo"]["lances"], "falhou": s.falhou,
                "falhas": s.falhas_passo,
                "pode_pular": not s.resolvido and (s.falhas_passo >= FALHAS_PARA_PULAR or not self._ha_motor()),
            }
        return estado

    def avancar(self, sessao_id: int) -> dict:
        s = self.sessao(sessao_id)
        with s.trava:
            if s.terminou:
                return {"estado": self._estado(s), "fim": s.fim}
            if not s.resolvido and s.atual["tipo"] == "puzzle" and s.puzzle_feito:
                # Dentro do passo de puzzles: o próximo puzzle
                s.puzzle_indice += 1
                self._por_puzzle(s)
                self._salvar(s)
                return {"estado": self._estado(s), "fim": None}
            if not s.resolvido:
                raise ErroPartida("Resolva este passo antes de continuar.", 409)
            if s.passo + 1 < len(s.licao["passos"]):
                s.passo += 1
                self._entrar(s)
                self._salvar(s)
                return {"estado": self._estado(s), "fim": None}
            s.terminou = True
            s.fim = self._concluir(s)
            self._salvar(s)
            return {"estado": self._estado(s), "fim": s.fim}

    def _concluir(self, s: Sessao) -> dict:
        licao_id = s.licao["id"]
        estrelas = estrelas_por(s.erros + s.dicas)
        if licoes_professor.e_do_professor(licao_id):
            registro = self.importadas.concluir(licao_id, estrelas)
            return {
                "licao": {"id": licao_id, "titulo": s.licao["titulo"]},
                "estrelas": estrelas, "melhor": registro["melhor"], "estrelas_antes": registro["estrelas_antes"],
                "primeira_vez": registro["primeira_vez"], "erros": s.erros, "dicas": s.dicas,
                "proxima": None, "modulo": None, "professor": {"autor": s.licao["autor"]},
            }
        conteudo = self.conteudo
        registro = self.progresso.concluir(licao_id, estrelas)
        proxima_id = conteudo.proxima(licao_id)
        proxima = conteudo.licoes[proxima_id] if proxima_id else None
        modulo = next(m for m in conteudo.modulos if m["id"] == s.licao["modulo"])
        return {
            "licao": {"id": licao_id, "titulo": s.licao["titulo"]},
            "estrelas": estrelas, "melhor": registro["melhor"], "estrelas_antes": registro["estrelas_antes"],
            "primeira_vez": registro["primeira_vez"], "erros": s.erros, "dicas": s.dicas,
            "proxima": {"id": proxima_id, "titulo": proxima["titulo"]} if proxima else None,
            "modulo": {"numero": modulo["numero"], "titulo": modulo["titulo"],
                       "concluido": modulo["licoes"][-1] == licao_id},
        }

    # ---- Lances ------------------------------------------------------------------------------------------

    def _lance_legal(self, s: Sessao, uci: str) -> chess.Move:
        try:
            lance = chess.Move.from_uci(uci)
        except (ValueError, TypeError):
            raise ErroPartida("Lance em formato inválido.") from None
        if s.board is None or not s.board.is_legal(lance):
            raise ErroPartida("Esse lance não é permitido pelas regras.")
        return lance

    def lance(self, sessao_id: int, uci: str) -> dict:
        s = self.sessao(sessao_id)
        with s.trava:
            tipo = s.atual["tipo"]
            if s.terminou or s.resolvido or s.puzzle_feito or tipo not in ("exercicio", "jogar_ate", "puzzle"):
                raise ErroPartida("Este passo não está esperando um lance.", 409)
            lance = self._lance_legal(s, uci)
            if tipo == "exercicio":
                resposta = self._lance_do_exercicio(s, lance)
            elif tipo == "puzzle":
                resposta = self._lance_do_puzzle(s, lance)
            else:
                resposta = self._lance_do_jogo(s, lance)
            self._salvar(s)
            return resposta

    def _lance_do_exercicio(self, s: Sessao, lance: chess.Move, mostrado: bool = False) -> dict:
        etapa = s.atual["etapas"][s.etapa]
        uci = lance.uci()
        san = s.board.san(lance)
        depois = s.board.copy(stack=False)
        depois.push(lance)
        certo = uci in etapa["respostas"] or (etapa["aceita_mate"] and depois.is_checkmate())
        if not certo:
            s.erros += 1
            retorno = etapa["erros"].get(uci) or etapa["retorno_errado"]
            return {"certo": False, "uci": uci, "san": san, "retorno": retorno, "resposta": None,
                    "estado": self._estado(s)}
        s.board.push(lance)
        s.nivel_dica = 0
        resposta = None
        if s.etapa + 1 < len(s.atual["etapas"]) and not s.board.is_game_over() and uci in etapa["respostas"]:
            resposta = etapa["adversario"]
            s.board.push_uci(resposta["uci"])
            s.etapa += 1
        else:
            s.resolvido = True
        return {"certo": True, "uci": uci, "san": san, "retorno": etapa["acerto"], "resposta": resposta,
                "mostrado": mostrado, "estado": self._estado(s)}

    # ---- Puzzles do banco (4.2) ------------------------------------------------------------------------

    def _entrar(self, s: Sessao) -> None:
        s.entrar_no_passo()
        if s.atual["tipo"] == "puzzle":
            self._sortear_puzzles(s)

    def _sortear_puzzles(self, s: Sessao) -> None:
        """Sorteia os puzzles do passo (tema e rating do conteúdo), sem repetir os que o jogador já viu.
        Sem o banco (ou sem puzzles do tema), o passo já vem resolvido: a tela mostra um aviso."""
        passo = s.atual
        escolhidos: list[dict] = []
        if self.arquivo_puzzles is not None and passo["tema"] and puzzles.banco_valido(self.arquivo_puzzles):
            vistos = set(self.puzzles_vistos()) if self.puzzles_vistos else set()
            vistos |= self._puzzles_usados
            for _ in range(passo["quantidade"]):
                puzzle = self._sortear_um(passo, vistos)
                if puzzle is None:
                    break
                escolhidos.append(puzzle)
                vistos.add(puzzle["id"])
        s.puzzles = escolhidos
        if not escolhidos:
            s.resolvido = True
            return
        self._puzzles_usados.update(puzzle["id"] for puzzle in escolhidos)
        self._por_puzzle(s)

    def _sortear_um(self, passo: dict, vistos: set[str]) -> dict | None:
        """Um puzzle novo do tema, de preferência curto (os longos cansam no meio de uma lição)."""
        reserva = None
        for _ in range(TENTATIVAS_PUZZLE_CURTO):
            puzzle_id = puzzles.escolher(self.arquivo_puzzles, passo["rating"], vistos, passo["tema"]["tema"],
                                         self.sorteio)
            puzzle = puzzles.ler_puzzle(self.arquivo_puzzles, puzzle_id) if puzzle_id else None
            if puzzle is None or puzzle["id"] in vistos:
                break  # não há puzzle novo deste tema
            if puzzle["lances_jogador"] <= LANCES_PUZZLE:
                return puzzle
            reserva = reserva or puzzle
        return reserva

    @staticmethod
    def _por_puzzle(s: Sessao) -> None:
        """Põe no tabuleiro o puzzle da vez (já depois do lance do adversário)."""
        s.puzzle_feito = False
        s.nivel_dica = 0
        s.board = chess.Board(s.puzzles[s.puzzle_indice]["fen"])

    @staticmethod
    def _estado_do_puzzle(s: Sessao) -> dict:
        if not s.puzzles:
            return {"disponivel": False, "total": 0}
        p = s.puzzles[s.puzzle_indice]
        antes = chess.Board(p["fen_antes"])
        return {
            "disponivel": True, "indice": s.puzzle_indice, "total": len(s.puzzles), "feito": s.puzzle_feito,
            "id": p["id"], "rating": p["rating"], "cor": p["cor"], "fen": p["fen"], "fen_antes": p["fen_antes"],
            "lance_adversario": p["lance_adversario"],
            "lance_adversario_san": antes.san(chess.Move.from_uci(p["lance_adversario"])),
            "lances_feitos": len(s.board.move_stack),
        }

    @staticmethod
    def _pergunta_do_puzzle(s: Sessao) -> str:
        if not s.puzzles:
            return ""
        p = s.puzzles[s.puzzle_indice]
        return f"Puzzle {s.puzzle_indice + 1} de {len(s.puzzles)}: ache o melhor lance para as {p['cor']}."

    def _lance_do_puzzle(self, s: Sessao, lance: chess.Move, mostrado: bool = False) -> dict:
        solucao = s.puzzles[s.puzzle_indice]["solucao"]
        feitos = len(s.board.move_stack)
        uci = lance.uci()
        san = s.board.san(lance)
        depois = s.board.copy(stack=False)
        depois.push(lance)
        if not (depois.is_checkmate() or uci == solucao[feitos]):
            s.erros += 1
            return {"certo": False, "uci": uci, "san": san, "retorno": RETORNO_PUZZLE, "resposta": None,
                    "estado": self._estado(s)}
        s.board.push(lance)
        s.nivel_dica = 0
        resposta = None
        retorno = ""
        if not s.board.is_checkmate() and feitos + 1 < len(solucao):
            lance_adversario = chess.Move.from_uci(solucao[feitos + 1])
            resposta = {"uci": lance_adversario.uci(), "san": s.board.san(lance_adversario)}
            s.board.push(lance_adversario)
        else:
            s.puzzle_feito = True
            falta = len(s.puzzles) - s.puzzle_indice - 1
            if falta == 0:
                s.resolvido = True
            retorno = "Puzzle resolvido!" if falta == 0 else "Puzzle resolvido! Aperte “Próximo puzzle”."
        return {"certo": True, "uci": uci, "san": san, "retorno": retorno, "resposta": resposta,
                "mostrado": mostrado, "estado": self._estado(s)}

    def _dica_do_puzzle(self, s: Sessao) -> dict:
        """Dois degraus: a peça a mover e, depois, o lance (feito pelo servidor)."""
        solucao = s.puzzles[s.puzzle_indice]["solucao"]
        lance = chess.Move.from_uci(solucao[len(s.board.move_stack)])
        s.dicas += 1
        if s.nivel_dica >= 1:
            return {"tipo": "resposta", **self._lance_do_puzzle(s, lance, mostrado=True)}
        s.nivel_dica += 1
        peca = s.board.piece_at(lance.from_square)
        return {"tipo": "casa", "casa": chess.square_name(lance.from_square), "peca": PECAS[peca.piece_type],
                "estado": self._estado(s)}

    def _lance_do_jogo(self, s: Sessao, lance: chess.Move) -> dict:
        if s.falhou:
            raise ErroPartida("Esta tentativa já terminou. Recomece a posição.", 409)
        passo = s.atual
        san = s.board.san(lance)
        s.board.push(lance)
        s.lances_jogador += 1
        if lance.promotion:
            s.promovida = lance.to_square
        resultado = depois_do_jogador(passo, s.board, lance, s.lances_jogador, s.saldo_inicial)
        resposta = None
        if resultado is None:
            try:
                lance_adversario = self._lance_do_adversario(s)
            except MotorIndisponivel:
                s.board.pop()
                s.lances_jogador -= 1
                s.promovida = None
                raise
            resposta = {"uci": lance_adversario.uci(), "san": s.board.san(lance_adversario)}
            s.board.push(lance_adversario)
            resultado = depois_do_adversario(passo, s.board, s.lances_jogador, s.saldo_inicial, s.promovida)
            s.promovida = None
        situacao, mensagem = resultado or ("continua", "")
        if situacao == "cumpriu":
            s.resolvido = True
            mensagem = f"{mensagem} {passo['acerto']}".strip()
        elif situacao == "falhou":
            s.falhou = True
            s.erros += 1
            s.falhas_passo += 1
        return {"uci": lance.uci(), "san": san, "resposta": resposta, "situacao": situacao, "mensagem": mensagem,
                "estado": self._estado(s)}

    def _ha_motor(self) -> bool:
        return self.motor is not None and self.motor.disponivel

    def _lance_do_adversario(self, s: Sessao) -> chess.Move:
        if self.motor is None:
            raise MotorIndisponivel("O Stockfish não foi encontrado. Rode o instalar.bat.")
        jogo = f"licao-{s.id}-{s.passo}"
        quem = s.atual["adversario"]
        if quem == "forte":
            return self.motor.jogar(s.board, LIMITE_ADVERSARIO, jogo=jogo)
        return adversario.escolher_lance(self.motor, s.board, quem, self.sorteio, jogo=jogo).lance

    def reiniciar(self, sessao_id: int) -> dict:
        """Recomeça a posição de um "jogar até" (depois de falhar, ou porque o jogador quis)."""
        s = self.sessao(sessao_id)
        with s.trava:
            if s.terminou or s.resolvido or s.atual["tipo"] != "jogar_ate":
                raise ErroPartida("Este passo não pode ser recomeçado.", 409)
            s.recomecar_posicao()
            self._salvar(s)
            return {"estado": self._estado(s)}

    def pular(self, sessao_id: int) -> dict:
        """Passa adiante um "jogar até" depois de algumas falhas (as falhas já contaram como erros)."""
        s = self.sessao(sessao_id)
        with s.trava:
            if s.terminou or s.resolvido or s.atual["tipo"] != "jogar_ate":
                raise ErroPartida("Este passo não pode ser pulado.", 409)
            if s.falhas_passo < FALHAS_PARA_PULAR and self._ha_motor():
                raise ErroPartida("Tente mais um pouco antes de pular este passo.", 409)
            s.resolvido = True
            self._salvar(s)
            return {"estado": self._estado(s)}

    # ---- Quiz ------------------------------------------------------------------------------------------

    def quiz(self, sessao_id: int, opcao: int) -> dict:
        s = self.sessao(sessao_id)
        with s.trava:
            passo = s.atual
            if s.terminou or s.resolvido or passo["tipo"] != "quiz":
                raise ErroPartida("Este passo não está esperando uma resposta.", 409)
            if not 0 <= opcao < len(passo["opcoes"]):
                raise ErroPartida("Opção desconhecida.")
            escolha = passo["opcoes"][opcao]
            if escolha["certa"]:
                s.resolvido = True
            else:
                s.erros += 1
            self._salvar(s)
            return {"opcao": opcao, "certa": escolha["certa"], "retorno": escolha["retorno"],
                    "estado": self._estado(s)}

    # ---- Dica ------------------------------------------------------------------------------------------

    def _degraus(self, s: Sessao) -> list[str]:
        """Os degraus da dica de um exercício: o texto (se houver), a peça e, por fim, a resposta."""
        etapa = s.atual["etapas"][s.etapa]
        return (["texto"] if etapa["dica"] else []) + ["casa", "resposta", "resposta"]

    def dica(self, sessao_id: int) -> dict:
        s = self.sessao(sessao_id)
        with s.trava:
            tipo = s.atual["tipo"]
            if s.terminou or s.resolvido or s.falhou or s.puzzle_feito \
                    or tipo not in ("exercicio", "jogar_ate", "puzzle"):
                raise ErroPartida("Não há dica para este passo agora.", 409)
            if tipo == "exercicio":
                resposta = self._dica_do_exercicio(s)
            elif tipo == "puzzle":
                resposta = self._dica_do_puzzle(s)
            else:
                resposta = self._dica_do_jogo(s)
            self._salvar(s)
            return resposta

    @staticmethod
    def _resposta_modelo(s: Sessao) -> chess.Move:
        """A resposta que a dica mostra: a primeira da lista que existe na posição ou, se o jogador
        chegou aqui por outro caminho, um lance que dá mate."""
        etapa = s.atual["etapas"][s.etapa]
        for uci in etapa["respostas"]:
            lance = chess.Move.from_uci(uci)
            if s.board.is_legal(lance):
                return lance
        for lance in s.board.legal_moves:
            if s.board.gives_check(lance):
                s.board.push(lance)
                mate = s.board.is_checkmate()
                s.board.pop()
                if mate:
                    return lance
        raise ErroPartida("Não há dica para este passo agora.", 409)

    def _dica_do_exercicio(self, s: Sessao) -> dict:
        etapa = s.atual["etapas"][s.etapa]
        degrau = self._degraus(s)[min(s.nivel_dica, 2)]
        lance = self._resposta_modelo(s)
        s.dicas += 1
        if degrau == "resposta":
            return {"tipo": "resposta", **self._lance_do_exercicio(s, lance, mostrado=True)}
        s.nivel_dica += 1
        if degrau == "texto":
            return {"tipo": "texto", "texto": etapa["dica"], "estado": self._estado(s)}
        peca = s.board.piece_at(lance.from_square)
        return {"tipo": "casa", "casa": chess.square_name(lance.from_square), "peca": PECAS[peca.piece_type],
                "estado": self._estado(s)}

    def _dica_do_jogo(self, s: Sessao) -> dict:
        passo = s.atual
        if passo["dica"] and s.nivel_dica == 0:
            s.nivel_dica = 1
            s.dicas += 1
            return {"tipo": "texto", "texto": passo["dica"], "estado": self._estado(s)}
        if self.motor is None:
            raise MotorIndisponivel("O Stockfish não foi encontrado. Rode o instalar.bat.")
        info = self.motor.analisar(s.board, LIMITE_DICA, jogo=f"licao-{s.id}-{s.passo}",
                                   prioridade=PRIORIDADE_PARTIDA)
        lance = info[0]["pv"][0]
        s.nivel_dica += 1
        s.dicas += 1
        peca = s.board.piece_at(lance.from_square)
        return {"tipo": "lance", "de": chess.square_name(lance.from_square), "para": chess.square_name(lance.to_square),
                "peca": PECAS[peca.piece_type], "estado": self._estado(s)}
