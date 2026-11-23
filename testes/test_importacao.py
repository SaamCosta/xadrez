"""Importar partidas do Lichess e do Chess.com (subfase 5.3).

Nada vai para a internet: os dois sites são um transporte HTTP falso (httpx.MockTransport) que responde no
formato real das APIs (conferido em 22/11/2026): o NDJSON do Lichess (`/api/games/user/{usuario}` com
`pgnInJson`) e, no Chess.com, a lista de arquivos mensais e cada mês (`/pub/player/{usuario}/games/...`).
"""

import io
import json
import time
from datetime import datetime, timezone
from pathlib import Path

import chess
import chess.pgn
import httpx
import pytest
from fastapi.testclient import TestClient

from app.servidor import importacao_partidas as ip
from app.servidor import motivos as mo
from app.servidor.caminhos import STOCKFISH
from app.servidor.explicacoes_ia import dados_do_lance, dados_do_resumo, descricao_adversario
from app.servidor.main import criar_app
from app.servidor.partidas import Partidas, lados_da_partida

USUARIO = "Aluno_123"
INICIAL = chess.STARTING_FEN

# ---- Partidas no formato dos sites ------------------------------------------------------------------


def _lances_pgn(sans: list[str], fen: str | None = None) -> str:
    board = chess.Board(fen) if fen else chess.Board()
    jogo = chess.pgn.Game()
    if fen:
        jogo.setup(board)
    no = jogo
    for san in sans:
        no = no.add_variation(board.parse_san(san))
        board.push(no.move)
    exportador = chess.pgn.StringExporter(headers=False, variations=False, comments=False)
    return jogo.accept(exportador).rsplit(" ", 1)[0]  # sem o resultado (vem das tags)


def pgn(tags: dict, sans: list[str], resultado: str, fen: str | None = None) -> str:
    cabecalho = "".join(f'[{k} "{v}"]\n' for k, v in tags.items())
    return f"{cabecalho}\n{_lances_pgn(sans, fen)} {resultado}\n\n\n"


def jogo_lichess(id_, branco, preto, sans, status, vencedor=None, *, criada=1792001046539, variante="standard",
                 velocidade="blitz", relogio=(180, 2), fen=None, ai_branco=None, ai_preto=None,
                 rating_branco=1500, rating_preto=1520):
    resultado = {"white": "1-0", "black": "0-1"}.get(vencedor, "1/2-1/2")

    def jogador(nome, rating, ai):
        if ai:
            return {"aiLevel": ai}
        return {"user": {"name": nome, "id": nome.lower()}, "rating": rating, "ratingDiff": 5}

    tags = {"Event": f"rated {velocidade} game", "Site": f"https://lichess.org/{id_}", "Date": "2026.10.14",
            "Round": "-", "White": branco, "Black": preto, "Result": resultado, "GameId": id_,
            "UTCDate": "2026.10.14", "UTCTime": "18:04:06", "WhiteElo": str(rating_branco),
            "BlackElo": str(rating_preto),
            "Variant": {"standard": "Standard", "chess960": "Chess960", "fromPosition": "From Position"}[variante],
            "TimeControl": f"{relogio[0]}+{relogio[1]}" if relogio else "-", "Termination": "Normal"}
    if fen:
        tags.update(FEN=fen, SetUp="1")
    dados = {"id": id_, "rated": True, "variant": variante, "speed": velocidade, "perf": velocidade,
             "createdAt": criada, "lastMoveAt": criada + 300_000, "status": status, "source": "pool",
             "players": {"white": jogador(branco, rating_branco, ai_branco),
                         "black": jogador(preto, rating_preto, ai_preto)},
             "moves": " ".join(sans), "pgn": pgn(tags, sans, resultado, fen) if sans else
             "".join(f'[{k} "{v}"]\n' for k, v in tags.items()) + f"\n{resultado}\n\n\n"}
    if vencedor:
        dados["winner"] = vencedor
    if relogio:
        dados["clock"] = {"initial": relogio[0], "increment": relogio[1], "totalTime": relogio[0] + 40 * relogio[1]}
    else:
        dados["daysPerTurn"] = 3
    if fen:
        dados["initialFen"] = fen
    return dados


def jogo_chesscom(uuid, branco, preto, sans, res_branco, res_preto, *, fim=1795317956, regras="chess",
                  classe="blitz", controle="180+2", fen=None, rating_branco=1400, rating_preto=1450):
    resultado = "1-0" if res_branco == "win" else "0-1" if res_preto == "win" else "1/2-1/2"
    data = datetime.fromtimestamp(fim - 600, tz=timezone.utc)
    tags = {"Event": "Live Chess", "Site": "Chess.com", "Date": data.strftime("%Y.%m.%d"), "Round": "-",
            "White": branco, "Black": preto, "Result": resultado}
    if regras == "chess960":
        tags.update(Variant="Chess960", SetUp="1", FEN=fen)
    elif fen:
        tags.update(SetUp="1", FEN=fen)
    tags.update({"CurrentPosition": "x", "Timezone": "UTC", "UTCDate": data.strftime("%Y.%m.%d"),
                 "UTCTime": data.strftime("%H:%M:%S"), "WhiteElo": str(rating_branco),
                 "BlackElo": str(rating_preto), "TimeControl": controle, "Termination": f"{branco} won",
                 "Link": f"https://www.chess.com/game/live/{uuid}"})
    texto = pgn(tags, sans, resultado, fen if regras == "chess" else None) if regras != "chess960" else (
        "".join(f'[{k} "{v}"]\n' for k, v in tags.items()) + f"\n1. g3 g6 {resultado}\n\n")
    return {"url": f"https://www.chess.com/game/live/{uuid}", "pgn": texto, "time_control": controle,
            "end_time": fim, "rated": True, "tcn": "mC0Kgv5Q", "uuid": uuid,
            "initial_setup": fen or INICIAL, "fen": "x", "time_class": classe, "rules": regras,
            "white": {"rating": rating_branco, "result": res_branco, "@id": f"https://api.chess.com/pub/player/{branco.lower()}",
                      "username": branco, "uuid": "u1"},
            "black": {"rating": rating_preto, "result": res_preto, "@id": f"https://api.chess.com/pub/player/{preto.lower()}",
                      "username": preto, "uuid": "u2"},
            "eco": "https://www.chess.com/openings/Kings-Pawn-Opening"}


MATE_PASTOR = ["e4", "e5", "Bc4", "Nc6", "Qh5", "Nf6", "Qxf7#"]
DAMA_ENTREGUE = ["e4", "e5", "Nf3", "Qh4", "Nxh4"]  # o adversário (pretas) entrega a dama
REPETICAO = ["Nf3", "Nf6", "Ng1", "Ng8", "Nf3", "Nf6", "Ng1", "Ng8"]
FEN_FINAL = "8/8/4k3/8/8/4K3/4P3/8 w - - 0 1"


def partidas_lichess():
    return [
        jogo_lichess("aaaa1111", USUARIO, "Rival", MATE_PASTOR, "mate", "white", criada=1792001000000),
        jogo_lichess("aaaa2222", "Outro", USUARIO, DAMA_ENTREGUE[:4] + ["d4"], "resign", "white",
                     criada=1792002000000, velocidade="rapid", relogio=(600, 0)),
        jogo_lichess("aaaa3333", USUARIO, "Rival", ["e4"], "aborted", criada=1792003000000),
        jogo_lichess("aaaa4444", USUARIO, "Rival", ["g3", "g6"], "mate", "white", criada=1792004000000,
                     variante="chess960", fen="rkbnrnqb/pppppppp/8/8/8/8/PPPPPPPP/RKBNRNQB w KQkq - 0 1"),
        jogo_lichess("aaaa5555", USUARIO, "Rival", ["Kd3", "Kd5", "e4+", "Ke5"], "draw", criada=1792005000000,
                     variante="fromPosition", fen=FEN_FINAL, velocidade="correspondence", relogio=None),
        jogo_lichess("aaaa6666", USUARIO, "?", REPETICAO, "draw", criada=1792006000000, ai_preto=3),
    ]


def mes_chesscom():
    return {"games": [
        jogo_chesscom("c-1", USUARIO.lower(), "Fulano", DAMA_ENTREGUE, "win", "resigned", fim=1795300000),
        jogo_chesscom("c-2", "Beltrano", USUARIO, MATE_PASTOR, "win", "checkmated", fim=1795310000,
                      classe="daily", controle="1/86400"),
        jogo_chesscom("c-3", USUARIO, "Fulano", [], "win", "resigned", fim=1795311000, regras="chess960",
                      fen="rkqnrnbb/pppppppp/8/8/8/8/PPPPPPPP/RKQNRNBB w KQkq - 0 1"),
        jogo_chesscom("c-4", USUARIO, "Fulano", ["e4", "e5"], "agreed", "agreed", fim=1795312000, regras="crazyhouse"),
        jogo_chesscom("c-5", USUARIO, "Fulano", ["e4", "e5", "Nf3"], "agreed", "agreed", fim=1795313000,
                      classe="rapid", controle="600"),
        jogo_chesscom("c-6", USUARIO, "Fulano", ["Kd3", "Kd5"], "abandoned", "win", fim=1795314000, fen=FEN_FINAL,
                      classe="bullet", controle="60"),
    ]}


class Sites:
    """Os dois sites falsos. Cada pedido fica em `pedidos`; dá para trocar a resposta de cada site."""

    def __init__(self):
        self.lichess = partidas_lichess()
        self.meses = {"2026/10": {"games": []}, "2026/11": mes_chesscom()}
        self.erro: dict[str, object] = {}  # site -> status HTTP ou exceção
        self.pedidos: list[httpx.Request] = []

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        self.pedidos.append(pedido)
        site = "lichess" if pedido.url.host == "lichess.org" else "chesscom"
        erro = self.erro.get(site)
        if isinstance(erro, Exception):
            raise erro
        if erro:
            return httpx.Response(erro, text="<html>erro</html>", headers={"content-type": "text/html"})
        caminho = pedido.url.path
        if site == "lichess":
            usuario = caminho.rsplit("/", 1)[1].lower()
            if usuario != USUARIO.lower():
                return httpx.Response(404, json={"error": "Not found"})
            desde = int(pedido.url.params.get("since", 0))
            maximo = int(pedido.url.params.get("max", 10_000))
            jogos = [j for j in self.lichess if j["createdAt"] >= desde]
            jogos.sort(key=lambda j: j["createdAt"], reverse=pedido.url.params.get("sort") != "dateAsc")
            corpo = "".join(json.dumps(j) + "\n" for j in jogos[:maximo])
            return httpx.Response(200, content=corpo.encode(), headers={"content-type": "application/x-ndjson"})
        partes = caminho.strip("/").split("/")  # pub/player/{usuario}/games/archives | pub/player/{u}/games/AAAA/MM
        if partes[2] != USUARIO.lower():
            return httpx.Response(404, json={"code": 0, "message": f"User \"{partes[2]}\" not found."})
        if partes[-1] == "archives":
            return httpx.Response(200, json={"archives": [f"https://api.chess.com/pub/player/{partes[2]}/games/{m}"
                                                          for m in sorted(self.meses)]})
        return httpx.Response(200, json=self.meses.get(f"{partes[-2]}/{partes[-1]}", {"games": []}))

    def transporte(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)


def config(pasta: Path, lichess=USUARIO, chesscom=USUARIO, **analise) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "config.json"
    dados = {"importacao": {"lichess": {"usuario": lichess}, "chesscom": {"usuario": chesscom}},
             "analise": {"automatica": False, **analise}}
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    return arquivo


def importar(partidas, arquivo, sites, **kwargs):
    importador = ip.ImportadorPartidas(partidas, arquivo, transporte=sites.transporte(), **kwargs)
    importador.iniciar()
    importador.esperar(30)
    return importador.situacao()


def por_site(situacao):
    return {s["site"]: s for s in situacao["sites"]}


# ---- Leitura de cada partida ------------------------------------------------------------------


def test_le_partida_do_lichess():
    r = ip.ler_partida_lichess(partidas_lichess()[0], USUARIO)
    assert r["origem"] == "lichess" and r["id_externo"] == "aaaa1111"
    assert r["cor_jogador"] == "brancas" and r["resultado"] == "1-0" and r["motivo_fim"] == "xeque-mate"
    assert (r["tempo_base_s"], r["incremento_s"], r["ritmo"]) == (180, 2, "blitz")
    assert r["adversario"] == "Rival" and r["adversario_rating"] == 1520 and r["jogador_rating"] == 1500
    assert r["link"] == "https://lichess.org/aaaa1111" and r["lances"] == 7 and r["fen_inicial"] == INICIAL
    assert r["iniciada_em"] == datetime.fromtimestamp(1792001000).isoformat(timespec="seconds")
    preta = ip.ler_partida_lichess(partidas_lichess()[1], USUARIO.upper())  # o nome vale sem diferenciar maiúsculas
    assert preta["cor_jogador"] == "pretas" and preta["resultado"] == "1-0" and preta["motivo_fim"] == "desistência"
    assert preta["link"].endswith("/black") and preta["ritmo"] == "rapid" and preta["tempo_base_s"] == 600


def test_lichess_ignora_o_que_nao_serve():
    jogos = partidas_lichess()
    assert ip.ler_partida_lichess(jogos[2], USUARIO) == ip.Ignorada(ip.IGNORADA_NAO_TERMINOU)  # abortada
    assert ip.ler_partida_lichess(jogos[3], USUARIO) == ip.Ignorada(ip.IGNORADA_VARIANTE)  # Chess960
    assert ip.ler_partida_lichess(jogos[0], "outra_pessoa") == ip.Ignorada(ip.IGNORADA_NAO_E_SUA)
    sem_lances = jogo_lichess("x", USUARIO, "Rival", ["e4"], "resign", "black")
    assert ip.ler_partida_lichess(sem_lances, USUARIO) == ip.Ignorada(ip.IGNORADA_SEM_LANCES)
    estragada = dict(jogos[0], pgn='[Event "x"]\n\n1. e4 e5 2. Ke3 Ke6 1-0\n')
    assert ip.ler_partida_lichess(estragada, USUARIO) == ip.Ignorada(ip.IGNORADA_ILEGIVEL)
    invalida = jogo_lichess("y", USUARIO, "Rival", [], "draw", fen="8/8/8/8/8/8/8/8 w - - 0 1", variante="fromPosition")
    invalida["pgn"] = '[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n[SetUp "1"]\n\n1/2-1/2\n'
    assert ip.ler_partida_lichess(invalida, USUARIO) == ip.Ignorada(ip.IGNORADA_POSICAO)


def test_lichess_com_posicao_inicial_e_contra_o_computador_do_site():
    jogos = partidas_lichess()
    r = ip.ler_partida_lichess(jogos[4], USUARIO)  # PGN com [FEN] e [SetUp]: começou de uma posição
    assert r["fen_inicial"] == chess.Board(FEN_FINAL).fen() and r["lances"] == 4
    assert r["resultado"] == "1/2-1/2" and r["motivo_fim"] == "empate combinado"
    assert r["tempo_base_s"] is None and r["ritmo"] == "correspondence"
    ia = ip.ler_partida_lichess(jogos[5], USUARIO)
    assert ia["adversario"] == "Computador do Lichess (nível 3)" and ia["adversario_rating"] is None
    assert ia["motivo_fim"] == "repetição"  # o Lichess só diz "draw": as regras dizem qual


def test_le_partidas_do_chesscom():
    jogos = mes_chesscom()["games"]
    r = ip.ler_partida_chesscom(jogos[0], USUARIO)
    assert r["origem"] == "chesscom" and r["id_externo"] == "c-1" and r["cor_jogador"] == "brancas"
    assert r["resultado"] == "1-0" and r["motivo_fim"] == "desistência" and r["adversario"] == "Fulano"
    assert (r["tempo_base_s"], r["incremento_s"], r["ritmo"]) == (180, 2, "blitz")
    assert r["link"] == "https://www.chess.com/game/live/c-1" and r["jogador_rating"] == 1400
    assert r["terminada_em"] == datetime.fromtimestamp(1795300000).isoformat(timespec="seconds")
    diaria = ip.ler_partida_chesscom(jogos[1], USUARIO)
    assert diaria["cor_jogador"] == "pretas" and diaria["resultado"] == "1-0" and diaria["motivo_fim"] == "xeque-mate"
    assert diaria["tempo_base_s"] is None and diaria["ritmo"] == "daily"
    assert ip.ler_partida_chesscom(jogos[2], USUARIO) == ip.Ignorada(ip.IGNORADA_VARIANTE)  # chess960
    assert ip.ler_partida_chesscom(jogos[3], USUARIO) == ip.Ignorada(ip.IGNORADA_VARIANTE)  # crazyhouse
    empate = ip.ler_partida_chesscom(jogos[4], USUARIO)
    assert empate["resultado"] == "1/2-1/2" and empate["motivo_fim"] == "empate combinado"
    assert (empate["tempo_base_s"], empate["incremento_s"]) == (600, 0)
    abandono = ip.ler_partida_chesscom(jogos[5], USUARIO)  # PGN com FEN inicial e o usuário abandonou
    assert abandono["resultado"] == "0-1" and abandono["motivo_fim"] == "abandono"
    assert abandono["fen_inicial"] == chess.Board(FEN_FINAL).fen()


def test_usuario_valido():
    assert ip.validar_usuario("  @Aluno_123 ") == "Aluno_123"
    assert ip.validar_usuario("") == ""
    for ruim in ("a", "nome com espaço", "../etc", "x" * 31, "nome?max=1"):
        with pytest.raises(ValueError):
            ip.validar_usuario(ruim)


# ---- Importar ------------------------------------------------------------------------------------


def test_importa_os_dois_sites_e_nao_duplica(tmp_path):
    arquivo = config(tmp_path)
    partidas = Partidas(tmp_path / "x.db")
    sites = Sites()
    situacao = importar(partidas, arquivo, sites)
    assert situacao["estado"] == "concluida"
    li, cc = por_site(situacao)["lichess"], por_site(situacao)["chesscom"]
    assert (li["lidas"], li["novas"], li["ignoradas"]) == (6, 4, 2)
    assert li["motivos_ignoradas"] == {"não terminou": 1, "variante": 1}
    assert (cc["lidas"], cc["novas"], cc["ignoradas"]) == (6, 4, 2)
    assert {p["origem"] for p in partidas.listar()} == {"lichess", "chesscom"}
    assert len(partidas.listar(origem="lichess")) == 4 and len(partidas.listar(origem="chesscom")) == 4
    assert partidas.listar(origem="app") == []
    # O primeiro pedido ao Lichess traz as mais recentes (sem `since`); o desde fica gravado
    primeiro = next(p for p in sites.pedidos if p.url.host == "lichess.org")
    assert "since" not in primeiro.url.params and primeiro.url.params["max"] == str(ip.PRIMEIRA_VEZ)
    assert primeiro.headers["accept"] == "application/x-ndjson"
    assert primeiro.headers["user-agent"].startswith("Xadrez/") and USUARIO not in primeiro.headers["user-agent"]
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))["importacao"]
    assert gravado["lichess"]["desde"] == 1792006000000 and gravado["chesscom"]["desde"] == 1795314000
    assert gravado["lichess"]["ultima_em"] and gravado["chesscom"]["ultima_em"]

    # De novo, sem nada novo: nada lido, nada repetido
    sites.pedidos.clear()
    situacao = importar(partidas, arquivo, sites)
    li = por_site(situacao)["lichess"]
    assert (li["lidas"], li["novas"]) == (0, 0) and por_site(situacao)["chesscom"]["novas"] == 0
    pedido = next(p for p in sites.pedidos if p.url.host == "lichess.org")
    assert pedido.url.params["since"] == "1792006000001" and pedido.url.params["sort"] == "dateAsc"
    assert len(partidas.listar()) == 8

    # Mesmo se o site mandar de novo partidas já importadas (o desde foi apagado), nada se repete
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    dados["importacao"]["lichess"]["desde"] = None
    arquivo.write_text(json.dumps(dados), encoding="utf-8")
    li = por_site(importar(partidas, arquivo, sites))["lichess"]
    assert (li["novas"], li["repetidas"]) == (0, 4)
    assert len(partidas.listar()) == 8


def test_importa_so_as_novas(tmp_path):
    arquivo = config(tmp_path)
    partidas = Partidas(tmp_path / "x.db")
    sites = Sites()
    importar(partidas, arquivo, sites)
    sites.lichess.append(jogo_lichess("bbbb7777", USUARIO, "Novo", DAMA_ENTREGUE, "resign", "white",
                                      criada=1792009000000))
    sites.meses["2026/12"] = {"games": [
        jogo_chesscom("c-7", USUARIO, "Novo", MATE_PASTOR, "win", "checkmated", fim=1796000000)]}
    situacao = importar(partidas, arquivo, sites)
    assert (por_site(situacao)["lichess"]["novas"], por_site(situacao)["lichess"]["lidas"]) == (1, 1)
    assert (por_site(situacao)["chesscom"]["novas"], por_site(situacao)["chesscom"]["lidas"]) == (1, 1)
    # Do Chess.com, só os meses a partir da última importação foram pedidos
    meses = [p.url.path for p in sites.pedidos if p.url.host == "api.chess.com"]
    assert "/pub/player/aluno_123/games/2026/10" not in meses[-3:]
    assert len(partidas.listar()) == 10
    assert partidas.listar(origem="lichess")[0]["adversario"]["nome"] == "Novo"
    assert partidas.listar(origem="chesscom")[0]["adversario"]["nome"] == "Novo"


def test_maximo_por_clique(tmp_path, monkeypatch):
    monkeypatch.setattr(ip, "MAXIMO_POR_VEZ", 2)
    arquivo = config(tmp_path, chesscom="")
    partidas = Partidas(tmp_path / "x.db")
    sites = Sites()
    sites.lichess = sites.lichess[:1]
    importar(partidas, arquivo, sites)
    for n in range(5):
        sites.lichess.append(jogo_lichess(f"n{n}", USUARIO, "Rival", MATE_PASTOR, "mate", "white",
                                          criada=1793000000000 + n))
    li = por_site(importar(partidas, arquivo, sites))["lichess"]
    assert (li["novas"], li["mais"]) == (2, True)
    li = por_site(importar(partidas, arquivo, sites))["lichess"]
    assert (li["novas"], li["mais"]) == (2, True)
    li = por_site(importar(partidas, arquivo, sites))["lichess"]
    assert (li["novas"], li["mais"]) == (1, False)
    assert len(partidas.listar()) == 6


@pytest.mark.parametrize("erro, trecho", [
    (404, None),
    (429, "esperar um pouco"),
    (503, "fora do ar"),
    (httpx.ConnectError("sem rede"), "Sem conexão"),
    (httpx.ReadTimeout("demorou"), "demorou demais"),
])
def test_erros_viram_mensagens_amigaveis(tmp_path, erro, trecho):
    arquivo = config(tmp_path)
    partidas = Partidas(tmp_path / "x.db")
    sites = Sites()
    if erro == 404:
        arquivo = config(tmp_path, lichess="ninguem_aqui", chesscom="ninguem_aqui")
        trecho = 'não encontrou o usuário "ninguem_aqui"'
    else:
        sites.erro = {"lichess": erro, "chesscom": erro}
    situacao = importar(partidas, arquivo, sites)
    assert situacao["estado"] == "erro"
    for site in ("lichess", "chesscom"):
        assert por_site(situacao)[site]["estado"] == "erro"
        assert trecho in por_site(situacao)[site]["mensagem"]
    assert partidas.listar() == []
    gravado = json.loads(arquivo.read_text(encoding="utf-8"))["importacao"]
    assert gravado["lichess"]["desde"] is None and gravado["lichess"]["ultima_em"] is None
    # Um pedido só por site: no 429 o app não insiste
    assert len([p for p in sites.pedidos if p.url.host == "lichess.org"]) == 1


def test_um_site_fora_do_ar_nao_para_o_outro(tmp_path):
    arquivo = config(tmp_path)
    partidas = Partidas(tmp_path / "x.db")
    sites = Sites()
    sites.erro = {"lichess": 429}
    situacao = importar(partidas, arquivo, sites)
    assert situacao["estado"] == "concluida"
    assert por_site(situacao)["lichess"]["estado"] == "erro" and por_site(situacao)["chesscom"]["novas"] == 4


def test_sem_usuario_e_cancelar(tmp_path):
    arquivo = config(tmp_path, lichess="", chesscom="")
    partidas = Partidas(tmp_path / "x.db")
    importador = ip.ImportadorPartidas(partidas, arquivo, transporte=Sites().transporte())
    situacao = importador.iniciar()
    assert situacao["estado"] == "erro" and "Configurações" in situacao["sites"][0]["mensagem"]

    # Cancelar no meio: a primeira importação fica para a próxima vez (nada de desde), sem repetir o que entrou
    arquivo = config(tmp_path, chesscom="")
    sites = Sites()
    importador = ip.ImportadorPartidas(partidas, arquivo, transporte=sites.transporte())
    original = ip.ler_partida_lichess

    def devagar(jogo, usuario):
        if jogo["id"] == "aaaa5555":
            importador.cancelar()
        return original(jogo, usuario)
    ip.ler_partida_lichess = devagar
    try:
        importador.iniciar()
        importador.esperar(10)
    finally:
        ip.ler_partida_lichess = original
    situacao = importador.situacao()
    assert situacao["estado"] == "cancelada" and por_site(situacao)["lichess"]["estado"] == "cancelada"
    assert json.loads(arquivo.read_text(encoding="utf-8"))["importacao"]["lichess"]["desde"] is None
    entraram = len(partidas.listar())
    assert 0 < entraram < 4
    li = por_site(importar(partidas, arquivo, sites))["lichess"]
    assert li["novas"] + li["repetidas"] == 4 and len(partidas.listar()) == 4


# ---- Partidas importadas nas telas (API) ------------------------------------------------------------


def abrir_app(pasta, sites, abertos=None, **analise):
    config(pasta, **analise)
    return TestClient(criar_app(dados=pasta, pensar=False, transporte_importacao=sites.transporte(),
                                abrir_no_navegador=(abertos.append if abertos is not None else None)))


def esperar_importacao(cliente):
    fim = time.monotonic() + 30
    while time.monotonic() < fim:
        situacao = cliente.get("/api/importacao").json()
        if situacao["estado"] != "importando":
            return situacao
        time.sleep(0.05)
    raise AssertionError("a importação não terminou")


def test_api_de_contas_importacao_e_partidas(tmp_path):
    abertos: list[str] = []
    with abrir_app(tmp_path / "dados", Sites(), abertos) as c:
        assert c.get("/api/config").json()["importacao"]["lichess"]["usuario"] == USUARIO
        r = c.post("/api/config/importacao", json={"lichess": "nome com espaço"})
        assert r.status_code == 400 and "não parece certo" in r.json()["erro"]
        assert c.post("/api/config/importacao", json={"chesscom": ""}).json()["contas"]["chesscom"]["usuario"] == ""
        assert c.post("/api/importacao", json={"sites": ["outro"]}).status_code == 400
        assert c.post("/api/importacao").json()["estado"] in ("importando", "concluida")
        situacao = esperar_importacao(c)
        assert [s["site"] for s in situacao["sites"]] == ["lichess"] and situacao["sites"][0]["novas"] == 4
        assert situacao["contas"]["lichess"]["ja_importou"] is True

        lista = c.get("/api/partidas?origem=lichess").json()["partidas"]
        assert len(lista) == 4 and c.get("/api/partidas?origem=chesscom").json()["partidas"] == []
        assert c.get("/api/partidas?nivel=1").json()["partidas"] == []  # o nível só existe nas partidas do app
        assert c.get("/api/partidas?origem=xyz").status_code == 400
        p = next(x for x in lista if x["adversario"]["nome"] == "Outro")
        assert p["nivel"] is None and p["modo"] == "importada" and p["vencedor"] == "computador"
        assert p["adversario"] == {"humano": True, "nome": "Outro", "rating": 1500, "jogador_rating": 1520,
                                   "site": "Lichess", "link": "https://lichess.org/aaaa2222/black",
                                   "ritmo": "rapid", "conta": USUARIO, "de_outros": False}
        assert p["relogio"] == "10+0" and p["cor_jogador"] == "pretas"

        estado = c.get(f"/api/partidas/{p['id']}").json()
        assert estado["origem"] == "lichess" and estado["nivel"] is None
        assert estado["fim"]["titulo"] == "O adversário venceu" and estado["fim"]["texto"] == "Você desistiu."
        assert estado["ajudas"]["ativas"] is False and len(estado["lances"]) == 5
        assert c.get(f"/api/partidas/{p['id']}/pgn").json()["pgn"].startswith('[Event "rated rapid game"]')
        assert c.post(f"/api/partidas/{p['id']}/lance", json={"uci": "e2e4"}).status_code == 409
        assert c.post(f"/api/partidas/{p['id']}/desistir").status_code == 409

        assert c.post(f"/api/partidas/{p['id']}/abrir-link").json()["ok"] is True
        assert abertos == ["https://lichess.org/aaaa2222/black"]
        posicao = next(x for x in lista if x["adversario"]["nome"] == "Rival" and x["lances"] == 2)
        assert c.get(f"/api/partidas/{posicao['id']}").json()["fen_inicial"] == chess.Board(FEN_FINAL).fen()

        # Partidas do app continuam iguais; o "Continuar partida em andamento?" só olha as do app
        pid = c.post("/api/partidas", json={"nivel": 2, "cor": "brancas", "modo": "treino"}).json()["id"]
        c.post(f"/api/partidas/{pid}/lance", json={"uci": "e2e4"})
        assert c.get("/api/partidas/em-andamento").json()["partida"]["id"] == pid
        app = c.get("/api/partidas?origem=app").json()["partidas"]
        assert len(app) == 1 and app[0]["adversario"]["humano"] is False and app[0]["nivel"]["numero"] == 2
        assert c.post(f"/api/partidas/{pid}/abrir-link").status_code == 404
        assert len(c.get("/api/partidas").json()["partidas"]) == 5


def test_frases_e_ia_dizem_o_adversario():
    motivos = [{"lance": "jogado", "tipo": "pendurada", "como": "foi_para", "sem_defesa": True, "casa": "h4",
                "peca": "dama", "atacante": {"peca": "cavalo", "casa": "f3"}, "san": "Nxh4"}]
    assert "o computador podia capturá-la" in mo.frase(motivos, "capivarada", voce_jogou=True)
    assert "o adversário podia capturá-la" in mo.frase(motivos, "capivarada", voce_jogou=True, adversario="o adversário")
    assert mo.frase(motivos, "capivarada", voce_jogou=False, adversario="o adversário").startswith("O adversário levou")
    rei = [{"lance": "jogado", "tipo": "rei_exposto", "coluna": "e"}]
    assert mo.frase(rei, "erro", voce_jogou=False, adversario="o adversário").startswith("O rei do adversário")
    lados = {"humano": True, "origem": "chesscom", "ritmo": "blitz", "tempo_base_s": 180, "incremento_s": 2,
             "jogador_rating": 1400, "adversario_rating": 1450}
    texto = descricao_adversario(lados)
    assert texto == ("contra outra pessoa, numa partida jogada no Chess.com (ritmo blitz 3+2; rating do aluno 1400;"
                     " rating do adversário 1450)")
    assert descricao_adversario({"humano": False, "nivel": 3}) == "contra o computador no nível 3 (de 1 a 8)"


@pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")
def test_analise_e_revisao_de_uma_importada(tmp_path):
    sites = Sites()
    sites.meses = {"2026/11": {"games": [mes_chesscom()["games"][0]]}}  # 4.Qh4?? do adversário
    with abrir_app(tmp_path / "dados", sites, lichess="", automatica=True, profundidade=8) as c:
        c.post("/api/importacao")
        assert esperar_importacao(c)["sites"][0]["novas"] == 1
        pid = c.get("/api/partidas").json()["partidas"][0]["id"]
        # A análise automática vale para as importadas (só as ANALISAR_AO_IMPORTAR mais recentes de cada vez)
        fim = time.monotonic() + 60
        while (corpo := c.get(f"/api/partidas/{pid}/analise").json())["estado"] != "concluida":
            assert time.monotonic() < fim and corpo["estado"] in ("na_fila", "analisando"), corpo
            time.sleep(0.1)
        lances = corpo["analise"]["lances"]
        assert len(lances) == 5 and lances[3]["classificacao"] == "capivarada" and lances[3]["cor"] == "pretas"
        assert lances[3]["explicacao"].startswith("O adversário levou a dama para h4")
        assert "computador" not in lances[3]["explicacao"]
        assert c.get("/api/partidas").json()["partidas"][0]["precisao"] is not None

        # "Tentar de novo" e os DADOS da IA da partida importada
        assert c.post(f"/api/partidas/{pid}/analise/tentativa", json={"ply": 5, "uci": "f3h4"}).json()["melhor"]
        partidas = c.app.state.partidas
        linha = partidas.consultar("SELECT * FROM partidas WHERE id = ?", (pid,))[0]
        lados = lados_da_partida(linha)
        assert lados["humano"] and lados["adversario"] == "o adversário"
        linhas = partidas.consultar("SELECT * FROM analises_lances WHERE partida_id = ? ORDER BY ply", (pid,))
        motivos = [mo.de_json(l["motivos"]) for l in linhas]
        lance = dados_do_lance(linhas, 3, motivos[3], lados["cor"], lados)["mensagens"][1]["content"]
        assert "o adversário do aluno (uma pessoa)" in lance and "computador, adversário" not in lance
        resumo = dados_do_resumo(linha, linhas, motivos, lados["cor"], {"brancas": 90}, lados)["mensagens"][1]["content"]
        assert "contra outra pessoa, numa partida jogada no Chess.com" in resumo and "nível" not in resumo
        assert "Fulano" not in resumo and USUARIO.lower() not in resumo.lower()  # nomes não vão para a IA
        # O chat: a descrição da partida também fala do adversário (sem chamar a IA nem o motor)
        board = chess.Board()
        posicoes = [board.copy()]
        lances_partida = []
        for san in DAMA_ENTREGUE:
            lances_partida.append(board.parse_san(san))
            board.push(lances_partida[-1])
            posicoes.append(board.copy())
        descricao, _ = c.app.state.chat._descricao_partida(linha, pid, 4, False, posicoes, lances_partida,
                                                           lados["cor"], lados)
        assert "contra outra pessoa" in descricao[0] and "(do adversário)" in descricao[1]
        # O resumo automático (sem IA) também
        r = c.post(f"/api/partidas/{pid}/ia/resumo").json()
        assert r["origem"] == "automatica" and "computador" not in r["texto"]
