"""As respostas dos exercícios conferidas com o Stockfish: o critério do `test_licoes_conteudo.py` (4.1), usado
também ao salvar as listas do professor (8.4), para não ir lance errado para os alunos.

- Exercício normal: as respostas aceitas têm de ser as melhores da posição (até FOLGA_ACEITAS abaixo do melhor
  lance), e nenhum lance fora da lista pode ser tão bom quanto elas (tem de ficar pelo menos DISTANCIA_MINIMA
  abaixo da pior resposta aceita); senão o aluno acertaria e a lição diria "errado".
- Com mate: as respostas dão o mate mais rápido; outro lance com o mesmo mate tem de estar na lista (ou ser um
  mate em 1, que a lição aceita sozinha quando a resposta dá mate).
- Exercício `conceitual` (a pergunta pede um tipo de lance: "defenda", "bloqueie"): as respostas só não podem
  ser lances ruins (perder mais de PERDA_CONCEITUAL).
- Erros comuns (exercício normal): o lance com retorno de erro é mesmo pior que a resposta.

As funções devolvem a lista dos problemas, em frases para quem escreveu o exercício (lances em português).
"""

import chess
import chess.engine

from .motor import PRIORIDADE_PARTIDA
from .notacao import san_para_pt

PROFUNDIDADE = chess.engine.Limit(depth=12)
MATE_CP = 100_000
FOLGA_ACEITAS = 80       # uma resposta aceita pode ficar até isto (centipeões) abaixo do melhor lance
DISTANCIA_MINIMA = 100   # um lance fora da lista tem de ficar pelo menos isto abaixo da pior resposta aceita
PERDA_CONCEITUAL = 150   # num exercício conceitual, a resposta não pode perder mais que isto

Notas = dict[str, tuple[int, int | None]]


def notas(motor, board: chess.Board, prioridade: int = PRIORIDADE_PARTIDA) -> Notas:
    """Cada lance legal -> (centipeões do ponto de vista de quem joga, mate em N ou None)."""
    infos = motor.analisar(board, PROFUNDIDADE, multipv=board.legal_moves.count(), jogo=board.fen(),
                           prioridade=prioridade)
    resultado = {}
    for info in infos:
        nota = info["score"].pov(board.turn)
        resultado[info["pv"][0].uci()] = (nota.score(mate_score=MATE_CP), nota.mate())
    return resultado


def da_mate(board: chess.Board, uci: str) -> bool:
    depois = board.copy(stack=False)
    depois.push_uci(uci)
    return depois.is_checkmate()


def _pt(board: chess.Board, uci: str) -> str:
    return san_para_pt(board.san(chess.Move.from_uci(uci)))


def _lista(nomes: list[str]) -> str:
    return nomes[0] if len(nomes) == 1 else ", ".join(nomes[:-1]) + " e " + nomes[-1]


def problemas_da_etapa(board: chess.Board, aval: Notas, etapa: dict, conceitual: bool) -> list[str]:
    """As respostas de uma etapa (um lance do jogador) contra as notas de todos os lances da posição."""
    if len(aval) < board.legal_moves.count():
        return ["o computador não conseguiu olhar todos os lances desta posição; tente de novo"]
    melhor_uci, (melhor_cp, melhor_mate) = max(aval.items(), key=lambda item: item[1][0])
    aceitas = [uci for uci in etapa["respostas"] if uci in aval]
    if not aceitas:
        return ["nenhuma resposta é um lance desta posição"]
    melhor = _pt(board, melhor_uci)
    problemas = []
    if conceitual:
        for uci in aceitas:
            cp, mate = aval[uci]
            if not ((mate is not None and mate > 0) or melhor_cp - cp <= PERDA_CONCEITUAL):
                problemas.append(f"a resposta {_pt(board, uci)} é um lance ruim: o computador acha {melhor} bem melhor")
        return problemas
    if melhor_mate is not None and melhor_mate > 0:
        for uci in aceitas:
            if aval[uci][1] != melhor_mate:
                problemas.append(f"{_pt(board, uci)} não dá o mate mais rápido: {melhor} dá mate em {melhor_mate}")
        outros = [uci for uci, (_, mate) in aval.items()
                  if uci not in aceitas and mate == melhor_mate and not (etapa["aceita_mate"] and da_mate(board, uci))]
        if outros:
            nomes = [_pt(board, uci) for uci in outros]
            verbo = "também dá" if len(nomes) == 1 else "também dão"
            problemas.append(f"{_lista(nomes)} {verbo} mate em {melhor_mate}: acrescente às respostas")
        return problemas
    pior_uci = min(aceitas, key=lambda uci: aval[uci][0])
    pior_aceita = aval[pior_uci][0]
    if melhor_cp - pior_aceita > FOLGA_ACEITAS:
        # A resposta está errada: dizer quais outros lances são "quase tão bons" quanto ela só confundiria
        problemas.append(f"o computador acha {melhor} bem melhor que a resposta {_pt(board, pior_uci)}")
        return problemas
    quase = [uci for uci, (cp, _) in aval.items() if uci not in aceitas and pior_aceita - cp < DISTANCIA_MINIMA]
    if quase:
        nomes = [_pt(board, uci) for uci in quase]
        verbo = "é quase tão bom" if len(nomes) == 1 else "são quase tão bons"
        problemas.append(f"{_lista(nomes)} {verbo} quanto a resposta: acrescente às respostas ou escolha outra posição")
    return problemas


def problemas_dos_erros(board: chess.Board, aval: Notas, etapa: dict) -> list[str]:
    """Num exercício normal, o lance com retorno de erro comum é mesmo pior que a (primeira) resposta."""
    resposta = etapa["respostas"][0] if etapa["respostas"] else None
    if resposta not in aval:
        return []
    return [f"o erro comum {_pt(board, uci)} não é pior que a resposta {_pt(board, resposta)}"
            for uci in etapa["erros"] if uci in aval and aval[uci][0] >= aval[resposta][0]]


def problemas_do_exercicio(passo: dict, notas_de) -> list[str]:
    """Todas as etapas de um exercício normalizado (licoes.py). `notas_de(board)` devolve as notas (com cache)."""
    board = chess.Board(passo["fen"])
    problemas = []
    for numero, etapa in enumerate(passo["etapas"], start=1):
        aval = notas_de(board)
        achados = problemas_da_etapa(board, aval, etapa, passo["conceitual"])
        if numero == 1 and not passo["conceitual"]:
            achados += problemas_dos_erros(board, aval, etapa)
        if len(passo["etapas"]) > 1:
            achados = [f"lance {numero}: {texto}" for texto in achados]
        problemas += achados
        if not etapa["respostas"]:
            break
        board.push_uci(etapa["respostas"][0])
        if etapa["adversario"]:
            board.push_uci(etapa["adversario"]["uci"])
    return problemas
