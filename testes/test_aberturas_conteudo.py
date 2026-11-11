"""O repertório de aberturas (app/conteudo/aberturas): tudo carrega sem problemas e, com o Stockfish,
cada lance da árvore é conferido (nada de lance inventado).

- Lance do repertório (o que o jogador aprende): não pode nem ser uma imprecisão (perde menos de
  LIMITE_JOGADOR pontos de win% em relação ao melhor lance).
- Lance do adversário: tem de ser razoável (menos de LIMITE_ADVERSARIO), a não ser que esteja marcado
  como `duvidoso` (isca, erro típico); nesse caso tem de ser mesmo inferior (pelo menos MINIMO_DUVIDOSO).
- No fim de cada linha o jogador não pode estar pior (em centipeões, do lado dele).
"""

import chess
import chess.engine
import pytest

from app.servidor import aberturas
from app.servidor.analise import win_do_score

PROFUNDIDADE = chess.engine.Limit(depth=14)
LIMITE_JOGADOR = 4.0
LIMITE_ADVERSARIO = 8.0
MINIMO_DUVIDOSO = 4.0
PIOR_FINAL_CP = -80


@pytest.fixture(scope="module")
def repertorio():
    return aberturas.carregar()


# ---- Sem motor ---------------------------------------------------------------------------------------

def test_o_repertorio_carrega_sem_problemas(repertorio):
    assert repertorio.ordem == ["italiana", "londres", "e5", "gdr"]
    cores = {i: a["cor"] for i, a in repertorio.aberturas.items()}
    assert cores == {"italiana": "brancas", "londres": "brancas", "e5": "pretas", "gdr": "pretas"}
    for abertura in repertorio.aberturas.values():
        assert 6 <= len(abertura["linhas"]) <= 12, abertura["id"]
        assert len({linha["nome"] for linha in abertura["linhas"]}) == len(abertura["linhas"])


def test_as_aberturas_sao_as_do_roadmap(repertorio):
    def comeca(abertura_id, prefixo):
        return [l for l in repertorio.aberturas[abertura_id]["linhas"] if l["chave"].startswith(prefixo)]

    italiana = repertorio.aberturas["italiana"]["linhas"]
    assert len(comeca("italiana", "e4 e5 Nf3 Nc6 Bc4 ")) == len(italiana)
    londres = repertorio.aberturas["londres"]["linhas"]
    assert all(linha["nos"][0]["san"] == "d4" and linha["nos"][2]["san"] == "Bf4" for linha in londres)
    assert all(linha["nos"][1]["san"] == "e5" for linha in repertorio.aberturas["e5"]["linhas"])
    assert len(comeca("gdr", "d4 d5 c4 e6 ")) >= 5 and all(
        linha["nos"][1]["san"] == "d5" for linha in repertorio.aberturas["gdr"]["linhas"])


def test_cada_lance_tem_uma_explicacao_curta(repertorio):
    for abertura in repertorio.aberturas.values():
        for no in abertura["nos"].values():
            assert 8 <= len(no["ideia"]) <= 260, f"{abertura['id']}: {no['caminho']}"
            assert no["ideia"].endswith((".", "!", "?")), f"{abertura['id']}: {no['caminho']}"
        for linha in abertura["linhas"]:
            do_jogador = sum(no["de"] == "jogador" for no in linha["nos"])
            assert 2 <= do_jogador <= 10 and len(linha["resumo"]) <= 120, linha["nome"]


def test_respostas_prontas_para_lances_fora_do_repertorio(repertorio):
    for abertura in repertorio.aberturas.values():
        assert abertura["em_vez_de"], abertura["id"]
        for respostas in abertura["em_vez_de"].values():
            assert all(len(texto) <= 260 for texto in respostas.values())
    # As duas respostas que falam de um golpe concreto
    e5 = repertorio.aberturas["e5"]
    board = chess.Board()
    for san in "e4 e5 Qh5 Nc6 Bc4 Nf6".split():
        board.push_san(san)
    board.push_san("Qxf7#")
    assert board.is_checkmate()
    board = chess.Board()
    for san in "e4 e5 Qh5 g6 Qxe5+".split():
        board.push_san(san)
    assert chess.H8 in board.attacks(chess.E5) and board.is_check()
    assert any("mate pastor" in texto for respostas in e5["em_vez_de"].values() for texto in respostas.values())


# ---- Com o Stockfish -------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def avaliar(motor):
    cache: dict[str, chess.engine.PovScore] = {}

    def avaliacao(fen: str) -> chess.engine.PovScore:
        board = chess.Board(fen)
        chave = board.epd()
        if chave not in cache:
            cache[chave] = motor.analisar(board, PROFUNDIDADE, jogo=chave)[0]["score"]
        return cache[chave]

    return avaliacao


def perda(avaliar, no: dict) -> float:
    """Quantos pontos de win% o lance perde em relação ao melhor da posição (do lado de quem joga)."""
    cor = chess.Board(no["fen_antes"]).turn
    antes = win_do_score(avaliar(no["fen_antes"]).pov(cor))
    depois = win_do_score(avaliar(no["fen"]).pov(cor))
    return max(0.0, antes - depois)


@pytest.mark.lento
@pytest.mark.parametrize("abertura_id", ["italiana", "londres", "e5", "gdr"])
def test_lances_conferidos_com_o_stockfish(repertorio, avaliar, abertura_id):
    abertura = repertorio.aberturas[abertura_id]
    ruins = []
    for no in abertura["nos"].values():
        p = perda(avaliar, no)
        if no["de"] == "jogador" and p >= LIMITE_JOGADOR:
            ruins.append(f"{no['caminho']}: o lance do repertório perde {p:.1f}")
        if no["de"] == "adversario" and not no["duvidoso"] and p >= LIMITE_ADVERSARIO:
            ruins.append(f"{no['caminho']}: o lance do adversário perde {p:.1f} e não está marcado como duvidoso")
        if no["duvidoso"] and p < MINIMO_DUVIDOSO:
            ruins.append(f"{no['caminho']}: marcado como duvidoso, mas só perde {p:.1f}")
    assert not ruins, "\n".join(ruins)
    cor = aberturas.CORES[abertura["cor"]]
    for linha in abertura["linhas"]:
        final = avaliar(linha["nos"][-1]["fen"]).pov(cor).score(mate_score=100_000)
        assert final >= PIOR_FINAL_CP, f"{abertura_id}, {linha['nome']}: termina em {final} para o jogador"
