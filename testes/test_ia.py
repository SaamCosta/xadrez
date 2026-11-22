"""IA de explicações (subfase 5.1): configuração, cliente com fallback, conferidor, cache e API.

Nada vai para a internet: os provedores são um transporte HTTP falso (httpx.MockTransport).
"""

import json
import logging

import chess
import chess.engine
import chess.pgn
import httpx
import pytest
from fastapi.testclient import TestClient

from app.servidor import analise as an
from app.servidor import conferidor, ia
from app.servidor.config import carregar_config, salvar_config
from app.servidor.explicacoes_ia import ExplicacoesIA, dados_do_lance, limpar_markdown
from app.servidor.main import criar_app
from app.servidor.partidas import Partidas

CHAVE_GROQ = "gsk_teste_SEGREDO_1234567890abcd"
CHAVE_OR = "sk-or-v1-teste-SEGREDO-0987654321wxyz"
CHAVE_NV = "nvapi-teste-SEGREDO-5555555555efgh"
CHAVES = (CHAVE_GROQ, CHAVE_OR, CHAVE_NV)
HOSTS = {"api.groq.com": "groq", "openrouter.ai": "openrouter", "integrate.api.nvidia.com": "nvidia"}


def config_ia(ligada=True, chaves=True, ordem=None, tempo=25) -> dict:
    return ia.normalizar({
        "ligada": ligada,
        "ordem": ordem or ["groq", "openrouter", "nvidia"],
        "tempo_limite_s": tempo,
        "provedores": {"groq": {"chave": CHAVE_GROQ if chaves else ""},
                       "openrouter": {"chave": CHAVE_OR if chaves else ""},
                       "nvidia": {"chave": CHAVE_NV if chaves else ""}},
    })


def resposta_texto(texto: str) -> httpx.Response:
    return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": texto}}]})


class Provedores:
    """Transporte falso: cada provedor responde com o que estiver em `respostas[provedor]`
    (uma Response, um texto, uma exceção ou uma função do pedido). Guarda os pedidos feitos."""

    def __init__(self, **respostas):
        self.respostas = respostas
        self.pedidos: list[tuple[str, httpx.Request]] = []

    def __call__(self, pedido: httpx.Request) -> httpx.Response:
        provedor = HOSTS[pedido.url.host]
        self.pedidos.append((provedor, pedido))
        r = self.respostas.get(provedor, httpx.Response(500))
        if callable(r) and not isinstance(r, httpx.Response):
            r = r(pedido)
        if isinstance(r, Exception):
            raise r
        if isinstance(r, str):
            return resposta_texto(r)
        return r

    @property
    def transporte(self) -> httpx.MockTransport:
        return httpx.MockTransport(self)

    def quem(self) -> list[str]:
        return [p for p, _ in self.pedidos]


def cliente(provedores: Provedores, config: dict | None = None) -> ia.ClienteIA:
    config = config or config_ia()
    return ia.ClienteIA(lambda: config, transporte=provedores.transporte)


MENSAGENS = [{"role": "user", "content": "Explique."}]


# ---- Configuração -----------------------------------------------------------------------------

def test_publico_nunca_mostra_a_chave():
    publico = ia.publico(config_ia())
    texto = json.dumps(publico)
    assert not any(c in texto for c in CHAVES)
    groq = next(p for p in publico["provedores"] if p["id"] == "groq")
    assert groq["chave_configurada"] is True and groq["chave_final"] == "abcd"
    assert groq["modelo"] == groq["modelo_sugerido"] == ia.PROVEDORES["groq"]["modelo"]
    assert publico["com_chave"] == 3 and publico["ligada"] is True
    # chave curta: nem o final aparece
    curta = ia.publico({"provedores": {"groq": {"chave": "abcdefgh12"}}})
    assert next(p for p in curta["provedores"] if p["id"] == "groq")["chave_final"] is None


def test_padrao_e_valores_invalidos():
    padrao = ia.normalizar(None)
    assert padrao["ligada"] is False and padrao["ordem"] == ["groq", "openrouter", "nvidia"]
    assert all(p["chave"] == "" for p in padrao["provedores"].values())
    estranho = ia.normalizar({"ligada": "sim", "ordem": ["nvidia", "xyz", "nvidia"], "tempo_limite_s": 0,
                              "provedores": {"groq": {"chave": "tem espaço no meio", "modelo": "m; rm"}}})
    assert estranho["ligada"] is False and estranho["ordem"] == ["nvidia", "groq", "openrouter"]
    assert estranho["tempo_limite_s"] == ia.TEMPO_LIMITE_PADRAO
    assert estranho["provedores"]["groq"] == {"chave": "", "modelo": ia.PROVEDORES["groq"]["modelo"]}


def test_aplicar_mudancas():
    atual = config_ia(ligada=False)
    novo = ia.aplicar_mudancas(atual, {"ligada": True, "ordem": ["nvidia", "groq", "openrouter"],
                                       "tempo_limite_s": 40,
                                       "provedores": {"groq": {"chave": "", "modelo": "outro/modelo"},
                                                      "openrouter": {"apagar_chave": True},
                                                      "nvidia": {"chave": "  Bearer nvapi-NOVA-chave-123456  "}}})
    assert novo["ligada"] and novo["ordem"] == ["nvidia", "groq", "openrouter"] and novo["tempo_limite_s"] == 40
    assert novo["provedores"]["groq"] == {"chave": CHAVE_GROQ, "modelo": "outro/modelo"}  # chave vazia = mantém
    assert novo["provedores"]["openrouter"]["chave"] == ""
    assert novo["provedores"]["nvidia"]["chave"] == "nvapi-NOVA-chave-123456"
    # modelo vazio volta à sugestão
    assert ia.aplicar_mudancas(novo, {"provedores": {"groq": {"modelo": " "}}})["provedores"]["groq"]["modelo"] == \
        ia.PROVEDORES["groq"]["modelo"]
    with pytest.raises(ia.ErroConfigIA) as erro:
        ia.aplicar_mudancas(atual, {"provedores": {"groq": {"chave": "chave com espaço SEGREDO"}}})
    assert "SEGREDO" not in str(erro.value)
    with pytest.raises(ia.ErroConfigIA):
        ia.aplicar_mudancas(atual, {"ordem": ["groq", "nvidia"]})
    with pytest.raises(ia.ErroConfigIA):
        ia.aplicar_mudancas(atual, {"tempo_limite_s": 7})


# ---- Cliente e fallback -------------------------------------------------------------------------

def test_sucesso_formato_openai():
    provedores = Provedores(groq="Boa explicação.")
    resposta = cliente(provedores).conversar(MENSAGENS, max_tokens=300)
    assert resposta.texto == "Boa explicação." and resposta.provedor == "groq" and resposta.nome == "Groq"
    provedor, pedido = provedores.pedidos[0]
    assert str(pedido.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert pedido.headers["authorization"] == f"Bearer {CHAVE_GROQ}"
    corpo = json.loads(pedido.content)
    assert corpo["model"] == ia.PROVEDORES["groq"]["modelo"] and corpo["messages"] == MENSAGENS
    assert corpo["max_tokens"] == 300


@pytest.mark.parametrize("falha, motivo", [
    (httpx.Response(500), "servidor"),
    (httpx.Response(429), "limite"),
    (httpx.ReadTimeout("demorou"), "demora"),
    (httpx.ConnectError("sem rede"), "rede"),
    (httpx.Response(401), "chave"),
    (httpx.Response(200, json={"choices": []}), "vazia"),
    (httpx.Response(200, text="não é json"), "vazia"),
    ("   ", "vazia"),
])
def test_fallback_para_o_proximo(falha, motivo):
    provedores = Provedores(groq=falha, openrouter="Do OpenRouter.")
    resposta = cliente(provedores).conversar(MENSAGENS)
    assert resposta.provedor == "openrouter" and resposta.texto == "Do OpenRouter."
    assert provedores.quem() == ["groq", "openrouter"]
    assert resposta.tentativas[0].motivo == motivo and not resposta.tentativas[0].ok
    assert resposta.tentativas[1].ok


def test_ordem_e_provedor_sem_chave():
    config = config_ia(ordem=["nvidia", "openrouter", "groq"])
    config["provedores"]["nvidia"]["chave"] = ""
    provedores = Provedores(openrouter="ok", groq="não deveria")
    resposta = cliente(provedores, config).conversar(MENSAGENS)
    assert resposta.provedor == "openrouter" and provedores.quem() == ["openrouter"]
    assert resposta.tentativas[0].motivo == "sem_chave"


def test_todos_falham():
    provedores = Provedores(groq=httpx.Response(503), openrouter=httpx.Response(429),
                            nvidia=httpx.ReadTimeout("demorou"))
    with pytest.raises(ia.IAIndisponivel) as erro:
        cliente(provedores, config_ia(tempo=10)).conversar(MENSAGENS)
    assert [t.motivo for t in erro.value.tentativas] == ["servidor", "limite", "demora"]
    mensagem = erro.value.mensagem
    assert "A IA não respondeu" in mensagem and "limite de uso" in mensagem and "10 s" in mensagem
    assert not any(c in mensagem for c in CHAVES)


def test_sem_nenhuma_chave():
    provedores = Provedores()
    with pytest.raises(ia.IAIndisponivel, match="Nenhum provedor de IA tem chave"):
        cliente(provedores, config_ia(chaves=False)).conversar(MENSAGENS)
    assert provedores.pedidos == []


def test_tira_o_pensamento_do_modelo():
    provedores = Provedores(groq="<think>calculando Cf7…</think>\nO lance foi bom.")
    assert cliente(provedores).conversar(MENSAGENS).texto == "O lance foi bom."


def test_resposta_rejeitada_passa_ao_proximo():
    provedores = Provedores(groq="ruim", openrouter="bom")

    def aceitar(texto):
        if texto == "ruim":
            raise ia.RespostaRejeitada("citou lances que não estão na análise (Cf7).")
        return texto.upper()
    resposta = cliente(provedores).conversar(MENSAGENS, aceitar=aceitar)
    assert resposta.texto == "BOM" and resposta.tentativas[0].motivo == "rejeitada"
    assert "Groq foi descartada" in resposta.tentativas[0].mensagem


def test_testar_conexao():
    provedores = Provedores(groq=httpx.Response(401), openrouter="ok", nvidia=httpx.Response(404))
    c = cliente(provedores)
    errado = c.testar("groq", chave="gsk_chave_errada_SEGREDO_xyz")
    assert errado == {"ok": False, "mensagem": "O Groq recusou a chave. Confira se ela foi copiada inteira."}
    assert provedores.pedidos[-1][1].headers["authorization"] == "Bearer gsk_chave_errada_SEGREDO_xyz"
    assert c.testar("openrouter")["ok"] is True
    assert "modelo" in c.testar("nvidia", modelo="nao/existe")["mensagem"]
    assert json.loads(provedores.pedidos[-1][1].content)["model"] == "nao/existe"
    with pytest.raises(ia.ErroConfigIA):
        c.testar("groq", chave="chave com espaço")


# ---- Conferidor ---------------------------------------------------------------------------------

FEN_DH4 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"


def test_conferidor_portugues_e_ingles():
    permitidos = ["Qh4", "Nc6", "Nxh4", "Bb5"]
    c = conferidor.conferir("Você jogou 2... Dh4?? e o computador respondeu 3. Cxh4. Melhor era Nc6.", permitidos)
    assert [x.lance for x in c.citacoes] == ["Dh4", "Cxh4", "Nc6"] and c.inventados == []
    c = conferidor.conferir("Depois de Cf6 ou Bc5 o jogo segue.", permitidos, FEN_DH4)
    assert c.inventados == ["Cf6", "Bc5"]
    assert [x.legal for x in c.citacoes] == [True, True]
    assert conferidor.conferir("Dd4 ganhava tudo.", permitidos, FEN_DH4).citacoes[0].legal is False


def test_conferidor_r_e_rei_ou_torre():
    assert conferidor.conferir("Re1 protege.", ["Ke1"]).inventados == []  # rei, em português
    assert conferidor.conferir("Re1 protege.", ["Re1"]).inventados == []  # torre (rook), em inglês
    assert conferidor.conferir("Te1 protege.", ["Re1"]).inventados == []
    assert conferidor.conferir("Re1 protege.", ["Qe1"]).inventados == ["Re1"]


def test_conferidor_casas_e_roque():
    permitidos = ["e4", "O-O"]
    texto = "O bispo de e3 ficou sem defesa e a casa f7 é fraca; jogue e4 e depois 0-0, indo para g1."
    assert conferidor.conferir(texto, permitidos).inventados == []
    assert conferidor.conferir("O melhor era d4.", permitidos).inventados == ["d4"]
    assert conferidor.conferir("Faça O-O-O agora.", permitidos).inventados == ["O-O-O"]
    assert conferidor.conferir("Promova com e8=D.", ["e8=Q"]).inventados == []
    assert conferidor.conferir("Promova com e8D+.", ["e8=Q+"]).inventados == []


def test_conferidor_frases_e_limpeza():
    assert conferidor.frases("Você jogou 5. Dg4?? Foi ruim. Depois 5... Cxg4 ganhou a dama!") == [
        "Você jogou 5. Dg4??", "Foi ruim.", "Depois 5... Cxg4 ganhou a dama!"]
    texto = "A dama ficou sem defesa. O melhor era Cc6. Também havia Cf6, que ganhava tudo. Proteja suas peças."
    limpeza = conferidor.limpar(texto, ["Nc6"])
    assert limpeza.texto == "A dama ficou sem defesa. O melhor era Cc6. Proteja suas peças."
    assert limpeza.inventados == ["Cf6"] and limpeza.removidas == 1 and 0.5 < limpeza.proporcao < 1
    lista = "1. Cuidado com Dh4.\n2. Jogue Cf6 sempre.\n3. Desenvolva as peças."
    assert conferidor.limpar(lista, ["Qh4"]).texto == "1. Cuidado com Dh4.\n3. Desenvolva as peças."


def test_limpar_markdown():
    assert limpar_markdown("## Título\n**Dh4** foi um *erro*.\n- item") == "Título\nDh4 foi um *erro*.\nitem"


# ---- Explicações com uma partida analisada (sem Stockfish) --------------------------------------

LANCES = "e4 e5 Nf3 Qh4 Nxh4"
# Avaliação (brancas, centipeões) e linha do computador de cada posição: a inicial e depois de cada lance
AVALIACOES = [(30, "e4 e5"), (30, "e5 Nf3"), (30, "Nf3 Nc6"), (35, "Nc6 Bb5"), (900, "Nxh4 Nf6"), (900, "Nc6 Nf3")]


class MotorFalso:
    """Devolve as avaliações de AVALIACOES pela ordem das posições (cada partida é lida do começo)."""

    def __init__(self, avaliacoes):
        self.avaliacoes = avaliacoes
        self.indice = 0

    def analisar(self, board, limite, jogo=None, prioridade=None):
        cp, pv = self.avaliacoes[self.indice]
        self.indice += 1
        copia = board.copy(stack=False)
        lances = []
        for san in pv.split():
            lances.append(copia.parse_san(san))
            copia.push(lances[-1])
        return [{"score": chess.engine.PovScore(chess.engine.Cp(cp), chess.WHITE), "pv": lances}]


def partida_analisada(partidas: Partidas, avaliacoes=AVALIACOES, pid: int | None = None) -> int:
    board = chess.Board()
    for san in LANCES.split():
        board.push_san(san)
    if pid is None:
        pid = partidas.executar(
            "INSERT INTO partidas (iniciada_em, terminada_em, modo, nivel, cor_jogador, resultado, motivo_fim,"
            " fen_inicial, pgn, lances) VALUES ('2026-11-20T10:00:00', '2026-11-20T10:05:00', 'treino', 2,"
            " 'brancas', '1-0', 'desistência', ?, ?, 5)",
            (chess.STARTING_FEN, str(chess.pgn.Game.from_board(board)))).lastrowid
    limite = chess.engine.Limit(depth=12)
    an.gravar(partidas, pid, an.analisar_lances(MotorFalso(avaliacoes), board, limite), limite)
    return pid


@pytest.fixture
def partidas():
    p = Partidas()
    yield p
    p.fechar()


def explicacoes(partidas, provedores, config=None) -> ExplicacoesIA:
    return ExplicacoesIA(partidas, cliente(provedores, config))


def test_prompt_tem_os_dados_e_nada_calculado(partidas):
    pid = partida_analisada(partidas)
    linhas = partidas.consultar("SELECT * FROM analises_lances WHERE partida_id = ? ORDER BY ply", (pid,))
    motivos = an.motivos_gravados(partidas, pid, linhas)
    dados = dados_do_lance(linhas, 3, motivos[3], chess.WHITE)
    texto = dados["mensagens"][1]["content"]
    assert "Lance jogado: 2... Dh4" in texto and "capivarada" in texto
    assert "Melhor lance segundo o computador: Cc6" in texto
    assert "2... Cc6 3. Bb5" in texto  # a linha do computador, em português e numerada
    assert "3. Cxh4 Cf6" in texto  # a resposta do adversário (linha do lance seguinte)
    assert "o computador, adversário do aluno" in texto
    assert "podia capturá-la de graça com Cxh4" in texto  # a frase da 2.3
    assert f"FEN): {FEN_DH4}" in texto and "dama em d8" in texto
    assert "vantagem" in texto or "equilibrada" in texto
    assert "centipe" not in texto.split("DADOS")[1].split("Explique")[0]
    assert set(dados["permitidos"]) >= {"Qh4", "Nc6", "Bb5", "Nxh4", "Nf6"}
    assert "Não invente lances" in dados["mensagens"][0]["content"]


def test_explicar_e_guardar(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq="A dama foi para h4 sem defesa. O cavalo capturou com Cxh4. Melhor era Cc6.")
    e = explicacoes(partidas, provedores)
    r = e.explicar(pid, 4)
    assert r["origem"] == "ia" and r["nome"] == "Groq" and r["avisos"] == [] and r["guardada"] is False
    assert "Cxh4" in r["texto"]
    # a segunda vez vem do banco, sem pedir de novo
    assert e.explicar(pid, 4)["guardada"] is True and len(provedores.pedidos) == 1
    assert e.guardadas(pid)["lances"][4]["texto"] == r["texto"]
    assert e.guardadas(pid)["ia"] == {"ligada": True, "com_chave": 3}
    # "refazer" pede de novo
    e.explicar(pid, 4, refazer=True)
    assert len(provedores.pedidos) == 2


def test_lance_inventado_e_tirado_com_aviso(partidas):
    pid = partida_analisada(partidas)
    texto = ("A dama foi para h4, onde ficava sem defesa. O computador capturou com Cxh4. "
             "Também era bom jogar Bc5, que atacava f2. O melhor era Cc6, desenvolvendo.")
    r = explicacoes(partidas, Provedores(groq=texto)).explicar(pid, 4)
    assert "Bc5" not in r["texto"] and "Cc6" in r["texto"] and "Cxh4" in r["texto"]
    assert r["avisos"] and "Bc5" in r["avisos"][0] and "tirada" in r["avisos"][0]


def test_resposta_cheia_de_lances_inventados_vai_ao_proximo(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq="Jogue Bc5. Depois Cf6. Então Dxf2#.", openrouter="Melhor era Cc6, sem pressa.")
    r = explicacoes(partidas, provedores).explicar(pid, 4)
    assert r["origem"] == "ia" and r["nome"] == "OpenRouter" and r["texto"] == "Melhor era Cc6, sem pressa."


def test_todos_falham_fica_a_frase_automatica(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq=httpx.Response(500), openrouter=httpx.Response(429),
                            nvidia="Bc5 e Cf6 e Dxf2#, sempre.")
    r = explicacoes(partidas, provedores).explicar(pid, 4)
    assert r["origem"] == "automatica"
    assert r["texto"] == ("O computador levou a dama para h4, onde ela ficava sem defesa: você podia capturá-la "
                          "de graça com Cxh4.")
    assert "Fica valendo a explicação automática" in r["mensagem"]
    assert [t["motivo"] for t in r["tentativas"]] == ["servidor", "limite", "rejeitada"]
    assert partidas.consultar("SELECT explicacao_ia FROM analises_lances WHERE partida_id = ? AND ply = 4",
                              (pid,))[0][0] is None


def test_ia_desligada_nao_pede_nada(partidas):
    pid = partida_analisada(partidas)
    provedores = Provedores(groq="não deveria")
    r = explicacoes(partidas, provedores, config_ia(ligada=False)).explicar(pid, 4)
    assert r["origem"] == "automatica" and "desligada" in r["mensagem"] and provedores.pedidos == []


def test_analisar_de_novo_preserva_ou_invalida(partidas):
    pid = partida_analisada(partidas)
    e = explicacoes(partidas, Provedores(groq="Melhor era Cc6.", openrouter="x"))
    e.explicar(pid, 4)
    e.explicar(pid, 5)
    e.resumir(pid)
    # mesma análise de novo: as explicações continuam valendo
    partida_analisada(partidas, pid=pid)
    guardadas = e.guardadas(pid)
    assert set(guardadas["lances"]) == {4, 5} and guardadas["resumo"] is not None
    # análise diferente no lance 5 (outra linha do computador): só a do lance 5 deixa de valer
    # (a do lance 4 recebe a linha do 5 como "resposta", então também muda)
    outras = list(AVALIACOES)
    outras[4] = (900, "Nxh4 Nc6")
    partida_analisada(partidas, outras, pid=pid)
    guardadas = e.guardadas(pid)
    assert 5 not in guardadas["lances"] and 4 not in guardadas["lances"]
    outras = list(AVALIACOES)
    outras[1] = (40, "e5 Nf3")  # muda só o lance 1 (e 0, pela resposta): 4 e 5 continuam
    partida_analisada(partidas, pid=pid)
    e.explicar(pid, 4)
    e.explicar(pid, 5)
    partida_analisada(partidas, outras, pid=pid)
    assert set(e.guardadas(pid)["lances"]) == {4, 5}
    # o JSON continua no banco mesmo quando não vale (é trocado quando o jogador pedir de novo)
    assert partidas.consultar("SELECT COUNT(*) FROM analises_lances WHERE partida_id = ? AND explicacao_ia IS NOT NULL",
                              (pid,))[0][0] == 2


def test_resumo_da_partida(partidas):
    pid = partida_analisada(partidas)
    # o jogador (brancas) não errou: o resumo vai assim mesmo
    provedores = Provedores(groq="1. Você puniu Dh4 com Cxh4.\n2. Desenvolva as peças.\n3. Jogue Bc4 cedo.")
    e = explicacoes(partidas, provedores)
    r = e.resumir(pid)
    assert r["origem"] == "ia" and r["texto"] == "1. Você puniu Dh4 com Cxh4.\n2. Desenvolva as peças."
    assert "Bc4" in r["avisos"][0]
    pedido = json.loads(provedores.pedidos[0][1].content)["messages"][1]["content"]
    assert "1. e4 e5 2. Cf3 Dh4 3. Cxh4" in pedido and "nível 2" in pedido and "o aluno venceu" in pedido
    assert "não cometeu imprecisões" in pedido
    assert e.resumir(pid)["guardada"] is True and len(provedores.pedidos) == 1


def test_resumo_automatico_quando_a_ia_falha(partidas):
    pid = partida_analisada(partidas)
    partidas.executar("UPDATE partidas SET cor_jogador = 'pretas' WHERE id = ?", (pid,))
    r = explicacoes(partidas, Provedores(groq=httpx.ConnectError("sem rede"),
                                         openrouter=httpx.ConnectError("sem rede"),
                                         nvidia=httpx.ConnectError("sem rede"))).resumir(pid)
    assert r["origem"] == "automatica" and "internet" in r["mensagem"]
    assert r["texto"].startswith("1. 2... Dh4??: Você levou a dama para h4")


# ---- API, log e a chave -------------------------------------------------------------------------

def test_api_configuracoes_e_explicacoes_sem_vazar_a_chave(tmp_path):
    dados = tmp_path / "dados"

    def openrouter(pedido):
        if "aprendizados" in pedido.content.decode("utf-8"):
            return "1. Você capturou a dama com Cxh4.\n2. Olhe as peças soltas.\n3. Desenvolva as peças."
        return "Melhor era Cc6, desenvolvendo o cavalo."
    provedores = Provedores(groq=httpx.Response(401), openrouter=openrouter)
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", transporte_ia=provedores.transporte)
    raiz = logging.getLogger()
    nivel = raiz.level
    respostas = []
    try:
        with TestClient(app) as c:
            raiz.setLevel(logging.DEBUG)  # até o DEBUG do httpx/httpcore: nada pode levar a chave

            def guardar(r):
                respostas.append(r.text)
                return r
            config = guardar(c.get("/api/config")).json()
            assert config["ia"]["ligada"] is False and config["ia"]["com_chave"] == 0
            assert config["analise"]["automatica"] is True and config["analise"]["profundidade"] == 16
            # a chave errada no "Testar conexão" (ainda não salva)
            teste = guardar(c.post("/api/config/ia/testar", json={"provedor": "groq", "chave": CHAVE_GROQ})).json()
            assert teste == {"ok": False, "mensagem": "O Groq recusou a chave. Confira se ela foi copiada inteira."}
            assert carregar_config(dados / "config.json")["ia"]["provedores"]["groq"]["chave"] == ""
            # salvar as chaves e ligar a IA
            novo = guardar(c.post("/api/config/ia", json={
                "ligada": True, "provedores": {"groq": {"chave": CHAVE_GROQ}, "openrouter": {"chave": CHAVE_OR}}})).json()
            assert novo["ia"]["ligada"] is True and novo["ia"]["com_chave"] == 2
            gravado = carregar_config(dados / "config.json")["ia"]["provedores"]
            assert gravado["groq"]["chave"] == CHAVE_GROQ and gravado["openrouter"]["chave"] == CHAVE_OR
            # chave inválida: mensagem amigável, sem repetir a chave
            ruim = guardar(c.post("/api/config/ia", json={"provedores": {"nvidia": {"chave": "tem espaço SEGREDO x"}}}))
            assert ruim.status_code == 400 and "SEGREDO" not in ruim.text
            # pedido que não passa na validação (o log não pode gravar o valor recebido)
            guardar(c.post("/api/config/ia", json={"provedores": {"groq": {"chave": ["SEGREDO-na-lista", CHAVE_NV]}}}))
            # análise
            analise = guardar(c.post("/api/config/analise", json={"automatica": False, "profundidade": 12})).json()
            assert analise["analise"]["automatica"] is False and analise["analise"]["profundidade"] == 12
            assert guardar(c.post("/api/config/analise", json={"profundidade": 13})).status_code == 400
            assert carregar_config(dados / "config.json")["analise"]["profundidade"] == 12

            # explicar um lance pela API: o Groq recusa a chave, o OpenRouter responde
            pid = partida_analisada(app.state.partidas)
            r = guardar(c.post(f"/api/partidas/{pid}/ia/explicar", json={"ply": 4})).json()
            assert r["origem"] == "ia" and r["nome"] == "OpenRouter" and "Cc6" in r["texto"]
            ia_partida = guardar(c.get(f"/api/partidas/{pid}/ia")).json()
            assert ia_partida["lances"]["4"]["texto"] == r["texto"] and ia_partida["ia"]["com_chave"] == 2
            resumo = guardar(c.post(f"/api/partidas/{pid}/ia/resumo")).json()
            assert resumo["origem"] == "ia"
            assert guardar(c.post("/api/partidas/999/ia/explicar", json={"ply": 1})).status_code == 404
            # apagar a chave
            apagada = guardar(c.post("/api/config/ia", json={"provedores": {"groq": {"apagar_chave": True}}})).json()
            assert apagada["ia"]["com_chave"] == 1
    finally:
        raiz.setLevel(nivel)
    for h in raiz.handlers:
        h.flush()
    log = (dados / "logs" / "app.log").read_text(encoding="utf-8")
    assert "IA: Groq falhou (chave, HTTP 401)" in log and "IA: OpenRouter" in log
    for texto in [log, *respostas]:
        assert not any(chave in texto for chave in CHAVES)
        assert "SEGREDO" not in texto
        assert "Bearer" not in texto and "authorization" not in texto.lower()


def test_config_antigo_ganha_a_secao_da_ia(tmp_path):
    arquivo = tmp_path / "config.json"
    salvar_config(arquivo, {"analise": {"automatica": False}})
    config = carregar_config(arquivo)
    assert config["ia"]["ligada"] is False and config["ia"]["provedores"]["groq"]["chave"] == ""
    assert config["analise"]["automatica"] is False and config["analise"]["profundidade"] == 16
