"""O app instalado pelo pacote dos amigos (7.2): Python embutido, arquivos "baixados da internet" e o
banco de puzzles que vem pronto.

- O Windows marca cada arquivo extraído de um .zip baixado com a "marca da internet" (o fluxo alternativo
  `Zone.Identifier`). O .NET Framework se recusa a carregar uma DLL com essa marca, e o pythonnet (que o
  pywebview usa para a janela) quebra: medido na 7.2, "Failed to resolve Python.Runtime.Loader.Initialize".
  `desbloquear` tira a marca (o mesmo que "Desbloquear" nas Propriedades do arquivo).
- O pacote leva `inicial/puzzles.db`; `preparar_puzzles` o leva para `dados/` na primeira vez.
- Versão nova (7.3): o pacote leva um `manifesto.json` com cada arquivo (tamanho e SHA-256). Extrair por cima não
  apaga o que saiu do app; `arquivos_velhos`/`limpar_velhos` apagam o que está nas pastas do app e não está no
  manifesto (uma lição apagada continuaria aparecendo, porque o conteúdo é lido da pasta), e
  `conferir_arquivos` acusa o que ficou diferente do pacote (um "Ignorar" no "Substituir os arquivos?" do
  Windows). A pasta `dados/` nunca é tocada.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
import sys
from pathlib import Path, PurePosixPath

from . import puzzles
from .caminhos import RAIZ

log = logging.getLogger(__name__)

PUZZLES_DO_PACOTE = RAIZ / "inicial" / "puzzles.db"
MARCA_DA_INTERNET = "Zone.Identifier"
# As pastas com DLLs do .NET que o pywebview carrega (desbloqueadas a cada abertura, por garantia)
PASTAS_DO_NET = ("pythonnet", "clr_loader", "webview")
MANIFESTO = "manifesto.json"
# As pastas que são só do app (trocadas inteiras numa versão nova). dados/ não está aqui, nem a raiz: na raiz só
# se apaga o que o manifesto da versão anterior listava (o amigo pode ter guardado outra coisa ali).
PASTAS_DO_APP = ("app", "ferramentas", "python", "engines", "inicial")
# O puzzles.db do pacote é movido para dados/ (ou apagado): não faz falta e não é "velho"
PUZZLES_RELATIVO = "inicial/puzzles.db"


def python_embutido() -> bool:
    """O app está rodando no Python embutido do pacote (e não numa .venv nem num Python instalado)."""
    return any(Path(sys.base_prefix).glob("python*._pth"))


def desbloquear(pasta: Path) -> int:
    """Tira a marca da internet de todos os arquivos da pasta (e das subpastas). Devolve quantos tinham."""
    tirados = 0
    for raiz, _pastas, arquivos in os.walk(pasta):
        for nome in arquivos:
            try:
                os.remove(os.path.join(raiz, nome) + ":" + MARCA_DA_INTERNET)
                tirados += 1
            except FileNotFoundError:
                continue
            except OSError:
                # Sem NTFS (pendrive em FAT) não há fluxos alternativos; sem permissão não há o que fazer
                continue
    return tirados


def desbloquear_dlls_da_janela() -> int:
    """Por garantia, a cada abertura: tira a marca das DLLs que o pywebview carrega (rápido: poucas pastas)."""
    tirados = 0
    for caminho in sys.path:
        for nome in PASTAS_DO_NET:
            pasta = Path(caminho) / nome
            if pasta.is_dir():
                tirados += desbloquear(pasta)
    if tirados:
        log.info("Marca da internet tirada de %s arquivo(s) da janela", tirados)
    return tirados


def preparar_puzzles(dados: Path, do_pacote: Path = PUZZLES_DO_PACOTE) -> str:
    """Leva o puzzles.db do pacote para a pasta de dados, se lá não houver um válido.

    Devolve "movido", "ja_tinha" (o de dados/ fica; o do pacote também, para uma reinstalação) ou
    "sem_pacote". O arquivo é movido (mesmo disco: instantâneo e sem ocupar o dobro)."""
    destino = dados / "puzzles.db"
    if puzzles.banco_valido(destino):
        return "ja_tinha"
    if not puzzles.banco_valido(do_pacote):
        return "sem_pacote"
    dados.mkdir(parents=True, exist_ok=True)
    destino.unlink(missing_ok=True)
    os.replace(do_pacote, destino)
    log.info("Banco de puzzles do pacote levado para a pasta de dados")
    return "movido"


# ---- Versão nova por cima (7.3) ------------------------------------------------------------------------


def sha256(arquivo: Path) -> str:
    h = hashlib.sha256()
    with open(arquivo, "rb") as f:
        for bloco in iter(lambda: f.read(1 << 20), b""):
            h.update(bloco)
    return h.hexdigest()


def montar_manifesto(pasta: Path, versao: str) -> dict:
    """O manifesto de uma pasta montada (gerar_pacote.py): todos os arquivos, menos ele mesmo."""
    arquivos = {}
    for caminho in sorted(pasta.rglob("*")):
        if caminho.is_file():
            relativo = caminho.relative_to(pasta).as_posix()
            if relativo != MANIFESTO:
                arquivos[relativo] = {"tamanho": caminho.stat().st_size, "sha256": sha256(caminho)}
    return {"app": "Xadrez", "versao": versao, "arquivos": arquivos}


def ler_manifesto(raiz: Path) -> dict | None:
    try:
        manifesto = json.loads((raiz / MANIFESTO).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(manifesto, dict) or not isinstance(manifesto.get("arquivos"), dict):
        return None
    return manifesto


_VERSAO = re.compile(r'^VERSAO\s*=\s*"([^"]+)"', re.M)


def versao_instalada(raiz: Path) -> str | None:
    """A versão do app numa pasta (lida do app/servidor/__init__.py, sem importar nada de lá)."""
    try:
        texto = (raiz / "app" / "servidor" / "__init__.py").read_text(encoding="utf-8")
    except OSError:
        return None
    achou = _VERSAO.search(texto)
    return achou.group(1) if achou else None


def _seguro(raiz: Path, relativo: str) -> Path | None:
    """O caminho de um item do manifesto dentro da raiz (nada de "..", caminho absoluto nem dados/)."""
    partes = PurePosixPath(relativo).parts
    if not partes or relativo.startswith("/") or ".." in partes or ":" in relativo or partes[0] == "dados":
        return None
    return raiz.joinpath(*partes)


def arquivos_velhos(raiz: Path, manifesto: dict, manifesto_antigo: dict | None = None) -> list[str]:
    """O que está nas pastas do app e não está no manifesto novo (menos o __pycache__ e o puzzles.db inicial), e
    o que o manifesto antigo listava na raiz e saiu do novo. Caminhos relativos, com "/"."""
    novos = set(manifesto["arquivos"])
    velhos = []
    for pasta in PASTAS_DO_APP:
        base = raiz / pasta
        if not base.is_dir():
            continue
        for atual, subpastas, arquivos in os.walk(base):
            subpastas[:] = [p for p in subpastas if p != "__pycache__"]
            for nome in arquivos:
                relativo = (Path(atual) / nome).relative_to(raiz).as_posix()
                if relativo not in novos and relativo != PUZZLES_RELATIVO:
                    velhos.append(relativo)
    for relativo in (manifesto_antigo or {}).get("arquivos", {}):
        if "/" not in relativo and relativo not in novos and relativo != MANIFESTO and (raiz / relativo).is_file():
            velhos.append(relativo)
    return sorted(velhos)


def _limpar_pycache(raiz: Path) -> None:
    """Tira o bytecode de fontes que não existem mais e as pastas que ficaram vazias. Uma pasta de biblioteca
    com só o __pycache__ viraria um "pacote de nome" importável e mudaria o comportamento de um `try: import`."""
    for pasta in PASTAS_DO_APP:
        base = raiz / pasta
        if not base.is_dir():
            continue
        for atual, subpastas, arquivos in os.walk(base, topdown=False):
            atual = Path(atual)
            if atual.name == "__pycache__":
                for nome in arquivos:
                    fonte = atual.parent / (nome.split(".", 1)[0] + ".py")
                    if not fonte.exists():
                        (atual / nome).unlink(missing_ok=True)
            try:
                if not any(atual.iterdir()) and atual != base:
                    atual.rmdir()
            except OSError:
                pass


def limpar_velhos(raiz: Path, manifesto: dict, manifesto_antigo: dict | None = None) -> list[str]:
    """Apaga os arquivos velhos (ver `arquivos_velhos`). Devolve os que apagou."""
    apagados = []
    for relativo in arquivos_velhos(raiz, manifesto, manifesto_antigo):
        caminho = _seguro(raiz, relativo)
        if caminho is None:
            continue
        try:
            caminho.unlink()
            apagados.append(relativo)
        except FileNotFoundError:
            continue
    _limpar_pycache(raiz)
    if apagados:
        log.info("Arquivos de uma versão anterior apagados: %s", len(apagados))
    return apagados


def conferir_arquivos(raiz: Path, manifesto: dict) -> list[str]:
    """Os arquivos que faltam ou estão diferentes do pacote (o puzzles.db inicial pode faltar: já foi movido)."""
    diferentes = []
    for relativo, info in manifesto["arquivos"].items():
        caminho = _seguro(raiz, relativo)
        if caminho is None:
            diferentes.append(relativo)
            continue
        if relativo == PUZZLES_RELATIVO and not caminho.exists():
            continue
        try:
            if caminho.stat().st_size != info.get("tamanho") or sha256(caminho) != info.get("sha256"):
                diferentes.append(relativo)
        except OSError:
            diferentes.append(relativo)
    return diferentes
