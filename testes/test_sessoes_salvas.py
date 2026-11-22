"""Sessões dos treinos gravadas no banco (7.1): fechar o app no meio de uma lição, de um final ou de uma
linha de abertura e abrir de novo continua do mesmo ponto. Cada "reabertura" é um treino novo (e um app
novo, na API) sobre a mesma pasta de dados, como acontece ao fechar e abrir a janela. Também: o
conteúdo que mudou numa versão nova, "Recomeçar", a revisão de outro dia e um estado ilegível."""

import copy
import json
import random
from datetime import datetime, timedelta

import chess
import pytest
from fastapi.testclient import TestClient

from app.servidor.main import criar_app
from app.servidor.progresso_aberturas import ProgressoAberturas
from app.servidor.progresso_finais import ProgressoFinais
from app.servidor.progresso_licoes import ProgressoLicoes
from app.servidor.sessoes_salvas import SessoesSalvas, impressao
from app.servidor.treino_aberturas import TreinoAberturas
from app.servidor.treino_finais import TreinoFinais
from app.servidor.treino_licoes import TreinoLicoes

from test_aberturas import BRANCA, PRETA
from test_aberturas import escrever as escrever_aberturas
from test_finais import FINAL_DAMA, FINAL_EMPATE, MotorFalso
from test_finais import escrever as escrever_finais
from test_licoes import LICAO_A, LICAO_B, LICAO_C
from test_licoes import escrever as escrever_licoes

DIA = datetime(2026, 11, 22, 10, 0)


class Relogio:
    def __init__(self):
        self.agora = DIA

    def __call__(self):
        return self.agora


@pytest.fixture
def relogio():
    return Relogio()


class Abertura:
    """Um "processo" do app: os objetos de progresso, as sessões salvas e o treino sobre o mesmo banco."""

    def __init__(self, banco, fazer, relogio):
        self.objetos = []
        self.sessoes = self._guardar(SessoesSalvas(banco, agora=relogio))
        self.treino = fazer(self)

    def _guardar(self, objeto):
        self.objetos.append(objeto)
        return objeto

    def fechar(self):
        for objeto in self.objetos:
            objeto.fechar()


# ---- Banco das sessões --------------------------------------------------------------------------------

def test_salvar_ler_apagar_e_estado_ilegivel(tmp_path):
    sessoes = SessoesSalvas(tmp_path / "xadrez.db")
    assert sessoes.ler("licao", "a") is None
    sessoes.salvar("licao", "a", "v1", {"passo": 2})
    sessoes.salvar("licao", "a", "v2", {"passo": 3})     # troca, não duplica
    assert sessoes.ler("licao", "a") == ("v2", {"passo": 3})
    assert sessoes.chaves("licao") == ["a"]
    sessoes.apagar("licao", "a")
    assert sessoes.ler("licao", "a") is None
    # Um estado que não é JSON (arquivo mexido à mão) é descartado sem erro
    conexao = sessoes._banco()
    conexao.execute("INSERT INTO sessoes_treino VALUES ('final', 'x', 'v', '{ não', '2026-11-22T10:00:00')")
    conexao.commit()
    assert sessoes.ler("final", "x") is None and sessoes.chaves("final") == []
    sessoes.fechar()


def test_impressao_muda_com_o_conteudo():
    licao = copy.deepcopy(LICAO_A)
    assert impressao(licao) == impressao(copy.deepcopy(LICAO_A))
    licao["passos"][0]["texto"] = "Outro texto."
    assert impressao(licao) != impressao(LICAO_A)


# ---- Lições -------------------------------------------------------------------------------------------

def nova_licoes(banco, pasta, relogio):
    def fazer(a):
        progresso = a._guardar(ProgressoLicoes(banco, agora=relogio))
        return TreinoLicoes(progresso, motor=None, pasta=pasta, sessoes=a.sessoes)
    return Abertura(banco, fazer, relogio)


def test_licao_continua_depois_de_fechar_e_abrir(tmp_path, relogio):
    pasta = escrever_licoes(tmp_path / "licoes", [[LICAO_A, LICAO_B], [LICAO_C]])
    banco = tmp_path / "xadrez.db"
    app1 = nova_licoes(banco, pasta, relogio)
    t = app1.treino
    s = t.abrir("a")["estado"]["sessao"]
    t.avancar(s)
    t.avancar(s)                                   # passo 3: o exercício
    assert t.lance(s, "d1d7")["certo"] is False    # um erro
    t.dica(s)                                      # uma dica (o texto)
    app1.fechar()

    app2 = nova_licoes(banco, pasta, relogio)
    r = app2.treino.abrir("a")
    assert r["continuando"] and r["aviso"] is None
    e = r["estado"]
    assert (e["passo"], e["erros"], e["dicas"], e["resolvido"]) == (2, 1, 1, False)
    assert e["proxima_dica"] == "casa"             # o degrau da dica continua de onde parou
    assert app2.treino.progresso.todos()["a"]["tentativas"] == 1   # continuar não conta outra tentativa
    s = e["sessao"]
    assert app2.treino.lance(s, "d1d8")["certo"]
    app2.treino.avancar(s)                         # o quiz
    app2.treino.quiz(s, 1)
    fim = app2.treino.avancar(s)["fim"]
    assert fim["estrelas"] == 2 and fim["erros"] == 1 and fim["dicas"] == 1
    assert app2.sessoes.chaves("licao") == []      # terminada: sai do banco
    app2.fechar()

    app3 = nova_licoes(banco, pasta, relogio)
    r = app3.treino.abrir("a")                     # refazer começa do início
    assert not r["continuando"] and r["estado"]["passo"] == 0
    app3.fechar()


def test_licao_continua_na_etapa_do_exercicio_e_no_jogar_ate(tmp_path, relogio):
    pasta = escrever_licoes(tmp_path / "licoes", [[LICAO_A, LICAO_B], [LICAO_C]])
    banco = tmp_path / "xadrez.db"
    ProgressoLicoes(banco).concluir("a", 3)
    app1 = nova_licoes(banco, pasta, relogio)
    s = app1.treino.abrir("b")["estado"]["sessao"]
    r = app1.treino.lance(s, "e2e8")               # Te8+ Txe8: a segunda etapa
    assert r["estado"]["etapa"] == 1
    fen = r["estado"]["fen"]
    app1.fechar()
    app2 = nova_licoes(banco, pasta, relogio)
    e = app2.treino.abrir("b")["estado"]
    assert e["etapa"] == 1 and e["fen"] == fen
    assert app2.treino.lance(e["sessao"], "e1e8")["certo"]   # Txe8#
    app2.fechar()


def test_licao_recomecar_descarta_a_sessao_salva(tmp_path, relogio):
    pasta = escrever_licoes(tmp_path / "licoes", [[LICAO_A]])
    banco = tmp_path / "xadrez.db"
    app1 = nova_licoes(banco, pasta, relogio)
    s = app1.treino.abrir("a")["estado"]["sessao"]
    app1.treino.avancar(s)
    app1.fechar()
    app2 = nova_licoes(banco, pasta, relogio)
    assert app2.treino.abrir("a", recomecar=True)["estado"]["passo"] == 0
    app2.fechar()
    app3 = nova_licoes(banco, pasta, relogio)
    assert app3.treino.abrir("a")["estado"]["passo"] == 0
    app3.fechar()


def test_licao_que_mudou_recomeca_com_aviso(tmp_path, relogio):
    pasta = escrever_licoes(tmp_path / "licoes", [[LICAO_A]])
    banco = tmp_path / "xadrez.db"
    app1 = nova_licoes(banco, pasta, relogio)
    s = app1.treino.abrir("a")["estado"]["sessao"]
    app1.treino.avancar(s)
    app1.treino.avancar(s)
    app1.fechar()
    # Versão nova do app: a lição ganhou um passo no começo
    mudada = copy.deepcopy(LICAO_A)
    mudada["passos"].insert(0, {"tipo": "texto", "texto": "Novo começo.", "fen": LICAO_A["passos"][0]["fen"]})
    escrever_licoes(pasta, [[mudada]])
    app2 = nova_licoes(banco, pasta, relogio)
    r = app2.treino.abrir("a")
    assert r["estado"]["passo"] == 0 and not r["continuando"]
    assert "mudou numa versão nova" in r["aviso"]
    app2.fechar()


def test_licao_removida_nao_atrapalha(tmp_path, relogio):
    pasta = escrever_licoes(tmp_path / "licoes", [[LICAO_A, LICAO_B]])
    banco = tmp_path / "xadrez.db"
    ProgressoLicoes(banco).concluir("a", 3)
    app1 = nova_licoes(banco, pasta, relogio)
    app1.treino.abrir("b")
    app1.fechar()
    sem_b = escrever_licoes(tmp_path / "licoes2", [[LICAO_A]])
    app2 = nova_licoes(banco, sem_b, relogio)
    assert app2.treino.trilha()["total"]["licoes"] == 1
    assert app2.treino.abrir("a")["estado"]["passo"] == 0
    app2.fechar()


def test_licao_com_puzzles_guarda_os_puzzles_sorteados(tmp_path, relogio):
    """O passo de puzzle continua com os mesmos puzzles (sorteados quando o jogador chegou ao passo)."""
    pasta = escrever_licoes(tmp_path / "licoes", [[LICAO_A]])
    banco = tmp_path / "xadrez.db"
    app1 = nova_licoes(banco, pasta, relogio)
    s = app1.treino.sessao(app1.treino.abrir("a")["estado"]["sessao"])
    puzzle = {"id": "p1", "fen": "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "solucao": ["d1d8"], "rating": 600,
              "cor": "brancas", "fen_antes": "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "lance_adversario": "d1d2",
              "lances_jogador": 1, "temas": ["mateIn1"], "aberturas": []}
    s.puzzles, s.puzzle_indice = [puzzle], 0
    app1.treino._salvar(s)
    app1.fechar()
    app2 = nova_licoes(banco, pasta, relogio)
    s2 = app2.treino.sessao(app2.treino.abrir("a")["estado"]["sessao"])
    assert s2.puzzles == [puzzle]
    app2.fechar()


def test_licao_pela_api_com_o_app_reiniciado(tmp_path):
    pasta = escrever_licoes(tmp_path / "licoes", [[LICAO_A]])

    def app():
        return criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe", pasta_licoes=pasta)

    with TestClient(app()) as c:
        s = c.post("/api/licoes/a/abrir").json()["estado"]["sessao"]
        c.post(f"/api/licoes/sessoes/{s}/avancar")
        c.post(f"/api/licoes/sessoes/{s}/avancar")
        c.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "d1d7"})
    with TestClient(app()) as c:
        r = c.post("/api/licoes/a/abrir").json()
        assert r["continuando"] and r["estado"]["passo"] == 2 and r["estado"]["erros"] == 1
        # O id da sessão é novo; o antigo não existe mais (a tela pede /abrir de novo)
        assert c.post(f"/api/licoes/sessoes/{s + 99}/avancar").status_code == 404


# ---- Finais -------------------------------------------------------------------------------------------

def nova_finais(banco, pasta, relogio, motor):
    def fazer(a):
        progresso = a._guardar(ProgressoFinais(banco, agora=relogio))
        return TreinoFinais(progresso, motor, pasta, sorteio=random.Random(3), sessoes=a.sessoes)
    return Abertura(banco, fazer, relogio)


def test_final_continua_com_a_posicao_os_lances_e_a_dica(tmp_path, relogio):
    pasta = escrever_finais(tmp_path / "finais", [[FINAL_DAMA], [FINAL_EMPATE]])
    banco = tmp_path / "xadrez.db"
    motor = MotorFalso()
    app1 = nova_finais(banco, pasta, relogio, motor)
    s = app1.treino.sessao(app1.treino.abrir("empate")["estado"]["sessao"])
    s.indice, s.board = 0, chess.Board(FINAL_EMPATE["posicoes"][0])     # a posição em que só Rd5 segura
    app1.treino.dica(s.id)                         # a frase da técnica (grava a sessão)
    r = app1.treino.lance(s.id, "d6d5")
    assert r["situacao"] == "jogando"
    fen, sans = r["estado"]["fen"], r["estado"]["sans"]
    app1.fechar()

    app2 = nova_finais(banco, pasta, relogio, motor)
    r = app2.treino.abrir("empate")
    assert r["continuando"]
    e2 = r["estado"]
    assert e2["fen"] == fen and e2["sans"] == sans and e2["jogo"]["lances"] == 1 and e2["dicas"] == 1
    assert e2["posicao"] == 1 and e2["proxima_dica"] == "seta"
    assert app2.treino.progresso.um("empate")["tentativas"] == 1   # continuar não conta outra tentativa
    # Recarregar a tela também continua a mesma tentativa
    assert app2.treino.abrir("empate")["estado"]["sessao"] == e2["sessao"]
    # O segundo lance cumpre o limite de 2 lances: terminada, a tentativa sai do banco
    board = chess.Board(fen)
    r = app2.treino.lance(e2["sessao"], next(m.uci() for m in board.legal_moves if board.piece_at(m.from_square).piece_type == chess.KING))
    assert r["estado"]["jogo"]["lances"] == 2 and r["estado"]["terminou"]
    assert app2.sessoes.chaves("final") == []
    app2.fechar()


def test_final_tentar_de_novo_depois_de_reabrir_repete_a_posicao(tmp_path, relogio):
    pasta = escrever_finais(tmp_path / "finais", [[FINAL_DAMA]])
    banco = tmp_path / "xadrez.db"
    app1 = nova_finais(banco, pasta, relogio, MotorFalso(nota=-900))
    e = app1.treino.abrir("dama")["estado"]
    app1.treino.lance(e["sessao"], next(m.uci() for m in chess.Board(e["fen"]).legal_moves
                                        if not chess.Board(e["fen"]).gives_check(m)))
    app1.fechar()
    app2 = nova_finais(banco, pasta, relogio, MotorFalso(nota=-900))
    e2 = app2.treino.abrir("dama")["estado"]
    assert e2["posicao"] == e["posicao"] and e2["jogo"]["lances"] == 1
    novo = app2.treino.abrir("dama", mesma_de=e2["sessao"])["estado"]   # recomeçar no meio = falha
    assert novo["posicao"] == e["posicao"] and novo["jogo"]["lances"] == 0
    assert app2.treino.progresso.um("dama")["tentativas"] == 2
    app2.fechar()


def test_final_que_mudou_comeca_outra_tentativa(tmp_path, relogio):
    pasta = escrever_finais(tmp_path / "finais", [[FINAL_DAMA]])
    banco = tmp_path / "xadrez.db"
    app1 = nova_finais(banco, pasta, relogio, MotorFalso())
    app1.treino.abrir("dama")
    app1.fechar()
    mudado = {**FINAL_DAMA, "objetivo": {"tipo": "mate", "lances": 5}}
    escrever_finais(pasta, [[mudado]])
    app2 = nova_finais(banco, pasta, relogio, MotorFalso())
    r = app2.treino.abrir("dama")
    assert not r["continuando"] and "mudou numa versão nova" in r["aviso"]
    assert r["estado"]["jogo"]["limite"] == 5
    app2.fechar()


# ---- Aberturas ----------------------------------------------------------------------------------------

def nova_aberturas(banco, pasta, relogio):
    def fazer(a):
        progresso = a._guardar(ProgressoAberturas(banco, agora=relogio))
        return TreinoAberturas(progresso, pasta, sorteio=random.Random(1), sessoes=a.sessoes)
    return Abertura(banco, fazer, relogio)


def test_praticar_continua_a_mesma_linha(tmp_path, relogio):
    pasta = escrever_aberturas(tmp_path / "aberturas", [BRANCA, PRETA])
    banco = tmp_path / "xadrez.db"
    app1 = nova_aberturas(banco, pasta, relogio)
    e = app1.treino.praticar("branca", linha=1)          # a Siciliana
    app1.treino.lance(e["sessao"], "e2e4")               # 1.e4 c5
    r = app1.treino.lance(e["sessao"], "d2d4")           # fora do repertório: um erro
    assert not r["certo"]
    app1.fechar()

    app2 = nova_aberturas(banco, pasta, relogio)
    e2 = app2.treino.praticar("branca")
    assert e2["continuando"]
    assert [l["san"] for l in e2["lances"]] == ["e4", "c5"] and e2["erros"] == 1 and e2["acertos"] == 1
    # Errar de novo na mesma posição não conta outra vez (a posição já foi respondida nesta sessão)
    app2.treino.lance(e2["sessao"], "d2d4")
    assert app2.treino.progresso.posicoes("branca")[e2_posicao(app2, "branca", "e4 c5")]["erros"] == 1
    for uci in ("g1f3", "d2d4"):
        r = app2.treino.lance(e2["sessao"], uci)
    assert r["fim"]["linha"]["nome"] == "Siciliana" and r["fim"]["erros"] == 1
    assert app2.sessoes.chaves("abertura") == []
    app2.fechar()


def e2_posicao(app, abertura_id, sans):
    board = chess.Board()
    for san in sans.split():
        board.push_san(san)
    return board.epd()


def test_praticar_escolhendo_outra_linha_ou_nova(tmp_path, relogio):
    pasta = escrever_aberturas(tmp_path / "aberturas", [BRANCA, PRETA])
    banco = tmp_path / "xadrez.db"
    app1 = nova_aberturas(banco, pasta, relogio)
    e = app1.treino.praticar("branca", linha=0)
    app1.treino.lance(e["sessao"], "e2e4")
    app1.fechar()
    app2 = nova_aberturas(banco, pasta, relogio)
    outra = app2.treino.praticar("branca", linha=1)      # o jogador escolheu outra linha
    assert not outra["continuando"] and outra["lances"] == []
    assert app2.treino.praticar("branca")["sessao"] == outra["sessao"]
    assert app2.treino.praticar("branca", nova=True)["sessao"] != outra["sessao"]
    app2.fechar()


def test_praticar_linha_que_saiu_do_repertorio(tmp_path, relogio):
    pasta = escrever_aberturas(tmp_path / "aberturas", [BRANCA, PRETA])
    banco = tmp_path / "xadrez.db"
    app1 = nova_aberturas(banco, pasta, relogio)
    e = app1.treino.praticar("branca", linha=1)
    app1.treino.lance(e["sessao"], "e2e4")
    app1.fechar()
    sem_siciliana = copy.deepcopy(BRANCA)
    sem_siciliana["linhas"] = sem_siciliana["linhas"][:1]
    sem_siciliana["duvidosos"] = []
    for chave in [c for c in sem_siciliana["ideias"] if c.startswith("e4 c5")]:
        del sem_siciliana["ideias"][chave]
    escrever_aberturas(pasta, [sem_siciliana, PRETA])
    app2 = nova_aberturas(banco, pasta, relogio)
    e2 = app2.treino.praticar("branca")
    assert not e2["continuando"] and "mudou numa versão nova" in e2["aviso"] and e2["lances"] == []
    app2.fechar()


def preparar_revisao(banco, relogio, pasta):
    """Pratica as duas linhas da branca e passa um dia: 4 posições para revisar."""
    app = nova_aberturas(banco, pasta, relogio)
    for linha, lances in ((0, ("e2e4", "g1f3", "f1c4")), (1, ("e2e4", "g1f3", "d2d4"))):
        e = app.treino.praticar("branca", linha=linha)
        for uci in lances:
            app.treino.lance(e["sessao"], uci)
    app.fechar()
    relogio.agora += timedelta(days=1)


def test_revisao_continua_no_mesmo_dia_e_recomeca_no_outro(tmp_path, relogio):
    pasta = escrever_aberturas(tmp_path / "aberturas", [BRANCA, PRETA])
    banco = tmp_path / "xadrez.db"
    preparar_revisao(banco, relogio, pasta)
    app1 = nova_aberturas(banco, pasta, relogio)
    e = app1.treino.revisar()
    total = e["revisao"]["total"]
    assert total == 5
    uci = app1.treino.sessao(e["sessao"]).esperado["uci"]
    app1.treino.lance(e["sessao"], uci)                  # a primeira respondida (ainda sem "Próxima posição")
    app1.fechar()

    app2 = nova_aberturas(banco, pasta, relogio)
    e2 = app2.treino.revisar()
    assert e2["continuando"] and e2["revisao"]["indice"] == 1 and e2["revisao"]["total"] == total
    assert e2["acertos"] == 1 and not e2["revisao"]["resolvido"]
    app2.fechar()

    relogio.agora += timedelta(days=1)                   # outro dia: a revisão é refeita
    app3 = nova_aberturas(banco, pasta, relogio)
    e3 = app3.treino.revisar()
    assert not e3["continuando"] and e3["revisao"]["indice"] == 0 and e3["acertos"] == 0
    app3.fechar()


def test_abertura_pela_api_com_o_app_reiniciado(tmp_path):
    pasta = escrever_aberturas(tmp_path / "aberturas", [BRANCA, PRETA])

    def app():
        return criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe", pasta_aberturas=pasta)

    with TestClient(app()) as c:
        e = c.post("/api/aberturas/branca/praticar", json={"linha": 0}).json()
        c.post(f"/api/aberturas/sessoes/{e['sessao']}/lance", json={"uci": "e2e4"})
    with TestClient(app()) as c:
        e = c.post("/api/aberturas/branca/praticar", json={}).json()
        assert e["continuando"] and [l["san"] for l in e["lances"]] == ["e4", "e5"]
        e = c.post("/api/aberturas/branca/praticar", json={"nova": True}).json()
        assert not e["continuando"]
    # O banco ficou com a sessão nova (uma por abertura)
    import sqlite3
    conexao = sqlite3.connect(tmp_path / "dados" / "xadrez.db")
    linhas = conexao.execute("SELECT tipo, chave, estado FROM sessoes_treino").fetchall()
    conexao.close()
    assert [(l[0], l[1]) for l in linhas] == [("abertura", "praticar:branca")]
    assert json.loads(linhas[0][2])["modo"] == "praticar"
