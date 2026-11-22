"""A tela "Sobre" (7.1): a versão, os créditos e as licenças do que o app usa, com os textos das licenças.

O app junta código GPL-3 (Stockfish, chessground, python-chess) e é distribuído como GPL-3, com o
código-fonte junto (o arquivo LICENSE na pasta do app; ver a seção 4 do ROADMAP).

Os textos vêm dos arquivos que já acompanham cada parte: `app/web/vendor/*/LICENSE`,
`engines/stockfish/Copying.txt` e, para as bibliotecas Python, os arquivos de licença que o pip instala
junto (`*.dist-info/licenses`). Só esses arquivos conhecidos são lidos (nada vem do pedido).
"""

import importlib.metadata as metadata
import logging
import re
import sys
from pathlib import Path

from . import VERSAO
from .caminhos import RAIZ, STOCKFISH, WEB

log = logging.getLogger(__name__)

# As bibliotecas que o app pede (requirements.txt, sem o pytest); as dependências delas entram sozinhas
RAIZES_PYTHON = ("chess", "fastapi", "uvicorn", "pywebview", "httpx", "zstandard")

# Os créditos principais, na ordem da tela. `arquivo`: o texto da licença (caminho no projeto) ou
# `pacote`: a biblioteca Python que traz o texto.
CREDITOS: list[dict] = [
    {"id": "app", "nome": "Xadrez (este app)", "papel": "O app inteiro: telas, lições, treinos e servidor local.",
     "licenca": "GPL-3.0", "site": None, "arquivo": RAIZ / "LICENSE"},
    {"id": "stockfish", "nome": "Stockfish", "papel": "O motor de xadrez: o adversário, a análise e as dicas.",
     "licenca": "GPL-3.0", "site": "https://stockfishchess.org",
     "arquivo": STOCKFISH.parent / "Copying.txt", "autores": STOCKFISH.parent / "AUTHORS"},
    {"id": "chessground", "nome": "chessground (Lichess)", "papel": "O tabuleiro: arrastar, setas e animação.",
     "licenca": "GPL-3.0", "site": "https://github.com/lichess-org/chessground",
     "arquivo": WEB / "vendor" / "chessground" / "LICENSE"},
    {"id": "pecas", "nome": "Peças cburnett (Colin M.L. Burnett)", "papel": "O desenho das peças, que vem no chessground.",
     "licenca": "GPL-2.0 ou posterior", "site": "https://github.com/lichess-org/lila/tree/master/public/piece/cburnett",
     "arquivo": WEB / "vendor" / "chessground" / "LICENSE",
     "nota": "As peças são distribuídas sob a GPL-2.0 ou posterior; o app usa a opção da GPL-3.0 (o texto ao lado)."},
    {"id": "python-chess", "nome": "python-chess", "papel": "As regras, o PGN e a conversa com o Stockfish no servidor.",
     "licenca": "GPL-3.0 ou posterior", "site": "https://github.com/niklasf/python-chess", "pacote": "chess"},
    {"id": "chessjs", "nome": "chess.js", "papel": "Os lances permitidos na tela, na hora.",
     "licenca": "BSD-2-Clause", "site": "https://github.com/jhlywa/chess.js",
     "arquivo": WEB / "vendor" / "chess.js" / "LICENSE"},
    {"id": "puzzles", "nome": "Banco de puzzles do Lichess", "papel": "Os puzzles táticos (uma seleção de cerca de 100 mil).",
     "licenca": "CC0 1.0 (domínio público)", "site": "https://database.lichess.org/#puzzles", "texto": (
         "O banco de puzzles do Lichess (database.lichess.org) foi dedicado ao domínio público pelos autores, "
         "com a licença Creative Commons CC0 1.0 Universal: pode ser copiado, modificado e distribuído, "
         "inclusive para fins comerciais, sem pedir permissão.\n\n"
         "Texto completo da CC0 1.0: https://creativecommons.org/publicdomain/zero/1.0/legalcode\n\n"
         "Obrigado ao Lichess e a todos os jogadores que resolveram e avaliaram esses puzzles.")},
    {"id": "pywebview", "nome": "pywebview", "papel": "A janela do app (com o Edge WebView2 do Windows).",
     "licenca": "BSD-3-Clause", "site": "https://pywebview.flowrl.com", "pacote": "pywebview"},
    {"id": "fastapi", "nome": "FastAPI", "papel": "O servidor local que as telas usam.", "licenca": "MIT",
     "site": "https://fastapi.tiangolo.com", "pacote": "fastapi"},
    {"id": "uvicorn", "nome": "uvicorn", "papel": "Roda o servidor local.", "licenca": "BSD-3-Clause",
     "site": "https://www.uvicorn.org", "pacote": "uvicorn"},
    {"id": "httpx", "nome": "httpx", "papel": "Os pedidos à internet: IA, puzzles e importação de partidas.",
     "licenca": "BSD-3-Clause", "site": "https://www.python-httpx.org", "pacote": "httpx"},
    {"id": "zstandard", "nome": "zstandard", "papel": "Descompacta o arquivo de puzzles do Lichess.",
     "licenca": "BSD-3-Clause", "site": "https://github.com/indygreg/python-zstandard", "pacote": "zstandard"},
    {"id": "python", "nome": "Python", "papel": "A linguagem em que o servidor é escrito.", "licenca": "PSF-2.0",
     "site": "https://www.python.org", "arquivo": Path(sys.base_prefix) / "LICENSE.txt"},
]
_POR_ID = {c["id"]: c for c in CREDITOS}
_NOME_SEGURO = re.compile(r"^[A-Za-z0-9_.\-]{1,64}$")


def _distribuicao(nome: str) -> metadata.Distribution | None:
    try:
        return metadata.distribution(nome)
    except metadata.PackageNotFoundError:
        return None


def _licenca_do_pacote(dist: metadata.Distribution) -> str:
    """O nome curto da licença (License-Expression, License ou o classificador)."""
    expressao = dist.metadata.get("License-Expression")
    if expressao:
        return expressao
    texto = (dist.metadata.get("License") or "").strip()
    if texto and "\n" not in texto and len(texto) <= 40:
        return texto
    for classificador in dist.metadata.get_all("Classifier") or []:
        if classificador.startswith("License :: OSI Approved :: "):
            return classificador.removeprefix("License :: OSI Approved :: ")
    if texto:
        return texto.splitlines()[0][:40]
    # Sem nada nos metadados: a primeira linha do arquivo de licença ("MIT License")
    for arquivo in _arquivos_de_licenca(dist):
        try:
            primeira = next((l.strip() for l in arquivo.read_text(encoding="utf-8", errors="replace").splitlines()
                             if l.strip()), "")
        except OSError:
            continue
        if "license" in primeira.lower() and len(primeira) <= 40:
            return primeira.removesuffix(" License").removesuffix(" license")
    return "?"


def _arquivos_de_licenca(dist: metadata.Distribution) -> list[Path]:
    arquivos = []
    for arquivo in dist.files or []:
        nome = Path(str(arquivo)).name.upper()
        if any(nome.startswith(prefixo) for prefixo in ("LICEN", "COPYING", "NOTICE", "AUTHORS")):
            caminho = Path(dist.locate_file(arquivo))
            if caminho.is_file():
                arquivos.append(caminho)
    return arquivos


def _requisitos(dist: metadata.Distribution) -> list[str]:
    """As dependências obrigatórias (sem os "extras"). As que só valem em outro sistema não estão
    instaladas e ficam de fora sozinhas (só entram as que existem)."""
    nomes = []
    for requisito in dist.requires or []:
        nome, _, marcador = requisito.partition(";")
        if "extra" in marcador:
            continue
        nome = re.split(r"[\s<>=!~\[(]", nome.strip(), maxsplit=1)[0]
        if nome:
            nomes.append(nome)
    return nomes


def bibliotecas_python() -> list[dict]:
    """Todas as bibliotecas Python que o app usa (as pedidas e as dependências delas), com a licença."""
    vistas: dict[str, dict] = {}
    fila = list(RAIZES_PYTHON)
    while fila:
        nome = fila.pop(0)
        dist = _distribuicao(nome)
        if dist is None:
            continue
        chave = dist.metadata["Name"].lower().replace("_", "-")
        if chave in vistas:
            continue
        vistas[chave] = {"nome": dist.metadata["Name"], "versao": dist.version, "licenca": _licenca_do_pacote(dist),
                         "tem_texto": bool(_arquivos_de_licenca(dist))}
        fila.extend(_requisitos(dist))
    return sorted(vistas.values(), key=lambda b: b["nome"].lower())


def _versao_vendor(pasta: str) -> str | None:
    arquivo = WEB / "vendor" / pasta / "VERSAO.txt"
    try:
        return arquivo.read_text(encoding="utf-8").strip().split()[-1]
    except (OSError, IndexError):
        return None


def informacoes(versao_banco: int | None, nome_motor: str | None) -> dict:
    """Tudo o que a tela "Sobre" mostra (os textos das licenças vêm à parte, um por pedido)."""
    versoes = {"stockfish": nome_motor, "chessground": _versao_vendor("chessground"), "chessjs": _versao_vendor("chess.js"),
               "python": sys.version.split()[0]}
    creditos = []
    for c in CREDITOS:
        versao = versoes.get(c["id"])
        if c.get("pacote"):
            dist = _distribuicao(c["pacote"])
            versao = dist.version if dist else None
        if c["id"] == "app":
            versao = VERSAO
        creditos.append({"id": c["id"], "nome": c["nome"], "papel": c["papel"], "licenca": c["licenca"],
                         "site": c["site"], "versao": versao, "nota": c.get("nota"), "tem_texto": bool(texto_da_licenca(c["id"]))})
    return {"versao": VERSAO, "versao_banco": versao_banco, "creditos": creditos, "bibliotecas": bibliotecas_python(),
            "licenca_app": "GPL-3.0",
            "fonte": "O código-fonte (Python e JavaScript) vai junto com o app, na própria pasta: app/servidor e app/web."}


def texto_da_licenca(item: str) -> str | None:
    """O texto da licença de um crédito (pelo id) ou de uma biblioteca Python (pelo nome), ou None."""
    credito = _POR_ID.get(item)
    if credito is not None:
        if credito.get("texto"):
            return credito["texto"]
        if credito.get("pacote"):
            dist = _distribuicao(credito["pacote"])
            return _ler_pacote(dist) if dist else None
        partes = []
        for chave in ("arquivo", "autores"):
            arquivo = credito.get(chave)
            if arquivo is not None and Path(arquivo).is_file():
                try:
                    partes.append(Path(arquivo).read_text(encoding="utf-8", errors="replace"))
                except OSError:
                    log.warning("Não foi possível ler %s", Path(arquivo).name)
        if credito.get("nota") and partes:
            partes.insert(0, credito["nota"])
        return "\n\n".join(partes) or None
    if not _NOME_SEGURO.match(item):
        return None
    nomes = {b["nome"].lower() for b in bibliotecas_python()}
    if item.lower() not in nomes:
        return None   # só as bibliotecas que o app usa
    dist = _distribuicao(item)
    return _ler_pacote(dist) if dist else None


def _ler_pacote(dist: metadata.Distribution) -> str | None:
    partes = []
    for arquivo in _arquivos_de_licenca(dist):
        try:
            partes.append(f"--- {arquivo.name} ---\n{arquivo.read_text(encoding='utf-8', errors='replace')}")
        except OSError:
            continue
    if not partes:
        texto = (dist.metadata.get("License") or "").strip()
        return texto or None
    return "\n\n".join(partes)
