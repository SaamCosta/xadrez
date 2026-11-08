"""Ajudas do modo Treino: avisos, peças em perigo, ameaça do adversário, dica e desfazer.

Cada nível tem um padrão (tabela AJUDAS_PADRAO), que o jogador pode ajustar na
engrenagem da tela de partida. No modo Livre não há nenhuma ajuda. Com relógio,
desfazer fica desabilitado em todos os níveis.

Quem calcula é o Stockfish (as frases são montadas aqui, sem IA). As contas usam
centipeões do ponto de vista do jogador e ficam limitadas a ±LIMITE_CP, para que
uma posição já ganha ou já perdida não gere avisos estranhos.
"""

import copy

import chess
import chess.engine

from .adversario import MATE_CP, VALORES, capturas_vantajosas, pecas_penduradas
from .motor import Motor
from .notacao import san_para_pt

ILIMITADO = -1

# Valores possíveis de cada ajuda (o primeiro é o "mais ajuda")
OPCOES = {
    "aviso": ("sempre", "grandes", "nao"),  # avisar antes de um lance que entrega peça
    "penduradas": ("sempre", "pedir", "nao"),  # mostrar peças suas atacadas e sem defesa
    "ameaca": ("sempre", "pedir", "nao"),  # mostrar a ameaça do último lance do adversário
    "dicas": (ILIMITADO, 5, 3, 1, 0),  # quantas dicas por partida
    "desfazer": (ILIMITADO, 5, 3, 1, 0),  # quantos lances dá para desfazer por partida
}

NENHUMA = {"aviso": "nao", "penduradas": "nao", "ameaca": "nao", "dicas": 0, "desfazer": 0}

# Padrão de cada nível (ROADMAP, subfase 1.3)
_FACIL = {"aviso": "sempre", "penduradas": "sempre", "ameaca": "sempre", "dicas": ILIMITADO, "desfazer": ILIMITADO}
_MEDIO = {"aviso": "grandes", "penduradas": "pedir", "ameaca": "pedir", "dicas": 3, "desfazer": 3}
_DIFICIL = {**NENHUMA, "dicas": 1}
AJUDAS_PADRAO: dict[int, dict] = {1: _FACIL, 2: _FACIL, 3: _MEDIO, 4: _MEDIO, 5: _DIFICIL, 6: _DIFICIL,
                                  7: NENHUMA, 8: NENHUMA}

# O aviso aparece quando, na linha principal do Stockfish depois do lance, o jogador perde
# pelo menos este material (peão = 1, cavalo/bispo = 3, torre = 5, dama = 9) e a avaliação cai
# pelo menos QUEDA_MINIMA_CP. Material, e não só centipeões, porque na escala do Stockfish 19 os
# valores grandes "achatam" (perder um bispo deu -726 e perder a dama, -810, na profundidade 10).
# "sempre" avisa qualquer peça entregue; "grandes", só torre ou dama (ou mate).
LIMIAR_AVISO = {"sempre": 2, "grandes": 4}
QUEDA_MINIMA_CP = 150
PLIES_MATERIAL = 10  # quantos meios-lances da linha principal entram na conta do material
LIMIAR_AMEACA = 200  # o que o adversário ganharia se pudesse jogar de novo (mais que um peão)
LIMITE_CP = 2000
PROFUNDIDADE_AVISO = 10
PROFUNDIDADE_AMEACA = 9
PROFUNDIDADE_DICA = 12

PECAS = {  # nome e pronome possessivo ("seu cavalo", "sua dama")
    chess.PAWN: ("peão", "seu"), chess.KNIGHT: ("cavalo", "seu"), chess.BISHOP: ("bispo", "seu"),
    chess.ROOK: ("torre", "sua"), chess.QUEEN: ("dama", "sua"), chess.KING: ("rei", "seu"),
}


def padrao(nivel: int, modo: str) -> dict:
    return copy.deepcopy(AJUDAS_PADRAO[nivel] if modo == "treino" else NENHUMA)


def validar(config: dict) -> dict:
    """Confere um ajuste vindo da engrenagem. Devolve a configuração completa ou levanta ValueError."""
    if set(config) != set(OPCOES):
        raise ValueError("Ajustes de ajuda incompletos.")
    for chave, valor in config.items():
        if valor not in OPCOES[chave] or isinstance(valor, bool):
            raise ValueError(f"Valor inválido para {chave}: {valor!r}")
    return dict(config)


def restantes(config: dict, usadas: dict, tipo: str) -> int | None:
    """Quantas dicas/desfazer ainda restam (None = ilimitado)."""
    if config[tipo] == ILIMITADO:
        return None
    return max(0, config[tipo] - usadas.get(tipo, 0))


# ---- Análise ---------------------------------------------------------------------------

def _clip(cp: int) -> int:
    return max(-LIMITE_CP, min(LIMITE_CP, cp))


def analisar(motor: Motor, board: chess.Board, profundidade: int, jogo: object = None,
             cache: dict | None = None) -> tuple[chess.engine.PovScore, list[chess.Move]]:
    """Avaliação (do lado de quem joga) e linha principal. `cache` evita repetir a mesma conta."""
    chave = (board.fen(), profundidade)
    if cache is not None and chave in cache:
        return cache[chave]
    info = motor.analisar(board, chess.engine.Limit(depth=profundidade, time=3), jogo=jogo)[0]
    resultado = (info["score"], list(info.get("pv", [])))
    if cache is not None:
        cache[chave] = resultado
    return resultado


def _cp(score: chess.engine.PovScore, cor: chess.Color) -> int:
    return score.pov(cor).score(mate_score=MATE_CP)


def _peca_capturada(board: chess.Board, lance: chess.Move) -> chess.PieceType | None:
    if board.is_en_passant(lance):
        return chess.PAWN
    return board.piece_type_at(lance.to_square) if board.is_capture(lance) else None


def _san_pt(board: chess.Board, lance: chess.Move) -> str:
    return san_para_pt(board.san(lance))


# ---- Aviso "esse lance entrega peça" -------------------------------------------------------

def aviso_do_lance(motor: Motor, board: chess.Board, lance: chess.Move, modo: str,
                   jogo: object = None, cache: dict | None = None) -> dict | None:
    """Se o lance do jogador entrega material (ou permite um mate), devolve o aviso; senão None."""
    if modo not in LIMIAR_AVISO or not board.is_legal(lance):
        return None
    jogador = board.turn
    depois = board.copy()
    depois.push(lance)
    if depois.is_game_over():
        return None
    score_antes, _ = analisar(motor, board, PROFUNDIDADE_AVISO, jogo, cache)
    if score_antes.pov(jogador).is_mate():
        return None  # posição já decidida por mate (de um lado ou do outro): não é hora de aviso
    score_depois, pv = analisar(motor, depois, PROFUNDIDADE_AVISO, jogo, cache)
    if not pv:
        return None
    resposta = pv[0]
    san = _san_pt(depois, resposta)
    mate = score_depois.pov(jogador).mate()
    if mate is not None and mate < 0:
        return {"texto": f"Cuidado: depois desse lance o computador pode dar xeque-mate, começando com {san}.",
                "resposta": resposta.uci(), "mate": True}
    queda = _clip(_cp(score_antes, jogador)) - _clip(_cp(score_depois, jogador))
    perda = material(board, jogador) - material_na_linha(depois, pv, jogador)
    if queda < QUEDA_MINIMA_CP or perda < LIMIAR_AVISO[modo]:
        return None
    capturada = _peca_capturada(depois, resposta)
    if capturada:
        nome, pronome = PECAS[capturada]
        casa = chess.square_name(resposta.to_square)
        texto = f"Cuidado: com esse lance, o computador pode capturar {pronome} {nome} em {casa} ({san})."
    else:
        texto = f"Cuidado: esse lance perde material. O computador tem uma resposta forte: {san}."
    return {"texto": texto, "resposta": resposta.uci(), "perda_material": perda, "queda_cp": queda, "mate": False}


def material(board: chess.Board, cor: chess.Color) -> int:
    """Material de `cor` menos o do adversário (peão = 1, cavalo/bispo = 3, torre = 5, dama = 9)."""
    total = 0
    for peca in board.piece_map().values():
        total += VALORES[peca.piece_type] * (1 if peca.color == cor else -1)
    return total


def material_na_linha(board: chess.Board, pv: list[chess.Move], cor: chess.Color) -> int:
    """O material de `cor` depois de seguir a linha principal (até PLIES_MATERIAL meios-lances)."""
    fim = board.copy(stack=False)
    for lance in pv[:PLIES_MATERIAL]:
        if not fim.is_legal(lance):
            break
        fim.push(lance)
    return material(fim, cor)


# ---- Peças em perigo e ameaça ----------------------------------------------------------------

def pecas_em_perigo(board: chess.Board, cor: chess.Color) -> list[str]:
    """Casas das peças de `cor` atacadas e sem defesa (ou atacadas por uma peça de menor valor)."""
    return sorted(chess.square_name(casa) for casa in pecas_penduradas(board, cor))


def ameaca(motor: Motor, board: chess.Board, jogo: object = None, cache: dict | None = None) -> dict:
    """O que o adversário faria se pudesse jogar de novo agora (a ameaça do último lance dele).

    Técnica do "lance nulo": passa a vez e pergunta ao Stockfish o melhor lance do adversário.
    Se ele ganharia bastante com isso, é uma ameaça.
    """
    if board.is_check():
        return {"uci": None, "texto": "Você está em xeque: primeiro, proteja o seu rei."}
    jogador = board.turn
    nulo = board.copy(stack=False)
    nulo.push(chess.Move.null())
    nulo = chess.Board(nulo.fen())  # sem o lance nulo no histórico, para o Stockfish
    nenhuma = {"uci": None, "texto": "Nenhuma ameaça imediata. Bom momento para melhorar suas peças."}
    if not any(nulo.legal_moves):
        return nenhuma
    score_nulo, pv = analisar(motor, nulo, PROFUNDIDADE_AMEACA, jogo, cache)
    if not pv:
        return nenhuma
    lance = pv[0]
    san = _san_pt(nulo, lance)
    adversario = not jogador
    mate = score_nulo.pov(adversario).mate()
    if mate is not None and mate > 0:
        texto = (f"Ameaça de xeque-mate: o computador quer jogar {san}." if mate == 1
                 else f"Ameaça de ataque ao rei: o computador quer jogar {san} e caminha para um xeque-mate.")
        return {"uci": lance.uci(), "texto": texto, "mate": True}
    score_atual, _ = analisar(motor, board, PROFUNDIDADE_AMEACA, jogo, cache)
    ganho = _clip(_cp(score_nulo, adversario)) - _clip(_cp(score_atual, adversario))
    if ganho < LIMIAR_AMEACA:
        return nenhuma
    capturada = _peca_capturada(nulo, lance)
    if capturada:
        nome, pronome = PECAS[capturada]
        texto = f"O computador ameaça capturar {pronome} {nome} em {chess.square_name(lance.to_square)} ({san})."
    else:
        texto = f"O computador ameaça jogar {san}. Veja o que esse lance ataca."
    return {"uci": lance.uci(), "texto": texto, "mate": False}


# ---- Dica ---------------------------------------------------------------------------------

def dica(motor: Motor, board: chess.Board, jogo: object = None, cache: dict | None = None) -> dict:
    """Um bom lance (o melhor do Stockfish) e uma frase curta sobre a ideia dele."""
    score, pv = analisar(motor, board, PROFUNDIDADE_DICA, jogo, cache)
    if not pv:
        lance = next(iter(board.legal_moves))
    else:
        lance = pv[0]
    return {"uci": lance.uci(), "san": board.san(lance), "texto": frase_da_dica(board, lance, score)}


def frase_da_dica(board: chess.Board, lance: chess.Move, score: chess.engine.PovScore | None = None) -> str:
    san = _san_pt(board, lance)
    jogador = board.turn
    depois = board.copy()
    depois.push(lance)
    peca = board.piece_type_at(lance.from_square)
    nome, pronome = PECAS[peca]
    if depois.is_checkmate():
        return f"Há um xeque-mate! Jogue {san}."
    mate = score.pov(jogador).mate() if score is not None else None
    if mate is not None and mate > 0:
        return f"Você tem um ataque que leva ao xeque-mate. Comece com {san}."
    if lance.promotion:
        return f"Promova o peão: {san}."
    capturada = _peca_capturada(board, lance)
    if capturada and lance in capturas_vantajosas(board):
        nome_capturada, pronome_capturada = PECAS[capturada]
        artigo = "o" if pronome_capturada == "seu" else "a"
        casa = chess.square_name(lance.to_square)
        return f"Dá para ganhar material: capture {artigo} {nome_capturada} em {casa} ({san})."
    if lance.from_square in pecas_penduradas(board, jogador):
        return f"{pronome.capitalize()} {nome} em {chess.square_name(lance.from_square)} está em perigo. Uma boa saída: {san}."
    if board.is_castling(lance):
        return f"Ponha o rei em segurança com o roque ({san})."
    if capturada:
        return f"Uma boa troca aqui: {san}."
    if depois.is_check():
        return f"Um xeque forte: {san}."
    linha_inicial = chess.BB_RANK_1 if jogador == chess.WHITE else chess.BB_RANK_8
    if (peca in (chess.KNIGHT, chess.BISHOP) and chess.BB_SQUARES[lance.from_square] & linha_inicial
            and board.fullmove_number <= 12):
        return f"Desenvolva suas peças: traga o {nome} para o jogo com {san}."
    if pecas_penduradas(board, jogador) and not pecas_penduradas(depois, jogador):
        return f"Esse lance protege suas peças que estavam em perigo: {san}."
    return f"Um bom lance aqui é {san}."

