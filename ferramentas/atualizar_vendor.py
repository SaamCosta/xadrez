"""Copia as bibliotecas de front-end (chessground e chess.js) para app/web/vendor/.

Uso: .venv\\Scripts\\python.exe ferramentas\\atualizar_vendor.py

Baixa os pacotes direto do registro do npm (o mesmo arquivo que o `npm pack`
gera) e copia só o que o app usa. Os arquivos ficam no git, então o app funciona
offline e este script só precisa rodar para atualizar as versões.
"""

from __future__ import annotations

import io
import shutil
import sys
import tarfile
from pathlib import Path

import httpx

RAIZ = Path(__file__).resolve().parent.parent
VENDOR = RAIZ / "app" / "web" / "vendor"

# pacote npm -> (versão, pasta em vendor/, {arquivo no pacote: nome em vendor/})
PACOTES = {
    "@lichess-org/chessground": (
        "10.5.0",
        "chessground",
        {
            "package/dist/chessground.min.js": "chessground.min.js",
            "package/assets/chessground.base.css": "chessground.base.css",
            "package/assets/chessground.brown.css": "chessground.brown.css",
            "package/assets/chessground.cburnett.css": "chessground.cburnett.css",
            "package/LICENSE": "LICENSE",
        },
    ),
    "chess.js": (
        "1.4.0",
        "chess.js",
        {
            "package/dist/esm/chess.js": "chess.js",
            "package/LICENSE": "LICENSE",
        },
    ),
}


def url_tarball(pacote: str, versao: str) -> str:
    nome_curto = pacote.split("/")[-1]
    return f"https://registry.npmjs.org/{pacote}/-/{nome_curto}-{versao}.tgz"


def main() -> int:
    for pacote, (versao, pasta, arquivos) in PACOTES.items():
        url = url_tarball(pacote, versao)
        print(f"Baixando {pacote} {versao}")
        try:
            resposta = httpx.get(url, follow_redirects=True, timeout=60)
            resposta.raise_for_status()
        except httpx.HTTPError as erro:
            print(f"Falha ao baixar {url}: {erro}")
            return 1

        destino = VENDOR / pasta
        if destino.exists():
            shutil.rmtree(destino)
        destino.mkdir(parents=True)

        with tarfile.open(fileobj=io.BytesIO(resposta.content), mode="r:gz") as tar:
            for origem, nome in arquivos.items():
                membro = tar.extractfile(origem)
                if membro is None:
                    print(f"Arquivo {origem} não encontrado no pacote")
                    return 1
                (destino / nome).write_bytes(membro.read())

        (destino / "VERSAO.txt").write_text(f"{pacote} {versao}\n", encoding="utf-8")
        print(f"  OK em {destino.relative_to(RAIZ)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
