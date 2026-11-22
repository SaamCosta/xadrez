"""Motor de lições (4.1): validação do conteúdo, trilha com desbloqueio, estrelas, os cinco tipos de
passo (exercício com erros comuns, continuação e dica em degraus; quiz; "jogar até" cumprindo e
falhando o objetivo) e a API. Usa um conteúdo pequeno escrito aqui, numa pasta temporária."""

import json

import chess
import pytest
from fastapi.testclient import TestClient

from app.servidor import licoes
from app.servidor.main import criar_app
from app.servidor.partidas import ErroPartida
from app.servidor.progresso_licoes import ProgressoLicoes
from app.servidor.treino_licoes import (
    TreinoLicoes, depois_do_adversario, depois_do_jogador, estrelas_por,
)

CORREDOR = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"
DUAS_TORRES = "3r2k1/5ppp/8/8/8/8/4RPPP/4R1K1 w - - 0 1"
DAMA_MATE = "6k1/8/6K1/8/8/8/8/Q7 w - - 0 1"  # Dg7# e Da8#

LICAO_A = {
    "id": "a", "titulo": "Lição A", "resumo": "A primeira.",
    "passos": [
        {"tipo": "texto", "texto": "Olá **mundo**.", "fen": CORREDOR, "setas": [["d1", "d8", "vermelho"]],
         "destaques": ["g8"]},
        {"tipo": "demonstracao", "fen": CORREDOR, "texto": "Veja.",
         "lances": [{"lance": "Rd8#", "comentario": "Mate."}]},
        {"tipo": "exercicio", "fen": CORREDOR, "pergunta": "Mate em 1.", "respostas": ["Rd8#"],
         "erros_comuns": [{"lance": "Rd7", "retorno": "Assim não dá xeque."}],
         "dica": "Última fileira.", "acerto": "Isso!"},
        {"tipo": "quiz", "pergunta": "Quanto vale a torre?",
         "opcoes": [{"texto": "3", "retorno": "Não."}, {"texto": "5", "certa": True, "retorno": "Sim."}]},
    ],
}
LICAO_B = {
    "id": "b", "titulo": "Lição B", "resumo": "A segunda.",
    "passos": [
        {"tipo": "exercicio", "fen": DUAS_TORRES, "pergunta": "Mate em 2.", "respostas": ["Re8+"],
         "continuacao": [{"adversario": "Rxe8", "pergunta": "Termine.", "respostas": ["Rxe8#"]}]},
        {"tipo": "exercicio", "fen": DAMA_MATE, "pergunta": "Mate.", "respostas": ["Qg7#"]},
    ],
}
LICAO_C = {
    "id": "c", "titulo": "Lição C", "resumo": "Jogar.",
    "passos": [
        {"tipo": "jogar_ate", "fen": DAMA_MATE, "texto": "Dê mate.", "objetivo": {"tipo": "mate", "lances": 3},
         "dica": "Encoste a dama."},
    ],
}


def escrever(pasta, licoes_por_modulo, extras=None):
    pasta.mkdir(parents=True, exist_ok=True)
    modulos = []
    for numero, lista in enumerate(licoes_por_modulo, start=1):
        for licao in lista:
            (pasta / f"{licao['id']}.json").write_text(json.dumps(licao, ensure_ascii=False), encoding="utf-8")
        modulos.append({"id": f"m{numero}", "titulo": f"Módulo {numero}", "descricao": "Teste.",
                        "licoes": [licao["id"] for licao in lista]})
    for nome, conteudo in (extras or {}).items():
        (pasta / nome).write_text(conteudo, encoding="utf-8")
    (pasta / "trilha.json").write_text(json.dumps({"modulos": modulos}), encoding="utf-8")
    return pasta


@pytest.fixture
def pasta(tmp_path):
    return escrever(tmp_path / "licoes", [[LICAO_A, LICAO_B], [LICAO_C]])


@pytest.fixture
def treino(tmp_path, pasta):
    progresso = ProgressoLicoes(tmp_path / "xadrez.db")
    yield TreinoLicoes(progresso, motor=None, pasta=pasta)
    progresso.fechar()


def problemas_de(licao):
    return licoes.normalizar_licao(licao, licao["id"])[1]


# ---- Validação -----------------------------------------------------------------------------------------

def test_conteudo_valido_normalizado(pasta):
    trilha = licoes.carregar(pasta)
    assert trilha.ordem == ["a", "b", "c"]
    assert trilha.anterior("c") == "b" and trilha.proxima("b") == "c" and trilha.proxima("c") is None
    texto, demo, exercicio, quiz = trilha.licoes["a"]["passos"]
    assert texto["setas"] == [{"de": "d1", "para": "d8", "cor": "red"}]
    assert texto["destaques"] == [{"casa": "g8", "cor": "green"}]
    assert demo["lances"][0]["uci"] == "d1d8" and demo["lances"][0]["san"] == "Rd8#"
    assert exercicio["etapas"][0]["respostas"] == ["d1d8"] and exercicio["etapas"][0]["aceita_mate"]
    assert exercicio["etapas"][0]["erros"] == {"d1d7": "Assim não dá xeque."}
    assert exercicio["cor"] == "brancas" and exercicio["orientacao"] == "brancas"
    etapas = trilha.licoes["b"]["passos"][0]["etapas"]
    assert etapas[0]["adversario"] == {"uci": "d8e8", "san": "Rxe8"} and etapas[1]["respostas"] == ["e1e8"]
    assert quiz["opcoes"][1]["certa"] is True


@pytest.mark.parametrize("mudanca, trecho", [
    ({"fen": "8/8/8/8/8/8/8/8 w - - 0 1"}, "posição impossível"),
    ({"fen": "não é fen"}, "FEN inválida"),
    ({"respostas": ["Rd9"]}, "não é legal"),
    ({"respostas": ["Qd8"]}, "não é legal"),
    ({"respostas": []}, "pelo menos uma resposta"),
    ({"erros_comuns": [{"lance": "Rd8#", "retorno": "x"}]}, "está nas respostas e nos erros comuns"),
    ({"setas": [["d1", "z9"]]}, "casa inválida"),
    ({"setas": [["d1", "d8", "roxo"]]}, "cor desconhecida"),
    ({"pergunta": ""}, 'falta o texto "pergunta"'),
])
def test_exercicio_com_problema(mudanca, trecho):
    exercicio = {**LICAO_A["passos"][2], **mudanca}
    problemas = problemas_de({**LICAO_A, "passos": [exercicio]})
    assert any(trecho in p for p in problemas), problemas
    assert all(p.startswith("lição a, passo 1 (exercicio)") for p in problemas)


def test_outros_problemas():
    quiz_sem_certa = {"tipo": "quiz", "pergunta": "?", "opcoes": [{"texto": "x", "retorno": "y"}] * 2}
    assert any("nenhuma opção certa" in p for p in problemas_de({**LICAO_A, "passos": [quiz_sem_certa]}))
    assert any("tipo de passo desconhecido" in p for p in problemas_de({**LICAO_A, "passos": [{"tipo": "video"}]}))
    assert any('"id" do arquivo' in p for p in licoes.normalizar_licao(LICAO_A, "outra")[1])
    jogo = {**LICAO_C["passos"][0], "objetivo": {"tipo": "voar", "lances": 0}}
    problemas = problemas_de({**LICAO_C, "passos": [jogo]})
    assert any("objetivo desconhecido" in p for p in problemas) and any('"lances"' in p for p in problemas)
    sem_peao = {**LICAO_C["passos"][0], "objetivo": {"tipo": "promover", "lances": 5}}
    assert any("não tem peão" in p for p in problemas_de({**LICAO_C, "passos": [sem_peao]}))
    demo_ilegal = {"tipo": "demonstracao", "texto": "x", "lances": [{"lance": "e5", "comentario": "?"}]}
    assert any("não é legal" in p for p in problemas_de({**LICAO_A, "passos": [demo_ilegal]}))
    continuacao_ruim = {**LICAO_B["passos"][0], "continuacao": [{"adversario": "Kh8", "respostas": ["Rxe8#"]}]}
    assert any("não é legal" in p for p in problemas_de({**LICAO_B, "passos": [continuacao_ruim]}))


def test_carregar_junta_todos_os_problemas(tmp_path):
    ruim = {**LICAO_A, "passos": [{**LICAO_A["passos"][2], "respostas": ["Rd9"]}]}
    pasta = escrever(tmp_path / "ruim", [[ruim]], extras={"solta.json": "{}", "quebrada.json": "{ não"})
    with pytest.raises(licoes.ErroConteudo) as erro:
        licoes.carregar(pasta)
    texto = "\n".join(erro.value.problemas)
    assert "Rd9" in texto and "fora da trilha.json: quebrada, solta" in texto
    with pytest.raises(licoes.ErroConteudo):
        licoes.carregar(tmp_path / "nao-existe")


def test_publico_nao_mostra_respostas(pasta):
    trilha = licoes.carregar(pasta)
    exercicio = licoes.publico(trilha.licoes["b"]["passos"][0])
    assert exercicio == {**exercicio, "pergunta": "Mate em 2.", "etapas": 2, "cor": "brancas"}
    assert "respostas" not in exercicio
    quiz = licoes.publico(trilha.licoes["a"]["passos"][3])
    assert quiz["opcoes"] == ["3", "5"]


# ---- Estrelas, trilha e progresso ---------------------------------------------------------------------------

def test_estrelas_por_falhas():
    assert [estrelas_por(n) for n in range(6)] == [3, 2, 2, 2, 1, 1]


def test_trilha_com_desbloqueio(treino):
    trilha = treino.trilha()
    situacoes = [l["situacao"] for m in trilha["modulos"] for l in m["licoes"]]
    assert situacoes == ["disponivel", "bloqueada", "bloqueada"]
    assert trilha["proxima"] == "a" and trilha["total"] == {"licoes": 3, "concluidas": 0, "estrelas": 0, "estrelas_max": 9}
    with pytest.raises(ErroPartida) as erro:
        treino.abrir("b")
    assert erro.value.status == 409 and "Lição A" in erro.value.mensagem
    with pytest.raises(ErroPartida):
        treino.abrir("nao-existe")


def fazer_licao_a(treino, errar=0):
    s = treino.abrir("a", recomecar=True)["estado"]["sessao"]
    treino.avancar(s)  # texto
    treino.avancar(s)  # demonstração
    for _ in range(errar):
        assert treino.lance(s, "h2h3")["certo"] is False
    assert treino.lance(s, "d1d8")["certo"] is True
    treino.avancar(s)
    assert treino.quiz(s, 1)["certa"] is True
    return treino.avancar(s)["fim"]


def test_licao_inteira_tres_estrelas_libera_a_proxima(treino):
    fim = fazer_licao_a(treino)
    assert fim["estrelas"] == 3 and fim["primeira_vez"] and fim["proxima"] == {"id": "b", "titulo": "Lição B"}
    assert fim["modulo"]["concluido"] is False
    trilha = treino.trilha()
    licoes_ = trilha["modulos"][0]["licoes"]
    assert [l["situacao"] for l in licoes_] == ["concluida", "disponivel"] and licoes_[0]["estrelas"] == 3
    assert trilha["proxima"] == "b" and trilha["total"]["estrelas"] == 3


def test_refazer_nunca_tira_estrelas(treino, tmp_path):
    assert fazer_licao_a(treino, errar=5)["estrelas"] == 1
    fim = fazer_licao_a(treino, errar=1)
    assert fim["estrelas"] == 2 and fim["melhor"] == 2 and not fim["primeira_vez"]
    fim = fazer_licao_a(treino, errar=4)
    assert fim["estrelas"] == 1 and fim["melhor"] == 2
    # O progresso fica no banco: outra conexão vê o mesmo
    outro = ProgressoLicoes(tmp_path / "xadrez.db")
    linha = outro.todos()["a"]
    assert linha["status"] == "concluida" and linha["estrelas"] == 2 and linha["tentativas"] == 3
    outro.fechar()


def test_nao_avanca_sem_resolver_e_continua_a_sessao(treino):
    aberta = treino.abrir("a")
    s = aberta["estado"]["sessao"]
    assert aberta["continuando"] is False and aberta["estado"]["resolvido"]  # texto
    treino.avancar(s)
    treino.avancar(s)
    with pytest.raises(ErroPartida):
        treino.avancar(s)  # o exercício ainda não foi resolvido
    de_novo = treino.abrir("a")
    assert de_novo["continuando"] and de_novo["estado"]["sessao"] == s and de_novo["estado"]["passo"] == 2
    recomecada = treino.abrir("a", recomecar=True)
    assert recomecada["estado"]["passo"] == 0 and recomecada["estado"]["sessao"] != s
    with pytest.raises(ErroPartida):
        treino.sessao(s)  # a antiga foi descartada


# ---- Exercício e quiz -----------------------------------------------------------------------------------------

def resolver(treino, s):
    """Resolve o passo atual sem errar (exercício: as respostas; quiz: a opção certa)."""
    passo = treino.sessao(s).atual
    if passo["tipo"] == "exercicio":
        for etapa in passo["etapas"]:
            treino.lance(s, etapa["respostas"][0])
    elif passo["tipo"] == "quiz":
        treino.quiz(s, next(i for i, opcao in enumerate(passo["opcoes"]) if opcao["certa"]))


def ir_ao_passo(treino, licao_id, passo):
    s = treino.abrir(licao_id, recomecar=True)["estado"]["sessao"]
    for _ in range(passo):
        resolver(treino, s)
        treino.avancar(s)
    return s


def test_exercicio_erro_comum_erro_geral_e_acerto(treino):
    s = ir_ao_passo(treino, "a", 2)
    r = treino.lance(s, "d1d7")
    assert r["certo"] is False and r["retorno"] == "Assim não dá xeque." and r["san"] == "Rd7"
    r = treino.lance(s, "h2h3")
    assert r["certo"] is False and r["retorno"] == licoes.RETORNO_ERRADO and r["estado"]["erros"] == 2
    with pytest.raises(ErroPartida):
        treino.lance(s, "d1d9")
    with pytest.raises(ErroPartida):
        treino.lance(s, "a1a8")  # ilegal
    r = treino.lance(s, "d1d8")
    assert r["certo"] and r["retorno"] == "Isso!" and r["estado"]["resolvido"]
    with pytest.raises(ErroPartida):
        treino.lance(s, "g1f1")  # o passo já foi resolvido


def test_exercicio_com_continuacao(treino):
    fazer_licao_a(treino)
    s = treino.abrir("b")["estado"]["sessao"]
    r = treino.lance(s, "e2e8")
    assert r["certo"] and r["resposta"] == {"uci": "d8e8", "san": "Rxe8"}
    assert r["estado"]["etapa"] == 1 and r["estado"]["pergunta"] == "Termine." and not r["estado"]["resolvido"]
    assert treino.lance(s, "e1e8")["estado"]["resolvido"]


def test_qualquer_mate_vale(treino):
    fazer_licao_a(treino)
    s = ir_ao_passo(treino, "b", 1)
    r = treino.lance(s, "a1a8")  # a resposta escrita é Dg7#, mas Da8# também é mate
    assert r["certo"] and r["estado"]["resolvido"]


def test_dica_em_degraus(treino):
    s = ir_ao_passo(treino, "a", 2)
    assert treino.abrir("a")["estado"]["proxima_dica"] == "texto"
    r = treino.dica(s)
    assert r["tipo"] == "texto" and r["texto"] == "Última fileira." and r["estado"]["dicas"] == 1
    r = treino.dica(s)
    assert r == {**r, "tipo": "casa", "casa": "d1", "peca": "torre"}
    r = treino.dica(s)
    assert r["tipo"] == "resposta" and r["certo"] and r["mostrado"] and r["estado"]["resolvido"]
    assert r["estado"]["dicas"] == 3
    with pytest.raises(ErroPartida):
        treino.dica(s)


def test_dica_sem_texto_comeca_pela_peca_e_mostra_a_continuacao(treino):
    fazer_licao_a(treino)
    s = treino.abrir("b")["estado"]["sessao"]
    assert treino.dica(s)["tipo"] == "casa"
    r = treino.dica(s)
    assert r["tipo"] == "resposta" and r["resposta"]["san"] == "Rxe8" and not r["estado"]["resolvido"]
    assert treino.dica(s)["casa"] == "e1"  # na etapa seguinte a dica recomeça


def test_quiz(treino):
    s = ir_ao_passo(treino, "a", 3)
    r = treino.quiz(s, 0)
    assert r["certa"] is False and r["retorno"] == "Não." and not r["estado"]["resolvido"]
    with pytest.raises(ErroPartida):
        treino.quiz(s, 7)
    r = treino.quiz(s, 1)
    assert r["certa"] and r["estado"]["resolvido"] and r["estado"]["erros"] == 1
    fim = treino.avancar(s)["fim"]
    assert fim["estrelas"] == 2 and fim["erros"] == 1


# ---- "Jogar até" ----------------------------------------------------------------------------------------------

def abrir_c(treino):
    fazer_licao_a(treino)
    s = treino.abrir("b")["estado"]["sessao"]
    treino.lance(s, "e2e8")
    treino.lance(s, "e1e8")
    treino.avancar(s)
    treino.lance(s, "a1g7")
    treino.avancar(s)
    return treino.abrir("c")["estado"]["sessao"]


def test_jogar_ate_cumpre_o_mate(treino):
    s = abrir_c(treino)
    estado = treino.abrir("c")["estado"]
    assert estado["jogo"] == {"lances": 0, "limite": 3, "falhou": False, "falhas": 0, "pode_pular": True}
    r = treino.lance(s, "a1a8")
    assert r["situacao"] == "cumpriu" and r["resposta"] is None and r["estado"]["resolvido"]
    fim = treino.avancar(s)["fim"]
    assert fim["estrelas"] == 3 and fim["modulo"]["concluido"] and fim["proxima"] is None


def test_jogar_ate_falha_por_afogamento_recomeca_e_pula(treino):
    s = abrir_c(treino)
    r = treino.lance(s, "a1f6")  # Df6?? : o rei de g8 fica sem lances (não é xeque) = afogamento
    assert r["situacao"] == "falhou" and "Afogamento" in r["mensagem"] and r["estado"]["jogo"]["falhou"]
    with pytest.raises(ErroPartida):
        treino.lance(s, "f6f7")  # depois de falhar, só recomeçando
    estado = treino.reiniciar(s)["estado"]
    assert estado["fen"] == DAMA_MATE and estado["jogo"]["falhas"] == 1 and estado["erros"] == 1
    r = treino.dica(s)
    assert r["tipo"] == "texto" and r["texto"] == "Encoste a dama."
    assert treino.pular(s)["estado"]["resolvido"]  # sem Stockfish dá para pular logo
    assert treino.avancar(s)["fim"]["estrelas"] == 2


def test_objetivos_sem_motor():
    passo = {"objetivo": {"tipo": "mate", "lances": 1}}
    board = chess.Board(DAMA_MATE)
    lance = chess.Move.from_uci("a1b1")
    board.push(lance)
    assert depois_do_jogador(passo, board, lance, 1, 9)[0] == "falhou"  # acabaram os lances
    # Promover: a peça nova tem de sobreviver à resposta do adversário
    passo = {"objetivo": {"tipo": "promover", "lances": 5}}
    board = chess.Board("1r5k/P7/8/8/8/8/8/K7 w - - 0 1")
    lance = chess.Move.from_uci("a7a8q")
    board.push(lance)
    assert depois_do_jogador(passo, board, lance, 1, 0) is None
    board.push_uci("b8a8")
    assert depois_do_adversario(passo, board, 1, 0, chess.A8)[0] == "falhou"
    board = chess.Board("7k/P7/8/8/8/8/8/K7 w - - 0 1")
    board.push_uci("a7a8q")
    board.push_uci("h8h7")
    assert depois_do_adversario(passo, board, 1, 0, chess.A8)[0] == "cumpriu"
    # O rei captura o último peão: a mensagem fala do peão, e não do empate por falta de material
    board = chess.Board("8/8/8/8/3k4/4P3/8/K7 b - - 0 1")
    board.push_uci("d4e3")
    assert depois_do_adversario(passo, board, 1, 0, None) == ("falhou", "Seu peão foi capturado.")
    # Não perder material: perdeu uma peça = falhou; chegou ao fim do limite inteiro = cumpriu
    passo = {"objetivo": {"tipo": "nao_perder", "lances": 2}}
    board = chess.Board("4k3/8/8/3n4/8/8/8/R3K3 w - - 0 1")
    inicial = 5 - 3
    lance = chess.Move.from_uci("a1a5")
    board.push(lance)
    assert depois_do_jogador(passo, board, lance, 1, inicial) is None
    board.push_uci("d5b4")
    assert depois_do_adversario(passo, board, 1, inicial, None) is None
    board.push_uci("a5a8")
    board.push_uci("e8e7")
    assert depois_do_adversario(passo, board, 2, inicial, None)[0] == "cumpriu"
    # Uma troca (o adversário captura, mas dá para recapturar) não falha; perder sem volta falha na hora
    board = chess.Board("4k3/8/8/3n4/8/8/1P2N3/4K3 w - - 0 1")
    inicial = 4 - 3
    board.push_uci("e2c3")
    board.push_uci("d5c3")
    assert depois_do_adversario(passo, board, 1, inicial, None) is None  # bxc3 recupera: troca igual
    board = chess.Board("4k3/8/8/3n4/8/8/1P6/2R1K3 w - - 0 1")
    board.push_uci("c1c3")
    board.push_uci("d5c3")
    assert depois_do_adversario(passo, board, 1, 6 - 3, None)[0] == "falhou"  # bxc3 não paga a torre


def test_jogar_ate_com_o_stockfish(tmp_path, motor):
    """Pendurar a torre num "não perder material": o computador captura e a tentativa falha."""
    licao = {"id": "x", "titulo": "X", "resumo": "X", "passos": [
        {"tipo": "jogar_ate", "fen": "6k1/5ppp/8/3n4/8/8/5PPP/2R3K1 w - - 0 1", "texto": "Não perca nada.",
         "objetivo": {"tipo": "nao_perder", "lances": 3}}]}
    pasta = escrever(tmp_path / "x", [[licao]])
    progresso = ProgressoLicoes(tmp_path / "xadrez.db")
    treino = TreinoLicoes(progresso, motor, pasta)
    s = treino.abrir("x")["estado"]["sessao"]
    assert treino.abrir("x")["estado"]["jogo"]["pode_pular"] is False  # com o Stockfish, só depois de falhar
    r = treino.lance(s, "c1c4")  # Tc4: uma casa que o cavalo de d5 não alcança
    assert r["situacao"] == "continua" and r["resposta"] is not None
    treino.reiniciar(s)
    r = treino.lance(s, "c1c3")  # Tc3?? : o cavalo de d5 captura e não há recaptura
    assert r["resposta"]["uci"] == "d5c3" and r["situacao"] == "falhou" and r["estado"]["erros"] == 1
    assert treino.abrir("x")["estado"]["jogo"]["pode_pular"] is False  # uma falha só
    estado = treino.reiniciar(s)["estado"]
    assert estado["jogo"]["falhas"] == 1
    dica = treino.dica(s)
    assert dica["tipo"] == "lance" and dica["de"] in ("c1", "f2", "g2", "h2", "g1")
    progresso.fechar()


# ---- API --------------------------------------------------------------------------------------------------------

def test_api_das_licoes(tmp_path, pasta):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe", pasta_licoes=pasta)
    with TestClient(app) as cliente:
        trilha = cliente.get("/api/licoes").json()
        assert trilha["proxima"] == "a" and len(trilha["modulos"]) == 2
        assert cliente.post("/api/licoes/b/abrir").status_code == 409
        aberta = cliente.post("/api/licoes/a/abrir", json={}).json()
        s = aberta["estado"]["sessao"]
        assert aberta["licao"]["passos"][2]["pergunta"] == "Mate em 1." and "respostas" not in aberta["licao"]["passos"][2]
        assert cliente.post(f"/api/licoes/sessoes/{s}/avancar").json()["estado"]["passo"] == 1
        cliente.post(f"/api/licoes/sessoes/{s}/avancar")
        assert cliente.post(f"/api/licoes/sessoes/{s}/avancar").status_code == 409
        assert cliente.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "d1d7"}).json()["certo"] is False
        assert cliente.post(f"/api/licoes/sessoes/{s}/dica").json()["tipo"] == "texto"
        assert cliente.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "d1d8"}).json()["certo"]
        cliente.post(f"/api/licoes/sessoes/{s}/avancar")
        assert cliente.post(f"/api/licoes/sessoes/{s}/quiz", json={"opcao": 1}).json()["certa"]
        fim = cliente.post(f"/api/licoes/sessoes/{s}/avancar").json()["fim"]
        assert fim["estrelas"] == 2 and fim["erros"] == 1 and fim["dicas"] == 1
        assert cliente.post("/api/licoes/sessoes/999/avancar").status_code == 404
        assert cliente.get("/api/licoes").json()["proxima"] == "b"


def test_api_com_o_conteudo_de_verdade(tmp_path):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe")
    with TestClient(app) as cliente:
        trilha = cliente.get("/api/licoes").json()
        assert [m["titulo"] for m in trilha["modulos"]] == [
            "Fundamentos", "Xeque-mates essenciais", "Táticas", "Princípios de abertura", "Finais básicos",
            "Estratégia simples"]
        assert trilha["total"]["licoes"] == 31
        assert trilha["proxima"] == "m1-valor-das-pecas"
        assert cliente.post("/api/licoes/m1-valor-das-pecas/abrir").status_code == 200


def test_api_com_conteudo_quebrado(tmp_path):
    pasta = escrever(tmp_path / "ruim", [[{**LICAO_A, "passos": [{"tipo": "video"}]}]])
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe", pasta_licoes=pasta)
    with TestClient(app) as cliente:
        resposta = cliente.get("/api/licoes")
    assert resposta.status_code == 500 and "conteúdo" in resposta.json()["erro"]


# ---- Passo "puzzle": puzzles do banco dentro da lição (4.2) -----------------------------------------------------

LICAO_P = {
    "id": "p", "titulo": "Lição P", "resumo": "Com puzzles do banco.",
    "passos": [
        {"tipo": "texto", "texto": "Agora, puzzles."},
        {"tipo": "puzzle", "texto": "Dois mates em 1 do banco.", "tema": "mateIn1", "rating": 600, "quantidade": 2},
        {"tipo": "puzzle", "texto": "Um final do banco.", "tema": "endgame", "rating": 1400},
    ],
}


@pytest.fixture
def com_puzzles(tmp_path):
    """Um treino com a lição P, um puzzles.db pequeno e o progresso dos puzzles (para ver que não muda)."""
    from app.servidor.progresso_puzzles import ProgressoPuzzles
    from test_treino_puzzles import gravar

    pasta = escrever(tmp_path / "licoes_p", [[LICAO_P]])
    arquivo = gravar(tmp_path / "puzzles.db")
    progresso = ProgressoLicoes(tmp_path / "xadrez.db")
    dos_puzzles = ProgressoPuzzles(tmp_path / "xadrez.db")
    treino = TreinoLicoes(progresso, motor=None, pasta=pasta, arquivo_puzzles=arquivo,
                          puzzles_vistos=dos_puzzles.vistos)
    yield treino, dos_puzzles
    progresso.fechar()
    dos_puzzles.fechar()


@pytest.mark.parametrize("mudanca, trecho", [
    ({"tema": "garfinho"}, "tema de puzzle desconhecido"),
    ({"tema": "short"}, "tema de puzzle desconhecido"),       # tema descritivo não serve
    ({"rating": 3000}, '"rating"'),
    ({"rating": "600"}, '"rating"'),
    ({"quantidade": 0}, '"quantidade"'),
    ({"quantidade": 9}, '"quantidade"'),
    ({"texto": ""}, 'falta o texto "texto"'),
])
def test_passo_de_puzzle_com_problema(mudanca, trecho):
    passo = {**LICAO_P["passos"][1], **mudanca}
    problemas = problemas_de({**LICAO_P, "passos": [passo]})
    assert any(trecho in problema for problema in problemas), problemas


def test_passo_de_puzzle_normalizado_e_publico():
    licao, problemas = licoes.normalizar_licao(LICAO_P, "p")
    assert not problemas
    passo = licao["passos"][1]
    assert passo["tema"] == {"tema": "mateIn1", "nome": "Mate em 1"} and passo["quantidade"] == 2
    assert licao["passos"][2]["quantidade"] == 1
    publico = licoes.publico(passo)
    assert publico["tema"]["nome"] == "Mate em 1" and publico["quantidade"] == 2 and "rating" not in publico


def _mate(board, lance):
    board.push(lance)
    mate = board.is_checkmate()
    board.pop()
    return mate


def test_puzzles_do_banco_na_licao(com_puzzles):
    treino, dos_puzzles = com_puzzles
    s = treino.abrir("p")["estado"]["sessao"]
    estado = treino.avancar(s)["estado"]
    pz = estado["puzzle"]
    assert pz["disponivel"] and pz["total"] == 2 and pz["indice"] == 0 and not pz["feito"] and pz["lances_feitos"] == 0
    assert estado["pergunta"].startswith("Puzzle 1 de 2") and not estado["resolvido"]
    assert "solucao" not in pz
    sessao = treino.sessao(s)
    assert {p["id"] for p in sessao.puzzles} == {"DUPLO", "0000H"}  # os dois mates em 1 do banco de teste
    # A posição começa depois do lance do adversário
    antes = chess.Board(pz["fen_antes"])
    antes.push_uci(pz["lance_adversario"])
    assert antes.fen() == pz["fen"] == estado["fen"]
    with pytest.raises(ErroPartida):
        treino.avancar(s)  # ainda não resolveu
    # Lance errado conta um erro; a dica mostra a peça e depois faz o lance
    certo = sessao.puzzles[0]["solucao"][0]
    errado = next(lance for lance in sessao.board.legal_moves
                  if lance.uci() != certo and not _mate(sessao.board, lance))
    r = treino.lance(s, errado.uci())
    assert r["certo"] is False and r["estado"]["erros"] == 1 and r["estado"]["fen"] == pz["fen"]
    d = treino.dica(s)
    assert d["tipo"] == "casa" and d["casa"] == certo[:2]
    d = treino.dica(s)
    assert d["tipo"] == "resposta" and d["certo"] and d["mostrado"] and d["estado"]["dicas"] == 2
    assert d["estado"]["puzzle"]["feito"] and not d["estado"]["resolvido"]
    with pytest.raises(ErroPartida):
        treino.lance(s, "a2a3")  # o puzzle já terminou
    with pytest.raises(ErroPartida):
        treino.dica(s)
    # "Próximo puzzle" fica no mesmo passo
    estado = treino.avancar(s)["estado"]
    assert estado["passo"] == 1 and estado["puzzle"]["indice"] == 1 and estado["pergunta"].startswith("Puzzle 2 de 2")
    r = treino.lance(s, sessao.puzzles[1]["solucao"][0])
    assert r["certo"] and r["estado"]["resolvido"] and r["retorno"] == "Puzzle resolvido!"
    # Passo seguinte: um final (as soluções do banco de teste têm 2 lances do jogador)
    estado = treino.avancar(s)["estado"]
    assert estado["passo"] == 2 and estado["puzzle"]["total"] == 1
    solucao = sessao.puzzles[0]["solucao"]
    r = treino.lance(s, solucao[0])
    assert r["certo"] and r["resposta"]["uci"] == solucao[1] and not r["estado"]["resolvido"]
    assert r["estado"]["puzzle"]["lances_feitos"] == 2
    for uci in solucao[2::2]:
        r = treino.lance(s, uci)
    assert r["estado"]["resolvido"]
    fim = treino.avancar(s)["fim"]
    assert fim["erros"] == 1 and fim["dicas"] == 2 and fim["estrelas"] == 2
    # Não mexe no rating nem no progresso dos puzzles
    assert dos_puzzles.vistos() == set() and dos_puzzles.rating().valor == 800


def test_qualquer_mate_vale_no_puzzle_da_licao(com_puzzles):
    treino, _ = com_puzzles
    s = treino.abrir("p")["estado"]["sessao"]
    treino.avancar(s)
    sessao = treino.sessao(s)
    if sessao.puzzles[0]["id"] != "DUPLO":
        treino.lance(s, sessao.puzzles[0]["solucao"][0])
        treino.avancar(s)
    assert sessao.puzzles[sessao.puzzle_indice]["solucao"] == ["a1a8"]
    assert treino.lance(s, "b1b8")["certo"]  # o outro mate


def test_puzzles_da_licao_nao_repetem_os_ja_vistos(com_puzzles):
    treino, _ = com_puzzles
    treino.puzzles_vistos = lambda: {"DUPLO"}
    s = treino.abrir("p")["estado"]["sessao"]
    estado = treino.avancar(s)["estado"]
    # Só sobra um mate em 1 novo: o passo fica com um puzzle em vez de dois
    assert estado["puzzle"]["total"] == 1 and estado["puzzle"]["id"] == "0000H"
    # Abrir de novo, na mesma abertura do app, também não repete: sem puzzle novo, o passo é pulado
    s = treino.abrir("p", recomecar=True)["estado"]["sessao"]
    estado = treino.avancar(s)["estado"]
    assert estado["puzzle"] == {"disponivel": False, "total": 0, "banco": True} and estado["resolvido"]


def test_sem_o_banco_de_puzzles_o_passo_vira_aviso(tmp_path):
    pasta = escrever(tmp_path / "licoes_p", [[LICAO_P]])
    progresso = ProgressoLicoes(tmp_path / "xadrez.db")
    for arquivo in (None, tmp_path / "nao_existe.db"):
        treino = TreinoLicoes(progresso, motor=None, pasta=pasta, arquivo_puzzles=arquivo)
        s = treino.abrir("p", recomecar=True)["estado"]["sessao"]
        estado = treino.avancar(s)["estado"]
        assert estado["resolvido"] and estado["puzzle"] == {"disponivel": False, "total": 0, "banco": False}
        with pytest.raises(ErroPartida):
            treino.lance(s, "e2e4")
        with pytest.raises(ErroPartida):
            treino.dica(s)
        treino.avancar(s)
        fim = treino.avancar(s)["fim"]
        assert fim["estrelas"] == 3
    progresso.fechar()


def test_api_do_passo_de_puzzle(tmp_path):
    from test_treino_puzzles import gravar

    pasta = escrever(tmp_path / "licoes_p", [[LICAO_P]])
    dados = tmp_path / "dados"
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", pasta_licoes=pasta)
    with TestClient(app) as cliente:
        aberta = cliente.post("/api/licoes/p/abrir", json={}).json()
        s = aberta["estado"]["sessao"]
        assert aberta["licao"]["passos"][1]["tema"]["nome"] == "Mate em 1"
        # Sem o banco: aviso, e a lição segue
        estado = cliente.post(f"/api/licoes/sessoes/{s}/avancar").json()["estado"]
        assert estado["resolvido"] and not estado["puzzle"]["disponivel"]
        # Com o banco (baixado depois): os puzzles aparecem
        gravar(dados / "puzzles.db")
        s = cliente.post("/api/licoes/p/abrir", json={"recomecar": True}).json()["estado"]["sessao"]
        estado = cliente.post(f"/api/licoes/sessoes/{s}/avancar").json()["estado"]
        assert estado["puzzle"]["disponivel"] and estado["puzzle"]["total"] == 2
        assert cliente.post(f"/api/licoes/sessoes/{s}/dica").json()["tipo"] == "casa"
        assert cliente.post(f"/api/licoes/sessoes/{s}/dica").json()["certo"]
        assert cliente.post(f"/api/licoes/sessoes/{s}/avancar").json()["estado"]["puzzle"]["indice"] == 1
        assert cliente.get("/api/puzzles/painel").json()["rating"]["valor"] == 800
