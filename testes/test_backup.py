"""Backups (subfase 6.1): cria, um por dia, mantém 7, cópia consistente com WAL, restauração e a API."""

import json
import sqlite3
import threading
import time
import zipfile
from datetime import datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from app.servidor import backup, banco
from app.servidor.instancia import Trava
from app.servidor.main import criar_app
from ferramentas import restaurar_backup


def _dados(tmp_path, partidas: int = 3):
    """Uma pasta de dados com o banco na versão atual, algumas partidas e um config.json com uma chave."""
    dados = tmp_path / "dados"
    dados.mkdir()
    banco.preparar_banco(dados / "xadrez.db")
    conexao = banco.conectar(dados / "xadrez.db")
    with conexao:
        for _ in range(partidas):
            conexao.execute("INSERT INTO partidas (iniciada_em, modo, pgn) VALUES ('2026-11-01T10:00:00', 'treino', '')")
    conexao.close()
    (dados / "config.json").write_text(json.dumps({"ia": {"provedores": {"groq": {"chave": "gsk_teste"}}}}),
                                       encoding="utf-8")
    return dados


def _contar(arquivo, tabela="partidas") -> int:
    conexao = sqlite3.connect(arquivo)
    try:
        return conexao.execute(f"SELECT COUNT(*) FROM {tabela}").fetchone()[0]
    finally:
        conexao.close()


def _relogio(inicio: datetime):
    """Um "agora" que dá para adiantar."""
    estado = {"agora": inicio}

    def agora():
        return estado["agora"]
    return estado, agora


def _banco_do_zip(arquivo_zip, pasta):
    with zipfile.ZipFile(arquivo_zip) as z:
        z.extract("xadrez.db", pasta)
    return pasta / "xadrez.db"


def test_cria_o_zip_com_banco_config_e_info(tmp_path):
    dados = _dados(tmp_path)
    criado = backup.fazer_backup(dados, "manual", lambda: datetime(2026, 11, 22, 15, 30, 12))
    assert criado["nome"] == "manual-2026-11-22-153012.zip"
    assert criado["tipo"] == "manual" and criado["data"] == datetime(2026, 11, 22, 15, 30, 12)
    with zipfile.ZipFile(criado["arquivo"]) as z:
        assert set(z.namelist()) == {"xadrez.db", "config.json", "backup.json", "LEIA-ME.txt"}
        info = json.loads(z.read("backup.json"))
        assert json.loads(z.read("config.json"))["ia"]["provedores"]["groq"]["chave"] == "gsk_teste"
        assert "CHAVES DE IA" in z.read("LEIA-ME.txt").decode("utf-8")
    assert info["versao_banco"] == len(banco.MIGRACOES) and info["tipo"] == "manual"
    copia = _banco_do_zip(criado["arquivo"], tmp_path / "x")
    assert _contar(copia) == 3
    conexao = sqlite3.connect(copia)
    # A cópia é um arquivo só (sem WAL) e íntegra
    assert conexao.execute("PRAGMA journal_mode").fetchone()[0] == "delete"
    assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conexao.close()
    # Nada de temporário sobrando; puzzles.db e logs não entram
    assert [p.name for p in backup.pasta_backups(dados).iterdir()] == [criado["nome"]]


def test_sem_banco_nao_cria(tmp_path):
    with pytest.raises(backup.ErroBackup):
        backup.fazer_backup(tmp_path / "vazio")
    assert backup.backup_diario(tmp_path / "vazio") is None


def test_copia_consistente_com_wal_e_o_app_gravando(tmp_path):
    dados = _dados(tmp_path, partidas=0)
    # Uma conexão aberta (como a do app) com gravações que ainda estão só no -wal
    conexao = banco.conectar(dados / "xadrez.db", compartilhada=True)
    conexao.execute("PRAGMA wal_autocheckpoint = 0")
    with conexao:
        for _ in range(50):
            conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-01', 'treino')")
    assert (dados / "xadrez.db-wal").stat().st_size > 0
    # Copiar o arquivo principal agora perderia as 50 partidas
    (tmp_path / "copia_crua.db").write_bytes((dados / "xadrez.db").read_bytes())
    assert _contar(tmp_path / "copia_crua.db") < 50

    # Uma thread grava em pares (as duas linhas de cada transação entram juntas) durante os backups
    parar = threading.Event()

    def gravar():
        while not parar.is_set():
            with conexao:
                conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-02', 'livre')")
                conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-02', 'livre')")

    gravador = threading.Thread(target=gravar)
    gravador.start()
    try:
        criados = [backup.fazer_backup(dados, "manual", lambda n=n: datetime(2026, 11, 22, 10, 0, n))
                   for n in range(5)]
    finally:
        parar.set()
        gravador.join()
    conexao.close()
    for numero, criado in enumerate(criados):
        copia = _banco_do_zip(criado["arquivo"], tmp_path / f"c{numero}")
        assert _contar(copia) >= 50
        conexao_copia = sqlite3.connect(copia)
        livres = conexao_copia.execute("SELECT COUNT(*) FROM partidas WHERE modo = 'livre'").fetchone()[0]
        assert conexao_copia.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        conexao_copia.close()
        assert livres % 2 == 0  # nenhuma transação pela metade


def test_um_diario_por_dia(tmp_path):
    dados = _dados(tmp_path)
    estado, agora = _relogio(datetime(2026, 11, 22, 8, 0))
    primeiro = backup.backup_diario(dados, agora)
    assert primeiro["nome"] == "diario-2026-11-22.zip"
    estado["agora"] = datetime(2026, 11, 22, 23, 59)
    assert backup.backup_diario(dados, agora) is None
    # O "Fazer backup agora" não conta como o diário (e o diário não impede o manual)
    backup.fazer_backup(dados, "manual", agora)
    estado["agora"] = datetime(2026, 11, 23, 0, 1)
    assert backup.backup_diario(dados, agora)["nome"] == "diario-2026-11-23.zip"
    nomes = [b["nome"] for b in backup.listar(dados)]
    assert nomes == ["diario-2026-11-23.zip", "manual-2026-11-22-235900.zip", "diario-2026-11-22.zip"]


def test_mantem_os_7_ultimos_de_cada_grupo(tmp_path):
    dados = _dados(tmp_path)
    estado, agora = _relogio(datetime(2026, 11, 1, 9, 0))
    for dia in range(10):
        estado["agora"] = datetime(2026, 11, 1, 9, 0) + timedelta(days=dia)
        backup.backup_diario(dados, agora)
    for minuto in range(9):
        estado["agora"] = datetime(2026, 11, 20, 9, minuto)
        backup.fazer_backup(dados, "manual", agora)
    lista = backup.listar(dados)
    diarios = [b["nome"] for b in lista if b["tipo"] == "diario"]
    manuais = [b["nome"] for b in lista if b["tipo"] == "manual"]
    assert diarios == [f"diario-2026-11-{d:02d}.zip" for d in range(10, 3, -1)]
    assert manuais == [f"manual-2026-11-20-09{m:02d}00.zip" for m in range(8, 1, -1)]
    # Um arquivo qualquer na pasta não é apagado nem listado
    (backup.pasta_backups(dados) / "meu-arquivo.zip").write_bytes(b"x")
    backup.limpar_antigos(dados)
    assert (backup.pasta_backups(dados) / "meu-arquivo.zip").exists()
    assert len(backup.listar(dados)) == 14


def test_restaurar_volta_os_dados_e_guarda_o_estado_atual(tmp_path):
    dados = _dados(tmp_path, partidas=3)
    estado, agora = _relogio(datetime(2026, 11, 22, 9, 0))
    criado = backup.fazer_backup(dados, "manual", agora)
    # Depois do backup: uma partida a mais, outra apagada, e a chave trocada
    conexao = banco.conectar(dados / "xadrez.db")
    with conexao:
        conexao.execute("DELETE FROM partidas WHERE id = 1")
        conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-22', 'livre')")
        conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-22', 'livre')")
    conexao.close()
    (dados / "config.json").write_text(json.dumps({"ia": {"provedores": {"groq": {"chave": "gsk_nova"}}}}),
                                       encoding="utf-8")
    estado["agora"] = datetime(2026, 11, 22, 10, 0)
    resultado = backup.restaurar(dados, criado["arquivo"], agora)
    assert resultado["restaurado"] == criado["nome"]
    assert resultado["antes"] == "antes-de-restaurar-2026-11-22-100000.zip"
    # O banco voltou (as 3 partidas originais, e o app abre normalmente)
    assert _contar(dados / "xadrez.db") == 3
    conexao = banco.conectar(dados / "xadrez.db")
    assert [r[0] for r in conexao.execute("SELECT id FROM partidas ORDER BY id")] == [1, 2, 3]
    assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conexao.close()
    assert banco.preparar_banco(dados / "xadrez.db") == len(banco.MIGRACOES)
    assert "gsk_teste" in (dados / "config.json").read_text(encoding="utf-8")
    # O estado de antes ficou guardado e também pode ser restaurado
    antes = backup.pasta_backups(dados) / resultado["antes"]
    assert _contar(_banco_do_zip(antes, tmp_path / "antes")) == 4
    backup.restaurar(dados, antes, agora)
    assert _contar(dados / "xadrez.db") == 4
    assert "gsk_nova" in (dados / "config.json").read_text(encoding="utf-8")


def test_restaurar_com_o_wal_de_outro_banco_ao_lado(tmp_path):
    """Trocar só o arquivo xadrez.db deixaria um -wal velho ao lado; a API de backup não deixa isso estragar nada."""
    dados = _dados(tmp_path, partidas=2)
    criado = backup.fazer_backup(dados, "manual", lambda: datetime(2026, 11, 22, 9, 0))
    conexao = banco.conectar(dados / "xadrez.db")
    conexao.execute("PRAGMA wal_autocheckpoint = 0")
    with conexao:
        for _ in range(20):
            conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-22', 'livre')")
    # Fecha sem checkpoint "de verdade": simula um app que caiu, com o -wal cheio
    copia_wal = (dados / "xadrez.db-wal").read_bytes()
    conexao.close()
    (dados / "xadrez.db-wal").write_bytes(copia_wal)
    backup.restaurar(dados, criado["arquivo"], lambda: datetime(2026, 11, 22, 10, 0))
    assert _contar(dados / "xadrez.db") == 2
    conexao = banco.conectar(dados / "xadrez.db")
    assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    conexao.close()


def test_restaurar_recusa_backup_ruim(tmp_path):
    dados = _dados(tmp_path)
    ruim = tmp_path / "ruim.zip"
    ruim.write_bytes(b"isto nao e um zip")
    with pytest.raises(backup.ErroBackup, match="estragado"):
        backup.restaurar(dados, ruim)
    sem_banco = tmp_path / "sem_banco.zip"
    with zipfile.ZipFile(sem_banco, "w") as z:
        z.writestr("config.json", "{}")
    with pytest.raises(backup.ErroBackup, match="falta o xadrez.db"):
        backup.restaurar(dados, sem_banco)
    # Um banco de uma versão mais nova do app
    novo = tmp_path / "novo.db"
    conexao = sqlite3.connect(novo)
    conexao.execute(f"PRAGMA user_version = {len(banco.MIGRACOES) + 1}")
    conexao.close()
    mais_novo = tmp_path / "mais_novo.zip"
    with zipfile.ZipFile(mais_novo, "w") as z:
        z.write(novo, "xadrez.db")
    with pytest.raises(backup.ErroBackup, match="mais nova"):
        backup.restaurar(dados, mais_novo)
    # Nada mudou, e nenhum "antes-de-restaurar" foi criado à toa
    assert _contar(dados / "xadrez.db") == 3
    assert backup.listar(dados) == []


def test_restaurar_backup_antigo_migra_ao_abrir(tmp_path):
    dados = _dados(tmp_path)
    antigo = tmp_path / "antigo.db"
    conexao = sqlite3.connect(antigo)
    conexao.executescript(banco.MIGRACAO_1 + "\nPRAGMA user_version = 1;")
    conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-01-01', 'treino')")
    conexao.commit()
    conexao.close()
    arquivo = tmp_path / "antigo.zip"
    with zipfile.ZipFile(arquivo, "w") as z:
        z.write(antigo, "xadrez.db")
    backup.restaurar(dados, arquivo)
    assert banco.preparar_banco(dados / "xadrez.db") == len(banco.MIGRACOES)
    assert _contar(dados / "xadrez.db") == 1


def test_backup_antes_de_atualizar_o_banco(tmp_path):
    dados = tmp_path / "dados"
    dados.mkdir()
    conexao = sqlite3.connect(dados / "xadrez.db")
    conexao.executescript(banco.MIGRACAO_1 + "\nPRAGMA user_version = 1;")
    conexao.close()
    criado = backup.antes_de_atualizar(dados, lambda: datetime(2026, 11, 22, 8, 0))
    assert criado["tipo"] == "antes-de-atualizar"
    banco.preparar_banco(dados / "xadrez.db")
    assert backup.antes_de_atualizar(dados) is None  # já na versão atual
    assert backup.antes_de_atualizar(tmp_path / "nada") is None


def test_ferramenta_de_restaurar(tmp_path, capsys):
    dados = _dados(tmp_path)
    criado = backup.fazer_backup(dados, "manual", lambda: datetime(2026, 11, 22, 9, 0))
    conexao = banco.conectar(dados / "xadrez.db")
    with conexao:
        conexao.execute("DELETE FROM partidas")
    conexao.close()
    # Com o app aberto (a trava ocupada), não restaura
    trava = Trava(dados / "app.lock")
    assert trava.adquirir()
    try:
        assert restaurar_backup.main(["--dados", str(dados), "--arquivo", str(criado["arquivo"]), "--sim"]) == 2
    finally:
        trava.liberar()
    assert _contar(dados / "xadrez.db") == 0
    assert restaurar_backup.main(["--dados", str(dados), "--arquivo", str(criado["arquivo"]), "--sim"]) == 0
    assert _contar(dados / "xadrez.db") == 3
    assert "Pronto!" in capsys.readouterr().out


def test_ferramenta_pergunta_qual_e_confirma(tmp_path, monkeypatch, capsys):
    dados = _dados(tmp_path)
    backup.fazer_backup(dados, "manual", lambda: datetime(2026, 11, 22, 9, 0))
    backup.fazer_backup(dados, "diario", lambda: datetime(2026, 11, 21, 9, 0))
    conexao = banco.conectar(dados / "xadrez.db")
    with conexao:
        conexao.execute("DELETE FROM partidas")
    conexao.close()
    respostas = iter(["1", "n"])
    monkeypatch.setattr("builtins.input", lambda _: next(respostas))
    assert restaurar_backup.main(["--dados", str(dados)]) == 1  # respondeu "n"
    assert _contar(dados / "xadrez.db") == 0
    assert "manual-2026-11-22-090000.zip" in capsys.readouterr().out
    respostas = iter(["1", "S"])
    assert restaurar_backup.main(["--dados", str(dados)]) == 0
    assert _contar(dados / "xadrez.db") == 3


def test_api_lista_cria_e_abre_a_pasta(tmp_path):
    abertas = []
    dados = tmp_path / "dados"
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", abrir_pasta=abertas.append)
    with TestClient(app) as cliente:
        # O diário é feito numa thread ao abrir
        for _ in range(100):
            lista = cliente.get("/api/backups").json()
            if lista["backups"]:
                break
            time.sleep(0.05)
        assert [b["tipo"] for b in lista["backups"]] == ["diario"]
        assert lista["manter_diarios"] == 7 and lista["erro_diario"] is None
        criado = cliente.post("/api/backups").json()
        assert criado["criado"]["tipo"] == "manual"
        assert [b["tipo"] for b in criado["backups"]] == ["manual", "diario"]
        assert "arquivo" not in criado["criado"]  # sem o caminho completo
        assert cliente.post("/api/backups/abrir-pasta").json() == {"ok": True}
    assert abertas == [dados / "backups"]


def test_api_backup_sem_banco_da_mensagem_amigavel(tmp_path):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe")
    cliente = TestClient(app)  # sem o ciclo de vida: o banco não foi criado
    resposta = cliente.post("/api/backups")
    assert resposta.status_code == 400
    assert resposta.json()["erro"] == "Ainda não há dados para guardar."
