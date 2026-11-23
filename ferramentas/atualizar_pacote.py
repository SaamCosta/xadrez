"""Versão nova sem perder os dados (7.3), chamada pelo atualizar.bat da pasta da VERSÃO NOVA.

O amigo baixa o .zip novo, extrai onde quiser (Downloads serve) e dá dois cliques no atualizar.bat de lá:
1. acha a pasta instalada pelo atalho "Xadrez" da área de trabalho (ou pergunta; ou --destino);
2. confere que é uma instalação do Xadrez (e não a pasta de desenvolvimento, com .git/.venv) e que a versão
   nova não é mais velha que a instalada; pede a confirmação "S";
3. pega a trava do app (dados/app.lock): com o app aberto, para sem mudar nada;
4. guarda um backup "antes-de-atualizar" dos dados (dados/backups);
5. copia os arquivos da versão nova por cima (do manifesto.json; o puzzles.db inicial só se dados/ não tiver
   um válido) e, por último, o manifesto;
6. roda na pasta instalada os passos do instalar_pacote.py: apaga o que saiu do app, confere tudo com o
   manifesto, desbloqueia, Stockfish, puzzles, pré-compila e recria o atalho.
A pasta dados/ nunca é copiada nem apagada. Ao abrir, o banco migra sozinho e o app mostra as Novidades.

Uso: python\\python.exe ferramentas\\atualizar_pacote.py [--destino PASTA] [--sim] [--destino-atalho PASTA]
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.servidor import VERSAO, puzzles  # noqa: E402
from app.servidor.instancia import Trava  # noqa: E402
from app.servidor.pacote import (MANIFESTO, PUZZLES_RELATIVO, ler_manifesto, versao_instalada)  # noqa: E402
from app.servidor.primeiro_uso import chave_versao  # noqa: E402
from app.servidor.stockfish import SEM_JANELA  # noqa: E402

sys.path.insert(0, str(RAIZ / "ferramentas"))
import instalar_pacote  # noqa: E402
from instalar_pacote import APP_ABERTO, guardar_backup  # noqa: E402


class ErroAtualizacao(Exception):
    pass


def pasta_do_atalho(pasta_atalho: Path | None = None) -> Path | None:
    """A pasta do app para onde aponta o atalho "Xadrez" (a "Iniciar em" do atalho), se houver um."""
    destino = f"'{pasta_atalho}'" if pasta_atalho else "[Environment]::GetFolderPath('Desktop')"
    script = ("[Console]::OutputEncoding = [Text.Encoding]::UTF8; "
              f"$l = Join-Path ({destino}) 'Xadrez.lnk'; "
              "if (Test-Path -LiteralPath $l) { (New-Object -ComObject WScript.Shell).CreateShortcut($l).WorkingDirectory }")
    try:
        saida = subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, timeout=60,
                               creationflags=SEM_JANELA)
    except (OSError, subprocess.TimeoutExpired):
        return None
    texto = saida.stdout.decode("utf-8", errors="replace").strip()
    return Path(texto) if texto else None


def conferir_destino(destino: Path, origem: Path = RAIZ, versao_nova: str = VERSAO) -> str:
    """A versão instalada no destino. Levanta ErroAtualizacao se não der para atualizar essa pasta."""
    if not (destino / "iniciar.pyw").is_file() or not (destino / "app" / "servidor").is_dir():
        raise ErroAtualizacao(f"A pasta {destino} não tem o Xadrez instalado (falta o iniciar.pyw).")
    if (destino / ".git").exists() or (destino / ".venv").exists():
        raise ErroAtualizacao(f"A pasta {destino} é a de desenvolvimento do app (tem .git ou .venv): ela se\n"
                              "atualiza pelo git, não por aqui. Nada foi mudado.")
    antiga = versao_instalada(destino)
    if antiga is None:
        raise ErroAtualizacao(f"Não deu para ler a versão instalada em {destino}.")
    if chave_versao(antiga) > chave_versao(versao_nova):
        raise ErroAtualizacao(f"A versão instalada ({antiga}) é mais nova que esta ({versao_nova}). Nada foi mudado.")
    return antiga


def copiar_versao_nova(origem: Path, destino: Path, manifesto: dict) -> int:
    """Copia os arquivos do manifesto por cima e, por último, o próprio manifesto. Devolve quantos copiou."""
    dados = destino / "dados"
    levar_puzzles = not puzzles.banco_valido(dados / "puzzles.db")
    copiados = 0
    for relativo in manifesto["arquivos"]:
        if relativo == PUZZLES_RELATIVO and not levar_puzzles:
            continue
        de = origem.joinpath(*relativo.split("/"))
        para = destino.joinpath(*relativo.split("/"))
        if relativo.split("/")[0] == "dados" or ".." in relativo.split("/"):
            continue  # nunca acontece num manifesto do gerador; por garantia
        para.parent.mkdir(parents=True, exist_ok=True)
        temporario = para.with_name(para.name + ".novo")
        shutil.copy2(de, temporario)
        os.replace(temporario, para)
        copiados += 1
    shutil.copy2(origem / MANIFESTO, destino / MANIFESTO)
    return copiados


def ler_resposta(entrada, texto: str) -> str:
    """O que a pessoa digitou, sem espaços, aspas de um caminho arrastado e o BOM que o PowerShell põe ao
    canalizar um texto; uma entrada fechada (EOF) vale como "nada"."""
    try:
        resposta = entrada(texto)
    except EOFError:
        return ""
    return resposta.replace("\ufeff", "").strip().strip('"').strip()


def perguntar_destino(entrada=input, saida=print) -> Path | None:
    saida("Não achei o atalho \"Xadrez\" na área de trabalho.")
    saida("Arraste para esta janela a pasta Xadrez onde o app está instalado (ou cole o caminho) e aperte Enter.")
    resposta = ler_resposta(entrada, "Pasta: ")
    return Path(resposta) if resposta else None


def atualizar(origem: Path = RAIZ, destino: Path | None = None, sim: bool = False, destino_atalho: Path | None = None,
              entrada=input, saida=print, atalho: bool = True, janela: tuple | None = None) -> int:
    manifesto = ler_manifesto(origem)
    if manifesto is None:
        saida("Esta pasta não é a de um pacote do Xadrez (falta o manifesto.json).")
        return 1
    saida(f"Atualizar o Xadrez para a versão {VERSAO}\n")
    if destino is None:
        destino = pasta_do_atalho(destino_atalho)
        if destino is not None:
            saida(f"O atalho \"Xadrez\" aponta para: {destino}")
        else:
            destino = perguntar_destino(entrada, saida)
            if destino is None:
                saida("Nada foi mudado.")
                return 1
    destino = destino.resolve()
    if destino == origem.resolve():
        saida("Esta já é a pasta instalada: os arquivos ficam onde estão, e o app confere o resto.\n")
        return instalar_pacote.instalar(origem, atalho=atalho, destino_atalho=destino_atalho, saida=saida,
                                        janela=janela)
    try:
        antiga = conferir_destino(destino, origem)
    except ErroAtualizacao as erro:
        saida(f"ERRO: {erro}")
        return 1
    mesma = "a mesma versão, " if antiga == VERSAO else ""
    saida(f"Instalado ali: Xadrez {antiga} ({mesma}as suas partidas, o progresso e as configurações ficam).")
    if not sim:
        resposta = ler_resposta(entrada, f"Atualizar essa pasta para a versão {VERSAO}? Digite S e Enter: ").lower()
        if resposta not in ("s", "sim"):
            saida("Nada foi mudado.")
            return 1
    saida("")

    dados = destino / "dados"
    trava = Trava(dados / "app.lock")
    if not trava.adquirir():
        saida("ERRO: " + APP_ABERTO)
        return 1
    try:
        saida("Antes de tudo, um backup dos seus dados ...")
        estado, texto = guardar_backup(dados)
        saida(("   ERRO: " if estado == instalar_pacote.ERRO else "   ") + texto.replace("\n", "\n   "))
        if estado == instalar_pacote.ERRO:
            return 1
        saida("Copiando os arquivos da versão nova ...")
        manifesto_antigo = ler_manifesto(destino)
        try:
            copiados = copiar_versao_nova(origem, destino, manifesto)
        except OSError as erro:
            saida(f"   ERRO: não deu para copiar um arquivo ({erro.strerror or erro}).\n"
                  "   Feche o app (e outras janelas abertas na pasta dele) e rode o atualizar.bat de novo:\n"
                  "   ele continua de onde parou. Os seus dados não foram mexidos.")
            return 1
        saida(f"   {copiados} arquivos copiados.\n")
        return instalar_pacote.instalar(
            destino, dados, atalho=atalho, destino_atalho=destino_atalho, saida=saida, janela=janela,
            trava_presa=True, ja_tem_backup=True, manifesto_antigo=manifesto_antigo,
            titulo=f"Preparando a versão {VERSAO} em {destino}",
            final=(f"O Xadrez foi atualizado para a versão {VERSAO}. Abra pelo ícone \"Xadrez\".\n"
                   f"Esta pasta ({origem}) já pode ser apagada."))
    finally:
        trava.liberar()


def main() -> None:
    parser = argparse.ArgumentParser(description="Atualiza o Xadrez instalado para esta versão, sem perder os dados.")
    parser.add_argument("--destino", type=Path, help="a pasta instalada (padrão: a do atalho da área de trabalho)")
    parser.add_argument("--sim", action="store_true", help="não pede a confirmação (para testes)")
    parser.add_argument("--destino-atalho", type=Path, help="outra pasta para o atalho (para os testes)")
    args, _ = parser.parse_known_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(atualizar(destino=args.destino, sim=args.sim, destino_atalho=args.destino_atalho))


if __name__ == "__main__":
    main()
