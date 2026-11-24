"""Restaura um backup de dados/backups/ (subfase 6.1). Use pelo restaurar_backup.bat, com o app FECHADO.

Uso: .venv\\Scripts\\python.exe ferramentas\\restaurar_backup.py [opções]

  --arquivo CAMINHO   o .zip a restaurar (padrão: pergunta, mostrando a lista de dados/backups)
  --dados PASTA       outra pasta de dados (padrão: dados/)
  --perfil ID         só este perfil (ex.: p2); sem ele, pergunta se há mais de um (com --sim: todos)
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

from app.servidor import backup, perfis  # noqa: E402
from app.servidor.caminhos import DADOS, arquivos_de_dados  # noqa: E402
from app.servidor.instancia import Trava  # noqa: E402


def perguntar(texto: str) -> str:
    """A resposta digitada, sem espaços nas pontas e sem a marca de UTF-8 que um "|" do PowerShell põe no começo."""
    return input(texto).replace("\ufeff", "").strip()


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
    resposta = perguntar("Digite o número do backup que quer restaurar (ou Enter para sair): ")
    if not resposta:
        return None
    if not resposta.isdigit() or not 1 <= int(resposta) <= len(lista):
        print("Número inválido. Nada foi mudado.")
        return None
    return lista[int(resposta) - 1]["arquivo"]


def escolher_perfil(dados: Path, info: dict) -> tuple[bool, str | None]:
    """Com perfis (8.3): restaurar todos ou um só? Devolve (seguir, perfil ou None = todos)."""
    if info["formato"] == 1:
        if not perfis.usa_perfis(dados):
            return True, None
        lista = perfis.listar(dados)
        if len(lista) == 1:
            return True, lista[0]["id"]
        print("\nEste backup é de antes dos perfis (um jogador só). Em qual perfil ele deve entrar?")
        for numero, item in enumerate(lista, start=1):
            print(f"  {numero:2d}. {item['nome']}")
        resposta = perguntar("Digite o número do perfil (ou Enter para sair): ")
        if not resposta.isdigit() or not 1 <= int(resposta) <= len(lista):
            print("Nada foi mudado.")
            return False, None
        return True, lista[int(resposta) - 1]["id"]
    if len(info["perfis"]) <= 1:
        return True, None
    print("\nEste backup tem estes perfis:")
    for numero, item in enumerate(info["perfis"], start=1):
        print(f"  {numero:2d}. {item['nome']}")
    resposta = perguntar("Digite T para restaurar TODOS, ou o número de UM perfil (Enter para sair): ").lower()
    if resposta in ("t", "todos"):
        return True, None
    if not resposta.isdigit() or not 1 <= int(resposta) <= len(info["perfis"]):
        print("Nada foi mudado.")
        return False, None
    return True, info["perfis"][int(resposta) - 1]["id"]


def main(argumentos: list[str] | None = None) -> int:
    leitor = argparse.ArgumentParser(description="Restaura um backup do app de Xadrez.")
    leitor.add_argument("--arquivo", type=Path)
    leitor.add_argument("--dados", type=Path, default=DADOS)
    leitor.add_argument("--perfil", help="só este perfil (ex.: p2); sem ele, pergunta (ou, com --sim, todos)")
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
        perfil = opcoes.perfil
        if perfil is None and not opcoes.sim:
            seguir, perfil = escolher_perfil(dados, info)
            if not seguir:
                return 1
        nomes = {p["id"]: p["nome"] for p in (info["perfis"] or perfis.listar(dados))}
        if perfil is None:
            print("Isto troca TODAS as partidas, o progresso e as configurações pelas do backup"
                  + (" (de todos os perfis do backup; um perfil criado depois dele continua como está)."
                     if info["formato"] == 2 else "."))
        else:
            print(f"Isto troca as partidas, o progresso e as preferências do perfil \"{nomes.get(perfil, perfil)}\" "
                  "pelas do backup. Os outros perfis e as chaves de IA ficam como estão.")
        print("O estado atual fica guardado antes, num backup \"antes-de-restaurar\".")
        if not opcoes.sim:
            if perguntar("Confirma? Digite S e Enter para restaurar: ").lower() not in ("s", "sim"):
                print("Nada foi mudado.")
                return 1
        try:
            resultado = backup.restaurar(dados, Path(arquivo), perfil=perfil)
        except (backup.ErroBackup, perfis.ErroPerfil) as erro:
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
