"""Resolver puzzles (3.2): conferência dos lances, mate alternativo, dica, solução, rating, revisão dos erros,
sequência de dias, taxa por tema e a API. Usa um puzzles.db pequeno, gravado pela importação da 3.1."""

import random
from datetime import date, datetime, timedelta

import chess
import pytest
from fastapi.testclient import TestClient

from app.servidor import puzzles
from app.servidor.caminhos import STOCKFISH
from app.servidor.importacao_puzzles import gravar_banco
from app.servidor.main import criar_app
from app.servidor.partidas import ErroPartida
from app.servidor.progresso_puzzles import ProgressoPuzzles, proximo_intervalo, sequencia_de_dias
from app.servidor.treino_puzzles import TreinoPuzzles
from test_puzzles import CONHECIDOS, como_dict, linha_csv

EXTRAS = {
    # Mate em 1 com duas soluções: Ta8# (a do puzzle) ou Tb8#
    "DUPLO": ("6k1/2p2ppp/8/8/8/8/5PPP/RR4K1 b - - 0 1", "c7c6 a1a8", 600, "mate mateIn1 backRankMate oneMove"),
    # Rei e dama: depois de Rb8, Rb6 (a do puzzle), Dh7, De7 e Db4 dão mate em 2
    "ALT01": ("k7/8/2K5/8/4Q3/5p2/8/8 b - - 0 1", "a8b8 c6b6 b8c8 e4e8", 900, "mate mateIn2 endgame short"),
}


class Relogio:
    """Data falsa: `relogio.dias += 3` adianta três dias."""

    def __init__(self):
        self.base = datetime(2026, 11, 9, 10, 0, 0)
        self.dias = 0

    def __call__(self) -> datetime:
        return self.base + timedelta(days=self.dias)

    @property
    def hoje(self) -> date:
        return self().date()


def gravar(destino, extras=None, conhecidos=True):
    linhas = []
    if conhecidos:
        linhas += [como_dict(linha_csv(i, fen, lances, rating, t)) for i, (fen, lances, rating, t) in CONHECIDOS.items()]
        linhas += [como_dict(linha_csv(i, fen, lances, rating, t)) for i, (fen, lances, rating, t) in EXTRAS.items()]
    linhas += [como_dict(linha) for linha in (extras or [])]
    gravar_banco(linhas, destino, {"versao_lichess": "teste"})
    return destino


@pytest.fixture
def relogio():
    return Relogio()


@pytest.fixture
def treino(tmp_path, relogio):
    arquivo = gravar(tmp_path / "puzzles.db")
    progresso = ProgressoPuzzles(tmp_path / "xadrez.db", agora=relogio)
    yield TreinoPuzzles(arquivo, progresso, motor=None)
    progresso.fechar()


# ---- Contas sem banco --------------------------------------------------------------------------

def test_intervalos_da_revisao():
    assert proximo_intervalo(None, acertou=False) == 1
    assert proximo_intervalo(7, acertou=False) == 1
    assert proximo_intervalo(None, acertou=True) is None  # acertou de primeira: não entra na revisão
    assert [proximo_intervalo(d, acertou=True) for d in (1, 3, 7)] == [3, 7, 14]
    assert proximo_intervalo(14, acertou=True) is None  # saiu da revisão


def test_ordem_dos_temas_no_fim():
    from app.servidor.treino_puzzles import ordem_do_tema
    temas = ["endgame", "fork", "crushing", "short"]
    assert sorted(temas, key=ordem_do_tema)[:2] == ["fork", "endgame"]
    assert sorted(["mate", "mateIn1", "backRankMate"], key=ordem_do_tema) == ["backRankMate", "mateIn1", "mate"]
    assert sorted(temas, key=lambda tema: ordem_do_tema(tema, "endgame"))[0] == "endgame"


def test_sequencia_de_dias():
    hoje = date(2026, 11, 9)
    dia = lambda n: hoje - timedelta(days=n)  # noqa: E731
    assert sequencia_de_dias([], hoje) == {"dias": 0, "hoje_feito": False}
    assert sequencia_de_dias([dia(0)], hoje) == {"dias": 1, "hoje_feito": True}
    assert sequencia_de_dias([dia(0), dia(1), dia(2), dia(4)], hoje) == {"dias": 3, "hoje_feito": True}
    # Hoje ainda não fez: a sequência de ontem continua valendo (até o fim do dia)
    assert sequencia_de_dias([dia(1), dia(2)], hoje) == {"dias": 2, "hoje_feito": False}
    assert sequencia_de_dias([dia(2), dia(3)], hoje) == {"dias": 0, "hoje_feito": False}


# ---- Escolha dos puzzles ----------------------------------------------------------------------

def test_escolher_perto_do_rating_e_sem_repetir(tmp_path):
    fen, lances, _, _ = CONHECIDOS["0000H"]
    extras = [linha_csv(f"R{r}", fen, lances, r, "mate mateIn1") for r in range(500, 2500, 20)]
    arquivo = gravar(tmp_path / "puzzles.db", extras, conhecidos=False)
    sorteio = random.Random(1)
    for _ in range(20):
        escolhido = puzzles.escolher(arquivo, 1000, set(), sorteio=sorteio)
        assert abs(int(escolhido[1:]) - 1000) <= 75
    # Os vistos ficam de fora; quando acabam os da faixa, a faixa alarga
    vistos = {f"R{r}" for r in range(920, 1081, 20)}
    escolhido = puzzles.escolher(arquivo, 1000, vistos, sorteio=sorteio)
    assert escolhido not in vistos and abs(int(escolhido[1:]) - 1000) <= 150
    # Todos vistos: repete um (não fica sem puzzle)
    todos = {f"R{r}" for r in range(500, 2500, 20)}
    assert puzzles.escolher(arquivo, 1000, todos, sorteio=sorteio) in todos


def test_por_tema_alarga_a_faixa_quando_falta_puzzle(tmp_path):
    fen, lances, _, _ = CONHECIDOS["0000D"]
    extras = [linha_csv("PIN1", fen, lances, 1900, "pin middlegame")]
    arquivo = gravar(tmp_path / "puzzles.db", extras, conhecidos=False)
    assert puzzles.escolher(arquivo, 800, set(), tema="pin") == "PIN1"
    assert puzzles.escolher(arquivo, 800, set(), tema="fork") is None


def test_modos_escolhem_puzzles(treino):
    nivel = treino.proximo("nivel")
    assert nivel["modo"] == "nivel" and nivel["primeira"] is True
    assert "solucao" not in nivel["puzzle"]  # a solução só aparece no fim
    tema = treino.proximo("tema", "backRankMate")
    assert tema["puzzle"]["id"] == "DUPLO" and tema["tema"]["nome"] == "Mate do corredor"
    with pytest.raises(ErroPartida):
        treino.proximo("tema", "short")  # tema descritivo não é escolhido
    with pytest.raises(ErroPartida, match="Nenhum puzzle para revisar"):
        treino.proximo("revisao")


# ---- Resolver --------------------------------------------------------------------------------

def test_puzzle_comeca_com_o_lance_do_adversario(treino):
    inicio = treino.abrir("0000H")
    p = inicio["puzzle"]
    assert p["cor"] == "pretas" and p["lance_adversario"] == "d1h5" and p["lance_adversario_san"] == "Qxh5"
    board = chess.Board(p["fen_antes"])
    board.push_uci(p["lance_adversario"])
    assert board.fen() == p["fen"]


def test_acertar_de_primeira_sobe_o_rating(treino, relogio):
    t = treino.abrir("0000H")["tentativa"]
    r = treino.lance(t, "d5g2")
    assert r["certo"] and r["terminou"] and r["san"] == "Qg2#"
    fim = r["fim"]
    assert fim["acertou"] and fim["erros"] == 0
    assert fim["rating"]["antes"] == 800 and fim["rating"]["depois"] > 800 and fim["rating"]["diferenca"] > 0
    assert fim["revisao"]["proxima"] is None  # acertou de primeira: não volta
    assert fim["puzzle"]["solucao_san"] == ["Qg2#"]
    nomes = [tm["nome"] for tm in fim["puzzle"]["temas"]]
    assert nomes[:2] == ["Mate em 1", "Xeque-mate"] and fim["puzzle"]["temas"][-1]["descritivo"]
    assert fim["painel"]["hoje"] == {"feitos": 1, "certos": 1}
    assert fim["painel"]["sequencia"] == {"dias": 1, "hoje_feito": True}
    with pytest.raises(ErroPartida, match="já terminou"):
        treino.lance(t, "d5g2")


def test_sequencia_com_varios_lances(treino):
    # 00008: o jogador (brancas) precisa achar três lances; o adversário responde entre eles
    t = treino.abrir("00008")["tentativa"]
    r1 = treino.lance(t, "e6e7")
    assert r1["certo"] and not r1["terminou"] and r1["resposta"]["uci"] == "b2b1"
    r2 = treino.lance(t, "b3c1")
    assert r2["certo"] and r2["resposta"]["uci"] == "b1c1"
    r3 = treino.lance(t, "h6c1")
    assert r3["terminou"] and r3["fim"]["acertou"]


def test_lance_errado_conta_como_erro_mas_pode_continuar(treino, relogio):
    t = treino.abrir("0000D")["tentativa"]
    board = chess.Board(treino.tentativa(t).puzzle["fen"])
    errado = next(m.uci() for m in board.legal_moves if m.uci() != "f8d8")
    r = treino.lance(t, errado)
    assert r["certo"] is False and r["terminou"] is False
    painel = treino.progresso.painel()
    assert painel["rating"]["valor"] < 800  # conta como erro já no primeiro lance errado
    assert painel["hoje"] == {"feitos": 1, "certos": 0}
    assert treino.lance(t, "f8d8")["certo"]
    fim = treino.lance(t, "f6d8")["fim"]
    assert fim["acertou"] is False and fim["erros"] == 1
    assert fim["rating"]["diferenca"] < 0
    assert fim["revisao"]["proxima"] == (relogio.hoje + timedelta(days=1)).isoformat()
    # O rating só foi atualizado uma vez
    assert len(treino.progresso.historico()) == 1


def test_puzzle_sem_mate_nao_aceita_outro_lance(treino):
    t = treino.abrir("0000D")["tentativa"]
    board = chess.Board(treino.tentativa(t).puzzle["fen"])
    # Qualquer lance diferente da solução é errado, mesmo que seja razoável
    for uci in [m.uci() for m in board.legal_moves if m.uci() != "f8d8"][:5]:
        assert treino.lance(t, uci)["certo"] is False


def test_lance_ilegal(treino):
    t = treino.abrir("0000H")["tentativa"]
    with pytest.raises(ErroPartida, match="não é permitido"):
        treino.lance(t, "a1a8")
    with pytest.raises(ErroPartida, match="formato"):
        treino.lance(t, "xyz")
    with pytest.raises(ErroPartida, match="não está mais aberto"):
        treino.lance(999, "d5g2")


def test_qualquer_mate_vale(treino):
    t = treino.abrir("DUPLO")["tentativa"]
    r = treino.lance(t, "b1b8")  # a solução é Ta8#; Tb8# também é mate (sem precisar do Stockfish)
    assert r["certo"] and r["terminou"] and r["fim"]["acertou"]


def test_dica_mostra_a_peca_e_conta_como_erro(treino):
    t = treino.abrir("00008")["tentativa"]
    dica = treino.dica(t)
    assert dica == {"casa": "e6", "peca": "rook"}
    for uci in ("e6e7", "b3c1", "h6c1"):
        r = treino.lance(t, uci)
    assert r["terminou"] and r["fim"]["acertou"] is False and r["fim"]["dica"] is True
    assert r["fim"]["rating"]["diferenca"] < 0


def test_ver_solucao(treino):
    t = treino.abrir("00008")["tentativa"]
    treino.lance(t, "e6e7")
    r = treino.solucao(t)
    assert r["reiniciar"] is False
    assert [l["uci"] for l in r["lances"]] == ["b3c1", "b1c1", "h6c1"]
    assert [l["san"] for l in r["lances"]] == ["Nc1", "Qxc1+", "Qxc1"]
    assert r["fim"]["viu_solucao"] and r["fim"]["acertou"] is False
    with pytest.raises(ErroPartida):
        treino.dica(t)


@pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")
def test_mate_alternativo_conferido_com_o_stockfish(tmp_path, relogio, motor):
    arquivo = gravar(tmp_path / "puzzles.db")
    progresso = ProgressoPuzzles(tmp_path / "xadrez.db", agora=relogio)
    treino = TreinoPuzzles(arquivo, progresso, motor)
    # Solução: Rb6 e De8#. De7 também força o mate em 2.
    t = treino.abrir("ALT01")["tentativa"]
    r = treino.lance(t, "e4e7")
    assert r["certo"] and r["alternativo"] and not r["terminou"] and r["resposta"]
    board = treino.tentativa(t).board
    # Depois do lance alternativo, a dica vem da linha do Stockfish
    dica = treino.dica(t)
    assert board.piece_at(chess.parse_square(dica["casa"])).color == chess.WHITE
    mate = next(m for m in board.legal_moves if _da_mate(board, m))
    fim = treino.lance(t, mate.uci())["fim"]
    assert fim["acertou"] is False  # usou a dica
    # Um lance que não força o mate em 2 é errado
    t2 = treino.abrir("ALT01")["tentativa"]
    assert treino.lance(t2, "e4e1")["certo"] is False
    # Ver a solução depois de um alternativo recomeça a linha do puzzle
    t3 = treino.abrir("ALT01")["tentativa"]
    assert treino.lance(t3, "e4b4")["certo"]
    solucao = treino.solucao(t3)
    assert solucao["reiniciar"] is True and [l["uci"] for l in solucao["lances"]] == ["c6b6", "b8c8", "e4e8"]
    progresso.fechar()


def _da_mate(board, lance):
    copia = board.copy()
    copia.push(lance)
    return copia.is_checkmate()


def test_sem_stockfish_o_alternativo_nao_vale(treino):
    t = treino.abrir("ALT01")["tentativa"]
    assert treino.lance(t, "e4e7")["certo"] is False


# ---- Revisão dos erros, sequência e taxa por tema ------------------------------------------------

def errar(treino, puzzle_id, modo="nivel"):
    t = treino.abrir(puzzle_id, modo)["tentativa"]
    return treino.solucao(t)["fim"]


def acertar(treino, puzzle_id, modo="nivel"):
    t = treino.abrir(puzzle_id, modo)["tentativa"]
    return treino.lance(t, "d5g2")["fim"]  # 0000H


def test_revisao_volta_em_1_3_7_14_dias(treino, relogio):
    fim = errar(treino, "0000H")
    assert fim["revisao"] == {"proxima": "2026-11-10", "intervalo": 1, "saiu": False}
    assert treino.progresso.resumo_revisao() == {"pendentes": 0, "na_fila": 1, "proxima": "2026-11-10"}
    for dias, intervalo in ((1, 3), (3, 7), (7, 14)):
        relogio.dias += dias
        inicio = treino.proximo("revisao")
        assert inicio["puzzle"]["id"] == "0000H" and inicio["primeira"] is False
        fim = treino.lance(inicio["tentativa"], "d5g2")["fim"]
        assert fim["acertou"] and fim["rating"] is None  # a revisão não muda o rating
        assert fim["revisao"]["intervalo"] == intervalo
        assert fim["revisao"]["proxima"] == (relogio.hoje + timedelta(days=intervalo)).isoformat()
        with pytest.raises(ErroPartida):
            treino.proximo("revisao")  # já revisou hoje
    relogio.dias += 14
    fim = acertar(treino, "0000H", "revisao")
    assert fim["revisao"] == {"proxima": None, "intervalo": None, "saiu": True}
    assert treino.progresso.resumo_revisao()["na_fila"] == 0


def test_errar_na_revisao_recomeca_em_1_dia(treino, relogio):
    errar(treino, "0000H")
    relogio.dias += 1
    acertar(treino, "0000H", "revisao")  # próximo em 3
    relogio.dias += 3
    fim = errar(treino, "0000H", "revisao")
    assert fim["revisao"]["intervalo"] == 1
    assert len(treino.progresso.historico()) == 1  # só a primeira vez mudou o rating


def test_puzzle_que_sumiu_do_banco_sai_da_revisao(treino, relogio, tmp_path):
    errar(treino, "0000H")
    gravar(tmp_path / "puzzles.db", conhecidos=False,
           extras=[linha_csv("NOVO", *CONHECIDOS["0000D"][:2], 1000, "endgame")])
    relogio.dias += 1
    with pytest.raises(ErroPartida, match="Nenhum puzzle para revisar"):
        treino.proximo("revisao")
    assert treino.progresso.resumo_revisao()["na_fila"] == 0


def test_hoje_e_sequencia_de_dias(treino, relogio):
    acertar(treino, "0000H")
    errar(treino, "0000D")
    assert treino.progresso.painel()["hoje"] == {"feitos": 2, "certos": 1}
    relogio.dias += 1
    painel = treino.progresso.painel()
    assert painel["hoje"] == {"feitos": 0, "certos": 0}
    assert painel["sequencia"] == {"dias": 1, "hoje_feito": False}
    errar(treino, "00008")
    assert treino.progresso.painel()["sequencia"] == {"dias": 2, "hoje_feito": True}
    relogio.dias += 2  # pulou um dia: a sequência zera
    assert treino.progresso.painel()["sequencia"]["dias"] == 0


def test_abrir_sem_resolver_nao_conta(treino):
    treino.abrir("0000H")
    painel = treino.progresso.painel()
    assert painel["hoje"]["feitos"] == 0 and painel["rating"]["jogos"] == 0


def test_taxa_de_acerto_por_tema(treino, relogio):
    acertar(treino, "0000H")   # mate, mateIn1
    errar(treino, "DUPLO")     # mate, mateIn1, backRankMate
    relogio.dias += 1
    errar(treino, "DUPLO", "revisao")  # a revisão não entra na taxa (só a primeira vez)
    temas = {t["tema"]: t for t in treino.por_tema()}
    assert temas["mateIn1"]["tentativas"] == 2 and temas["mateIn1"]["acertos"] == 1
    assert temas["backRankMate"]["tentativas"] == 1 and temas["backRankMate"]["acertos"] == 0
    assert "short" not in temas and "middlegame" not in temas  # descritivos ficam fora
    assert temas["mateIn1"]["nome"] == "Mate em 1" and temas["mateIn1"]["quantidade"] == 2


def test_rating_envelhece_com_dias_parados(treino, relogio):
    acertar(treino, "0000H")
    rd = treino.progresso.rating().rd
    relogio.dias += 60
    assert treino.progresso.rating().rd > rd


# ---- API ------------------------------------------------------------------------------------------

def test_api_dos_puzzles(tmp_path, relogio):
    dados = tmp_path / "dados"
    dados.mkdir()
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", agora=relogio)
    with TestClient(app) as cliente:
        sem_banco = cliente.get("/api/puzzles/painel").json()
        assert sem_banco["banco"] is False and sem_banco["rating"]["valor"] == 800
        assert sem_banco["rating"]["provisorio"] is True
        r = cliente.post("/api/puzzles/proximo", json={"modo": "nivel"})
        assert r.status_code == 409 and "baixados" in r.json()["erro"]

        gravar(dados / "puzzles.db")
        inicio = cliente.post("/api/puzzles/proximo", json={"modo": "tema", "tema": "backRankMate"}).json()
        assert inicio["puzzle"]["id"] == "DUPLO"
        t = inicio["tentativa"]
        assert cliente.post(f"/api/puzzles/tentativas/{t}/lance", json={"uci": "g1h1"}).json()["certo"] is False
        assert cliente.post(f"/api/puzzles/tentativas/{t}/dica").json()["casa"] == "a1"
        fim = cliente.post(f"/api/puzzles/tentativas/{t}/lance", json={"uci": "a1a8"}).json()["fim"]
        assert fim["acertou"] is False and fim["erros"] == 1 and fim["dica"] is True

        painel = cliente.get("/api/puzzles/painel").json()
        assert painel["banco"] is True and painel["rating"]["valor"] < 800 and painel["rating"]["jogos"] == 1
        assert painel["revisao"]["na_fila"] == 1 and painel["revisao"]["pendentes"] == 0
        assert painel["hoje"] == {"feitos": 1, "certos": 0}

        temas = cliente.get("/api/puzzles/por-tema").json()
        corredor = next(tm for tm in temas["temas"] if tm["tema"] == "backRankMate")
        assert corredor["tentativas"] == 1 and corredor["acertos"] == 0 and temas["grupos"]["mate"] == "Xeque-mate"
        assert len(cliente.get("/api/puzzles/historico").json()["historico"]) == 1

        r = cliente.post("/api/puzzles/proximo", json={"modo": "revisao"})
        assert r.status_code == 404 and "Nenhum puzzle" in r.json()["erro"]
        relogio.dias += 1
        revisao = cliente.post("/api/puzzles/proximo", json={"modo": "revisao"}).json()
        assert revisao["puzzle"]["id"] == "DUPLO" and revisao["primeira"] is False
        assert cliente.post("/api/puzzles/proximo", json={"modo": "outro"}).status_code == 422
        assert cliente.post("/api/puzzles/tentativas/9999/lance", json={"uci": "a1a8"}).status_code == 404
