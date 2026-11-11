"""Mede os finais (4.4): joga cada posição com o Stockfish no lugar do jogador, pelo juiz de verdade
(TreinoFinais, com o adversário de força máxima), e mostra em quantos lances o objetivo saiu.

Serve para conferir o limite de lances de um final novo (a regra da casa: o limite é cerca de 2 a 3
vezes o que o Stockfish precisa) e para ver se o juiz não marca falhas falsas.

Uso:
    .venv\\Scripts\\python.exe ferramentas\\medir_finais.py                    (todos, jogador com 0,3 s)
    .venv\\Scripts\\python.exe ferramentas\\medir_finais.py lucena,philidor 2  (só esses, 2 vezes cada)
    .venv\\Scripts\\python.exe ferramentas\\medir_finais.py todos 1 --profundidade 10
"""

import argparse
import random
import sys
import time
from pathlib import Path

import chess
import chess.engine

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.servidor.ajudas import material  # noqa: E402
from app.servidor.motor import Motor  # noqa: E402
from app.servidor.progresso_finais import ProgressoFinais  # noqa: E402
from app.servidor.treino_finais import TreinoFinais  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("finais", nargs="?", default="todos", help="ids separados por vírgula, ou 'todos'")
    parser.add_argument("vezes", nargs="?", type=int, default=1, help="quantas vezes jogar cada posição")
    parser.add_argument("--tempo", type=float, default=0.3, help="segundos por lance do jogador (Stockfish)")
    parser.add_argument("--profundidade", type=int, help="em vez do tempo, a profundidade do jogador")
    args = parser.parse_args()
    jogador = (chess.engine.Limit(depth=args.profundidade) if args.profundidade
               else chess.engine.Limit(time=args.tempo))

    motor = Motor()
    treino = TreinoFinais(ProgressoFinais(), motor, sorteio=random.Random(1))   # progresso só na memória
    escolhidos = None if args.finais == "todos" else set(args.finais.split(","))
    try:
        for final_id, final in treino.conteudo.finais.items():
            if escolhidos and final_id not in escolhidos:
                continue
            for numero, posicao in enumerate(final["posicoes"], start=1):
                for vez in range(1, args.vezes + 1):
                    inicio = time.time()
                    s = treino.sessao(treino.abrir(final_id)["estado"]["sessao"])
                    s.indice, s.board = numero - 1, chess.Board(posicao["fen"])
                    s.saldo_inicial = material(s.board, s.board.turn)
                    while not s.terminou:
                        lance = motor.analisar(s.board, jogador, jogo=f"jogador-{s.id}")[0]["pv"][0]
                        treino.lance(s.id, lance.uci())
                    print(f"{final_id:20s} posição {numero} ({vez}): {s.situacao:7s} em {s.lances_jogador:2d} lances "
                          f"(limite {final['objetivo']['lances']}), {time.time() - inicio:4.1f} s | {s.mensagem[:70]}",
                          flush=True)
    finally:
        motor.encerrar()


if __name__ == "__main__":
    main()
