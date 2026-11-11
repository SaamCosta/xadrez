"""O conteúdo dos finais (app/conteudo/finais): tudo carrega sem problemas e, com o Stockfish, cada
posição é conferida (o objetivo é possível dentro do limite, com folga).

- Mate: o mate mais rápido cabe com folga (o limite dá pelo menos o dobro dos lances). Rei e torre contra
  rei sai sempre em até 16 lances, mas o Stockfish nem sempre enxerga o mate tão longe: aí basta a
  posição estar ganha e o limite ser o da regra dos 50 lances.
- Promover: a posição está ganha. Na "Oposição", só um lance vence (é o que a explicação promete).
- Empatar: a posição é de empate com a defesa certa, e algum lance perde (senão não seria um treino).
- E uma posição de cada final é jogada até o fim pelo próprio TreinoFinais, com o Stockfish no lugar do
  jogador: o objetivo tem de sair dentro do limite (as promoções, com folga; os empates, até o fim do limite),
  sem nenhuma falha falsa do juiz. Medido ao escrever, com todas as posições: ver o Registro de execução da
  4.4 no ROADMAP (e ferramentas/medir_finais.py).
"""

import random

import chess
import chess.engine
import pytest

from app.servidor import finais, licoes
from app.servidor.ajudas import material
from app.servidor.progresso_finais import ProgressoFinais
from app.servidor.treino_finais import TreinoFinais
from app.servidor.treino_licoes import LIMIAR_GANHO, LIMIAR_PERDIDO

PROFUNDIDADE = chess.engine.Limit(depth=22)
PROFUNDIDADE_MULTIPV = chess.engine.Limit(depth=16)
MATE_CP = 100_000
JOGADOR = chess.engine.Limit(time=0.2)   # o Stockfish no lugar do jogador, no teste que joga até o fim
FOLGA_JOGANDO = 0.7                      # jogando até o fim, o objetivo sai em até 70% do limite
ESPERADOS = {"dama-e-rei", "torre-e-rei", "duas-torres", "rei-e-peao-vencer", "oposicao", "rei-e-peao-empatar",
             "lucena", "philidor"}
PALAVRAS = {   # a técnica de cada final aparece na explicação
    "dama-e-rei": ["borda", "afogamento"], "torre-e-rei": ["corte", "oposição", "espera"],
    "duas-torres": ["escada"], "rei-e-peao-vencer": ["casas-chave", "oposição"], "oposicao": ["oposição"],
    "rei-e-peao-empatar": ["frente do peão", "oposição"], "lucena": ["ponte"], "philidor": ["terceira fileira"],
}


@pytest.fixture(scope="module")
def conteudo():
    return finais.carregar(licoes_validas=set(licoes.carregar().ordem))


def posicoes(conteudo):
    for final in conteudo.finais.values():
        for numero, posicao in enumerate(final["posicoes"], start=1):
            yield f"{final['id']}, posição {numero}", final, chess.Board(posicao["fen"])


# ---- Sem motor ---------------------------------------------------------------------------------------------

def test_os_finais_do_roadmap(conteudo):
    assert set(conteudo.ordem) == ESPERADOS
    assert len(conteudo.grupos) == 3
    objetivos = {f["id"]: f["objetivo"]["tipo"] for f in conteudo.finais.values()}
    assert objetivos["rei-e-peao-empatar"] == objetivos["philidor"] == "empatar"
    assert {objetivos[i] for i in ("dama-e-rei", "torre-e-rei", "duas-torres")} == {"mate"}


def test_cada_final_tem_tecnica_dicas_e_varias_posicoes(conteudo):
    for final in conteudo.finais.values():
        assert len(final["posicoes"]) >= 3, final["id"]
        assert final["dicas"] and all(len(d) <= 160 for d in final["dicas"]), final["id"]
        assert final["licoes"], final["id"]
        explicacao = final["explicacao"].lower()
        for palavra in PALAVRAS[final["id"]]:
            assert palavra in explicacao, f"{final['id']}: a explicação não fala de {palavra!r}"
        # Mates antes da regra dos 50 lances; as posições começam com a contagem zerada
        assert final["objetivo"]["lances"] <= 50
        assert all(chess.Board(p["fen"]).halfmove_clock == 0 for p in final["posicoes"])


def test_textos_sem_asterisco_solto(conteudo):
    """O "markdown" das lições só conhece **negrito**: um *itálico* apareceria com os asteriscos na tela."""
    for final in conteudo.finais.values():
        for texto in [final["explicacao"], final["resumo"], final["acerto"], *final["dicas"]]:
            assert "*" not in texto.replace("**", ""), f"{final['id']}: asterisco solto em {texto[:40]!r}"


def test_o_jogador_joga_com_as_duas_cores_em_algum_lugar(conteudo):
    cores = {p["cor"] for f in conteudo.finais.values() for p in f["posicoes"]}
    assert cores == {"brancas", "pretas"}


# ---- Com o Stockfish -------------------------------------------------------------------------------------

def notas(motor, board: chess.Board) -> dict[str, int]:
    infos = motor.analisar(board, PROFUNDIDADE_MULTIPV, multipv=board.legal_moves.count(), jogo=board.fen())
    return {info["pv"][0].uci(): info["score"].pov(board.turn).score(mate_score=MATE_CP) for info in infos}


@pytest.mark.lento
def test_cada_posicao_conferida_com_o_stockfish(conteudo, motor):
    vistos = set()
    for onde, final, board in posicoes(conteudo):
        tipo, limite = final["objetivo"]["tipo"], final["objetivo"]["lances"]
        vistos.add(tipo)
        nota = motor.analisar(board, PROFUNDIDADE, jogo=board.fen())[0]["score"].pov(board.turn)
        cp = nota.score(mate_score=MATE_CP)
        if tipo == "mate":
            if nota.is_mate():
                assert 0 < nota.mate() <= limite // 2, f"{onde}: mate em {nota.mate()} não cabe com folga"
            else:
                torre_e_rei = sorted(p.symbol().lower() for p in board.piece_map().values()) == ["k", "k", "r"]
                assert torre_e_rei and limite >= 32 and cp >= LIMIAR_GANHO, f"{onde}: sem mate à vista ({nota})"
        elif tipo == "promover":
            assert cp >= LIMIAR_GANHO, f"{onde}: a posição não está ganha ({nota})"
            if final["id"] == "oposicao":
                vencem = [uci for uci, n in notas(motor, board).items() if n >= 400]
                assert len(vencem) == 1, f"{onde}: deveria haver só um lance que vence, há {vencem}"
        else:
            assert abs(cp) <= 60, f"{onde}: com a defesa certa deveria ser empate ({nota})"
            assert min(notas(motor, board).values()) <= -LIMIAR_PERDIDO, f"{onde}: nenhum lance perde"
    assert vistos == {"mate", "promover", "empatar"}


@pytest.mark.lento
def test_jogar_ate_o_fim_com_o_stockfish_no_lugar_do_jogador(conteudo, motor, tmp_path):
    """A primeira posição de cada final, jogada pelo juiz de verdade (TreinoFinais), sem falsas falhas."""
    progresso = ProgressoFinais(tmp_path / "xadrez.db")
    treino = TreinoFinais(progresso, motor, sorteio=random.Random(1))
    for final_id, final in conteudo.finais.items():
        s = treino.sessao(treino.abrir(final_id)["estado"]["sessao"])
        s.indice, s.board = 0, chess.Board(final["posicoes"][0]["fen"])
        s.saldo_inicial = material(s.board, s.board.turn)
        while not s.terminou:
            lance = motor.analisar(s.board, JOGADOR, jogo=f"jogador-{s.id}")[0]["pv"][0]
            treino.lance(s.id, lance.uci())
        limite = final["objetivo"]["lances"]
        assert s.situacao == "cumpriu", f"{final_id}: {s.mensagem} ({' '.join(s.sans)})"
        # A folga só no "promover": nos mates sem o mate à vista o Stockfish rápido fica rodando (medido: rei e
        # torre contra rei levou de 18 a 40 lances); a distância do mate é conferida no teste de cima
        if final["objetivo"]["tipo"] == "promover":
            assert s.lances_jogador <= FOLGA_JOGANDO * limite, f"{final_id}: {s.lances_jogador} de {limite} lances"
    progresso.fechar()
