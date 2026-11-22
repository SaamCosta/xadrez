"""Backups de dados/ em dados/backups/ (subfase 6.1).

Cada backup é um .zip com:
- `xadrez.db`: partidas, análises, chat e todo o progresso. Copiado com a API de backup do SQLite
  (`sqlite3.Connection.backup`), que lê uma fotografia consistente mesmo com o app aberto e o banco em WAL;
  copiar o arquivo aberto poderia pegar o banco no meio de uma gravação (e sem o -wal).
- `config.json`: as preferências **e as chaves de IA**.
- `backup.json` (versão do app e do banco, data, tipo) e um `LEIA-ME.txt` curto.

Ficam de fora: o `puzzles.db` (é refeito pelo download), os logs e as pastas do navegador (webview, edge).

Tipos (pelo começo do nome do arquivo):
- `diario-AAAA-MM-DD.zip`: um por dia, feito sozinho ao abrir o app (e de hora em hora, se ele ficar aberto
  de um dia para o outro). Ficam os 7 mais recentes.
- `manual-AAAA-MM-DD-HHMMSS.zip` ("Fazer backup agora"), `antes-de-restaurar-…` e `antes-de-atualizar-…`
  (antes de uma migração do banco). Ficam os 7 mais recentes desses três juntos.

Restaurar (`restaurar`): só com o app fechado (ferramentas/restaurar_backup.py, pelo restaurar_backup.bat).
Antes, o estado atual vira um backup `antes-de-restaurar`.
"""

import json
import logging
import os
import re
import sqlite3
import tempfile
import threading
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from . import VERSAO
from .banco import MIGRACOES

log = logging.getLogger(__name__)

PASTA = "backups"
MANTER_DIARIOS = 7
MANTER_OUTROS = 7
INTERVALO_VERIFICACAO_S = 3600  # com o app aberto, confere de hora em hora se o dia mudou

TIPOS = ("diario", "manual", "antes-de-restaurar", "antes-de-atualizar")
NOMES_DOS_TIPOS = {
    "diario": "diário automático",
    "manual": "feito por você",
    "antes-de-restaurar": "antes de restaurar",
    "antes-de-atualizar": "antes de atualizar o banco",
}
_NOME = re.compile(r"^(?P<tipo>diario|manual|antes-de-restaurar|antes-de-atualizar)-"
                   r"(?P<data>\d{4}-\d{2}-\d{2})(?:-(?P<hora>\d{6}))?(?:-(?P<n>\d+))?\.zip$")

LEIA_ME = """Backup do app de Xadrez
=======================

Este arquivo tem:
- xadrez.db: suas partidas, análises, conversas com o professor e todo o progresso
  (puzzles, lições, aberturas e finais);
- config.json: suas preferências e as CHAVES DE IA (se você colou alguma).
  Por causa das chaves, não envie este arquivo para ninguém.

O banco de puzzles (puzzles.db) não entra: ele é baixado de novo pela tela de Puzzles.

Para restaurar: feche o app e abra o arquivo restaurar_backup.bat, na pasta do app.
Ele mostra os backups, pergunta qual e guarda antes uma cópia do estado atual.
"""


class ErroBackup(Exception):
    """Erro com uma mensagem que pode ir para a tela."""


def pasta_backups(dados: Path) -> Path:
    return Path(dados) / PASTA


def info_do_nome(arquivo: Path) -> dict | None:
    """Tipo e data de um backup pelo nome do arquivo (None se o nome não for de backup)."""
    achado = _NOME.match(arquivo.name)
    if not achado:
        return None
    hora = achado["hora"] or "000000"
    try:
        quando = datetime.strptime(f"{achado['data']} {hora}", "%Y-%m-%d %H%M%S")
    except ValueError:
        return None
    return {"tipo": achado["tipo"], "data": quando}


def listar(dados: Path) -> list[dict]:
    """Os backups da pasta, do mais novo para o mais velho."""
    pasta = pasta_backups(dados)
    if not pasta.is_dir():
        return []
    backups = []
    for arquivo in pasta.glob("*.zip"):
        info = info_do_nome(arquivo)
        if info is None:
            continue
        try:
            tamanho = arquivo.stat().st_size
        except OSError:
            continue
        backups.append({
            "nome": arquivo.name,
            "arquivo": arquivo,
            "tipo": info["tipo"],
            "nome_tipo": NOMES_DOS_TIPOS[info["tipo"]],
            "data": info["data"],
            "tamanho": tamanho,
        })
    # O diário só tem a data no nome: usa a hora do arquivo para ordenar com os do mesmo dia
    for backup in backups:
        if backup["tipo"] == "diario":
            try:
                modificado = datetime.fromtimestamp(backup["arquivo"].stat().st_mtime)
                if modificado.date() == backup["data"].date():
                    backup["data"] = modificado.replace(microsecond=0)
            except OSError:
                pass
    backups.sort(key=lambda b: (b["data"], b["nome"]), reverse=True)
    return backups


def publico(backup: dict) -> dict:
    """O que vai para a tela (sem o caminho completo)."""
    return {
        "nome": backup["nome"],
        "tipo": backup["tipo"],
        "nome_tipo": backup["nome_tipo"],
        "data": backup["data"].isoformat(timespec="seconds"),
        "tamanho": backup["tamanho"],
    }


def _copiar_banco(origem: Path, destino: Path) -> int:
    """Copia o banco com a API de backup do SQLite para um arquivo sem WAL. Devolve a versão do esquema."""
    fonte = sqlite3.connect(origem)
    try:
        copia = sqlite3.connect(destino)
        try:
            fonte.backup(copia)
            # A cópia herda o modo WAL do original; no backup ela fica num arquivo só
            copia.execute("PRAGMA journal_mode = DELETE")
            situacao = copia.execute("PRAGMA integrity_check").fetchone()[0]
            if situacao != "ok":
                raise ErroBackup(f"A cópia do banco não passou na verificação ({situacao}).")
            return copia.execute("PRAGMA user_version").fetchone()[0]
        finally:
            copia.close()
    finally:
        fonte.close()


def _nome_livre(pasta: Path, base: str) -> Path:
    arquivo = pasta / f"{base}.zip"
    n = 2
    while arquivo.exists():
        arquivo = pasta / f"{base}-{n}.zip"
        n += 1
    return arquivo


def fazer_backup(dados: Path, tipo: str = "manual", agora: Callable[[], datetime] = datetime.now) -> dict:
    """Cria um backup e apaga os antigos. Devolve o backup criado (como em `listar`)."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de backup desconhecido: {tipo}")
    dados = Path(dados)
    banco = dados / "xadrez.db"
    if not banco.is_file():
        raise ErroBackup("Ainda não há dados para guardar.")
    pasta = pasta_backups(dados)
    pasta.mkdir(parents=True, exist_ok=True)
    momento = agora().replace(microsecond=0)
    if tipo == "diario":
        destino = pasta / f"diario-{momento:%Y-%m-%d}.zip"
    else:
        destino = _nome_livre(pasta, f"{tipo}-{momento:%Y-%m-%d-%H%M%S}")

    descritor, temporario_db = tempfile.mkstemp(prefix=".copia-", suffix=".db", dir=pasta)
    os.close(descritor)
    temporario_zip = destino.with_name(f".{destino.name}.tmp")
    try:
        esquema = _copiar_banco(banco, Path(temporario_db))
        info = {"app": "Xadrez", "versao_app": VERSAO, "versao_banco": esquema,
                "criado_em": momento.isoformat(timespec="seconds"), "tipo": tipo}
        with zipfile.ZipFile(temporario_zip, "w", compression=zipfile.ZIP_DEFLATED) as arquivo_zip:
            arquivo_zip.write(temporario_db, "xadrez.db")
            config = dados / "config.json"
            if config.is_file():
                arquivo_zip.write(config, "config.json")
            arquivo_zip.writestr("backup.json", json.dumps(info, ensure_ascii=False, indent=2))
            arquivo_zip.writestr("LEIA-ME.txt", LEIA_ME)
        os.replace(temporario_zip, destino)
    except sqlite3.Error as erro:
        log.exception("Falha ao copiar o banco para o backup")
        raise ErroBackup("Não foi possível copiar o banco de dados para o backup.") from erro
    except OSError as erro:
        log.exception("Falha ao gravar o backup")
        raise ErroBackup("Não foi possível gravar o backup na pasta dados\\backups "
                         "(o disco pode estar cheio).") from erro
    finally:
        Path(temporario_db).unlink(missing_ok=True)
        temporario_zip.unlink(missing_ok=True)

    log.info("Backup criado: %s (%d KB)", destino.name, destino.stat().st_size // 1024)
    limpar_antigos(dados)
    return next(b for b in listar(dados) if b["nome"] == destino.name)


def limpar_antigos(dados: Path) -> list[str]:
    """Mantém os 7 diários e os 7 outros mais recentes. Devolve os nomes apagados."""
    apagados = []
    diarios = [b for b in listar(dados) if b["tipo"] == "diario"]
    outros = [b for b in listar(dados) if b["tipo"] != "diario"]
    for backup in diarios[MANTER_DIARIOS:] + outros[MANTER_OUTROS:]:
        try:
            backup["arquivo"].unlink()
            apagados.append(backup["nome"])
        except OSError:
            log.warning("Não foi possível apagar o backup antigo %s", backup["nome"])
    if apagados:
        log.info("Backups antigos apagados: %s", ", ".join(apagados))
    return apagados


def backup_diario(dados: Path, agora: Callable[[], datetime] = datetime.now) -> dict | None:
    """Faz o backup do dia se ele ainda não existe. Devolve o backup criado (ou None)."""
    hoje = agora()
    if (pasta_backups(dados) / f"diario-{hoje:%Y-%m-%d}.zip").exists():
        return None
    if not (Path(dados) / "xadrez.db").is_file():
        return None
    return fazer_backup(dados, "diario", agora)


def antes_de_atualizar(dados: Path, agora: Callable[[], datetime] = datetime.now) -> dict | None:
    """Se o banco existe e vai receber uma migração nova, guarda uma cópia antes (rápido: o banco é pequeno)."""
    banco = Path(dados) / "xadrez.db"
    if not banco.is_file():
        return None
    try:
        conexao = sqlite3.connect(banco)
        try:
            versao = conexao.execute("PRAGMA user_version").fetchone()[0]
        finally:
            conexao.close()
    except sqlite3.Error:
        return None
    if versao == 0 or versao >= len(MIGRACOES):
        return None
    try:
        return fazer_backup(dados, "antes-de-atualizar", agora)
    except ErroBackup:
        log.exception("Não foi possível fazer o backup antes de atualizar o banco")
        return None


def ler_backup(arquivo: Path) -> dict:
    """Confere um .zip de backup e devolve o backup.json (ou o que se sabe dele)."""
    try:
        with zipfile.ZipFile(arquivo) as arquivo_zip:
            nomes = set(arquivo_zip.namelist())
            if "xadrez.db" not in nomes:
                raise ErroBackup("Esse arquivo não é um backup do app (falta o xadrez.db).")
            info = {}
            if "backup.json" in nomes:
                try:
                    info = json.loads(arquivo_zip.read("backup.json").decode("utf-8"))
                except ValueError:
                    info = {}
            info["tem_config"] = "config.json" in nomes
            return info
    except (zipfile.BadZipFile, OSError) as erro:
        raise ErroBackup("Não foi possível abrir esse backup (o arquivo pode estar estragado).") from erro


def restaurar(dados: Path, arquivo: Path, agora: Callable[[], datetime] = datetime.now) -> dict:
    """Restaura um backup em `dados`. **Só com o app fechado** (quem chama segura a trava do app).

    Confere o backup inteiro antes de mexer em qualquer coisa; guarda o estado atual num backup
    `antes-de-restaurar`; grava o banco pela API de backup do SQLite (respeita o WAL que estiver lá)
    e troca o config.json. Devolve {"restaurado": nome, "antes": nome do backup do estado anterior ou None}."""
    dados = Path(dados)
    arquivo = Path(arquivo)
    info = ler_backup(arquivo)
    pasta = pasta_backups(dados)
    pasta.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".restaurar-", dir=pasta) as temporaria:
        temporaria = Path(temporaria)
        with zipfile.ZipFile(arquivo) as arquivo_zip:
            arquivo_zip.extract("xadrez.db", temporaria)
            config_nova = arquivo_zip.read("config.json") if info["tem_config"] else None
        banco_novo = temporaria / "xadrez.db"
        try:
            conexao = sqlite3.connect(banco_novo)
            try:
                situacao = conexao.execute("PRAGMA integrity_check").fetchone()[0]
                versao = conexao.execute("PRAGMA user_version").fetchone()[0]
            finally:
                conexao.close()
        except sqlite3.Error as erro:
            raise ErroBackup("O banco dentro desse backup está estragado.") from erro
        if situacao != "ok":
            raise ErroBackup("O banco dentro desse backup não passou na verificação.")
        if versao > len(MIGRACOES):
            raise ErroBackup("Esse backup é de uma versão mais nova do app.")
        if config_nova is not None:
            try:
                if not isinstance(json.loads(config_nova.decode("utf-8")), dict):
                    raise ValueError
            except ValueError as erro:
                raise ErroBackup("O config.json desse backup está estragado.") from erro

        antes = None
        if (dados / "xadrez.db").is_file():
            antes = fazer_backup(dados, "antes-de-restaurar", agora)["nome"]

        try:
            fonte = sqlite3.connect(banco_novo)
            try:
                destino = sqlite3.connect(dados / "xadrez.db")
                try:
                    fonte.backup(destino)
                    destino.execute("PRAGMA wal_checkpoint(TRUNCATE)")
                finally:
                    destino.close()
            finally:
                fonte.close()
        except sqlite3.Error as erro:
            log.exception("Falha ao restaurar o banco")
            raise ErroBackup(f"Não foi possível gravar o banco. O estado anterior está em {antes}.") from erro
        if config_nova is not None:
            temporario = dados / "config.json.tmp"
            temporario.write_bytes(config_nova)
            os.replace(temporario, dados / "config.json")

    log.info("Backup restaurado: %s (o estado anterior ficou em %s)", arquivo.name, antes)
    return {"restaurado": arquivo.name, "antes": antes, "versao_banco": versao}


class ServicoBackup:
    """O backup diário numa thread (não atrasa a janela) e o "Fazer backup agora" (um de cada vez)."""

    def __init__(self, dados: Path, agora: Callable[[], datetime] = datetime.now,
                 intervalo_s: float = INTERVALO_VERIFICACAO_S):
        self.dados = Path(dados)
        self.agora = agora
        self.intervalo_s = intervalo_s
        self._trava = threading.Lock()
        self._parar = threading.Event()
        self._thread: threading.Thread | None = None
        self.ultimo_erro: str | None = None

    def iniciar(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._rodar, name="backup-diario", daemon=True)
            self._thread.start()

    def _rodar(self) -> None:
        while not self._parar.is_set():
            self.diario()
            self._parar.wait(self.intervalo_s)

    def diario(self) -> dict | None:
        with self._trava:
            try:
                criado = backup_diario(self.dados, self.agora)
                self.ultimo_erro = None
                return criado
            except ErroBackup as erro:
                self.ultimo_erro = str(erro)
                log.warning("Backup diário não foi feito: %s", erro)
            except Exception:
                self.ultimo_erro = "Erro inesperado no backup diário (detalhes no log)."
                log.exception("Erro no backup diário")
            return None

    def agora_manual(self) -> dict:
        with self._trava:
            return fazer_backup(self.dados, "manual", self.agora)

    def encerrar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
