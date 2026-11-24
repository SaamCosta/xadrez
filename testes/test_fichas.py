"""Subfase 8.2: fichas de exercícios para imprimir.

A escolha dos exercícios (repetível pelo código, sem repetir puzzle nem partida, tema, faixa, quem joga e tamanho
certos), o gabarito (lances em português, conferidos com a solução do banco), a ficha de Minhas posições (anotação ou
computador, a ordem, a pasta com mais de 12), a página A4 (diagramas, coordenadas, gabarito em folha separada, texto
escapado), as fichas gravadas (migração 12) e a API, o PDF (com um Edge falso; o Edge de verdade no teste `lento`).

Nada vai para a internet: o puzzles.db é pequeno e gravado pela importação da 3.1; o Stockfish é o motor falso do
test_chat. O banco de puzzles do usuário (`dados/puzzles.db`) só é lido, e só no teste que confere a ficha de garfos.
"""

import json
import re

import chess
import pytest
from fastapi.testclient import TestClient

from app.servidor import fichas
from app.servidor.banco import MIGRACOES
from app.servidor.caminhos import DADOS
from app.servidor.chat_professor import Calculadora
from app.servidor.ficha_pagina import diagrama, layout, pagina, simbolos_das_pecas
from app.servidor.importacao_puzzles import gravar_banco
from app.servidor.janela import caminho_edge
from app.servidor.main import criar_app
from app.servidor.notacao import pt_para_san
from app.servidor.partidas import ErroPartida
from test_chat import MotorChat
from test_puzzles import CONHECIDOS, como_dict, linha_csv, linhas_sinteticas

def gravar_puzzles(destino, extras=()):
    linhas = [como_dict(linha) for linha in linhas_sinteticas(quantidade=1500)]
    linhas += [como_dict(linha) for linha in extras]
    gravar_banco(linhas, destino, {"versao_lichess": "teste"})
    return destino


@pytest.fixture
def banco(tmp_path):
    return gravar_puzzles(tmp_path / "puzzles.db")


def params(**mudar):
    base = {"origem": "puzzles", "tema": "fork", "rating_min": 600, "rating_max": 1400, "quantidade": 8}
    base.update(mudar)
    return fichas.validar_parametros(base)


# ---- O código ---------------------------------------------------------------------------------------

def test_codigo_normalizado():
    assert fichas.normalizar_codigo("k7q-2mx") == "K7Q2MX"
    assert fichas.normalizar_codigo(" K7Q 2MX ") == "K7Q2MX"
    assert fichas.normalizar_codigo("ko1-l2i") == "K01121"  # O vira 0; I e L viram 1
    assert fichas.normalizar_codigo("K7Q2M") is None
    assert fichas.normalizar_codigo("K7Q2MXX") is None
    assert fichas.normalizar_codigo("K7Q-2MU") is None  # U não faz parte do alfabeto
    assert fichas.normalizar_codigo(None) is None
    assert fichas.codigo_bonito("K7Q2MX") == "K7Q-2MX"
    vistos = {"AAAAAA"}

    class Sorteio:
        letras = iter("AAAAAA" + "BBBBBB")

        def choice(self, _alfabeto):
            return next(self.letras)

    assert fichas.novo_codigo(lambda c: c in vistos, Sorteio()) == "BBBBBB"


# ---- Os parâmetros ------------------------------------------------------------------------------------

def test_parametros_conferidos():
    p = params(rating_min=1500, rating_max=900, quantidade=12, quem_joga="xx", orientacao="como_salva")
    assert (p["rating_min"], p["rating_max"]) == (900, 1500)       # invertidos: corrigidos
    assert p["quem_joga"] == "tanto_faz" and p["orientacao"] == "quem_joga"  # "como salva" só para posições
    assert p["titulo"] == "Garfo: exercícios"
    assert fichas.validar_parametros({"origem": "puzzles", "tema": None})["titulo"] == "Exercícios de tática"
    assert params(rating_min=100, rating_max=9000)["rating_min"] == 400
    for ruim in ({"quantidade": 5}, {"quantidade": 13}, {"tema": "short"}, {"tema": "naoexiste"}, {"origem": "x"}):
        with pytest.raises(ErroPartida):
            params(**ruim)
    with pytest.raises(ErroPartida, match="pasta"):
        fichas.validar_parametros({"origem": "posicoes"})
    with pytest.raises(ErroPartida, match="no máximo 12"):
        fichas.validar_parametros({"origem": "posicoes", "ids": list(range(1, 14))})
    p = fichas.validar_parametros({"origem": "posicoes", "ids": [3, 1, 3, 2], "titulo": "  Aula   3 "})
    assert p["ids"] == [3, 1, 2] and p["titulo"] == "Aula 3" and p["resposta"] == "anotacao"
    assert fichas.validar_parametros({"origem": "posicoes", "pasta": "Finais"})["titulo"] == "Finais"


# ---- A escolha dos puzzles ------------------------------------------------------------------------------

def test_escolha_repetivel_pelo_codigo(banco):
    a = [p["id"] for p in fichas.escolher_puzzles(banco, params(), "K7Q2MX")]
    b = [p["id"] for p in fichas.escolher_puzzles(banco, params(), "K7Q2MX")]
    c = [p["id"] for p in fichas.escolher_puzzles(banco, params(), "ZZZ999")]
    assert a == b and len(a) == 8
    assert a != c
    # O título e a turma não mudam o sorteio (só o que filtra os puzzles e o código)
    d = [p["id"] for p in fichas.escolher_puzzles(banco, params(titulo="Outro", turma="Turma B"), "K7Q2MX")]
    assert d == a


def test_escolha_respeita_tema_faixa_e_nao_repete(banco):
    for codigo in ("AAAAAA", "BBBBBB", "CCCCCC"):
        escolhidos = fichas.escolher_puzzles(banco, params(quantidade=12), codigo)
        assert len({p["id"] for p in escolhidos}) == 12
        for p in escolhidos:
            assert "fork" in p["temas"]
            assert 600 <= p["rating"] <= 1400


def test_quem_joga_e_tamanho_da_resposta(banco):
    # No banco pequeno, as brancas jogam só na posição do 00008 (3 lances); as pretas, no 0000D (2) e no 0000H (1)
    for p in fichas.escolher_puzzles(banco, params(quem_joga="pretas", quantidade=10), "Q1W2E3"):
        assert p["cor"] == "pretas"
    for p in fichas.escolher_puzzles(banco, params(quem_joga="brancas", quantidade=6), "Q1W2E3"):
        assert p["cor"] == "brancas"
    for p in fichas.escolher_puzzles(banco, params(quem_joga="pretas", max_lances=1, quantidade=6), "Q1W2E3"):
        assert p["cor"] == "pretas" and p["lances_jogador"] == 1
    assert fichas.contar_puzzles(banco, params(quem_joga="brancas", max_lances=2)) == 0
    with pytest.raises(ErroPartida, match="só há 0 puzzles"):
        fichas.escolher_puzzles(banco, params(quem_joga="brancas", max_lances=2), "Q1W2E3")


def test_sem_dois_puzzles_da_mesma_partida(tmp_path):
    # 10 puzzles da mesma partida do Lichess (a mesma GameUrl) + 8 de partidas diferentes
    mesma = [linha_csv(f"M{n:04d}", *CONHECIDOS["0000H"][:2], 800, "fork short") for n in range(10)]
    for linha in mesma:
        linha[8] = "https://lichess.org/abcdefgh/black#30"
    outras = [linha_csv(f"O{n:04d}", *CONHECIDOS["0000H"][:2], 800, "fork short") for n in range(8)]
    arquivo = tmp_path / "puzzles.db"
    gravar_banco([como_dict(linha) for linha in mesma + outras], arquivo, {"versao_lichess": "teste"})
    escolhidos = fichas.escolher_puzzles(arquivo, params(rating_min=700, rating_max=900, quantidade=9), "R4T5Y6")
    assert sum(p["id"].startswith("M") for p in escolhidos) == 1
    with pytest.raises(ErroPartida, match="só há 9 puzzles"):
        fichas.escolher_puzzles(arquivo, params(rating_min=700, rating_max=900, quantidade=10), "R4T5Y6")


def test_sem_banco_de_puzzles(tmp_path):
    with pytest.raises(ErroPartida, match="não foi baixado") as erro:
        fichas.escolher_puzzles(tmp_path / "nao_existe.db", params(), "K7Q2MX")
    assert erro.value.status == 409
    assert fichas.contar_puzzles(tmp_path / "nao_existe.db", params()) == 0


# ---- O gabarito ---------------------------------------------------------------------------------------------

def conferir_gabarito(item: dict, solucao_uci: list[str]) -> None:
    """Os lances em português do gabarito, convertidos de volta, são exatamente a solução do banco."""
    board = chess.Board(item["fen"])
    assert len(item["resposta"]["linha"]) == len(solucao_uci)
    for lance, uci in zip(item["resposta"]["linha"], solucao_uci):
        assert not re.search(r"[NQK]", lance["lance"])            # notação portuguesa: sem N, Q nem K
        assert lance["jogador"] == (board.turn == chess.Board(item["fen"]).turn)
        movimento = board.parse_san(pt_para_san(lance["lance"]))
        assert movimento.uci() == uci
        board.push(movimento)


def test_gabarito_em_portugues_confere_com_a_solucao(banco):
    from app.servidor.puzzles import ler_puzzle
    for puzzle_id in ("0000D", "0000H", "00008"):
        puzzle = ler_puzzle(banco, puzzle_id)
        item = fichas.item_do_puzzle(puzzle, "quem_joga")
        conferir_gabarito(item, puzzle["solucao"])
        assert item["vez"] == puzzle["cor"] and item["de_baixo"] == puzzle["cor"]
    # O 0000D (as pretas jogam), com o número de lance da partida e os lances do jogador marcados
    item = fichas.item_do_puzzle(ler_puzzle(banco, "0000D"), "brancas")
    assert item["resposta"]["texto"] == "27... Td8 28. Dxd8+ Bxd8"
    assert [x["jogador"] for x in item["resposta"]["linha"]] == [True, False, True]
    assert item["de_baixo"] == "brancas" and item["vez"] == "pretas"
    mate = fichas.item_do_puzzle(ler_puzzle(banco, "0000H"), "quem_joga")
    assert mate["resposta"]["texto"] == "15... Dg2#"
    assert mate["origem"] == {"tipo": "puzzle", "id": "0000H", "rating": 1032, "temas": ["Xeque-mate", "Mate em 1"]}


def test_lances_com_roque_e_promocao():
    board = chess.Board("r3k2r/P7/8/8/8/8/8/R3K2R w KQkq - 0 30")
    linha = fichas.lances_pt(board, [chess.Move.from_uci(u) for u in ("e1g1", "e8c8", "a7a8q")])
    assert fichas.texto_da_linha(linha) == "30. O-O O-O-O 31. a8=D+"
    # Um lance ilegal no meio para a linha ali (nunca escreve um lance inventado)
    assert len(fichas.lances_pt(board, [chess.Move.from_uci("e1g1"), chess.Move.from_uci("a1a8")])) == 1


@pytest.mark.skipif(not (DADOS / "puzzles.db").is_file(), reason="sem o banco de puzzles do usuário")
def test_ficha_de_garfos_600_a_900_do_banco_real():
    """O "pronto quando" da 8.2: 8 garfos de rating 600–900, com o gabarito conferido com o banco (só leitura)."""
    from app.servidor.puzzles import ler_puzzle
    arquivo = DADOS / "puzzles.db"
    p = params(rating_min=600, rating_max=900, quantidade=8)
    itens = fichas.montar_itens(p, "GARF08", arquivo, [], None)
    assert itens == fichas.montar_itens(p, "GARF08", arquivo, [], None)
    assert len({i["origem"]["id"] for i in itens}) == 8
    for item in itens:
        puzzle = ler_puzzle(arquivo, item["origem"]["id"])
        assert "fork" in puzzle["temas"] and 600 <= puzzle["rating"] <= 900
        assert item["fen"] == chess.Board(puzzle["fen"]).fen()
        conferir_gabarito(item, puzzle["solucao"])


# ---- Minhas posições -----------------------------------------------------------------------------------------

POSICOES = [
    {"id": 1, "titulo": "Mate do corredor", "pasta": "Aula 3", "fen": "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1",
     "anotacao": "1. Td8#", "orientacao": "brancas"},
    {"id": 2, "titulo": "Sem anotação", "pasta": "Aula 3", "fen": "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1",
     "anotacao": "  ", "orientacao": "brancas"},
    {"id": 3, "titulo": "As pretas dão o mate", "pasta": "Aula 3", "fen": "6k1/5ppp/8/8/8/8/r4PPP/6K1 b - - 0 1",
     "anotacao": "1... Ta1#\nE é mate.", "orientacao": "pretas"},
    {"id": 4, "titulo": "Mate no tabuleiro", "pasta": "Finais", "fen": "3R2k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1",
     "anotacao": "", "orientacao": "brancas"},
]
CORREDOR = "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - -"


def calc_falsa():
    return Calculadora(MotorChat({CORREDOR: [(10000, "Rd8#")]}))


def test_ficha_de_uma_pasta_com_anotacao_e_computador():
    p = fichas.validar_parametros({"origem": "posicoes", "pasta": "Aula 3"})
    calc = calc_falsa()
    itens = fichas.montar_itens(p, "AULA03", None, POSICOES, calc)
    assert [i["origem"]["id"] for i in itens] == [1, 2, 3]             # a ordem em que foram salvas
    assert itens[0]["resposta"] == {"fonte": "anotacao", "linha": [], "texto": "1. Td8#"}
    assert itens[1]["resposta"]["fonte"] == "computador" and itens[1]["resposta"]["sem_anotacao"]
    assert itens[1]["resposta"]["texto"] == "1. Td8#"
    assert itens[2]["vez"] == "pretas" and itens[2]["de_baixo"] == "pretas"
    assert itens[2]["resposta"]["texto"] == "1... Ta1#\nE é mate."
    # "Do computador, em todas": a anotação não é usada
    todas = fichas.montar_itens(dict(p, resposta="computador"), "AULA03", None, POSICOES, calc)
    assert all(i["resposta"]["fonte"] == "computador" for i in todas)
    assert not todas[0]["resposta"]["sem_anotacao"]


def test_ficha_de_posicoes_escolhidas_e_orientacao():
    p = fichas.validar_parametros({"origem": "posicoes", "ids": [3, 1], "orientacao": "brancas"})
    itens = fichas.montar_itens(p, "ESCOLH", None, POSICOES, calc_falsa())
    assert [i["origem"]["id"] for i in itens] == [3, 1]                # a ordem dos cliques
    assert itens[0]["de_baixo"] == "brancas"
    salva = fichas.validar_parametros({"origem": "posicoes", "ids": [3, 1], "orientacao": "como_salva"})
    assert [i["de_baixo"] for i in fichas.montar_itens(salva, "ESCOLH", None, POSICOES, calc_falsa())] == \
        ["pretas", "brancas"]
    with pytest.raises(ErroPartida, match="não existe mais"):
        fichas.montar_itens(dict(p, ids=[1, 99]), "ESCOLH", None, POSICOES, calc_falsa())
    with pytest.raises(ErroPartida, match="nenhuma posição"):
        fichas.montar_itens(fichas.validar_parametros({"origem": "posicoes", "pasta": "Vazia"}), "ESCOLH", None,
                            POSICOES, calc_falsa())


def test_posicao_terminada_e_sem_stockfish():
    p = fichas.validar_parametros({"origem": "posicoes", "ids": [4]})
    item = fichas.montar_itens(p, "TERMIN", None, POSICOES, calc_falsa())[0]
    assert "Xeque-mate" in item["resposta"]["texto"] and item["resposta"]["linha"] == []
    sem_motor = Calculadora(None)
    with pytest.raises(ErroPartida, match="não respondeu") as erro:
        fichas.montar_itens(fichas.validar_parametros({"origem": "posicoes", "ids": [2]}), "SEMSF1", None,
                            POSICOES, sem_motor)
    assert erro.value.status == 503
    # Com anotação em todas, o Stockfish nem é chamado
    assert fichas.montar_itens(fichas.validar_parametros({"origem": "posicoes", "ids": [1, 3]}), "SEMSF1", None,
                               POSICOES, sem_motor)


def test_pasta_com_mais_de_12_sorteia_pelo_codigo():
    muitas = [dict(POSICOES[0], id=n, titulo=f"P{n}") for n in range(1, 21)]
    p = fichas.validar_parametros({"origem": "posicoes", "pasta": "Aula 3"})
    a = [x["id"] for x in fichas.posicoes_da_ficha(muitas, p, "MUITAS")]
    assert len(a) == 12 and a == sorted(a)                               # 12, na ordem em que foram salvas
    assert a == [x["id"] for x in fichas.posicoes_da_ficha(muitas, p, "MUITAS")]
    assert a != [x["id"] for x in fichas.posicoes_da_ficha(muitas, p, "OUTRAS")]


# ---- A página --------------------------------------------------------------------------------------------------

def ficha_de(itens, titulo="Garfo: exercícios", turma=""):
    return {"codigo": "K7Q2MX", "codigo_bonito": "K7Q-2MX", "titulo": titulo, "turma": turma,
            "parametros": {"origem": "puzzles"}, "itens": itens, "criada_em": "2026-11-23T10:00:00"}


def test_pecas_vem_do_css_do_chessground():
    simbolos = simbolos_das_pecas()
    assert simbolos.count("<symbol") == 12
    for peca in ("wk", "wq", "wr", "wb", "wn", "wp", "bk", "bq", "br", "bb", "bn", "bp"):
        assert f'id="p-{peca}"' in simbolos


def test_diagrama_com_coordenadas_e_orientacao():
    svg = diagrama(chess.STARTING_FEN, "brancas")
    assert svg.count("<use ") == 32 and svg.count('href="#p-wk"') == 1
    rotulos = re.findall(r'class="coord"[^>]*>(\w)</text>', svg)
    assert rotulos[:4] == ["a", "8", "b", "7"]                           # a1 embaixo à esquerda
    # O rei branco em e1: coluna 4 (x = margem + 4 casas), última fileira
    assert re.search(r'href="#p-wk" x="197" y="315"', svg)
    pretas = diagrama(chess.STARTING_FEN, "pretas")
    assert re.findall(r'class="coord"[^>]*>(\w)</text>', pretas)[:4] == ["h", "1", "g", "2"]
    assert re.search(r'href="#p-wk" x="152" y="0"', pretas)              # e1 em cima, na 4ª coluna da esquerda


def test_layout_de_1_a_12_diagramas():
    item = {"fen": chess.STARTING_FEN, "vez": "brancas", "de_baixo": "brancas",
            "resposta": {"fonte": "banco", "linha": [{"numero": "1.", "lance": "e4", "jogador": True}], "texto": "1. e4"},
            "origem": {"tipo": "puzzle", "id": "AB12C", "rating": 700, "temas": ["Garfo"]}}
    for n in range(1, 13):
        colunas, linhas, mm, _, ao_lado = layout(n)
        assert colunas * linhas >= n
        # A grade cabe na largura útil da folha (186 mm); a altura é conferida no PDF de verdade (teste lento)
        assert colunas * (mm + (35 if ao_lado else 0)) + (colunas - 1) * 5 <= 186
        html_ = pagina(ficha_de([item] * n), "exercicios")
        assert html_.count('class="diagrama"') == n and "Gabarito" not in html_
    tudo = pagina(ficha_de([item] * 8))
    assert tudo.count('class="folha') == 2 and "<strong>1. e4</strong>" in tudo
    gabarito = pagina(ficha_de([item] * 8), "gabarito")
    assert 'class="diagrama"' not in gabarito and "Puzzle AB12C do Lichess · rating 700 · Garfo" in gabarito


def test_pagina_escapa_os_textos():
    item = {"fen": chess.STARTING_FEN, "vez": "pretas", "de_baixo": "pretas",
            "resposta": {"fonte": "anotacao", "linha": [], "texto": "<b>1... e5</b> & mais"},
            "origem": {"tipo": "posicao", "id": 1, "titulo": "<script>x</script>", "pasta": "A&B"}}
    html_ = pagina(ficha_de([item], titulo="<img src=x>", turma="Turma <1>"))
    assert "<img src=x>" not in html_ and "&lt;img src=x&gt;" in html_
    assert "<script>x" not in html_ and "Turma &lt;1&gt;" in html_
    assert "&lt;b&gt;1... e5&lt;/b&gt; &amp; mais" in html_ and "Pretas jogam" in html_


def test_pdf_conta_paginas():
    assert fichas.paginas_do_pdf(b"%PDF /Type /Pages /Type /Page /Type/Page") == 2


# ---- A API e as fichas gravadas -------------------------------------------------------------------------------

class EdgeFalso:
    def __init__(self):
        self.paginas = []

    def __call__(self, html_, destino, edge):
        self.paginas.append(html_)
        destino.write_bytes(b"%PDF-1.4 falso")


@pytest.fixture
def cliente(tmp_path):
    dados = tmp_path / "dados"
    dados.mkdir()
    gravar_puzzles(dados / "puzzles.db")
    abertas = []
    app = criar_app(dados, exe_stockfish=tmp_path / "nao_existe.exe", pasta_fichas=tmp_path / "pdfs",
                    abrir_pasta=abertas.append, edge_pdf=lambda: "edge.exe")
    with TestClient(app) as c:
        c.abertas = abertas
        c.pdfs = tmp_path / "pdfs"
        yield c


GARFOS = {"origem": "puzzles", "tema": "fork", "rating_min": 600, "rating_max": 1400, "quantidade": 8,
          "turma": "Turma de sábado"}


def test_gerar_abrir_e_listar(cliente):
    r = cliente.post("/api/fichas/contar", json=GARFOS)
    assert r.status_code == 200 and r.json()["quantos"] >= 8
    ficha = cliente.post("/api/fichas", json={"parametros": GARFOS}).json()["ficha"]
    assert len(ficha["itens"]) == 8 and ficha["titulo"] == "Garfo: exercícios" and ficha["turma"] == "Turma de sábado"
    assert re.fullmatch(r"[0-9A-HJKMNP-TV-Z]{3}-[0-9A-HJKMNP-TV-Z]{3}", ficha["codigo_bonito"])
    # Pelo código, de qualquer jeito que for digitado, volta a mesma ficha
    for codigo in (ficha["codigo"], ficha["codigo_bonito"].lower(), " " + ficha["codigo_bonito"] + " "):
        assert cliente.get(f"/api/fichas/{codigo}").json()["ficha"]["itens"] == ficha["itens"]
    # E os mesmos parâmetros com o mesmo código dão os mesmos exercícios (o sorteio é repetível)
    params_ = fichas.validar_parametros(GARFOS)
    de_novo = fichas.montar_itens(params_, ficha["codigo"], cliente.app.state.arquivos["puzzles"], [], None)
    assert de_novo == ficha["itens"]
    lista = cliente.get("/api/fichas").json()
    assert lista["total"] == 1 and lista["fichas"][0]["descricao"] == "Garfo · rating 600–1400"
    assert lista["fichas"][0]["quantos"] == 8 and lista["fichas"][0]["impressa_em"] is None
    assert cliente.get("/api/fichas/ZZZZZZ").status_code == 404
    assert cliente.get("/api/fichas/nada").status_code == 404


def test_pagina_da_ficha(cliente):
    ficha = cliente.post("/api/fichas", json={"parametros": GARFOS}).json()["ficha"]
    r = cliente.get(f"/ficha/{ficha['codigo']}")
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/html")
    assert r.text.count('class="diagrama"') == 8 and "Gabarito — Garfo: exercícios" in r.text
    assert f"Ficha {ficha['codigo_bonito']}" in r.text and "Turma de sábado" in r.text
    assert "@page { size: A4 portrait; margin: 0; }" in r.text
    so_exercicios = cliente.get(f"/ficha/{ficha['codigo']}?parte=exercicios").text
    assert "Gabarito" not in so_exercicios and so_exercicios.count('class="diagrama"') == 8
    for item in ficha["itens"]:
        assert item["resposta"]["linha"][0]["lance"] in cliente.get(f"/ficha/{ficha['codigo']}?parte=gabarito").text
    assert cliente.get("/ficha/ZZZZZZ").status_code == 404


def test_sortear_outra_troca_so_a_que_nao_foi_impressa(cliente):
    primeira = cliente.post("/api/fichas", json={"parametros": GARFOS}).json()["ficha"]
    segunda = cliente.post("/api/fichas", json={"parametros": GARFOS, "substituir": primeira["codigo"]}).json()["ficha"]
    assert segunda["codigo"] != primeira["codigo"]
    assert cliente.get(f"/api/fichas/{primeira['codigo']}").status_code == 404   # nunca impressa: saiu
    assert cliente.post(f"/api/fichas/{segunda['codigo']}/impressa").status_code == 200
    terceira = cliente.post("/api/fichas", json={"parametros": GARFOS, "substituir": segunda["codigo"]}).json()["ficha"]
    assert cliente.get(f"/api/fichas/{segunda['codigo']}").status_code == 200    # impressa: fica
    assert cliente.get("/api/fichas").json()["total"] == 2
    assert cliente.post(f"/api/fichas/{terceira['codigo']}/apagar").status_code == 200
    assert cliente.get(f"/api/fichas/{terceira['codigo']}").status_code == 404
    assert cliente.post(f"/api/fichas/{terceira['codigo']}/apagar").status_code == 404


def test_fichas_gravadas_nao_mudam_com_a_posicao(cliente):
    """A ficha guardada é a que saiu: editar ou apagar a posição depois não muda a ficha."""
    pos = cliente.post("/api/posicoes", json={"titulo": "Corredor", "pasta": "Aula 1", "anotacao": "1. Td8#",
                                              "fen": "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"}).json()["posicao"]
    r = cliente.post("/api/fichas", json={"parametros": {"origem": "posicoes", "pasta": "Aula 1"}})
    ficha = r.json()["ficha"]
    assert ficha["titulo"] == "Aula 1" and ficha["itens"][0]["resposta"]["texto"] == "1. Td8#"
    cliente.post(f"/api/posicoes/{pos['id']}", json={"anotacao": "outra coisa"})
    cliente.post(f"/api/posicoes/{pos['id']}/apagar")
    assert cliente.get(f"/api/fichas/{ficha['codigo']}").json()["ficha"]["itens"] == ficha["itens"]
    # Sem anotação e sem o Stockfish (o exe não existe neste teste): a mensagem diz o que fazer
    cliente.post("/api/posicoes", json={"titulo": "Sem nada", "pasta": "Aula 2",
                                        "fen": "6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1"})
    r = cliente.post("/api/fichas", json={"parametros": {"origem": "posicoes", "pasta": "Aula 2"}})
    assert r.status_code == 503 and "anotação" in r.json()["erro"]


def test_erros_da_api(cliente):
    r = cliente.post("/api/fichas", json={"parametros": dict(GARFOS, quantidade=20)})
    assert r.status_code == 400 and "de 6 a 12" in r.json()["erro"]
    r = cliente.post("/api/fichas", json={"parametros": dict(GARFOS, quem_joga="brancas", max_lances=2)})
    assert r.status_code == 400 and "só há" in r.json()["erro"]
    assert cliente.get("/api/fichas").json()["total"] == 0           # nada gravado quando falha
    assert cliente.post("/api/fichas/contar", json={"origem": "posicoes", "pasta": "x"}).status_code == 400


def test_salvar_pdf(cliente, monkeypatch):
    edge = EdgeFalso()
    from app.servidor import rotas_fichas
    monkeypatch.setattr(rotas_fichas, "gerar_pdf", edge)  # o Edge falso no lugar do de verdade
    c = cliente
    if True:
        assert c.post("/api/fichas/abrir-pasta").status_code == 409
        ficha = c.post("/api/fichas", json={"parametros": dict(GARFOS, titulo="Garfos: aula 3")}).json()["ficha"]
        r = c.post(f"/api/fichas/{ficha['codigo']}/pdf").json()
        nome = f"Ficha {ficha['codigo_bonito']} - Garfos aula 3"
        assert r["nomes"] == [f"{nome}.pdf", f"{nome} - gabarito.pdf"] and r["onde"] == "na pasta escolhida"
        assert (cliente.pdfs / r["nomes"][0]).read_bytes().startswith(b"%PDF")
        assert len(edge.paginas) == 2 and "Gabarito" not in edge.paginas[0] and 'class="diagrama"' not in edge.paginas[1]
        assert c.get(f"/api/fichas/{ficha['codigo']}").json()["ficha"]["impressa_em"]
        # De novo: não sobrescreve
        assert c.post(f"/api/fichas/{ficha['codigo']}/pdf").json()["nomes"][0] == f"{nome} (2).pdf"
        assert c.post("/api/fichas/abrir-pasta").json() == {"ok": True} and cliente.abertas[-1] == cliente.pdfs


def test_pdf_sem_edge(tmp_path):
    dados = tmp_path / "dados"
    dados.mkdir()
    gravar_puzzles(dados / "puzzles.db")
    with TestClient(criar_app(dados, exe_stockfish=tmp_path / "x.exe", pasta_fichas=tmp_path / "pdfs",
                              edge_pdf=lambda: None)) as c:
        ficha = c.post("/api/fichas", json={"parametros": GARFOS}).json()["ficha"]
        r = c.post(f"/api/fichas/{ficha['codigo']}/pdf")
        assert r.status_code == 409 and "Microsoft Print to PDF" in r.json()["erro"]
        assert not (tmp_path / "pdfs").exists()


def test_migracao_12_cria_a_tabela_das_fichas(cliente):
    linhas = cliente.app.state.partidas.consultar("SELECT sql FROM sqlite_master WHERE name = 'fichas'")
    assert linhas and "codigo          TEXT NOT NULL UNIQUE" in linhas[0][0]
    assert cliente.get("/api/saude").json()["banco"]["versao_esquema"] == len(MIGRACOES)


def test_interface_tem_a_tela_das_fichas():
    from app.servidor.caminhos import WEB
    assert "'/fichas'" in (WEB / "js" / "app.js").read_text(encoding="utf-8")
    assert "rota: '/fichas'" in (WEB / "js" / "telas" / "menu.js").read_text(encoding="utf-8")
    assert "#/fichas?origem=posicoes" in (WEB / "js" / "telas" / "posicoes.js").read_text(encoding="utf-8")


# ---- O PDF de verdade (Edge) -----------------------------------------------------------------------------------

@pytest.mark.lento
@pytest.mark.skipif(caminho_edge() is None, reason="Microsoft Edge não encontrado")
def test_pdf_de_verdade_cabe_numa_a4(tmp_path, banco):
    """12 diagramas com título e turma longos: a folha de exercícios é uma página A4 só (595 × 842 pontos)."""
    p = params(quantidade=12)
    itens = fichas.montar_itens(p, "A4A4A4", banco, [], None)
    ficha = ficha_de(itens, titulo="Um título bem comprido para ver se ele cabe na folha A4 em retrato sem cortar",
                     turma="3º ano B — turma da manhã de sábado")
    for parte, esperado in (("exercicios", 1), ("gabarito", 1)):
        destino = tmp_path / f"{parte}.pdf"
        fichas.gerar_pdf(pagina(ficha, parte), destino, caminho_edge())
        conteudo = destino.read_bytes()
        assert fichas.paginas_do_pdf(conteudo) == esperado
        caixa = re.search(rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]", conteudo)
        assert caixa and abs(float(caixa.group(1)) - 595.3) < 2 and abs(float(caixa.group(2)) - 841.9) < 2
    json.dumps(itens)  # os itens gravados no banco são JSON
