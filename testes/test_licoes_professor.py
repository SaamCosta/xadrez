"""Subfase 8.4: lições e listas do professor.

- O formato do arquivo .xadrez-licao e a validação ao importar (arquivo estragado, versão mais nova, grande demais,
  lance ilegal, FEN inválida, só exercícios, chaves desconhecidas fora, textos com HTML guardados como texto).
- As listas do professor (o rascunho), a conferência com o Stockfish (o critério do test_licoes_conteudo.py) e o
  arquivo na área de trabalho (nunca sobrescreve), de ida e volta.
- A lição importada feita como uma lição da trilha (estrelas, erros comuns, dica, sessão salva da 7.1), as estrelas
  no Progresso (e o "O que fazer hoje" sem elas), importar de novo sem duplicar, remover, e dois perfis com listas
  separadas.

Nada vai para a internet. A conferência usa o Stockfish de verdade (pula sem ele).
"""

import json
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.servidor import licoes_professor as lp
from app.servidor.caminhos import STOCKFISH
from app.servidor.main import criar_app
from app.servidor.perfis_app import AppPerfis

com_stockfish = pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado (rode o instalar.bat)")

CORREDOR = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"          # Ra8# (mate do corredor)
GARFO = "2q3k1/5ppp/8/3N4/8/8/5PPP/6K1 w - - 0 1"           # Ne7+: o cavalo ataca o rei e a dama
GARFO_PRETAS = "6k1/5ppp/8/8/3n4/8/5PPP/2Q3K1 b - - 0 1"    # o mesmo, com as pretas: ...Ne2+
INICIAL = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def _agora():
    return datetime(2026, 11, 24, 15, 0, 0)


def exercicio(fen=CORREDOR, respostas=("Ra8#",), **extras) -> dict:
    return {"tipo": "exercicio", "fen": fen, "orientacao": "brancas", "respostas": list(respostas), **extras}


def arquivo(passos=None, **extras) -> dict:
    return {"formato": "xadrez-licao", "versao": 1, "id": "0123456789abcdef", "titulo": "Mates da aula 5",
            "resumo": "Dois exercícios", "autor": "Prof. Silva", "criada_em": "2026-11-24T10:00:00",
            "passos": passos if passos is not None else [
                exercicio(texto="O rei preto está preso atrás dos peões.", dica="Use a torre.",
                          acerto="Isso! Mate do corredor.", erros_comuns=[{"lance": "Ra7", "retorno": "Quase: falta dar xeque."}]),
                exercicio(GARFO, ["Ne7+"], titulo="Garfo")], **extras}


def texto(dados) -> str:
    return json.dumps(dados, ensure_ascii=False)


def problemas_de(dados) -> list[str]:
    with pytest.raises(lp.ErroArquivo) as erro:
        lp.ler_texto(dados if isinstance(dados, str) else texto(dados))
    return erro.value.problemas


# ---- O formato e a validação ----------------------------------------------------------------------------

def test_arquivo_valido_de_ida_e_volta():
    limpo = lp.ler_texto(texto(arquivo()))
    assert limpo["titulo"] == "Mates da aula 5" and len(limpo["passos"]) == 2
    assert lp.ler_texto(lp.texto_do_arquivo(limpo)) == limpo   # salvar e ler de novo dá o mesmo arquivo
    licao, problemas = lp.normalizar(limpo)
    assert not problemas and licao["id"] == "prof:0123456789abcdef"
    primeiro = licao["passos"][0]
    assert primeiro["tipo"] == "exercicio" and primeiro["etapas"][0]["respostas"] == ["a1a8"]
    assert primeiro["etapas"][0]["erros"] == {"a1a7": "Quase: falta dar xeque."}
    assert primeiro["etapas"][0]["aceita_mate"] is True
    # Sem pergunta, a pergunta padrão pelo lado de quem joga
    assert primeiro["etapas"][0]["pergunta"] == lp.PERGUNTA_PADRAO["brancas"]
    # Com o marcador de UTF-8 no começo (Bloco de Notas) também abre
    assert lp.ler_texto("﻿" + texto(arquivo()))["id"] == "0123456789abcdef"


@pytest.mark.parametrize("estrago, trecho", [
    ("isto não é json", "não é um JSON válido"),
    ("", "vazio"),
    ("[1, 2, 3]", "não é um arquivo de lição"),
    ("[" * 100_000, "não é um JSON válido"),
])
def test_arquivo_estragado(estrago, trecho):
    assert any(trecho in p for p in problemas_de(estrago))


def test_arquivo_de_outro_formato_ou_versao():
    assert "não é um arquivo de lição" in problemas_de(arquivo(formato="outra-coisa"))[0]
    assert "versão mais nova" in problemas_de(arquivo(versao=2))[0]
    assert "versão do arquivo" in problemas_de(arquivo(versao="1"))[0]
    assert any("identificação" in p for p in problemas_de(arquivo(id="../../etc")))


def test_arquivo_grande_demais():
    grande = arquivo()
    grande["resumo"] = "x" * (lp.MAX_BYTES + 10)
    assert "grande demais" in problemas_de(grande)[0]


def test_lance_ilegal_fen_invalida_e_resposta_que_falta():
    assert any("não é legal" in p for p in problemas_de(arquivo([exercicio(respostas=["Ra9"])])))
    assert any("não é legal" in p for p in problemas_de(arquivo([exercicio(respostas=["Qd8"])])))
    assert any("FEN inválida" in p for p in problemas_de(arquivo([exercicio(fen="isso não é fen")])))
    assert any("impossível" in p for p in problemas_de(arquivo([exercicio(fen="8/8/8/8/8/8/8/8 w - - 0 1")])))
    assert any("falta a resposta" in p for p in problemas_de(arquivo([exercicio(respostas=[])])))
    erro_comum = exercicio(erros_comuns=[{"lance": "Ra8#", "retorno": "x"}])
    assert any("nas respostas e nos erros comuns" in p for p in problemas_de(arquivo([erro_comum])))
    assert any("retorno do erro comum" in p
               for p in problemas_de(arquivo([exercicio(erros_comuns=[{"lance": "Ra7", "retorno": ""}])])))
    terminada = "R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1"   # já é mate
    assert any("terminou" in p for p in problemas_de(arquivo([exercicio(fen=terminada, respostas=["Kh8"])])))


def test_so_exercicios_e_os_limites():
    quiz = {"tipo": "quiz", "pergunta": "?", "opcoes": [{"texto": "a", "certa": True, "retorno": "b"}]}
    assert any("só exercícios" in p for p in problemas_de(arquivo([quiz])))
    assert any("nenhum exercício" in p for p in problemas_de(arquivo([])))
    assert any(f"no máximo {lp.MAX_EXERCICIOS}" in p for p in problemas_de(arquivo([exercicio()] * 31)))
    assert any("passa de 80 letras" in p for p in problemas_de(arquivo(titulo="T" * 81)))
    assert any("falta o título" in p for p in problemas_de(arquivo(titulo="  ")))
    assert any("não é um texto" in p for p in problemas_de(arquivo(autor=["Prof"])))
    estragado = exercicio()
    estragado["respostas"] = "Ra8#"
    assert any("lista de lances" in p for p in problemas_de(arquivo([estragado])))
    assert any("no máximo 8 lances" in p for p in problemas_de(arquivo([exercicio(respostas=["Ra8#"] * 9)])))


def test_chaves_desconhecidas_ficam_de_fora_e_textos_limpos():
    estranho = arquivo([exercicio(continuacao=[{"adversario": "Kh8", "respostas": ["Ra8#"]}],
                                  codigo="import os; os.system('del')", posicao_id=7,
                                  texto="Linha 1\r\nLinha 2\x00\x07‮ fim\t!")],
                       executar="calc.exe", __proto__={"x": 1})
    limpo = lp.ler_texto(texto(estranho))
    assert set(limpo) == {"formato", "versao", "id", "titulo", "resumo", "autor", "criada_em", "passos"}
    passo = limpo["passos"][0]
    assert "continuacao" not in passo and "codigo" not in passo and "posicao_id" not in passo
    assert passo["texto"] == "Linha 1\nLinha 2 fim !"
    licao, _ = lp.normalizar(limpo)
    assert len(licao["passos"][0]["etapas"]) == 1


def test_texto_com_html_fica_como_texto():
    """O app guarda e devolve o texto como veio; a tela escapa (licoes-comum.js, testado em licoes.test.mjs)."""
    perigoso = '<img src=x onerror="alert(1)"><script>alert(2)</script>'
    limpo = lp.ler_texto(texto(arquivo(titulo="Aula <b>5</b>", passos=[exercicio(texto=perigoso, dica=perigoso)])))
    assert limpo["titulo"] == "Aula <b>5</b>" and limpo["passos"][0]["texto"] == perigoso


# ---- O app: listas, conferência, arquivo, importar e fazer ----------------------------------------------------

def _app(tmp_path, **extras):
    return criar_app(dados=tmp_path / "dados", pensar=False, agora=_agora, abrir_pasta=lambda pasta: None,
                     pasta_licoes_professor=tmp_path / "mesa", pasta_relatorio=tmp_path / "mesa", **extras)


@pytest.fixture
def cliente(tmp_path):
    with TestClient(_app(tmp_path)) as c:
        yield c


def test_lista_do_professor_criar_editar_e_apagar(cliente):
    assert cliente.get("/api/listas").json() == {"listas": []}
    assert cliente.post("/api/listas", json={"titulo": "  "}).status_code == 400
    lista = cliente.post("/api/listas", json={"titulo": "Garfos — aula 5", "autor": "Prof. Silva"}).json()["lista"]
    assert lp.UID.match(lista["uid"]) and lista["exercicios"] == [] and lista["salva_em"] is None
    # O rascunho aceita exercício sem resposta ainda (as regras só ao conferir)
    rascunho = [exercicio(respostas=[], posicao_id=3, texto="a\x00b"), exercicio(GARFO_PRETAS, ["Ne2+"])]
    r = cliente.post(f"/api/listas/{lista['id']}", json={"exercicios": rascunho, "resumo": "R"}).json()["lista"]
    assert r["titulo"] == "Garfos — aula 5" and r["resumo"] == "R" and len(r["exercicios"]) == 2
    assert r["exercicios"][0]["posicao_id"] == 3 and r["exercicios"][0]["texto"] == "ab"
    # Posição que não vale (ou já terminada) é recusada
    ruim = cliente.post(f"/api/listas/{lista['id']}", json={"exercicios": [exercicio(fen="8/8/8/8/8/8/8/8 w - - 0 1")]})
    assert ruim.status_code == 400 and "exercício 1" in ruim.json()["erro"]
    assert cliente.post(f"/api/listas/{lista['id']}", json={"exercicios": [exercicio()] * 31}).status_code == 400
    assert [l["exercicios"] for l in cliente.get("/api/listas").json()["listas"]] == [2]
    assert cliente.post(f"/api/listas/{lista['id']}/apagar").json() == {"ok": True}
    assert cliente.get(f"/api/listas/{lista['id']}").status_code == 404


def test_conferir_sem_stockfish(tmp_path):
    with TestClient(_app(tmp_path, exe_stockfish=tmp_path / "nao-existe.exe")) as c:
        lista = c.post("/api/listas", json={"titulo": "L", "exercicios": [exercicio()]}).json()["lista"]
        r = c.post(f"/api/listas/{lista['id']}/arquivo")
        assert r.status_code == 503 and "Stockfish" in r.json()["erro"]
        # As regras vêm antes do Stockfish: um problema de regra aparece mesmo sem ele
        c.post(f"/api/listas/{lista['id']}", json={"exercicios": [exercicio(respostas=[])]})
        assert c.post(f"/api/listas/{lista['id']}/conferir").json()["ok"] is False
        assert not (tmp_path / "mesa").exists()


@com_stockfish
def test_conferir_com_o_stockfish_e_salvar_o_arquivo(tmp_path):
    with TestClient(_app(tmp_path)) as c:
        lista = c.post("/api/listas", json={"titulo": "Mates: aula 5?", "autor": "Prof. Silva",
                                            "exercicios": arquivo()["passos"]}).json()["lista"]
        conferida = c.post(f"/api/listas/{lista['id']}/conferir").json()
        assert conferida == {"ok": True, "problemas": []}
        salvo = c.post(f"/api/listas/{lista['id']}/arquivo").json()
        assert salvo["ok"] and salvo["nome"] == "Lição - Mates aula 5.xadrez-licao" and salvo["onde"] == "na pasta escolhida"
        assert c.get(f"/api/listas/{lista['id']}").json()["lista"]["salva_em"] == "2026-11-24T15:00:00"
        # De novo: não sobrescreve
        assert c.post(f"/api/listas/{lista['id']}/arquivo").json()["nome"] == "Lição - Mates aula 5 (2).xadrez-licao"
        gravado = (tmp_path / "mesa" / salvo["nome"]).read_text(encoding="utf-8")
        limpo = lp.ler_texto(gravado)
        assert limpo["id"] == lista["uid"] and [p["respostas"] for p in limpo["passos"]] == [["Ra8#"], ["Ne7+"]]
        assert "posicao_id" not in gravado
        assert c.post("/api/listas/abrir-pasta").json() == {"ok": True}


@com_stockfish
def test_resposta_que_o_stockfish_nao_confirma_nao_vai_para_o_arquivo(tmp_path):
    with TestClient(_app(tmp_path)) as c:
        exercicios = [
            exercicio(),                                                    # certo
            exercicio(INICIAL, ["e4"]),                                     # d4, Cf3, c4 são tão bons quanto
            exercicio(GARFO, ["h3"]),                                       # o garfo é muito melhor
            exercicio(GARFO, ["Ne7+"], erros_comuns=[{"lance": "Nf6+", "retorno": "x"}]),  # certo
            exercicio(GARFO, ["Ne7+"], conceitual=True),                    # conceitual: só não pode ser ruim
        ]
        lista = c.post("/api/listas", json={"titulo": "L", "exercicios": exercicios}).json()["lista"]
        r = c.post(f"/api/listas/{lista['id']}/arquivo").json()
        assert r["ok"] is False and not (tmp_path / "mesa").exists()
        por_numero = {p["exercicio"]: " ".join(p["textos"]) for p in r["problemas"]}
        assert set(por_numero) == {2, 3}
        assert "quase tão bons quanto a resposta" in por_numero[2] and "acrescente às respostas" in por_numero[2]
        assert "Ce7+ bem melhor que a resposta h3" in por_numero[3]
        # Experimentar também confere antes
        assert c.post(f"/api/listas/{lista['id']}/experimentar").json()["ok"] is False
        assert c.get("/api/licoes-professor").json()["licoes"] == []


@com_stockfish
def test_mate_que_nao_e_o_mais_rapido_e_outro_mate_fora_da_lista(tmp_path):
    with TestClient(_app(tmp_path)) as c:
        # Duas torres: Ra8# e Rb8# (as duas dão mate em 1; a lição aceita qualquer mate quando a resposta dá mate)
        dois = "6k1/5ppp/8/8/8/8/1R3PPP/R5K1 w - - 0 1"
        lista = c.post("/api/listas", json={"titulo": "L", "exercicios": [exercicio(dois, ["Ra8#"])]}).json()["lista"]
        assert c.post(f"/api/listas/{lista['id']}/conferir").json()["ok"] is True
        # A resposta não dá o mate mais rápido
        c.post(f"/api/listas/{lista['id']}", json={"exercicios": [exercicio(dois, ["Rb7"])]})
        r = c.post(f"/api/listas/{lista['id']}/conferir").json()
        assert r["ok"] is False and "mate" in r["problemas"][0]["textos"][0]


def _importar(c, dados=None) -> dict:
    r = c.post("/api/licoes-professor/importar", json={"texto": texto(dados or arquivo())})
    assert r.status_code == 200, r.json()
    return r.json()["licao"]


def test_importar_e_fazer_como_uma_licao_da_trilha(cliente):
    licao = _importar(cliente)
    assert licao == {"id": "prof:0123456789abcdef", "uid": "0123456789abcdef", "titulo": "Mates da aula 5",
                     "exercicios": 2, "situacao": "nova"}
    lista = cliente.get("/api/licoes-professor").json()
    assert lista["total"] == {"licoes": 1, "concluidas": 0, "estrelas": 0, "estrelas_max": 3}
    assert lista["licoes"][0]["situacao"] == "disponivel" and lista["licoes"][0]["autor"] == "Prof. Silva"
    aberta = cliente.post("/api/licoes/prof:0123456789abcdef/abrir").json()
    assert aberta["licao"]["professor"] == {"autor": "Prof. Silva"} and aberta["licao"]["modulo"] is None
    passos = aberta["licao"]["passos"]
    assert len(passos) == 2 and passos[0]["texto"] == "O rei preto está preso atrás dos peões."
    assert not {"respostas", "erros", "dica", "acerto"} & set(passos[0])   # a tela não recebe as respostas
    s = aberta["estado"]["sessao"]
    errado = cliente.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "a1a7"}).json()
    assert errado["certo"] is False and errado["retorno"] == "Quase: falta dar xeque."
    dica = cliente.post(f"/api/licoes/sessoes/{s}/dica").json()
    assert dica["tipo"] == "texto" and dica["texto"] == "Use a torre." and dica["estado"]["dicas"] == 1
    certo = cliente.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "a1a8"}).json()
    assert certo["certo"] and certo["retorno"] == "Isso! Mate do corredor."
    cliente.post(f"/api/licoes/sessoes/{s}/avancar")
    assert cliente.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "d5e7"}).json()["certo"]
    fim = cliente.post(f"/api/licoes/sessoes/{s}/avancar").json()["fim"]
    assert fim["estrelas"] == 2 and fim["primeira_vez"] and fim["proxima"] is None and fim["modulo"] is None
    assert fim["professor"] == {"autor": "Prof. Silva"} and (fim["erros"], fim["dicas"]) == (1, 1)
    feita = cliente.get("/api/licoes-professor").json()
    assert feita["licoes"][0]["situacao"] == "concluida" and feita["total"]["estrelas"] == 2
    # A trilha não muda (a lição do professor não é uma lição da trilha)
    assert cliente.get("/api/licoes").json()["total"]["concluidas"] == 0
    # Progresso: a seção "Lições dos professores"; o "O que fazer hoje" não fala delas
    progresso = cliente.get("/api/progresso").json()
    estudo = progresso["estudo"]["licoes_professor"]
    assert estudo["estrelas"] == 2 and estudo["lista"][0]["titulo"] == "Mates da aula 5"
    assert "prof:" not in json.dumps(progresso["plano"]) and "Mates da aula 5" not in json.dumps(progresso["plano"])
    # O dia de estudo contou
    assert progresso["dias"]["hoje"].get("licao", 0) >= 1
    # Refazer com 3 estrelas fica com o melhor; refazer pior não tira estrelas
    s = cliente.post("/api/licoes/prof:0123456789abcdef/abrir").json()["estado"]["sessao"]
    cliente.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "a1a8"})
    cliente.post(f"/api/licoes/sessoes/{s}/avancar")
    cliente.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "d5e7"})
    fim = cliente.post(f"/api/licoes/sessoes/{s}/avancar").json()["fim"]
    assert (fim["estrelas"], fim["melhor"], fim["primeira_vez"]) == (3, 3, False)


def test_dica_em_degraus_na_licao_importada(cliente):
    _importar(cliente)
    s = cliente.post("/api/licoes/prof:0123456789abcdef/abrir").json()["estado"]["sessao"]
    assert cliente.post(f"/api/licoes/sessoes/{s}/dica").json()["texto"] == "Use a torre."
    assert cliente.post(f"/api/licoes/sessoes/{s}/dica").json()["casa"] == "a1"
    resposta = cliente.post(f"/api/licoes/sessoes/{s}/dica").json()
    assert resposta["tipo"] == "resposta" and resposta["certo"] and resposta["estado"]["dicas"] == 3


def test_sessao_salva_continua_depois_de_fechar_e_versao_nova_recomeca(tmp_path):
    with TestClient(_app(tmp_path)) as c:
        _importar(c)
        s = c.post("/api/licoes/prof:0123456789abcdef/abrir").json()["estado"]["sessao"]
        c.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "a1a8"})
        c.post(f"/api/licoes/sessoes/{s}/avancar")
        c.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "g1h1"})   # erro no exercício 2
    with TestClient(_app(tmp_path)) as c:   # fechar e abrir o app
        r = c.post("/api/licoes/prof:0123456789abcdef/abrir").json()
        assert r["continuando"] and (r["estado"]["passo"], r["estado"]["erros"]) == (1, 1) and r["aviso"] is None
        # O professor manda uma versão nova (a mesma lista, outro exercício): atualiza sem duplicar e recomeça
        novo = arquivo()
        novo["passos"][1] = exercicio(GARFO_PRETAS, ["Ne2+"])
        assert _importar(c, novo)["situacao"] == "atualizada"
        assert _importar(c, novo)["situacao"] == "igual"
        assert len(c.get("/api/licoes-professor").json()["licoes"]) == 1
        r = c.post("/api/licoes/prof:0123456789abcdef/abrir").json()
        assert r["estado"]["passo"] == 0 and not r["continuando"]
        assert r["aviso"] == "O professor mandou uma versão nova desta lição, por isso ela recomeçou do início."
        assert r["licao"]["passos"][1]["orientacao"] == "brancas" and r["licao"]["passos"][1]["cor"] == "pretas"


def test_varias_listas_remover_e_os_erros_da_importacao(cliente):
    _importar(cliente)
    outra = arquivo(id="fedcba9876543210", titulo="Garfos")
    _importar(cliente, outra)
    titulos = [l["titulo"] for l in cliente.get("/api/licoes-professor").json()["licoes"]]
    assert sorted(titulos) == ["Garfos", "Mates da aula 5"]
    s = cliente.post("/api/licoes/prof:fedcba9876543210/abrir").json()["estado"]["sessao"]
    cliente.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "a1a7"})
    assert cliente.post("/api/licoes-professor/prof:fedcba9876543210/remover").json() == {"ok": True}
    assert cliente.post(f"/api/licoes/sessoes/{s}/avancar").status_code == 404   # a sessão saiu da memória
    assert cliente.post("/api/licoes/prof:fedcba9876543210/abrir").status_code == 404
    assert cliente.app.state.partidas.consultar(
        "SELECT COUNT(*) FROM sessoes_treino WHERE chave = 'prof:fedcba9876543210'")[0][0] == 0
    assert cliente.post("/api/licoes-professor/prof:fedcba9876543210/remover").status_code == 404
    # Arquivo estragado: a mensagem diz por quê e nada é gravado
    r = cliente.post("/api/licoes-professor/importar", json={"texto": texto(arquivo([exercicio(respostas=["Qd8"])]))})
    assert r.status_code == 400 and r.json()["erro"].startswith("Este arquivo não pôde ser aberto como lição: exercício 1")
    assert len(cliente.get("/api/licoes-professor").json()["licoes"]) == 1
    # Grande demais nem chega a ser lido
    assert cliente.post("/api/licoes-professor/importar", json={"texto": "x" * (lp.MAX_BYTES + 2000)}).status_code == 422
    # Um id que não é de lição do professor
    assert cliente.post("/api/licoes/prof:nada/abrir").status_code == 404


@com_stockfish
def test_experimentar_importa_neste_perfil(cliente):
    lista = cliente.post("/api/listas", json={"titulo": "Mates", "exercicios": [exercicio()]}).json()["lista"]
    r = cliente.post(f"/api/listas/{lista['id']}/experimentar").json()
    assert r["ok"] and r["licao"]["id"] == f"prof:{lista['uid']}" and r["licao"]["situacao"] == "nova"
    assert cliente.post(f"/api/licoes/prof:{lista['uid']}/abrir").json()["licao"]["titulo"] == "Mates"


def test_dois_perfis_com_listas_separadas(tmp_path):
    dados = tmp_path / "dados"
    app = AppPerfis(dados, pensar=False, agora=_agora, abrir_pasta=lambda pasta: None,
                    pasta_licoes_professor=tmp_path / "mesa", pasta_relatorio=tmp_path / "mesa")
    with TestClient(app) as c:
        c.post("/api/perfis", json={"nome": "Ana"})
        _importar(c)
        c.post("/api/listas", json={"titulo": "Do professor"})
        s = c.post("/api/licoes/prof:0123456789abcdef/abrir").json()["estado"]["sessao"]
        c.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "a1a7"})
        c.post("/api/perfis/p2/entrar")
        assert c.get("/api/licoes-professor").json()["licoes"] == [] and c.get("/api/listas").json()["listas"] == []
        assert c.post("/api/licoes/prof:0123456789abcdef/abrir").status_code == 404
        _importar(c, arquivo(titulo="A lista da Ana"))
        assert c.post("/api/licoes/prof:0123456789abcdef/abrir").json()["estado"]["erros"] == 0
        c.post("/api/perfis/p1/entrar")
        lista = c.get("/api/licoes-professor").json()["licoes"]
        assert [l["titulo"] for l in lista] == ["Mates da aula 5"]
        r = c.post("/api/licoes/prof:0123456789abcdef/abrir").json()
        assert r["continuando"] and r["estado"]["erros"] == 1
        assert [l["titulo"] for l in c.get("/api/listas").json()["listas"]] == ["Do professor"]


def test_interface_tem_as_telas_novas():
    from app.servidor.caminhos import WEB
    rotas = (WEB / "js" / "app.js").read_text(encoding="utf-8")
    assert "'/listas'" in rotas and "'/licoes-professor'" in rotas
    for arquivo_js in ("telas/listas.js", "telas/licoes-professor.js", "listas-comum.js"):
        assert (WEB / "js" / arquivo_js).is_file()


def test_o_chat_nao_manda_o_titulo_nem_o_autor_para_a_ia(tmp_path):
    """O título e o autor são texto livre de outra pessoa (podem ter nomes): o chat diz só que é uma lista de um
    professor."""
    from test_chat import MotorChat, pedido_do_usuario
    from test_ia import CHAVES, Provedores
    provedores = Provedores(groq=lambda pedido: "O rei preto está preso atrás dos peões.")
    app = _app(tmp_path, transporte_ia=provedores.transporte, exe_stockfish=tmp_path / "nao_existe.exe")
    app.state.chat.calc.motor = MotorChat()
    with TestClient(app) as c:
        c.post("/api/config/ia", json={"ligada": True, "provedores": {"groq": {"chave": CHAVES[0]}}})
        _importar(c, arquivo(titulo="Lista do João Pereira", autor="Prof. Maria Souza"))
        s = c.post("/api/licoes/prof:0123456789abcdef/abrir").json()["estado"]["sessao"]
        pergunta = {"tipo": "licao", "sessao": s, "fen": CORREDOR, "pergunta": "Qual é a ideia?"}
        assert c.post("/api/professor/perguntar", json=pergunta).status_code == 409   # durante o exercício, não
        c.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "a1a8"})
        r = c.post("/api/professor/perguntar", json={**pergunta, "fen": "R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 1"}).json()
        assert r["ok"] is True
        enviado = pedido_do_usuario(provedores.pedidos[-1][1])
        assert "feita por um professor (exercício 1 de 2)" in enviado
        assert "João" not in enviado and "Maria" not in enviado and "Lista do" not in enviado
