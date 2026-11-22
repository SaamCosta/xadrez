"""Chat com o professor (subfase 5.2): lances citados, contexto do Stockfish, conferidor, fallback,
histórico gravado e relido, treinos sem exercício em andamento e a chave que nunca aparece.

Nada vai para a internet (httpx.MockTransport). O Stockfish é um motor falso, a não ser no teste que
usa o de verdade com pouca profundidade.
"""

import json
import logging

import chess
import chess.engine
import httpx
import pytest
from fastapi.testclient import TestClient

from app.servidor import analise as an
from app.servidor import chat_professor as cp
from app.servidor.chat_professor import Calculadora, ChatProfessor, montar_contexto
from app.servidor.main import criar_app
from app.servidor.partidas import ErroPartida, Partidas
from test_ia import CHAVE_GROQ, CHAVES, Provedores, cliente, config_ia, partida_analisada


class MotorChat:
    """Motor falso: `roteiro` = {FEN sem os contadores: [(cp das brancas, "linha em SAN"), …]}. Posição fora do
    roteiro: avaliação 0 e o primeiro lance legal (em ordem de SAN). Conta as buscas."""

    disponivel = True

    def __init__(self, roteiro: dict | None = None):
        self.roteiro = roteiro or {}
        self.buscas = 0

    def analisar(self, board, limite, multipv=1, opcoes=None, jogo=None, prioridade=None):
        self.buscas += 1
        chave = " ".join(board.fen().split()[:4])
        linhas = self.roteiro.get(chave)
        if linhas is None:
            primeiro = sorted(board.legal_moves, key=board.san)[0]
            linhas = [(0, board.san(primeiro))]
        resultado = []
        for cp_brancas, sans in linhas[:multipv]:
            copia = board.copy(stack=False)
            pv = []
            for san in sans.split():
                pv.append(copia.parse_san(san))
                copia.push(pv[-1])
            resultado.append({"score": chess.engine.PovScore(chess.engine.Cp(cp_brancas), chess.WHITE), "pv": pv})
        return resultado


def chave_fen(sans: str, fen: str = chess.STARTING_FEN) -> str:
    board = chess.Board(fen)
    for san in sans.split():
        board.push_san(san)
    return " ".join(board.fen().split()[:4])


# A partida de test_ia: 1.e4 e5 2.Cf3 Dh4?? 3.Cxh4 (o aluno de brancas). Posição depois de 2...Dh4:
DEPOIS_DH4 = chave_fen("e4 e5 Nf3 Qh4")
ROTEIRO = {
    DEPOIS_DH4: [(900, "Nxh4 Nf6 d3"), (80, "Nc3 Nc6"), (60, "d3 Nf6")],
    chave_fen("e4 e5 Nf3 Qh4 Nc3"): [(80, "Qxe4+ Nxe4")],
    chave_fen("e4 e5 Nf3 Qh4 Nxh4"): [(900, "Nf6 Nc3")],
    chave_fen("e4 e5 Nf3"): [(30, "Nc6 Bb5"), (40, "d6 d4")],
    chave_fen("e4 e5 Nf3 Qh4 Bc4"): [(-300, "Qxe4+ Be2")],
}


def resposta_ok(texto):
    return lambda pedido: texto


@pytest.fixture
def partidas():
    p = Partidas()
    yield p
    p.fechar()


def professor(partidas, provedores, config=None, motor=None, treinos=None) -> ChatProfessor:
    return ChatProfessor(partidas, cliente(provedores, config), motor or MotorChat(ROTEIRO), treinos=treinos)


def pedido_do_usuario(pedido: httpx.Request) -> str:
    """O texto da última mensagem mandada à IA (os DADOS e a pergunta)."""
    return json.loads(pedido.content)["messages"][-1]["content"]


# ---- Lances citados na pergunta (sem motor) ---------------------------------------------------

def tabuleiro(sans: str) -> chess.Board:
    board = chess.Board()
    for san in sans.split():
        board.push_san(san)
    return board


def test_lances_citados_em_portugues_e_ingles():
    assert cp.citados_na("Por que não posso jogar Cxe5? E se e5 ou d4? O bispo de c4 está bem?") == ["Cxe5", "e5", "d4"]
    assert cp.citados_na("Qual é o plano aqui?") == []
    board = tabuleiro("e4 e5 Nf3 Nc6")
    sans = lambda texto: [board.san(m) for m in cp.interpretar(board, texto)]  # noqa: E731
    assert sans("Cxe5") == sans("Nxe5") == sans("cxe5") == ["Nxe5"]
    assert sans("Bc4") == ["Bc4"] and sans("Re2") == ["Ke2"]  # R = rei (português)
    assert sans("d4") == ["d4"] and sans("Dh5") == []
    assert cp.descrever(board, board.parse_san("Nxe5")) == "o cavalo de f3 vai para e5 e captura o peão"


@pytest.mark.parametrize("fen, lance, trecho", [
    (tabuleiro("e4 e5 Nf3 Nc6").fen(), "e5", "o peão não anda para uma casa ocupada"),
    (tabuleiro("e4 e5 Nf3 Nc6").fen(), "Dh5", "nenhuma peça desse tipo (dama) das brancas chega a h5"),
    (tabuleiro("e4 e5 Nf3 Nc6").fen(), "exd5", "não há nenhuma peça para capturar em d5"),
    (tabuleiro("e4 e5 Nf3 Nc6").fen(), "Cf6", "seria das pretas, mas agora é a vez das brancas"),
    (tabuleiro("e4 e5 Nf3 Nc6").fen(), "O-O", "há peças entre o rei e a torre"),
    ("4k3/4r3/8/8/8/8/4B3/4K3 w - - 0 1", "Bd3", "o bispo de e2 está cravado"),
    ("4k3/8/8/8/8/8/4r3/R3K3 w Q - 0 1", "O-O-O", "o roque não vale com o rei em xeque"),
    ("4k3/8/8/8/8/8/4r3/R3K3 w Q - 0 1", "Rd2", "o rei não pode ir para d2: a casa está atacada"),
    ("4k3/8/8/8/8/8/4r3/R3K3 w Q - 0 1", "Ta8", "não tira o rei do xeque"),
    ("4k3/8/8/8/8/8/8/R3K2R w - - 0 1", "O-O", "o rei ou a torre das brancas já se moveram"),
])
def test_por_que_o_lance_nao_vale(fen, lance, trecho):
    board = chess.Board(fen)
    assert cp.interpretar(board, lance) == []
    assert trecho in cp.por_que_ilegal(board, lance)


def test_parece_chave():
    assert cp.parece_chave(f"minha chave é {CHAVE_GROQ}")
    assert cp.parece_chave("sk-or-v1-abcdef123456") and cp.parece_chave("nvapi-AAAA1111bbbb")
    assert cp.parece_chave("olha isso: Abc123Abc123Abc123Abc123Abc123Abc123")
    assert cp.parece_chave("SEGREDO", ["SEGREDO"])
    assert not cp.parece_chave("Por que não posso jogar Cxe5? E o roque O-O-O?")
    assert not cp.parece_chave("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1")


# ---- Os DADOS da pergunta ------------------------------------------------------------------------

def test_contexto_tem_os_melhores_lances_e_confere_o_lance_citado():
    motor = MotorChat(ROTEIRO)
    calc = Calculadora(motor)
    board = tabuleiro("e4 e5 Nf3 Qh4")
    ctx = montar_contexto(calc, board, "Por que não Bc4? E Dxh4?", cor_aluno=chess.WHITE, descricao=["- Teste."])
    texto = "\n".join(ctx.dados)
    assert "Agora é a vez das brancas (o aluno)." in texto
    assert "Avaliação da posição, segundo o computador: posição ganha para as brancas." in texto
    assert "1. Cxh4 (o cavalo de f3 vai para h4 e captura a dama): posição ganha para as brancas." in texto
    assert "Linha: 3. Cxh4 Cf6 4. d3." in texto
    # o lance legal citado: classificação, a resposta do adversário e o material no fim da linha
    assert "Bc4 (o bispo de f1 vai para c4): é permitido pelas regras." in texto
    assert "uma capivarada (??)" in texto and "A melhor resposta do adversário é Dxe4+" in texto
    assert "as brancas ficam com" in texto and "a menos do que agora" in texto
    # o ilegal: o motivo calculado pelas regras
    assert "Dxh4: NÃO é permitido nesta posição: nenhuma peça desse tipo (dama) das brancas chega a h4" in texto
    assert {"Nxh4", "Nf6", "d3", "Nc3", "Bc4", "Qxe4+", "Be2"} <= set(ctx.permitidos)
    assert [c["texto"] for c in ctx.citados] == ["Bc4", "Dxh4"]
    assert ctx.citados[0]["classe"] == "capivarada" and ctx.citados[1]["legal"] is False
    # a mesma posição de novo não refaz a busca (cache)
    buscas = motor.buscas
    montar_contexto(calc, board, "E agora?", cor_aluno=chess.WHITE, descricao=[])
    assert motor.buscas == buscas


def test_contexto_sem_a_resposta_nao_leva_os_melhores_lances():
    calc = Calculadora(MotorChat(ROTEIRO))
    board = tabuleiro("e4 e5 Nf3 Qh4")
    ctx = montar_contexto(calc, board, "Qual é o melhor lance?", cor_aluno=chess.WHITE, descricao=[], esconder=True)
    texto = "\n".join(ctx.dados)
    assert "posição ganha para as brancas" in texto  # a avaliação em palavras continua
    assert "melhores lances" not in texto and "Cxh4" not in texto and "Nxh4" not in ctx.permitidos
    # citar o lance é como tentá-lo: aí ele é conferido
    ctx = montar_contexto(calc, board, "E Cxh4?", cor_aluno=chess.WHITE, descricao=[], esconder=True)
    assert "É o melhor lance desta posição" in "\n".join(ctx.dados)


def test_contexto_de_posicao_terminada():
    board = tabuleiro("f3 e5 g4 Qh4")
    motor = MotorChat()
    ctx = montar_contexto(Calculadora(motor), board, "E Cf3?", cor_aluno=chess.WHITE, descricao=[])
    texto = "\n".join(ctx.dados)
    assert "A partida terminou nesta posição: xeque-mate: as pretas venceram." in texto
    assert "a partida já terminou" in texto and motor.buscas == 0


# ---- Revisão: perguntar, gravar e reler -----------------------------------------------------------

def test_pergunta_na_revisao_e_historico(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq=resposta_ok("Bc4 entrega a dama de graça? Não: depois de Bc4 vem Dxe4+. "
                                             "O melhor é Cxh4, capturando a dama."))
    chat = professor(partidas, provedores)
    r = chat.perguntar_partida(pid, 4, "Por que não Bc4?")
    assert r["ok"] is True
    conversa = r["conversa"]
    assert conversa["pergunta"] == "Por que não Bc4?" and conversa["nome"] == "Groq" and conversa["avisos"] == []
    assert conversa["ply"] == 4 and conversa["tentativa"] is False
    assert conversa["citados"][0]["texto"] == "Bc4" and conversa["citados"][0]["classe"] == "capivarada"
    enviado = pedido_do_usuario(provedores.pedidos[0][1])
    assert "PERGUNTA DO ALUNO: Por que não Bc4?" in enviado
    assert "Posição mostrada: depois do lance Dh4 (do computador)" in enviado
    assert "A análise da partida sobre esse último lance:" in enviado and "capivarada" in enviado
    assert "Bc4 (o bispo de f1 vai para c4): é permitido pelas regras." in enviado
    # a segunda pergunta leva a conversa anterior da mesma posição
    provedores.respostas["groq"] = resposta_ok("Porque Cxh4 ganha a dama.")
    chat.perguntar_partida(pid, 4, "E por que Cxh4 é tão bom?")
    mensagens = json.loads(provedores.pedidos[1][1].content)["messages"]
    assert mensagens[1] == {"role": "user", "content": "PERGUNTA DO ALUNO: Por que não Bc4?"}
    assert mensagens[2]["role"] == "assistant" and "Dxe4+" in mensagens[2]["content"]
    assert "Bc4 (o bispo de f1" in mensagens[-1]["content"]  # o lance citado antes continua nos DADOS
    # relido do banco, na ordem
    historico = chat.historico(pid)
    assert [m["pergunta"] for m in historico["mensagens"]] == ["Por que não Bc4?", "E por que Cxh4 é tão bom?"]
    assert historico["ia"] == {"ligada": True, "com_chave": 3}


def test_lance_inventado_sai_com_aviso_e_resposta_ruim_vai_ao_proximo(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq=resposta_ok("Cxh4 ganha a dama. Depois, Bd3 prende o cavalo. Pense nas peças soltas."))
    r = professor(partidas, provedores).perguntar_partida(pid, 4, "O que fazer aqui?")
    assert r["ok"] and "Bd3" not in r["conversa"]["resposta"] and "Cxh4 ganha a dama." in r["conversa"]["resposta"]
    assert "Bd3" in r["conversa"]["avisos"][0]
    # cheia de lances inventados: o Groq é descartado e o OpenRouter responde
    provedores = Provedores(groq=resposta_ok("Jogue Bd3. Depois Ba6 e Bb7."), openrouter=resposta_ok("Capture com Cxh4."))
    r = professor(partidas, provedores).perguntar_partida(pid, 4, "O que fazer aqui?")
    assert r["conversa"]["nome"] == "OpenRouter" and provedores.quem() == ["groq", "openrouter"]


def test_fallback_ate_a_mensagem_amigavel_e_nada_gravado(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq=httpx.Response(429), openrouter=httpx.ConnectError("sem rede"),
                            nvidia=httpx.Response(500))
    r = professor(partidas, provedores).perguntar_partida(pid, 4, "Por que não Bc4?")
    assert r["ok"] is False and r["erro"].startswith("A IA não respondeu agora.")
    assert "limite de uso" in r["erro"] and "Confira a internet" in r["erro"]
    assert [t["motivo"] for t in r["tentativas"]] == ["limite", "rede", "servidor"] and r["configurar"] is False
    assert partidas.consultar("SELECT COUNT(*) AS n FROM chat_professor")[0]["n"] == 0


def test_ia_desligada_ou_sem_chave_nao_usa_nem_o_motor(partidas):
    pid = partida_analisada(partidas)
    motor = MotorChat(ROTEIRO)
    provedores = Provedores()
    r = professor(partidas, provedores, config_ia(ligada=False), motor=motor).perguntar_partida(pid, 4, "E agora?")
    assert r == {"ok": False, "erro": "A IA está desligada. Você pode ligá-la em Configurações.", "configurar": True}
    r = professor(partidas, provedores, config_ia(chaves=False), motor=motor).perguntar_partida(pid, 4, "E agora?")
    assert r["configurar"] is True and "Nenhum provedor de IA tem chave" in r["erro"]
    assert provedores.pedidos == [] and motor.buscas == 0


def test_tentar_de_novo_esconde_a_resposta(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq=resposta_ok("Olhe bem para a dama do computador: ela está perto do seu cavalo."))
    r = professor(partidas, provedores).perguntar_partida(pid, 4, "Qual é o melhor lance?", tentativa=True)
    assert r["ok"] and r["conversa"]["tentativa"] is True
    enviado = pedido_do_usuario(provedores.pedidos[0][1])
    assert "Não diga qual é o melhor lance" in enviado and "Os melhores lances" not in enviado
    assert "Esta é a posição de antes do lance Cxh4 que o aluno jogou" in enviado
    # o histórico do "Tentar de novo" é separado do da revisão normal na mesma posição
    provedores.respostas["groq"] = resposta_ok("Cxh4 captura a dama.")
    professor(partidas, provedores).perguntar_partida(pid, 4, "E agora?")
    terceira = Provedores(groq=resposta_ok("Pense nas peças atacadas."))
    professor(partidas, terceira).perguntar_partida(pid, 4, "Mais uma dica?", tentativa=True)
    mensagens = json.loads(terceira.pedidos[0][1].content)["messages"]
    assert [m["content"] for m in mensagens if m["role"] == "assistant"] == [
        "Olhe bem para a dama do computador: ela está perto do seu cavalo."]


def test_lance_citado_que_ja_foi_jogado_ou_no_lugar_dele(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq=resposta_ok("Boa pergunta."))
    chat = professor(partidas, provedores)
    chat.perguntar_partida(pid, 5, "Por que Cxh4 foi bom? E d4?")
    enviado = pedido_do_usuario(provedores.pedidos[0][1])
    assert "Cxh4: é o último lance jogado" in enviado
    assert "d4 não pode ser jogado agora, mas podia ser jogado no lugar do último lance (Cxh4)" in enviado


def test_perguntas_recusadas(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq=resposta_ok("ok"))
    chat = professor(partidas, provedores)
    with pytest.raises(ErroPartida, match="chave de API") as erro:
        chat.perguntar_partida(pid, 4, f"Minha chave é {CHAVE_GROQ}, funciona?")
    assert CHAVE_GROQ not in erro.value.mensagem
    with pytest.raises(ErroPartida, match="Escreva uma pergunta"):
        chat.perguntar_partida(pid, 4, "   ")
    with pytest.raises(ErroPartida, match="perguntas curtas"):
        chat.perguntar_partida(pid, 4, "por quê? " * 60)
    with pytest.raises(ErroPartida, match="não existe"):
        chat.perguntar_partida(pid, 99, "E aqui?")
    with pytest.raises(ErroPartida, match="Partida não encontrada"):
        chat.perguntar_partida(999, 0, "E aqui?")
    andamento = partidas.executar("INSERT INTO partidas (iniciada_em, modo, cor_jogador, fen_inicial, pgn)"
                                  " VALUES ('2026-11-21', 'treino', 'brancas', ?, '')", (chess.STARTING_FEN,)).lastrowid
    with pytest.raises(ErroPartida, match="partidas terminadas"):
        chat.perguntar_partida(andamento, 0, "E aqui?")
    assert provedores.pedidos == []
    assert partidas.consultar("SELECT COUNT(*) AS n FROM chat_professor")[0]["n"] == 0


def test_analisar_de_novo_nao_apaga_o_chat(partidas):
    pid = partida_analisada(partidas)
    professor(partidas, Provedores(groq=resposta_ok("Cxh4 ganha a dama."))).perguntar_partida(pid, 4, "E agora?")
    partida_analisada(partidas, pid=pid)  # grava a análise de novo (DELETE + INSERT em analises_lances)
    assert [m["resposta"] for m in professor(partidas, Provedores()).historico(pid)["mensagens"]] == ["Cxh4 ganha a dama."]


def test_chat_sem_analise_usa_so_o_stockfish(partidas):
    board = tabuleiro("e4 e5 Nf3 Qh4")
    import chess.pgn
    pid = partidas.executar(
        "INSERT INTO partidas (iniciada_em, terminada_em, modo, nivel, cor_jogador, resultado, fen_inicial, pgn, lances)"
        " VALUES ('2026-11-21', '2026-11-21', 'livre', 3, 'brancas', '0-1', ?, ?, 4)",
        (chess.STARTING_FEN, str(chess.pgn.Game.from_board(board)))).lastrowid
    provedores = Provedores(groq=resposta_ok("Cxh4!"))
    r = professor(partidas, provedores).perguntar_partida(pid, 4, "E agora?")
    enviado = pedido_do_usuario(provedores.pedidos[0][1])
    assert r["ok"] and "análise da partida" not in enviado and "1. Cxh4" in enviado


def test_sem_stockfish_mensagem_amigavel(partidas):
    pid = partida_analisada(partidas)

    class SemMotor(MotorChat):
        def analisar(self, *args, **kwargs):
            raise cp.MotorIndisponivel("O Stockfish não foi encontrado.")
    provedores = Provedores(groq=resposta_ok("ok"))
    r = professor(partidas, provedores, motor=SemMotor()).perguntar_partida(pid, 4, "E agora?")
    assert r["ok"] is False and "Stockfish" in r["erro"] and provedores.pedidos == []


# ---- Treinos (nada gravado; só sem exercício em andamento) ------------------------------------------

class TentativaFalsa:
    def __init__(self, terminou):
        self.terminou = terminou
        self.puzzle = {"cor": "brancas", "temas": ["fork", "short"]}


class PuzzlesFalsos:
    def __init__(self):
        self.tentativas = {1: TentativaFalsa(False), 2: TentativaFalsa(True)}

    def tentativa(self, n):
        if n not in self.tentativas:
            raise ErroPartida("Este puzzle não está mais aberto. Abra outro.", 404)
        return self.tentativas[n]


def test_treino_so_depois_do_exercicio_e_sem_gravar(partidas):
    provedores = Provedores(groq=resposta_ok("Cxh4 ganha a dama."))
    chat = professor(partidas, provedores, treinos={"puzzle": PuzzlesFalsos()})
    fen = tabuleiro("e4 e5 Nf3 Qh4").fen()
    with pytest.raises(ErroPartida, match="Termine o exercício primeiro") as erro:
        chat.perguntar_treino("puzzle", fen, "Qual é a resposta?", sessao=1)
    assert erro.value.status == 409 and provedores.pedidos == []
    r = chat.perguntar_treino("puzzle", fen, "Por que Cxh4?", sessao=2,
                              historico=[{"pergunta": "E antes?", "resposta": "Antes era igual."}])
    assert r["ok"] and r["conversa"]["resposta"] == "Cxh4 ganha a dama."
    mensagens = json.loads(provedores.pedidos[0][1].content)["messages"]
    assert mensagens[2] == {"role": "assistant", "content": "Antes era igual."}
    assert "Temas do puzzle: Garfo" in mensagens[-1]["content"]
    assert partidas.consultar("SELECT COUNT(*) AS n FROM chat_professor")[0]["n"] == 0
    with pytest.raises(ErroPartida, match="Posição inválida"):
        chat.perguntar_treino("puzzle", "isto não é uma FEN", "E aqui?", sessao=2)
    with pytest.raises(ErroPartida, match="não está mais aberto"):
        chat.perguntar_treino("puzzle", fen, "E aqui?", sessao=7)
    with pytest.raises(ErroPartida, match="Treino desconhecido"):
        chat.perguntar_treino("xyz", fen, "E aqui?")


# ---- API inteira: a chave nunca aparece ------------------------------------------------------------

def test_api_do_chat_sem_vazar_a_chave(tmp_path):
    dados = tmp_path / "dados"
    def openrouter(pedido):
        if "Italiana" in pedido_do_usuario(pedido):
            return "Cc6 desenvolve o cavalo e defende o peão de e5."
        return "Cxh4 captura a dama de graça."
    provedores = Provedores(groq=httpx.Response(401), openrouter=openrouter)
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", transporte_ia=provedores.transporte)
    app.state.chat.calc.motor = MotorChat(ROTEIRO)
    raiz = logging.getLogger()
    nivel = raiz.level
    respostas = []
    try:
        with TestClient(app) as c:
            raiz.setLevel(logging.DEBUG)

            def guardar(r):
                respostas.append(r.text)
                return r
            pid = partida_analisada(app.state.partidas)
            # IA desligada: mensagem amigável
            r = guardar(c.post(f"/api/partidas/{pid}/chat", json={"ply": 4, "pergunta": "E agora?"})).json()
            assert r["ok"] is False and r["configurar"] is True
            guardar(c.post("/api/config/ia", json={"ligada": True, "provedores": {
                "groq": {"chave": CHAVE_GROQ}, "openrouter": {"chave": CHAVES[1]}}}))
            r = guardar(c.post(f"/api/partidas/{pid}/chat", json={"ply": 4, "pergunta": "Por que não Bc4?"})).json()
            assert r["ok"] is True and r["conversa"]["nome"] == "OpenRouter"
            # a chave colada na pergunta é recusada (e não é repetida)
            ruim = guardar(c.post(f"/api/partidas/{pid}/chat", json={"ply": 4, "pergunta": f"chave {CHAVE_GROQ}"}))
            assert ruim.status_code == 400 and "Configurações" in ruim.json()["erro"]
            guardar(c.post(f"/api/partidas/{pid}/chat", json={"ply": 4, "pergunta": ["SEGREDO-lista"]}))
            historico = guardar(c.get(f"/api/partidas/{pid}/chat")).json()
            assert [m["pergunta"] for m in historico["mensagens"]] == ["Por que não Bc4?"]
            assert guardar(c.get("/api/partidas/999/chat")).status_code == 404
            # treino com uma tentativa de puzzle que não existe
            r = guardar(c.post("/api/professor/perguntar", json={
                "tipo": "puzzle", "sessao": 5, "fen": chess.STARTING_FEN, "pergunta": "E aqui?"}))
            assert r.status_code == 404
            # abertura no Aprender (sem sessão): vale
            r = guardar(c.post("/api/professor/perguntar", json={
                "tipo": "abertura", "abertura": "italiana", "fen": tabuleiro("e4 e5 Nf3").fen(),
                "pergunta": "Por que Cc6?"})).json()
            assert r["ok"] is True
            assert "Abertura Italiana" in pedido_do_usuario(provedores.pedidos[-1][1])
    finally:
        raiz.setLevel(nivel)
    for h in raiz.handlers:
        h.flush()
    log = (dados / "logs" / "app.log").read_text(encoding="utf-8")
    assert "Chat: pergunta na partida" in log and "Por que não Bc4" not in log
    banco = app.state.partidas.consultar("SELECT * FROM chat_professor")
    textos = [log, *respostas, json.dumps([dict(l) for l in banco], ensure_ascii=False)]
    for texto in textos:
        assert not any(chave in texto for chave in CHAVES)
        assert "SEGREDO" not in texto and "Bearer" not in texto


# ---- Com o Stockfish de verdade (pouca profundidade) ------------------------------------------------

def test_lance_citado_com_o_stockfish(motor):
    # 1.e4 e5 2.Cf3 Cc6 3.Bc4 Cd4: a isca. Cxe5?? perde para Dg5.
    board = tabuleiro("e4 e5 Nf3 Nc6 Bc4 Nd4")
    calc = Calculadora(motor, chess.engine.Limit(depth=10, time=2))
    ctx = montar_contexto(calc, board, "Por que não posso jogar Cxe5? E Dxf7?", cor_aluno=chess.WHITE,
                          descricao=[])
    texto = "\n".join(ctx.dados)
    assert "Cxe5 (o cavalo de f3 vai para e5 e captura o peão): é permitido pelas regras." in texto
    cxe5 = ctx.citados[0]
    assert cxe5["legal"] and cxe5["classe"] in ("erro", "capivarada")
    assert "A melhor resposta do adversário é Dg5" in texto
    assert ctx.citados[1] == {"texto": "Dxf7", "legal": False,
                              "motivo": "nenhuma peça desse tipo (dama) das brancas chega a f7 nesta posição"}
    assert "Qg5" in ctx.permitidos and len([l for l in ctx.dados if l.startswith("  1. ")]) == 1
