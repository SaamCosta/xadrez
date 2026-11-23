"""O pacote para os amigos (7.2): o gerador, a conferência do .zip (nada pessoal dentro, tudo o que precisa
estar lá), o instalador do pacote, o desbloqueio da "marca da internet", os puzzles iniciais e o atalho.

Sem internet: a conferência roda num pacote pequeno de mentira (e no gerado, se existir, com a marca lento)."""

import io
import base64
import json
import hashlib
import os
import sqlite3
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

from app.servidor import VERSAO, pacote, puzzles
from app.servidor.caminhos import RAIZ
from app.servidor.sobre import RAIZES_PYTHON

sys.path.insert(0, str(RAIZ / "ferramentas"))
import atualizar_pacote  # noqa: E402
import gerar_pacote  # noqa: E402
import instalar_pacote  # noqa: E402

from app.servidor.banco import preparar_banco  # noqa: E402
from app.servidor.instancia import Trava  # noqa: E402

PASTA_FALSA = r"C:\Users\João Silva"
NOME_FALSO = "JoaoSilvaTeste"
SEGREDO_FALSO = "segredo-do-config-falso"
PESSOAIS = {"pastas": [PASTA_FALSA], "nomes": [NOME_FALSO, "joao.silva@exemplo.com"], "segredos": [SEGREDO_FALSO]}
OBRIGATORIOS = ["LICENSE", "LEIA-ME.md"]

# Textos que parecem "tokens" longos mas não são chaves: não podem dar alarme
ISCAS = "\n".join([
    'WEBVIEW2 = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"',
    "commit 9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
    "const x = 0xa1873d2a0b5c4f9e3a71n;",
    ".peca { background-image: url('data:image/svg+xml;base64,PHN2ZyB4bWxucz0iaHR0cDovL3d3dy53My5vcmcvMjAwMC9zdmciIHZpZXdCb3g9IjAgMCA0NSA0NSI+') }",
    "def test_relatorio_sem_nada_pessoal_nem_chave_2026(): pass",
    "obterAmbienteDoWebView2ComOpcoesDeUsuario()",
    "task-manager mask-image risk-assessment desk-top",
    "Bearer <a chave>",
])


def montar(tmp_path: Path, arquivos: dict[str, str | bytes]) -> Path:
    pasta = tmp_path / "montagem"
    for nome, conteudo in {"LICENSE": "GPL", "LEIA-ME.md": "leia", "app/iscas.py": ISCAS, **arquivos}.items():
        caminho = pasta / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_bytes(conteudo if isinstance(conteudo, bytes) else conteudo.encode("utf-8"))
    arquivo = tmp_path / "Xadrez-teste.zip"
    gerar_pacote.gravar_zip(pasta, arquivo)
    return arquivo


def conferir(arquivo: Path) -> list[str]:
    return gerar_pacote.conferir_pacote(arquivo, PESSOAIS, obrigatorios=OBRIGATORIOS, licencas_python=False)


def biblioteca_falsa(arquivos: dict[str, bytes], fora_do_record: dict[str, bytes] | None = None) -> dict:
    """Uma biblioteca no site-packages com o RECORD certo (como o pip grava)."""
    linhas = []
    for nome, conteudo in arquivos.items():
        h = base64.urlsafe_b64encode(hashlib.sha256(conteudo).digest()).rstrip(b"=").decode()
        linhas.append(f"{nome},sha256={h},{len(conteudo)}")
    linhas.append("falsa-1.0.dist-info/RECORD,,")
    linhas.append("falsa/__pycache__/m.cpython-313.pyc,sha256=xyz,10")   # fica de fora de propósito
    sp = gerar_pacote.SITE_PACKAGES
    saida = {f"{sp}/{nome}": conteudo for nome, conteudo in {**arquivos, **(fora_do_record or {})}.items()}
    saida[f"{sp}/falsa-1.0.dist-info/RECORD"] = ("\n".join(linhas) + "\n").encode()
    return saida


# ---- As bibliotecas do Python embutido -------------------------------------------------------------


def test_requirements_e_o_sobre_pedem_as_mesmas_bibliotecas():
    raizes = sorted(gerar_pacote._nome_requirements(n) for n in gerar_pacote.raizes_do_requirements())
    assert raizes == sorted(RAIZES_PYTHON)


def test_bibliotecas_do_app_sem_as_do_desenvolvimento():
    nomes = {d.metadata["Name"].lower().replace("_", "-") for d in gerar_pacote.distribuicoes_do_app()}
    assert {"chess", "fastapi", "uvicorn", "pywebview", "httpx", "zstandard", "pythonnet", "clr-loader", "cffi",
            "pydantic-core"} <= nomes
    assert not nomes & {"pytest", "pip", "pluggy", "iniconfig", "pygments"}


def test_copiar_bibliotecas_sem_pycache_e_com_as_licencas(tmp_path):
    dists = [d for d in gerar_pacote.distribuicoes_do_app() if d.metadata["Name"].lower() in ("bottle", "idna")]
    assert len(dists) == 2
    assert gerar_pacote.copiar_bibliotecas(tmp_path, dists) > 3
    arquivos = [p.relative_to(tmp_path).as_posix() for p in tmp_path.rglob("*") if p.is_file()]
    assert "bottle.py" in arquivos and any(a.startswith("idna/") for a in arquivos)
    assert not any("__pycache__" in a or a.endswith(".pyc") for a in arquivos)
    assert any(a.startswith("idna-") and "/licenses/" in a for a in arquivos)
    assert all(not a.startswith("..") for a in arquivos)
    # O que foi copiado é idêntico ao RECORD (a mesma conferência do pacote)
    with zipfile.ZipFile(tmp_path / "x.zip", "w") as z:
        for a in arquivos:
            z.write(tmp_path / a, f"Xadrez/{gerar_pacote.SITE_PACKAGES}/{a}")
    with zipfile.ZipFile(tmp_path / "x.zip") as z:
        presentes = {n.removeprefix("Xadrez/") for n in z.namelist()}
        assert gerar_pacote._conferir_record(z, "Xadrez", presentes) == []


# ---- A conferência do .zip ----------------------------------------------------------------------------


def test_pacote_limpo_passa_e_as_iscas_nao_dao_alarme(tmp_path):
    arquivo = montar(tmp_path, {"inicial/puzzles.db": b"SQLite format 3\x00",
                                **biblioteca_falsa({"falsa/m.py": b"x = 1\n", "falsa-1.0.dist-info/METADATA": b"Name: falsa"})})
    assert conferir(arquivo) == []
    with zipfile.ZipFile(arquivo) as z:
        assert all(n.startswith("Xadrez/") for n in z.namelist())


@pytest.mark.parametrize("nome, conteudo, esperado", [
    ("dados/xadrez.db", b"x", "dados/"),
    ("config.json", "{}", "arquivo do usuário"),
    ("app/xadrez.db", b"x", "arquivo do usuário"),
    ("outra/backups/diario-2026-11-22.zip", b"x", "arquivo do usuário"),
    ("logs/app.log", "x", "logs/"),
    ("algum/app.log.3", "x", "arquivo do usuário ou de log"),
    ("cache/EBWebView/Default/Cookies", b"x", "pasta proibida"),
    ("app/__pycache__/m.cpython-313.pyc", b"x", "pasta proibida"),
    ("app/m.pyc", b"x", "arquivo do usuário ou de log"),
    ("app/outro.db", b"x", "banco de dados fora do lugar"),
    ("ROADMAP.md", "roadmap", "ROADMAP"),
    ("app/log.txt", rf"falha em {PASTA_FALSA}\Desktop\xadrez\app\main.py", "pasta do usuário"),
    ("app/log2.txt", "falha em c:/users/joão silva/desktop", "pasta do usuário"),
    ("app/bin.dll", b"MZ\x00\x00" + PASTA_FALSA.encode("latin-1"), "pasta do usuário"),
    ("app/autor.txt", f"feito por {NOME_FALSO.lower()}", "nome do usuário"),
    ("app/email.txt", "fale com joao.silva@exemplo.com", "nome do usuário"),
    ("app/config_velho.txt", f"usuario = {SEGREDO_FALSO}", "config.json"),
    ("app/chave.py", 'CHAVE = "nvapi-AbCdEf1234567890"', "cara de chave (nvapi-)"),
    ("app/chave2.js", 'const k = "gsk_QwErTy0987654321zxcv";', "cara de chave (gsk_)"),
    ("app/chave3.txt", "Authorization: Bearer abc123def456ghi", "cara de chave (Bearer)"),
    ("app/token.txt", "token Zk3Qm9Lp2Xw7Rt5Vb8Nc1Hd4Fg6Js0Ay2Ue7Io9", "39 letras e números"),
])
def test_pacote_com_problema(tmp_path, nome, conteudo, esperado):
    problemas = conferir(montar(tmp_path, {nome: conteudo}))
    assert any(esperado in p for p in problemas), problemas
    # A mensagem nunca repete o segredo nem a chave
    texto = "\n".join(problemas)
    for segredo in (SEGREDO_FALSO, NOME_FALSO, "AbCdEf1234567890", "QwErTy0987654321", "Zk3Qm9Lp2Xw7"):
        assert segredo.lower() not in texto.lower()


def test_biblioteca_mexida_ou_fora_do_record(tmp_path):
    sp = gerar_pacote.SITE_PACKAGES
    arquivos = biblioteca_falsa({"falsa/m.py": b"x = 1\n"}, fora_do_record={"falsa/extra.py": b"CHAVE = 1\n"})
    arquivos[f"{sp}/falsa/m.py"] = b"x = 2  # mexido depois do pip\n"
    problemas = conferir(montar(tmp_path, arquivos))
    assert any("falsa/m.py: diferente do que o pip instalou" in p for p in problemas)
    assert any("falsa/extra.py: não pertence a nenhuma biblioteca" in p for p in problemas)


def test_faltando_um_obrigatorio(tmp_path):
    problemas = gerar_pacote.conferir_pacote(montar(tmp_path, {}), PESSOAIS, obrigatorios=["LICENSE", "python/python.exe"],
                                             licencas_python=False)
    assert problemas == ["falta python/python.exe"]


def test_textos_pessoais_ignora_nome_generico_e_le_o_config(tmp_path, monkeypatch):
    config = tmp_path / "config.json"
    config.write_text('{"ia": {"provedores": {"nvidia": {"chave": "nvapi-falsa-123456"}}}, '
                      '"importacao": {"lichess": {"usuario": "fulano_99"}}}', encoding="utf-8")
    monkeypatch.setattr(gerar_pacote.getpass, "getuser", lambda: "User")
    monkeypatch.setenv("USERNAME", "User")
    pessoais = gerar_pacote.textos_pessoais(config, raiz_git=None)
    assert pessoais["nomes"] == []          # "User" é genérico demais para procurar
    assert set(pessoais["segredos"]) == {"nvapi-falsa-123456", "fulano_99"}
    assert os.path.expanduser("~") in pessoais["pastas"]


# ---- Git archive e o .zip -----------------------------------------------------------------------------


def test_extrair_git_so_leva_o_que_foi_commitado(tmp_path):
    repo = tmp_path / "repo"
    (repo / "testes").mkdir(parents=True)
    (repo / "a.txt").write_text("a", encoding="utf-8")
    (repo / "ROADMAP.md").write_text("caminhos", encoding="utf-8")
    (repo / "testes" / "t.py").write_text("chave falsa", encoding="utf-8")
    (repo / ".gitattributes").write_text("ROADMAP.md export-ignore\ntestes/** export-ignore\n", encoding="utf-8")
    git = ["git", "-C", str(repo), "-c", "user.name=teste", "-c", "user.email=teste@exemplo.com"]
    subprocess.run(["git", "init", "-q", str(repo)], check=True)
    subprocess.run(git + ["add", "-A"], check=True)
    subprocess.run(git + ["commit", "-q", "-m", "x"], check=True)
    (repo / "fora_do_git.txt").write_text("não commitado", encoding="utf-8")
    (repo / "dados").mkdir()
    (repo / "dados" / "config.json").write_text("{}", encoding="utf-8")
    (repo / "a.txt").write_text("mudado e não commitado", encoding="utf-8")

    destino = tmp_path / "saida"
    gerar_pacote.extrair_git(destino, raiz=repo)
    assert sorted(p.relative_to(destino).as_posix() for p in destino.rglob("*") if p.is_file()) == [".gitattributes", "a.txt"]
    assert (destino / "a.txt").read_text(encoding="utf-8") == "a"
    assert len(gerar_pacote.mudancas_fora_do_commit(repo)) == 3


def test_o_gitattributes_do_projeto_tira_o_roadmap_e_os_testes():
    saida = subprocess.run(["git", "-C", str(RAIZ), "check-attr", "export-ignore", "ROADMAP.md", "testes/test_pacote.py",
                            "app/servidor/main.py"], capture_output=True, text=True, check=True).stdout
    assert "ROADMAP.md: export-ignore: set" in saida
    assert "testes/test_pacote.py: export-ignore: set" in saida
    assert "app/servidor/main.py: export-ignore: unspecified" in saida


def test_pth_do_python_embutido():
    linhas = gerar_pacote.PTH.splitlines()
    assert linhas[0] == "python313.zip" and "Lib\\site-packages" in linhas and "import site" in linhas


# ---- Marca da internet e puzzles iniciais ------------------------------------------------------------


def test_desbloquear_tira_a_marca_da_internet(tmp_path):
    pasta = tmp_path / "Xadrez com espaço e acentuação"
    (pasta / "sub").mkdir(parents=True)
    marcados = [pasta / "a.dll", pasta / "sub" / "b.dll"]
    for arquivo in marcados + [pasta / "limpo.txt"]:
        arquivo.write_bytes(b"x")
    for arquivo in marcados:
        with open(f"{arquivo}:Zone.Identifier", "w", encoding="ascii") as f:
            f.write("[ZoneTransfer]\nZoneId=3\n")
    assert pacote.desbloquear(pasta) == 2
    for arquivo in marcados:
        with pytest.raises(FileNotFoundError):
            open(f"{arquivo}:Zone.Identifier", encoding="ascii")
        assert arquivo.read_bytes() == b"x"
    assert pacote.desbloquear(pasta) == 0


def banco_de_puzzles(arquivo: Path) -> Path:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(arquivo)
    conexao.executescript(puzzles.ESQUEMA)
    conexao.execute("INSERT INTO puzzles VALUES ('abc', 'fen', 'e2e4', 'fen0', 'e7e5', 'brancas', 1, 800, 80, 90, "
                    "500, 'fork', NULL, NULL)")
    conexao.execute(f"PRAGMA user_version = {puzzles.VERSAO_FORMATO}")
    conexao.commit()
    conexao.close()
    return arquivo


def test_preparar_puzzles(tmp_path):
    dados = tmp_path / "dados"
    do_pacote = banco_de_puzzles(tmp_path / "inicial" / "puzzles.db")
    assert pacote.preparar_puzzles(dados, do_pacote) == "movido"
    assert puzzles.banco_valido(dados / "puzzles.db") and not do_pacote.exists()
    banco_de_puzzles(do_pacote)
    assert pacote.preparar_puzzles(dados, do_pacote) == "ja_tinha"
    assert do_pacote.exists()
    # Um puzzles.db estragado em dados/ é trocado pelo do pacote
    (dados / "puzzles.db").write_bytes(b"estragado")
    assert pacote.preparar_puzzles(dados, do_pacote) == "movido"
    assert puzzles.banco_valido(dados / "puzzles.db")
    assert pacote.preparar_puzzles(tmp_path / "outros", tmp_path / "nao" / "existe.db") == "sem_pacote"


def test_python_da_venv_nao_e_o_embutido():
    assert pacote.python_embutido() is False


# ---- O instalador do pacote --------------------------------------------------------------------------


@pytest.fixture
def raiz_falsa(tmp_path):
    raiz = tmp_path / "Usuários" / "João Silva" / "Documentos" / "Xadrez"
    (raiz / "python").mkdir(parents=True)
    dll = raiz / "python" / "Python.Runtime.dll"
    dll.write_bytes(b"MZ")
    with open(f"{dll}:Zone.Identifier", "w", encoding="ascii") as f:
        f.write("[ZoneTransfer]\nZoneId=3\n")
    banco_de_puzzles(raiz / "inicial" / "puzzles.db")
    escrever(raiz, {"iniciar.pyw": "# abre o app", "app/servidor/__init__.py": 'VERSAO = "1.3.0"\n',
                    "app/conteudo/licoes/valor.json": "{}"})
    gravar_manifesto(raiz)
    return raiz


def escrever(raiz: Path, arquivos: dict[str, str]) -> None:
    for nome, conteudo in arquivos.items():
        caminho = raiz / nome
        caminho.parent.mkdir(parents=True, exist_ok=True)
        caminho.write_text(conteudo, encoding="utf-8")


def gravar_manifesto(raiz: Path, versao: str = "1.3.0") -> dict:
    """O manifesto.json como o gerar_pacote.py grava (todos os arquivos da pasta, menos dados/)."""
    manifesto = pacote.montar_manifesto(raiz, versao)
    manifesto["arquivos"] = {k: v for k, v in manifesto["arquivos"].items() if not k.startswith("dados/")}
    (raiz / pacote.MANIFESTO).write_text(json.dumps(manifesto), encoding="utf-8")
    return manifesto


def instalar(raiz, **kwargs):
    linhas = []
    codigo = instalar_pacote.instalar(raiz, atalho=False, saida=linhas.append, **kwargs)
    return codigo, "\n".join(linhas)


def test_instalar_pacote_tudo_certo(raiz_falsa, monkeypatch):
    monkeypatch.setattr(instalar_pacote, "conferir_stockfish", lambda exe: (instalar_pacote.OK, "O Stockfish 19 respondeu."))
    codigo, texto = instalar(raiz_falsa, janela=(True, True))
    assert codigo == 0, texto
    assert "Pronto! Abra o app" in texto and "1 arquivo(s) desbloqueado(s)" in texto
    assert puzzles.banco_valido(raiz_falsa / "dados" / "puzzles.db")
    assert "[8/9] Preparando o Python" in texto and "arquivos conferidos" in texto
    assert "Primeira instalação" in texto
    with pytest.raises(FileNotFoundError):
        open(f"{raiz_falsa / 'python' / 'Python.Runtime.dll'}:Zone.Identifier", encoding="ascii")


def test_instalar_pacote_sem_webview2_e_sem_stockfish(raiz_falsa):
    codigo, texto = instalar(raiz_falsa, janela=(False, True))
    assert codigo == 0, texto   # avisos não impedem: o app abre pelo Edge e sem o computador
    assert "ATENÇÃO: Falta o \"Microsoft Edge WebView2 Runtime\"" in texto
    assert instalar_pacote.LINK_WEBVIEW2 in texto and "numa janela do Microsoft Edge" in texto
    assert "antivírus" in texto and "stockfish.exe sumiu" in texto
    assert "Pronto, com avisos" in texto
    codigo, texto = instalar(raiz_falsa, janela=(False, False))
    assert codigo == 1 and "não consegue abrir a janela" in texto


def test_instalar_pacote_em_pasta_sem_gravacao(raiz_falsa, monkeypatch):
    monkeypatch.setenv("ProgramFiles", str(raiz_falsa.parent))
    monkeypatch.setattr(instalar_pacote, "pasta_gravavel", lambda pasta: False)
    codigo, texto = instalar(raiz_falsa, janela=(True, True))
    assert codigo == 1
    assert "não aceita gravação (fica em Arquivos de Programas)" in texto and "Documentos\\Xadrez" in texto
    assert "[2/9]" not in texto   # parou no primeiro passo


def test_instalar_pacote_no_onedrive_avisa(raiz_falsa, monkeypatch):
    monkeypatch.setenv("OneDrive", str(raiz_falsa.parent.parent))
    estado, texto = instalar_pacote.conferir_pasta(raiz_falsa, raiz_falsa / "dados")
    assert estado == instalar_pacote.AVISO and "OneDrive" in texto
    monkeypatch.delenv("OneDrive")
    monkeypatch.delenv("OneDriveConsumer", raising=False)
    monkeypatch.delenv("OneDriveCommercial", raising=False)
    assert instalar_pacote.conferir_pasta(raiz_falsa, raiz_falsa / "dados")[0] == instalar_pacote.OK


@pytest.fixture
def sem_stockfish_de_verdade(monkeypatch):
    monkeypatch.setattr(instalar_pacote, "conferir_stockfish", lambda exe: (instalar_pacote.OK, "O Stockfish 19 respondeu."))


def test_instalar_com_o_app_aberto_nao_muda_nada(raiz_falsa, sem_stockfish_de_verdade):
    trava = Trava(raiz_falsa / "dados" / "app.lock")
    assert trava.adquirir()
    try:
        codigo, texto = instalar(raiz_falsa, janela=(True, True))
    finally:
        trava.liberar()
    assert codigo == 1 and "O app de Xadrez está aberto" in texto and "[3/9]" not in texto
    assert (raiz_falsa / "inicial" / "puzzles.db").exists()          # nada foi mexido
    assert open(f"{raiz_falsa / 'python' / 'Python.Runtime.dll'}:Zone.Identifier", encoding="ascii").read()


def test_instalar_por_cima_guarda_backup_apaga_velhos_e_o_puzzles_repetido(raiz_falsa, sem_stockfish_de_verdade):
    # A versão anterior já estava instalada e usada: banco, config e puzzles em dados/
    dados = raiz_falsa / "dados"
    preparar_banco(dados / "xadrez.db")
    (dados / "config.json").write_text('{"interface": {"fonte": "grande"}}', encoding="utf-8")
    banco_de_puzzles(dados / "puzzles.db")
    config_antes = (dados / "config.json").read_bytes()
    # Arquivos que saíram do app na versão nova (extrair por cima não os apaga)
    escrever(raiz_falsa, {"app/conteudo/licoes/apagada.json": "{}", "python/Lib/site-packages/velha/__init__.py": "",
                          "python/Lib/site-packages/velha/__pycache__/__init__.cpython-313.pyc": "x",
                          "app/servidor/__pycache__/sumiu.cpython-313.pyc": "x",
                          "minhas-anotacoes.txt": "do amigo, na raiz: fica"})
    codigo, texto = instalar(raiz_falsa, janela=(True, True))
    assert codigo == 0, texto
    assert "Guardado em dados\\backups\\antes-de-atualizar-" in texto
    assert len(list((dados / "backups").glob("antes-de-atualizar-*.zip"))) == 1
    assert "2 arquivo(s) de uma versão anterior apagado(s)" in texto
    assert not (raiz_falsa / "app" / "conteudo" / "licoes" / "apagada.json").exists()
    assert not (raiz_falsa / "python" / "Lib" / "site-packages" / "velha").exists()
    assert not (raiz_falsa / "app" / "servidor" / "__pycache__" / "sumiu.cpython-313.pyc").exists()
    assert (raiz_falsa / "minhas-anotacoes.txt").exists()
    # O puzzles.db do pacote saiu (o de dados/ já era válido); os dados ficaram como estavam
    assert not (raiz_falsa / "inicial" / "puzzles.db").exists() and "já estavam prontos" in texto
    assert (dados / "config.json").read_bytes() == config_antes and puzzles.banco_valido(dados / "puzzles.db")


def test_instalar_com_arquivo_que_o_windows_pulou(raiz_falsa, sem_stockfish_de_verdade):
    (raiz_falsa / "app" / "conteudo" / "licoes" / "valor.json").write_text('{"velho": 1}', encoding="utf-8")
    codigo, texto = instalar(raiz_falsa, janela=(True, True))
    assert codigo == 1
    assert "1 arquivo(s) do app faltam ou estão diferentes" in texto and "app/conteudo/licoes/valor.json" in texto
    assert "Substituir os arquivos no destino" in texto and "[5/9]" not in texto


def test_manifesto_arquivos_velhos_e_conferencia(tmp_path):
    raiz = tmp_path / "Xadrez"
    escrever(raiz, {"LEIA-ME.md": "x", "app/a.py": "a", "ferramentas/f.py": "f", "inicial/puzzles.db": "p"})
    manifesto = gravar_manifesto(raiz)
    assert set(manifesto["arquivos"]) == {"LEIA-ME.md", "app/a.py", "ferramentas/f.py", "inicial/puzzles.db"}
    assert pacote.ler_manifesto(raiz)["versao"] == "1.3.0"
    antigo = {"arquivos": {"antigo.bat": {}, "LEIA-ME.md": {}, "app/a.py": {}}}
    escrever(raiz, {"antigo.bat": "do manifesto antigo", "outro.txt": "não é do app", "app/b.py": "velho",
                    "dados/xadrez.db": "nunca", "dados/app/x.py": "nunca"})
    assert pacote.arquivos_velhos(raiz, manifesto, antigo) == ["antigo.bat", "app/b.py"]
    assert pacote.arquivos_velhos(raiz, manifesto) == ["app/b.py"]
    assert pacote.conferir_arquivos(raiz, manifesto) == []
    # O puzzles.db inicial pode faltar (foi movido para dados/); um arquivo mexido não
    (raiz / "inicial" / "puzzles.db").unlink()
    (raiz / "app" / "a.py").write_text("mexido", encoding="utf-8")
    assert pacote.conferir_arquivos(raiz, manifesto) == ["app/a.py"]
    assert pacote.limpar_velhos(raiz, manifesto, antigo) == ["antigo.bat", "app/b.py"]
    assert (raiz / "outro.txt").exists() and (raiz / "dados" / "xadrez.db").exists()
    # Um manifesto com caminhos estranhos não sai da pasta
    assert pacote._seguro(raiz, "../fora.txt") is None and pacote._seguro(raiz, "dados/config.json") is None
    assert pacote.versao_instalada(raiz) is None
    escrever(raiz, {"app/servidor/__init__.py": '"""Back-end."""\n\nVERSAO = "1.2.0"\n'})
    assert pacote.versao_instalada(raiz) == "1.2.0"


# ---- A versão nova por cima (atualizar.bat) ---------------------------------------------------------------


@pytest.fixture
def instalada(tmp_path):
    """Uma instalação da 1.2.0 (sem manifesto, como o primeiro pacote) já usada, e a pasta da versão nova."""
    destino = tmp_path / "Documentos" / "Xadrez"
    escrever(destino, {"iniciar.pyw": "# velho", "app/servidor/__init__.py": 'VERSAO = "1.2.0"\n',
                       "app/conteudo/licoes/valor.json": '{"velho": 1}', "app/conteudo/licoes/apagada.json": "{}",
                       "python/python.exe": "velho"})
    dados = destino / "dados"
    preparar_banco(dados / "xadrez.db")
    (dados / "config.json").write_text('{"interface": {"fonte": "muito_grande"}}', encoding="utf-8")
    banco_de_puzzles(dados / "puzzles.db")
    origem = tmp_path / "Downloads" / "Xadrez-1.3.0" / "Xadrez"
    escrever(origem, {"iniciar.pyw": "# novo", "app/servidor/__init__.py": f'VERSAO = "{VERSAO}"\n',
                      "app/conteudo/licoes/valor.json": '{"novo": 1}', "python/python.exe": "novo",
                      "atualizar.bat": "@echo off"})
    banco_de_puzzles(origem / "inicial" / "puzzles.db")
    gravar_manifesto(origem, VERSAO)
    return origem, destino


def atualizar(origem, destino, entrada=lambda texto: "s", **kwargs):
    linhas = []
    codigo = atualizar_pacote.atualizar(origem, destino, atalho=False, janela=(True, True), saida=linhas.append,
                                        entrada=entrada, **kwargs)
    return codigo, "\n".join(linhas)


def test_atualizar_troca_o_app_e_mantem_os_dados(instalada, sem_stockfish_de_verdade):
    origem, destino = instalada
    dados = destino / "dados"
    banco_antes = (dados / "xadrez.db").read_bytes()
    config_antes = (dados / "config.json").read_bytes()
    perguntas = []
    # O PowerShell põe um BOM no começo do texto canalizado ("S" | atualizar.bat)
    codigo, texto = atualizar(origem, destino, entrada=lambda p: perguntas.append(p) or "\ufeffS\r")
    assert codigo == 0, texto
    assert perguntas and "para a versão" in perguntas[0] and "Xadrez 1.2.0" in texto
    assert pacote.versao_instalada(destino) == VERSAO
    assert (destino / "app" / "conteudo" / "licoes" / "valor.json").read_text(encoding="utf-8") == '{"novo": 1}'
    assert not (destino / "app" / "conteudo" / "licoes" / "apagada.json").exists()   # saiu do app
    assert (destino / "atualizar.bat").exists() and (destino / pacote.MANIFESTO).exists()
    assert not (destino / "inicial" / "puzzles.db").exists()   # dados/ já tinha um válido: não copia 50 MB
    assert (dados / "xadrez.db").read_bytes() == banco_antes and (dados / "config.json").read_bytes() == config_antes
    assert len(list((dados / "backups").glob("antes-de-atualizar-*.zip"))) == 1
    assert "Feito antes de trocar os arquivos" in texto and f"atualizado para a versão {VERSAO}" in texto
    assert not list(destino.rglob("*.novo"))
    # A pasta da versão nova ficou como estava
    assert (origem / "inicial" / "puzzles.db").exists()


def test_atualizar_recusa_sem_mudar_nada(instalada, sem_stockfish_de_verdade, tmp_path):
    origem, destino = instalada
    valor = destino / "app" / "conteudo" / "licoes" / "valor.json"
    # "n" na confirmação
    codigo, texto = atualizar(origem, destino, entrada=lambda p: "n")
    assert codigo == 1 and "Nada foi mudado" in texto
    # O app aberto
    trava = Trava(destino / "dados" / "app.lock")
    assert trava.adquirir()
    try:
        codigo, texto = atualizar(origem, destino)
    finally:
        trava.liberar()
    assert codigo == 1 and "O app de Xadrez está aberto" in texto
    assert not (destino / "dados" / "backups").exists()
    # A pasta de desenvolvimento (com .git) e uma versão instalada mais nova
    (destino / ".git").mkdir()
    codigo, texto = atualizar(origem, destino)
    assert codigo == 1 and "desenvolvimento" in texto
    (destino / ".git").rmdir()
    escrever(destino, {"app/servidor/__init__.py": 'VERSAO = "9.0.0"\n'})
    codigo, texto = atualizar(origem, destino)
    assert codigo == 1 and "mais nova que esta" in texto
    # Uma pasta sem o app
    codigo, texto = atualizar(origem, tmp_path / "vazia")
    assert codigo == 1 and "não tem o Xadrez instalado" in texto
    assert valor.read_text(encoding="utf-8") == '{"velho": 1}'
    # Entrada fechada (sem ninguém para responder) não atualiza
    def fechada(texto):
        raise EOFError
    codigo, texto = atualizar(origem, destino, entrada=fechada)
    assert codigo == 1 and "Nada foi mudado" in texto
    # Sem o atalho, pergunta a pasta (e Enter vazio desiste)
    codigo, texto = atualizar(origem, None, entrada=lambda p: "", destino_atalho=tmp_path / "sem-atalho")
    assert codigo == 1 and "Arraste para esta janela" in texto


def test_stockfish_de_verdade_responde_no_instalador():
    exe = RAIZ / "engines" / "stockfish" / "stockfish.exe"
    if not exe.is_file():
        pytest.skip("Stockfish não instalado")
    estado, texto = instalar_pacote.conferir_stockfish(exe)
    assert estado == instalar_pacote.OK and "Stockfish" in texto


def test_atalho_com_app_user_model_id_em_pasta_com_acento(tmp_path):
    destino = tmp_path / "Área de Trabalho do João"
    destino.mkdir()
    pythonw = Path(sys.executable).with_name("pythonw.exe")
    script = RAIZ / "ferramentas" / "criar_atalho.ps1"
    base = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)]
    saida = subprocess.run(base + ["-Python", str(pythonw), "-Destino", str(destino)], capture_output=True, timeout=120)
    assert saida.returncode == 0, saida.stderr.decode("utf-8", "replace")
    atalho = destino / "Xadrez.lnk"
    assert atalho.is_file()
    lido = subprocess.run(base + ["-Conferir", str(atalho)], capture_output=True, timeout=120)
    assert lido.stdout.decode("utf-8", "replace").strip() == "Xadrez.App"
    # O atualizar.bat acha a pasta instalada pelo atalho (a "Iniciar em")
    assert atualizar_pacote.pasta_do_atalho(destino) == RAIZ
    assert atualizar_pacote.pasta_do_atalho(tmp_path) is None


# ---- O pacote gerado de verdade ------------------------------------------------------------------------


@pytest.mark.lento
def test_pacote_gerado_esta_limpo():
    arquivo = RAIZ / "dist" / f"Xadrez-{VERSAO}.zip"
    if not arquivo.is_file():
        pytest.skip("Pacote não gerado (rode ferramentas\\gerar_pacote.py)")
    assert gerar_pacote.conferir_pacote(arquivo) == []
    with zipfile.ZipFile(arquivo) as z:
        nomes = set(z.namelist())
        # Os textos que a tela "Sobre" lê estão lá
        for credito in ("LICENSE", "engines/stockfish/Copying.txt", "engines/stockfish/AUTHORS",
                        "app/web/vendor/chessground/LICENSE", "app/web/vendor/chess.js/LICENSE", "python/LICENSE.txt"):
            assert f"Xadrez/{credito}" in nomes
        licencas = [n for n in nomes if ".dist-info/licenses/" in n]
        assert any("chess-" in n for n in licencas) and any("pywebview-" in n for n in licencas)
        pth = z.read("Xadrez/python/python313._pth").decode()
        assert "import site" in pth.splitlines()
        assert not any(n.startswith("Xadrez/testes/") or n.endswith("ROADMAP.md") for n in nomes)
        assert io.BytesIO(z.read("Xadrez/inicial/puzzles.db")).read(15) == b"SQLite format 3"
