"""Baixa o banco de puzzles do Lichess e grava a seleção em dados/puzzles.db.

Uso: .venv\\Scripts\\python.exe ferramentas\\importar_puzzles.py [opções]

  --arquivo CAMINHO   usa um arquivo já baixado (.csv.zst ou .csv) em vez de baixar; ele não é apagado
  --total N           quantos puzzles escolher (padrão: 100000)
  --manter-download   não apaga o arquivo baixado no fim
  --dados PASTA       outra pasta de dados (padrão: dados/)

O mesmo que o botão "Baixar puzzles" do app. O download (~300 MB) continua de onde parou se for
interrompido (Ctrl+C também). Ver app/servidor/importacao_puzzles.py.
"""

from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.servidor import puzzles  # noqa: E402
from app.servidor.caminhos import DADOS  # noqa: E402
from app.servidor.importacao_puzzles import (TOTAL_ALVO, ErroImportacao, ImportacaoCancelada,  # noqa: E402
                                             importar)
from app.servidor.temas import nome_do_tema  # noqa: E402

ETAPAS = {"conectando": "Conectando", "baixando": "Baixando", "selecionando": "Selecionando", "gravando": "Gravando"}


class Mostrador:
    """Uma linha de progresso que se reescreve (no máximo 4 vezes por segundo)."""

    def __init__(self):
        self.ultimo = 0.0
        self.etapa = None

    def __call__(self, dados: dict) -> None:
        agora = time.monotonic()
        mudou = dados["etapa"] != self.etapa
        terminou = dados["total"] and dados["feitos"] >= dados["total"]
        if not (mudou or terminou or agora - self.ultimo >= 0.25):
            return
        if mudou and self.etapa is not None:
            print()
        self.etapa = dados["etapa"]
        self.ultimo = agora
        feitos, total = dados["feitos"], dados["total"]
        pct = f"{feitos * 100 / total:5.1f}%" if total else "   ..."
        if dados["etapa"] == "baixando":
            extra = f"{feitos / 2**20:6.1f} de {total / 2**20:.1f} MB"
            if dados.get("velocidade"):
                extra += f"  ({dados['velocidade'] / 2**20:.1f} MB/s)"
        elif dados["etapa"] == "selecionando":
            extra = f"{(dados.get('linhas') or 0):>10,} puzzles lidos".replace(",", ".")
        elif dados["etapa"] == "gravando":
            extra = f"{feitos:,} de {total:,}".replace(",", ".")
        else:
            extra = ""
        print(f"\r{ETAPAS.get(dados['etapa'], dados['etapa']):<13} {pct}  {extra:<40}", end="", flush=True)


def mostrar_resumo(arquivo: Path) -> None:
    resumo = puzzles.resumo(arquivo)
    if not resumo["existe"]:
        return
    print(f"\nBanco: {arquivo} ({resumo['tamanho_mb']} MB), {resumo['total']:,} puzzles".replace(",", "."))
    print("\nPor faixa de rating:")
    maior = max(max(faixa["quantidade"] for faixa in resumo["faixas"]), 1)
    for faixa in resumo["faixas"]:
        barra = "#" * round(faixa["quantidade"] * 40 / maior)
        print(f"  {faixa['de']:>4}–{faixa['ate']:<4} {faixa['quantidade']:>7,}  {barra}".replace(",", "."))
    print("\nTemas (sem os descritivos), do mais comum ao menos comum:")
    temas = [t for t in resumo["temas"] if not t["descritivo"]]
    for tema in temas:
        print(f"  {nome_do_tema(tema['tema']):<28} {tema['tema']:<20} {tema['quantidade']:>7,}".replace(",", "."))


def main() -> int:
    parser = argparse.ArgumentParser(description="Importa os puzzles do Lichess para dados/puzzles.db.")
    parser.add_argument("--arquivo", type=Path)
    parser.add_argument("--total", type=int, default=TOTAL_ALVO)
    parser.add_argument("--manter-download", action="store_true")
    parser.add_argument("--dados", type=Path, default=DADOS)
    args = parser.parse_args()

    if args.arquivo and not args.arquivo.is_file():
        print(f"Arquivo não encontrado: {args.arquivo}")
        return 1
    cancelar = threading.Event()
    inicio = time.monotonic()
    try:
        resultado = importar(args.dados, arquivo=args.arquivo, total=args.total, progresso=Mostrador(),
                             cancelar=cancelar, manter_download=args.manter_download)
    except KeyboardInterrupt:
        print("\nInterrompido. O que já foi baixado fica guardado; rode de novo para continuar.")
        return 1
    except ImportacaoCancelada:
        print("\nCancelado.")
        return 1
    except ErroImportacao as erro:
        print(f"\nERRO: {erro}")
        return 1
    print(f"\n\nLidos: {resultado['lidos']:,} · bons candidatos: {resultado['candidatos']:,} · "
          f"gravados: {resultado['gravados']:,} · inválidos: {resultado['invalidos']}".replace(",", "."))
    if resultado["temas_desconhecidos"]:
        print("Temas sem tradução: " + ", ".join(resultado["temas_desconhecidos"]))
    print(f"Tempo total: {time.monotonic() - inicio:.0f} s")
    mostrar_resumo(args.dados / "puzzles.db")
    return 0


if __name__ == "__main__":
    sys.exit(main())
