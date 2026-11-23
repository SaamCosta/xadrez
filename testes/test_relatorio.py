"""Relatório de problema e tela "Sobre" (7.1). O relatório não pode levar nada pessoal: o teste monta um
config.json falso com chaves dos três provedores e nomes de usuário do Lichess e do Chess.com, um log que
(por engano) teria tudo isso e a pasta do usuário do Windows, e procura cada um desses textos no .zip."""

import json
import sqlite3
import zipfile
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.servidor import relatorio, sobre
from app.servidor.banco import MIGRACOES, preparar_banco
from app.servidor.main import criar_app

CHAVES = ["gsk_TesteFalso1234567890abcdefGHIJKL", "sk-or-v1-0123456789abcdef0123456789abcdef0123",
          "nvapi-FALSA-abc123def456ghi789jkl"]
USUARIOS = ["joao_xadrez99", "Maria-Teste"]
AGORA = datetime(2026, 11, 22, 15, 30, 5)


@pytest.fixture
def dados(tmp_path):
    pasta = tmp_path / "dados"
    (pasta / "logs").mkdir(parents=True)
    config = {
        "ia": {"ligada": True, "ordem": ["groq", "openrouter", "nvidia"], "tempo_limite_s": 25,
               "provedores": {"groq": {"chave": CHAVES[0], "modelo": "openai/gpt-oss-120b"},
                              "openrouter": {"chave": CHAVES[1], "modelo": "x"},
                              "nvidia": {"chave": CHAVES[2], "modelo": "y"}}},
        "importacao": {"lichess": {"usuario": USUARIOS[0], "desde": 1, "ultima_em": "2026-11-22T10:00:00"},
                       "chesscom": {"usuario": USUARIOS[1], "desde": None, "ultima_em": None}},
    }
    (pasta / "config.json").write_text(json.dumps(config), encoding="utf-8")
    arquivo_do_app = Path.home() / "Desktop" / "xadrez" / "app" / "servidor" / "main.py"
    (pasta / "logs" / "app.log").write_text(
        "2026-11-22 10:00:00,000 INFO    app: Iniciando\n"
        f"2026-11-22 10:00:01,000 ERROR   app: falha em {arquivo_do_app}\n"
        f"2026-11-22 10:00:02,000 WARNING app: pedido com {CHAVES[0]} e Bearer {CHAVES[2]}\n"
        f"2026-11-22 10:00:03,000 INFO    app: importando de {USUARIOS[0].upper()} e {USUARIOS[1]}\n",
        encoding="utf-8")
    (pasta / "logs" / "app.log.1").write_text(f"antigo com {CHAVES[1]}\n", encoding="utf-8")
    preparar_banco(pasta / "xadrez.db")
    conexao = sqlite3.connect(pasta / "xadrez.db")
    conexao.execute("INSERT INTO partidas (iniciada_em, modo, adversario, conta, origem, id_externo) "
                    f"VALUES ('2026-11-22', 'importada', 'Adversario-Secreto', '{USUARIOS[0]}', 'lichess', 'abc')")
    conexao.commit()
    conexao.close()
    return pasta


def conteudo_do_zip(arquivo):
    with zipfile.ZipFile(arquivo) as z:
        return {nome: z.read(nome).decode("utf-8-sig") for nome in z.namelist()}


def test_relatorio_sem_nada_pessoal(tmp_path, dados):
    destino = tmp_path / "area_de_trabalho"
    arquivo = relatorio.gerar(dados, tmp_path / "nao_existe.exe", len(MIGRACOES), destino=destino, agora=lambda: AGORA)
    assert arquivo == destino / "Xadrez-relatorio-2026-11-22-153005.zip"
    assert not arquivo.with_suffix(".zip.tmp").exists()
    conteudo = conteudo_do_zip(arquivo)
    assert sorted(conteudo) == ["logs/app.log", "logs/app.log.1", "relatorio.json", "relatorio.txt"]
    tudo = "\n".join(conteudo.values())
    for segredo in CHAVES + USUARIOS + ["Adversario-Secreto", str(Path.home())]:
        assert segredo.lower() not in tudo.lower(), segredo
    assert r"%USERPROFILE%\Desktop\xadrez\app" in conteudo["logs/app.log"]
    assert conteudo["logs/app.log"].count(relatorio.REMOVIDO) >= 4
    # O que ajuda a entender o problema está lá
    info = json.loads(conteudo["relatorio.json"])
    assert info["app"]["versao_banco_do_app"] == len(MIGRACOES) and info["banco"]["versao_esquema"] == len(MIGRACOES)
    assert info["banco"]["tabelas"]["partidas"] == 1 and info["banco"]["integridade"] == "ok"
    assert info["stockfish"] == {"encontrado": False, "responde": False, "nome": None}
    assert info["puzzles"] == {"baixado": False}
    assert info["configuracoes"]["ia"]["provedores"]["groq"] == {"chave_configurada": True}
    assert info["configuracoes"]["importacao"]["lichess"]["conta_configurada"] is True
    assert {"sistema", "versao"} <= set(info["windows"]) and "escala" in info["tela"]
    assert "webview2" in info and "fastapi" in info["bibliotecas"]
    assert "Não tem: config.json" in conteudo["relatorio.txt"] and "partidas: 1" in conteudo["relatorio.txt"]


def test_limpar_nome_curto_so_como_palavra():
    texto = relatorio.limpar("ana jogou; banana; Ana-x; ANA", ["ana"], [])
    assert texto == "[removido] jogou; banana; Ana-x; [removido]"


def test_relatorio_sem_banco_nem_logs(tmp_path):
    arquivo = relatorio.gerar(tmp_path / "vazio", tmp_path / "x.exe", 10, destino=tmp_path, agora=lambda: AGORA)
    info = json.loads(conteudo_do_zip(arquivo)["relatorio.json"])
    assert info["banco"] == {"existe": False} and info["logs"] == []


def test_area_de_trabalho_existe():
    pasta = relatorio.area_de_trabalho()
    assert pasta is None or pasta.is_dir()


def test_api_do_relatorio_e_do_sobre(tmp_path, dados):
    abertas = []
    app = criar_app(dados=dados, exe_stockfish=tmp_path / "nao_existe.exe", agora=lambda: AGORA,
                    abrir_pasta=abertas.append, pasta_relatorio=tmp_path / "desktop")
    with TestClient(app) as c:
        assert c.post("/api/relatorio/abrir-pasta").status_code == 409
        r = c.post("/api/relatorio").json()
        assert r["nome"].startswith("Xadrez-relatorio-") and r["tamanho_kb"] >= 1
        assert (tmp_path / "desktop" / r["nome"]).is_file()
        assert c.post("/api/relatorio/abrir-pasta").json() == {"ok": True}
        assert abertas == [tmp_path / "desktop"]

        s = c.get("/api/sobre").json()
        assert s["versao"] and s["versao_banco"] == len(MIGRACOES) and s["licenca_app"] == "GPL-3.0"
        ids = [credito["id"] for credito in s["creditos"]]
        for esperado in ("app", "stockfish", "chessground", "python-chess", "chessjs", "puzzles", "pywebview",
                         "fastapi", "uvicorn", "httpx", "zstandard"):
            assert esperado in ids
        licencas = {credito["id"]: credito["licenca"] for credito in s["creditos"]}
        assert licencas["stockfish"] == "GPL-3.0" and licencas["chessjs"] == "BSD-2-Clause"
        assert licencas["puzzles"].startswith("CC0")
        nomes = {b["nome"].lower() for b in s["bibliotecas"]}
        assert {"chess", "fastapi", "uvicorn", "pywebview", "httpx", "zstandard", "starlette"} <= nomes
        assert "pytest" not in nomes   # só o que o app usa, não as ferramentas de teste

        assert "GNU GENERAL PUBLIC LICENSE" in c.get("/api/sobre/licencas/app").json()["texto"]
        assert "GNU GENERAL PUBLIC LICENSE" in c.get("/api/sobre/licencas/chessground").json()["texto"]
        assert "Redistribution" in c.get("/api/sobre/licencas/chessjs").json()["texto"]
        assert "CC0" in c.get("/api/sobre/licencas/puzzles").json()["texto"]
        assert "MIT" in c.get("/api/sobre/licencas/fastapi").json()["texto"]
        assert "MIT" in c.get("/api/sobre/licencas/pydantic").json()["texto"]   # uma dependência, pelo nome
        for proibido in ("pytest", "..%2Fconfig.json", "nao-existe"):
            assert c.get(f"/api/sobre/licencas/{proibido}").status_code == 404


def test_licenca_do_app_e_gpl3():
    texto = (sobre.RAIZ / "LICENSE").read_text(encoding="utf-8")
    assert "GNU GENERAL PUBLIC LICENSE" in texto and "Version 3, 29 June 2007" in texto
