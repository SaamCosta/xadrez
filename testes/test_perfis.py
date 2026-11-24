"""Perfis (8.3): a mudança do usuário de antes da 8.3 para o primeiro perfil (nada perdido: banco, config,
backups), o config dividido (chaves e janela compartilhadas), dois perfis com dados separados, trocar de
perfil com um treino e uma análise em andamento, o backup e o restaurar com perfis, apagar um perfil, o
instalador e o relatório de problema sem os nomes."""

import json
import sqlite3
import time
import zipfile
from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from app.servidor import backup, banco, perfis, relatorio
from app.servidor.caminhos import STOCKFISH
from app.servidor.config import PADRAO, _mesclar, atualizar_config, carregar_config
from app.servidor.instancia import Trava
from app.servidor.perfis_app import AppPerfis
from ferramentas import instalar_pacote, restaurar_backup

from test_licoes import LICAO_A, LICAO_B
from test_licoes import escrever as escrever_licoes

AGORA = datetime(2026, 11, 24, 10, 0, 0)
CHAVE = "nvapi-FALSA-abc123def456ghi789jkl"
CONFIG_ANTIGO = {
    "janela": {"largura": 1100, "altura": 760, "x": 10, "y": 20, "maximizada": False},
    "interface": {"fonte": "grande"},
    "nova_partida": {"nivel": 3, "cor": "pretas", "modo": "livre", "relogio": "5+3"},
    "analise": {"automatica": False, "profundidade": 14, "tempo_por_lance_s": None},
    "ia": {"ligada": True, "ordem": ["nvidia", "groq", "openrouter"], "tempo_limite_s": 40,
           "provedores": {"nvidia": {"chave": CHAVE, "modelo": "nvidia/nemotron-3-ultra-550b-a55b"}}},
    "importacao": {"lichess": {"usuario": "joao_xadrez99", "desde": 1700000000000, "ultima_em": "2026-11-20T10:00:00"},
                   "chesscom": {"usuario": "", "desde": None, "ultima_em": None}},
    "boas_vindas": {"feita": True, "pulada": False, "em": "2026-11-10T09:00:00", "regras": "sim",
                    "experiencia": "as_vezes", "ponto_de_partida": "puzzles", "nivel": 2},
    "novidades": {"versao_vista": "1.5.0"},
}


def _agora():
    return AGORA


def _instalacao_antiga(tmp_path, partidas: int = 4):
    """Uma pasta de dados de antes da 8.3: banco com linhas em várias tabelas, config com tudo e um backup antigo."""
    dados = tmp_path / "dados"
    dados.mkdir(parents=True)
    banco.preparar_banco(dados / "xadrez.db")
    conexao = banco.conectar(dados / "xadrez.db")
    with conexao:
        for i in range(partidas):
            conexao.execute("INSERT INTO partidas (iniciada_em, modo, nivel, cor_jogador, resultado, pgn, lances) "
                            "VALUES (?, 'treino', 2, 'brancas', '1-0', '1. e4 e5 *', 2)", (f"2026-11-0{i + 1}T10:00:00",))
        conexao.execute("INSERT INTO posicoes (titulo, anotacao, pasta, fen, orientacao, desenhos, criada_em, atualizada_em) "
                        "VALUES ('Aula', '', 'Aula 1', '8/8/8/8/8/8/8/K6k w - - 0 1', 'brancas', '[]', '2026-11-01', '2026-11-01')")
        conexao.execute("INSERT INTO sessoes_treino (tipo, chave, versao, estado, atualizada_em) "
                        "VALUES ('licao', 'a', 'x', '{}', '2026-11-01')")
        conexao.execute("INSERT INTO dias_de_estudo (data, tipo, vezes) VALUES ('2026-11-01', 'licao', 2)")
    conexao.close()
    (dados / "config.json").write_text(json.dumps(CONFIG_ANTIGO), encoding="utf-8")
    (dados / "backups").mkdir()
    (dados / "backups" / "manual-2026-11-01-100000.zip").write_bytes(b"backup antigo")
    return dados


def _contagens(arquivo):
    return {k: v for k, v in perfis.contagens(arquivo).items()}


# ---- A mudança para os perfis ---------------------------------------------------------------------

def test_migracao_leva_tudo_para_o_primeiro_perfil(tmp_path):
    dados = _instalacao_antiga(tmp_path)
    antes = _contagens(dados / "xadrez.db")
    o_que_o_app_lia = _mesclar(PADRAO, CONFIG_ANTIGO)

    resultado = perfis.preparar(dados, _agora)

    assert resultado["migrado"] and resultado["perfil"] == "p1"
    assert not (dados / "xadrez.db").exists() and not (dados / "xadrez.db-wal").exists()
    novo = dados / "perfis" / "p1" / "xadrez.db"
    assert _contagens(novo) == antes                                   # nenhuma linha perdida
    # O config que o app lê no perfil é o mesmo de antes (com as chaves vindas do de fora)
    assert carregar_config(dados / "perfis" / "p1" / "config.json") == o_que_o_app_lia
    de_fora = json.loads((dados / "config.json").read_text(encoding="utf-8"))
    assert set(de_fora) == {"janela", "ia", "perfis"}
    assert de_fora["ia"]["provedores"]["nvidia"]["chave"] == CHAVE      # a chave ficou no de fora
    assert de_fora["perfis"]["lista"] == [{"id": "p1", "nome": "Jogador 1", "criado_em": "2026-11-24T10:00:00"}]
    do_perfil = json.loads((dados / "perfis" / "p1" / "config.json").read_text(encoding="utf-8"))
    assert "ia" not in do_perfil and "janela" not in do_perfil
    assert do_perfil["importacao"]["lichess"]["usuario"] == "joao_xadrez99"
    # Os backups antigos continuam e o novo (antes de mudar) tem o banco inteiro como estava
    assert (dados / "backups" / "manual-2026-11-01-100000.zip").read_bytes() == b"backup antigo"
    feito = dados / "backups" / resultado["backup"]
    assert feito.name.startswith("antes-de-atualizar-")
    with zipfile.ZipFile(feito) as z:
        assert {"xadrez.db", "config.json"} <= set(z.namelist())
        z.extract("xadrez.db", tmp_path / "copia")
    assert _contagens(tmp_path / "copia" / "xadrez.db") == antes
    # De novo: nada a fazer
    assert perfis.preparar(dados, _agora)["migrado"] is False
    assert _contagens(novo) == antes


def test_instalacao_nova_ganha_o_primeiro_perfil_sem_backup(tmp_path):
    dados = tmp_path / "dados"
    resultado = perfis.preparar(dados, _agora)
    assert resultado == {"migrado": False, "perfil": "p1", "backup": None, "contagens": None}
    assert perfis.listar(dados)[0]["nome"] == "Jogador 1"
    assert (dados / "perfis" / "p1").is_dir()
    assert not (dados / "backups").exists()


def test_migracao_que_nao_confere_volta_como_estava(tmp_path, monkeypatch):
    dados = _instalacao_antiga(tmp_path)
    antes = _contagens(dados / "xadrez.db")
    config_antes = (dados / "config.json").read_bytes()
    original = perfis.contagens
    chamadas = []

    def contagens_erradas(arquivo):
        chamadas.append(arquivo)
        valor = original(arquivo)
        if len(chamadas) == 2:            # a conferência depois de mudar de pasta
            valor["partidas"] += 1
        return valor

    monkeypatch.setattr(perfis, "contagens", contagens_erradas)
    with pytest.raises(perfis.ErroPerfil, match="nada foi mudado"):
        perfis.preparar(dados, _agora)
    monkeypatch.setattr(perfis, "contagens", original)
    assert _contagens(dados / "xadrez.db") == antes
    assert (dados / "config.json").read_bytes() == config_antes
    assert not (dados / "perfis" / "p1" / "xadrez.db").exists()
    assert not perfis.usa_perfis(dados)
    # Depois, a mudança funciona (o backup de antes ficou)
    assert perfis.preparar(dados, _agora)["migrado"]


def test_banco_dos_dois_lados_nao_e_mexido(tmp_path):
    dados = _instalacao_antiga(tmp_path)
    (dados / "perfis" / "p1").mkdir(parents=True)
    (dados / "perfis" / "p1" / "xadrez.db").write_bytes(b"outro")
    with pytest.raises(perfis.ErroPerfil):
        perfis.preparar(dados, _agora)
    assert (dados / "xadrez.db").is_file() and (dados / "perfis" / "p1" / "xadrez.db").read_bytes() == b"outro"


# ---- Config dividido e nomes ----------------------------------------------------------------------

def test_config_do_perfil_com_as_secoes_compartilhadas(tmp_path):
    dados = _instalacao_antiga(tmp_path)
    perfis.preparar(dados, _agora)
    p2 = perfis.criar(dados, "Ana", _agora)
    cfg1 = dados / "perfis" / "p1" / "config.json"
    cfg2 = dados / "perfis" / p2["id"] / "config.json"
    # A chave colada num perfil vale para os dois; a letra é de cada um
    atualizar_config(cfg2, lambda c: c["ia"]["provedores"].update({"groq": {"chave": "gsk_outra", "modelo": "m"}}))
    atualizar_config(cfg2, lambda c: c["interface"].update({"fonte": "muito_grande"}))
    assert carregar_config(cfg1)["ia"]["provedores"]["groq"]["chave"] == "gsk_outra"
    assert carregar_config(cfg1)["interface"]["fonte"] == "grande"
    assert carregar_config(cfg2)["interface"]["fonte"] == "muito_grande"
    assert "ia" not in json.loads(cfg2.read_text(encoding="utf-8"))
    # A janela grava no de fora sem estragar a lista dos perfis nem levar as seções dos perfis
    atualizar_config(dados / "config.json", lambda c: c.__setitem__("janela", {"largura": 900}))
    de_fora = json.loads((dados / "config.json").read_text(encoding="utf-8"))
    assert set(de_fora) == {"janela", "ia", "perfis"} and len(de_fora["perfis"]["lista"]) == 2


def test_nomes_dos_perfis(tmp_path):
    dados = tmp_path / "dados"
    perfis.preparar(dados, _agora)
    with pytest.raises(perfis.ErroPerfil, match="Escreva"):
        perfis.criar(dados, "   ", _agora)
    with pytest.raises(perfis.ErroPerfil, match="até 30"):
        perfis.criar(dados, "x" * 31, _agora)
    with pytest.raises(perfis.ErroPerfil, match="Já existe"):
        perfis.criar(dados, "  jogador   1 ", _agora)
    joao = perfis.criar(dados, "João\tSilva\n", _agora)
    assert joao == {"id": "p2", "nome": "João Silva", "criado_em": "2026-11-24T10:00:00"}
    with pytest.raises(perfis.ErroPerfil, match="Já existe"):
        perfis.criar(dados, "JOAO SILVA", _agora)
    assert perfis.renomear(dados, "p2", "João S.")["nome"] == "João S."
    perfis.renomear(dados, "p2", "joão s.")      # o próprio nome, mudando só as maiúsculas
    with pytest.raises(perfis.ErroPerfil):
        perfis.pasta_do_perfil(dados, "../p1")
    # Um id apagado não volta
    perfis.apagar(dados, "p2", ativo="p1")
    assert perfis.criar(dados, "Outro", _agora)["id"] == "p3"


# ---- O app com perfis -----------------------------------------------------------------------------

def _app(dados, **extras):
    return AppPerfis(dados, pensar=False, agora=_agora, abrir_pasta=lambda pasta: None,
                     pasta_relatorio=dados.parent / "mesa", **extras)


def test_app_migra_ao_abrir_e_dois_perfis_tem_dados_separados(tmp_path):
    dados = _instalacao_antiga(tmp_path)
    with TestClient(_app(dados)) as c:
        s = c.get("/api/perfis").json()
        assert s["perfis"] == [{"id": "p1", "nome": "Jogador 1", "ativo": True}] and s["perguntar"] is False
        assert c.get("/api/partidas").json()["partidas"].__len__() == 4
        assert c.get("/api/config/interface").json()["fonte"] == "grande"
        criado = c.post("/api/perfis", json={"nome": "Ana"}).json()["criado"]
        assert criado == {"id": "p2", "nome": "Ana"}
        assert c.post("/api/perfis/p2/entrar").json()["nome_ativo"] == "Ana"
        # O perfil novo começa do zero: boas-vindas, letra normal, nenhuma partida; as chaves da IA valem
        assert c.post("/api/inicio").json()["boas_vindas"] is True
        assert c.get("/api/config/interface").json()["fonte"] == "normal"
        assert c.get("/api/partidas").json()["partidas"] == []
        provedores = {p["id"]: p for p in c.get("/api/config").json()["ia"]["provedores"]}
        assert provedores["nvidia"]["chave_configurada"] is True
        c.post("/api/config/interface", json={"fonte": "pequena"})
        c.post("/api/posicoes", json={"titulo": "Só da Ana", "fen": "8/8/8/8/8/8/8/K6k w - - 0 1"})
        assert len(c.get("/api/posicoes").json()["posicoes"]) == 1
        c.post("/api/perfis/p1/entrar")
        assert c.get("/api/config/interface").json()["fonte"] == "grande"
        assert [p["titulo"] for p in c.get("/api/posicoes").json()["posicoes"]] == ["Aula"]
        assert len(c.get("/api/partidas").json()["partidas"]) == 4
    # Abrindo de novo com dois perfis: pergunta quem vai jogar (e abre o último escolhido)
    with TestClient(_app(dados)) as c:
        s = c.get("/api/perfis").json()
        assert s["perguntar"] is True and s["ativo"] == "p1"
        assert c.post("/api/perfis/p1/entrar").json()["perguntar"] is False
        c.post("/api/perfis/p2/entrar")
    with TestClient(_app(dados)) as c:
        assert c.get("/api/perfis").json()["ativo"] == "p2"


def test_trocar_de_perfil_com_um_treino_em_andamento(tmp_path):
    dados = tmp_path / "dados"
    licoes = escrever_licoes(tmp_path / "licoes", [[LICAO_A, LICAO_B]])
    with TestClient(_app(dados, pasta_licoes=licoes)) as c:
        c.post("/api/perfis", json={"nome": "Ana"})
        s = c.post("/api/licoes/a/abrir").json()["estado"]["sessao"]
        c.post(f"/api/licoes/sessoes/{s}/avancar")
        c.post(f"/api/licoes/sessoes/{s}/avancar")
        assert c.post(f"/api/licoes/sessoes/{s}/lance", json={"uci": "d1d7"}).json()["certo"] is False
        c.post("/api/perfis/p2/entrar")
        # A sessão do outro perfil não existe aqui (nem na memória, nem no banco)
        assert c.post(f"/api/licoes/sessoes/{s}/avancar").status_code == 404
        assert c.post("/api/licoes/a/abrir").json()["estado"]["passo"] == 0
        c.post("/api/perfis/p1/entrar")
        r = c.post("/api/licoes/a/abrir").json()
        assert r["continuando"] and (r["estado"]["passo"], r["estado"]["erros"]) == (2, 1)


@pytest.mark.skipif(not STOCKFISH.is_file(), reason="Stockfish não instalado")
def test_trocar_de_perfil_com_uma_analise_em_andamento(tmp_path):
    dados = tmp_path / "dados"
    perfis.preparar(dados, _agora)
    atualizar_config(dados / "perfis" / "p1" / "config.json",
                     lambda c: c["analise"].update({"profundidade": 12, "automatica": False}))
    lances = ("1. e4 e5 2. Nf3 Nc6 3. Bc4 Bc5 4. c3 Nf6 5. d4 exd4 6. cxd4 Bb4+ 7. Nc3 Nxe4 8. O-O Bxc3 "
              "9. d5 Bf6 10. Re1 Ne7 11. Rxe4 d6 12. Bg5 Bxg5 13. Nxg5 h6 14. Qe2 hxg5 15. Re1 Be6 "
              "16. dxe6 f6 17. Re3 c6 18. Rh3 Rxh3 19. gxh3 g6 20. Qf3 Qa5 21. Rd1 1-0")
    banco.preparar_banco(dados / "perfis" / "p1" / "xadrez.db")
    conexao = banco.conectar(dados / "perfis" / "p1" / "xadrez.db")
    with conexao:
        cursor = conexao.execute("INSERT INTO partidas (iniciada_em, terminada_em, modo, nivel, cor_jogador, resultado, "
                                 "motivo_fim, pgn, lances) VALUES ('2026-11-20T10:00:00', '2026-11-20T10:30:00', 'treino',"
                                 " 2, 'brancas', '1-0', 'desistencia', ?, 42)", (lances,))
        partida = cursor.lastrowid
    conexao.close()
    with TestClient(_app(dados)) as c:
        c.post("/api/perfis", json={"nome": "Ana"})
        assert c.post(f"/api/partidas/{partida}/analise").json()["estado"] in ("na_fila", "analisando")
        t = time.monotonic()
        assert c.post("/api/perfis/p2/entrar").status_code == 200
        assert time.monotonic() - t < 10                     # a troca para a análise no meio, sem esperar o fim
        assert c.get(f"/api/partidas/{partida}/analise").json()["estado"] == "nenhuma"   # é do outro perfil
        c.post("/api/perfis/p1/entrar")
        estado = c.get(f"/api/partidas/{partida}/analise").json()
        assert estado["estado"] in ("na_fila", "analisando", "concluida")   # voltou para a fila
        limite = time.monotonic() + 90
        while estado["estado"] != "concluida" and time.monotonic() < limite:
            time.sleep(0.3)
            estado = c.get(f"/api/partidas/{partida}/analise").json()
        assert estado["estado"] == "concluida" and len(estado["analise"]["lances"]) == 41


def test_apagar_um_perfil_faz_backup_antes(tmp_path):
    dados = _instalacao_antiga(tmp_path)
    with TestClient(_app(dados)) as c:
        c.post("/api/perfis", json={"nome": "Ana"})
        c.post("/api/perfis/p2/entrar")
        c.post("/api/posicoes", json={"titulo": "Só da Ana", "fen": "8/8/8/8/8/8/8/K6k w - - 0 1"})
        r = c.post("/api/perfis/p2/apagar")
        assert r.status_code == 409 and "aberto agora" in r.json()["erro"]
        c.post("/api/perfis/p1/entrar")
        r = c.post("/api/perfis/p2/apagar").json()
        assert [p["id"] for p in r["perfis"]] == ["p1"] and r["backup"].startswith("antes-de-apagar-")
        assert not (dados / "perfis" / "p2").exists()
        assert c.post("/api/perfis/p1/apagar").status_code == 409            # o único perfil
        with zipfile.ZipFile(dados / "backups" / r["backup"]) as z:
            assert "perfis/p2/xadrez.db" in z.namelist()
    # O restaurar traz o perfil apagado de volta (com o nome)
    resultado = backup.restaurar(dados, dados / "backups" / r["backup"], _agora, perfil="p2")
    assert resultado["perfis"] == ["p2"]
    assert {p["id"]: p["nome"] for p in perfis.listar(dados)} == {"p1": "Jogador 1", "p2": "Ana"}
    conexao = sqlite3.connect(dados / "perfis" / "p2" / "xadrez.db")
    assert conexao.execute("SELECT titulo FROM posicoes").fetchall() == [("Só da Ana",)]
    conexao.close()


# ---- Backup e restaurar com perfis ----------------------------------------------------------------

def _dois_perfis(tmp_path):
    dados = _instalacao_antiga(tmp_path)
    perfis.preparar(dados, _agora)
    perfis.criar(dados, "Ana", _agora)
    banco.preparar_banco(dados / "perfis" / "p2" / "xadrez.db")
    atualizar_config(dados / "perfis" / "p2" / "config.json", lambda c: c["interface"].update({"fonte": "pequena"}))
    return dados


def _contar(arquivo, tabela="partidas"):
    conexao = sqlite3.connect(arquivo)
    try:
        return conexao.execute(f"SELECT count(*) FROM {tabela}").fetchone()[0]
    finally:
        conexao.close()


def test_backup_leva_todos_os_perfis_e_restaura_um_ou_todos(tmp_path):
    dados = _dois_perfis(tmp_path)
    feito = backup.fazer_backup(dados, "manual", _agora)
    with zipfile.ZipFile(feito["arquivo"]) as z:
        nomes = set(z.namelist())
        info = json.loads(z.read("backup.json"))
    assert {"config.json", "perfis/p1/xadrez.db", "perfis/p1/config.json", "perfis/p2/xadrez.db",
            "perfis/p2/config.json", "backup.json", "LEIA-ME.txt"} <= nomes
    assert info["formato"] == 2 and [p["id"] for p in info["perfis"]] == ["p1", "p2"]
    lido = backup.ler_backup(feito["arquivo"])
    assert [(p["id"], p["nome"]) for p in lido["perfis"]] == [("p1", "Jogador 1"), ("p2", "Ana")]

    # Mudanças depois do backup: uma partida a mais em cada perfil, outra chave, um perfil novo
    for perfil_id in ("p1", "p2"):
        conexao = sqlite3.connect(dados / "perfis" / perfil_id / "xadrez.db")
        conexao.execute("INSERT INTO partidas (iniciada_em, modo, pgn) VALUES ('2026-11-24', 'treino', '')")
        conexao.commit()
        conexao.close()
    atualizar_config(dados / "perfis" / "p2" / "config.json",
                     lambda c: c["ia"]["provedores"]["nvidia"].update({"chave": "nvapi-NOVA-0000000000000000"}))
    perfis.criar(dados, "Bia", _agora)

    # Só um perfil: o outro, as chaves e a lista ficam como estão
    r = backup.restaurar(dados, feito["arquivo"], _agora, perfil="p2")
    assert r["perfis"] == ["p2"] and r["antes"].startswith("antes-de-restaurar-")
    assert _contar(dados / "perfis" / "p2" / "xadrez.db") == 0
    assert _contar(dados / "perfis" / "p1" / "xadrez.db") == 5
    assert carregar_config(dados / "perfis" / "p1" / "config.json")["ia"]["provedores"]["nvidia"]["chave"] \
        == "nvapi-NOVA-0000000000000000"
    # Todos: os bancos, as preferências e as chaves do backup; o perfil criado depois continua
    r = backup.restaurar(dados, feito["arquivo"], _agora)
    assert r["perfis"] == ["p1", "p2"]
    assert _contar(dados / "perfis" / "p1" / "xadrez.db") == 4
    assert carregar_config(dados / "perfis" / "p1" / "config.json")["ia"]["provedores"]["nvidia"]["chave"] == CHAVE
    assert carregar_config(dados / "perfis" / "p2" / "config.json")["interface"]["fonte"] == "pequena"
    assert [p["nome"] for p in perfis.listar(dados)] == ["Jogador 1", "Ana", "Bia"]
    with pytest.raises(backup.ErroBackup, match="não está no backup"):
        backup.restaurar(dados, feito["arquivo"], _agora, perfil="p3")


def test_backup_de_antes_dos_perfis_vai_para_um_perfil(tmp_path):
    antiga = _instalacao_antiga(tmp_path / "antiga")
    feito_antigo = backup.fazer_backup(antiga, "manual", _agora)      # formato de antes da 8.3
    assert backup.ler_backup(feito_antigo["arquivo"])["formato"] == 1
    dados = _dois_perfis(tmp_path / "nova")
    atualizar_config(dados / "perfis" / "p2" / "config.json",
                     lambda c: c["ia"]["provedores"]["nvidia"].update({"chave": "nvapi-NOVA-0000000000000000"}))
    r = backup.restaurar(dados, feito_antigo["arquivo"], _agora, perfil="p2")
    assert r["perfis"] == ["p2"]
    assert _contar(dados / "perfis" / "p2" / "xadrez.db") == 4
    config = carregar_config(dados / "perfis" / "p2" / "config.json")
    assert config["interface"]["fonte"] == "grande"                              # as preferências do backup
    assert config["ia"]["provedores"]["nvidia"]["chave"] == "nvapi-NOVA-0000000000000000"   # a chave de agora


def test_backup_com_perfis_numa_instalacao_antiga_muda_para_perfis_antes(tmp_path):
    dados_novos = _dois_perfis(tmp_path / "nova")
    feito = backup.fazer_backup(dados_novos, "manual", _agora)
    antiga = _instalacao_antiga(tmp_path / "antiga", partidas=1)
    r = backup.restaurar(antiga, feito["arquivo"], _agora)
    assert r["perfis"] == ["p1", "p2"] and perfis.usa_perfis(antiga)
    assert _contar(antiga / "perfis" / "p1" / "xadrez.db") == 4


def test_restaurar_backup_bat_pergunta_o_perfil(tmp_path, monkeypatch, capsys):
    dados = _dois_perfis(tmp_path)
    feito = backup.fazer_backup(dados, "manual", _agora)
    conexao = sqlite3.connect(dados / "perfis" / "p1" / "xadrez.db")
    conexao.execute("DELETE FROM partidas")
    conexao.commit()
    conexao.close()
    respostas = iter(["2", "S"])                     # o perfil 2 (Ana) e a confirmação
    monkeypatch.setattr("builtins.input", lambda texto="": next(respostas))
    assert restaurar_backup.main(["--dados", str(dados), "--arquivo", str(feito["arquivo"])]) == 0
    saida = capsys.readouterr().out
    assert "Ana" in saida and "Os outros perfis e as chaves de IA ficam como estão" in saida
    assert _contar(dados / "perfis" / "p1" / "xadrez.db") == 0                   # o p1 não foi restaurado
    respostas = iter(["T", "S"])
    monkeypatch.setattr("builtins.input", lambda texto="": next(respostas))
    assert restaurar_backup.main(["--dados", str(dados), "--arquivo", str(feito["arquivo"])]) == 0
    assert _contar(dados / "perfis" / "p1" / "xadrez.db") == 4
    # Com o app aberto (a trava presa), não mexe em nada
    trava = Trava(dados / "app.lock")
    assert trava.adquirir()
    try:
        assert restaurar_backup.main(["--dados", str(dados), "--arquivo", str(feito["arquivo"]), "--sim"]) == 2
    finally:
        trava.liberar()


def test_backup_diario_e_instalador_enxergam_os_perfis(tmp_path):
    dados = _dois_perfis(tmp_path)
    criado = backup.backup_diario(dados, _agora)
    assert criado and criado["nome"] == "diario-2026-11-24.zip"
    estado, texto = instalar_pacote.guardar_backup(dados)
    assert estado == instalar_pacote.OK and "antes-de-atualizar" in texto
    vazio = tmp_path / "vazio"
    perfis.preparar(vazio, _agora)
    assert instalar_pacote.guardar_backup(vazio)[1].startswith("Primeira instalação")


# ---- O relatório de problema ---------------------------------------------------------------------

def test_relatorio_sem_os_nomes_dos_perfis(tmp_path):
    dados = _instalacao_antiga(tmp_path)
    perfis.preparar(dados, _agora)
    perfis.renomear(dados, "p1", "Samuel Secreto")
    perfis.criar(dados, "Mariazinha", _agora)
    banco.preparar_banco(dados / "perfis" / "p2" / "xadrez.db")
    atualizar_config(dados / "perfis" / "p2" / "config.json",
                     lambda c: c["importacao"]["chesscom"].update({"usuario": "maria_do_chess"}))
    (dados / "logs").mkdir()
    (dados / "logs" / "app.log").write_text("perfil Samuel Secreto e mariazinha; maria_do_chess; joao_xadrez99\n",
                                            encoding="utf-8")
    arquivo = relatorio.gerar(dados, STOCKFISH, len(banco.MIGRACOES), destino=tmp_path / "mesa", agora=_agora)
    with zipfile.ZipFile(arquivo) as z:
        tudo = "\n".join(z.read(nome).decode("utf-8", errors="replace") for nome in z.namelist())
        info = json.loads(z.read("relatorio.json"))
        texto = z.read("relatorio.txt").decode("utf-8-sig")
    for segredo in ("Samuel Secreto", "Mariazinha", "mariazinha", "maria_do_chess", "joao_xadrez99", CHAVE):
        assert segredo not in tudo
    assert info["perfis"]["usa_perfis"] and info["perfis"]["quantos"] == 2 and info["perfis"]["aberto"] == "p1"
    assert info["perfis"]["bancos"]["p1"]["partidas"] == 4
    assert info["banco"]["tabelas"]["partidas"] == 4                 # o banco do perfil aberto
    assert "Perfis: 2 (aberto: p1; os nomes não entram no relatório)" in texto
    # Ler os bancos não deixa o -wal e o -shm no perfil fechado (o mode=ro do SQLite deixaria)
    assert sorted(p.name for p in (dados / "perfis" / "p2").iterdir()) == ["config.json", "xadrez.db"]
    assert info["perfis"]["bancos"]["p2"]["partidas"] == 0
