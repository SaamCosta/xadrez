"""Rating estimado em partidas (5.4): Glicko-2 (glicko2.py) pelos resultados contra os níveis do computador.

O rating é **refeito a partir das partidas** a cada pedido (nada é gravado em `ratings`): as partidas são a
fonte da verdade. Apagar uma partida, ou recalibrar o "Elo aprox." de um nível em `adversario.NIVEIS`, muda o
rating e o histórico inteiro na hora. Mesmo com centenas de partidas a conta leva poucos milissegundos.

Quais partidas entram:
- as do app, Treino e Livre, terminadas, contra um nível (o adversário tem o "Elo aprox." do nível e um desvio
  fixo `RD_NIVEL`, porque esse Elo é uma estimativa);
- **não** entram: as importadas (o rating do Lichess e o do Chess.com são de outra escala e de outro grupo
  de jogadores; o painel mostra o rating de cada site à parte), as que começaram **a partir de uma posição**
  ("Jogar daqui", "Jogar a partir daqui" das aberturas: a posição pode já estar ganha ou perdida) e as
  **muito curtas** (menos de `MEIOS_LANCES_MINIMOS` meios-lances, a não ser que tenham acabado em xeque-mate:
  desistir no 3º lance ou perder por tempo sem jogar é teste ou engano, não um resultado).

Cada partida é um período de rating (como os puzzles); a incerteza cresce com os dias sem partidas.
"""

import re
from datetime import date

import chess

from . import glicko2
from .adversario import NIVEIS

RD_NIVEL = 150.0            # incerteza do "Elo aprox." de cada nível (estimado, não medido contra pessoas)
MEIOS_LANCES_MINIMOS = 10   # partidas mais curtas só contam se acabaram em xeque-mate
ELO_DOS_NIVEIS = {numero: int(re.sub(r"\D", "", n.elo)) for numero, n in NIVEIS.items()}  # "~2300+" → 2300

FORA = {
    "posicao": "começaram a partir de uma posição",
    "curta": "muito curtas (menos de 5 lances de cada lado)",
}


def pontos_do_jogador(resultado: str, cor_jogador: str) -> float | None:
    """1 (venceu), 0,5 (empate), 0 (perdeu) ou None (em andamento)."""
    if resultado == "1/2-1/2":
        return 0.5
    if resultado not in ("1-0", "0-1"):
        return None
    return 1.0 if (resultado == "1-0") == (cor_jogador == "brancas") else 0.0


def de_uma_posicao(fen_inicial: str | None) -> bool:
    """A partida começou de uma posição diferente da inicial? (Só as quatro primeiras partes da FEN contam.)"""
    if not fen_inicial:
        return False
    return fen_inicial.split()[:4] != chess.STARTING_FEN.split()[:4]


def motivo_fora(partida: dict) -> str | None:
    """Por que a partida não entra no rating (uma chave de FORA), ou None se ela entra.
    `partida` precisa de: fen_inicial, lances (meios-lances) e motivo_fim."""
    if de_uma_posicao(partida.get("fen_inicial")):
        return "posicao"
    if (partida.get("lances") or 0) < MEIOS_LANCES_MINIMOS and partida.get("motivo_fim") != "xeque-mate":
        return "curta"
    return None


def nivel_indicado(valor: float | None) -> int:
    """O nível cujo Elo aproximado está mais perto do rating (no empate, o mais fraco). Sem rating: o 1."""
    if valor is None:
        return 1
    return min(ELO_DOS_NIVEIS, key=lambda n: (abs(ELO_DOS_NIVEIS[n] - valor), n))


def _dia(texto: str) -> date:
    return date.fromisoformat(texto[:10])


def calcular(partidas: list[dict], hoje: date) -> dict:
    """O rating depois de todas as partidas (na ordem de `partidas`, a mais antiga primeiro).

    Cada partida: id, nivel, cor_jogador, resultado, motivo_fim, lances, fen_inicial e quando (data ISO).
    Devolve o rating atual (com a incerteza dos dias parados até `hoje`), o histórico (um ponto por partida
    contada), quantas ficaram de fora e por quê, e os resultados contra cada nível."""
    rating = glicko2.Rating()
    ultimo_dia: date | None = None
    historico: list[dict] = []
    fora = {chave: 0 for chave in FORA}
    por_nivel: dict[int, dict] = {}
    for p in partidas:
        pontos = pontos_do_jogador(p["resultado"], p["cor_jogador"])
        if pontos is None or p.get("nivel") not in ELO_DOS_NIVEIS:
            continue
        motivo = motivo_fora(p)
        if motivo:
            fora[motivo] += 1
            continue
        dia = _dia(p["quando"])
        if ultimo_dia is not None:
            rating = glicko2.envelhecer(rating, (dia - ultimo_dia).days)
        ultimo_dia = dia
        antes = rating
        rating = glicko2.atualizar(rating, [(ELO_DOS_NIVEIS[p["nivel"]], RD_NIVEL, pontos)])
        historico.append({"partida": p["id"], "em": p["quando"], "nivel": p["nivel"], "pontos": pontos,
                          "antes": round(antes.valor), "valor": round(rating.valor), "rd": round(rating.rd)})
        placar = por_nivel.setdefault(p["nivel"], {"vitorias": 0, "empates": 0, "derrotas": 0})
        placar["vitorias" if pontos == 1 else "empates" if pontos == 0.5 else "derrotas"] += 1
    atual = glicko2.envelhecer(rating, (hoje - ultimo_dia).days) if ultimo_dia else rating
    jogos = len(historico)
    return {
        "valor": round(atual.valor) if jogos else None,
        "rd": round(atual.rd),
        "provisorio": atual.provisorio,
        "jogos": jogos,
        "fora": fora,
        "historico": historico,
        "nivel_indicado": nivel_indicado(atual.valor if jogos else None),
        "por_nivel": [{"nivel": n, "nome": NIVEIS[n].nome, "elo": NIVEIS[n].elo, **por_nivel[n]}
                      for n in sorted(por_nivel)],
    }
