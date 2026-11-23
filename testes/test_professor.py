"""Subfase 8.1: Tabuleiro de análise (montar posição e FEN, avaliar quando pedir, o chat sobre a posição), Minhas
posições, PGN (ler, exportar e importar de volta, sem duplicar) e as partidas de outras pessoas (fora do progresso
do jogador; os nomes nunca vão para a IA).

Nada vai para a internet: a IA é um transporte falso e o Stockfish, o motor falso do test_chat.
"""

import io
import json

import chess
import chess.pgn
import pytest
from fastapi.testclient import TestClient

from app.servidor import arquivos_pgn
from app.servidor.main import criar_app
from app.servidor.partidas import Partidas
from app.servidor.tabuleiro_analise import conferir_fen
from test_chat import MotorChat, pedido_do_usuario
from test_ia import CHAVES, Provedores

OPERA = """[Event "Paris"]
[Site "Paris FRA"]
[Date "1858.??.??"]
[White "Paul Morphy"]
[Black "Duke Karl / Count Isouard"]
[Result "1-0"]
[WhiteElo "2690"]

1. e4 e5 2. Nf3 d6 3. d4 Bg4 {Isto é um comentário} 4. dxe5 Bxf3 5. Qxf3 dxe5 6. Bc4 Nf6 7. Qb3 Qe7
(7... Qd7 8. Qxb7) 8. Nc3 c6 9. Bg5 b5 10. Nxb5 cxb5 11. Bxb5+ Nbd7 12. O-O-O Rd8 13. Rxd7 Rxd7
14. Rd1 Qe6 15. Bxd7+ Nxd7 16. Qb8+ Nxb8 17. Rd8# 1-0
"""

ALUNO = """[Event "Aula"]
[Date "2026.11.20"]
[White "Ana Souza"]
[Black "Prof. Silva"]
[Result "0-1"]
[TimeControl "600+5"]

1. f3 e5 2. g4 Qh4# 0-1
"""

SEM_RESULTADO = """[White "Ana Souza"]
[Black "Bruno"]
[Result "*"]

1. e4 e5 2. Nf3 *
"""

ILEGAL = """[White "X"]
[Black "Y"]
[Result "1-0"]

1. e4 e5 2. Ke3 Nc6 1-0
"""

DE_POSICAO = """[White "Branco"]
[Black "Preto"]
[Result "1-0"]
[SetUp "1"]
[FEN "6k1/5ppp/8/8/8/8/5PPP/R5K1 b - - 0 30"]

30... g6 31. Ra8+ Kg7 1-0
"""


@pytest.fixture
def app_e_cliente(tmp_path):
    provedores = Provedores(groq=lambda pedido: "As brancas estão bem desenvolvidas e podem pensar no roque.")
    abertas = []
    cheia = {"valor": False}

    def tela_cheia(ligar):
        cheia["valor"] = ligar
        return ligar

    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe",
                    transporte_ia=provedores.transporte, pasta_pgn=tmp_path / "saida",
                    abrir_pasta=abertas.append, tela_cheia=tela_cheia)
    app.state.chat.calc.motor = MotorChat()
    with TestClient(app) as c:
        yield app, c, {"provedores": provedores, "abertas": abertas, "cheia": cheia, "saida": tmp_path / "saida"}


# ---- Montar a posição: a posição tem de ser legal -----------------------------------------------------

@pytest.mark.parametrize("fen, trecho", [
    ("8/8/8/8/8/8/8/8 w - - 0 1", "vazio"),
    ("4k3/8/8/8/8/8/8/8 w - - 0 1", "Falta o rei branco"),
    ("4k3/8/8/8/8/8/8/3KK3 w - - 0 1", "mais de um rei"),
    ("4k3/8/8/8/8/8/8/P3K3 w - - 0 1", "peão na primeira ou na última"),
    ("4k3/4R3/8/8/8/8/8/4K3 w - - 0 1", "não tem a vez está em xeque"),
    ("4k3/8/8/8/8/8/8/4K3 w K - 0 1", "roque marcado não é possível"),
    ("4k3/pppppppp/p7/8/8/8/8/4K3 w - - 0 1", "mais de 8 peões"),
    ("isto não é um FEN", "formato certo"),
    ("", "cole um FEN"),
])
def test_posicao_ilegal_diz_o_problema(fen, trecho):
    r = conferir_fen(fen)
    assert r["ok"] is False
    assert any(trecho.lower() in p.lower() for p in r["problemas"]), r["problemas"]


def test_posicao_legal_e_o_fen_como_o_python_chess_escreve():
    r = conferir_fen("  4k3/8/8/8/8/8/8/4K2R   b K - 0 1 ")
    assert r == {"ok": True, "fen": "4k3/8/8/8/8/8/8/4K2R b K - 0 1", "problemas": [], "fim": None}
    # en passant que não vale é tirado (o python-chess só escreve o que pode ser jogado)
    assert conferir_fen("4k3/8/8/8/4P3/8/8/4K3 b - e3 0 1")["fen"] == "4k3/8/8/8/4P3/8/8/4K3 b - - 0 1"
    # posição terminada vale (para mostrar), com o aviso
    mate = conferir_fen("R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 30")
    assert mate["ok"] is True and "Xeque-mate" in mate["fim"]
    assert "Empate" in conferir_fen("k7/8/1Q6/8/8/8/8/7K b - - 0 1")["fim"]


def test_api_conferir_e_avaliar(app_e_cliente):
    app, c, _ = app_e_cliente
    r = c.post("/api/analise/conferir", json={"fen": "4k3/4R3/8/8/8/8/8/4K3 w - - 0 1"}).json()
    assert r["ok"] is False and r["problemas"]
    # avaliar: os melhores lances do motor (falso) em SAN, do ponto de vista das brancas
    motor = MotorChat({"rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -": [(35, "e4 e5 Nf3"), (20, "d4 d5")]})
    app.state.chat.calc.motor = motor
    r = c.post("/api/analise/avaliar", json={"fen": chess.STARTING_FEN}).json()
    assert r["ok"] is True
    assert r["linhas"][0]["san"] == ["e4", "e5", "Nf3"] and r["linhas"][0]["uci"][0] == "e2e4"
    assert r["avaliacao"]["cp"] == 35 and r["avaliacao"]["texto"] == "posição equilibrada"
    # pedir de novo na mesma posição não refaz a busca (cache da Calculadora)
    c.post("/api/analise/avaliar", json={"fen": chess.STARTING_FEN})
    assert motor.buscas == 1
    # posição terminada: pelas regras, sem motor
    r = c.post("/api/analise/avaliar", json={"fen": "R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 30"}).json()
    assert r["avaliacao"]["mate"] == 0 and r["linhas"] == [] and motor.buscas == 1
    assert c.post("/api/analise/avaliar", json={"fen": "8/8/8/8/8/8/8/8 w - - 0 1"}).json()["ok"] is False


def test_avaliar_sem_stockfish_da_mensagem_amigavel(app_e_cliente):
    app, c, _ = app_e_cliente
    app.state.chat.calc.motor = None
    r = c.post("/api/analise/avaliar", json={"fen": chess.STARTING_FEN})
    assert r.status_code == 503 and "Stockfish" in r.json()["erro"]


# ---- Ler PGN --------------------------------------------------------------------------------------------

def test_ler_varias_partidas_com_variante_comentario_e_problemas():
    lido = arquivos_pgn.ler_texto(OPERA + "\n" + ALUNO + "\n" + SEM_RESULTADO + "\n" + ILEGAL + "\n" + DE_POSICAO)
    p = lido["partidas"]
    assert len(p) == 5 and lido["mais"] is False
    opera = p[0]
    assert len(opera["lances"]) == 33 and opera["lances"][-1]["san"] == "Rd8#"
    assert opera["variantes"] is True and opera["problema"] is None   # só a linha principal
    assert p[1]["problema"] is None and p[1]["lances"][-1]["san"] == "Qh4#"
    assert p[2]["problema"] == arquivos_pgn.FORA_SEM_RESULTADO
    assert p[3]["problema"] == arquivos_pgn.FORA_LANCE_ILEGAL and len(p[3]["lances"]) == 2 and p[3]["aviso"]
    assert p[4]["fen_inicial"].startswith("6k1/5ppp") and [l["san"] for l in p[4]["lances"]] == ["g6", "Ra8+", "Kg7"]
    publico = arquivos_pgn.publico(opera, 0)
    assert publico["brancas"] == "Paul Morphy" and publico["data"] == "1858.??.??" and "texto" not in publico


def test_ler_texto_sem_partida_e_grande_demais():
    with pytest.raises(arquivos_pgn.ErroPgn, match="Não achei nenhuma partida"):
        arquivos_pgn.ler_texto("   \n\n")
    with pytest.raises(arquivos_pgn.ErroPgn, match="grande demais"):
        arquivos_pgn.ler_texto("x" * (arquivos_pgn.MAXIMO_TEXTO + 1))
    assert len(arquivos_pgn.ler_texto(ALUNO * 5, maximo=3)["partidas"]) == 3
    assert arquivos_pgn.ler_texto(ALUNO * 5, maximo=3)["mais"] is True
    # Chess960 e outras variantes ficam de fora
    p = arquivos_pgn.ler_texto('[Variant "Chess960"]\n[Result "1-0"]\n\n1. e4 1-0\n')["partidas"][0]
    assert p["problema"] == arquivos_pgn.FORA_VARIANTE


def test_api_ler_pgn(app_e_cliente):
    _, c, _ = app_e_cliente
    r = c.post("/api/pgn/ler", json={"texto": "﻿" + OPERA + ALUNO}).json()
    assert [p["brancas"] for p in r["partidas"]] == ["Paul Morphy", "Ana Souza"]
    assert r["partidas"][0]["variantes"] is True
    assert c.post("/api/pgn/ler", json={"texto": "nada"}).status_code == 400


# ---- Importar para Minhas partidas, sem duplicar -------------------------------------------------------

def test_importar_de_outras_pessoas_sem_duplicar(tmp_path):
    partidas = Partidas(tmp_path / "x.db")
    try:
        from app.servidor.banco import preparar_banco
        preparar_banco(tmp_path / "x.db")
        r = arquivos_pgn.importar(partidas, OPERA + ALUNO + SEM_RESULTADO + ILEGAL + DE_POSICAO, "outros")
        assert (r["lidas"], r["novas"], r["repetidas"]) == (5, 3, 0)
        assert r["fora"] == {arquivos_pgn.FORA_SEM_RESULTADO: 1, arquivos_pgn.FORA_LANCE_ILEGAL: 1}
        de_novo = arquivos_pgn.importar(partidas, OPERA + ALUNO + DE_POSICAO, "outros")
        assert (de_novo["novas"], de_novo["repetidas"]) == (0, 3)
        linhas = partidas.consultar("SELECT * FROM partidas ORDER BY id")
        assert len(linhas) == 3
        opera = linhas[0]
        assert (opera["origem"], opera["modo"], opera["de_outros"], opera["cor_jogador"]) == ("pgn", "importada", 1, "brancas")
        assert (opera["conta"], opera["adversario"], opera["jogador_rating"]) == ("Paul Morphy", "Duke Karl / Count Isouard", 2690)
        assert opera["iniciada_em"] == "1858-01-01T12:00:00" and opera["motivo_fim"] == "xeque-mate"
        assert opera["lances"] == 33 and opera["resultado"] == "1-0"
        aluno = linhas[1]
        assert (aluno["tempo_base_s"], aluno["incremento_s"]) == (600, 5)
        assert linhas[2]["fen_inicial"].startswith("6k1/5ppp")
        # A partida carrega como uma importada terminada, com o título sem "você"
        estado = partidas.obter(opera["id"]).estado()
        assert estado["fim"]["titulo"] == "As brancas venceram" and estado["adversario"]["de_outros"] is True
        assert estado["lances"][-1]["san"] == "Rd8#"
    finally:
        partidas.fechar()


def test_importar_as_minhas_pelo_nome(app_e_cliente):
    app, c, _ = app_e_cliente
    r = c.post("/api/pgn/importar", json={"texto": OPERA + ALUNO, "dono": "meu", "nome": "  prof.  SILVA "}).json()
    assert r["novas"] == 2 and r["sem_nome"] == 1     # na Ópera o nome não aparece: fica como de outras pessoas
    lista = c.get("/api/partidas?origem=pgn").json()["partidas"]
    minha = next(p for p in lista if not p["de_outros"])
    assert minha["cor_jogador"] == "pretas" and minha["vencedor"] == "jogador"
    assert minha["adversario"]["nome"] == "Ana Souza" and minha["adversario"]["site"] == "arquivo PGN"
    assert minha["relogio"] == "10+5"
    outra = next(p for p in lista if p["de_outros"])
    assert outra["adversario"]["conta"] == "Paul Morphy"
    # Os filtros de vitória/derrota não contam as partidas de outras pessoas
    vitorias = c.get("/api/partidas?resultado=vitorias").json()["partidas"]
    assert [p["id"] for p in vitorias] == [minha["id"]]
    assert c.post("/api/pgn/importar", json={"texto": ALUNO, "dono": "meu", "nome": " "}).status_code == 400
    assert c.post("/api/pgn/importar", json={"texto": ALUNO, "dono": "x"}).status_code == 400


def test_pgn_de_ida_e_volta(app_e_cliente, tmp_path):
    """Uma partida do app exportada (arquivo .pgn) e importada de volta dá os mesmos lances e a mesma posição."""
    app, c, extra = app_e_cliente
    partidas = app.state.partidas
    p = partidas.criar(1, "brancas", "treino", fen="r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3")
    for uci in ("f1c4", "g8f6", "f3g5", "d7d5", "e4d5", "f6d5", "g5f7"):
        p.board.push_uci(uci)
    p.encerrar("1-0", "desistência")
    partidas.salvar(p)
    salvo = c.post(f"/api/partidas/{p.id}/pgn/salvar").json()
    assert salvo["nome"].startswith(f"Xadrez - partida {p.id} - contra o nível 1") and salvo["nome"].endswith(".pgn")
    arquivo = extra["saida"] / salvo["nome"]
    texto = arquivo.read_text(encoding="utf-8")
    # (a contagem dos 50 lances recomeça no "Jogar daqui": "- 0 3")
    assert '[FEN "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 0 3"]' in texto
    # salvar de novo não sobrescreve: " (2)"
    assert c.post(f"/api/partidas/{p.id}/pgn/salvar").json()["nome"].endswith(" (2).pgn")
    assert c.post("/api/pgn/abrir-pasta").json()["ok"] is True and extra["abertas"] == [extra["saida"]]
    r = c.post("/api/pgn/importar", json={"texto": texto, "dono": "meu", "nome": "Você"}).json()
    assert r["novas"] == 1 and r["sem_nome"] == 0
    volta = partidas.obter(r["ids"][0]).estado()
    original = partidas.obter(p.id).estado()
    assert [l["uci"] for l in volta["lances"]] == [l["uci"] for l in original["lances"]]
    assert volta["fen_inicial"] == original["fen_inicial"] and volta["fen"] == original["fen"]
    assert volta["cor_jogador"] == "brancas" and volta["fim"]["resultado"] == "1-0"
    # e o PGN de uma partida importada é o do arquivo, como veio (com os nomes e as tags)
    pid = c.post("/api/pgn/importar", json={"texto": OPERA}).json()["ids"][0]
    pgn = c.get(f"/api/partidas/{pid}/pgn").json()["pgn"]
    assert '[White "Paul Morphy"]' in pgn and "17. Rd8#" in pgn


def test_salvar_o_pgn_do_tabuleiro(app_e_cliente):
    _, c, extra = app_e_cliente
    r = c.post("/api/pgn/salvar", json={"texto": OPERA, "nome": 'Morphy x "Duque" / Paris?'}).json()
    assert r["nome"] == "Morphy x Duque Paris.pgn"
    texto = (extra["saida"] / r["nome"]).read_text(encoding="utf-8")
    assert "17. Rd8#" in texto
    assert c.post("/api/pgn/salvar", json={"texto": "nada de PGN"}).status_code == 400
    nome = c.post("/api/pgn/salvar", json={"texto": ALUNO}).json()["nome"]
    assert nome.startswith("Xadrez - análise ")


def test_partidas_de_outras_pessoas_ficam_fora_do_progresso(app_e_cliente):
    app, c, _ = app_e_cliente
    c.post("/api/pgn/importar", json={"texto": OPERA, "dono": "outros"})
    pid = c.get("/api/partidas?origem=pgn").json()["partidas"][0]["id"]
    # Uma análise gravada à mão, com uma capivarada das brancas
    partidas = app.state.partidas
    partidas.executar("INSERT INTO analises_partidas (partida_id, analisada_em, precisao_brancas, precisao_pretas,"
                      " contagens) VALUES (?, '2026-11-23T10:00:00', 40, 80, ?)",
                      (pid, json.dumps({"brancas": {"capivarada": 20}, "pretas": {"bom": 20}})))
    partidas.executar("INSERT INTO analises_lances (partida_id, ply, fen_antes, lance_uci, lance_san, classificacao,"
                      " motivos) VALUES (?, 0, ?, 'e2e4', 'e4', 'capivarada', ?)",
                      (pid, chess.STARTING_FEN, json.dumps({"versao": 99, "motivos": []})))
    # Uma partida minha de um PGN, com rating: também não vira um "site" no painel (não é uma escala de rating)
    c.post("/api/pgn/importar", json={"texto": ALUNO.replace("[TimeControl", '[BlackElo "1800"]\n[TimeControl'),
                                      "dono": "meu", "nome": "Prof. Silva"})
    progresso = c.get("/api/progresso").json()
    assert progresso["erros"]["analisadas"] == 0 and progresso["erros"]["total"] == 0
    assert progresso["sites"] == []
    assert all(s["importadas"]["partidas"] == 0 for s in progresso["precisao"]["semanas"])
    assert "Morphy" not in json.dumps(progresso, ensure_ascii=False)


# ---- A IA: os nomes nunca vão, e o aviso de "partida de outras pessoas" -----------------------------------

def test_os_nomes_do_pgn_nunca_vao_para_a_ia(app_e_cliente):
    from app.servidor.explicacoes_ia import NOTA_DE_OUTROS, dados_do_resumo, descricao_adversario
    from app.servidor.partidas import lados_da_partida

    app, c, extra = app_e_cliente
    c.post("/api/pgn/importar", json={"texto": OPERA, "dono": "outros"})
    c.post("/api/pgn/importar", json={"texto": ALUNO, "dono": "meu", "nome": "Prof. Silva"})
    partidas = app.state.partidas
    for linha in partidas.consultar("SELECT * FROM partidas"):
        lados = lados_da_partida(linha)
        descricao = descricao_adversario(lados)
        assert "arquivo PGN" in descricao
        for nome in ("Morphy", "Duke", "Ana", "Silva"):
            assert nome not in descricao
        board = chess.Board(linha["fen_inicial"])
        linhas_analise = []
        jogo = chess.pgn.read_game(io.StringIO(linha["pgn"]))
        for i, lance in enumerate(jogo.mainline_moves()):
            linhas_analise.append({"fen_antes": board.fen(), "lance_uci": lance.uci(), "lance_san": board.san(lance),
                                   "classificacao": "bom", "perda_win_pct": 0, "melhor_uci": None, "mate_perdido": 0,
                                   "mate_permitido": 0, "ply": i})
            board.push(lance)
        dados = dados_do_resumo(linha, linhas_analise, [[] for _ in linhas_analise], lados["cor"], {}, lados)
        texto = json.dumps(dados["mensagens"], ensure_ascii=False)
        for nome in ("Morphy", "Duke", "Isouard", "Ana Souza", "Silva"):
            assert nome not in texto
        assert ("NÃO é do aluno" in texto) == bool(linha["de_outros"]) and NOTA_DE_OUTROS.startswith("- Atenção")


def test_chat_no_tabuleiro_de_analise(app_e_cliente):
    app, c, extra = app_e_cliente
    fen = chess.Board("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3").fen()
    # IA desligada: a mensagem amigável, sem usar o motor
    r = c.post("/api/professor/perguntar", json={"tipo": "analise", "fen": fen, "pergunta": "E agora?"}).json()
    assert r["ok"] is False and r["configurar"] is True and app.state.chat.calc.motor.buscas == 0
    c.post("/api/config/ia", json={"ligada": True, "provedores": {"groq": {"chave": CHAVES[0]}}})
    r = c.post("/api/professor/perguntar", json={"tipo": "analise", "fen": fen, "pergunta": "Qual o plano?"}).json()
    assert r["ok"] is True
    pedido = pedido_do_usuario(extra["provedores"].pedidos[-1][1])
    assert "tabuleiro de análise" in pedido
    # posição ilegal é recusada
    ruim = c.post("/api/professor/perguntar", json={"tipo": "analise", "fen": "8/8/8/8/8/8/8/8 w - - 0 1",
                                                   "pergunta": "E aqui?"})
    assert ruim.status_code == 400


# ---- Minhas posições ---------------------------------------------------------------------------------------

def test_minhas_posicoes(app_e_cliente):
    _, c, _ = app_e_cliente
    fen = "r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5Q2/PPPP1PPP/RNB1K1NR w KQkq - 2 3"
    r = c.post("/api/posicoes", json={"titulo": "  Mate   pastor ", "anotacao": " Linha 1 \n\n  linha 2 ", "pasta": " Aula 1 ",
                                     "fen": fen, "orientacao": "pretas",
                                     "desenhos": [{"orig": "f3", "dest": "f7", "brush": "green"},
                                                  {"orig": "e8", "brush": "roxo"}, {"orig": "z9"},
                                                  {"orig": "a1", "dest": "a1"}, {"orig": "b1", "dest": "<script>"}]})
    p = r.json()["posicao"]
    assert (p["titulo"], p["pasta"], p["orientacao"]) == ("Mate pastor", "Aula 1", "pretas")
    assert p["anotacao"] == "Linha 1\n\nlinha 2"
    assert p["desenhos"] == [{"orig": "f3", "brush": "green", "dest": "f7"}, {"orig": "e8", "brush": "green"},
                             {"orig": "a1", "brush": "green"}]
    c.post("/api/posicoes", json={"titulo": "Oposição", "pasta": "Finais", "fen": "8/8/4k3/8/4K3/4P3/8/8 w - - 0 1"})
    c.post("/api/posicoes", json={"titulo": "Sem pasta", "fen": chess.STARTING_FEN})
    lista = c.get("/api/posicoes").json()
    assert lista["total"] == 3
    assert lista["pastas"] == [{"nome": "Aula 1", "quantas": 1}, {"nome": "Finais", "quantas": 1},
                               {"nome": "", "quantas": 1}]
    assert [x["titulo"] for x in c.get("/api/posicoes", params={"pasta": "Finais"}).json()["posicoes"]] == ["Oposição"]
    # editar só o que veio
    e = c.post(f"/api/posicoes/{p['id']}", json={"pasta": "Táticas"}).json()["posicao"]
    assert (e["titulo"], e["pasta"], e["fen"]) == ("Mate pastor", "Táticas", fen)
    # recusas
    assert c.post("/api/posicoes", json={"titulo": " ", "fen": fen}).status_code == 400
    ilegal = c.post("/api/posicoes", json={"titulo": "x", "fen": "4k3/4R3/8/8/8/8/8/4K3 w - - 0 1"})
    assert ilegal.status_code == 400 and "não vale" in ilegal.json()["erro"]
    assert c.post(f"/api/posicoes/{p['id']}", json={"fen": "lixo"}).status_code == 400
    assert c.get("/api/posicoes/999").status_code == 404
    # apagar
    assert c.post(f"/api/posicoes/{p['id']}/apagar").json()["ok"] is True
    assert c.get(f"/api/posicoes/{p['id']}").status_code == 404
    assert c.get("/api/posicoes").json()["total"] == 2
    # "Jogar daqui" a partir de uma posição salva usa o POST /api/partidas de sempre
    nova = c.post("/api/partidas", json={"nivel": 1, "cor": "brancas", "modo": "treino", "fen": "8/8/4k3/8/4K3/4P3/8/8 w - - 0 1",
                                         "lembrar": False})
    assert nova.status_code == 200 and nova.json()["fen_inicial"].startswith("8/8/4k3")


def test_tela_cheia(app_e_cliente):
    _, c, extra = app_e_cliente
    assert c.post("/api/janela/tela-cheia", json={"ligar": True}).json() == {"nativa": True, "cheia": True}
    assert extra["cheia"]["valor"] is True
    assert c.post("/api/janela/tela-cheia", json={"ligar": False}).json() == {"nativa": True, "cheia": False}


def test_tela_cheia_sem_a_janela_do_pywebview(tmp_path):
    """No navegador (ou no Edge do plano B) não há janela do pywebview: a página usa a tela cheia do navegador."""
    from app.servidor import janela
    assert janela.tela_cheia(True) is None
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao.exe")
    with TestClient(app) as c:
        assert c.post("/api/janela/tela-cheia", json={"ligar": True}).json() == {"nativa": False, "cheia": False}


def test_a_interface_tem_o_tabuleiro_de_analise_e_minhas_posicoes():
    from app.servidor.caminhos import WEB
    app_js = (WEB / "js" / "app.js").read_text(encoding="utf-8")
    assert "'/analise'" in app_js and "'/posicoes'" in app_js and "'/teste': () => import('./telas/analise.js')" in app_js
    menu = (WEB / "js" / "telas" / "menu.js").read_text(encoding="utf-8")
    assert "Tabuleiro de análise" in menu and "Minhas posições" in menu and "Tabuleiro livre" not in menu
    assert not (WEB / "js" / "telas" / "tabuleiro-teste.js").exists()


def test_impressao_digital_e_a_mesma_para_a_mesma_partida():
    a = arquivos_pgn.ler_texto(OPERA)["partidas"][0]
    b = arquivos_pgn.ler_texto(OPERA.replace("{Isto é um comentário}", "").replace("Paul Morphy", "paul  morphy"))["partidas"][0]
    assert arquivos_pgn.impressao_digital(a) == arquivos_pgn.impressao_digital(b)
    c = arquivos_pgn.ler_texto(OPERA.replace('[Date "1858.??.??"]', '[Date "1859.??.??"]'))["partidas"][0]
    assert arquivos_pgn.impressao_digital(a) != arquivos_pgn.impressao_digital(c)


def test_nome_seguro_para_o_windows():
    assert arquivos_pgn.nome_seguro('a<b>c:"d"/e\\f|g?h*i') == "a b c d e f g h i"
    assert arquivos_pgn.nome_seguro("  ...  ") == "partida"
    assert len(arquivos_pgn.nome_seguro("x" * 300)) == 100
