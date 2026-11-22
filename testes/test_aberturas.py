"""Treino de aberturas (4.3): validação do repertório, Praticar (acertar, sair da linha, "não lembro"),
a repetição espaçada por posição (1, 3, 7, 14 dias), as estrelas e a API. Usa um repertório pequeno
escrito aqui, numa pasta temporária (o conteúdo de verdade é conferido em test_aberturas_conteudo.py)."""

import copy
import json
import random
from datetime import datetime, timedelta

import chess
import pytest
from fastapi.testclient import TestClient

from app.servidor import aberturas
from app.servidor.main import criar_app
from app.servidor.partidas import ErroPartida
from app.servidor.progresso_aberturas import ProgressoAberturas, proximo_intervalo
from app.servidor.treino_aberturas import TreinoAberturas, estrelas_da_abertura

BRANCA = {
    "id": "branca", "titulo": "Abertura de teste", "cor": "brancas", "lances": "1.e4", "resumo": "Resumo.",
    "plano": "Plano **curto**.",
    "linhas": [
        {"nome": "Italiana", "resumo": "A principal.", "lances": "e4 e5 Nf3 Nc6 Bc4"},
        {"nome": "Siciliana", "resumo": "Outra.", "lances": "e4 c5 Nf3 d6 d4"},
    ],
    "duvidosos": ["e4 c5"],
    "em_vez_de": {"e4 e5 Nf3 Nc6": [{"lance": "Bb5", "retorno": "Isso é a Espanhola."}]},
    "ideias": {
        "e4": "Centro.", "e4 e5": "Centro também.", "e4 e5 Nf3": "Ataca e5.", "e4 e5 Nf3 Nc6": "Defende.",
        "e4 e5 Nf3 Nc6 Bc4": "Mira f7.",
        "e4 c5": "Siciliana.", "e4 c5 Nf3": "Desenvolve.", "e4 c5 Nf3 d6": "Apoia.", "e4 c5 Nf3 d6 d4": "Abre.",
    },
}
PRETA = {
    "id": "preta", "titulo": "Defesa de teste", "cor": "pretas", "lances": "1...e5", "resumo": "Resumo.",
    "plano": "Plano.",
    "linhas": [{"nome": "Única", "resumo": "Só esta.", "lances": "e4 e5 Nf3 Nc6"}],
    "ideias": {"e4": "Centro.", "e4 e5": "Respondemos.", "e4 e5 Nf3": "Ataca.", "e4 e5 Nf3 Nc6": "Defendemos."},
}
DIA = datetime(2026, 11, 11, 10, 0)


def escrever(pasta, lista):
    pasta.mkdir(parents=True, exist_ok=True)
    for abertura in lista:
        (pasta / f"{abertura['id']}.json").write_text(json.dumps(abertura, ensure_ascii=False), encoding="utf-8")
    (pasta / "repertorio.json").write_text(json.dumps({"aberturas": [a["id"] for a in lista]}), encoding="utf-8")
    return pasta


class Relogio:
    def __init__(self):
        self.agora = DIA

    def __call__(self):
        return self.agora

    def passar(self, dias):
        self.agora += timedelta(days=dias)


@pytest.fixture
def pasta(tmp_path):
    return escrever(tmp_path / "aberturas", [BRANCA, PRETA])


@pytest.fixture
def relogio():
    return Relogio()


@pytest.fixture
def treino(tmp_path, pasta, relogio):
    progresso = ProgressoAberturas(tmp_path / "xadrez.db", agora=relogio)
    yield TreinoAberturas(progresso, pasta, sorteio=random.Random(1))
    progresso.fechar()


def problemas_de(tmp_path, **mudancas):
    abertura = copy.deepcopy(BRANCA)
    for chave, valor in mudancas.items():
        if isinstance(valor, dict) and isinstance(abertura.get(chave), dict):
            abertura[chave].update(valor)
        else:
            abertura[chave] = valor
    with pytest.raises(aberturas.ErroConteudo) as erro:
        aberturas.carregar(escrever(tmp_path / "ruim", [abertura]))
    return " | ".join(erro.value.problemas)


def jogar(treino, estado, *ucis):
    resposta = None
    for uci in ucis:
        resposta = treino.lance(estado["sessao"], uci)
    return resposta


# ---- Conteúdo ------------------------------------------------------------------------------------------

def test_carrega_e_normaliza(pasta):
    repertorio = aberturas.carregar(pasta)
    assert repertorio.ordem == ["branca", "preta"]
    branca = repertorio.aberturas["branca"]
    assert [linha["nome"] for linha in branca["linhas"]] == ["Italiana", "Siciliana"]
    assert len(branca["nos"]) == 9 and len(branca["posicoes"]) == 5   # e4 conta uma vez só
    italiana = branca["linhas"][0]["nos"]
    assert [no["de"] for no in italiana] == ["jogador", "adversario", "jogador", "adversario", "jogador"]
    assert italiana[2]["uci"] == "g1f3" and italiana[2]["ideia"] == "Ataca e5."
    assert chess.Board(italiana[2]["fen"]).piece_at(chess.F3).symbol() == "N"
    assert branca["nos"]["e4 c5"]["duvidoso"] and not branca["nos"]["e4 e5"]["duvidoso"]
    inicial = aberturas.chave_posicao(chess.Board())
    assert branca["posicoes"][inicial]["no"]["san"] == "e4" and branca["posicoes"][inicial]["caminho"] == []
    assert list(branca["em_vez_de"].values()) == [{"f1b5": "Isso é a Espanhola."}]
    preta = repertorio.aberturas["preta"]
    assert [no["de"] for no in preta["linhas"][0]["nos"]] == ["adversario", "jogador", "adversario", "jogador"]


def test_problemas_do_conteudo(tmp_path):
    assert "não é legal" in problemas_de(tmp_path, linhas=[{"nome": "x", "resumo": "y", "lances": "e4 e5 Bc5"}])
    assert "falta a ideia" in problemas_de(tmp_path, ideias={"e4 e5 Nf3": ""})
    assert "não pertence a nenhuma linha" in problemas_de(tmp_path, ideias={"e4 e6": "Francesa."})
    assert "terminar num lance das brancas" in problemas_de(
        tmp_path, linhas=[{"nome": "x", "resumo": "y", "lances": "e4 e5 Nf3 Nc6"}])
    assert "linha curta demais" in problemas_de(tmp_path, linhas=[{"nome": "x", "resumo": "y", "lances": "e4"}])
    assert "é o começo de outra linha" in problemas_de(
        tmp_path, linhas=[*BRANCA["linhas"], {"nome": "x", "resumo": "y", "lances": "e4 e5 Nf3"}])
    assert "está repetida" in problemas_de(tmp_path, linhas=[*BRANCA["linhas"], BRANCA["linhas"][0]])
    assert "não pode ser duvidoso" in problemas_de(tmp_path, duvidosos=["e4"])
    assert "cor desconhecida" in problemas_de(tmp_path, cor="azuis")
    assert 'falta o texto "plano"' in problemas_de(tmp_path, plano="")
    assert "escreva 'Nf3'" in problemas_de(
        tmp_path, linhas=[{"nome": "x", "resumo": "y", "lances": "e4 e5 Ngf3 Nc6 Bc4"}], ideias={
            "e4 e5 Ngf3": "a", "e4 e5 Ngf3 Nc6": "b", "e4 e5 Ngf3 Nc6 Bc4": "c"})


def test_uma_posicao_tem_um_lance_e_uma_explicacao(tmp_path):
    # Duas respostas do repertório na mesma posição (depois de 1.e4 e5)
    dois = problemas_de(tmp_path, linhas=[*BRANCA["linhas"], {"nome": "x", "resumo": "y", "lances": "e4 e5 Bc4"}],
                        ideias={"e4 e5 Bc4": "Bispo."})
    assert "na mesma posição o repertório joga Nf3" in dois
    # A mesma posição por outra ordem de lances (1.e4 e5 2.Cf3 Cc6 3.Bc4 e 1.Cf3 Cc6 2.e4 e5 3.Bc4):
    # o lance é o mesmo, mas a explicação é outra
    transposta = copy.deepcopy(BRANCA)
    transposta["linhas"] = [dict(BRANCA["linhas"][0]), {"nome": "x", "resumo": "y", "lances": "Nf3 Nc6 e4 e5 Bc4"}]
    transposta["ideias"] = {k: v for k, v in BRANCA["ideias"].items() if not k.startswith("e4 c5")}
    transposta["ideias"].update({"Nf3": "a", "Nf3 Nc6": "b", "Nf3 Nc6 e4": "c", "Nf3 Nc6 e4 e5": "d",
                                 "Nf3 Nc6 e4 e5 Bc4": "Outra explicação."})
    transposta["duvidosos"] = []
    with pytest.raises(aberturas.ErroConteudo) as erro:
        aberturas.carregar(escrever(tmp_path / "t1", [transposta]))
    assert "na mesma posição o repertório joga e4" in " ".join(erro.value.problemas)   # 1.e4 e 1.Cf3 no início
    # Sem o conflito do primeiro lance: só a explicação diferente
    transposta["linhas"][0]["lances"] = "Nf3 e5 e4 Nc6 Bc4"
    transposta["ideias"] = {"Nf3": "a", "Nf3 Nc6": "b", "Nf3 Nc6 e4": "c", "Nf3 Nc6 e4 e5": "d",
                            "Nf3 Nc6 e4 e5 Bc4": "Outra explicação.", "Nf3 e5": "e", "Nf3 e5 e4": "c",
                            "Nf3 e5 e4 Nc6": "f", "Nf3 e5 e4 Nc6 Bc4": "Mira f7."}
    transposta["em_vez_de"] = {}
    with pytest.raises(aberturas.ErroConteudo) as erro:
        aberturas.carregar(escrever(tmp_path / "t2", [transposta]))
    assert "explicações diferentes" in " ".join(erro.value.problemas)
    transposta["ideias"]["Nf3 Nc6 e4 e5 Bc4"] = "Mira f7."
    assert aberturas.carregar(escrever(tmp_path / "t3", [transposta])).ordem == ["branca"]


def test_problemas_do_em_vez_de(tmp_path):
    assert "próprio lance do repertório" in problemas_de(
        tmp_path, em_vez_de={"e4 e5 Nf3 Nc6": [{"lance": "Bc4", "retorno": "x"}]})
    assert "lance inválido" in problemas_de(tmp_path, em_vez_de={"e4 e5 Nf3 Nc6": [{"lance": "Bb7", "retorno": "x"}]})
    assert "não é uma posição do repertório" in problemas_de(
        tmp_path, em_vez_de={"e4 e5": [{"lance": "Nf3", "retorno": "x"}], "e4": [{"lance": "e5", "retorno": "x"}]})
    assert 'falta o texto "retorno"' in problemas_de(tmp_path, em_vez_de={"": [{"lance": "d4"}]})


def test_repertorio_sem_indice_ou_com_arquivo_faltando(tmp_path):
    with pytest.raises(aberturas.ErroConteudo):
        aberturas.carregar(tmp_path / "vazia")
    pasta = escrever(tmp_path / "falta", [BRANCA])
    (pasta / "repertorio.json").write_text(json.dumps({"aberturas": ["branca", "sumiu"]}), encoding="utf-8")
    with pytest.raises(aberturas.ErroConteudo) as erro:
        aberturas.carregar(pasta)
    assert "sumiu" in erro.value.problemas[0]


# ---- Contas ----------------------------------------------------------------------------------------------

def test_intervalos_da_repeticao():
    hoje = DIA.date()
    ontem, amanha = hoje - timedelta(days=1), hoje + timedelta(days=1)
    assert proximo_intervalo(None, None, hoje, True) == (1, True)       # nova: confere amanhã
    assert proximo_intervalo(None, None, hoje, False) == (1, True)
    assert proximo_intervalo(1, amanha, hoje, True) == (1, False)       # ainda não era dia: nada muda
    assert proximo_intervalo(1, hoje, hoje, True) == (3, True)
    assert proximo_intervalo(3, ontem, hoje, True) == (7, True)
    assert proximo_intervalo(7, hoje, hoje, True) == (14, True)
    assert proximo_intervalo(14, hoje, hoje, True) == (14, False)       # dominada
    assert proximo_intervalo(14, None, hoje, True) == (14, False)
    assert proximo_intervalo(14, None, hoje, False) == (1, True)        # errou uma dominada: recomeça
    assert proximo_intervalo(7, amanha, hoje, False) == (1, True)


def test_estrelas():
    assert estrelas_da_abertura(3, 0, 0, 0) == 0
    assert estrelas_da_abertura(3, 2, 1, 0) == 0
    assert estrelas_da_abertura(3, 3, 1, 1) == 1
    assert estrelas_da_abertura(3, 3, 3, 2) == 2
    assert estrelas_da_abertura(3, 3, 3, 3) == 3
    assert estrelas_da_abertura(0, 0, 0, 0) == 0


# ---- Aprender ----------------------------------------------------------------------------------------------

def test_lista_e_detalhe(treino):
    lista = treino.lista()
    assert [a["id"] for a in lista["aberturas"]] == ["branca", "preta"]
    branca = lista["aberturas"][0]
    assert (branca["linhas"], branca["posicoes"], branca["vistas"], branca["estrelas"]) == (2, 5, 0, 0)
    assert lista["revisao"]["pendentes"] == 0
    detalhe = treino.detalhe("branca")
    assert detalhe["plano"] == "Plano **curto**." and len(detalhe["linhas_detalhe"]) == 2
    linha = detalhe["linhas_detalhe"][1]
    assert [l["san"] for l in linha["lances"]] == ["e4", "c5", "Nf3", "d6", "d4"]
    assert linha["lances"][1]["duvidoso"] and linha["lances"][1]["de"] == "adversario" and not linha["vista"]
    with pytest.raises(ErroPartida):
        treino.detalhe("nao-existe")


def test_ver_todas_as_linhas_da_uma_estrela(treino):
    assert treino.marcar_vista("branca", 0)["estrelas"] == 0
    resumo = treino.marcar_vista("branca", 1)
    assert resumo["vistas"] == 2 and resumo["estrelas"] == 1
    assert treino.detalhe("branca")["linhas_detalhe"][0]["vista"]
    assert treino.progresso.aberturas()["branca"]["status"] == "aprendida"
    with pytest.raises(ErroPartida):
        treino.marcar_vista("branca", 7)


# ---- Praticar ------------------------------------------------------------------------------------------------

def test_praticar_uma_linha_sem_errar(treino):
    estado = treino.praticar("branca", linha=0)
    assert estado["lances"] == [] and estado["progresso"] == {"feitos": 0, "total": 3}
    assert "linha" not in estado   # a tela não sabe qual linha foi sorteada
    r = treino.lance(estado["sessao"], "e2e4")
    assert r["certo"] and r["de_primeira"] and r["lance"]["ideia"] == "Centro."
    assert [l["san"] for l in r["respostas"]] == ["e5"] and r["respostas"][0]["ideia"] == "Centro também."
    assert [l["san"] for l in r["estado"]["lances"]] == ["e4", "e5"] and "fim" not in r
    r = jogar(treino, estado, "g1f3", "f1c4")
    assert r["certo"] and r["respostas"] == [] and r["estado"]["terminou"]
    fim = r["fim"]
    assert fim["linha"]["nome"] == "Italiana" and (fim["acertos"], fim["erros"]) == (3, 0)
    assert fim["lances_pt"] == "1. e4 e5 2. Cf3 Cc6 3. Bc4" and (fim["novas"], fim["para_amanha"]) == (3, 3)
    assert chess.Board(fim["fen"]).fullmove_number == 3
    assert fim["abertura"]["praticadas"] == 1 and fim["abertura"]["sem_erro"] == 1
    with pytest.raises(ErroPartida):
        treino.lance(estado["sessao"], "e2e4")
    posicoes = treino.progresso.posicoes("branca")
    assert len(posicoes) == 3 and all(p["acertos"] == 1 and p["intervalo_dias"] == 1 for p in posicoes.values())


def test_sair_da_linha_explica_e_deixa_tentar_de_novo(treino):
    estado = treino.praticar("branca", linha=0)
    jogar(treino, estado, "e2e4", "g1f3")
    r = treino.lance(estado["sessao"], "f1b5")   # tem resposta pronta
    assert not r["certo"] and r["san"] == "Bb5" and r["retorno"] == "Isso é a Espanhola." and r["primeira"]
    assert r["esperado"] == {"san": "Bc4", "uci": "f1c4", "ideia": "Mira f7."}
    assert [l["san"] for l in r["estado"]["lances"]] == ["e4", "e5", "Nf3", "Nc6"]   # a posição não andou
    r = treino.lance(estado["sessao"], "d2d4")   # sem resposta pronta; o segundo erro ali não conta de novo
    assert not r["certo"] and r["retorno"] is None and not r["primeira"] and r["estado"]["erros"] == 1
    with pytest.raises(ErroPartida):
        treino.lance(estado["sessao"], "e2e4")   # ilegal
    r = treino.lance(estado["sessao"], "f1c4")
    assert r["certo"] and not r["de_primeira"] and r["situacao"] is None
    assert (r["fim"]["acertos"], r["fim"]["erros"]) == (2, 1) and r["fim"]["abertura"]["sem_erro"] == 0
    errada = next(p for p in treino.progresso.posicoes("branca").values() if p["erros"])
    assert (errada["acertos"], errada["erros"], errada["intervalo_dias"]) == (0, 1, 1)


def test_nao_lembro_conta_como_erro(treino):
    estado = treino.praticar("branca", linha=1)
    r = treino.revelar(estado["sessao"])
    assert r["esperado"]["san"] == "e4" and r["estado"]["erros"] == 1
    assert treino.revelar(estado["sessao"])["estado"]["erros"] == 1
    r = treino.lance(estado["sessao"], "e2e4")
    assert r["certo"] and not r["de_primeira"] and r["respostas"][0]["san"] == "c5" and r["respostas"][0]["duvidoso"]


def test_de_pretas_o_servidor_joga_primeiro(treino):
    estado = treino.praticar("preta")
    assert estado["abertura"]["cor"] == "pretas" and [l["san"] for l in estado["lances"]] == ["e4"]
    assert estado["lances"][0]["de"] == "adversario" and estado["progresso"] == {"feitos": 0, "total": 2}
    r = jogar(treino, estado, "e7e5")
    assert [l["san"] for l in r["respostas"]] == ["Nf3"]
    assert jogar(treino, estado, "b8c6")["fim"]["lances_pt"] == "1. e4 e5 2. Cf3 Cc6"


def test_o_sorteio_prefere_as_linhas_menos_praticadas(treino):
    estado = treino.praticar("branca", linha=0)
    jogar(treino, estado, "e2e4", "g1f3", "f1c4")
    for _ in range(5):   # a Italiana já foi praticada: sempre sai a Siciliana
        estado = treino.praticar("branca", nova=True)
        assert treino.lance(estado["sessao"], "e2e4")["respostas"][0]["san"] == "c5"
    jogar(treino, estado, "g1f3", "d2d4")
    vistas = {treino.lance(treino.praticar("branca", nova=True)["sessao"], "e2e4")["respostas"][0]["san"]
              for _ in range(30)}
    assert vistas == {"e5", "c5"}   # empatadas: as duas aparecem


def test_praticar_tudo_sem_erro_da_tres_estrelas(treino):
    for linha, lances in ((0, ("e2e4", "g1f3", "f1c4")), (1, ("e2e4", "g1f3", "d2d4"))):
        fim = jogar(treino, treino.praticar("branca", linha=linha), *lances)["fim"]
    assert fim["abertura"]["estrelas"] == 3 and treino.progresso.aberturas()["branca"]["status"] == "dominada"
    assert treino.lista()["aberturas"][0]["estrelas"] == 3


def test_sessao_que_nao_existe(treino):
    with pytest.raises(ErroPartida) as erro:
        treino.lance(999, "e2e4")
    assert erro.value.status == 404
    with pytest.raises(ErroPartida):
        treino.praticar("branca", linha=9)


# ---- Repetição espaçada ------------------------------------------------------------------------------------

def test_revisao_por_posicao_1_3_7_14(treino, relogio):
    assert treino.revisar()["vazia"]
    jogar(treino, treino.praticar("preta"), "e7e5", "b8c6")
    assert treino.revisar()["vazia"] and treino.lista()["revisao"]["na_fila"] == 2   # só amanhã
    esperado = {1: 3, 3: 7, 7: 14}
    intervalo = 1
    while True:
        relogio.passar(intervalo)
        assert treino.lista()["revisao"]["pendentes"] == 2 and treino.lista()["aberturas"][1]["pendentes"] == 2
        estado = treino.revisar()
        assert estado["modo"] == "revisao" and estado["revisao"] == {"indice": 0, "total": 2, "resolvido": False}
        assert estado["abertura"]["id"] == "preta"
        primeira = [l["san"] for l in estado["lances"]]
        assert primeira in (["e4"], ["e4", "e5", "Nf3"])   # a posição chega com os lances até ela
        uci = "e7e5" if primeira == ["e4"] else "b8c6"
        with pytest.raises(ErroPartida):
            treino.avancar(estado["sessao"])   # antes de responder
        r = treino.lance(estado["sessao"], uci)
        assert r["certo"] and r["estado"]["revisao"]["resolvido"]
        if intervalo == 14:
            assert r["situacao"]["dominada"] and r["situacao"]["proxima"] is None
        else:
            assert r["situacao"]["intervalo"] == esperado[intervalo] and r["situacao"]["vencida"]
        with pytest.raises(ErroPartida):
            treino.lance(estado["sessao"], uci)   # já respondeu
        proximo = treino.avancar(estado["sessao"])["estado"]
        assert proximo["revisao"]["indice"] == 1
        r = treino.lance(estado["sessao"], "b8c6" if uci == "e7e5" else "e7e5")
        fim = treino.avancar(estado["sessao"])["fim"]
        assert (fim["posicoes"], fim["acertos"], fim["erros"]) == (2, 2, 0)
        if intervalo == 14:
            break
        intervalo = esperado[intervalo]
    assert treino.revisar()["vazia"] and treino.lista()["aberturas"][1]["dominadas"] == 2
    relogio.passar(60)
    assert treino.revisar()["vazia"]   # dominada não volta sozinha


def test_errar_na_revisao_recomeca_em_um_dia(treino, relogio):
    jogar(treino, treino.praticar("preta"), "e7e5", "b8c6")
    relogio.passar(1)
    estado = treino.revisar("preta")
    errada = [l["san"] for l in estado["lances"]] == ["e4"]
    r = treino.lance(estado["sessao"], "c7c5" if errada else "g8f6")
    assert not r["certo"] and r["esperado"]["san"] in ("e5", "Nc6") and r["esperado"]["ideia"]
    r = treino.lance(estado["sessao"], r["esperado"]["uci"])
    assert r["certo"] and not r["de_primeira"]
    treino.avancar(estado["sessao"])
    treino.revelar(estado["sessao"])   # "não lembro" na segunda
    r = treino.lance(estado["sessao"], "b8c6" if errada else "e7e5")
    fim = treino.avancar(estado["sessao"])["fim"]
    assert (fim["acertos"], fim["erros"]) == (0, 2)
    assert all(p["intervalo_dias"] == 1 for p in treino.progresso.posicoes("preta").values())
    relogio.passar(1)
    assert treino.revisar()["revisao"]["total"] == 2
    with pytest.raises(ErroPartida):
        treino.revisar("nao-existe")


def test_acertar_antes_da_data_nao_muda_e_errar_traz_de_volta(treino, relogio):
    jogar(treino, treino.praticar("preta"), "e7e5", "b8c6")
    antes = treino.progresso.posicoes("preta")
    r = jogar(treino, treino.praticar("preta"), "e7e5")
    assert r["situacao"]["mudou"] is False
    jogar(treino, treino.praticar("preta"), "b8c6")
    depois = treino.progresso.posicoes("preta")
    assert {k: v["proxima_revisao"] for k, v in antes.items()} == {k: v["proxima_revisao"] for k, v in depois.items()}
    relogio.passar(1)   # praticar no dia da revisão também conta como revisão
    r = jogar(treino, treino.praticar("preta"), "e7e5")
    assert r["situacao"]["intervalo"] == 3 and r["situacao"]["mudou"]


def test_posicao_que_saiu_do_repertorio_sai_da_revisao(treino, relogio):
    jogar(treino, treino.praticar("preta"), "e7e5", "b8c6")
    treino.progresso.registrar_posicao("preta", "posicao que nao existe mais", acertou=False)
    treino.progresso.registrar_posicao("sumiu", "x", acertou=False)
    relogio.passar(1)
    assert treino.progresso.resumo_revisao()["pendentes"] == 4
    assert treino.lista()["revisao"]["pendentes"] == 2
    assert treino.revisar()["revisao"]["total"] == 2
    assert treino.progresso.resumo_revisao()["pendentes"] == 2


def test_o_progresso_fica_no_banco(tmp_path, pasta, relogio):
    progresso = ProgressoAberturas(tmp_path / "xadrez.db", agora=relogio)
    treino = TreinoAberturas(progresso, pasta)
    treino.marcar_vista("branca", 0)
    jogar(treino, treino.praticar("branca", linha=0), "e2e4", "g1f3", "f1c4")
    progresso.fechar()
    outro = ProgressoAberturas(tmp_path / "xadrez.db", agora=relogio)
    branca = TreinoAberturas(outro, pasta).lista()["aberturas"][0]
    assert (branca["vistas"], branca["praticadas"], branca["sem_erro"], branca["treinadas"]) == (1, 1, 1, 3)
    gravado = outro.aberturas()["branca"]
    assert gravado["acertos"] == 3 and gravado["proxima_revisao"] == (DIA + timedelta(days=1)).date().isoformat()
    outro.fechar()


# ---- API -------------------------------------------------------------------------------------------------------

def test_api_das_aberturas(tmp_path, pasta, relogio):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe", pasta_aberturas=pasta,
                    agora=relogio)
    with TestClient(app) as c:
        lista = c.get("/api/aberturas").json()
        assert [a["id"] for a in lista["aberturas"]] == ["branca", "preta"]
        assert c.get("/api/aberturas/branca").json()["linhas_detalhe"][0]["nome"] == "Italiana"
        assert c.get("/api/aberturas/nada").status_code == 404
        assert c.post("/api/aberturas/branca/linhas/0/vista").json()["vistas"] == 1
        estado = c.post("/api/aberturas/preta/praticar").json()
        sessao = estado["sessao"]
        assert [l["san"] for l in estado["lances"]] == ["e4"]
        errado = c.post(f"/api/aberturas/sessoes/{sessao}/lance", json={"uci": "c7c5"}).json()
        assert errado["certo"] is False and errado["esperado"]["san"] == "e5"
        assert c.post(f"/api/aberturas/sessoes/{sessao}/lance", json={"uci": "a1a8"}).status_code == 400
        assert c.post(f"/api/aberturas/sessoes/{sessao}/revelar").json()["esperado"]["uci"] == "e7e5"
        c.post(f"/api/aberturas/sessoes/{sessao}/lance", json={"uci": "e7e5"})
        fim = c.post(f"/api/aberturas/sessoes/{sessao}/lance", json={"uci": "b8c6"}).json()["fim"]
        assert fim["erros"] == 1 and fim["fen"].startswith("r1bqkbnr/pppp1ppp/2n5/4p3/4P3/5N2")
        # "Jogar a partir daqui": a posição final vira uma partida
        partida = c.post("/api/partidas", json={"nivel": 1, "cor": "pretas", "modo": "treino", "fen": fim["fen"],
                                               "lembrar": False})
        assert partida.status_code == 200 and partida.json()["fen"].split()[:4] == fim["fen"].split()[:4]
        assert c.post("/api/aberturas/revisao").json()["vazia"] is True
        assert c.post("/api/aberturas/sessoes/999/avancar").status_code == 404
        relogio.passar(1)
        revisao = c.post("/api/aberturas/revisao", json={"abertura": "preta"}).json()
        assert revisao["revisao"]["total"] == 2
        assert c.post(f"/api/aberturas/sessoes/{revisao['sessao']}/avancar").status_code == 409
        assert c.post("/api/aberturas/branca/praticar", json={"linha": 5}).status_code == 404


def test_api_com_o_repertorio_de_verdade(tmp_path):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe")
    with TestClient(app) as c:
        lista = c.get("/api/aberturas").json()["aberturas"]
        assert [(a["id"], a["cor"]) for a in lista] == [("italiana", "brancas"), ("londres", "brancas"),
                                                        ("e5", "pretas"), ("gdr", "pretas")]
        for abertura in lista:
            detalhe = c.get(f"/api/aberturas/{abertura['id']}").json()
            for linha in detalhe["linhas_detalhe"]:   # praticar cada linha inteira, pela API
                estado = c.post(f"/api/aberturas/{abertura['id']}/praticar", json={"linha": linha["indice"]}).json()
                resposta = None
                for lance in linha["lances"]:
                    if lance["de"] == "jogador":
                        resposta = c.post(f"/api/aberturas/sessoes/{estado['sessao']}/lance",
                                          json={"uci": lance["uci"]}).json()
                        assert resposta["certo"], (abertura["id"], linha["nome"], lance["san"])
                assert resposta["fim"]["erros"] == 0 and resposta["fim"]["linha"]["nome"] == linha["nome"]
        assert all(a["estrelas"] == 3 for a in c.get("/api/aberturas").json()["aberturas"])


def test_api_com_conteudo_quebrado(tmp_path):
    ruim = copy.deepcopy(BRANCA)
    ruim["ideias"].pop("e4")
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe",
                    pasta_aberturas=escrever(tmp_path / "ruim", [ruim]))
    with TestClient(app) as c:
        resposta = c.get("/api/aberturas")
        assert resposta.status_code == 500 and "repertório" in resposta.json()["erro"]
        assert c.get("/api/saude").status_code == 200
