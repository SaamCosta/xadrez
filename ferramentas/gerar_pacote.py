"""Gera o pacote para os amigos: dist/Xadrez-<versão>.zip (7.2).

Uso (na pasta do projeto, com a .venv de desenvolvimento):
    .venv\\Scripts\\python.exe ferramentas\\gerar_pacote.py [--baixar] [--manter-pasta]

O .zip tem uma pasta "Xadrez" com:
- o que está no git (`git archive HEAD`: só arquivos commitados; o ROADMAP.md fica de fora pelo
  `export-ignore` do .gitattributes). Nada de dados/, .git, .claude, .venv nem downloads;
- python/: o Python embutido oficial (python.org, "embeddable package" 3.13 x64) com as bibliotecas que o
  app usa copiadas da .venv (as do requirements.txt sem o pytest, e as dependências delas), sem __pycache__;
- engines/stockfish/: o stockfish.exe, o Copying.txt, o AUTHORS e um FONTE.txt (onde está o código-fonte);
- inicial/puzzles.db: o banco de puzzles pronto (CC0), que o instalar.bat leva para dados/ na primeira vez;
- manifesto.json (7.3): cada arquivo do pacote com o tamanho e o SHA-256. Numa versão nova, o atualizar.bat e o
  instalar.bat apagam o que saiu do app e conferem que nada ficou para trás (ver app/servidor/pacote.py).

A versão do .zip é a do commit empacotado (lida do app/servidor/__init__.py dele), não a da pasta de trabalho:
para ensaiar "versão N e depois N+1", basta gerar os dois commits com --ref.

No fim, `conferir_pacote` abre o .zip gerado e confere que nada pessoal entrou (config.json, bancos do
usuário, backups, logs, pastas do navegador, a pasta do usuário do Windows, o nome e o e-mail do git, as
chaves e os nomes do config.json e qualquer coisa com cara de chave) e que o que precisa estar lá está.
"""

from __future__ import annotations

import argparse
import getpass
import hashlib
import importlib.metadata as metadata
import io
import json
import os
import re
import shutil
import sqlite3
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.servidor import pacote, puzzles  # noqa: E402
from app.servidor.relatorio import _segredos  # noqa: E402
from app.servidor.sobre import RAIZES_PYTHON  # noqa: E402
from app.servidor.stockfish import identificar  # noqa: E402

PYTHON_EMBUTIDO = {
    "versao": "3.13.17",
    "arquivo": "python-3.13.17-embed-amd64.zip",
    "url": "https://www.python.org/ftp/python/3.13.17/python-3.13.17-embed-amd64.zip",
    # Conferido com o .spdx.json publicado ao lado do arquivo no python.org (22/11/2026)
    "sha256": "9e35319bffedab8b36ad44d8f377cb4f1733bcec257a0b6d04d94f01486ddb38",
    "tamanho": 11_441_267,
}
PASTA_DOWNLOAD = RAIZ / "downloads" / "python-embed"
DIST = RAIZ / "dist"
PASTA_RAIZ_ZIP = "Xadrez"   # sem a versão: a versão nova (7.3) é extraída por cima da mesma pasta
STOCKFISH_PASTA = RAIZ / "engines" / "stockfish"
PUZZLES = RAIZ / "dados" / "puzzles.db"
CONFIG_DO_USUARIO = RAIZ / "dados" / "config.json"

# O ._pth do Python embutido: sem ele o Python não acha as bibliotecas. "import site" liga o site.py
# (Lib\site-packages e os .pth das bibliotecas). Com um ._pth o Python ignora PYTHONPATH/PYTHONHOME.
PTH = "python313.zip\n.\nLib\\site-packages\n\nimport site\n"

# ---- Python embutido -------------------------------------------------------------------------------


def _sha256(arquivo: Path) -> str:
    h = hashlib.sha256()
    with open(arquivo, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def obter_python_embutido(baixar: bool) -> Path:
    """O .zip do Python embutido em downloads/ (baixado só com --baixar), conferido pelo SHA-256."""
    arquivo = PASTA_DOWNLOAD / PYTHON_EMBUTIDO["arquivo"]
    if not arquivo.is_file():
        if not baixar:
            raise SystemExit(f"Falta {arquivo.relative_to(RAIZ)}. Rode de novo com --baixar para baixar "
                             f"{PYTHON_EMBUTIDO['arquivo']} ({PYTHON_EMBUTIDO['tamanho'] / 1e6:.1f} MB) de "
                             f"{PYTHON_EMBUTIDO['url']}.")
        import httpx

        print(f"Baixando {PYTHON_EMBUTIDO['arquivo']} ({PYTHON_EMBUTIDO['tamanho'] / 1e6:.1f} MB) de python.org ...")
        PASTA_DOWNLOAD.mkdir(parents=True, exist_ok=True)
        parcial = arquivo.with_suffix(".parcial")
        with httpx.stream("GET", PYTHON_EMBUTIDO["url"], follow_redirects=True, timeout=60) as resposta:
            resposta.raise_for_status()
            with open(parcial, "wb") as f:
                for bloco in resposta.iter_bytes():
                    f.write(bloco)
        parcial.replace(arquivo)
    if _sha256(arquivo) != PYTHON_EMBUTIDO["sha256"]:
        raise SystemExit(f"O arquivo {arquivo.name} não confere (SHA-256 diferente). Apague-o e baixe de novo.")
    return arquivo


def _requisitos(dist: metadata.Distribution) -> list[str]:
    nomes = []
    for requisito in dist.requires or []:
        nome, _, marcador = requisito.partition(";")
        if "extra" in marcador:
            continue
        nome = re.split(r"[\s<>=!~\[(]", nome.strip(), maxsplit=1)[0]
        if nome:
            nomes.append(nome)
    return nomes


def distribuicoes_do_app(raizes=RAIZES_PYTHON) -> list[metadata.Distribution]:
    """As bibliotecas instaladas que o app usa: as raízes e, recursivamente, as dependências instaladas
    (as que só valem em outro sistema não estão instaladas e ficam de fora sozinhas). Sem o pytest."""
    vistas: dict[str, metadata.Distribution] = {}
    fila = list(raizes)
    while fila:
        nome = fila.pop(0)
        try:
            dist = metadata.distribution(nome)
        except metadata.PackageNotFoundError:
            continue
        chave = dist.metadata["Name"].lower().replace("_", "-")
        if chave in vistas:
            continue
        vistas[chave] = dist
        fila.extend(_requisitos(dist))
    return [vistas[k] for k in sorted(vistas)]


def raizes_do_requirements(arquivo: Path = RAIZ / "requirements.txt") -> list[str]:
    """Os nomes do requirements.txt, sem o pytest (que é só para o desenvolvimento)."""
    nomes = []
    for linha in arquivo.read_text(encoding="utf-8").splitlines():
        linha = linha.split("#", 1)[0].strip()
        if linha:
            nome = re.split(r"[\s<>=!~\[;]", linha, maxsplit=1)[0]
            if nome.lower() != "pytest":
                nomes.append(nome)
    return nomes


def _nome_requirements(nome: str) -> str:
    return {"python-chess": "chess"}.get(nome.lower(), nome.lower())


def copiar_bibliotecas(destino: Path, dists: list[metadata.Distribution]) -> int:
    """Copia os arquivos de cada biblioteca (pelo RECORD) para `destino` (o site-packages do Python
    embutido). Ficam de fora o __pycache__/.pyc (levariam o caminho da .venv) e o que fica fora do
    site-packages (os .exe de Scripts\\)."""
    total = 0
    for dist in dists:
        if not dist.files:
            raise SystemExit(f"A biblioteca {dist.metadata['Name']} não tem a lista de arquivos (RECORD).")
        base = Path(dist.locate_file("")).resolve()
        for arquivo in dist.files:
            partes = PurePosixPath(str(arquivo).replace("\\", "/")).parts
            if not partes or partes[0] == ".." or "__pycache__" in partes or partes[-1].endswith(".pyc"):
                continue
            origem = Path(dist.locate_file(arquivo)).resolve()
            if not origem.is_file() or base not in origem.parents:
                continue
            alvo = destino.joinpath(*partes)
            alvo.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(origem, alvo)
            total += 1
    return total


def montar_python(destino: Path, zip_embutido: Path, dists: list[metadata.Distribution]) -> None:
    destino.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_embutido) as z:
        z.extractall(destino)
    pths = list(destino.glob("python*._pth"))
    if len(pths) != 1:
        raise SystemExit("O Python embutido não tem o arquivo ._pth esperado.")
    pths[0].write_text(PTH, encoding="utf-8")
    copiar_bibliotecas(destino / "Lib" / "site-packages", dists)


# ---- O resto do pacote -------------------------------------------------------------------------------


def extrair_git(destino: Path, raiz: Path = RAIZ, ref: str = "HEAD") -> None:
    """Só o que está no git (o último commit), sem o que tem `export-ignore` no .gitattributes."""
    dados = subprocess.run(["git", "-C", str(raiz), "archive", "--format=tar", ref],
                           check=True, capture_output=True).stdout
    destino.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(dados)) as tar:
        tar.extractall(destino, filter="data")


def mudancas_fora_do_commit(raiz: Path = RAIZ) -> list[str]:
    saida = subprocess.run(["git", "-C", str(raiz), "status", "--porcelain"], check=True,
                           capture_output=True, text=True).stdout
    return [linha for linha in saida.splitlines() if linha.strip()]


def copiar_stockfish(destino: Path, origem: Path = STOCKFISH_PASTA) -> str:
    exe = origem / "stockfish.exe"
    nome = identificar(exe, tempo_limite=15)
    if nome is None:
        raise SystemExit("O Stockfish de engines/stockfish não respondeu. Rode o instalar.bat de desenvolvimento.")
    destino.mkdir(parents=True, exist_ok=True)
    for arquivo in ("stockfish.exe", "Copying.txt", "AUTHORS"):
        if not (origem / arquivo).is_file():
            raise SystemExit(f"Falta engines/stockfish/{arquivo}.")
        shutil.copy2(origem / arquivo, destino / arquivo)
    versao = re.search(r"Stockfish\s+(\S+)", nome)
    tag = f"sf_{versao.group(1)}" if versao else None
    linhas = [
        f"{nome} (build oficial para Windows, de github.com/official-stockfish/Stockfish).",
        "",
        "O Stockfish é software livre, sob a GNU General Public License versão 3 (o texto está no Copying.txt;",
        "os autores, no AUTHORS). O código-fonte exato desta versão está em:",
        f"  https://github.com/official-stockfish/Stockfish/tree/{tag}" if tag else
        "  https://github.com/official-stockfish/Stockfish/releases",
        "e o de todas as versões, em https://github.com/official-stockfish/Stockfish/releases.",
    ]
    (destino / "FONTE.txt").write_text("\r\n".join(linhas) + "\r\n", encoding="utf-8")
    return nome


def copiar_puzzles(destino: Path, origem: Path = PUZZLES) -> int:
    """Uma cópia limpa do puzzles.db (VACUUM INTO: sem páginas velhas nem WAL), conferida."""
    if not puzzles.banco_valido(origem):
        raise SystemExit("O dados/puzzles.db não existe ou não é válido. Baixe os puzzles pelo app antes.")
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.unlink(missing_ok=True)
    conexao = sqlite3.connect(f"file:{origem.as_posix()}?mode=ro", uri=True)
    try:
        conexao.execute("VACUUM INTO ?", (str(destino),))
    finally:
        conexao.close()
    if not puzzles.banco_valido(destino):
        raise SystemExit("A cópia do puzzles.db não ficou válida.")
    return puzzles.resumo(destino).get("total") or 0


def gravar_zip(pasta: Path, arquivo_zip: Path, raiz_zip: str = PASTA_RAIZ_ZIP) -> None:
    """Grava o .zip (num .tmp, trocado no fim) com tudo dentro de uma pasta `raiz_zip`."""
    arquivo_zip.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo_zip.with_suffix(".zip.tmp")
    with zipfile.ZipFile(temporario, "w", zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for caminho in sorted(pasta.rglob("*")):
            if caminho.is_file():
                z.write(caminho, f"{raiz_zip}/{caminho.relative_to(pasta).as_posix()}")
    temporario.replace(arquivo_zip)


# ---- Conferência -----------------------------------------------------------------------------------

# O desenho de chave do relatorio.py/chat_professor.py (os começos gsk_, sk-, nvapi-, xai-, "Bearer " e um
# "token" de 32+ letras e números), com uma borda à esquerda: sem ela, "task-manager" ou "mask-image"
# "teriam" uma chave sk-.
PARECE_CHAVE = re.compile(r"(?<![A-Za-z0-9])(gsk_|sk-|nvapi-|xai-|Bearer\s)[A-Za-z0-9_\-]{6,}"
                          r"|(?<![A-Za-z0-9_\-])(?=[A-Za-z0-9_\-]*\d)(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}", re.I)

# Trechos que têm a forma de um "token" longo, mas são conhecidos e não são chaves: dados em base64 (as
# peças do tabuleiro no CSS), hashes hexadecimais (git, sha256), GUIDs do Windows/COM ("F3017226-FE2A-…"),
# números hexadecimais do código ("0xa1873…n" no chess.js) e identificadores longos com sublinhados ou em
# camelCase (nomes de funções e constantes). As bibliotecas do Python embutido não passam por aqui: elas são
# conferidas byte a byte pelo RECORD que o pip gravou ao instalá-las (`_conferir_record`).
_NAO_E_CHAVE = [
    re.compile(r"base64,[A-Za-z0-9+/=]+"),
    re.compile(r"(?<![A-Za-z0-9])[0-9A-Fa-f]{8}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{12}(?![A-Za-z0-9])"),
    re.compile(r"(?<![A-Za-z0-9])0x[0-9A-Fa-f]+n?(?![A-Za-z0-9])"),
    re.compile(r"(?<![A-Za-z0-9])[0-9a-fA-F]{32,128}(?![A-Za-z0-9])"),
]
_IDENTIFICADOR = re.compile(r"^[A-Za-z_][A-Za-z0-9]*(_[A-Za-z0-9]+)+$|^[a-z]+([A-Z][a-z0-9]*)+$")

NOMES_PROIBIDOS = {"config.json", "xadrez.db", "app.lock", "app.pid"}
PASTAS_PROIBIDAS_NA_RAIZ = {"dados", ".git", ".venv", ".claude", "downloads", "dist", ".pytest_cache", "backups",
                            "logs", "webview", "edge"}
PASTAS_PROIBIDAS = {"__pycache__", "EBWebView"}
ARQUIVOS_PROIBIDOS = [re.compile(p) for p in (r"^app\.log(\.\d+)?$", r"\.pyc$", r"\.db-(wal|shm|journal)$",
                                              r"^(diario|manual|antes-de-\w+)-[\d-]+\.zip$", r"^Xadrez-relatorio-.*\.zip$")]
OBRIGATORIOS = ["LICENSE", "LEIA-ME.md", "GUIA-RAPIDO.html", "NOVIDADES.md", "instalar.bat", "atualizar.bat",
                "manifesto.json", "iniciar.pyw", "requirements.txt", "app/servidor/main.py",
                "app/web/index.html", "app/web/vendor/chessground/LICENSE", "app/web/vendor/chess.js/LICENSE",
                "ferramentas/instalar_pacote.py", "ferramentas/atualizar_pacote.py", "ferramentas/criar_atalho.ps1",
                "python/python.exe", "python/pythonw.exe", "python/LICENSE.txt", "python/python313._pth",
                "engines/stockfish/stockfish.exe", "engines/stockfish/Copying.txt", "engines/stockfish/AUTHORS",
                "engines/stockfish/FONTE.txt", "inicial/puzzles.db"]
NOMES_GENERICOS = {"user", "usuario", "usuário", "admin", "administrador", "administrator", "owner", "pc", "aluno"}
TAMANHO_MAXIMO_LIDO = 8 * 2**20
SITE_PACKAGES = "python/Lib/site-packages"


def textos_pessoais(config_do_usuario: Path | None = CONFIG_DO_USUARIO, raiz_git: Path | None = RAIZ) -> dict:
    """O que não pode aparecer no pacote: a pasta do usuário do Windows, o nome do usuário (se não for um
    nome genérico como "User"), o nome e o e-mail do git, e os valores de "chave"/"usuario" do config.json."""
    pastas = {os.path.expanduser("~")}
    if os.environ.get("USERPROFILE"):
        pastas.add(os.environ["USERPROFILE"])
    nomes = set()
    for nome in (getpass.getuser(), os.environ.get("USERNAME", "")):
        if nome and len(nome) >= 3 and nome.lower() not in NOMES_GENERICOS:
            nomes.add(nome)
    if raiz_git is not None:
        for chave in ("user.name", "user.email"):
            saida = subprocess.run(["git", "-C", str(raiz_git), "config", chave], capture_output=True, text=True)
            if saida.returncode == 0 and len(saida.stdout.strip()) >= 3:
                nomes.add(saida.stdout.strip())
    segredos = []
    if config_do_usuario is not None and config_do_usuario.is_file():
        import json

        try:
            # Com perfis (8.3), também os config.json de cada perfil (contas dos sites) e os nomes dos perfis
            crus = [json.loads(config_do_usuario.read_text(encoding="utf-8"))]
            for config_perfil in sorted((config_do_usuario.parent / "perfis").glob("p*/config.json")):
                crus.append(json.loads(config_perfil.read_text(encoding="utf-8")))
            segredos = _segredos(*crus)
        except (OSError, ValueError):
            segredos = []
    return {"pastas": sorted(p for p in pastas if p), "nomes": sorted(nomes), "segredos": segredos}


def _parece_texto(conteudo: bytes) -> bool:
    return b"\x00" not in conteudo[:8192]


def chaves_no_texto(texto: str) -> list[str]:
    """Os trechos com cara de chave (sem os conhecidos que não são chaves). Devolve só o começo de cada um."""
    for padrao in _NAO_E_CHAVE:
        texto = padrao.sub(" ", texto)
    achados = []
    for m in PARECE_CHAVE.finditer(texto):
        trecho = m.group(0)
        if not m.group(1) and _IDENTIFICADOR.match(trecho):
            continue
        # Nunca mostra o trecho: só o começo conhecido ("nvapi-") ou o tamanho
        achados.append(m.group(1).strip() if m.group(1) else f"{len(trecho)} letras e números seguidos")
    return achados


def conferir_pacote(arquivo_zip: Path, pessoais: dict | None = None, raiz_zip: str = PASTA_RAIZ_ZIP,
                    obrigatorios: list[str] = OBRIGATORIOS, licencas_python: bool = True) -> list[str]:
    """Os problemas do pacote (lista vazia = tudo certo). Nunca repete um segredo na mensagem."""
    pessoais = pessoais if pessoais is not None else textos_pessoais()
    problemas: list[str] = []
    with zipfile.ZipFile(arquivo_zip) as z:
        nomes = [n for n in z.namelist() if not n.endswith("/")]
        presentes = set()
        for nome in nomes:
            caminho = PurePosixPath(nome)
            if caminho.parts[0] != raiz_zip:
                problemas.append(f"{nome}: fora da pasta {raiz_zip}/")
                continue
            relativo = PurePosixPath(*caminho.parts[1:])
            presentes.add(relativo.as_posix())
            partes = relativo.parts
            if partes[0] in PASTAS_PROIBIDAS_NA_RAIZ:
                problemas.append(f"{relativo}: a pasta {partes[0]}/ não pode ir no pacote")
            elif PASTAS_PROIBIDAS & set(partes[:-1]):
                problemas.append(f"{relativo}: pasta proibida no pacote")
            elif relativo.name in NOMES_PROIBIDOS or any(p.search(relativo.name) for p in ARQUIVOS_PROIBIDOS):
                problemas.append(f"{relativo}: arquivo do usuário ou de log")
            elif relativo.suffix == ".db" and relativo.as_posix() != "inicial/puzzles.db":
                problemas.append(f"{relativo}: banco de dados fora do lugar")
            if relativo.name == "ROADMAP.md":
                problemas.append(f"{relativo}: o ROADMAP fica de fora (tem caminhos da máquina de desenvolvimento)")

            info = z.getinfo(nome)
            if info.file_size > TAMANHO_MAXIMO_LIDO:
                continue
            conteudo = z.read(nome)
            biblioteca = relativo.as_posix().startswith(SITE_PACKAGES + "/")
            if biblioteca or not _parece_texto(conteudo):
                # Binários e bibliotecas: procura só os textos pessoais (um caminho pode estar gravado num
                # .exe, num .pyd ou num direct_url.json); as bibliotecas são conferidas pelo RECORD
                # Binários: procura só os textos pessoais (um caminho pode estar gravado num .exe ou .pyd)
                problemas.extend(_pessoais_em(relativo, conteudo.decode("latin-1"), pessoais))
                continue
            texto = conteudo.decode("utf-8", errors="replace")
            problemas.extend(_pessoais_em(relativo, texto, pessoais))
            for achado in chaves_no_texto(texto):
                problemas.append(f"{relativo}: algo com cara de chave ({achado})")
        for obrigatorio in obrigatorios:
            if obrigatorio not in presentes:
                problemas.append(f"falta {obrigatorio}")
        problemas.extend(_conferir_record(z, raiz_zip, presentes))
        problemas.extend(_conferir_manifesto(z, raiz_zip, presentes))
        if licencas_python:
            problemas.extend(_conferir_licencas(presentes))
    return problemas


def _conferir_manifesto(z: zipfile.ZipFile, raiz_zip: str, presentes: set[str]) -> list[str]:
    """O manifesto.json lista exatamente os arquivos do pacote (menos ele mesmo), com o tamanho certo."""
    if pacote.MANIFESTO not in presentes:
        return []
    try:
        manifesto = json.loads(z.read(f"{raiz_zip}/{pacote.MANIFESTO}"))
        arquivos = manifesto["arquivos"]
    except (KeyError, TypeError, ValueError):
        return ["manifesto.json ilegível"]
    problemas = []
    no_zip = presentes - {pacote.MANIFESTO}
    for nome in sorted(no_zip - set(arquivos))[:5]:
        problemas.append(f"{nome}: fora do manifesto.json")
    for nome in sorted(set(arquivos) - no_zip)[:5]:
        problemas.append(f"{nome}: está no manifesto.json, mas não no pacote")
    for nome in sorted(no_zip & set(arquivos)):
        if z.getinfo(f"{raiz_zip}/{nome}").file_size != arquivos[nome].get("tamanho"):
            problemas.append(f"{nome}: tamanho diferente do manifesto.json")
    return problemas


def _conferir_record(z: zipfile.ZipFile, raiz_zip: str, presentes: set[str]) -> list[str]:
    """Cada arquivo do site-packages tem de estar no RECORD de uma biblioteca e ser igual ao que o pip
    instalou (o mesmo sha256): assim nada de fora, nem um arquivo mexido, entra no Python embutido."""
    import base64
    import csv

    problemas = []
    cobertos = set()
    for record in sorted(p for p in presentes if p.startswith(SITE_PACKAGES + "/") and p.endswith(".dist-info/RECORD")):
        cobertos.add(record)
        texto = z.read(f"{raiz_zip}/{record}").decode("utf-8")
        for linha in csv.reader(io.StringIO(texto)):
            if len(linha) < 2 or not linha[0]:
                continue
            caminho = f"{SITE_PACKAGES}/{linha[0].replace(chr(92), '/')}"
            if caminho not in presentes:
                continue   # os .pyc, o __pycache__ e os .exe de Scripts ficam de fora de propósito
            cobertos.add(caminho)
            if linha[1].startswith("sha256="):
                h = base64.urlsafe_b64encode(hashlib.sha256(z.read(f"{raiz_zip}/{caminho}")).digest()).rstrip(b"=")
                if h.decode() != linha[1].removeprefix("sha256="):
                    problemas.append(f"{caminho}: diferente do que o pip instalou")
    for caminho in sorted(presentes):
        if caminho.startswith(SITE_PACKAGES + "/") and caminho not in cobertos:
            problemas.append(f"{caminho}: não pertence a nenhuma biblioteca (não está em nenhum RECORD)")
    return problemas


def _pessoais_em(relativo: PurePosixPath, texto: str, pessoais: dict) -> list[str]:
    problemas = []
    for pasta in pessoais.get("pastas", []):
        for forma in {pasta, pasta.replace("\\", "/"), pasta.replace("\\", "\\\\")}:
            if forma.lower() in texto.lower():
                problemas.append(f"{relativo}: tem a pasta do usuário do Windows")
                break
        else:
            continue
        break
    for nome in pessoais.get("nomes", []):
        if re.search(rf"(?<![A-Za-z0-9_\-]){re.escape(nome)}(?![A-Za-z0-9_\-])", texto, re.I):
            problemas.append(f"{relativo}: tem o nome do usuário ou do git ({len(nome)} letras)")
    for segredo in pessoais.get("segredos", []):
        if re.search(rf"(?<![A-Za-z0-9_\-]){re.escape(segredo)}(?![A-Za-z0-9_\-])", texto, re.I):
            problemas.append(f"{relativo}: tem uma chave ou um nome de usuário do config.json")
    return problemas


def _conferir_licencas(presentes: set[str]) -> list[str]:
    """Cada biblioteca do Python embutido que tem um arquivo de licença na .venv tem de levá-lo."""
    problemas = []
    for dist in distribuicoes_do_app():
        nome = dist.metadata["Name"]
        licencas = [str(f).replace("\\", "/") for f in dist.files or []
                    if PurePosixPath(str(f).replace("\\", "/")).name.upper().startswith(("LICEN", "COPYING"))
                    and not str(f).startswith("..")]
        if not any(f"python/Lib/site-packages/{f}" in presentes for f in licencas) and licencas:
            problemas.append(f"falta o texto da licença de {nome} no Python embutido")
        if not any(p.startswith("python/Lib/site-packages/") and p.split("/")[3].lower().startswith(
                nome.lower().replace("-", "_") + "-") and p.endswith(".dist-info/METADATA") for p in presentes):
            problemas.append(f"falta a biblioteca {nome} no Python embutido")
    if any(p.startswith("python/Lib/site-packages/pytest") or p.startswith("python/Lib/site-packages/_pytest")
           for p in presentes):
        problemas.append("o pytest não deveria estar no Python embutido")
    return problemas


# ---- Tudo junto ------------------------------------------------------------------------------------


def gerar(baixar: bool = False, manter_pasta: bool = False, ref: str = "HEAD") -> Path:
    raizes = sorted(_nome_requirements(n) for n in raizes_do_requirements())
    if raizes != sorted(RAIZES_PYTHON):
        raise SystemExit(f"O requirements.txt ({raizes}) e o sobre.RAIZES_PYTHON ({sorted(RAIZES_PYTHON)}) "
                         "não batem.")
    if sys.prefix == sys.base_prefix:
        raise SystemExit("Rode com o Python da .venv de desenvolvimento (.venv\\Scripts\\python.exe).")
    pendentes = mudancas_fora_do_commit() if ref == "HEAD" else []
    if pendentes:
        print(f"Aviso: {len(pendentes)} mudança(s) fora do último commit ficam de fora do pacote "
              "(ele usa o git archive do HEAD).")
    zip_embutido = obter_python_embutido(baixar)

    pasta = DIST / "montagem" / PASTA_RAIZ_ZIP
    if pasta.parent.exists():
        shutil.rmtree(pasta.parent)
    print(f"[1/5] Arquivos do git ({ref}) ...")
    extrair_git(pasta, ref=ref)
    print(f"[2/5] Python embutido {PYTHON_EMBUTIDO['versao']} e as bibliotecas ...")
    dists = distribuicoes_do_app()
    montar_python(pasta / "python", zip_embutido, dists)
    print("      " + ", ".join(f"{d.metadata['Name']} {d.version}" for d in dists))
    print("[3/5] Stockfish ...")
    print("      " + copiar_stockfish(pasta / "engines" / "stockfish"))
    print("[4/5] Banco de puzzles ...")
    print(f"      {copiar_puzzles(pasta / 'inicial' / 'puzzles.db')} puzzles")
    versao = pacote.versao_instalada(pasta)
    if versao is None:
        raise SystemExit("Não deu para ler a VERSAO do app/servidor/__init__.py do commit.")
    manifesto = pacote.montar_manifesto(pasta, versao)
    (pasta / pacote.MANIFESTO).write_text(json.dumps(manifesto, ensure_ascii=False, indent=0), encoding="utf-8")
    arquivo_zip = DIST / f"Xadrez-{versao}.zip"
    print(f"[5/5] Gravando {arquivo_zip.relative_to(RAIZ)} ({len(manifesto['arquivos'])} arquivos) ...")
    gravar_zip(pasta, arquivo_zip)
    if not manter_pasta:
        shutil.rmtree(pasta.parent)

    problemas = conferir_pacote(arquivo_zip)
    if problemas:
        print("\nO PACOTE TEM PROBLEMAS (não distribua):")
        for problema in problemas:
            print(f"  - {problema}")
        raise SystemExit(1)
    print(f"\nPronto: {arquivo_zip.relative_to(RAIZ)} ({arquivo_zip.stat().st_size / 1e6:.0f} MB), conferido.")
    return arquivo_zip


def main() -> None:
    parser = argparse.ArgumentParser(description="Gera dist/Xadrez-<versão>.zip para os amigos.")
    parser.add_argument("--baixar", action="store_true", help="baixa o Python embutido do python.org se faltar")
    parser.add_argument("--manter-pasta", action="store_true", help="não apaga dist/montagem depois do .zip")
    parser.add_argument("--ref", default="HEAD", help="o commit do git a empacotar (padrão: HEAD; para ensaiar "
                        "antes do commit: git add -A e o hash do `git stash create`)")
    parser.add_argument("--conferir", type=Path, help="só confere um .zip já gerado")
    args = parser.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.conferir:
        problemas = conferir_pacote(args.conferir)
        print("\n".join(f"- {p}" for p in problemas) or "Nenhum problema.")
        raise SystemExit(1 if problemas else 0)
    gerar(baixar=args.baixar, manter_pasta=args.manter_pasta, ref=args.ref)


if __name__ == "__main__":
    main()
