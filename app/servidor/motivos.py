"""Motivos táticos e a explicação em português de cada lance, sem IA (subfase 2.3).

Para cada lance analisado, os detectores olham dois lados:
- o lance **jogado** (o que deu errado): a resposta do adversário, que é a linha do computador
  gravada no lance seguinte da partida. Ex.: "deixou o bispo de e3 sem defesa", "permitia um garfo";
- o **melhor** lance (o que escapou, ou o que foi aproveitado quando o lance jogado é o melhor):
  a linha do computador gravada no próprio lance. Ex.: "havia um garfo", "podia capturar de graça".

Toda tática precisa ser **confirmada pela linha do computador**: quem aplica a tática tem de ganhar
material de verdade no fim da linha (contado depois da resposta do outro lado) e capturar uma das
peças atacadas. Material, e não centipeões: na escala do Stockfish 19 os centipeões "achatam"
(ROADMAP, seção 4). Na dúvida, nenhum motivo: a revisão mostra a frase simples de antes.

Os motivos ficam em `analises_lances.motivos` (JSON, com a versão dos detectores) e alimentam o
painel de progresso (5.4) e a IA (5.1). A frase é montada a partir deles (`frase`).
"""

import json
import logging
from collections.abc import Mapping
from dataclasses import dataclass

import chess

from .adversario import VALORES
from .notacao import san_para_pt

log = logging.getLogger(__name__)

# Mudou um detector ou uma frase? Aumente a versão: as análises antigas são refeitas na leitura.
VERSAO = 1

LIMIAR_TATICA = 2  # material mínimo (peão = 1) que uma tática tem de ganhar na linha do computador
CLASSES_COM_ERRO = ("imprecisao", "erro", "capivarada")

NOMES = {chess.PAWN: "peão", chess.KNIGHT: "cavalo", chess.BISHOP: "bispo", chess.ROOK: "torre",
         chess.QUEEN: "dama", chess.KING: "rei"}
FEMININAS = ("torre", "dama")

DIAGONAIS = ((1, 1), (1, -1), (-1, 1), (-1, -1))
RETAS = ((1, 0), (-1, 0), (0, 1), (0, -1))
DIRECOES = {chess.BISHOP: DIAGONAIS, chess.ROOK: RETAS, chess.QUEEN: DIAGONAIS + RETAS}


# ---- Contas de material e de ataque --------------------------------------------------------

def material(board: chess.Board, cor: chess.Color) -> int:
    """Material de `cor` menos o do adversário (peão = 1, cavalo/bispo = 3, torre = 5, dama = 9)."""
    total = 0
    for peca in board.piece_map().values():
        total += VALORES[peca.piece_type] * (1 if peca.color == cor else -1)
    return total


def fim_da_linha(board: chess.Board, linha: list[chess.Move]) -> chess.Board:
    """A posição no fim da linha, cortada num número par de meios-lances: quem começou a linha
    acabou de receber a resposta (uma troca pela metade não conta como ganho)."""
    n = len(linha) if len(linha) < 2 else len(linha) - len(linha) % 2
    fim = board.copy(stack=False)
    for lance in linha[:n]:
        fim.push(lance)
    return fim


def ganho_na_linha(board: chess.Board, linha: list[chess.Move]) -> int:
    """Material que quem joga em `board` ganha seguindo a linha."""
    return material(fim_da_linha(board, linha), board.turn) - material(board, board.turn)


def ganho_logo(board: chess.Board, linha: list[chess.Move]) -> int:
    """Material que quem joga em `board` ganha com o primeiro lance e a resposta do outro lado.
    Uma captura "de graça" tem de valer já aqui: se o outro lado captura de volta em outro lugar,
    foi só uma troca."""
    return ganho_na_linha(board, linha[:2])


def confirma_captura(curto: int, longo: int, esperado: int) -> bool:
    """A captura ganha o esperado logo (com folga de 1) e continua ganhando no fim da linha."""
    return curto >= max(1, esperado - 1) and longo >= min(esperado, LIMIAR_TATICA)


def _fora_da_cravada(board: chess.Board, cor: chess.Color, origem: chess.Square, casa: chess.Square) -> bool:
    """A peça em `origem` pode ir até `casa` sem sair da linha de uma cravada no rei?"""
    return not board.is_pinned(cor, origem) or bool(int(board.pin(cor, origem)) & chess.BB_SQUARES[casa])


def podem_capturar(board: chess.Board, cor: chess.Color, casa: chess.Square) -> list[chess.Square]:
    """Peças de `cor` que podem capturar agora a peça em `casa` (sem as cravadas no rei;
    o rei só se a casa não estiver defendida)."""
    defendida = bool(board.attackers(not cor, casa))
    return [s for s in board.attackers(cor, casa)
            if _fora_da_cravada(board, cor, s, casa)
            and not (board.piece_type_at(s) == chess.KING and defendida)]


def podem_recapturar(board: chess.Board, cor: chess.Color, casa: chess.Square) -> list[chess.Square]:
    """Peças de `cor` que defendem `casa`: poderiam recapturar se o adversário capturasse ali."""
    atacantes = len(board.attackers(not cor, casa))
    return [s for s in board.attackers(cor, casa)
            if _fora_da_cravada(board, cor, s, casa)
            and not (board.piece_type_at(s) == chess.KING and atacantes > 1)]


def perda_se_capturada(board: chess.Board, casa: chess.Square) -> int:
    """Quanto o dono da peça em `casa` perde se o adversário capturá-la agora (0 = segura). Conta simples."""
    peca = board.piece_at(casa)
    atacantes = podem_capturar(board, not peca.color, casa)
    if not atacantes:
        return 0
    valor = VALORES[peca.piece_type]
    if not podem_recapturar(board, peca.color, casa):
        return valor
    menor = min(VALORES[board.piece_type_at(a)] for a in atacantes)
    return max(0, valor - menor)


def _sem_defesa(board: chess.Board, casa: chess.Square) -> bool:
    return not podem_recapturar(board, board.color_at(casa), casa)


def _peca(board: chess.Board, casa: chess.Square) -> dict:
    return {"peca": NOMES[board.piece_type_at(casa)], "casa": chess.square_name(casa)}


def _duas_no_raio(board: chess.Board, casa: chess.Square, df: int, dr: int) -> list[chess.Square]:
    """As duas primeiras peças (de qualquer cor) a partir de `casa`, numa direção."""
    achadas = []
    f, r = chess.square_file(casa) + df, chess.square_rank(casa) + dr
    while 0 <= f < 8 and 0 <= r < 8 and len(achadas) < 2:
        s = chess.square(f, r)
        if board.piece_at(s):
            achadas.append(s)
        f, r = f + df, r + dr
    return achadas


def capturou_na_linha(depois: chess.Board, resto: list[chess.Move], casas: list[chess.Square]) -> bool:
    """Depois do primeiro lance, quem o jogou captura (no resto da linha) uma das peças que estavam em
    `casas`? As peças são acompanhadas se o outro lado as mover; uma peça que foge capturando outra
    deixa de contar (capturá-la depois é só uma troca)."""
    board = depois.copy(stack=False)
    posicoes = set(casas)
    for i, lance in enumerate(resto):
        if i % 2 == 0:  # o outro lado
            if lance.from_square in posicoes:
                posicoes.discard(lance.from_square)
                if not board.is_capture(lance):
                    posicoes.add(lance.to_square)
        elif lance.to_square in posicoes and board.is_capture(lance):
            return True
        board.push(lance)
    return False


# ---- Detectores de tática (para quem joga o primeiro lance da linha) --------------------------
# Cada detector devolve candidatos {"tipo": ..., "_alvos": [casas]}; `taticas` confere na linha.

def _garfo(board: chess.Board, depois: chess.Board, lance: chess.Move) -> list[dict]:
    ator = board.turn
    casa = lance.to_square
    peca = depois.piece_type_at(casa)
    valor = VALORES[peca]
    alvos = []
    for alvo in depois.attacks(casa) & depois.occupied_co[not ator]:
        tipo = depois.piece_type_at(alvo)
        if tipo == chess.KING:
            alvos.append(alvo)
        elif VALORES[tipo] >= 3 and (peca != chess.KING and VALORES[tipo] > valor or _sem_defesa(depois, alvo)):
            alvos.append(alvo)
    if len(alvos) < 2:
        return []
    # O rei primeiro, depois as peças mais valiosas
    alvos.sort(key=lambda s: -100 if depois.piece_type_at(s) == chess.KING else -VALORES[depois.piece_type_at(s)])
    return [{"tipo": "garfo", **_peca(depois, casa), "alvos": [_peca(depois, a) for a in alvos], "_alvos": alvos}]


def _no_raio(board: chess.Board, depois: chess.Board, lance: chess.Move) -> list[dict]:
    """Cravada (a peça da frente vale menos ou está diante do rei) e espeto (a da frente vale mais)."""
    ator, outro = board.turn, not board.turn
    casa = lance.to_square
    peca = depois.piece_type_at(casa)
    if peca not in DIRECOES:
        return []
    achados = []
    for df, dr in DIRECOES[peca]:
        par = _duas_no_raio(depois, casa, df, dr)
        if len(par) < 2 or any(depois.color_at(s) != outro for s in par):
            continue
        frente, atras = par
        # Já existia antes do lance (a peça só andou pela mesma linha)?
        if chess.BB_SQUARES[lance.from_square] & chess.ray(casa, frente) and \
                _duas_no_raio(board, lance.from_square, df, dr) == par:
            continue
        tf, ta = depois.piece_type_at(frente), depois.piece_type_at(atras)
        vf, va = VALORES[tf], VALORES[ta]
        base = {"por": _peca(depois, casa), "frente": _peca(depois, frente), "atras": _peca(depois, atras)}
        if ta == chess.KING and tf != chess.KING:
            if not board.is_pinned(outro, frente):
                achados.append({"tipo": "cravada", "variante": "absoluta", **base, "_alvos": [frente]})
        elif tf == chess.KING or (vf > va and vf >= 5):
            precisa_sair = tf == chess.KING or vf > VALORES[peca] or _sem_defesa(depois, frente)
            if va >= 3 and precisa_sair:
                achados.append({"tipo": "espeto", **base, "_alvos": [atras]})
        elif va > vf >= 3 and va >= 5:
            achados.append({"tipo": "cravada", "variante": "relativa", **base, "_alvos": [frente, atras]})
    return achados


def _cravada_explorada(board: chess.Board, depois: chess.Board, lance: chess.Move) -> list[dict]:
    """O lance ataca uma peça que já estava cravada no rei (ela não pode fugir)."""
    outro = not board.turn
    casa = lance.to_square
    valor = VALORES[depois.piece_type_at(casa)]
    achados = []
    for alvo in depois.attacks(casa) & depois.occupied_co[outro]:
        tipo = depois.piece_type_at(alvo)
        if tipo == chess.KING or not depois.is_pinned(outro, alvo) or not board.is_pinned(outro, alvo):
            continue
        if casa in depois.pin(outro, alvo):
            continue  # quem crava é a própria peça que andou (é a cravada "absoluta")
        if VALORES[tipo] > valor or _sem_defesa(depois, alvo):
            achados.append({"tipo": "cravada", "variante": "explorada", "por": _peca(depois, casa),
                            "frente": _peca(depois, alvo), "atras": {"peca": "rei", "casa": None},
                            "_alvos": [alvo]})
    return achados


def _descoberto(board: chess.Board, depois: chess.Board, lance: chess.Move) -> list[dict]:
    """A peça que andou sai da frente de uma peça de longo alcance, que passa a atacar (ou dar xeque)."""
    if board.is_castling(lance):
        return []
    ator, outro = board.turn, not board.turn
    casa = lance.to_square
    movida = depois.piece_type_at(casa)
    # O que a peça que andou ameaça (para o ataque descoberto ser um ataque duplo)
    ameacas_da_movida = [
        a for a in depois.attacks(casa) & depois.occupied_co[outro]
        if depois.piece_type_at(a) == chess.KING
        or VALORES[depois.piece_type_at(a)] >= 3
        and (VALORES[depois.piece_type_at(a)] > VALORES[movida] or _sem_defesa(depois, a))
    ]
    longas = depois.occupied_co[ator] & (depois.bishops | depois.rooks | depois.queens)
    achados = []
    for s in chess.SquareSet(longas):
        if s == casa:
            continue
        novos = depois.attacks_mask(s) & ~board.attacks_mask(s) & depois.occupied_co[outro]
        for alvo in chess.SquareSet(novos):
            if not chess.BB_SQUARES[lance.from_square] & chess.between(s, alvo):
                continue
            tipo = depois.piece_type_at(alvo)
            base = {"movida": {"peca": NOMES[movida], "casa": chess.square_name(casa)}, "descobre": _peca(depois, s)}
            if tipo == chess.KING:
                achados.append({"tipo": "xeque_descoberto", **base, "duplo": casa in depois.checkers(),
                                "_alvos": None})
            elif VALORES[tipo] >= 3 and (VALORES[tipo] > VALORES[depois.piece_type_at(s)] or _sem_defesa(depois, alvo)):
                if board.is_capture(lance) or ameacas_da_movida:
                    achados.append({"tipo": "ataque_descoberto", **base, "alvo": _peca(depois, alvo),
                                    "_alvos": [alvo, *ameacas_da_movida]})
    return achados


def _fuga_segura(depois: chess.Board, fuga: chess.Move, valor: int) -> bool:
    capturada = depois.piece_type_at(fuga.to_square) if depois.is_capture(fuga) else None
    ganho = VALORES[capturada] if capturada else 0
    if ganho >= valor:
        return True  # troca por uma peça de valor igual ou maior
    apos = depois.copy(stack=False)
    apos.push(fuga)
    return perda_se_capturada(apos, fuga.to_square) <= ganho


def _presa(board: chess.Board, depois: chess.Board, lance: chess.Move) -> list[dict]:
    """O lance ataca uma peça que não tem casa segura para fugir."""
    if depois.is_check():
        return []
    outro = not board.turn
    achados = []
    for alvo in depois.attacks(lance.to_square) & depois.occupied_co[outro]:
        tipo = depois.piece_type_at(alvo)
        if tipo in (chess.PAWN, chess.KING) or perda_se_capturada(depois, alvo) == 0:
            continue
        if board.piece_type_at(alvo) == tipo and perda_se_capturada(board, alvo) > 0:
            continue  # já estava em perigo antes do lance
        valor = VALORES[tipo]
        if any(_fuga_segura(depois, f, valor) for f in depois.legal_moves if f.from_square == alvo):
            continue
        achados.append({"tipo": "peca_presa", "presa": _peca(depois, alvo), "por": _peca(depois, lance.to_square),
                        "_alvos": [alvo]})
    return achados


DETECTORES = (_garfo, _descoberto, _no_raio, _cravada_explorada, _presa)


def _valor_capturado(board: chess.Board, lance: chess.Move) -> int:
    if board.is_en_passant(lance):
        return VALORES[chess.PAWN]
    return VALORES[board.piece_type_at(lance.to_square)] if board.is_capture(lance) else 0


def taticas(board: chess.Board, linha: list[chess.Move]) -> list[dict]:
    """Táticas do primeiro lance da linha (de quem joga em `board`), confirmadas pelo resto da linha.
    A tática tem de ganhar material além do que o próprio primeiro lance captura (senão, uma
    recaptura seguida de troca pareceria tática)."""
    if not linha:
        return []
    lance = linha[0]
    ganho = ganho_na_linha(board, linha)
    if ganho - _valor_capturado(board, lance) < LIMIAR_TATICA:
        return []
    depois = board.copy(stack=False)
    depois.push(lance)
    san = board.san(lance)
    achados = []
    for detector in DETECTORES:
        for candidato in detector(board, depois, lance):
            alvos = candidato.pop("_alvos")
            if alvos is None or capturou_na_linha(depois, linha[1:], alvos):
                achados.append({**candidato, "san": san, "ganho": ganho})
    return achados


def captura(board: chess.Board, linha: list[chess.Move],
            capturado_antes: tuple[chess.Square, int] | None = None) -> dict | None:
    """O primeiro lance da linha captura uma peça sem defesa (ou maior que a que captura) e a linha confirma.
    `capturado_antes`: (casa, valor) do que o adversário acabou de capturar, para reconhecer a recaptura."""
    if not linha:
        return None
    lance = linha[0]
    if not board.is_capture(lance) or board.is_en_passant(lance):
        return None
    vitima = board.piece_type_at(lance.to_square)
    atacante = board.piece_type_at(lance.from_square)
    depois = board.copy(stack=False)
    depois.push(lance)
    sem_defesa = not podem_capturar(depois, depois.turn, lance.to_square)
    if sem_defesa:
        esperado = VALORES[vitima]
    elif VALORES[vitima] > VALORES[atacante]:
        esperado = VALORES[vitima] - VALORES[atacante]
    else:
        return None
    ganho = ganho_na_linha(board, linha)
    if not confirma_captura(ganho_logo(board, linha), ganho, esperado):
        return None
    como = "de_graca" if sem_defesa else "menor"
    if capturado_antes is not None and capturado_antes[0] == lance.to_square:
        como = "recaptura"  # toma de volta, na mesma casa
    elif capturado_antes is not None and VALORES[vitima] <= capturado_antes[1]:
        como = "recupera"  # recupera o material capturando outra peça
    return {"tipo": "pendurada", "como": como, **_peca(board, lance.to_square),
            "atacante": _peca(board, lance.from_square), "sem_defesa": sem_defesa, "san": board.san(lance),
            "ganho": ganho, "esperado": esperado}


# ---- O lance jogado: o que a resposta do adversário mostra ------------------------------------

def _perda_do_jogador(antes: chess.Board, depois: chess.Board, resposta: list[chess.Move]) -> int:
    """Material que quem jogou (em `antes`) perde com o lance e a resposta do adversário."""
    return material(antes, antes.turn) - material(fim_da_linha(depois, resposta), antes.turn)


def _troca_ruim(antes: chess.Board, lance: chess.Move, depois: chess.Board, resposta: list[chess.Move]) -> dict | None:
    """Capturou com uma peça maior e o adversário recaptura: deu material maior por menor."""
    if not resposta or not antes.is_capture(lance) or antes.is_en_passant(lance):
        return None
    recaptura = resposta[0]
    if recaptura.to_square != lance.to_square or not depois.is_capture(recaptura):
        return None
    deu = depois.piece_type_at(lance.to_square)
    recebeu = antes.piece_type_at(lance.to_square)
    diferenca = VALORES[deu] - VALORES[recebeu]
    if diferenca < LIMIAR_TATICA:
        return None
    perda = _perda_do_jogador(antes, depois, resposta)
    if _perda_do_jogador(antes, depois, resposta[:2]) < max(LIMIAR_TATICA, diferenca - 1) or perda < LIMIAR_TATICA:
        return None
    return {"tipo": "troca_ruim", "deu": NOMES[deu], "recebeu": NOMES[recebeu], "casa": chess.square_name(lance.to_square),
            "san_jogado": antes.san(lance), "san": depois.san(recaptura), "perda": perda}


def _pendurada(antes: chess.Board, lance: chess.Move, depois: chess.Board, resposta: list[chess.Move]) -> dict | None:
    """A resposta do adversário captura uma peça que ficou sem defesa (ou atacada por uma peça menor)."""
    if not resposta:
        return None
    captura_ = resposta[0]
    if not depois.is_capture(captura_) or depois.is_en_passant(captura_):
        return None
    casa = captura_.to_square
    if antes.is_capture(lance) and casa == lance.to_square:
        return None  # uma troca no lugar da captura: é assunto da "troca ruim"
    tipo = depois.piece_type_at(casa)
    valor = VALORES[tipo]
    sem_defesa = not podem_recapturar(depois, antes.turn, casa)
    valor_atacante = VALORES[depois.piece_type_at(captura_.from_square)]
    if sem_defesa:
        esperado = valor
    elif valor_atacante < valor:
        esperado = valor - valor_atacante
    else:
        return None
    perda = _perda_do_jogador(antes, depois, resposta)
    if not confirma_captura(_perda_do_jogador(antes, depois, resposta[:2]), perda, esperado):
        return None
    atacante = captura_.from_square
    movida = antes.piece_type_at(lance.from_square)
    if casa == lance.to_square:
        como = "foi_para"
    elif antes.piece_type_at(casa) == tipo and antes.attacks_mask(atacante) & chess.BB_SQUARES[casa] \
            and perda_se_capturada(antes, casa) > 0:
        como = "nao_salvou"
    elif sem_defesa and antes.attacks_mask(lance.from_square) & chess.BB_SQUARES[casa] \
            and not depois.attacks_mask(lance.to_square) & chess.BB_SQUARES[casa]:
        como = "tirou_defensor"
    elif not antes.attacks_mask(atacante) & chess.BB_SQUARES[casa] \
            and chess.BB_SQUARES[lance.from_square] & chess.between(atacante, casa):
        como = "abriu_linha"
    else:
        como = "depois"
    return {"tipo": "pendurada", "como": como, **_peca(depois, casa), "atacante": _peca(depois, atacante),
            "sem_defesa": sem_defesa, "movida": NOMES[movida], "san": depois.san(captura_), "perda": perda,
            "esperado": esperado}


def _rei_exposto(antes: chess.Board, lance: chess.Move, resposta: list[chess.Move], melhor: chess.Move | None,
                 custou: bool) -> dict | None:
    """Caso simples: o rei não fez o roque, está no centro, a coluna está aberta e o adversário
    tem dama ou torre. Só conta se o melhor era o roque, ou se a resposta do adversário começa com
    um xeque e isso custa material ou leva a mate (`custou`)."""
    cor = antes.turn
    rei = antes.king(cor)
    if rei is None or antes.is_castling(lance) or antes.fullmove_number > 30:
        return None
    if chess.square_rank(rei) != (0 if cor == chess.WHITE else 7) or chess.square_file(rei) not in (3, 4):
        return None
    if not (antes.pieces(chess.QUEEN, not cor) or antes.pieces(chess.ROOK, not cor)):
        return None
    abertas = [f for f in (chess.square_file(rei), 4, 3) if not antes.pieces(chess.PAWN, cor) & chess.BB_FILES[f]]
    if not abertas:
        return None
    roque = melhor if melhor is not None and antes.is_castling(melhor) else None
    depois = antes.copy(stack=False)
    depois.push(lance)
    xeque = bool(resposta) and depois.gives_check(resposta[0]) and custou
    if not roque and not xeque:
        return None
    return {"tipo": "rei_exposto", "coluna": chess.FILE_NAMES[abertas[0]],
            "roque": antes.san(roque) if roque else None}


# ---- Os motivos de um lance ------------------------------------------------------------------

@dataclass
class DadosLance:
    """O que a análise gravou sobre um lance (e o que a linha do lance seguinte mostra)."""
    fen_antes: str
    uci: str
    classificacao: str
    melhor_uci: str | None = None
    pv_san: str = ""  # linha do computador a partir de fen_antes (começa pelo melhor lance)
    resposta_san: str = ""  # linha do computador depois do lance jogado (a melhor resposta do adversário)
    mate_perdido: bool = False
    mate_permitido: bool = False
    mate_a_favor: int | None = None  # antes do lance: quem joga dava mate em N
    mate_contra: int | None = None  # depois do lance: o adversário dá mate em N (0 = quem jogou deu mate)
    capturado_antes: tuple[chess.Square, int] | None = None  # (casa, valor) do que o adversário acabou de capturar


def linha_de_san(board: chess.Board, sans: str) -> list[chess.Move]:
    linha = []
    copia = board.copy(stack=False)
    for san in (sans or "").split():
        try:
            lance = copia.parse_san(san)
        except ValueError:
            break
        linha.append(lance)
        copia.push(lance)
    return linha


def _linha_do_melhor(board: chess.Board, dados: DadosLance) -> list[chess.Move]:
    if not dados.melhor_uci:
        return []
    melhor = chess.Move.from_uci(dados.melhor_uci)
    if not board.is_legal(melhor):
        return []
    linha = linha_de_san(board, dados.pv_san)
    return linha if linha and linha[0] == melhor else [melhor]


def motivos_do_jogado(antes: chess.Board, lance: chess.Move, resposta: list[chess.Move], dados: DadosLance,
                      melhor: chess.Move | None = None) -> list[dict]:
    """O que deu errado no lance jogado, pela resposta do adversário (`resposta`)."""
    depois = antes.copy(stack=False)
    depois.push(lance)
    achados = []
    if dados.mate_permitido and dados.mate_contra:
        achados.append({"tipo": "mate", "em": dados.mate_contra, "san": depois.san(resposta[0]) if resposta else None})
    perda = _troca_ruim(antes, lance, depois, resposta) or _pendurada(antes, lance, depois, resposta)
    if perda:
        achados.append(perda)
    perda_total = _perda_do_jogador(antes, depois, resposta)
    if (not perda or perda.get("esperado", 99) < perda.get("perda", 0) - 1) and perda_total >= LIMIAR_TATICA:
        achados += taticas(depois, resposta)
    if resposta and resposta[0].promotion:
        achados.append({"tipo": "promocao", "san": depois.san(resposta[0])})
    if dados.classificacao in ("erro", "capivarada"):
        rei = _rei_exposto(antes, lance, resposta, melhor, perda_total >= LIMIAR_TATICA or dados.mate_permitido)
        if rei:
            achados.append(rei)
    return [{"lance": "jogado", **m} for m in achados]


def motivos_do_melhor(board: chess.Board, linha: list[chess.Move], dados: DadosLance) -> list[dict]:
    """O que o melhor lance fazia (o que escapou, ou o que foi aproveitado se ele foi jogado)."""
    if not linha:
        return []
    lance = linha[0]
    achados = []
    if dados.mate_a_favor and dados.mate_a_favor > 0 and (dados.mate_perdido or dados.classificacao == "melhor"):
        achados.append({"tipo": "mate", "em": dados.mate_a_favor, "san": board.san(lance)})
    capt = captura(board, linha, dados.capturado_antes)
    if capt:
        achados.append(capt)
    if not capt or capt["esperado"] < capt["ganho"] - 1:
        achados += taticas(board, linha)
    if lance.promotion:
        achados.append({"tipo": "promocao", "san": board.san(lance)})
    return [{"lance": "melhor", **m} for m in achados]


def detectar(dados: DadosLance) -> list[dict]:
    """Os motivos de um lance. Só os lances com problema (imprecisão, erro, capivarada) olham o lance
    jogado e o melhor; um lance "melhor" mostra o que ele aproveitou; um lance "bom" não tem motivo."""
    board = chess.Board(dados.fen_antes)
    lance = chess.Move.from_uci(dados.uci)
    if not board.is_legal(lance):
        return []
    linha_melhor = _linha_do_melhor(board, dados)
    if dados.classificacao == "melhor":
        if dados.mate_contra == 0:
            return [{"lance": "melhor", "tipo": "mate", "em": 0, "san": board.san(lance)}]
        return motivos_do_melhor(board, linha_melhor or [lance], dados)
    if dados.classificacao not in CLASSES_COM_ERRO:
        return []
    depois = board.copy(stack=False)
    depois.push(lance)
    resposta = linha_de_san(depois, dados.resposta_san)
    melhor = linha_melhor[0] if linha_melhor else None
    return motivos_do_jogado(board, lance, resposta, dados, melhor) + motivos_do_melhor(board, linha_melhor, dados)


# ---- A partida inteira (a partir das linhas gravadas em analises_lances) -----------------------

def _mates(linha: Mapping, quem: chess.Color) -> tuple[int | None, int | None]:
    """Do ponto de vista de quem jogou: (mate a favor antes, mate contra depois). O banco é das brancas."""
    sinal = 1 if quem == chess.WHITE else -1
    antes, depois = linha["aval_antes_mate"], linha["aval_depois_mate"]
    a_favor = antes * sinal if antes is not None else None
    contra = None if depois is None else 0 if depois == 0 else -depois * sinal
    return a_favor, contra


def motivos_da_partida(linhas: list[Mapping]) -> list[list[dict]]:
    """Os motivos de cada lance, na ordem dos lances. `linhas`: as linhas de analises_lances (ou
    dicionários com as mesmas chaves), em ordem de ply."""
    resultado = []
    for i, linha in enumerate(linhas):
        quem = chess.Board(linha["fen_antes"]).turn
        a_favor, contra = _mates(linha, quem)
        seguinte = linhas[i + 1] if i + 1 < len(linhas) and linhas[i + 1]["ply"] == linha["ply"] + 1 else None
        capturado_antes = None
        if i > 0 and linhas[i - 1]["ply"] == linha["ply"] - 1:
            anterior = linhas[i - 1]
            b = chess.Board(anterior["fen_antes"])
            m = chess.Move.from_uci(anterior["lance_uci"])
            if b.is_legal(m) and b.is_capture(m):
                vitima = chess.PAWN if b.is_en_passant(m) else b.piece_type_at(m.to_square)
                capturado_antes = (m.to_square, VALORES[vitima])
        dados = DadosLance(
            fen_antes=linha["fen_antes"], uci=linha["lance_uci"], classificacao=linha["classificacao"],
            melhor_uci=linha["melhor_uci"], pv_san=linha["pv_san"] or "",
            resposta_san=(seguinte["pv_san"] or "") if seguinte else "",
            mate_perdido=bool(linha["mate_perdido"]), mate_permitido=bool(linha["mate_permitido"]),
            mate_a_favor=a_favor, mate_contra=contra, capturado_antes=capturado_antes,
        )
        try:
            resultado.append(detectar(dados))
        except Exception:  # um detector com defeito não pode derrubar a revisão
            log.exception("Motivos do lance %s", linha["ply"])
            resultado.append([])
    return resultado


def motivos_da_tentativa(fen_antes: str, uci: str, resposta: list[chess.Move], classificacao: str,
                         mate_permitido: bool, mate_contra: int | None) -> list[dict]:
    """"Tentar de novo": o que há de errado no lance tentado, pela resposta do adversário."""
    if classificacao not in CLASSES_COM_ERRO:
        return []
    board = chess.Board(fen_antes)
    lance = chess.Move.from_uci(uci)
    dados = DadosLance(fen_antes, uci, classificacao, mate_permitido=mate_permitido, mate_contra=mate_contra)
    try:
        return motivos_do_jogado(board, lance, resposta, dados)
    except Exception:
        log.exception("Motivos da tentativa %s", uci)
        return []


def para_json(motivos: list[dict]) -> str:
    return json.dumps({"versao": VERSAO, "motivos": motivos}, ensure_ascii=False)


def de_json(texto: str | None) -> list[dict] | None:
    """Os motivos gravados, ou None se não houver (ou se forem de uma versão antiga dos detectores)."""
    if not texto:
        return None
    try:
        dados = json.loads(texto)
    except ValueError:
        return None
    if not isinstance(dados, dict) or dados.get("versao") != VERSAO:
        return None
    return dados.get("motivos") or []


# ---- A frase em português --------------------------------------------------------------------

def _fem(nome: str) -> bool:
    return nome in FEMININAS


def _o(nome: str) -> str:
    return "a" if _fem(nome) else "o"


def _um(nome: str) -> str:
    return "uma" if _fem(nome) else "um"


def _lo(nome: str) -> str:
    return "la" if _fem(nome) else "lo"


def _ele(nome: str) -> str:
    return "ela" if _fem(nome) else "ele"


def _nome(p: dict, artigo: bool = True) -> str:
    """'o bispo de e3', 'a dama de d1', 'o rei'."""
    texto = p["peca"] if p["peca"] == "rei" or not p.get("casa") else f"{p['peca']} de {p['casa']}"
    return f"{_o(p['peca'])} {texto}" if artigo else texto


def _lista(itens: list[str]) -> str:
    return itens[0] if len(itens) == 1 else ", ".join(itens[:-1]) + " e " + itens[-1]


def _pt(san: str | None) -> str:
    return san_para_pt(san) if san else ""


def _no(p: dict) -> str:
    """'no rei', 'na dama de d8'."""
    return ("na " if _fem(p["peca"]) else "no ") + _nome(p, artigo=False)


def _por(p: dict) -> str:
    """'pelo peão de e4', 'pela dama de d1'."""
    return ("pela " if _fem(p["peca"]) else "pelo ") + _nome(p, artigo=False)


def _tatica(m: dict, presente: bool) -> str:
    """O miolo da frase de uma tática (sem a introdução), no imperfeito ('atacava') ou no presente."""
    v = (lambda imperfeito, pres: pres if presente else imperfeito)
    san = _pt(m.get("san"))
    tipo = m["tipo"]
    if tipo == "garfo":
        alvos = _lista([_nome(a) for a in m["alvos"]])
        return f"um garfo: {san} {v('atacava', 'ataca')} {alvos} ao mesmo tempo"
    if tipo == "cravada":
        frente = m["frente"]
        if m["variante"] == "absoluta":
            return (f"uma cravada: {san} {v('cravava', 'crava')} {_nome(frente)} no rei, "
                    f"e {_ele(frente['peca'])} não {v('podia', 'pode')} sair do lugar")
        if m["variante"] == "relativa":
            atras = m["atras"]
            return (f"uma cravada: {san} {v('cravava', 'crava')} {_nome(frente)} {_no(atras)}; "
                    f"se {_ele(frente['peca'])} {v('saísse', 'sair')}, {_nome(atras)} "
                    f"{v('ficaria', 'fica')} expost{_o(atras['peca'])}")
        return (f"uma peça cravada: {_nome(frente)} {v('estava', 'está')} cravad{_o(frente['peca'])} no rei, "
                f"e {san} {_o(frente['peca'])} {v('atacava', 'ataca')} sem que {_ele(frente['peca'])} "
                f"{v('pudesse', 'possa')} fugir")
    if tipo == "espeto":
        frente, atras = m["frente"], m["atras"]
        return (f"um espeto: {san} {v('atacava', 'ataca')} {_nome(frente)}, e atrás "
                f"d{'ela' if _fem(frente['peca']) else 'ele'} {v('estava', 'está')} {_nome(atras)}")
    if tipo == "xeque_descoberto":
        movida = m["movida"]["peca"]
        nome = "um xeque duplo" if m.get("duplo") else "um xeque descoberto"
        return (f"{nome}: com {san}, {_o(movida)} {movida} {v('saía', 'sai')} da frente e "
                f"{_nome(m['descobre'])} {v('dava', 'dá')} xeque")
    if tipo == "ataque_descoberto":
        movida = m["movida"]["peca"]
        return (f"um ataque descoberto: com {san}, {_o(movida)} {movida} {v('saía', 'sai')} da frente e "
                f"{_nome(m['descobre'])} {v('passava', 'passa')} a atacar {_nome(m['alvo'])}")
    if tipo == "peca_presa":
        presa = m["presa"]
        return (f"uma peça presa: com {san}, {_nome(presa)} {v('ficava', 'fica')} atacad{_o(presa['peca'])} "
                f"e sem casa segura para fugir")
    return ""


TATICAS = ("garfo", "xeque_descoberto", "ataque_descoberto", "espeto", "cravada", "peca_presa")
ORDEM_JOGADO = ("mate", "troca_ruim", "pendurada", *TATICAS, "promocao")
ORDEM_MELHOR = ("mate", "pendurada", *TATICAS, "promocao")


def _primeiro(motivos: list[dict], lance: str, ordem: tuple[str, ...]) -> dict | None:
    candidatos = [m for m in motivos if m.get("lance") == lance and m.get("tipo") in ordem]
    if not candidatos:
        return None
    return min(candidatos, key=lambda m: ordem.index(m["tipo"]))


def _frase_jogado(m: dict, suj: str, outro: str) -> str:
    """O que deu errado. `suj`: quem jogou ('Você', 'O computador' ou 'O adversário'); `outro`: o outro lado."""
    tipo = m["tipo"]
    san = _pt(m.get("san"))
    suj_min = suj[0].lower() + suj[1:]
    if tipo == "mate":
        if not san:
            return f"Depois deste lance, {outro} tinha um xeque-mate forçado."
        if m["em"] == 1:
            return f"Este lance permitia xeque-mate em um lance: {san}."
        return f"Este lance permitia um xeque-mate forçado em {m['em']} lances, começando com {san}."
    if tipo == "troca_ruim":
        return (f"{suj} deu {_o(m['deu'])} {m['deu']} por {_um(m['recebeu'])} {m['recebeu']}: "
                f"{outro} recapturava em {m['casa']} com {san}.")
    if tipo == "pendurada":
        nome, peca = _nome(m), m["peca"]
        lo = _lo(peca)
        atacante = _nome(m["atacante"])
        if m["sem_defesa"]:
            final = f"{outro} podia capturá-{lo} de graça com {san}."
        else:
            final = f"{outro} ganhava material com {san}, porque {atacante} vale menos."
        como = m["como"]
        if como == "foi_para":
            if m["sem_defesa"]:
                return f"{suj} levou {_o(peca)} {peca} para {m['casa']}, onde {_ele(peca)} ficava sem defesa: {final}"
            return (f"{suj} levou {_o(peca)} {peca} para {m['casa']}, onde {atacante}, que vale menos, podia "
                    f"capturá-{lo}: {outro} ganhava material com {san}.")
        if como == "nao_salvou":
            if m["sem_defesa"]:
                return f"{nome[0].upper()}{nome[1:]} estava atacad{_o(peca)} e continuou sem defesa: {final}"
            return (f"{nome[0].upper()}{nome[1:]} estava atacad{_o(peca)} {_por(m['atacante'])}, que vale menos, "
                    f"e ficou lá: {outro} ganhava material com {san}.")
        if como == "tirou_defensor":
            return f"Ao mover {_o(m['movida'])} {m['movida']}, {suj_min} deixou {nome} sem defesa: {final}"
        if como == "abriu_linha":
            return f"Ao mover {_o(m['movida'])} {m['movida']}, {suj_min} abriu caminho para {atacante} atacar {nome}: {final}"
        if m["sem_defesa"]:
            return f"Depois deste lance, {nome} ficava sem defesa: {final}"
        return f"Depois deste lance, {final}"
    if tipo in TATICAS:
        return f"Este lance permitia {_tatica(m, presente=False)}."
    if tipo == "promocao":
        return f"Este lance deixava {outro} promover o peão com {san}."
    if tipo == "rei_exposto":
        dono = "Seu rei" if suj == "Você" else f"O rei d{suj[0].lower()}{suj[1:]}"  # "O rei do computador"
        return f"{dono} ainda está no centro, sem roque, e a coluna {m['coluna']} está aberta: fica mais fácil atacá-lo."
    return ""


def _frase_melhor(m: dict, suj: str, feito: bool) -> str:
    """O que o melhor lance fazia: escapou (`feito=False`) ou foi aproveitado (`feito=True`)."""
    tipo = m["tipo"]
    san = _pt(m.get("san"))
    if tipo == "mate":
        if feito:
            return "Xeque-mate!" if m["em"] == 0 else f"{suj} achou o caminho do xeque-mate (mate em {m['em']})."
        if m["em"] == 1:
            return f"Havia xeque-mate em um lance: {san}."
        return f"Havia um xeque-mate forçado em {m['em']} lances, começando com {san}."
    if tipo == "pendurada":
        nome = _nome(m)
        if m["como"] == "recaptura":
            return "" if feito else f"Faltou recapturar: {san} tomava de volta {nome}."
        if m["como"] == "recupera":
            return "" if feito else f"Faltou responder à captura: {san} recuperava o material, capturando {nome}."
        if m["como"] == "de_graca":
            return f"{suj} capturou {nome} de graça." if feito else f"{suj} podia capturar {nome} de graça com {san}."
        atacante = m["atacante"]["peca"]
        if feito:
            return f"{suj} ganhou material: {_o(atacante)} {atacante} capturou {nome}, que vale mais."
        return f"{suj} podia ganhar material com {san}: {_o(atacante)} {atacante} captura {nome}, que vale mais."
    if tipo in TATICAS:
        if feito:
            return f"{suj} aproveitou {_tatica(m, presente=True)}."
        return f"Havia {_tatica(m, presente=False)}."
    if tipo == "promocao":
        return "" if feito else f"{suj} podia promover o peão com {san}."
    return ""


def frase(motivos: list[dict], classificacao: str, voce_jogou: bool, so_jogado: bool = False,
          adversario: str = "o computador") -> str:
    """A explicação do lance em uma ou duas frases curtas ("" se não houver motivo seguro).

    `voce_jogou`: o lance é do jogador (senão, do adversário). `so_jogado`: só o que deu errado,
    sem contar o melhor lance (no "Tentar de novo", a resposta não pode aparecer antes da hora).
    `adversario`: como chamar o outro lado, com o artigo: "o computador" (partidas do app) ou
    "o adversário" (partidas importadas, contra uma pessoa).
    """
    suj, outro = ("Você", adversario) if voce_jogou else (adversario[0].upper() + adversario[1:], "você")
    if classificacao == "melhor":
        m = _primeiro(motivos, "melhor", ORDEM_MELHOR)
        return _frase_melhor(m, suj, feito=True) if m else ""
    partes = []
    jogado = _primeiro(motivos, "jogado", ORDEM_JOGADO)
    if jogado:
        partes.append(_frase_jogado(jogado, suj, outro))
    rei = _primeiro(motivos, "jogado", ("rei_exposto",))
    if not so_jogado:
        melhor = _primeiro(motivos, "melhor", ORDEM_MELHOR)
        if melhor:
            partes.append(_frase_melhor(melhor, suj, feito=False))
        elif rei and rei.get("roque"):
            if not jogado:
                partes.append(_frase_jogado(rei, suj, outro))
            partes.append(f"Fazer o roque ({_pt(rei['roque'])}) punha o rei em segurança.")
    if not partes and rei:
        partes.append(_frase_jogado(rei, suj, outro))
    texto = " ".join(p for p in partes[:2] if p)
    return texto[0].upper() + texto[1:] if texto else ""
