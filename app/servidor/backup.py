"""Backups de dados/ em dados/backups/ (subfase 6.1; com perfis, 8.3).

Cada backup é um .zip com:
- **com perfis (8.3)**: o `config.json` de fora (as chaves de IA, a janela e a lista dos perfis) e, para cada
  perfil, `perfis/<id>/xadrez.db` e `perfis/<id>/config.json` (as preferências dele);
- **antes da 8.3** (instalação sem perfis): `xadrez.db` e `config.json` na raiz do zip.
Os bancos são copiados com a API de backup do SQLite (`sqlite3.Connection.backup`), que lê uma fotografia
consistente mesmo com o app aberto e o banco em WAL; copiar o arquivo aberto poderia pegar o banco no meio de
uma gravação (e sem o -wal). Mais `backup.json` (versão do app e dos bancos, data, tipo) e um `LEIA-ME.txt`.

Ficam de fora: o `puzzles.db` (é refeito pelo download), os logs e as pastas do navegador (webview, edge).

Tipos (pelo começo do nome do arquivo):
- `diario-AAAA-MM-DD.zip`: um por dia, feito sozinho ao abrir o app (e de hora em hora, se ele ficar aberto
  de um dia para o outro). Ficam os 7 mais recentes.
- `manual-AAAA-MM-DD-HHMMSS.zip` ("Fazer backup agora"), `antes-de-restaurar-…`, `antes-de-atualizar-…`
  (antes de uma migração do banco ou da mudança para os perfis) e `antes-de-apagar-…` (antes de apagar um
  perfil). Ficam os 7 mais recentes desses juntos.

Restaurar (`restaurar`): só com o app fechado (ferramentas/restaurar_backup.py, pelo restaurar_backup.bat).
Antes, o estado atual vira um backup `antes-de-restaurar`. Com perfis, restaura todos ou só um.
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

from . import VERSAO, perfis
from .banco import MIGRACOES
from .config import DO_PERFIL, atualizar_config

log = logging.getLogger(__name__)

PASTA = "backups"
MANTER_DIARIOS = 7
MANTER_OUTROS = 7
INTERVALO_VERIFICACAO_S = 3600  # com o app aberto, confere de hora em hora se o dia mudou

TIPOS = ("diario", "manual", "antes-de-restaurar", "antes-de-atualizar", "antes-de-apagar")
NOMES_DOS_TIPOS = {
    "diario": "diário automático",
    "manual": "feito por você",
    "antes-de-restaurar": "antes de restaurar",
    "antes-de-atualizar": "antes de atualizar o app",
    "antes-de-apagar": "antes de apagar um perfil",
}
_NOME = re.compile(r"^(?P<tipo>diario|manual|antes-de-restaurar|antes-de-atualizar|antes-de-apagar)-"
                   r"(?P<data>\d{4}-\d{2}-\d{2})(?:-(?P<hora>\d{6}))?(?:-(?P<n>\d+))?\.zip$")
_BANCO_DE_PERFIL = re.compile(r"^perfis/(p[1-9]\d{0,4})/xadrez\.db$")

LEIA_ME = """Backup do app de Xadrez
=======================

Este arquivo tem, para cada perfil (na pasta perfis):
- xadrez.db: as partidas, análises, conversas com o professor, posições, fichas e todo o progresso
  (puzzles, lições, aberturas e finais);
- config.json: as preferências do perfil.
E o config.json de fora, com a lista dos perfis e as CHAVES DE IA (se você colou alguma).
Por causa das chaves, não envie este arquivo para ninguém.

O banco de puzzles (puzzles.db) não entra: ele é baixado de novo pela tela de Puzzles.

Para restaurar: feche o app e abra o arquivo restaurar_backup.bat, na pasta do app.
Ele mostra os backups, pergunta qual (e, com perfis, se é para restaurar todos ou um só)
e guarda antes uma cópia do estado atual.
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


def _itens(dados: Path) -> list[tuple[str, Path]]:
    """(caminho dentro do zip, pasta do banco e do config) de cada banco que existe."""
    dados = Path(dados)
    if not perfis.usa_perfis(dados):
        return [("", dados)] if (dados / "xadrez.db").is_file() else []
    return [(f"perfis/{perfil_id}/", banco.parent) for perfil_id, banco in perfis.bancos(dados) if banco.is_file()]


def fazer_backup(dados: Path, tipo: str = "manual", agora: Callable[[], datetime] = datetime.now) -> dict:
    """Cria um backup (com todos os perfis) e apaga os antigos. Devolve o backup criado (como em `listar`)."""
    if tipo not in TIPOS:
        raise ValueError(f"Tipo de backup desconhecido: {tipo}")
    dados = Path(dados)
    itens = _itens(dados)
    if not itens:
        raise ErroBackup("Ainda não há dados para guardar.")
    com_perfis = perfis.usa_perfis(dados)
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
        versoes = []
        with zipfile.ZipFile(temporario_zip, "w", compression=zipfile.ZIP_DEFLATED) as arquivo_zip:
            for prefixo, pasta_banco in itens:
                Path(temporario_db).unlink(missing_ok=True)
                esquema = _copiar_banco(pasta_banco / "xadrez.db", Path(temporario_db))
                versoes.append({"id": prefixo.split("/")[1], "versao_banco": esquema} if prefixo
                               else {"versao_banco": esquema})
                arquivo_zip.write(temporario_db, f"{prefixo}xadrez.db")
                config = pasta_banco / "config.json"
                if config.is_file():
                    arquivo_zip.write(config, f"{prefixo}config.json")
            if com_perfis and (dados / "config.json").is_file():
                arquivo_zip.write(dados / "config.json", "config.json")
            info = {"app": "Xadrez", "versao_app": VERSAO, "versao_banco": max(v["versao_banco"] for v in versoes),
                    "criado_em": momento.isoformat(timespec="seconds"), "tipo": tipo}
            if com_perfis:
                info.update({"formato": 2, "perfis": versoes})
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
    if not perfis.tem_dados(dados):
        return None
    return fazer_backup(dados, "diario", agora)


def antes_de_atualizar(dados: Path, agora: Callable[[], datetime] = datetime.now,
                       banco: Path | None = None) -> dict | None:
    """Se o banco existe e vai receber uma migração nova, guarda uma cópia antes (rápido: o banco é pequeno).
    `banco`: com perfis (8.3), o do perfil que vai abrir; o backup leva todos."""
    banco = Path(banco) if banco is not None else Path(dados) / "xadrez.db"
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
    """Confere um .zip de backup e devolve o backup.json (ou o que se sabe dele).

    `formato` 1 (antes da 8.3: `xadrez.db` na raiz) ou 2 (com perfis: `perfis` = [{"id", "nome", ...}])."""
    try:
        with zipfile.ZipFile(arquivo) as arquivo_zip:
            nomes = set(arquivo_zip.namelist())
            ids = sorted((achado[1] for achado in map(_BANCO_DE_PERFIL.match, nomes) if achado),
                         key=lambda i: int(i[1:]))
            if "xadrez.db" not in nomes and not ids:
                raise ErroBackup("Esse arquivo não é um backup do app (falta o xadrez.db).")
            info = {}
            if "backup.json" in nomes:
                try:
                    info = json.loads(arquivo_zip.read("backup.json").decode("utf-8"))
                except ValueError:
                    info = {}
            if not isinstance(info, dict):
                info = {}
            info["tem_config"] = "config.json" in nomes
            if "xadrez.db" in nomes:
                info["formato"] = 1
                info["perfis"] = []
                return info
            info["formato"] = 2
            nomes_perfis: dict = {}
            if info["tem_config"]:
                try:
                    de_fora = json.loads(arquivo_zip.read("config.json").decode("utf-8"))
                    lista = ((de_fora.get("perfis") or {}).get("lista") or []) if isinstance(de_fora, dict) else []
                    nomes_perfis = {p.get("id"): p.get("nome") for p in lista if isinstance(p, dict)}
                except (ValueError, AttributeError):
                    nomes_perfis = {}
            info["perfis"] = [{"id": i, "nome": nomes_perfis[i] if isinstance(nomes_perfis.get(i), str) else i,
                               "tem_config": f"perfis/{i}/config.json" in nomes} for i in ids]
            return info
    except (zipfile.BadZipFile, OSError) as erro:
        raise ErroBackup("Não foi possível abrir esse backup (o arquivo pode estar estragado).") from erro


def _conferir_banco(banco: Path) -> int:
    try:
        conexao = sqlite3.connect(banco)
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
    return versao


def _conferir_json(conteudo: bytes | None, onde: str = "config.json") -> dict | None:
    if conteudo is None:
        return None
    try:
        valor = json.loads(conteudo.decode("utf-8"))
        if not isinstance(valor, dict):
            raise ValueError
        return valor
    except ValueError as erro:
        raise ErroBackup(f"O {onde} desse backup está estragado.") from erro


def _gravar_banco(banco_novo: Path, destino: Path, antes: str | None) -> None:
    """Grava pela API de backup do SQLite sobre o arquivo atual: respeita um -wal que estiver ao lado
    (trocar só o arquivo .db deixaria um WAL velho capaz de estragar o banco restaurado)."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    try:
        fonte = sqlite3.connect(banco_novo)
        try:
            conexao = sqlite3.connect(destino)
            try:
                fonte.backup(conexao)
                conexao.execute("PRAGMA wal_checkpoint(TRUNCATE)")
            finally:
                conexao.close()
        finally:
            fonte.close()
    except sqlite3.Error as erro:
        log.exception("Falha ao restaurar o banco")
        raise ErroBackup(f"Não foi possível gravar o banco. O estado anterior está em {antes}.") from erro


def _trocar_arquivo(destino: Path, conteudo: bytes) -> None:
    destino.parent.mkdir(parents=True, exist_ok=True)
    temporario = destino.with_name(destino.name + ".tmp")
    temporario.write_bytes(conteudo)
    os.replace(temporario, destino)


def _de_fora_restaurado(dados: Path, de_fora_nova: dict) -> dict:
    """O config.json de fora do backup, com a lista dos perfis juntada à de agora (nenhum perfil some)."""
    atuais = perfis.listar(dados)
    ultimo_atual = perfis.ultimo(dados)
    lista = [{"id": p["id"], "nome": p.get("nome") or p["id"], "criado_em": p.get("criado_em")}
             for p in ((de_fora_nova.get("perfis") or {}).get("lista") or [])
             if isinstance(p, dict) and perfis.id_valido(p.get("id"))]
    ids_backup = {p["id"] for p in lista}
    lista += [p for p in atuais if p["id"] not in ids_backup]
    nova = {chave: valor for chave, valor in de_fora_nova.items() if chave not in DO_PERFIL}
    secao = dict(nova.get("perfis") or {})
    secao["lista"] = lista
    secao["ultimo"] = ultimo_atual if ultimo_atual in {p["id"] for p in lista} else lista[0]["id"]
    maiores = [int(p["id"][1:]) for p in lista]
    try:
        maiores.append(int(secao.get("maior_id") or 0))
    except (TypeError, ValueError):
        pass
    secao["maior_id"] = max(maiores)
    nova["perfis"] = secao
    return nova


def restaurar(dados: Path, arquivo: Path, agora: Callable[[], datetime] = datetime.now,
              perfil: str | None = None) -> dict:
    """Restaura um backup em `dados`. **Só com o app fechado** (quem chama segura a trava do app).

    Confere o backup inteiro antes de mexer em qualquer coisa; guarda o estado atual num backup
    `antes-de-restaurar`; grava os bancos pela API de backup do SQLite (respeita o WAL que estiver lá)
    e troca os config.json.

    Com perfis (8.3): `perfil=None` restaura todos os perfis do backup e o config.json de fora (com as chaves);
    os perfis criados depois do backup continuam como estão. `perfil="p2"` restaura só esse (as chaves e a
    lista ficam como estão; um perfil apagado volta para a lista). Um backup de antes da 8.3 vai para o perfil
    `perfil` (padrão: o aberto por último), sem mexer nas chaves de agora.
    Devolve {"restaurado": nome, "antes": backup do estado anterior ou None, "perfis": [ids restaurados]}."""
    dados = Path(dados)
    arquivo = Path(arquivo)
    info = ler_backup(arquivo)
    pasta = pasta_backups(dados)
    pasta.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".restaurar-", dir=pasta) as temporaria:
        temporaria = Path(temporaria)
        # 1. Conferir tudo antes de mexer em qualquer coisa
        bancos_novos: dict[str, Path] = {}
        configs_novas: dict[str, bytes | None] = {}
        de_fora_nova = None
        with zipfile.ZipFile(arquivo) as arquivo_zip:
            nomes = set(arquivo_zip.namelist())
            if info["formato"] == 1:
                if perfil is not None and not perfis.usa_perfis(dados):
                    raise ErroBackup("Esta instalação ainda não tem perfis.")
                arquivo_zip.extract("xadrez.db", temporaria)
                bancos_novos[""] = temporaria / "xadrez.db"
                configs_novas[""] = arquivo_zip.read("config.json") if info["tem_config"] else None
                _conferir_json(configs_novas[""])
            else:
                ids = [p["id"] for p in info["perfis"]]
                if perfil is not None and perfil not in ids:
                    raise ErroBackup("Esse perfil não está no backup.")
                for perfil_id in ([perfil] if perfil else ids):
                    nome_zip = f"perfis/{perfil_id}/xadrez.db"
                    arquivo_zip.extract(nome_zip, temporaria)
                    bancos_novos[perfil_id] = temporaria / nome_zip
                    nome_config = f"perfis/{perfil_id}/config.json"
                    configs_novas[perfil_id] = arquivo_zip.read(nome_config) if nome_config in nomes else None
                    _conferir_json(configs_novas[perfil_id], nome_config)
                if info["tem_config"]:
                    de_fora_nova = _conferir_json(arquivo_zip.read("config.json"))
        versao = max(_conferir_banco(banco) for banco in bancos_novos.values())

        # 2. Uma instalação de antes da 8.3 recebendo um backup com perfis: primeiro ela passa a ter perfis
        if info["formato"] == 2 and not perfis.usa_perfis(dados):
            perfis.preparar(dados, agora)
        com_perfis = perfis.usa_perfis(dados)
        if info["formato"] == 1 and com_perfis:
            alvo = perfil or perfis.ultimo(dados)
            perfis.obter(dados, alvo)  # confere que existe
            bancos_novos = {alvo: bancos_novos[""]}
            configs_novas = {alvo: configs_novas[""]}

        antes = fazer_backup(dados, "antes-de-restaurar", agora)["nome"] if perfis.tem_dados(dados) else None

        # 3. Gravar
        restaurados: list[str] = []
        if not com_perfis:
            _gravar_banco(bancos_novos[""], dados / "xadrez.db", antes)
            if configs_novas[""] is not None:
                _trocar_arquivo(dados / "config.json", configs_novas[""])
        else:
            nomes_backup = {p["id"]: p["nome"] for p in info["perfis"]}
            for perfil_id, banco_novo in bancos_novos.items():
                pasta_perfil = perfis.pasta_do_perfil(dados, perfil_id)
                _gravar_banco(banco_novo, pasta_perfil / "xadrez.db", antes)
                if configs_novas.get(perfil_id) is not None:
                    # Só as preferências do perfil (um backup de antes da 8.3 tem as chaves junto: ficam as de agora)
                    config = json.loads(configs_novas[perfil_id].decode("utf-8"))
                    do_perfil = {chave: valor for chave, valor in config.items() if chave in DO_PERFIL}
                    _trocar_arquivo(pasta_perfil / "config.json",
                                    json.dumps(do_perfil, ensure_ascii=False, indent=2).encode("utf-8"))
            if info["formato"] == 2 and perfil is None and de_fora_nova is not None:
                nova = _de_fora_restaurado(dados, de_fora_nova)

                def trocar(config: dict) -> None:
                    config.clear()
                    config.update(nova)

                atualizar_config(dados / "config.json", trocar)
            for perfil_id in bancos_novos:
                perfis.acrescentar(dados, perfil_id, nomes_backup.get(perfil_id) or perfil_id)
            restaurados = sorted(bancos_novos, key=lambda i: int(i[1:]))

    log.info("Backup restaurado: %s (perfis: %s; o estado anterior ficou em %s)", arquivo.name,
             ", ".join(restaurados) or "-", antes)
    return {"restaurado": arquivo.name, "antes": antes, "versao_banco": versao, "perfis": restaurados}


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

    def agora_manual(self, tipo: str = "manual") -> dict:
        with self._trava:
            return fazer_backup(self.dados, tipo, self.agora)

    def encerrar(self) -> None:
        self._parar.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
