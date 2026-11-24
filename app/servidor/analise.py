"""Análise de partidas: avaliação lance a lance, classificação e precisão (subfase 2.1).

Como funciona:
1. O Stockfish avalia cada posição da partida (a inicial e a de depois de cada lance),
   em profundidade fixa (padrão 16) ou com tempo fixo por posição. Cada posição é um
   pedido separado na fila do motor, com prioridade baixa: as partidas passam na frente.
2. Para cada lance: a avaliação antes e depois, o melhor lance, a linha principal (PV)
   e a perda em win% (chance de vitória, fórmula do Lichess) de quem jogou.
3. Classificação pela perda (limites em LIMITES): melhor, bom, imprecisão, erro e
   capivarada. Também marca mate perdido e mate permitido.
4. Precisão de cada jogador pela fórmula do Lichess, com a média ponderada pela
   "agitação" da partida (desvio-padrão da win% numa janela de lances), combinada
   com a média harmônica (que pesa mais os lances ruins).

Os centipeões do Stockfish 19 "achatam" nas vantagens grandes (ver ROADMAP, seção 4).
A win% já trata disso: a perda de chance de vitória quase não muda entre +7 e +9, mas
cai muito de 0 para -7. Como no Lichess, os centipeões são limitados a ±1000 e um mate
conta como ±1000.

A análise roda numa thread própria (Analisador), com progresso, cancelamento e
resultado gravado no banco (analises_partidas e analises_lances).

Os motivos táticos e a frase de cada lance (subfase 2.3, motivos.py) são calculados a partir do
que fica gravado: ao gravar a análise e, para análises antigas (ou de outra versão dos
detectores), na primeira leitura, sem chamar o Stockfish de novo.
"""

import json
import logging
import math
import statistics
import threading
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

import chess
import chess.engine

from . import motivos as mo
from .adversario import win_pct
from .motor import PRIORIDADE_ANALISE, PRIORIDADE_PARTIDA, Motor, MotorIndisponivel
from .partidas import ErroPartida, Partidas, agora_texto, fim_pelas_regras, ler_pgn

log = logging.getLogger(__name__)

# Perda de win% a partir da qual o lance vira imprecisão, erro e capivarada
LIMITES = {"imprecisao": 5.0, "erro": 10.0, "capivarada": 20.0}
CLASSES = ("melhor", "bom", "imprecisao", "erro", "capivarada")
TETO_CP = 1000  # como no Lichess: centipeões limitados a ±1000; mate = ±1000
PROFUNDIDADE_PADRAO = 16
TEMPO_MAXIMO_S = 4.0  # teto de cada posição na busca por profundidade
PV_MAXIMO = 10  # meios-lances guardados da linha principal
_MATE_GRANDE = 100_000


class AnaliseCancelada(Exception):
    """O usuário cancelou (ou o app está fechando)."""


# ---- Contas (sem motor) ------------------------------------------------------------------

def win_do_score(score: chess.engine.Score) -> float:
    """Win% (0 a 100) de uma avaliação, já no ponto de vista de quem interessa."""
    cp = score.score(mate_score=_MATE_GRANDE)
    return win_pct(max(-TETO_CP, min(TETO_CP, cp)))


def classe_pela_perda(perda: float) -> str:
    if perda >= LIMITES["capivarada"]:
        return "capivarada"
    if perda >= LIMITES["erro"]:
        return "erro"
    if perda >= LIMITES["imprecisao"]:
        return "imprecisao"
    return "bom"


def precisao_do_lance(win_antes: float, win_depois: float) -> float:
    """Precisão (0 a 100) de um lance, pela perda de win% de quem jogou (fórmula do Lichess)."""
    if win_depois >= win_antes:
        return 100.0
    bruta = 103.1668100711649 * math.exp(-0.04354415386753951 * (win_antes - win_depois)) - 3.166924740191411
    return max(0.0, min(100.0, bruta + 1))  # +1: bônus do Lichess pela análise imperfeita


def _dando_mate(score: chess.engine.Score) -> bool:
    return score.is_mate() and score.score(mate_score=_MATE_GRANDE) > 0


def _levando_mate(score: chess.engine.Score) -> bool:
    return score.is_mate() and score.score(mate_score=_MATE_GRANDE) < 0


@dataclass
class Classificacao:
    perda: float
    classe: str
    precisao: float
    mate_perdido: bool = False
    mate_permitido: bool = False


def classificar(antes: chess.engine.PovScore, depois: chess.engine.PovScore, cor: chess.Color,
                foi_o_melhor: bool) -> Classificacao:
    """Classifica o lance de `cor` pela avaliação antes e depois dele."""
    a, d = antes.pov(cor), depois.pov(cor)
    win_a, win_d = win_do_score(a), win_do_score(d)
    perda = max(0.0, win_a - win_d)
    precisao = precisao_do_lance(win_a, win_d)
    if foi_o_melhor:
        # O lance do motor nunca "perde" mate: se a conta mudou, foi o horizonte da busca
        return Classificacao(perda, "melhor", precisao)
    mate_perdido = _dando_mate(a) and not _dando_mate(d)
    mate_permitido = not _levando_mate(a) and _levando_mate(d)
    classe = classe_pela_perda(perda)
    if (mate_perdido or mate_permitido) and classe == "bom":
        classe = "imprecisao"  # deixar escapar (ou permitir) um mate é sempre pelo menos uma imprecisão
    return Classificacao(perda, classe, precisao, mate_perdido, mate_permitido)


def precisao_da_partida(wins_brancas: list[float], brancas_comecam: bool = True) -> dict[str, float | None]:
    """Precisão de cada lado, como no Lichess.

    `wins_brancas`: win% das brancas em cada posição (a inicial e depois de cada lance).
    Cada lance pesa conforme o desvio-padrão da win% numa janela em volta dele (lances em
    momentos agitados pesam mais); o resultado é a média entre a média ponderada e a
    média harmônica das precisões dos lances.
    """
    n_lances = len(wins_brancas) - 1
    if n_lances < 1:
        return {"brancas": None, "pretas": None}
    janela = min(max(2, n_lances // 10), 8, len(wins_brancas))
    janelas = [wins_brancas[:janela]] * (janela - 2)
    janelas += [wins_brancas[i:i + janela] for i in range(len(wins_brancas) - janela + 1)]
    pesos = [max(0.5, min(12.0, statistics.pstdev(j))) for j in janelas]
    por_cor: dict[str, list[tuple[float, float]]] = {"brancas": [], "pretas": []}
    for i in range(n_lances):
        brancas = (i % 2 == 0) == brancas_comecam
        antes, depois = wins_brancas[i], wins_brancas[i + 1]
        if not brancas:
            antes, depois = 100 - antes, 100 - depois
        por_cor["brancas" if brancas else "pretas"].append((precisao_do_lance(antes, depois), pesos[i]))
    resultado: dict[str, float | None] = {}
    for cor, itens in por_cor.items():
        if not itens:
            resultado[cor] = None
            continue
        ponderada = sum(p * w for p, w in itens) / sum(w for _, w in itens)
        harmonica = len(itens) / sum(1 / max(1.0, p) for p, _ in itens)
        resultado[cor] = (ponderada + harmonica) / 2
    return resultado


# ---- Avaliação com o motor -----------------------------------------------------------------

@dataclass
class Posicao:
    score: chess.engine.PovScore
    melhor: chess.Move | None
    pv: list[chess.Move]


def avaliar_posicao(motor: Motor, board: chess.Board, limite: chess.engine.Limit, jogo: object = None,
                    prioridade: int = PRIORIDADE_ANALISE) -> Posicao:
    """Avaliação, melhor lance e linha principal. Posições finais (mate, empate) vêm das regras."""
    fim = fim_pelas_regras(board)
    if fim and fim[1] == "xeque-mate":
        return Posicao(chess.engine.PovScore(chess.engine.Mate(0), board.turn), None, [])
    if fim:
        return Posicao(chess.engine.PovScore(chess.engine.Cp(0), board.turn), None, [])
    info = motor.analisar(board, limite, jogo=jogo, prioridade=prioridade)[0]
    pv = info.get("pv", [])[:PV_MAXIMO]
    return Posicao(info["score"], pv[0] if pv else None, pv)


def limite_da_config(config: dict) -> chess.engine.Limit:
    """Profundidade fixa (com teto de tempo) ou tempo fixo por posição, conforme config.json."""
    tempo = config.get("tempo_por_lance_s")
    if isinstance(tempo, (int, float)) and not isinstance(tempo, bool) and tempo > 0:
        return chess.engine.Limit(time=max(0.05, min(30.0, float(tempo))))
    profundidade = config.get("profundidade")
    if not isinstance(profundidade, int) or isinstance(profundidade, bool) or not 6 <= profundidade <= 30:
        profundidade = PROFUNDIDADE_PADRAO
    return chess.engine.Limit(depth=profundidade, time=TEMPO_MAXIMO_S)


def _san_da_linha(board: chess.Board, linha: list[chess.Move]) -> str:
    copia = board.copy(stack=False)
    sans = []
    for lance in linha:
        if not copia.is_legal(lance):
            break
        sans.append(copia.san(lance))
        copia.push(lance)
    return " ".join(sans)


@dataclass
class LanceAnalisado:
    ply: int  # 1 = primeiro lance da partida
    fen_antes: str
    lance: chess.Move
    san: str
    antes: chess.engine.PovScore
    depois: chess.engine.PovScore
    melhor: chess.Move | None
    pv_san: str
    classificacao: Classificacao
    cor: chess.Color


def analisar_lances(motor: Motor, board_final: chess.Board, limite: chess.engine.Limit, jogo: object = None,
                    ao_avancar: Callable[[int, int], None] | None = None,
                    cancelado: Callable[[], bool] | None = None) -> list[LanceAnalisado]:
    """Analisa todos os lances de `board_final` (com o histórico). `ao_avancar(feitos, total)` dá o progresso."""
    lances = list(board_final.move_stack)
    board = board_final.root()
    total = len(lances)
    posicoes: list[Posicao] = []
    analisados: list[LanceAnalisado] = []
    for i in range(total + 1):
        if cancelado and cancelado():
            raise AnaliseCancelada()
        posicoes.append(avaliar_posicao(motor, board, limite, jogo))
        if i > 0:
            analisados.append(_montar_lance(i, board_antes, lances[i - 1], posicoes[i - 1], posicoes[i]))
        if ao_avancar:
            ao_avancar(i, total)
        if i < total:
            board_antes = board.copy(stack=False)
            board.push(lances[i])
    return analisados


def _montar_lance(ply: int, board_antes: chess.Board, lance: chess.Move, antes: Posicao,
                  depois: Posicao) -> LanceAnalisado:
    cor = board_antes.turn
    return LanceAnalisado(
        ply=ply, fen_antes=board_antes.fen(), lance=lance, san=board_antes.san(lance),
        antes=antes.score, depois=depois.score, melhor=antes.melhor,
        pv_san=_san_da_linha(board_antes, antes.pv),
        classificacao=classificar(antes.score, depois.score, cor, lance == antes.melhor),
        cor=cor,
    )


def resumir(analisados: list[LanceAnalisado]) -> dict:
    """Precisão e contagem de cada classificação, por cor."""
    contagens = {cor: {**{c: 0 for c in CLASSES}, "mate_perdido": 0, "mate_permitido": 0}
                 for cor in ("brancas", "pretas")}
    for a in analisados:
        cont = contagens["brancas" if a.cor == chess.WHITE else "pretas"]
        cont[a.classificacao.classe] += 1
        cont["mate_perdido"] += a.classificacao.mate_perdido
        cont["mate_permitido"] += a.classificacao.mate_permitido
    if not analisados:
        return {"precisao": {"brancas": None, "pretas": None}, "contagens": contagens}
    wins = [win_do_score(analisados[0].antes.white())] + [win_do_score(a.depois.white()) for a in analisados]
    return {"precisao": precisao_da_partida(wins, analisados[0].cor == chess.WHITE), "contagens": contagens}


# ---- Banco ----------------------------------------------------------------------------------
# Avaliações gravadas do ponto de vista das brancas. mate 0 = a posição é xeque-mate.

def _para_banco(score: chess.engine.PovScore) -> tuple[int | None, int | None]:
    branco = score.white()
    if branco.is_mate():
        return None, branco.mate()
    return branco.score(), None


def _do_banco(cp: int | None, mate: int | None, quem_jogou: chess.Color) -> chess.engine.PovScore:
    if mate is None:
        return chess.engine.PovScore(chess.engine.Cp(cp or 0), chess.WHITE)
    if mate == 0:  # xeque-mate no tabuleiro: quem acabou de jogar venceu
        return chess.engine.PovScore(chess.engine.MateGiven, quem_jogou)
    return chess.engine.PovScore(chess.engine.Mate(mate), chess.WHITE)


COLUNAS_LANCE = ("ply", "fen_antes", "lance_uci", "lance_san", "aval_antes_cp", "aval_antes_mate", "aval_depois_cp",
                 "aval_depois_mate", "melhor_uci", "pv_san", "perda_win_pct", "classificacao", "precisao",
                 "mate_perdido", "mate_permitido", "motivos", "explicacao")


def gravar(partidas: Partidas, partida_id: int, analisados: list[LanceAnalisado], limite: chess.engine.Limit) -> None:
    """Grava a análise (substitui a anterior, se houver) e marca a partida como analisada."""
    resumo = resumir(analisados)
    registros = []
    for a in analisados:
        c = a.classificacao
        antes_cp, antes_mate = _para_banco(a.antes)
        depois_cp, depois_mate = _para_banco(a.depois)
        registros.append({
            "ply": a.ply, "fen_antes": a.fen_antes, "lance_uci": a.lance.uci(), "lance_san": a.san,
            "aval_antes_cp": antes_cp, "aval_antes_mate": antes_mate, "aval_depois_cp": depois_cp,
            "aval_depois_mate": depois_mate, "melhor_uci": a.melhor.uci() if a.melhor else None,
            "pv_san": a.pv_san, "perda_win_pct": round(c.perda, 2), "classificacao": c.classe,
            "precisao": round(c.precisao, 2), "mate_perdido": int(c.mate_perdido),
            "mate_permitido": int(c.mate_permitido),
        })
    # Subfase 2.3: os motivos e a frase são refeitos junto com a análise ("Analisar de novo")
    lados = _lados(partidas, partida_id)
    for registro, motivos in zip(registros, mo.motivos_da_partida(registros)):
        registro["motivos"] = mo.para_json(motivos)
        registro["explicacao"] = _explicacao(registro, motivos, lados["cor"], lados["adversario"])
    linhas = [(partida_id, *(r[k] for k in COLUNAS_LANCE)) for r in registros]
    profundidade = limite.depth if limite.depth is not None else None
    tempo = limite.time if limite.depth is None else None
    with partidas.transacao() as conexao:
        # Subfase 5.1: as explicações da IA sobrevivem ao "Analisar de novo". Cada uma guarda a chave
        # dos dados que a IA recebeu; se a nova análise mudar esses dados, ela deixa de ser mostrada
        # (explicacoes_ia.guardadas) e é refeita só quando o jogador pedir.
        da_ia = conexao.execute("SELECT ply, explicacao_ia FROM analises_lances WHERE partida_id = ?"
                                " AND explicacao_ia IS NOT NULL", (partida_id,)).fetchall()
        conexao.execute("DELETE FROM analises_lances WHERE partida_id = ?", (partida_id,))
        conexao.executemany(
            f"INSERT INTO analises_lances (partida_id, {', '.join(COLUNAS_LANCE)})"
            f" VALUES ({', '.join('?' * (len(COLUNAS_LANCE) + 1))})",
            linhas,
        )
        conexao.executemany("UPDATE analises_lances SET explicacao_ia = ? WHERE partida_id = ? AND ply = ?",
                            [(texto, partida_id, ply) for ply, texto in da_ia])
        # O resumo da IA (resumo_ia, migração 6) também fica: o UPSERT só troca as colunas da análise
        conexao.execute(
            "INSERT INTO analises_partidas (partida_id, analisada_em, profundidade, tempo_por_lance_s,"
            " precisao_brancas, precisao_pretas, contagens) VALUES (?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT (partida_id) DO UPDATE SET analisada_em = excluded.analisada_em,"
            " profundidade = excluded.profundidade, tempo_por_lance_s = excluded.tempo_por_lance_s,"
            " precisao_brancas = excluded.precisao_brancas, precisao_pretas = excluded.precisao_pretas,"
            " contagens = excluded.contagens",
            (partida_id, agora_texto(), profundidade, tempo, resumo["precisao"]["brancas"],
             resumo["precisao"]["pretas"], json.dumps(resumo["contagens"])),
        )
        conexao.execute("UPDATE partidas SET analisada = 1 WHERE id = ?", (partida_id,))


def _cor_do_jogador(partidas: Partidas, partida_id: int) -> chess.Color:
    linha = partidas.consultar("SELECT cor_jogador FROM partidas WHERE id = ?", (partida_id,))
    return chess.BLACK if linha and linha[0]["cor_jogador"] == "pretas" else chess.WHITE


def _lados(partidas: Partidas, partida_id: int) -> dict:
    """A cor do jogador e como chamar o adversário nas frases ("o computador" ou, nas importadas, "o adversário")."""
    try:
        return partidas.lados(partida_id)
    except ErroPartida:
        return {"cor": chess.WHITE, "adversario": "o computador", "humano": False}


def _explicacao(linha, motivos: list[dict], cor_jogador: chess.Color, adversario: str = "o computador") -> str:
    quem = chess.Board(linha["fen_antes"]).turn
    return mo.frase(motivos, linha["classificacao"], voce_jogou=quem == cor_jogador, adversario=adversario)


def motivos_gravados(partidas: Partidas, partida_id: int, linhas: list) -> list[list[dict]]:
    """Os motivos de cada lance. Se faltarem (análise anterior à 2.3) ou forem de outra versão dos
    detectores, são calculados agora, a partir do que já está gravado, e guardados no banco."""
    motivos = [mo.de_json(linha["motivos"]) for linha in linhas]
    if all(m is not None for m in motivos):
        return motivos
    motivos = mo.motivos_da_partida(linhas)
    lados = _lados(partidas, partida_id)
    with partidas.transacao() as conexao:
        conexao.executemany(
            "UPDATE analises_lances SET motivos = ?, explicacao = ? WHERE partida_id = ? AND ply = ?",
            [(mo.para_json(m), _explicacao(linha, m, lados["cor"], lados["adversario"]), partida_id, linha["ply"])
             for linha, m in zip(linhas, motivos)],
        )
    log.info("Motivos calculados para a partida %d", partida_id)
    return motivos


def _arredondar(valor: float | None) -> float | None:
    return round(valor, 1) if valor is not None else None


def ler(partidas: Partidas, partida_id: int) -> dict | None:
    """A análise gravada da partida, ou None se ainda não foi analisada."""
    resumo = partidas.consultar("SELECT * FROM analises_partidas WHERE partida_id = ?", (partida_id,))
    if not resumo:
        return None
    r = resumo[0]
    lances = []
    linhas = partidas.consultar("SELECT * FROM analises_lances WHERE partida_id = ? ORDER BY ply", (partida_id,))
    lados = _lados(partidas, partida_id)
    for linha, motivos in zip(linhas, motivos_gravados(partidas, partida_id, linhas)):
        board = chess.Board(linha["fen_antes"])
        quem = board.turn
        antes = _do_banco(linha["aval_antes_cp"], linha["aval_antes_mate"], quem)
        depois = _do_banco(linha["aval_depois_cp"], linha["aval_depois_mate"], quem)
        melhor = chess.Move.from_uci(linha["melhor_uci"]) if linha["melhor_uci"] else None
        lances.append({
            "ply": linha["ply"],
            "cor": "brancas" if quem == chess.WHITE else "pretas",
            "uci": linha["lance_uci"],
            "san": linha["lance_san"],
            "classificacao": linha["classificacao"],
            "perda": linha["perda_win_pct"],
            "precisao": linha["precisao"],
            "mate_perdido": bool(linha["mate_perdido"]),
            "mate_permitido": bool(linha["mate_permitido"]),
            "melhor_uci": linha["melhor_uci"],
            "melhor_san": board.san(melhor) if melhor and board.is_legal(melhor) else None,
            "pv_san": linha["pv_san"] or "",
            # Avaliações e win% do ponto de vista das brancas (para o gráfico da 2.2)
            "aval_antes": {"cp": linha["aval_antes_cp"], "mate": linha["aval_antes_mate"]},
            "aval_depois": {"cp": linha["aval_depois_cp"], "mate": linha["aval_depois_mate"]},
            "win_antes": round(win_do_score(antes.white()), 1),
            "win_depois": round(win_do_score(depois.white()), 1),
            # Subfase 2.3: motivos táticos e a frase (refeita a partir deles, sempre com o texto atual)
            "motivos": motivos,
            "explicacao": _explicacao(linha, motivos, lados["cor"], lados["adversario"]),
        })
    return {
        "analisada_em": r["analisada_em"],
        "profundidade": r["profundidade"],
        "tempo_por_lance_s": r["tempo_por_lance_s"],
        "precisao": {"brancas": _arredondar(r["precisao_brancas"]), "pretas": _arredondar(r["precisao_pretas"])},
        "contagens": json.loads(r["contagens"]),
        "lances": lances,
    }


# ---- "Tentar de novo" (revisão, subfase 2.2) ------------------------------------------------

def conferir_tentativa(motor: Motor, partidas: Partidas, partida_id: int, ply: int, uci: str) -> dict:
    """Confere um lance que o jogador tentou no lugar do lance `ply` da partida.

    A avaliação de antes é a da análise gravada; a de depois é calculada agora, na mesma
    profundidade da análise e com a prioridade de partida (o jogador está esperando).
    "acertou" = o lance seria classificado como melhor ou bom (sem deixar escapar mate).
    Quando não acerta, `explicacao` diz o que a resposta do adversário mostra (motivos da 2.3), sem
    revelar o melhor lance.
    """
    linhas = partidas.consultar(
        "SELECT l.*, p.profundidade, p.tempo_por_lance_s FROM analises_lances l"
        " JOIN analises_partidas p ON p.partida_id = l.partida_id WHERE l.partida_id = ? AND l.ply = ?",
        (partida_id, ply),
    )
    if not linhas:
        raise ErroPartida("Esse lance ainda não foi analisado. Analise a partida primeiro.", 404)
    linha = linhas[0]
    board = chess.Board(linha["fen_antes"])
    try:
        lance = chess.Move.from_uci(uci)
    except (ValueError, TypeError):
        raise ErroPartida("Lance em formato inválido.") from None
    if not board.is_legal(lance):
        raise ErroPartida("Esse lance não é permitido pelas regras.")
    cor = board.turn
    san = board.san(lance)
    resposta = {"uci": uci, "san": san, "igual_ao_jogado": uci == linha["lance_uci"],
                "melhor": uci == linha["melhor_uci"], "motivos": [], "explicacao": ""}
    if resposta["igual_ao_jogado"]:
        resposta.update(classificacao=linha["classificacao"], perda=linha["perda_win_pct"],
                        mate_perdido=bool(linha["mate_perdido"]), mate_permitido=bool(linha["mate_permitido"]))
    else:
        antes = _do_banco(linha["aval_antes_cp"], linha["aval_antes_mate"], cor)
        limite = limite_da_config({"profundidade": linha["profundidade"],
                                   "tempo_por_lance_s": linha["tempo_por_lance_s"]})
        depois_board = board.copy(stack=False)
        depois_board.push(lance)
        # O lance do motor não precisa de conta: já é o melhor
        if resposta["melhor"]:
            c = Classificacao(0.0, "melhor", 100.0)
        else:
            posicao = avaliar_posicao(motor, depois_board, limite, jogo=("tentativa", partida_id),
                                      prioridade=PRIORIDADE_PARTIDA)
            c = classificar(antes, posicao.score, cor, False)
            mate_contra = posicao.score.pov(not cor).mate()
            motivos = mo.motivos_da_tentativa(linha["fen_antes"], uci, posicao.pv, c.classe, c.mate_permitido,
                                              mate_contra if mate_contra and mate_contra > 0 else None)
            resposta.update(motivos=motivos, explicacao=mo.frase(motivos, c.classe, voce_jogou=True, so_jogado=True,
                                                                 adversario=_lados(partidas, partida_id)["adversario"]))
        resposta.update(classificacao=c.classe, perda=round(c.perda, 1), mate_perdido=c.mate_perdido,
                        mate_permitido=c.mate_permitido)
    resposta["acertou"] = (resposta["classificacao"] in ("melhor", "bom") and not resposta["mate_perdido"]
                           and not resposta["mate_permitido"])
    # Melhorou em relação ao lance da partida, mesmo sem chegar a "bom"
    resposta["melhorou"] = not resposta["igual_ao_jogado"] and resposta["perda"] < (linha["perda_win_pct"] or 0) - 2
    return resposta


# ---- Análise em segundo plano ---------------------------------------------------------------

@dataclass
class Tarefa:
    partida_id: int
    refazer: bool = False
    estado: str = "na_fila"  # na_fila, analisando, concluida, cancelada, erro
    feitos: int = 0
    total: int = 0
    mensagem: str = ""
    cancelar: threading.Event = field(default_factory=threading.Event)

    @property
    def ativa(self) -> bool:
        return self.estado in ("na_fila", "analisando")

    def situacao(self) -> dict:
        return {"estado": self.estado, "feitos": self.feitos, "total": self.total, "mensagem": self.mensagem}


class Analisador:
    """Fila de análises: uma partida de cada vez, numa thread própria.

    `config` devolve a seção "analise" do config.json (lida a cada análise).
    """

    def __init__(self, motor: Motor, partidas: Partidas, config: Callable[[], dict] = dict):
        self.motor = motor
        self.partidas = partidas
        self.config = config
        self._tarefas: dict[int, Tarefa] = {}
        self._fila: deque[Tarefa] = deque()
        self._condicao = threading.Condition()
        self._thread: threading.Thread | None = None
        self._encerrado = False

    def agendar(self, partida_id: int, refazer: bool = False) -> dict:
        """Põe a partida na fila (se já não estiver) e devolve a situação."""
        self.partidas.para_analise(partida_id)  # confere se existe, terminou e tem lances
        with self._condicao:
            if self._encerrado:
                raise ErroPartida("O app está fechando.", 409)
            tarefa = self._tarefas.get(partida_id)
            if tarefa and tarefa.ativa:
                return tarefa.situacao()
            if not refazer and ler(self.partidas, partida_id) is not None:
                self._tarefas.pop(partida_id, None)
                return {"estado": "concluida", "feitos": 0, "total": 0, "mensagem": ""}
            tarefa = Tarefa(partida_id, refazer)
            self._tarefas[partida_id] = tarefa
            self._fila.append(tarefa)
            self._garantir_thread()
            self._condicao.notify()
            log.info("Partida %d na fila de análise", partida_id)
            return tarefa.situacao()

    def cancelar(self, partida_id: int) -> dict:
        with self._condicao:
            tarefa = self._tarefas.get(partida_id)
            if tarefa and tarefa.ativa:
                tarefa.cancelar.set()
                if tarefa.estado == "na_fila":
                    self._fila.remove(tarefa)
                    tarefa.estado = "cancelada"
                    tarefa.mensagem = "Análise cancelada."
                return tarefa.situacao()
        return {"estado": "nenhuma", "feitos": 0, "total": 0, "mensagem": ""}

    def pendentes(self) -> list[tuple[int, bool]]:
        """(partida, refazer) das análises na fila ou em andamento, na ordem: a troca de perfil (8.3) as põe
        de volta na fila quando o perfil abre de novo."""
        with self._condicao:
            analisando = [t for t in self._tarefas.values() if t.estado == "analisando"]
            return [(t.partida_id, t.refazer) for t in analisando + list(self._fila)]

    def situacao(self, partida_id: int) -> dict:
        """Situação da análise; quando há análise gravada, ela vem em "analise"."""
        with self._condicao:
            tarefa = self._tarefas.get(partida_id)
            resposta = tarefa.situacao() if tarefa else {"estado": "nenhuma", "feitos": 0, "total": 0, "mensagem": ""}
        if resposta["estado"] != "analisando":
            resposta["analise"] = ler(self.partidas, partida_id)
            if resposta["analise"] and resposta["estado"] == "nenhuma":
                resposta["estado"] = "concluida"
        return resposta

    def tentar(self, partida_id: int, ply: int, uci: str) -> dict:
        """"Tentar de novo": confere o lance que o jogador tentou no lugar do lance `ply`."""
        return conferir_tentativa(self.motor, self.partidas, partida_id, ply, uci)

    def encerrar(self) -> None:
        with self._condicao:
            self._encerrado = True
            for tarefa in self._tarefas.values():
                tarefa.cancelar.set()
            self._fila.clear()
            self._condicao.notify_all()
            thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=TEMPO_MAXIMO_S + 2)

    # ---- Thread --------------------------------------------------------------------------

    def _garantir_thread(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._trabalhar, name="analise", daemon=True)
            self._thread.start()

    def _trabalhar(self) -> None:
        while True:
            with self._condicao:
                while not self._fila and not self._encerrado:
                    self._condicao.wait()
                if self._encerrado:
                    return
                tarefa = self._fila.popleft()
                tarefa.estado = "analisando"
            self._executar(tarefa)

    def _executar(self, tarefa: Tarefa) -> None:
        pid = tarefa.partida_id
        try:
            linha = self.partidas.para_analise(pid)
            board = ler_pgn(linha["pgn"], linha["fen_inicial"])
            tarefa.total = len(board.move_stack)
            limite = limite_da_config(self.config() or {})

            def ao_avancar(feitos: int, total: int) -> None:
                tarefa.feitos = feitos

            # Um "jogo" novo a cada análise: o motor limpa a memória (ucinewgame) e o resultado é repetível
            analisados = analisar_lances(self.motor, board, limite, jogo=object(), ao_avancar=ao_avancar,
                                         cancelado=tarefa.cancelar.is_set)
            if tarefa.cancelar.is_set():
                raise AnaliseCancelada()
            gravar(self.partidas, pid, analisados, limite)
            tarefa.estado, tarefa.mensagem = "concluida", ""
            log.info("Partida %d analisada (%d lances)", pid, len(analisados))
        except AnaliseCancelada:
            tarefa.estado, tarefa.mensagem = "cancelada", "Análise cancelada."
            log.info("Análise da partida %d cancelada", pid)
        except MotorIndisponivel as erro:
            tarefa.estado, tarefa.mensagem = "erro", str(erro)
            log.error("Análise da partida %d: %s", pid, erro)
        except ErroPartida as erro:
            tarefa.estado, tarefa.mensagem = "erro", erro.mensagem
        except Exception:
            tarefa.estado, tarefa.mensagem = "erro", "Algo deu errado na análise. Os detalhes foram gravados no log."
            log.exception("Erro na análise da partida %d", pid)
