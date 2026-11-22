"""Restaura um backup de dados/backups/ (subfase 6.1). Use pelo restaurar_backup.bat, com o app FECHADO.

Uso: .venv\\Scripts\\python.exe ferramentas\\restaurar_backup.py [opções]

  --arquivo CAMINHO   o .zip a restaurar (padrão: pergunta, mostrando a lista de dados/backups)
  --dados PASTA       outra pasta de dados (padrão: dados/)
  --sim               não pede confirmação (para testes)

Antes de restaurar, o estado atual vira um backup "antes-de-restaurar" (dá para voltar atrás).
O banco é gravado pela API de backup do SQLite e o config.json é trocado. Enquanto restaura, o script
segura a trava do app (dados/app.lock): o app não abre no meio. Ver app/servidor/backup.py.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.servidor import backup  # noqa: E402
from app.servidor.caminhos import DADOS, arquivos_de_dados  # noqa: E402
from app.servidor.instancia import Trava  # noqa: E402


def _tamanho(n: int) -> str:
    return f"{n / 1024:.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:.1f} MB"


def escolher(dados: Path) -> Path | None:
    lista = backup.listar(dados)
    if not lista:
        print(f"Nenhum backup encontrado em {backup.pasta_backups(dados)}.")
        return None
    print("Backups disponíveis (o mais novo primeiro):\n")
    for numero, item in enumerate(lista, start=1):
        print(f"  {numero:2d}. {item['data']:%d/%m/%Y %H:%M}  {item['nome_tipo']:<28} {_tamanho(item['tamanho']):>8}"
              f"  ({item['nome']})")
    print()
    resposta = input("Digite o número do backup que quer restaurar (ou Enter para sair): ").strip()
    if not resposta:
        return None
    if not resposta.isdigit() or not 1 <= int(resposta) <= len(lista):
        print("Número inválido. Nada foi mudado.")
        return None
    return lista[int(resposta) - 1]["arquivo"]


def main(argumentos: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(description="Restaura um backup do app de Xadrez.")
    leitor.add_argument("--arquivo", type=Path)
    leitor.add_argument("--dados", type=Path, default=DADOS)
    leitor.add_argument("--sim", action="store_true")
    opcoes = leitor.parse_args(argumentos)
    dados = opcoes.dados.resolve()

    trava = Trava(arquivos_de_dados(dados)["trava"])
    if not trava.adquirir():
        print("O app de Xadrez está aberto. Feche a janela dele e rode este arquivo de novo.")
        return 2
    try:
        arquivo = opcoes.arquivo or escolher(dados)
        if arquivo is None:
            return 1
        try:
            info = backup.ler_backup(arquivo)
        except backup.ErroBackup as erro:
            print(erro)
            return 1
        quando = info.get("criado_em", "?").replace("T", " ")
        print(f"\nBackup escolhido: {Path(arquivo).name} (feito em {quando}).")
        print("Isto troca TODAS as partidas, o progresso e as configurações pelas do backup.")
        print("O estado atual fica guardado antes, num backup \"antes-de-restaurar\".")
        if not opcoes.sim:
            if input("Confirma? Digite S e Enter para restaurar: ").strip().lower() not in ("s", "sim"):
                print("Nada foi mudado.")
                return 1
        try:
            resultado = backup.restaurar(dados, Path(arquivo))
        except backup.ErroBackup as erro:
            print(f"\nNão foi possível restaurar: {erro}")
            return 1
        print(f"\nPronto! Backup restaurado: {resultado['restaurado']}.")
        if resultado["antes"]:
            print(f"O estado de antes ficou guardado em dados\\backups\\{resultado['antes']}.")
        print("Pode abrir o app pelo ícone \"Xadrez\" na área de trabalho.")
        return 0
    finally:
        trava.liberar()


if __name__ == "__main__":
    sys.exit(main())
