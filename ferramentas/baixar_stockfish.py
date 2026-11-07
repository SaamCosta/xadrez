"""Baixa o Stockfish oficial (release estável mais recente) para engines/stockfish/.

Uso: .venv\\Scripts\\python.exe ferramentas\\baixar_stockfish.py [--forcar]

- Busca a última release em github.com/official-stockfish/Stockfish.
- Prefere a build "universal" (que escolhe sozinha as instruções da CPU).
  Se a release não tiver essa build, escolhe AVX2 ou uma build mais compatível
  conforme a CPU.
- Extrai em engines/stockfish/stockfish.exe e confere se responde ao comando `uci`.
"""

from __future__ import annotations

import ctypes
import io
import platform
import shutil
import sys
import zipfile
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.servidor.stockfish import identificar as testar_uci  # noqa: E402

PASTA_DESTINO = RAIZ / "engines" / "stockfish"
EXECUTAVEL = PASTA_DESTINO / "stockfish.exe"
URL_RELEASE = "https://api.github.com/repos/official-stockfish/Stockfish/releases/latest"

# IsProcessorFeaturePresent: constantes do Windows
PF_AVX2_INSTRUCTIONS_AVAILABLE = 40

# Ordem de preferência das builds, da mais rápida para a mais compatível
BUILDS_AVX2 = ["universal", "avx2", "bmi2", "sse41-popcnt", "x86-64"]
BUILDS_COMPATIVEIS = ["universal", "sse41-popcnt", "x86-64"]


def cpu_tem(recurso: int) -> bool:
    try:
        return bool(ctypes.windll.kernel32.IsProcessorFeaturePresent(recurso))
    except Exception:
        return False


def escolher_asset(assets: list[dict], tem_avx2: bool, excluir: str | None = None) -> dict | None:
    """Escolhe o .zip para Windows x86-64 mais adequado à CPU (ignorando o já tentado)."""
    candidatos = {}
    for asset in assets:
        nome = asset["name"].lower()
        if asset["name"] == excluir or not (nome.startswith("stockfish-windows-x86-64") and nome.endswith(".zip")):
            continue
        sufixo = nome.removeprefix("stockfish-windows-x86-64").removesuffix(".zip").lstrip("-")
        candidatos[sufixo or "x86-64"] = asset

    for build in BUILDS_AVX2 if tem_avx2 else BUILDS_COMPATIVEIS:
        if build in candidatos:
            return candidatos[build]
    return None


def baixar(url: str) -> bytes:
    print(f"Baixando {url}")
    partes = []
    with httpx.stream("GET", url, follow_redirects=True, timeout=60) as resposta:
        resposta.raise_for_status()
        total = int(resposta.headers.get("content-length", 0))
        recebido = 0
        ultimo = -1
        for bloco in resposta.iter_bytes(1 << 16):
            partes.append(bloco)
            recebido += len(bloco)
            if total:
                pct = recebido * 100 // total
                if pct // 10 != ultimo:
                    ultimo = pct // 10
                    print(f"  {pct}% ({recebido // (1 << 20)} de {total // (1 << 20)} MB)")
    return b"".join(partes)


def extrair_exe(conteudo_zip: bytes) -> None:
    """Extrai a pasta do zip em engines/stockfish/ e renomeia o .exe principal."""
    with zipfile.ZipFile(io.BytesIO(conteudo_zip)) as zf:
        exes = [n for n in zf.namelist() if n.lower().endswith(".exe")]
        if not exes:
            raise RuntimeError("O zip do Stockfish não tem nenhum .exe")
        # O executável principal fica na raiz da pasta do zip (os outros, se houver, ficam em subpastas)
        principal = min(exes, key=lambda n: n.count("/"))
        prefixo = principal.rsplit("/", 1)[0] + "/" if "/" in principal else ""

        if PASTA_DESTINO.exists():
            shutil.rmtree(PASTA_DESTINO)
        PASTA_DESTINO.mkdir(parents=True)

        for nome in zf.namelist():
            if nome.endswith("/") or not nome.startswith(prefixo):
                continue
            relativo = nome[len(prefixo):]
            # Só o necessário para rodar: executáveis, DLLs e a licença/autores da raiz
            e_binario = relativo.lower().endswith((".exe", ".dll"))
            e_licenca = "/" not in relativo and relativo.upper().startswith(("COPYING", "AUTHORS"))
            if e_binario or e_licenca:
                destino = PASTA_DESTINO / relativo
                destino.parent.mkdir(parents=True, exist_ok=True)
                destino.write_bytes(zf.read(nome))

        (PASTA_DESTINO / principal[len(prefixo):]).rename(EXECUTAVEL)


def main() -> int:
    forcar = "--forcar" in sys.argv
    if EXECUTAVEL.exists() and not forcar:
        nome = testar_uci()
        if nome:
            print(f"Stockfish já instalado: {nome}. Use --forcar para baixar de novo.")
            return 0

    if platform.machine().lower() not in ("amd64", "x86_64"):
        print(f"Arquitetura não suportada por este script: {platform.machine()}")
        return 1

    tem_avx2 = cpu_tem(PF_AVX2_INSTRUCTIONS_AVAILABLE)
    print(f"CPU com AVX2: {'sim' if tem_avx2 else 'não'}")

    try:
        release = httpx.get(URL_RELEASE, timeout=30, follow_redirects=True).json()
    except httpx.HTTPError as erro:
        print(f"Não foi possível consultar o GitHub (sem internet?): {erro}")
        return 1
    print(f"Última versão estável: {release.get('name') or release.get('tag_name')}")

    asset = escolher_asset(release.get("assets", []), tem_avx2)
    if asset is None:
        print("Nenhuma build para Windows x86-64 encontrada na release.")
        return 1

    extrair_exe(baixar(asset["browser_download_url"]))
    nome = testar_uci()

    # Se a build escolhida não rodar (ex.: instrução não suportada), tenta a mais compatível
    if not nome and tem_avx2:
        print("A build escolhida não respondeu. Tentando a build mais compatível...")
        asset = escolher_asset(release.get("assets", []), tem_avx2=False, excluir=asset["name"])
        if asset:
            extrair_exe(baixar(asset["browser_download_url"]))
            nome = testar_uci()

    if not nome:
        print("ERRO: o Stockfish foi baixado, mas não respondeu ao comando 'uci'.")
        return 1

    print(f"OK: {nome} em {EXECUTAVEL.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
