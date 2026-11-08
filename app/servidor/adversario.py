"""O adversário: escolhe o lance do computador conforme o nível (1 a 8).

Níveis 1 a 7 ("erra como gente"; o 7 quase não erra):
1. Nos primeiros lances, joga uma abertura comum do livro (livro.py).
2. Pede ao Stockfish os N melhores lances (MultiPV), com profundidade limitada.
3. Converte a avaliação de cada lance em chance de vitória (win%) e calcula
   quanto cada um perde em relação ao melhor.
4. Cegueira tática (níveis 1 a 3): às vezes não percebe que uma peça sua está
   atacada (e não a defende) ou não enxerga uma captura que ganha material.
5. Sorteia o lance por softmax: quanto mais baixo o nível, maior a temperatura
   e mais o sorteio aceita lances piores. O sorteio é por faixas de perda, para
   que o tamanho do erro não dependa de quantos lances ruins existem na posição.
6. Numa posição totalmente ganha, não joga fora a vitória num lance só.

Nível 8: o Stockfish com força total e pouco tempo por lance. O campo uci_elo permite
limitar a força dele (UCI_LimitStrength + UCI_Elo), mas com pouco tempo por lance esse
limite deixa o motor mais fraco que os níveis humanos altos; por isso não é usado.

Todos os parâmetros ficam na tabela NIVEIS.
"""

import math
import random
from dataclasses import dataclass

import chess
import chess.engine

from .livro import lance_do_livro
from .motor import Motor


@dataclass(frozen=True)
class Nivel:
    numero: int
    nome: str
    elo: str
    descricao: str
    # Níveis 1 a 7 (adversário humano)
    profundidade: int = 0  # profundidade da busca do Stockfish
    multipv: int = 1  # quantos lances candidatos o Stockfish devolve
    temperatura: float = 0.0  # em pontos de win%: maior = escolha mais aleatória
    perda_maxima: float = 100.0  # candidatos que perdem mais que isso (win%) nem são considerados
    p_ignora_ameaca: float = 0.0  # chance de não ver que uma peça sua está atacada
    p_ignora_captura: float = 0.0  # chance de não ver uma captura que ganha material
    cegueira_ate: int = 0  # maior peça que a cegueira alcança (1 peão, 3 cavalo/bispo, 5 torre, 9 dama)
    livro_plies: int = 0  # até quantos meios-lances usa o livro de aberturas
    # Nível 8 (o próprio Stockfish): tempo por lance e, se houver, o limite de força
    tempo_motor: float = 0.0
    uci_elo: int | None = None  # None = força total


NIVEIS: dict[int, Nivel] = {n.numero: n for n in [
    Nivel(1, "Iniciante", "~400", "Erra muito e às vezes deixa peças de graça. Bom para reaprender.",
          profundidade=5, multipv=40, temperatura=16, perda_maxima=100,
          p_ignora_ameaca=0.6, p_ignora_captura=0.5, cegueira_ate=9, livro_plies=4),
    Nivel(2, "Novato", "~700", "Ainda erra bastante, mas quase sempre pega peças soltas.",
          profundidade=5, multipv=30, temperatura=11, perda_maxima=70,
          p_ignora_ameaca=0.45, p_ignora_captura=0.1, cegueira_ate=5, livro_plies=6),
    Nivel(3, "Aprendiz", "~1000", "Comete erros médios, mas raramente entrega uma peça grande.",
          profundidade=6, multipv=16, temperatura=8, perda_maxima=50,
          p_ignora_ameaca=0.25, p_ignora_captura=0.06, cegueira_ate=3, livro_plies=8),
    # Busca rasa de propósito: enxerga pouco à frente e cai em táticas de dois lances
    Nivel(4, "Casual", "~1200", "Joga com lógica, mas cai em táticas de dois lances.",
          profundidade=4, multipv=10, temperatura=5.5, perda_maxima=35, livro_plies=10),
    Nivel(5, "Clube", "~1400", "Poucos erros grandes; ainda erra em táticas mais longas.",
          profundidade=6, multipv=6, temperatura=3.5, perda_maxima=22, livro_plies=10),
    Nivel(6, "Forte", "~1600", "Sólido. Erra raramente.",
          profundidade=8, multipv=5, temperatura=2.3, perda_maxima=14, livro_plies=12),
    # O UCI_Elo do Stockfish, com pouco tempo por lance, ficou mais fraco que o nível 6 (ver ROADMAP, seção 4)
    Nivel(7, "Expert", "~1900", "Joga muito bem e quase não erra. Exige atenção o tempo todo.",
          profundidade=12, multipv=4, temperatura=1.0, perda_maxima=8, livro_plies=12),
    Nivel(8, "Mestre", "~2300+", "O Stockfish com força total. Para quando quiser um desafio de verdade.",
          tempo_motor=1.0),
]}

VALORES = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9, chess.KING: 0}
MATE_CP = 10_000  # um mate vale isto em centipeões
POSICAO_GANHA = 85.0  # win% a partir do qual o bot não aceita jogar a vitória fora
MINIMO_GANHA = 65.0  # numa posição ganha, nunca escolhe um lance que deixe a chance abaixo disso
LARGURA_FAIXA = 2.5  # pontos de win% de cada faixa do sorteio
EMPATE_LANCE_MINIMO = 20  # o bot só aceita empate depois deste lance
EMPATE_CP_MAXIMO = 50  # aceita se a avaliação (do lado dele) for no máximo isto


@dataclass
class Candidato:
    lance: chess.Move
    cp: int  # avaliação depois do lance, do ponto de vista de quem joga

    @property
    def win(self) -> float:
        return win_pct(self.cp)


@dataclass
class Escolha:
    lance: chess.Move
    origem: str  # "livro", "motor" ou "unico"
    pensar_s: float  # tempo de "pensamento" total, para parecer natural
    cegueira: str | None = None  # "ameaca" ou "captura" quando o bot "não viu" algo


def win_pct(cp: float) -> float:
    """Chance de vitória (0 a 100) a partir da avaliação em centipeões (fórmula do Lichess)."""
    return 50 + 50 * (2 / (1 + math.exp(-0.00368208 * cp)) - 1)


def nivel(numero: int) -> Nivel:
    if numero not in NIVEIS:
        raise ValueError(f"Nível inválido: {numero}")
    return NIVEIS[numero]


# ---- Percepção tática -----------------------------------------------------------

def _valor(peca: chess.Piece | None) -> int:
    return VALORES[peca.piece_type] if peca else 0


def pecas_penduradas(board: chess.Board, cor: chess.Color) -> dict[chess.Square, int]:
    """Peças de `cor` que o adversário pode ganhar: atacadas e sem defesa, ou atacadas por peça menor.

    Devolve {casa: material que se perde}. É uma conta simples, de iniciante (ignora cravadas).
    """
    penduradas = {}
    for casa, peca in board.piece_map().items():
        if peca.color != cor or peca.piece_type == chess.KING:
            continue
        atacantes = board.attackers(not cor, casa)
        if not atacantes:
            continue
        valor = VALORES[peca.piece_type]
        if not board.attackers(cor, casa):
            penduradas[casa] = valor
            continue
        menor_atacante = min(_valor(board.piece_at(a)) or 100 for a in atacantes)  # o rei não troca
        if menor_atacante < valor:
            penduradas[casa] = valor - menor_atacante
    return penduradas


def capturas_vantajosas(board: chess.Board) -> dict[chess.Move, int]:
    """Capturas legais que ganham material na hora: peça sem defesa ou peça maior que a que captura."""
    ganhos = {}
    adversario = not board.turn
    for lance in board.legal_moves:
        if not board.is_capture(lance):
            continue
        vitima = chess.PAWN if board.is_en_passant(lance) else board.piece_type_at(lance.to_square)
        valor_vitima = VALORES[vitima]
        valor_atacante = _valor(board.piece_at(lance.from_square))
        defendida = bool(board.attackers(adversario, lance.to_square))
        if not defendida:
            ganhos[lance] = valor_vitima
        elif valor_vitima > valor_atacante:
            ganhos[lance] = valor_vitima - valor_atacante
    return ganhos


# ---- Escolha do lance -------------------------------------------------------------

def analisar_candidatos(motor: Motor, board: chess.Board, n: Nivel, jogo: object = None) -> list[Candidato]:
    """Os melhores lances segundo o Stockfish, na profundidade do nível (o melhor primeiro)."""
    total = board.legal_moves.count()
    infos = motor.analisar(board, chess.engine.Limit(depth=n.profundidade), multipv=min(n.multipv, total),
                           jogo=jogo)
    candidatos = []
    vistos = set()
    for info in infos:
        lance = info["pv"][0]
        if lance in vistos:
            continue
        vistos.add(lance)
        cp = info["score"].pov(board.turn).score(mate_score=MATE_CP)
        candidatos.append(Candidato(lance, cp))
    candidatos.sort(key=lambda c: c.cp, reverse=True)
    return candidatos


def escolher_entre(candidatos: list[Candidato], board: chess.Board, n: Nivel,
                   rng: random.Random) -> tuple[chess.Move, str | None]:
    """Sorteia um lance entre os candidatos, imitando os erros de uma pessoa do nível.

    Devolve o lance e o tipo de cegueira aplicada ("ameaca", "captura" ou None).
    """
    if len(candidatos) == 1:
        return candidatos[0].lance, None
    melhor_real = max(c.win for c in candidatos)
    ganha = melhor_real >= POSICAO_GANHA
    temperatura = n.temperatura * (0.5 if ganha else 1.0)
    cegueira = None

    # Percepção: quanto o bot "acha" que cada lance vale (em centipeões)
    percebido = {c.lance: c.cp for c in candidatos}
    opcoes = list(candidatos)

    # Não enxerga uma captura que ganharia material
    if n.p_ignora_captura and rng.random() < n.p_ignora_captura:
        capturas = {
            lance for lance in capturas_vantajosas(board)
            if _valor(board.piece_at(lance.to_square)) <= n.cegueira_ate
        }
        restantes = [c for c in opcoes if c.lance not in capturas]
        if restantes and len(restantes) < len(opcoes):
            opcoes = restantes
            cegueira = "captura"

    # Não percebe que uma peça sua está atacada: perder essa peça "não existe" para ele
    if n.p_ignora_ameaca and rng.random() < n.p_ignora_ameaca:
        ameacadas = [
            casa for casa in pecas_penduradas(board, board.turn)
            if _valor(board.piece_at(casa)) <= n.cegueira_ate
        ]
        if ameacadas:
            cegueira = cegueira or "ameaca"
            for c in opcoes:
                depois = board.copy(stack=False)
                depois.push(c.lance)
                ainda = pecas_penduradas(depois, board.turn)
                ignorado = sum(
                    _valor(board.piece_at(casa)) for casa in ameacadas
                    if casa in ainda and depois.piece_at(casa) == board.piece_at(casa)
                )
                percebido[c.lance] = c.cp + 100 * ignorado

    # Numa posição ganha, não joga a vitória fora num lance só
    if ganha:
        seguros = [c for c in opcoes if c.win >= MINIMO_GANHA]
        opcoes = seguros or opcoes

    wins = {c.lance: win_pct(percebido[c.lance]) for c in opcoes}
    melhor = max(wins.values())
    perdas = {lance: melhor - w for lance, w in wins.items()}
    opcoes = [c for c in opcoes if perdas[c.lance] <= n.perda_maxima] or opcoes
    if temperatura <= 0:
        return min(opcoes, key=lambda c: perdas[c.lance]).lance, cegueira
    # Softmax por faixas de perda: sorteia a faixa e depois um lance dentro dela.
    # Assim, ter muitos lances ruins na posição não aumenta a chance de jogar um deles.
    faixas: dict[int, list[Candidato]] = {}
    for c in opcoes:
        faixas.setdefault(int(perdas[c.lance] // LARGURA_FAIXA), []).append(c)
    indices = sorted(faixas)
    pesos = [math.exp(-indice * LARGURA_FAIXA / temperatura) for indice in indices]
    faixa = faixas[rng.choices(indices, weights=pesos)[0]]
    return rng.choice(faixa).lance, cegueira


def tempo_de_pensar(rng: random.Random, origem: str) -> float:
    """Tempo total que o bot "pensa" antes de jogar, entre 0,5 e 2,5 s."""
    if origem == "unico":
        return rng.uniform(0.5, 0.9)
    if origem == "livro":
        return rng.uniform(0.5, 1.3)
    return rng.uniform(0.8, 2.5)


def escolher_lance(motor: Motor, board: chess.Board, numero: int, rng: random.Random,
                   jogo: object = None, tempo_max_s: float | None = None) -> Escolha:
    """O lance do computador na posição, conforme o nível. `jogo` identifica a partida (ver Motor.analisar).

    `tempo_max_s` (com relógio) limita o tempo de busca do nível 8, para ele não perder por tempo.
    """
    n = nivel(numero)
    legais = list(board.legal_moves)
    if not legais:
        raise ValueError("A partida já terminou: não há lances legais.")
    if len(legais) == 1:
        return Escolha(legais[0], "unico", tempo_de_pensar(rng, "unico"))

    if n.tempo_motor:
        opcoes = {"UCI_LimitStrength": True, "UCI_Elo": n.uci_elo} if n.uci_elo else {}
        tempo = n.tempo_motor if tempo_max_s is None else max(0.05, min(n.tempo_motor, tempo_max_s))
        lance = motor.jogar(board, chess.engine.Limit(time=tempo), opcoes, jogo=jogo)
        return Escolha(lance, "motor", tempo_de_pensar(rng, "motor"))

    if len(board.move_stack) < n.livro_plies:
        lance = lance_do_livro(board, rng)
        if lance:
            return Escolha(lance, "livro", tempo_de_pensar(rng, "livro"))

    candidatos = analisar_candidatos(motor, board, n, jogo)
    lance, cegueira = escolher_entre(candidatos, board, n, rng)
    return Escolha(lance, "motor", tempo_de_pensar(rng, "motor"), cegueira)


# ---- Oferta de empate ---------------------------------------------------------------

def avaliar(motor: Motor, board: chess.Board, cor: chess.Color, jogo: object = None) -> int:
    """Avaliação da posição em centipeões, do ponto de vista de `cor`."""
    info = motor.analisar(board, chess.engine.Limit(depth=14, time=1.5), jogo=jogo)[0]
    return info["score"].pov(cor).score(mate_score=MATE_CP)


def responder_empate(motor: Motor, board: chess.Board, cor_bot: chess.Color,
                     jogo: object = None) -> tuple[bool, str]:
    """O bot aceita o empate se já passou do lance 20 e a posição está perto de igual (ou pior para ele)."""
    if board.fullmove_number <= EMPATE_LANCE_MINIMO:
        return False, f"O computador só aceita empate depois do lance {EMPATE_LANCE_MINIMO}. Continue jogando!"
    if avaliar(motor, board, cor_bot, jogo) > EMPATE_CP_MAXIMO:
        return False, "O computador recusou: ele acha que está melhor e quer continuar."
    return True, "O computador aceitou o empate."
