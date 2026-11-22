"""Treino de finais (4.4): validação do conteúdo, os objetivos (com o "empatar" novo e a avaliação do
Stockfish), o progresso com o "dominado" depois de 3 sucessos seguidos, a condução de uma tentativa e
a API. Usa um conteúdo pequeno escrito aqui e um motor falso (o Stockfish de verdade só no fim)."""

import json

import chess
import chess.engine
import pytest
from fastapi.testclient import TestClient

from app.servidor import finais, licoes
from app.servidor.main import criar_app
from app.servidor.motor import MotorIndisponivel
from app.servidor.partidas import ErroPartida
from app.servidor.progresso_finais import ProgressoFinais, estrelas_do_resultado
from app.servidor.treino_finais import TreinoFinais
from app.servidor.treino_licoes import LIMIAR_PERDIDO, depois_do_adversario, depois_do_jogador

DAMA_MATE = "6k1/8/6K1/8/8/8/8/Q7 w - - 0 1"        # Dg7# e Da8#
DAMA_AFOGA = "7k/8/6K1/8/8/8/8/5Q2 w - - 0 1"       # Df7?? afoga; Df8# é mate
DAMA_LONGE = "8/8/3k4/8/8/8/8/4K2Q w - - 0 1"
PEAO_DEFESA = "8/8/3k4/8/8/3K4/3P4/8 b - - 0 1"     # só Rd5 segura
PEAO_CAPTURA = "8/8/8/8/8/3k4/3P4/1K6 b - - 0 1"    # Rxd2 empata na hora

FINAL_DAMA = {
    "id": "dama", "titulo": "Dama", "resumo": "Mate com a dama.", "explicacao": "Empurre o rei.",
    "objetivo": {"tipo": "mate", "lances": 3}, "dicas": ["Empurre o rei para a borda.", "Cuidado com o afogamento."],
    "acerto": "Boa!", "licoes": ["m2-mate-dama-e-rei"],
    "posicoes": [DAMA_MATE, DAMA_AFOGA, DAMA_LONGE],
}
FINAL_EMPATE = {
    "id": "empate", "titulo": "Empate", "resumo": "Segure.", "explicacao": "Fique na frente do peão.",
    "objetivo": {"tipo": "empatar", "lances": 2}, "dicas": ["Na frente do peão."],
    "posicoes": [PEAO_DEFESA, PEAO_CAPTURA],
}


def escrever(pasta, grupos, extras=()):
    pasta.mkdir(parents=True, exist_ok=True)
    lista = {"grupos": [{"titulo": f"Grupo {n}", "descricao": "Finais.", "finais": [f["id"] for f in fs]}
                        for n, fs in enumerate(grupos, start=1)]}
    (pasta / "lista.json").write_text(json.dumps(lista), encoding="utf-8")
    for final in [f for fs in grupos for f in fs] + list(extras):
        (pasta / f"{final['id']}.json").write_text(json.dumps(final), encoding="utf-8")
    return pasta


class MotorFalso:
    """Responde com o primeiro lance de `respostas` que for legal (ou o primeiro lance legal) e a nota pedida."""

    disponivel = True

    def __init__(self, nota=0):
        self.nota = nota          # do ponto de vista de quem joga (o computador)
        self.respostas: list[str] = []
        self.pedidos = 0

    def analisar(self, board, limite, multipv=1, opcoes=None, jogo=None, prioridade=0):
        self.pedidos += 1
        lance = next((chess.Move.from_uci(u) for u in self.respostas if chess.Move.from_uci(u) in board.legal_moves),
                     next(iter(board.legal_moves)))
        return [{"pv": [lance], "score": chess.engine.PovScore(chess.engine.Cp(self.nota), board.turn)}]


@pytest.fixture
def pasta(tmp_path):
    return escrever(tmp_path / "finais", [[FINAL_DAMA], [FINAL_EMPATE]])


@pytest.fixture
def motor_falso():
    return MotorFalso()


@pytest.fixture
def treino(tmp_path, pasta, motor_falso):
    progresso = ProgressoFinais(tmp_path / "xadrez.db")
    yield TreinoFinais(progresso, motor_falso, pasta, titulos_licoes=lambda: {"m2-mate-dama-e-rei": "Mate com dama"})
    progresso.fechar()


def abrir_na(treino, final_id, indice):
    """Abre o final e põe a posição `indice` (o sorteio é testado à parte)."""
    estado = treino.abrir(final_id)["estado"]
    s = treino.sessao(estado["sessao"])
    s.indice = indice
    s.board = chess.Board(treino.conteudo.finais[final_id]["posicoes"][indice]["fen"])
    return s.id


def problemas_de(tmp_path, **mudancas):
    final = {**FINAL_DAMA, **mudancas}
    pasta = escrever(tmp_path / "quebrado", [[final]])
    with pytest.raises(finais.ErroConteudo) as erro:
        finais.carregar(pasta)
    return "\n".join(erro.value.problemas)


# ---- Conteúdo ----------------------------------------------------------------------------------------------

def test_carrega_e_normaliza(pasta):
    conteudo = finais.carregar(pasta, licoes_validas={"m2-mate-dama-e-rei"})
    assert conteudo.ordem == ["dama", "empate"] and len(conteudo.grupos) == 2
    dama = conteudo.finais["dama"]
    assert dama["objetivo"] == {"tipo": "mate", "lances": 3} and len(dama["dicas"]) == 2
    assert [p["cor"] for p in dama["posicoes"]] == ["brancas", "brancas", "brancas"]
    assert conteudo.finais["empate"]["posicoes"][0]["cor"] == "pretas"
    publico = finais.publico(dama)
    assert publico["posicoes"] == 3 and publico["dicas"] == 2 and "borda" not in json.dumps(publico)


@pytest.mark.parametrize("mudancas, trecho", [
    ({"objetivo": {"tipo": "afogar", "lances": 3}}, "objetivo desconhecido"),
    ({"objetivo": {"tipo": "mate", "lances": 0}}, '"lances"'),
    ({"objetivo": {"tipo": "mate", "lances": 60}}, '"lances"'),
    ({"dicas": []}, '"dicas"'),
    ({"dicas": ["a", "b", "c", "d"]}, '"dicas"'),
    ({"posicoes": [DAMA_MATE]}, "2 a 6 posições"),
    ({"posicoes": [DAMA_MATE, "isto não é FEN"]}, "FEN inválida"),
    ({"posicoes": [DAMA_MATE, "Q5k1/8/6K1/8/8/8/8/8 w - - 0 1"]}, "impossível"),
    ({"posicoes": [DAMA_MATE, "7k/6Q1/6K1/8/8/8/8/8 b - - 0 1"]}, "já terminou"),
    ({"posicoes": [DAMA_MATE, DAMA_MATE]}, "repetida"),
    ({"posicoes": [DAMA_MATE, "6k1/7p/6K1/8/8/8/8/8 w - - 0 1"]}, "não tem material"),
    ({"objetivo": {"tipo": "promover", "lances": 9}}, "não tem peão"),
    ({"objetivo": {"tipo": "empatar", "lances": 9}}, "nem tem material"),
    ({"titulo": ""}, '"titulo"'),
])
def test_problemas_do_conteudo(tmp_path, mudancas, trecho):
    assert trecho in problemas_de(tmp_path, **mudancas)


def test_id_diferente_do_nome_do_arquivo(tmp_path):
    pasta = escrever(tmp_path / "f", [[FINAL_DAMA]])
    (pasta / "dama.json").write_text(json.dumps({**FINAL_DAMA, "id": "outro"}), encoding="utf-8")
    with pytest.raises(finais.ErroConteudo) as erro:
        finais.carregar(pasta)
    assert "diferente do nome" in " ".join(erro.value.problemas)


def test_licao_desconhecida_e_final_fora_da_lista(tmp_path):
    pasta = escrever(tmp_path / "f", [[FINAL_DAMA]], extras=[FINAL_EMPATE])
    with pytest.raises(finais.ErroConteudo) as erro:
        finais.carregar(pasta, licoes_validas=set())
    texto = "\n".join(erro.value.problemas)
    assert "lição desconhecida" in texto and "fora da lista.json: empate" in texto
    with pytest.raises(finais.ErroConteudo):
        finais.carregar(tmp_path / "nao_existe")


# ---- Objetivos (contas sem motor) ---------------------------------------------------------------------------

def passo(tipo, lances):
    return {"objetivo": {"tipo": tipo, "lances": lances}}


def test_empatar_pelas_regras_e_pelo_limite():
    board = chess.Board(PEAO_CAPTURA)
    lance = board.parse_san("Kxd2")
    board.push(lance)
    situacao, texto = depois_do_jogador(passo("empatar", 5), board, lance, 1, 0)
    assert situacao == "cumpriu" and "material" in texto
    # Sem empate pelas regras, o jogo continua até o limite (conferido depois da resposta)
    board = chess.Board(PEAO_DEFESA)
    lance = board.parse_san("Kd5")
    board.push(lance)
    assert depois_do_jogador(passo("empatar", 2), board, lance, 1, 0) is None
    board.push(board.parse_san("Kc3"))
    assert depois_do_adversario(passo("empatar", 2), board, 1, 0, None, avaliacao=-40) is None
    situacao, texto = depois_do_adversario(passo("empatar", 1), board, 1, 0, None, avaliacao=-40)
    assert situacao == "cumpriu" and "empate" in texto


def test_empatar_falha_quando_a_posicao_fica_perdida():
    board = chess.Board(PEAO_DEFESA)
    board.push(board.parse_san("Kc6"))   # sai da frente
    board.push(board.parse_san("Kc4"))
    situacao, texto = depois_do_adversario(passo("empatar", 9), board, 1, 0, None, avaliacao=-LIMIAR_PERDIDO - 1)
    assert situacao == "falhou" and "perdida" in texto
    assert depois_do_adversario(passo("empatar", 9), board, 1, 0, None, avaliacao=-LIMIAR_PERDIDO + 50) is None
    # Sem a avaliação (lições), só a promoção do adversário conta como derrota
    promove = chess.Board("8/3P4/8/8/8/2K5/8/6k1 w - - 0 1")
    promove.push(promove.parse_san("d8=Q"))
    promove.turn = chess.BLACK
    assert depois_do_adversario(passo("empatar", 9), promove, 1, 0, None)[0] == "falhou"
    # Levar mate é sempre falha
    mate = chess.Board("6k1/5ppp/8/8/8/8/8/3R2K1 w - - 0 1")
    mate.push(mate.parse_san("Rd8#"))
    assert depois_do_adversario(passo("empatar", 9), mate, 1, 0, None)[0] == "falhou"


def test_promover_com_a_avaliacao():
    # A dama nova foi capturada, mas a torre que sobrou ganha: vale (Lucena)
    board = chess.Board("3Q1r2/8/8/8/8/8/3R4/K5k1 b - - 0 1")
    captura = board.parse_san("Rxd8")
    board.push(captura)
    d8 = chess.parse_square("d8")
    assert depois_do_adversario(passo("promover", 9), board, 3, 0, d8, avaliacao=450)[0] == "cumpriu"
    assert depois_do_adversario(passo("promover", 9), board, 3, 0, d8, avaliacao=None)[0] == "falhou"
    # O peão foi capturado, mas a torre adversária fica de graça: também vale
    lucena = chess.Board("6K1/r5P1/8/8/8/8/5R2/7k b - - 0 1")
    lucena.push(lucena.parse_san("Rxg7+"))
    assert depois_do_adversario(passo("promover", 9), lucena, 3, 0, None, avaliacao=400)[0] == "cumpriu"
    situacao, texto = depois_do_adversario(passo("promover", 9), lucena, 3, 0, None, avaliacao=None)
    assert situacao == "falhou" and "capturado" in texto
    # A vitória escapou: no "promover" a avaliação perto de zero falha; no "mate", não (regra dos 50 lances)
    kp = chess.Board("8/8/3k4/8/3K4/8/3P4/8 w - - 0 1")
    kp.push(kp.parse_san("Kc3"))
    kp.push(kp.parse_san("Kd5"))
    situacao, texto = depois_do_adversario(passo("promover", 9), kp, 1, 0, None, avaliacao=0)
    assert situacao == "falhou" and "escapou" in texto
    assert depois_do_adversario(passo("promover", 9), kp, 1, 0, None, avaliacao=600) is None
    dama = chess.Board(DAMA_LONGE)
    dama.push(dama.parse_san("Qh5"))
    dama.push(dama.parse_san("Kd7"))
    assert depois_do_adversario(passo("mate", 30), dama, 1, 0, None, avaliacao=0) is None


# ---- Progresso ------------------------------------------------------------------------------------------------

def test_estrelas_do_resultado():
    assert estrelas_do_resultado(False, False, 0) == 0
    assert estrelas_do_resultado(True, True, 0) == 1
    assert estrelas_do_resultado(True, False, 1) == 2
    assert estrelas_do_resultado(True, False, 3) == 3


def test_dominado_depois_de_tres_sucessos_seguidos(tmp_path):
    p = ProgressoFinais(tmp_path / "xadrez.db")
    assert p.um("x")["status"] == "novo"
    p.comecar("x")
    assert p.um("x")["status"] == "tentado" and p.um("x")["tentativas"] == 1
    assert p.registrar("x", sucesso=True)["sucessos_seguidos"] == 1
    r = p.registrar("x", sucesso=True, com_seta=True)   # com a seta: não conta e zera a sequência
    assert r["sucessos_seguidos"] == 0 and r["estrelas"] == 2 and r["status"] == "vencido"
    p.registrar("x", sucesso=True)
    p.registrar("x", sucesso=False)                      # falhou: zera
    assert p.um("x")["sucessos_seguidos"] == 0
    p.registrar("x", sucesso=True)
    p.registrar("x", sucesso=True)
    r = p.registrar("x", sucesso=True)
    assert r["dominou_agora"] and r["status"] == "dominado" and r["estrelas"] == 3
    r = p.registrar("x", sucesso=False)                  # dominado não volta atrás
    assert r["status"] == "dominado" and r["estrelas"] == 3 and r["sucessos_seguidos"] == 0
    assert not p.registrar("x", sucesso=True)["dominou_agora"]
    p.fechar()
    # Fica no banco
    p = ProgressoFinais(tmp_path / "xadrez.db")
    assert p.todos()["x"]["status"] == "dominado"
    p.fechar()


# ---- Condução ---------------------------------------------------------------------------------------------------

def test_lista_com_progresso(treino):
    lista = treino.lista()
    assert [len(g["finais"]) for g in lista["grupos"]] == [1, 1]
    dama = lista["grupos"][0]["finais"][0]
    assert dama["progresso"]["status"] == "novo" and dama["progresso"]["para_dominar"] == 3
    assert lista["total"] == {"finais": 2, "dominados": 0, "estrelas": 0, "estrelas_max": 6}


def test_o_sorteio_nao_repete_a_ultima_posicao(treino):
    # "Outra posição" (sem nenhum lance); abrir a tela de novo continuaria a tentativa em andamento
    estado = treino.abrir("dama")["estado"]
    anteriores = [estado["posicao"]]
    for _ in range(11):
        estado = treino.abrir("dama", anterior=estado["sessao"])["estado"]
        anteriores.append(estado["posicao"])
    assert all(a != b for a, b in zip(anteriores, anteriores[1:]))
    assert set(anteriores) == {1, 2, 3}


def test_dar_o_mate_cumpre_e_grava(treino, motor_falso):
    r = treino.abrir("dama")
    assert r["final"]["licoes"] == [{"id": "m2-mate-dama-e-rei", "titulo": "Mate com dama"}]
    assert r["progresso"]["tentativas"] == 1
    s = abrir_na(treino, "dama", 0)
    r = treino.lance(s, "a1g7")   # Dg7#
    assert r["situacao"] == "cumpriu" and "Xeque-mate" in r["mensagem"] and "Boa!" in r["mensagem"]
    assert r["resposta"] is None and motor_falso.pedidos == 0
    assert r["estado"]["terminou"] and r["estado"]["resultado"]["sucessos_seguidos"] == 1
    assert r["estado"]["sans"] == ["Qg7#"]
    with pytest.raises(ErroPartida) as erro:
        treino.lance(s, "a1a8")
    assert erro.value.status == 409
    assert treino.lista()["grupos"][0]["finais"][0]["progresso"]["status"] == "vencido"


def test_afogar_falha_e_tentar_de_novo_repete_a_posicao(treino):
    s = abrir_na(treino, "dama", 1)
    r = treino.lance(s, "f1f7")   # Df7?? afoga
    assert r["situacao"] == "falhou" and "Afogamento" in r["mensagem"]
    assert r["estado"]["resultado"]["sucesso"] is False
    novo = treino.abrir("dama", mesma_de=s)["estado"]
    assert novo["posicao"] == 2 and novo["fen"] == chess.Board(DAMA_AFOGA).fen() and novo["sans"] == []
    assert treino.lance(novo["sessao"], "f1f8")["situacao"] == "cumpriu"


def test_estourar_o_limite(treino, motor_falso):
    s = abrir_na(treino, "dama", 2)
    motor_falso.nota = -900
    for uci in ("h1h2", "h2h1"):
        assert treino.lance(s, uci)["situacao"] == "jogando"
    r = treino.lance(s, "h1h2")
    assert r["situacao"] == "falhou" and "Acabaram os 3 lances" in r["mensagem"] and r["resposta"] is None


def test_recomecar_no_meio_conta_como_falha(treino, motor_falso):
    s = abrir_na(treino, "dama", 2)
    treino.lance(s, "h1h2")
    treino.abrir("dama", anterior=s)              # "Outra posição" depois de um lance
    linha = treino.progresso.um("dama")
    assert linha["tentativas"] == 2 and linha["status"] == "tentado"
    s2 = treino.abrir("dama")["estado"]["sessao"]
    treino.abrir("dama", anterior=s2)             # sem nenhum lance: não conta falha
    assert treino.progresso.um("dama")["sucessos_seguidos"] == 0


def test_dica_em_degraus_e_a_seta_nao_conta_para_dominar(treino, motor_falso):
    s = abrir_na(treino, "dama", 0)
    assert treino.dica(s)["texto"] == "Empurre o rei para a borda."
    r = treino.dica(s)
    assert r["tipo"] == "texto" and r["estado"]["proxima_dica"] == "seta" and not r["estado"]["usou_seta"]
    motor_falso.respostas = ["a1g7"]
    r = treino.dica(s)
    assert r["tipo"] == "lance" and (r["de"], r["para"]) == ("a1", "g7") and r["peca"] == "dama"
    assert r["estado"]["usou_seta"]
    r = treino.lance(s, "a1g7")
    assert r["situacao"] == "cumpriu" and r["estado"]["resultado"]["com_seta"]
    assert r["estado"]["resultado"]["sucessos_seguidos"] == 0 and r["estado"]["resultado"]["estrelas"] == 1


def test_tres_sucessos_seguidos_dominam(treino):
    for _ in range(3):
        s = abrir_na(treino, "dama", 0)
        resultado = treino.lance(s, "a1a8")["estado"]["resultado"]   # Da8#
    assert resultado["dominou_agora"] and resultado["estrelas"] == 3
    assert treino.lista()["total"]["dominados"] == 1


def test_empatar_com_o_motor_falso(treino, motor_falso):
    s = abrir_na(treino, "empate", 0)
    motor_falso.respostas = ["d3c3"]
    motor_falso.nota = 40
    r = treino.lance(s, "d6d5")
    assert r["situacao"] == "jogando" and r["resposta"]["san"] == "Kc3"
    motor_falso.respostas = ["c3d3"]
    r = treino.lance(s, "d5c5")
    assert r["situacao"] == "cumpriu" and "segurou 2 lances" in r["mensagem"]
    # Agora a posição fica perdida (o computador avalia +500 para ele)
    s = abrir_na(treino, "empate", 0)
    motor_falso.nota = 500
    r = treino.lance(s, "d6c6")
    assert r["situacao"] == "falhou" and "perdida" in r["mensagem"]


def test_erros_da_conducao(treino, tmp_path, pasta):
    with pytest.raises(ErroPartida) as erro:
        treino.abrir("nao-existe")
    assert erro.value.status == 404
    with pytest.raises(ErroPartida) as erro:
        treino.sessao(999)
    assert erro.value.status == 404
    s = abrir_na(treino, "dama", 2)
    with pytest.raises(ErroPartida):
        treino.lance(s, "a1a2")   # não há peça em a1
    with pytest.raises(ErroPartida):
        treino.lance(s, "xyz")
    # Sem o Stockfish: o lance volta e a tela recebe um erro (o mate em 1 ainda funciona)
    sem_motor = TreinoFinais(ProgressoFinais(tmp_path / "outro.db"), None, pasta)
    s = abrir_na(sem_motor, "dama", 2)
    with pytest.raises(MotorIndisponivel):
        sem_motor.lance(s, "h1h2")
    estado = sem_motor._estado(sem_motor.sessao(s))
    assert estado["fen"] == chess.Board(DAMA_LONGE).fen() and estado["jogo"]["lances"] == 0
    sem_motor.dica(s)
    sem_motor.dica(s)
    with pytest.raises(MotorIndisponivel):
        sem_motor.dica(s)
    s = abrir_na(sem_motor, "dama", 0)
    assert sem_motor.lance(s, "a1g7")["situacao"] == "cumpriu"
    sem_motor.progresso.fechar()


def test_conteudo_quebrado_vira_erro_amigavel(tmp_path):
    pasta = escrever(tmp_path / "q", [[{**FINAL_DAMA, "posicoes": []}]])
    treino = TreinoFinais(ProgressoFinais(), None, pasta)
    with pytest.raises(ErroPartida) as erro:
        treino.lista()
    assert erro.value.status == 500


# ---- API --------------------------------------------------------------------------------------------------------

def test_api_dos_finais(tmp_path, pasta):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe", pasta_finais=pasta)
    with TestClient(app) as c:
        lista = c.get("/api/finais").json()
        assert lista["total"]["finais"] == 2
        r = c.post("/api/finais/dama/abrir").json()
        assert r["final"]["titulo"] == "Dama" and "dicas" in r["final"]
        app.state.treino_finais.sessao(r["estado"]["sessao"]).board = chess.Board(DAMA_MATE)
        s = r["estado"]["sessao"]
        assert c.post(f"/api/finais/sessoes/{s}/dica").json()["tipo"] == "texto"
        r = c.post(f"/api/finais/sessoes/{s}/lance", json={"uci": "a1g7"}).json()
        assert r["situacao"] == "cumpriu"
        novo = c.post("/api/finais/dama/abrir", json={"mesma_de": s}).json()["estado"]
        assert novo["sessao"] != s
        app.state.treino_finais.sessao(novo["sessao"]).board = chess.Board(DAMA_LONGE)
        r = c.post(f"/api/finais/sessoes/{novo['sessao']}/lance", json={"uci": "h1h2"})
        assert r.status_code == 503 and "Stockfish" in r.json()["erro"]
        assert c.post("/api/finais/nao-existe/abrir").status_code == 404
        assert c.post("/api/finais/sessoes/999/lance", json={"uci": "e2e4"}).status_code == 404
        assert c.get("/api/finais").json()["grupos"][0]["finais"][0]["progresso"]["status"] == "vencido"


def test_api_com_o_conteudo_de_verdade(tmp_path):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe")
    with TestClient(app) as c:
        lista = c.get("/api/finais").json()
        assert lista["total"]["finais"] == 8 and len(lista["grupos"]) == 3
        r = c.post("/api/finais/rei-e-peao-empatar/abrir").json()
        assert r["final"]["objetivo"]["tipo"] == "empatar"
        assert r["final"]["licoes"] and all(l["titulo"] for l in r["final"]["licoes"])
    # Os pré-requisitos existem na trilha de lições
    finais.carregar(licoes_validas=set(licoes.carregar().ordem))


# ---- Com o Stockfish ----------------------------------------------------------------------------------------------

def test_com_o_stockfish(tmp_path, motor):
    """Pendurar a dama: o computador captura e a tentativa falha. Sair da frente do peão: fica perdida."""
    progresso = ProgressoFinais(tmp_path / "xadrez.db")
    treino = TreinoFinais(progresso, motor)
    s = abrir_na(treino, "dama-e-rei", 0)            # 8/8/3k4/8/8/8/8/4K2Q w
    r = treino.lance(s, "h1d5")                     # Dd5+?? : o rei captura
    assert r["resposta"]["uci"] == "d6d5" and r["situacao"] == "falhou"
    assert r["mensagem"].startswith("O computador capturou a dama")
    s = abrir_na(treino, "rei-e-peao-empatar", 0)    # 8/8/3k4/8/8/3K4/3P4/8 b: só Rd5 segura
    r = treino.lance(s, "d6d7")                     # Rd7?? : as brancas tomam a frente
    assert r["situacao"] == "falhou" and "perdida" in r["mensagem"]
    s = abrir_na(treino, "rei-e-peao-empatar", 0)
    r = treino.lance(s, "d6d5")
    assert r["situacao"] == "jogando"
    dica = treino.dica(treino.dica(s)["estado"]["sessao"])
    assert dica["tipo"] == "texto"
    seta = treino.dica(s)
    assert seta["tipo"] == "lance" and seta["peca"] == "rei"
    progresso.fechar()
