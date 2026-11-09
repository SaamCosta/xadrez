"""Banco de puzzles (3.1): seleção, formato, gravação, download falso e API. Nada é baixado de verdade."""

import csv
import io
import random
import sqlite3
import threading

import chess
import httpx
import pytest
import zstandard
from fastapi.testclient import TestClient

from app.servidor import importacao_puzzles as imp
from app.servidor import puzzles, temas
from app.servidor.importacao_puzzles import (ErroImportacao, ImportacaoCancelada, ImportadorPuzzles, Selecao,
                                             baixar, importar, preparar_puzzle)
from app.servidor.main import criar_app

# Puzzles reais do Lichess (CC0). O primeiro lance de Moves é do adversário.
CONHECIDOS = {
    # Brancas jogam Dd6; as pretas (o jogador) trocam as torres e ganham a dama: Td8 Dxd8 Bxd8
    "0000D": ("5rk1/1p3ppp/pq3b2/8/8/1P1Q1N2/P4PPP/3R2K1 w - - 2 27", "d3d6 f8d8 d6d8 f6d8", 1433,
              "advantage endgame short"),
    # Brancas capturam o bispo em h5; as pretas dão mate em 1 com Dxg2#
    "0000H": ("r4rk1/pp3ppp/8/2bqp2b/3N4/P2Bn2P/1PPN1P2/R1BQ1RK1 w - - 1 15", "d1h5 d5g2", 1032,
              "mate mateIn1 middlegame oneMove"),
    # Pretas jogam Bxg3; as brancas (o jogador) acham uma sequência de 3 lances
    "00008": ("r6k/pp2r2p/4Rp1Q/3p4/8/1N1P2R1/PqP2bPP/7K b - - 0 24", "f2g3 e6e7 b2b1 b3c1 b1c1 h6c1", 1819,
              "crushing hangingPiece long middlegame"),
}
CABECALHO = ["PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity", "NbPlays", "Themes",
             "GameUrl", "OpeningTags", "DailyDate"]
TEMAS_SORTEIO = ["fork", "pin", "skewer", "hangingPiece", "mateIn1", "mateIn2", "endgame", "middlegame",
                 "short", "long", "crushing", "advantage", "backRankMate", "discoveredAttack", "sacrifice"]


def linha_csv(id_, fen, lances, rating, temas_, desvio=75, popularidade=95, jogadas=1000):
    return [id_, fen, lances, str(rating), str(desvio), str(popularidade), str(jogadas), temas_,
            f"https://lichess.org/{id_}", "", ""]


def linhas_sinteticas(quantidade=3000, semente=7):
    """Puzzles com as posições dos conhecidos, ratings de 300 a 2800 e temas sorteados."""
    sorteio = random.Random(semente)
    base = list(CONHECIDOS.values())
    linhas = [linha_csv(id_, fen, lances, rating, t) for id_, (fen, lances, rating, t) in CONHECIDOS.items()]
    for n in range(quantidade):
        fen, lances, _, _ = base[n % len(base)]
        temas_ = " ".join(sorteio.sample(TEMAS_SORTEIO, 3))
        linhas.append(linha_csv(f"S{n:05d}", fen, lances, sorteio.randint(300, 2800), temas_,
                                desvio=sorteio.choice([75, 75, 75, 120]),
                                popularidade=sorteio.choice([95, 90, 85, 60]),
                                jogadas=sorteio.choice([5000, 800, 400, 50])))
    return linhas


def texto_csv(linhas, cabecalho=CABECALHO):
    saida = io.StringIO()
    escritor = csv.writer(saida, lineterminator="\n")
    escritor.writerow(cabecalho)
    escritor.writerows(linhas)
    return saida.getvalue()


def zst(texto: str) -> bytes:
    return zstandard.ZstdCompressor().compress(texto.encode("utf-8"))


@pytest.fixture
def arquivo_zst(tmp_path):
    arquivo = tmp_path / "puzzles.csv.zst"
    arquivo.write_bytes(zst(texto_csv(linhas_sinteticas())))
    return arquivo


def como_dict(linha):
    return dict(zip(CABECALHO, linha))


# ---- Formato ------------------------------------------------------------------------------------

def test_puzzle_comeca_depois_do_lance_do_adversario():
    p = preparar_puzzle(como_dict(linha_csv("0000D", *CONHECIDOS["0000D"][:3], CONHECIDOS["0000D"][3])))
    assert p["fen_antes"] == "5rk1/1p3ppp/pq3b2/8/8/1P1Q1N2/P4PPP/3R2K1 w - - 2 27"
    assert p["lance_adversario"] == "d3d6"
    assert p["fen"] == "5rk1/1p3ppp/pq1Q1b2/8/8/1P3N2/P4PPP/3R2K1 b - - 3 27"
    assert p["cor"] == "pretas" and p["solucao"] == "f8d8 d6d8 f6d8" and p["lances_jogador"] == 2


def test_mate_em_1_conhecido():
    p = preparar_puzzle(como_dict(linha_csv("0000H", *CONHECIDOS["0000H"][:3], CONHECIDOS["0000H"][3])))
    tabuleiro = chess.Board(p["fen"])
    assert p["cor"] == "pretas" and tabuleiro.turn == chess.BLACK and p["lances_jogador"] == 1
    tabuleiro.push_uci(p["solucao"])
    assert tabuleiro.is_checkmate()


def test_jogador_de_brancas_e_solucao_longa():
    p = preparar_puzzle(como_dict(linha_csv("00008", *CONHECIDOS["00008"][:3], CONHECIDOS["00008"][3])))
    assert p["cor"] == "brancas" and p["lances_jogador"] == 3
    tabuleiro = chess.Board(p["fen_antes"])
    tabuleiro.push_uci(p["lance_adversario"])
    assert tabuleiro.fen() == p["fen"]
    for uci in p["solucao"].split():
        tabuleiro.push_uci(uci)  # todos legais


@pytest.mark.parametrize("fen, lances", [
    ("5rk1/1p3ppp/pq3b2/8/8/1P1Q1N2/P4PPP/3R2K1 w - - 2 27", "d3d6 f8d8 d6d7"),  # lance ilegal
    ("5rk1/1p3ppp/pq3b2/8/8/1P1Q1N2/P4PPP/3R2K1 w - - 2 27", "d3d6 f8d8 d6d8"),  # termina no adversário
    ("5rk1/1p3ppp/pq3b2/8/8/1P1Q1N2/P4PPP/3R2K1 w - - 2 27", "d3d6"),            # sem solução
    ("isto não é uma FEN", "d3d6 f8d8"),
])
def test_puzzle_invalido(fen, lances):
    assert preparar_puzzle(como_dict(linha_csv("X", fen, lances, 1000, "fork"))) is None


# ---- Seleção ------------------------------------------------------------------------------------

def test_faixas_de_rating():
    assert puzzles.indice_da_faixa(250) == 0
    assert puzzles.indice_da_faixa(599) == 0
    assert puzzles.indice_da_faixa(600) == 1
    assert puzzles.indice_da_faixa(2599) == len(puzzles.FAIXAS) - 1
    assert puzzles.indice_da_faixa(2600) is None


def test_distribuir_soma_exata():
    assert sum(imp._distribuir(100_000, imp.PESOS_FAIXAS)) == 100_000
    assert imp._distribuir(10, [1, 1, 1]) in ([4, 3, 3], [3, 4, 3], [3, 3, 4])


def selecionar(linhas, total):
    selecao = Selecao(total)
    for linha in linhas:
        selecao.considerar(como_dict(linha))
    return selecao, selecao.escolhidos()


def test_selecao_respeita_qualidade_e_faixas():
    linhas = linhas_sinteticas()
    selecao, escolhidos = selecionar(linhas, 550)
    assert len(escolhidos) == 550
    assert len({p["PuzzleId"] for p in escolhidos}) == 550
    for p in escolhidos:
        assert int(p["Popularity"]) >= imp.POPULARIDADE_MINIMA
        assert int(p["NbPlays"]) >= imp.JOGADAS_MINIMAS
        assert int(p["RatingDeviation"]) <= imp.DESVIO_MAXIMO
        assert int(p["Rating"]) < puzzles.RATING_MAXIMO
    # cada faixa recebe o seu alvo (há candidatos de sobra em todas)
    por_faixa = [0] * len(puzzles.FAIXAS)
    for p in escolhidos:
        por_faixa[puzzles.indice_da_faixa(int(p["Rating"]))] += 1
    assert por_faixa == selecao.alvos
    assert selecao.alvos[0] > selecao.alvos[-1]  # mais material para iniciantes
    assert selecao.lidas == len(linhas)


def test_selecao_e_repetivel():
    _, a = selecionar(linhas_sinteticas(), 300)
    _, b = selecionar(list(reversed(linhas_sinteticas())), 300)
    assert {p["PuzzleId"] for p in a} == {p["PuzzleId"] for p in b}


def test_cotas_garantem_temas_basicos_e_raros():
    """Numa faixa com 20 mil candidatos e alvo de 770, o sorteio puro levaria ~4% de cada tema.
    Com as cotas, os temas básicos e os raros têm o seu mínimo garantido."""
    fen, lances, _, _ = CONHECIDOS["0000H"]
    comuns = [linha_csv(f"F{n}", fen, lances, 1300, "fork short") for n in range(20_000)]
    cravadas = [linha_csv(f"P{n}", fen, lances, 1300, "pin short") for n in range(60)]
    raros = [linha_csv(f"R{n}", fen, lances, 1300, "smotheredMate mate") for n in range(2)]
    selecao, escolhidos = selecionar(comuns + cravadas + raros, 7000)
    alvo = selecao.alvos[puzzles.indice_da_faixa(1300)]
    assert alvo == 770 and len(escolhidos) == 770  # só essa faixa tem candidatos
    ids = {p["PuzzleId"] for p in escolhidos}
    assert {"R0", "R1"} <= ids  # cota mínima: 0,2% de 770 = 2
    assert sum(i.startswith("P") for i in ids) >= round(imp.COTAS_TEMAS["pin"] * alvo)  # 7% de 770 = 54


def test_selecao_com_poucos_candidatos_fica_com_todos():
    linhas = linhas_sinteticas(200)
    selecao, escolhidos = selecionar(linhas, 100_000)
    assert len(escolhidos) == selecao.candidatos


def test_cotas_e_temas_basicos_tem_traducao():
    for tema in imp.COTAS_TEMAS:
        assert tema in temas.TEMAS, tema
    for tema in ["mateIn1", "mateIn2", "hangingPiece", "fork", "pin", "skewer", "discoveredAttack",
                 "backRankMate", "endgame"]:
        assert temas.TEMAS[tema]["basico"] and imp.cota_do_tema(tema) >= 0.05
    assert imp.cota_do_tema("short") == 0  # descritivo: sem cota
    assert imp.cota_do_tema("temaNovoDoLichess") == imp.COTA_MINIMA


# ---- Temas e motivos da 2.3 ---------------------------------------------------------------------

def test_temas_ligados_aos_motivos():
    assert temas.temas_do_motivo("pendurada")[0] == "hangingPiece"
    assert temas.temas_do_motivo("garfo") == ["fork"]
    assert temas.temas_do_motivo("cravada") == ["pin"]
    assert temas.temas_do_motivo("espeto") == ["skewer"]
    assert temas.temas_do_motivo("ataque_descoberto") == ["discoveredAttack"]
    assert temas.temas_do_motivo("mate")[:3] == ["mateIn1", "mateIn2", "mateIn3"]
    for motivo in ["pendurada", "troca_ruim", "garfo", "cravada", "espeto", "xeque_descoberto",
                   "ataque_descoberto", "peca_presa", "mate", "promocao", "rei_exposto"]:
        assert temas.temas_do_motivo(motivo), motivo
    assert temas.temas_do_motivo("nao_existe") == []


def test_nomes_dos_temas():
    assert temas.nome_do_tema("fork") == "Garfo"
    assert temas.nome_do_tema("backRankMate") == "Mate do corredor"
    assert temas.nome_do_tema("temaNovo") == "temaNovo"
    assert all(t["grupo"] in temas.GRUPOS and t["descricao"] for t in temas.lista_de_temas())
    assert temas.e_descritivo("short") and not temas.e_descritivo("fork") and not temas.e_descritivo("novo")


# ---- Importação de um arquivo -------------------------------------------------------------------

def test_importar_arquivo_grava_banco(tmp_path, arquivo_zst):
    dados = tmp_path / "dados"
    etapas = []
    resultado = importar(dados, arquivo=arquivo_zst, total=500, progresso=lambda d: etapas.append(d["etapa"]))
    banco = dados / "puzzles.db"
    assert resultado["gravados"] == 500 and resultado["invalidos"] == 0
    assert {"selecionando", "gravando"} <= set(etapas)
    assert arquivo_zst.exists()  # um arquivo dado não é apagado
    assert not (dados / "puzzles.db.tmp").exists()

    conexao = sqlite3.connect(banco)
    assert conexao.execute("PRAGMA user_version").fetchone()[0] == puzzles.VERSAO_FORMATO
    indices = {linha[0] for linha in conexao.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
    assert {"idx_puzzles_rating", "idx_puzzles_temas_puzzle"} <= indices
    # o índice (tema, rating) é a própria chave da tabela puzzles_temas
    plano = " ".join(str(linha) for linha in conexao.execute(
        "EXPLAIN QUERY PLAN SELECT puzzle_id FROM puzzles_temas WHERE tema = 'fork' AND rating BETWEEN 800 AND 1000"))
    assert "USING PRIMARY KEY" in plano or "USING INDEX" in plano
    sem_tema = conexao.execute("SELECT COUNT(*) FROM puzzles WHERE id NOT IN (SELECT puzzle_id FROM puzzles_temas)")
    assert sem_tema.fetchone()[0] == 0
    conexao.close()

    resumo = puzzles.resumo(banco)
    assert resumo["existe"] and resumo["total"] == 500
    assert sum(f["quantidade"] for f in resumo["faixas"]) == 500
    nomes = {t["tema"]: t["nome"] for t in resumo["temas"]}
    assert nomes["fork"] == "Garfo"


def test_puzzles_conhecidos_no_banco(tmp_path, arquivo_zst):
    dados = tmp_path / "dados"
    importar(dados, arquivo=arquivo_zst, total=100_000)  # poucos candidatos: entram todos
    p = puzzles.ler_puzzle(dados / "puzzles.db", "0000H")
    assert p["fen"] == "r4rk1/pp3ppp/8/2bqp2Q/3N4/P2Bn2P/1PPN1P2/R1B2RK1 b - - 0 15"
    assert p["solucao"] == ["d5g2"] and p["lance_adversario"] == "d1h5" and p["cor"] == "pretas"
    assert p["temas"] == ["mate", "mateIn1", "middlegame", "oneMove"]
    assert puzzles.ler_puzzle(dados / "puzzles.db", "nao-existe") is None


def test_colunas_em_outra_ordem(tmp_path):
    cabecalho = list(reversed(CABECALHO))
    linhas = [list(reversed(linha)) for linha in linhas_sinteticas(100)]
    arquivo = tmp_path / "p.csv"
    arquivo.write_text(texto_csv(linhas, cabecalho), encoding="utf-8")
    resultado = importar(tmp_path / "dados", arquivo=arquivo)
    assert resultado["gravados"] == resultado["candidatos"] > 0
    assert puzzles.ler_puzzle(tmp_path / "dados" / "puzzles.db", "0000H")["solucao"] == ["d5g2"]


def test_formato_mudou(tmp_path):
    arquivo = tmp_path / "p.csv.zst"
    arquivo.write_bytes(zst("PuzzleId,FEN,Moves\n1,x,y\n"))
    with pytest.raises(ErroImportacao, match="formato"):
        importar(tmp_path / "dados", arquivo=arquivo)


def test_arquivo_corrompido(tmp_path):
    arquivo = tmp_path / "p.csv.zst"
    arquivo.write_bytes(b"isto nao e zstd" * 100)
    with pytest.raises(ErroImportacao, match="corrompido"):
        importar(tmp_path / "dados", arquivo=arquivo)


def test_cancelar_ao_gravar_mantem_banco_antigo(tmp_path, arquivo_zst):
    dados = tmp_path / "dados"
    importar(dados, arquivo=arquivo_zst, total=100)
    cancelar = threading.Event()

    def progresso(d):
        if d["etapa"] == "gravando":
            cancelar.set()

    with pytest.raises(ImportacaoCancelada):
        importar(dados, arquivo=arquivo_zst, total=4000, progresso=progresso, cancelar=cancelar)
    assert puzzles.resumo(dados / "puzzles.db")["total"] == 100  # o antigo continua inteiro
    assert not (dados / "puzzles.db.tmp").exists()


def test_banco_inexistente_ou_de_outro_formato(tmp_path):
    assert puzzles.resumo(tmp_path / "nao.db") == {"existe": False}
    outro = tmp_path / "outro.db"
    sqlite3.connect(outro).execute("CREATE TABLE x (a)").connection.close()
    assert not puzzles.banco_valido(outro)


# ---- Download (transporte falso) ----------------------------------------------------------------

class FluxoQueCai(httpx.SyncByteStream):
    """Entrega `parte` bytes e depois a conexão "cai"."""

    def __init__(self, conteudo: bytes, parte: int):
        self.conteudo, self.parte = conteudo, parte

    def __iter__(self):
        yield self.conteudo[: self.parte]
        raise httpx.ReadError("conexão caiu")


def servidor_falso(conteudo: bytes, cair_na_primeira=False, pedidos=None):
    estado = {"vezes": 0}

    def responder(pedido: httpx.Request) -> httpx.Response:
        estado["vezes"] += 1
        if pedidos is not None:
            pedidos.append(dict(pedido.headers))
        cabecalhos = {"etag": '"v1"', "last-modified": "Sun, 01 Nov 2026 07:57:40 GMT", "accept-ranges": "bytes"}
        intervalo = pedido.headers.get("range")
        if intervalo and pedido.headers.get("if-range") == '"v1"':
            inicio = int(intervalo.removeprefix("bytes=").rstrip("-"))
            resto = conteudo[inicio:]
            cabecalhos["content-range"] = f"bytes {inicio}-{len(conteudo) - 1}/{len(conteudo)}"
            return httpx.Response(206, headers={**cabecalhos, "content-length": str(len(resto))}, content=resto)
        if cair_na_primeira and estado["vezes"] == 1:
            return httpx.Response(200, headers={**cabecalhos, "content-length": str(len(conteudo))},
                                  stream=FluxoQueCai(conteudo, len(conteudo) // 3))
        return httpx.Response(200, headers={**cabecalhos, "content-length": str(len(conteudo))}, content=conteudo)

    return httpx.MockTransport(responder)


URL_FALSA = "https://exemplo.test/lichess_db_puzzle.csv.zst"


def test_download_continua_de_onde_parou(tmp_path, arquivo_zst):
    conteudo = arquivo_zst.read_bytes()
    pedidos = []
    pasta = tmp_path / "downloads"
    cliente = httpx.Client(transport=servidor_falso(conteudo, cair_na_primeira=True, pedidos=pedidos))
    with pytest.raises(ErroImportacao, match="conexão") as erro:
        baixar(pasta, URL_FALSA, cliente)
    assert "continua de onde parou" in str(erro.value) or "conexão" in str(erro.value)
    arquivos = imp.caminhos_download(pasta)
    assert not arquivos["final"].exists()  # nunca um arquivo final pela metade
    assert arquivos["parcial"].stat().st_size == len(conteudo) // 3

    final = baixar(pasta, URL_FALSA, cliente)
    assert final.read_bytes() == conteudo
    assert not arquivos["parcial"].exists()
    assert pedidos[-1]["range"] == f"bytes={len(conteudo) // 3}-"
    # já completo: não baixa de novo
    vezes = len(pedidos)
    assert baixar(pasta, URL_FALSA, cliente) == final and len(pedidos) == vezes


def test_sem_internet(tmp_path):
    def sem_rede(pedido):
        raise httpx.ConnectError("sem rede")

    cliente = httpx.Client(transport=httpx.MockTransport(sem_rede))
    with pytest.raises(ErroImportacao, match="sem conexão com a internet"):
        importar(tmp_path / "dados", url=URL_FALSA, cliente=cliente)
    assert not (tmp_path / "dados" / "puzzles.db").exists()


def test_erro_http(tmp_path):
    cliente = httpx.Client(transport=httpx.MockTransport(lambda pedido: httpx.Response(503)))
    with pytest.raises(ErroImportacao, match="503"):
        baixar(tmp_path / "downloads", URL_FALSA, cliente)


def test_cancelar_download_e_retomar(tmp_path, arquivo_zst):
    conteudo = arquivo_zst.read_bytes()
    cliente = httpx.Client(transport=servidor_falso(conteudo))
    cancelar = threading.Event()
    with pytest.raises(ImportacaoCancelada):
        importar(tmp_path / "dados", url=URL_FALSA, cliente=cliente, cancelar=cancelar,
                 progresso=lambda d: cancelar.set())
    assert imp.caminhos_download(tmp_path / "dados" / "downloads")["parcial"].exists()

    resultado = importar(tmp_path / "dados", url=URL_FALSA, total=300, cliente=cliente)
    assert resultado["gravados"] == 300
    assert not any((tmp_path / "dados" / "downloads").iterdir())  # o download foi apagado


# ---- API ----------------------------------------------------------------------------------------

def test_api_importacao(tmp_path, arquivo_zst):
    conteudo = arquivo_zst.read_bytes()
    dados = tmp_path / "dados"
    importador = ImportadorPuzzles(dados, url=URL_FALSA, total=400,
                                   cliente=lambda: httpx.Client(transport=servidor_falso(conteudo)))
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", importador=importador)
    with TestClient(app) as cliente:
        antes = cliente.get("/api/puzzles/banco").json()
        assert antes["existe"] is False and antes["importacao"]["estado"] == "nenhuma"
        assert antes["download_mb"] == imp.TAMANHO_APROXIMADO_MB
        cliente.post("/api/puzzles/importar")
        importador.esperar(30)
        depois = cliente.get("/api/puzzles/banco").json()
        assert depois["existe"] is True and depois["total"] == 400
        assert depois["importacao"]["estado"] == "concluida"
        assert "400 puzzles" in depois["importacao"]["mensagem"]
        assert len(depois["faixas"]) == len(puzzles.FAIXAS)

        lista = cliente.get("/api/puzzles/temas").json()
        assert lista["grupos"]["mate"] == "Xeque-mate"
        fork = next(t for t in lista["temas"] if t["tema"] == "fork")
        assert fork["nome"] == "Garfo" and fork["motivos"] == ["garfo"]


def test_api_importacao_sem_internet(tmp_path):
    def sem_rede(pedido):
        raise httpx.ConnectError("sem rede")

    dados = tmp_path / "dados"
    importador = ImportadorPuzzles(dados, url=URL_FALSA,
                                   cliente=lambda: httpx.Client(transport=httpx.MockTransport(sem_rede)))
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", importador=importador)
    with TestClient(app) as cliente:
        cliente.post("/api/puzzles/importar")
        importador.esperar(10)
        situacao = cliente.get("/api/puzzles/banco").json()
    assert situacao["existe"] is False
    assert situacao["importacao"]["estado"] == "erro"
    assert "internet" in situacao["importacao"]["mensagem"]
