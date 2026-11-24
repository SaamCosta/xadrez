"""Perfis: vários jogadores na mesma instalação (subfase 8.3).

Cada perfil é uma pasta `dados/perfis/<id>/` com o seu `xadrez.db` (partidas, progresso, posições, fichas,
sessões dos treinos) e o seu `config.json` (letras, Nova partida, análise, contas dos sites, boas-vindas,
novidades). Ficam na instalação, para todos: o `dados/config.json` de fora (as chaves e o modelo da IA, a
janela e a lista dos perfis), o `puzzles.db`, os backups, os logs, a trava e as pastas do navegador.

A lista fica em `dados/config.json` → `perfis`: `{"lista": [{"id", "nome", "criado_em"}], "ultimo": id}`.
O id ("p1", "p2"…) nunca vem do nome: o nome do perfil fica só neste computador (nunca vai para a IA, para
o log nem para o relatório de problema). Um id apagado não volta.

`preparar(dados)` roda antes de abrir o servidor (e no restaurar_backup.bat): numa instalação de antes da
8.3, leva o banco e as preferências do usuário para o primeiro perfil ("Jogador 1"), sem perder nada — um
backup `antes-de-atualizar` antes, as contagens de todas as tabelas conferidas antes e depois, e o
config.json conferido (o que o app lê é o mesmo de antes). Se algo não bater, tudo volta como estava.
"""

from __future__ import annotations

import copy
import logging
import os
import re
import shutil
import sqlite3
import unicodedata
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from .config import (COMPARTILHADAS, DO_PERFIL, PADRAO, TRAVA, _gravar_json, _mesclar, atualizar_config,
                     carregar_config, ler_cru)

log = logging.getLogger(__name__)

PASTA = "perfis"
NOME_PRIMEIRO = "Jogador 1"
TAMANHO_NOME = 30
MAXIMO_PERFIS = 20
_ID = re.compile(r"^p([1-9]\d{0,4})$")
SUFIXOS_BANCO = ("", "-wal", "-shm")


class ErroPerfil(Exception):
    """Erro com uma mensagem que pode ir para a tela."""

    def __init__(self, mensagem: str, status: int = 400):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.status = status


def pasta_perfis(dados: Path) -> Path:
    return Path(dados) / PASTA


def id_valido(perfil_id: object) -> bool:
    return isinstance(perfil_id, str) and bool(_ID.match(perfil_id))


def pasta_do_perfil(dados: Path, perfil_id: str) -> Path:
    if not id_valido(perfil_id):
        raise ErroPerfil("Perfil desconhecido.", 404)
    return pasta_perfis(dados) / perfil_id


def _secao(dados: Path) -> dict:
    secao = ler_cru(Path(dados) / "config.json").get("perfis")
    return secao if isinstance(secao, dict) else {}


def _lista_valida(secao: dict) -> list[dict]:
    lista = []
    vistos = set()
    for item in secao.get("lista") or []:
        if isinstance(item, dict) and id_valido(item.get("id")) and item["id"] not in vistos:
            nome = item.get("nome") if isinstance(item.get("nome"), str) and item["nome"].strip() else item["id"]
            lista.append({"id": item["id"], "nome": nome, "criado_em": item.get("criado_em")})
            vistos.add(item["id"])
    return lista


def usa_perfis(dados: Path) -> bool:
    """A instalação já está com perfis (a lista existe no config.json de fora)?"""
    return bool(_lista_valida(_secao(dados)))


def listar(dados: Path) -> list[dict]:
    return _lista_valida(_secao(dados))


def ultimo(dados: Path) -> str | None:
    """O perfil aberto por último (o que o app abre); o primeiro da lista se o gravado não existir mais."""
    secao = _secao(dados)
    lista = _lista_valida(secao)
    if not lista:
        return None
    ids = [p["id"] for p in lista]
    return secao.get("ultimo") if secao.get("ultimo") in ids else ids[0]


def obter(dados: Path, perfil_id: str) -> dict:
    for perfil in listar(dados):
        if perfil["id"] == perfil_id:
            return perfil
    raise ErroPerfil("Esse perfil não existe mais.", 404)


def bancos(dados: Path) -> list[tuple[str, Path]]:
    """(id, caminho do xadrez.db) de cada perfil da lista; numa instalação sem perfis, ("", dados/xadrez.db)."""
    dados = Path(dados)
    if not usa_perfis(dados):
        return [("", dados / "xadrez.db")]
    return [(p["id"], pasta_perfis(dados) / p["id"] / "xadrez.db") for p in listar(dados)]


def tem_dados(dados: Path) -> bool:
    """Há algum banco para guardar num backup?"""
    return any(banco.is_file() for _, banco in bancos(dados))


# ---- Nomes ----------------------------------------------------------------------------------

def _chave_do_nome(nome: str) -> str:
    sem_acento = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"\s+", " ", sem_acento).strip().casefold()


def limpar_nome(nome: object, lista: list[dict], ignorar: str | None = None) -> str:
    """O nome conferido: de 1 a 30 letras, sem caracteres de controle e sem repetir outro perfil."""
    if not isinstance(nome, str):
        raise ErroPerfil("Escreva o nome do perfil.")
    nome = "".join(c for c in re.sub(r"\s+", " ", nome) if unicodedata.category(c)[0] != "C").strip()
    if not nome:
        raise ErroPerfil("Escreva o nome do perfil.")
    if len(nome) > TAMANHO_NOME:
        raise ErroPerfil(f"O nome pode ter até {TAMANHO_NOME} letras.")
    chave = _chave_do_nome(nome)
    if any(p["id"] != ignorar and _chave_do_nome(p["nome"]) == chave for p in lista):
        raise ErroPerfil("Já existe um perfil com esse nome.")
    return nome


def _proximo_id(dados: Path, lista: list[dict]) -> str:
    """Um id que nunca foi usado: nem na lista nem como pasta (a de um perfil apagado)."""
    usados = {int(_ID.match(p["id"])[1]) for p in lista}
    pasta = pasta_perfis(dados)
    if pasta.is_dir():
        usados |= {int(_ID.match(item.name)[1]) for item in pasta.iterdir() if _ID.match(item.name)}
    try:
        usados.add(int(_secao(dados).get("maior_id") or 0))
    except (TypeError, ValueError):
        pass
    maior = max(usados, default=0)
    return f"p{maior + 1}"


# ---- Mudanças na lista ------------------------------------------------------------------------

def _mudar_secao(dados: Path, mudar: Callable[[dict], object]) -> object:
    resultado = {}

    def aplicar(config: dict) -> None:
        secao = config.get("perfis") if isinstance(config.get("perfis"), dict) else {}
        secao = copy.deepcopy(secao)
        secao["lista"] = _lista_valida(secao)
        resultado["valor"] = mudar(secao)
        config["perfis"] = secao

    atualizar_config(Path(dados) / "config.json", aplicar)
    return resultado["valor"]


def criar(dados: Path, nome: object, agora: Callable[[], datetime] = datetime.now) -> dict:
    dados = Path(dados)

    def mudar(secao: dict) -> dict:
        lista = secao["lista"]
        if len(lista) >= MAXIMO_PERFIS:
            raise ErroPerfil(f"O app aceita até {MAXIMO_PERFIS} perfis.")
        limpo = limpar_nome(nome, lista)
        perfil_id = _proximo_id(dados, lista)
        pasta_do_perfil(dados, perfil_id).mkdir(parents=True, exist_ok=True)
        perfil = {"id": perfil_id, "nome": limpo, "criado_em": agora().isoformat(timespec="seconds")}
        lista.append(perfil)
        secao["maior_id"] = int(perfil_id[1:])
        return perfil

    perfil = _mudar_secao(dados, mudar)
    log.info("Perfil criado: %s", perfil["id"])
    return perfil


def renomear(dados: Path, perfil_id: str, nome: object) -> dict:
    def mudar(secao: dict) -> dict:
        for perfil in secao["lista"]:
            if perfil["id"] == perfil_id:
                perfil["nome"] = limpar_nome(nome, secao["lista"], ignorar=perfil_id)
                return perfil
        raise ErroPerfil("Esse perfil não existe mais.", 404)

    return _mudar_secao(dados, mudar)


def marcar_ultimo(dados: Path, perfil_id: str) -> None:
    def mudar(secao: dict) -> None:
        if perfil_id not in {p["id"] for p in secao["lista"]}:
            raise ErroPerfil("Esse perfil não existe mais.", 404)
        secao["ultimo"] = perfil_id

    _mudar_secao(dados, mudar)


def apagar(dados: Path, perfil_id: str, ativo: str | None) -> dict:
    """Tira o perfil da lista e apaga a pasta dele. Quem chama faz o backup antes (o app faz)."""
    dados = Path(dados)

    def mudar(secao: dict) -> dict:
        lista = secao["lista"]
        perfil = next((p for p in lista if p["id"] == perfil_id), None)
        if perfil is None:
            raise ErroPerfil("Esse perfil não existe mais.", 404)
        if perfil_id == ativo:
            raise ErroPerfil("Esse é o perfil aberto agora: entre em outro perfil antes de apagá-lo.", 409)
        if len(lista) <= 1:
            raise ErroPerfil("O app precisa de pelo menos um perfil.", 409)
        secao["lista"] = [p for p in lista if p["id"] != perfil_id]
        if secao.get("ultimo") == perfil_id:
            secao["ultimo"] = secao["lista"][0]["id"]
        return perfil

    perfil = _mudar_secao(dados, mudar)
    pasta = pasta_do_perfil(dados, perfil_id)
    try:
        shutil.rmtree(pasta)
    except FileNotFoundError:
        pass
    except OSError:
        log.exception("A pasta do perfil apagado %s não pôde ser removida", perfil_id)
    log.info("Perfil apagado: %s", perfil_id)
    return perfil


def acrescentar(dados: Path, perfil_id: str, nome: str, criado_em: str | None = None) -> None:
    """Põe na lista um perfil que tem pasta mas não está nela (o restaurar de um perfil apagado)."""
    def mudar(secao: dict) -> None:
        if perfil_id in {p["id"] for p in secao["lista"]}:
            return
        try:
            limpo = limpar_nome(nome, secao["lista"])
        except ErroPerfil:
            limpo = f"{str(nome)[:TAMANHO_NOME - 6].strip() or 'Perfil'} ({perfil_id})"
        secao["lista"].append({"id": perfil_id, "nome": limpo, "criado_em": criado_em})
        secao["maior_id"] = max(int(secao.get("maior_id") or 0), int(perfil_id[1:]))

    _mudar_secao(dados, mudar)


# ---- Migração do usuário de antes da 8.3 -------------------------------------------------------

def abrir_para_ler(banco: Path) -> sqlite3.Connection:
    """Uma conexão que só lê (`query_only`). Não é o `mode=ro` do SQLite de propósito: num banco em WAL, a
    conexão `mode=ro` cria o -wal e o -shm e não os apaga ao fechar (medido no ensaio da 8.3: o relatório
    deixava esses arquivos no banco de um perfil fechado). Quem chama confere antes que o arquivo existe."""
    conexao = sqlite3.connect(banco)
    conexao.execute("PRAGMA query_only = ON")
    return conexao


def contagens(banco: Path) -> dict[str, int]:
    """O número de linhas de cada tabela (e a versão do esquema), para conferir antes e depois."""
    if not Path(banco).is_file():
        raise FileNotFoundError(banco)
    conexao = abrir_para_ler(banco)
    try:
        tabelas = [linha[0] for linha in conexao.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        resultado = {nome: conexao.execute(f'SELECT count(*) FROM "{nome}"').fetchone()[0] for nome in tabelas}
        resultado["(versao)"] = conexao.execute("PRAGMA user_version").fetchone()[0]
        return resultado
    finally:
        conexao.close()


def _fechar_wal(banco: Path) -> None:
    """Passa o que estiver no -wal para o banco, para ele ir inteiro num arquivo só."""
    conexao = sqlite3.connect(banco)
    try:
        conexao.execute("PRAGMA wal_checkpoint(TRUNCATE)")
    finally:
        conexao.close()


def _mover_banco(origem: Path, destino: Path) -> None:
    for sufixo in SUFIXOS_BANCO:
        arquivo = origem.with_name(origem.name + sufixo)
        if arquivo.exists():
            os.replace(arquivo, destino.with_name(destino.name + sufixo))


def _divididos(cru: dict) -> tuple[dict, dict]:
    """O config.json antigo (tudo junto) dividido em (o do perfil, o de fora)."""
    do_perfil = {chave: copy.deepcopy(valor) for chave, valor in cru.items() if chave in DO_PERFIL}
    de_fora = {chave: copy.deepcopy(valor) for chave, valor in cru.items() if chave not in DO_PERFIL}
    return do_perfil, de_fora


def _o_que_o_app_le(do_perfil: dict, de_fora: dict) -> dict:
    config = _mesclar(PADRAO, do_perfil)
    for chave in COMPARTILHADAS:
        config[chave] = _mesclar(PADRAO[chave], de_fora.get(chave) or {})
    return _conhecidas(config)


def _conhecidas(config: dict) -> dict:
    """Só as seções que o app lê (as do padrão)."""
    return {chave: config.get(chave) for chave in PADRAO}


def preparar(dados: Path, agora: Callable[[], datetime] = datetime.now) -> dict:
    """Deixa a instalação com perfis: nada a fazer se já tem; senão leva o usuário atual para o primeiro
    perfil (ou cria o primeiro, numa instalação nova). Devolve {"migrado": bool, "perfil": id, ...}.

    Só com o app fechado (o iniciar.pyw chama antes de abrir o servidor, com a trava do app)."""
    dados = Path(dados)
    if usa_perfis(dados):
        for perfil in listar(dados):
            pasta_do_perfil(dados, perfil["id"]).mkdir(parents=True, exist_ok=True)
        if (dados / "xadrez.db").is_file():
            log.warning("Há um xadrez.db fora dos perfis (dados/xadrez.db); ele não é usado")
        return {"migrado": False, "perfil": ultimo(dados)}
    with TRAVA:
        return _migrar(dados, agora)


def _migrar(dados: Path, agora: Callable[[], datetime]) -> dict:
    from . import backup  # aqui: o backup também pergunta aos perfis onde estão os bancos

    perfil_id = "p1"
    pasta = pasta_do_perfil(dados, perfil_id)
    antigo = dados / "xadrez.db"
    novo = pasta / "xadrez.db"
    arquivo_config = dados / "config.json"
    cru = ler_cru(arquivo_config)
    config_original = arquivo_config.read_bytes() if arquivo_config.is_file() else None
    tinha_banco = antigo.is_file()
    if tinha_banco and novo.exists():
        raise ErroPerfil("Há um banco em dados\\xadrez.db e outro em dados\\perfis\\p1: nada foi mudado. "
                         "Mande um relatório de problema.", 500)

    feito_backup = None
    antes = None
    if tinha_banco:
        # Primeiro uma cópia de tudo como está (o restaurar_backup.bat volta a ela)
        feito_backup = backup.fazer_backup(dados, "antes-de-atualizar", agora)["nome"]
        _fechar_wal(antigo)
        antes = contagens(antigo)

    do_perfil, de_fora = _divididos(cru)
    if _o_que_o_app_le(do_perfil, de_fora) != _conhecidas(_mesclar(PADRAO, cru)):
        raise ErroPerfil("As preferências não puderam ser divididas entre os perfis: nada foi mudado.", 500)
    momento = agora().isoformat(timespec="seconds")
    de_fora["perfis"] = {"lista": [{"id": perfil_id, "nome": NOME_PRIMEIRO, "criado_em": momento}],
                         "ultimo": perfil_id, "maior_id": 1}

    pasta.mkdir(parents=True, exist_ok=True)
    config_perfil = pasta / "config.json"
    config_antigo = config_perfil.read_bytes() if config_perfil.exists() else None
    try:
        # A ordem importa: as preferências do perfil, depois o banco e, por último, a lista no config de fora
        # (é ela que diz "a instalação já tem perfis"; se o app cair no meio, a próxima abertura refaz)
        _gravar_json(config_perfil, do_perfil)
        if tinha_banco:
            _mover_banco(antigo, novo)
            depois = contagens(novo)
            if depois != antes:
                raise ErroPerfil("As contagens do banco não bateram depois de mudar de pasta: nada foi mudado.", 500)
        _gravar_json(arquivo_config, de_fora)
        if _conhecidas(carregar_config(config_perfil)) != _conhecidas(_mesclar(PADRAO, cru)):
            raise ErroPerfil("As preferências não bateram depois de dividir: nada foi mudado.", 500)
    except Exception:
        log.exception("A mudança para os perfis falhou; voltando como estava")
        if tinha_banco and novo.exists() and not antigo.exists():
            _mover_banco(novo, antigo)
        if config_original is not None:
            arquivo_config.write_bytes(config_original)
        else:
            arquivo_config.unlink(missing_ok=True)
        if config_antigo is None:
            config_perfil.unlink(missing_ok=True)
        raise

    if tinha_banco:
        tabelas = len([t for t in antes if not t.startswith("(")])
        log.info("Perfis (8.3): os dados foram para o perfil %s (%d tabelas, %d linhas, contagens iguais; "
                 "backup %s)", perfil_id, tabelas, sum(v for k, v in antes.items() if not k.startswith("(")),
                 feito_backup)
    else:
        log.info("Perfis (8.3): primeiro perfil criado (%s)", perfil_id)
    return {"migrado": tinha_banco, "perfil": perfil_id, "backup": feito_backup,
            "contagens": antes}
