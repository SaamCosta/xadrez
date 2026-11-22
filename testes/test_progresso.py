"""Painel de progresso e plano de estudo (5.4): rating de partidas, erros mais comuns (análises gravadas à mão,
sem Stockfish), precisão por semana, dias de estudo, o "O que fazer hoje" e a API. Tudo sem internet."""

import json
from datetime import date, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.servidor import glicko2, motivos as mo, rating_partidas as rp
from app.servidor.main import criar_app
from app.servidor.progresso import (
    LICAO_ANTES_DAS_ABERTURAS, LICAO_DO_TIPO, TEXTOS_ERRO, agregar_erros, chave_do_motivo, escolher_atividades, frase_dos_erros,
    segunda_da_semana,
)
from test_treino_puzzles import gravar as gravar_puzzles

INICIAL = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
FEN_BRANCAS = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
FEN_PRETAS = "r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 2 3"


class Relogio:
    def __init__(self, base=datetime(2026, 11, 22, 10, 0, 0)):
        self.base = base
        self.dias = 0

    def __call__(self) -> datetime:
        return self.base + timedelta(days=self.dias)


def partida(i, nivel=3, resultado="1-0", cor="brancas", quando="2026-11-10T10:00:00", lances=40,
            motivo="xeque-mate", fen=INICIAL):
    return {"id": i, "nivel": nivel, "resultado": resultado, "cor_jogador": cor, "quando": quando,
            "lances": lances, "motivo_fim": motivo, "fen_inicial": fen}


# ---- Rating de partidas (resultados inventados e o Elo dos níveis) -----------------------------------------

def test_elo_dos_niveis_vem_da_tabela():
    assert rp.ELO_DOS_NIVEIS == {1: 400, 2: 700, 3: 1000, 4: 1200, 5: 1400, 6: 1600, 7: 1900, 8: 2300}


def test_pontos_e_partidas_que_ficam_de_fora():
    assert rp.pontos_do_jogador("1-0", "brancas") == 1
    assert rp.pontos_do_jogador("1-0", "pretas") == 0
    assert rp.pontos_do_jogador("1/2-1/2", "pretas") == 0.5
    assert rp.pontos_do_jogador("*", "brancas") is None
    assert rp.de_uma_posicao(None) is False
    assert rp.de_uma_posicao(INICIAL) is False
    assert rp.de_uma_posicao(INICIAL.replace(" 0 1", " 0 7")) is False  # só os contadores mudam
    assert rp.de_uma_posicao(FEN_PRETAS) is True
    assert rp.motivo_fora(partida(1, fen=FEN_BRANCAS)) == "posicao"
    assert rp.motivo_fora(partida(1, lances=6, motivo="desistência")) == "curta"
    assert rp.motivo_fora(partida(1, lances=7, motivo="xeque-mate")) is None  # mate pastor conta
    assert rp.motivo_fora(partida(1, lances=4, motivo="tempo")) == "curta"
    assert rp.motivo_fora(partida(1)) is None


def test_vencer_o_nivel_3_sobe_e_perder_para_o_nivel_1_desce():
    hoje = date(2026, 11, 22)
    subiu = rp.calcular([partida(i, nivel=3, resultado="1-0") for i in range(5)], hoje)
    assert subiu["jogos"] == 5 and subiu["valor"] > 1000
    desceu = rp.calcular([partida(i, nivel=1, resultado="0-1") for i in range(5)], hoje)
    assert desceu["valor"] < 400
    # Vencer um nível forte vale mais que vencer um fraco
    um_forte = rp.calcular([partida(1, nivel=6)], hoje)["valor"]
    um_fraco = rp.calcular([partida(1, nivel=1)], hoje)["valor"]
    assert um_forte > um_fraco > glicko2.RATING_INICIAL
    # Empatar com um nível de 400 a partir de 800 faz o rating cair
    assert rp.calcular([partida(1, nivel=1, resultado="1/2-1/2")], hoje)["valor"] < glicko2.RATING_INICIAL


def test_calculo_com_o_glicko2_do_app_e_o_historico():
    hoje = date(2026, 11, 22)
    partidas = [partida(1, nivel=2, resultado="1-0", quando="2026-11-10T10:00:00"),
                partida(2, nivel=3, resultado="0-1", cor="brancas", quando="2026-11-10T11:00:00"),
                partida(3, nivel=3, resultado="0-1", cor="pretas", quando="2026-11-12T11:00:00"),
                partida(4, nivel=3, resultado="1-0", fen=FEN_BRANCAS, quando="2026-11-12T12:00:00"),
                partida(5, nivel=4, resultado="0-1", lances=3, motivo="desistência", quando="2026-11-12T13:00:00"),
                partida(6, nivel=4, resultado="*", quando="2026-11-12T14:00:00")]
    r = rp.calcular(partidas, hoje)
    # Conferido passo a passo com o glicko2.py (dias parados aumentam a incerteza antes de cada partida)
    esperado = glicko2.atualizar(glicko2.Rating(), [(700, rp.RD_NIVEL, 1.0)])
    esperado = glicko2.atualizar(esperado, [(1000, rp.RD_NIVEL, 0.0)])
    esperado = glicko2.atualizar(glicko2.envelhecer(esperado, 2), [(1000, rp.RD_NIVEL, 1.0)])
    assert [h["partida"] for h in r["historico"]] == [1, 2, 3]
    assert r["historico"][-1]["valor"] == round(esperado.valor)
    assert r["valor"] == round(esperado.valor)
    assert r["rd"] == round(glicko2.envelhecer(esperado, 10).rd)  # de 12/11 até hoje
    assert r["fora"] == {"posicao": 1, "curta": 1}
    assert r["por_nivel"] == [
        {"nivel": 2, "nome": "Novato", "elo": "~700", "vitorias": 1, "empates": 0, "derrotas": 0},
        {"nivel": 3, "nome": "Aprendiz", "elo": "~1000", "vitorias": 1, "empates": 0, "derrotas": 1}]
    assert r["historico"][0]["antes"] == 800 and r["historico"][1]["antes"] == r["historico"][0]["valor"]


def test_sem_partidas_e_nivel_indicado():
    r = rp.calcular([], date(2026, 11, 22))
    assert r["jogos"] == 0 and r["valor"] is None and r["provisorio"] and r["nivel_indicado"] == 1
    assert rp.nivel_indicado(None) == 1
    assert rp.nivel_indicado(380) == 1
    assert rp.nivel_indicado(850) == 2      # empate entre 700 e 1000: o mais fraco
    assert rp.nivel_indicado(873) == 3
    assert rp.nivel_indicado(1300) == 4     # empate entre 1200 e 1400
    assert rp.nivel_indicado(3000) == 8


# ---- Erros mais comuns (sem banco) --------------------------------------------------------------------------

def erro(classificacao="erro", *motivos, partida_id=1):
    return {"partida": partida_id, "classificacao": classificacao, "motivos": list(motivos)}


PENDURADA = {"lance": "jogado", "tipo": "pendurada", "como": "foi_para"}
GARFO_PERMITIDO = {"lance": "jogado", "tipo": "garfo"}
GARFO_PERDIDO = {"lance": "melhor", "tipo": "garfo"}
RECAPTURA = {"lance": "melhor", "tipo": "pendurada", "como": "recaptura"}


def test_chaves_e_textos_dos_motivos():
    assert chave_do_motivo(PENDURADA) == "jogado:pendurada"
    assert chave_do_motivo(RECAPTURA) == "melhor:recapturar"
    assert chave_do_motivo({"lance": "melhor", "tipo": "pendurada", "como": "de_graca"}) == "melhor:pendurada"
    # Todo tipo da 2.3 tem um texto para o lado jogado
    for tipo in ("pendurada", "troca_ruim", "garfo", "cravada", "espeto", "ataque_descoberto", "xeque_descoberto",
                 "peca_presa", "mate", "promocao", "rei_exposto"):
        assert f"jogado:{tipo}" in TEXTOS_ERRO


def test_agregacao_em_40_por_cento_das_capivaradas():
    lances = ([erro("capivarada", PENDURADA, partida_id=1), erro("capivarada", PENDURADA, partida_id=2)]
              + [erro("capivarada", GARFO_PERMITIDO, partida_id=3)] + [erro("capivarada", partida_id=4)] * 2
              + [erro("erro", GARFO_PERDIDO, GARFO_PERMITIDO, partida_id=5), erro("erro", RECAPTURA, partida_id=5)])
    a = agregar_erros(lances)
    assert (a["total"], a["capivaradas"], a["erros"], a["sem_motivo"], a["partidas"]) == (7, 5, 2, 2, 5)
    assert a["suficiente"]
    assert a["frase"] == "Em 40% das suas capivaradas você deixou peça pendurada (sem defesa)."
    primeiros = {i["chave"]: (i["vezes"], i["capivaradas"], i["pct"]) for i in a["itens"]}
    assert primeiros["jogado:pendurada"] == (2, 2, 29)
    assert primeiros["jogado:garfo"] == (2, 1, 29)
    assert primeiros["melhor:garfo"] == (1, 0, 14)
    # Um lance com "permitiu" e "não viu" o garfo conta uma vez só no tipo
    assert a["por_tipo"] == {"garfo": 2, "pendurada": 3}
    assert [i["comum"] for i in a["itens"] if i["vezes"] == 1] == [False, False]


def test_amostra_pequena_nao_da_porcentagem():
    a = agregar_erros([erro("capivarada", PENDURADA), erro("erro", PENDURADA), erro("erro")])
    assert not a["suficiente"]
    assert a["itens"][0]["pct"] is None and not a["itens"][0]["comum"]
    assert a["frase"].startswith("Ainda há poucos erros para tirar conclusões (3 erros analisados)")
    assert agregar_erros([])["frase"].startswith("Nenhum erro")
    # Muitos erros, mas nenhum tipo se repetiu
    variados = [erro("erro", {"lance": "jogado", "tipo": t}) for t in ("garfo", "cravada", "espeto", "mate", "promocao")]
    assert frase_dos_erros(agregar_erros(variados)["itens"], 5, 0) == "Nenhum tipo de erro se repetiu ainda: seus erros estão variados."
    # Poucas capivaradas: a frase usa todos os erros
    lances = [erro("erro", GARFO_PERMITIDO)] * 4 + [erro("capivarada", PENDURADA)]
    assert agregar_erros(lances)["frase"] == "Em 80% dos seus erros e capivaradas você permitiu um garfo."


def test_licoes_dos_tipos_existem_na_trilha():
    from app.servidor import licoes
    trilha = licoes.carregar()
    assert set(LICAO_DO_TIPO.values()) | {LICAO_ANTES_DAS_ABERTURAS} <= set(trilha.ordem)


def test_escolher_uma_atividade_por_grupo_e_a_partida_por_ultimo():
    def a(tipo, grupo, prioridade):
        return {"tipo": tipo, "grupo": grupo, "prioridade": prioridade}
    escolhidas = escolher_atividades([a("x", "puzzles", 30), a("y", "puzzles", 90), a("z", "licoes", 60),
                                      a("w", "finais", 45)], a("partida", "partida", 0))
    assert [e["tipo"] for e in escolhidas] == ["y", "z", "partida"]
    assert [e["tipo"] for e in escolher_atividades([a("x", "puzzles", 30)], a("partida", "partida", 0))] == ["x", "partida"]


def test_semana_comeca_na_segunda():
    assert segunda_da_semana(date(2026, 11, 22)) == date(2026, 11, 16)  # domingo
    assert segunda_da_semana(date(2026, 11, 16)) == date(2026, 11, 16)  # segunda
    assert segunda_da_semana(date(2026, 11, 1)) == date(2026, 10, 26)


# ---- Com o app (banco de verdade numa pasta temporária) ----------------------------------------------------

@pytest.fixture
def relogio():
    return Relogio()


@pytest.fixture
def app_com(tmp_path, relogio):
    """Cria o app numa pasta de dados vazia; `app_com(puzzles=True)` grava antes um puzzles.db pequeno."""
    clientes = []

    def criar(puzzles=False):
        dados = tmp_path / "dados"
        dados.mkdir(exist_ok=True)
        if puzzles:
            gravar_puzzles(dados / "puzzles.db")
        app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", agora=relogio)
        cliente = TestClient(app)
        cliente.__enter__()
        clientes.append(cliente)
        return app, cliente
    yield criar
    for cliente in clientes:
        cliente.__exit__(None, None, None)


def inserir_partida(app, quando="2026-11-17T10:00:00", modo="treino", nivel=3, cor="brancas", resultado="1-0",
                    lances=40, motivo="xeque-mate", fen=INICIAL, origem="app", jogador_rating=None, ritmo=None):
    cursor = app.state.partidas.executar(
        "INSERT INTO partidas (iniciada_em, terminada_em, modo, nivel, cor_jogador, resultado, motivo_fim, fen_inicial,"
        " pgn, lances, origem, id_externo, jogador_rating, ritmo) VALUES (?, ?, ?, ?, ?, ?, ?, ?, '', ?, ?, ?, ?, ?)",
        (quando, quando, modo, nivel if modo != "importada" else None, cor, resultado, motivo, fen, lances, origem,
         None if origem == "app" else f"x{quando}{lances}", jogador_rating, ritmo))
    return cursor.lastrowid


def inserir_analise(app, partida_id, cor="brancas", precisao=80.0, lances_jogador=20, erros=()):
    """Uma análise gravada à mão: o resumo e, em `erros`, os lances (ply, classificação, motivos, de quem)."""
    contagens = {c: {"melhor": 0, "bom": 0, "imprecisao": 0, "erro": 0, "capivarada": 0} for c in ("brancas", "pretas")}
    contagens[cor]["bom"] = lances_jogador
    contagens["pretas" if cor == "brancas" else "brancas"]["bom"] = lances_jogador
    p = app.state.partidas
    p.executar("INSERT INTO analises_partidas (partida_id, analisada_em, profundidade, precisao_brancas, precisao_pretas,"
               " contagens) VALUES (?, '2026-11-17', 16, ?, ?, ?)",
               (partida_id, precisao if cor == "brancas" else 50.0, precisao if cor == "pretas" else 50.0,
                json.dumps(contagens)))
    for ply, classificacao, motivos, quem in erros:
        p.executar("INSERT INTO analises_lances (partida_id, ply, fen_antes, lance_uci, lance_san, classificacao, motivos)"
                   " VALUES (?, ?, ?, 'e2e4', 'e4', ?, ?)",
                   (partida_id, ply, FEN_BRANCAS if quem == "brancas" else FEN_PRETAS, classificacao,
                    json.dumps({"versao": mo.VERSAO, "motivos": motivos})))


def test_usuario_novo_sem_puzzles(app_com):
    app, cliente = app_com()
    d = cliente.get("/api/progresso").json()
    assert [a["tipo"] for a in d["plano"]] == ["primeira_licao", "baixar_puzzles", "partida"]
    assert d["plano"][0]["link"] == "#/licao?id=m1-valor-das-pecas"
    assert d["plano"][1]["link"] == "#/puzzles"
    assert d["plano"][2]["link"] == "#/nova-partida?nivel=1"
    assert d["rating_partidas"]["jogos"] == 0 and d["rating_partidas"]["valor"] is None
    assert d["rating_puzzles"]["jogos"] == 0 and d["rating_puzzles"]["historico"] == []
    assert d["puzzles_baixados"] is False
    assert d["erros"]["total"] == 0 and d["erros"]["analisadas"] == 0
    assert d["temas_puzzles"] == [] and d["sites"] == []
    assert d["precisao"]["contadas"] == 0 and len(d["precisao"]["semanas"]) == 16
    assert d["precisao"]["semanas"][-1]["semana"] == "2026-11-16"
    assert d["estudo"]["licoes"]["concluidas"] == 0 and d["estudo"]["licoes"]["licoes"] == 31
    assert d["estudo"]["finais"]["dominados"] == 0 and d["estudo"]["aberturas"]["dominadas"] == 0
    assert d["dias"] == {"dias": 0, "hoje_feito": False, "total_dias": 0, "hoje": {"partidas": 0, "puzzles": 0}}
    plano = cliente.get("/api/progresso/plano").json()
    assert plano["plano"] == d["plano"] and plano["dias"]["dias"] == 0
    # Nenhuma atividade tem HTML: os textos vão para a tela como texto
    assert all("<" not in a["titulo"] + a["texto"] for a in d["plano"])


def test_usuario_novo_com_puzzles(app_com):
    app, cliente = app_com(puzzles=True)
    plano = cliente.get("/api/progresso/plano").json()["plano"]
    assert [a["tipo"] for a in plano] == ["primeira_licao", "puzzles_nivel", "partida"]
    assert plano[1]["link"] == "#/puzzle?modo=nivel" and "800?" in plano[1]["texto"]


def garfos(app, n=6):
    """`n` partidas analisadas do app, cada uma com um garfo permitido (capivarada) e um não visto (erro)."""
    for i in range(n):
        pid = inserir_partida(app, quando=f"2026-11-1{i % 7}T10:00:00", resultado="0-1")
        inserir_analise(app, pid, erros=[
            (7, "capivarada", [{"lance": "jogado", "tipo": "garfo"}], "brancas"),
            (9, "erro", [{"lance": "melhor", "tipo": "garfo"}], "brancas"),
            (8, "capivarada", [{"lance": "jogado", "tipo": "pendurada", "como": "foi_para"}], "pretas"),  # do computador
        ])


def test_muitos_erros_de_garfo_recomendam_puzzles_de_garfo(app_com):
    app, cliente = app_com(puzzles=True)
    garfos(app)
    d = cliente.get("/api/progresso").json()
    e = d["erros"]
    assert (e["total"], e["capivaradas"], e["analisadas"]) == (12, 6, 6)   # os lances do computador ficam de fora
    assert e["frase"] == "Em 100% das suas capivaradas você permitiu um garfo."
    assert {i["chave"] for i in e["itens"]} == {"jogado:garfo", "melhor:garfo"}
    primeira = d["plano"][0]
    assert primeira["tipo"] == "fraqueza"
    assert primeira["link"] == "#/puzzle?modo=tema&tema=fork"
    assert primeira["titulo"] == "Faça 10 puzzles de Garfo"
    assert primeira["texto"] == "12 dos seus 12 erros e capivaradas nas partidas envolvem garfos."
    assert d["plano"][-1]["tipo"] == "partida"


def test_garfos_sem_o_banco_de_puzzles_levam_a_licao(app_com):
    app, cliente = app_com()
    garfos(app)
    # Com a lição Garfo ainda bloqueada, o plano não manda para ela
    plano = cliente.get("/api/progresso/plano").json()["plano"]
    assert "fraqueza" not in [a["tipo"] for a in plano]
    ordem = app.state.treino_licoes.conteudo.ordem
    for licao_id in ordem[:ordem.index("m3-garfo")]:
        app.state.treino_licoes.progresso.concluir(licao_id, 3)
    plano = cliente.get("/api/progresso/plano").json()["plano"]
    assert plano[0]["tipo"] == "fraqueza"
    assert plano[0]["link"] == "#/licao?id=m3-garfo" and plano[0]["titulo"] == "Reveja a lição Garfo"
    assert [a["tipo"] for a in plano[1:]] == ["baixar_puzzles", "partida"]


def test_revisoes_pendentes_entram_no_plano(app_com, relogio):
    app, cliente = app_com(puzzles=True)
    treino = app.state.treino_puzzles
    # Um puzzle errado volta amanhã; uma posição de abertura respondida também
    s = treino.proximo("nivel")
    treino.dica(s["tentativa"])
    posicao = next(iter(app.state.treino_aberturas.conteudo.aberturas["italiana"]["posicoes"]))
    app.state.treino_aberturas.progresso.registrar_posicao("italiana", posicao, acertou=True)
    for licao_id in app.state.treino_licoes.conteudo.ordem[:3]:
        app.state.treino_licoes.progresso.concluir(licao_id, 3)
    relogio.dias = 1
    plano = cliente.get("/api/progresso/plano").json()["plano"]
    tipos = [a["tipo"] for a in plano]
    assert tipos == ["revisao_puzzles", "revisao_aberturas", "partida"]
    assert plano[0]["link"] == "#/puzzle?modo=revisao" and plano[0]["titulo"] == "Revise o puzzle que você errou"
    assert plano[1]["link"] == "#/abertura?modo=revisao"


def test_aberturas_de_uma_posicao_que_saiu_do_repertorio_nao_contam(app_com, relogio):
    app, cliente = app_com()
    app.state.treino_aberturas.progresso.registrar_posicao("italiana", "nao-existe", acertou=True)
    relogio.dias = 1
    d = cliente.get("/api/progresso").json()
    assert d["estudo"]["aberturas"]["pendentes"] == 0
    assert "revisao_aberturas" not in [a["tipo"] for a in d["plano"]]


def test_final_em_andamento_e_partida_no_nivel_do_rating(app_com):
    app, cliente = app_com(puzzles=True)
    ordem = app.state.treino_licoes.conteudo.ordem
    for licao_id in ordem:
        app.state.treino_licoes.progresso.concluir(licao_id, 3)
    app.state.treino_finais.progresso.comecar("torre-e-rei")
    app.state.treino_finais.progresso.registrar("torre-e-rei", sucesso=True)
    for i in range(8):
        inserir_partida(app, quando=f"2026-11-1{i}T10:00:00", nivel=4, resultado="1-0")
    d = cliente.get("/api/progresso").json()
    assert d["rating_partidas"]["jogos"] == 8 and d["rating_partidas"]["valor"] > 1200
    tipos = [a["tipo"] for a in d["plano"]]
    assert tipos == ["final_em_andamento", "puzzles_nivel", "partida"]   # todas as lições concluídas
    assert d["plano"][0]["link"] == "#/final?id=torre-e-rei" and "1 de 3" in d["plano"][0]["texto"]
    n = d["rating_partidas"]["nivel_indicado"]
    assert n >= 5 and d["plano"][-1]["link"] == f"#/nova-partida?nivel={n}"
    assert d["estudo"]["licoes"]["concluidas"] == 31


def test_precisao_por_semana_separa_app_e_importadas(app_com):
    app, cliente = app_com()
    a = inserir_partida(app, quando="2026-11-16T10:00:00")          # segunda
    b = inserir_partida(app, quando="2026-11-22T09:00:00", cor="pretas")  # domingo da mesma semana
    c = inserir_partida(app, quando="2026-11-15T10:00:00")          # domingo da semana anterior
    curta = inserir_partida(app, quando="2026-11-17T10:00:00", lances=20)
    imp = inserir_partida(app, quando="2026-11-18T10:00:00", modo="importada", origem="lichess", jogador_rating=1500,
                          ritmo="blitz")
    teste = inserir_partida(app, quando="2026-11-18T10:00:00", modo="teste")
    antiga = inserir_partida(app, quando="2026-01-05T10:00:00")
    inserir_analise(app, a, precisao=70)
    inserir_analise(app, b, cor="pretas", precisao=90)
    inserir_analise(app, c, precisao=60)
    inserir_analise(app, curta, precisao=10, lances_jogador=9)
    inserir_analise(app, imp, precisao=85)
    inserir_analise(app, teste, precisao=99)
    inserir_analise(app, antiga, precisao=50)
    d = cliente.get("/api/progresso").json()["precisao"]
    semanas = {s["semana"]: s for s in d["semanas"]}
    assert semanas["2026-11-16"]["app"] == {"media": 80.0, "partidas": 2}
    assert semanas["2026-11-16"]["importadas"] == {"media": 85.0, "partidas": 1}
    assert semanas["2026-11-09"]["app"] == {"media": 60.0, "partidas": 1}
    assert semanas["2026-11-09"]["importadas"] == {"media": None, "partidas": 0}
    assert (d["curtas_fora"], d["contadas"], d["antes_do_grafico"]) == (1, 5, 1)
    sites = cliente.get("/api/progresso").json()["sites"]
    assert sites == [{"origem": "lichess", "site": "Lichess", "ritmo": "blitz", "rating": 1500, "partidas": 1,
                      "em": "2026-11-18T10:00:00"}]


def test_importadas_nao_entram_no_rating_de_partidas(app_com):
    app, cliente = app_com()
    inserir_partida(app, modo="importada", origem="lichess", jogador_rating=2000)
    inserir_partida(app, resultado="0-1", nivel=1)
    inserir_partida(app, fen=FEN_BRANCAS)
    r = cliente.get("/api/progresso").json()["rating_partidas"]
    assert r["jogos"] == 1 and r["fora"] == {"posicao": 1, "curta": 0} and r["valor"] < 800


def test_motivos_que_faltam_sao_refeitos_na_leitura(app_com):
    app, cliente = app_com()
    pid = inserir_partida(app)
    inserir_analise(app, pid, erros=[(1, "capivarada", [], "brancas")])
    app.state.partidas.executar("UPDATE analises_lances SET motivos = NULL WHERE partida_id = ?", (pid,))
    e = cliente.get("/api/progresso").json()["erros"]
    assert e["total"] == 1
    gravado = app.state.partidas.consultar("SELECT motivos FROM analises_lances WHERE partida_id = ?", (pid,))[0][0]
    assert json.loads(gravado)["versao"] == mo.VERSAO


def test_dias_de_estudo_juntam_partidas_puzzles_licoes_aberturas_e_finais(app_com, relogio):
    app, cliente = app_com(puzzles=True)
    relogio.dias = -3
    app.state.treino_licoes.progresso.iniciar("m1-valor-das-pecas")
    relogio.dias = -2
    app.state.treino_aberturas.progresso.marcar_vista("italiana", "e4 e5")
    relogio.dias = -1
    app.state.treino_finais.progresso.comecar("dama-e-rei")
    relogio.dias = 0
    inserir_partida(app, quando="2026-11-22T08:00:00")
    s = app.state.treino_puzzles.proximo("nivel")
    app.state.treino_puzzles.dica(s["tentativa"])
    inserir_partida(app, quando="2026-11-10T08:00:00", modo="importada", origem="lichess")  # não conta
    d = cliente.get("/api/progresso").json()["dias"]
    assert d["dias"] == 4 and d["hoje_feito"] and d["total_dias"] == 4
    assert d["hoje"] == {"partidas": 1, "puzzles": 1}
    # Refazer a mesma lição noutro dia não apaga o dia anterior
    relogio.dias = 1
    app.state.treino_licoes.progresso.iniciar("m1-valor-das-pecas")
    d = cliente.get("/api/progresso").json()["dias"]
    assert d["dias"] == 5 and d["hoje"] == {"partidas": 0, "puzzles": 0, "licao": 1}


def test_painel_com_temas_de_puzzle(app_com):
    app, cliente = app_com(puzzles=True)
    treino = app.state.treino_puzzles
    for _ in range(3):
        s = treino.proximo("nivel")
        treino.solucao(s["tentativa"])
    d = cliente.get("/api/progresso").json()
    assert d["rating_puzzles"]["jogos"] == 3 and len(d["rating_puzzles"]["historico"]) == 3
    assert d["rating_puzzles"]["inicial"] == 800
    assert d["temas_puzzles"] and all(t["acertos"] == 0 and t["poucos"] for t in d["temas_puzzles"])
    assert all(not t["tema"] in ("short", "middlegame", "oneMove") for t in d["temas_puzzles"])


def test_painel_rapido_com_centenas_de_partidas(app_com):
    """Medido: 300 partidas analisadas (60 lances de análise cada) — o painel abre em bem menos de 1 s."""
    import time
    app, cliente = app_com()
    p = app.state.partidas
    with p.transacao() as conexao:
        for i in range(300):
            cur = conexao.execute(
                "INSERT INTO partidas (iniciada_em, terminada_em, modo, nivel, cor_jogador, resultado, motivo_fim,"
                " fen_inicial, pgn, lances) VALUES (?, ?, 'treino', ?, 'brancas', '1-0', 'xeque-mate', ?, '', 60)",
                (f"2026-{1 + i % 11:02d}-{1 + i % 27:02d}T10:00:00",) * 2 + (1 + i % 8, INICIAL))
            pid = cur.lastrowid
            conexao.execute("INSERT INTO analises_partidas (partida_id, analisada_em, precisao_brancas, precisao_pretas,"
                            " contagens) VALUES (?, 'x', 80, 70, ?)",
                            (pid, json.dumps({"brancas": {"bom": 30}, "pretas": {"bom": 30}})))
            conexao.executemany(
                "INSERT INTO analises_lances (partida_id, ply, fen_antes, lance_uci, lance_san, classificacao, motivos)"
                " VALUES (?, ?, ?, 'e2e4', 'e4', ?, ?)",
                [(pid, ply, FEN_BRANCAS if ply % 2 else FEN_PRETAS, "erro" if ply % 10 == 1 else "bom",
                  json.dumps({"versao": mo.VERSAO, "motivos": [{"lance": "jogado", "tipo": "garfo"}]}))
                 for ply in range(1, 61)])
    cliente.get("/api/progresso")  # a primeira carrega o conteúdo das lições, aberturas e finais
    inicio = time.perf_counter()
    d = cliente.get("/api/progresso").json()
    tempo = time.perf_counter() - inicio
    assert d["rating_partidas"]["jogos"] == 300 and d["erros"]["total"] == 1800
    assert tempo < 1.0, f"o painel levou {tempo:.2f} s"


def test_abertura_nova_so_depois_da_licao_de_abertura(app_com):
    app, cliente = app_com(puzzles=True)
    ordem = app.state.treino_licoes.conteudo.ordem
    for licao_id in ordem[:ordem.index(LICAO_ANTES_DAS_ABERTURAS)]:
        app.state.treino_licoes.progresso.concluir(licao_id, 3)
    app.state.treino_finais.progresso.registrar("dama-e-rei", sucesso=True)   # um final em andamento
    tipos = lambda: [a["tipo"] for a in cliente.get("/api/progresso/plano").json()["plano"]]
    assert "abertura_nova" not in tipos()
    app.state.treino_licoes.progresso.concluir(LICAO_ANTES_DAS_ABERTURAS, 3)
    app.state.treino_licoes.progresso.concluir(ordem[ordem.index(LICAO_ANTES_DAS_ABERTURAS) + 1], 3)
    plano = cliente.get("/api/progresso/plano").json()["plano"]
    # proxima_licao (60) e final (45) vêm antes; a abertura só entra se sobrar lugar: aqui, não sobra
    assert [a["tipo"] for a in plano] == ["proxima_licao", "final_em_andamento", "partida"]
    for licao_id in ordem:
        app.state.treino_licoes.progresso.concluir(licao_id, 3)
    app.state.treino_finais.progresso.registrar("dama-e-rei", sucesso=True)
    app.state.treino_finais.progresso.registrar("dama-e-rei", sucesso=True)   # dominado
    for final_id in [f for g in app.state.treino_finais.lista()["grupos"] for f in g["finais"]]:
        app.state.treino_finais.progresso.registrar(final_id["id"], sucesso=True)
        app.state.treino_finais.progresso.registrar(final_id["id"], sucesso=True)
        app.state.treino_finais.progresso.registrar(final_id["id"], sucesso=True)
    plano = cliente.get("/api/progresso/plano").json()["plano"]
    assert [a["tipo"] for a in plano] == ["puzzles_nivel", "abertura_nova", "partida"]
    assert plano[1]["link"] == "#/abertura?id=italiana&modo=aprender"
