"""O conteúdo das lições (app/conteudo/licoes): tudo carrega sem problemas e, com o Stockfish,
cada resposta dos exercícios é conferida (nada de lance inventado).

- Exercício normal: as respostas aceitas têm de ser as melhores da posição, e nenhum lance fora
  da lista pode ser tão bom quanto elas (senão o jogador acertaria e a lição diria "errado").
- Exercício `conceitual` (a pergunta pede um tipo de lance: "defenda", "bloqueie", "passe a vez"):
  as respostas só não podem ser lances ruins.
- "Jogar até" com mate: o mate tem de caber, com folga, no limite de lances.
- "Jogar até" de promover: a posição tem de estar ganha para quem joga (a folga no limite de lances foi
  medida ao escrever, jogando contra o Stockfish).
"""

import chess
import chess.engine
import pytest

from app.servidor import licoes

PROFUNDIDADE = chess.engine.Limit(depth=12)
MATE_CP = 100_000
FOLGA_ACEITAS = 80       # uma resposta aceita pode ficar até isto (centipeões) abaixo do melhor lance
DISTANCIA_MINIMA = 100   # um lance fora da lista tem de ficar pelo menos isto abaixo da pior resposta aceita
PERDA_CONCEITUAL = 150   # num exercício conceitual, a resposta não pode perder mais que isto


@pytest.fixture(scope="module")
def trilha():
    return licoes.carregar()


def passos(trilha, tipo):
    for licao in trilha.licoes.values():
        for numero, passo in enumerate(licao["passos"], start=1):
            if passo["tipo"] == tipo:
                yield f"{licao['id']}, passo {numero}", passo


# ---- Sem motor ---------------------------------------------------------------------------------------

def test_o_conteudo_carrega_sem_problemas(trilha):
    assert [m["id"] for m in trilha.modulos] == ["fundamentos", "mates", "taticas", "aberturas", "finais",
                                                 "estrategia"]
    assert len(trilha.ordem) == 31 and len(set(trilha.ordem)) == 31
    for modulo in trilha.modulos:
        assert len(modulo["licoes"]) in (5, 6) and modulo["titulo"] and modulo["descricao"]


def test_cada_licao_tem_explicacao_e_pratica(trilha):
    tipos_usados = set()
    for licao in trilha.licoes.values():
        tipos = [passo["tipo"] for passo in licao["passos"]]
        tipos_usados.update(tipos)
        assert 6 <= len(tipos) <= 12, licao["id"]
        assert tipos[0] == "texto" and tipos[-1] == "texto", licao["id"]
        assert sum(tipo in licoes.INTERATIVOS for tipo in tipos) >= 4, licao["id"]
    assert tipos_usados == set(licoes.TIPOS)


def test_os_passos_vao_para_a_tela_sem_as_respostas(trilha):
    for licao in trilha.licoes.values():
        for passo in licao["passos"]:
            publico = licoes.publico(passo)
            chaves = set(publico) | {chave for item in publico.get("lances", []) for chave in item}
            assert not chaves & {"respostas", "erros", "retorno_errado", "acerto", "dica", "adversario"}
            if passo["tipo"] == "exercicio":
                assert publico["etapas"] == len(passo["etapas"]) and isinstance(publico["pergunta"], str)
            if passo["tipo"] == "quiz":
                assert publico["opcoes"] == [opcao["texto"] for opcao in passo["opcoes"]]


def test_exercicios_de_mate_terminam_em_mate(trilha):
    """Onde a pergunta pede um mate ("dê o mate", "mate em 2"...), a última resposta dá mesmo xeque-mate."""
    conferidos = 0
    for onde, passo in passos(trilha, "exercicio"):
        ultima = passo["etapas"][-1]
        pergunta = (passo["etapas"][0]["pergunta"] + " " + ultima["pergunta"]).lower()
        if "mate" not in pergunta or "defend" in pergunta or passo["conceitual"]:
            continue
        board = chess.Board(passo["fen"])
        for etapa in passo["etapas"]:
            board.push_uci(etapa["respostas"][0])
            if etapa["adversario"]:
                board.push_uci(etapa["adversario"]["uci"])
        assert board.is_checkmate() and ultima["aceita_mate"], onde
        conferidos += 1
    assert conferidos >= 15


# ---- Com o Stockfish -------------------------------------------------------------------------------------

def notas(motor, board: chess.Board) -> dict[str, tuple[int, int | None]]:
    """Cada lance legal -> (centipeões do ponto de vista de quem joga, mate em N ou None)."""
    infos = motor.analisar(board, PROFUNDIDADE, multipv=board.legal_moves.count(), jogo=board.fen())
    resultado = {}
    for info in infos:
        nota = info["score"].pov(board.turn)
        resultado[info["pv"][0].uci()] = (nota.score(mate_score=MATE_CP), nota.mate())
    assert len(resultado) == board.legal_moves.count()
    return resultado


def da_mate(board: chess.Board, uci: str) -> bool:
    depois = board.copy(stack=False)
    depois.push_uci(uci)
    return depois.is_checkmate()


def conferir_etapa(motor, onde: str, board: chess.Board, etapa: dict, conceitual: bool) -> None:
    aval = notas(motor, board)
    melhor_cp, melhor_mate = max(aval.values(), key=lambda nota: nota[0])
    aceitas = [uci for uci in etapa["respostas"] if uci in aval]
    assert aceitas, f"{onde}: nenhuma resposta existe em {board.fen()}"
    if conceitual:
        for uci in aceitas:
            cp, mate = aval[uci]
            assert (mate is not None and mate > 0) or melhor_cp - cp <= PERDA_CONCEITUAL, \
                f"{onde}: a resposta {uci} é um lance ruim ({cp} contra {melhor_cp})"
        return
    if melhor_mate is not None and melhor_mate > 0:
        for uci in aceitas:
            assert aval[uci][1] == melhor_mate, f"{onde}: {uci} não dá mate em {melhor_mate}"
        for uci, (_, mate) in aval.items():
            if uci not in aceitas and mate == melhor_mate:
                assert etapa["aceita_mate"] and da_mate(board, uci), \
                    f"{onde}: {uci} também dá mate em {melhor_mate} e não está nas respostas"
        return
    pior_aceita = min(aval[uci][0] for uci in aceitas)
    assert melhor_cp - pior_aceita <= FOLGA_ACEITAS, f"{onde}: há resposta aceita bem pior que o melhor lance"
    for uci, (cp, _) in aval.items():
        if uci not in aceitas:
            assert pior_aceita - cp >= DISTANCIA_MINIMA, \
                f"{onde}: {uci} ({cp}) é quase tão bom quanto as respostas ({pior_aceita}) e não está na lista"


@pytest.mark.lento
def test_respostas_dos_exercicios_conferidas_com_o_stockfish(trilha, motor):
    conferidas = 0
    for onde, passo in passos(trilha, "exercicio"):
        board = chess.Board(passo["fen"])
        for numero, etapa in enumerate(passo["etapas"], start=1):
            conferir_etapa(motor, f"{onde}, etapa {numero}", board, etapa, passo["conceitual"])
            conferidas += 1
            # Os erros comuns nunca são a melhor jogada da posição
            board.push_uci(etapa["respostas"][0])
            if etapa["adversario"]:
                board.push_uci(etapa["adversario"]["uci"])
    assert conferidas >= 100


@pytest.mark.lento
def test_erros_comuns_sao_piores_que_as_respostas(trilha, motor):
    """Num exercício normal, o lance que recebe "retorno de erro" é mesmo pior que a resposta."""
    for onde, passo in passos(trilha, "exercicio"):
        if passo["conceitual"]:
            continue
        etapa = passo["etapas"][0]
        if not etapa["erros"]:
            continue
        board = chess.Board(passo["fen"])
        aval = notas(motor, board)
        resposta = aval[etapa["respostas"][0]][0]
        for uci in etapa["erros"]:
            assert aval[uci][0] < resposta, f"{onde}: o erro comum {uci} não é pior que a resposta"


@pytest.mark.lento
def test_jogar_ate_e_possivel(trilha, motor):
    vistos = set()
    for onde, passo in passos(trilha, "jogar_ate"):
        board = chess.Board(passo["fen"])
        objetivo = passo["objetivo"]
        vistos.add(objetivo["tipo"])
        info = motor.analisar(board, chess.engine.Limit(depth=20), jogo=board.fen())[0]
        nota = info["score"].pov(board.turn)
        if objetivo["tipo"] == "mate":
            # O mate mais rápido cabe com folga: o limite dá pelo menos o dobro dos lances
            assert nota.is_mate() and 0 < nota.mate() <= objetivo["lances"] // 2, onde
        elif objetivo["tipo"] == "promover":
            assert nota.score(mate_score=MATE_CP) >= 400, f"{onde}: a promoção não está ganha ({nota})"
        else:
            assert abs(nota.score(mate_score=MATE_CP)) <= 150, f"{onde}: a posição inicial não está equilibrada"
    assert vistos == {"mate", "nao_perder", "promover"}


def test_passos_de_puzzle_do_banco(trilha):
    """Os módulos 3 a 6 usam puzzles do banco (tema e rating baixo); os módulos 1 e 2, não."""
    vistos = []
    for onde, passo in passos(trilha, "puzzle"):
        assert passo["tema"] and passo["rating"] <= 900 and 1 <= passo["quantidade"] <= 3, onde
        vistos.append(onde.split(",")[0][:2])
    assert {"m3", "m4", "m5"} <= set(vistos) and not {"m1", "m2"} & set(vistos)
