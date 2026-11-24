"""Relatório de problema (7.1): um .zip na área de trabalho para o amigo mandar quando algo der errado.

Leva o que ajuda a entender o problema e nada pessoal:
- `relatorio.txt` (para ler) e `relatorio.json` (o mesmo, para conferir): a versão do app e do banco, a
  versão do Windows e do Python, a tela (tamanho, escala, área útil, quantos monitores), se o Stockfish e
  o WebView2 respondem, se a pasta do app pode ser gravada, o espaço livre, as versões das bibliotecas,
  as contagens das tabelas do banco (só números) e um resumo das configurações em sim/não;
- os logs (`dados/logs/app.log*`), com a pasta do usuário do Windows trocada por `%USERPROFILE%` e
  qualquer chave de IA, nome de usuário do Lichess/Chess.com ou texto com cara de chave trocado por
  `[removido]`.

NÃO leva o `config.json`, as chaves, o `xadrez.db` nem o `puzzles.db`, nem os nomes de usuário dos sites
(um teste confere com um config falso). O arquivo vai para a área de trabalho pela pasta conhecida do
Windows (`SHGetKnownFolderPath`, que respeita a área de trabalho movida para o OneDrive, como o
`GetFolderPath` do criar_atalho.ps1); se ela não existir, fica em `dados/`.
"""

import ctypes
import json
import logging
import os
import platform
import re
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from . import VERSAO, perfis, puzzles, sobre, stockfish
from .banco import versao_esquema
from .caminhos import RAIZ, arquivos_de_dados
from .config import carregar_config, ler_cru
from .pacote import python_embutido

log = logging.getLogger(__name__)

REMOVIDO = "[removido]"
# O mesmo desenho de chave que o chat recusa (chat_professor._PARECE_CHAVE)
_PARECE_CHAVE = re.compile(r"(gsk_|sk-|nvapi-|xai-|Bearer\s)[A-Za-z0-9_\-]{6,}|(?=[A-Za-z0-9_\-]*\d)"
                           r"(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}", re.I)


# ---- Onde gravar -------------------------------------------------------------------------------------

def area_de_trabalho() -> Path | None:
    """A área de trabalho do usuário (respeita o OneDrive), ou None se não houver."""
    try:
        from ctypes import wintypes

        class GUID(ctypes.Structure):
            _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                        ("Data4", ctypes.c_ubyte * 8)]

        # FOLDERID_Desktop {B4BFCC3A-DB2C-424C-B029-7FE99A87C641}
        guid = GUID(0xB4BFCC3A, 0xDB2C, 0x424C, (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41))
        caminho = ctypes.c_wchar_p()
        shell32 = ctypes.windll.shell32
        if shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(caminho)) != 0:
            return None
        try:
            pasta = Path(caminho.value)
        finally:
            ctypes.windll.ole32.CoTaskMemFree(caminho)
        return pasta if pasta.is_dir() else None
    except (AttributeError, OSError):
        return None


# ---- O que o relatório conta -------------------------------------------------------------------------

def _windows() -> dict:
    info = {"sistema": platform.platform(), "versao": platform.version(), "edicao": None, "arquitetura": platform.machine()}
    try:
        info["edicao"] = platform.win32_edition()
    except AttributeError:
        pass
    return info


def _tela() -> dict:
    """Tamanho da tela principal, escala e área útil (sem a barra de tarefas)."""
    try:
        user32 = ctypes.windll.user32
        try:
            dpi = user32.GetDpiForSystem()
        except AttributeError:
            dpi = 96
        from .janela import area_util
        x, y, largura, altura = area_util()
        return {
            "largura_px": user32.GetSystemMetrics(0), "altura_px": user32.GetSystemMetrics(1),
            "escala": f"{round(dpi / 96 * 100)}%", "monitores": user32.GetSystemMetrics(80),
            "area_util_logica": f"{largura}×{altura}",
        }
    except (AttributeError, OSError):
        return {"erro": "não foi possível ler a tela"}


def _webview2() -> dict:
    try:
        from .janela import caminho_edge, webview2_instalado
        versao = webview2_instalado()
        return {"instalado": bool(versao), "edge_encontrado": caminho_edge() is not None}
    except (ImportError, OSError):
        return {"instalado": None, "erro": "não foi possível conferir"}


def _contagens(banco: Path) -> dict:
    """Só o número de linhas de cada tabela e a versão do esquema; o conteúdo não sai do computador."""
    if not banco.is_file():
        return {"existe": False}
    try:
        # Só lê (query_only); o mode=ro deixaria o -wal e o -shm no banco de um perfil fechado (8.3)
        conexao = perfis.abrir_para_ler(banco)
        try:
            tabelas = [linha[0] for linha in conexao.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
            return {"existe": True, "versao_esquema": versao_esquema(conexao),
                    "tamanho_kb": round(banco.stat().st_size / 1024),
                    "tabelas": {nome: conexao.execute(f'SELECT count(*) FROM "{nome}"').fetchone()[0] for nome in tabelas},
                    "integridade": conexao.execute("PRAGMA quick_check").fetchone()[0]}
        finally:
            conexao.close()
    except sqlite3.Error as erro:
        return {"existe": True, "erro": f"não foi possível ler ({type(erro).__name__})"}


def _puzzles(arquivo: Path) -> dict:
    if not arquivo.is_file():
        return {"baixado": False}
    valido = puzzles.banco_valido(arquivo)
    total = None
    if valido:
        try:
            conexao = sqlite3.connect(f"file:{arquivo.as_posix()}?mode=ro", uri=True)
            try:
                total = conexao.execute("SELECT count(*) FROM puzzles").fetchone()[0]
            finally:
                conexao.close()
        except sqlite3.Error:
            pass
    return {"baixado": True, "valido": valido, "puzzles": total, "tamanho_mb": round(arquivo.stat().st_size / 2**20)}


def _gravavel(pasta: Path) -> bool:
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=pasta, prefix=".teste-", delete=True):
            pass
        return True
    except OSError:
        return False


def _configuracoes(config: dict) -> dict:
    """Só sim/não e escolhas sem nada pessoal (nada de chaves, nomes de usuário ou modelos digitados)."""
    ia = config.get("ia") or {}
    provedores = {nome: {"chave_configurada": bool((dados or {}).get("chave"))}
                  for nome, dados in (ia.get("provedores") or {}).items() if isinstance(dados, dict)}
    importacao = config.get("importacao") or {}
    return {
        "fonte": (config.get("interface") or {}).get("fonte"),
        "analise": {k: v for k, v in (config.get("analise") or {}).items() if k in ("automatica", "profundidade",
                                                                                      "tempo_por_lance_s")},
        "ia": {"ligada": bool(ia.get("ligada")), "ordem": ia.get("ordem"), "tempo_limite_s": ia.get("tempo_limite_s"),
               "provedores": provedores},
        "importacao": {site: {"conta_configurada": bool((dados or {}).get("usuario")),
                              "ja_importou": bool((dados or {}).get("ultima_em"))}
                       for site, dados in importacao.items() if isinstance(dados, dict)},
        "janela": {"maximizada": bool((config.get("janela") or {}).get("maximizada"))},
    }


NOME_PADRAO = re.compile(r"^Jogador \d{1,2}$")


def _segredos(*configs: object) -> list[str]:
    """Os textos que nunca podem sair: todo valor de "chave" (as chaves de IA), de "usuario" (os nomes de
    usuário dos sites) e de "nome" (os nomes dos perfis, 8.3), onde quer que estejam nos config.json."""
    segredos: set[str] = set()

    def andar(no: object) -> None:
        if isinstance(no, dict):
            for nome, valor in no.items():
                if nome in ("chave", "usuario", "nome") and isinstance(valor, str) and valor.strip():
                    # O nome padrão do primeiro perfil ("Jogador 1") não é de ninguém: não precisa sair
                    if not (nome == "nome" and NOME_PADRAO.match(valor.strip())):
                        segredos.add(valor.strip())
                else:
                    andar(valor)
        elif isinstance(no, list):
            for valor in no:
                andar(valor)

    for config in configs:
        andar(config)
    return sorted(segredos, key=len, reverse=True)


def _configs_crus(dados: Path) -> list[dict]:
    """O config.json de fora e o de cada perfil, como estão (para achar os segredos)."""
    crus = [ler_cru(Path(dados) / "config.json")]
    for perfil_id, banco in perfis.bancos(dados):
        if perfil_id:
            crus.append(ler_cru(banco.parent / "config.json"))
    return crus


def _perfil_aberto(dados: Path) -> Path | None:
    """A pasta do perfil aberto (o último escolhido), ou None numa instalação sem perfis."""
    if not perfis.usa_perfis(dados):
        return None
    return perfis.pasta_do_perfil(dados, perfis.ultimo(dados))


def limpar(texto: str, segredos: list[str], pastas_pessoais: list[str]) -> str:
    """Tira do texto as chaves, os nomes de usuário, o que parece chave e a pasta do usuário do Windows."""
    for pasta in pastas_pessoais:
        if pasta:
            texto = re.sub(re.escape(pasta), "%USERPROFILE%", texto, flags=re.I)
    for segredo in segredos:
        # Nomes curtos (ex.: "joao") só como palavra inteira; sem diferença de maiúsculas
        texto = re.sub(rf"(?<![A-Za-z0-9_\-]){re.escape(segredo)}(?![A-Za-z0-9_\-])", REMOVIDO, texto, flags=re.I)
    return _PARECE_CHAVE.sub(REMOVIDO, texto)


def coletar(dados: Path, exe_stockfish: Path, versao_banco: int | None, agora: datetime) -> dict:
    arquivos = arquivos_de_dados(dados, perfil=_perfil_aberto(dados))
    config = carregar_config(arquivos["config"])
    livre = None
    try:
        livre = round(shutil.disk_usage(dados if dados.exists() else RAIZ).free / 2**30, 1)
    except OSError:
        pass
    nome_motor = stockfish.identificar(exe_stockfish, tempo_limite=10)
    return {
        "app": {"versao": VERSAO, "versao_banco_do_app": versao_banco, "gerado_em": agora.isoformat(timespec="seconds"),
                "pasta_gravavel": _gravavel(dados), "espaco_livre_gb": livre,
                "python": sys.version.split()[0], "venv": sys.prefix != sys.base_prefix,
                "python_embutido": python_embutido()},
        "windows": _windows(),
        "tela": _tela(),
        "stockfish": {"encontrado": exe_stockfish.is_file(), "responde": nome_motor is not None, "nome": nome_motor},
        "webview2": _webview2(),
        "banco": _contagens(arquivos["banco"]),
        # Perfis (8.3): só os ids ("p1", "p2"), nunca os nomes, e as contagens de cada banco
        "perfis": _resumo_perfis(dados),
        "puzzles": _puzzles(arquivos["puzzles"]),
        "configuracoes": _configuracoes(config),
        "bibliotecas": {item["nome"]: item["versao"] for item in sobre.bibliotecas_python()},
        "logs": sorted(p.name for p in arquivos["logs"].glob("app.log*")) if arquivos["logs"].is_dir() else [],
    }


def _resumo_perfis(dados: Path) -> dict:
    if not perfis.usa_perfis(dados):
        return {"usa_perfis": False}
    aberto = perfis.ultimo(dados)
    resumo = {"usa_perfis": True, "quantos": len(perfis.listar(dados)), "aberto": aberto, "bancos": {}}
    for perfil_id, banco in perfis.bancos(dados):
        contagem = _contagens(banco)
        resumo["bancos"][perfil_id] = {k: contagem.get(k) for k in ("existe", "versao_esquema", "tamanho_kb",
                                                                      "integridade", "erro") if k in contagem}
        if contagem.get("tabelas"):
            resumo["bancos"][perfil_id]["partidas"] = contagem["tabelas"].get("partidas")
    return resumo


def _texto(info: dict) -> str:
    """O relatório para ler: as mesmas informações do JSON, em português."""
    s = lambda v: "sim" if v is True else "não" if v is False else ("?" if v is None else str(v))  # noqa: E731
    app, w, tela, sf, wv, bd, pz = (info[k] for k in ("app", "windows", "tela", "stockfish", "webview2", "banco", "puzzles"))
    linhas = [
        "Relatório de problema do app Xadrez",
        f"Gerado em {app['gerado_em']}",
        "",
        "Não tem: config.json, chaves de IA, o banco com as partidas, nomes de usuário do Lichess/Chess.com, nomes dos perfis.",
        "",
        f"App: versão {app['versao']} · banco na versão {s(bd.get('versao_esquema'))} (o app espera a {s(app['versao_banco_do_app'])})",
        f"Python {app['python']} ({'embutido do pacote' if app.get('python_embutido') else 'venv' if app.get('venv') else 'instalado'}) · pasta de dados gravável: {s(app['pasta_gravavel'])} · espaço livre: {s(app['espaco_livre_gb'])} GB",
        f"Windows: {w['sistema']} ({s(w.get('edicao'))}, {w['arquitetura']})",
        f"Tela: {s(tela.get('largura_px'))}×{s(tela.get('altura_px'))} px, escala {s(tela.get('escala'))}, "
        f"área útil {s(tela.get('area_util_logica'))}, monitores: {s(tela.get('monitores'))}",
        f"Stockfish: encontrado {s(sf['encontrado'])}, responde {s(sf['responde'])} ({s(sf['nome'])})",
        f"WebView2: instalado {s(wv.get('instalado'))}; Edge encontrado: {s(wv.get('edge_encontrado'))}",
        f"Puzzles: baixados {s(pz['baixado'])}" + (f", válidos {s(pz.get('valido'))}, {s(pz.get('puzzles'))} puzzles" if pz["baixado"] else ""),
        "",
    ]
    pf = info.get("perfis") or {}
    if pf.get("usa_perfis"):
        linhas.append(f"Perfis: {pf['quantos']} (aberto: {pf['aberto']}; os nomes não entram no relatório)")
        for perfil_id, banco in pf["bancos"].items():
            linhas.append(f"  {perfil_id}: banco existe {s(banco.get('existe'))}, versão {s(banco.get('versao_esquema'))}, "
                          f"{s(banco.get('tamanho_kb'))} KB, {s(banco.get('partidas'))} partidas, "
                          f"integridade {s(banco.get('integridade'))}")
    linhas += ["", "Banco do perfil aberto (só as contagens):" if pf.get("usa_perfis") else "Banco (só as contagens):"]
    if bd.get("tabelas"):
        linhas += [f"  {nome}: {total}" for nome, total in bd["tabelas"].items()]
        linhas.append(f"  integridade: {bd.get('integridade')}")
    else:
        linhas.append(f"  {bd.get('erro') or 'banco ainda não existe'}")
    c = info["configuracoes"]
    linhas += ["", "Configurações (resumo):",
               f"  letras: {s(c['fonte'])} · análise: {json.dumps(c['analise'], ensure_ascii=False)}",
               f"  IA ligada: {s(c['ia']['ligada'])} · chaves: " + ", ".join(
                   f"{n} {s(p['chave_configurada'])}" for n, p in c["ia"]["provedores"].items()),
               "  importação: " + ", ".join(f"{site} {s(d['conta_configurada'])}" for site, d in c["importacao"].items()),
               "", "Bibliotecas: " + ", ".join(f"{n} {v}" for n, v in info["bibliotecas"].items()),
               "", "Logs incluídos: " + (", ".join(info["logs"]) or "nenhum")]
    return "\n".join(linhas) + "\n"


def gerar(dados: Path, exe_stockfish: Path, versao_banco: int | None, destino: Path | None = None,
          agora: Callable[[], datetime] = datetime.now) -> Path:
    """Monta o .zip e devolve o caminho. `destino`: a pasta (padrão: a área de trabalho)."""
    momento = agora()
    pasta = destino or area_de_trabalho() or dados
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / f"Xadrez-relatorio-{momento:%Y-%m-%d-%H%M%S}.zip"
    segredos = _segredos(*_configs_crus(dados))
    pessoais = sorted({str(Path.home()), os.environ.get("USERPROFILE", "")} - {""}, key=len, reverse=True)
    info = coletar(dados, exe_stockfish, versao_banco, momento)
    temporario = arquivo.with_suffix(".zip.tmp")
    with zipfile.ZipFile(temporario, "w", zipfile.ZIP_DEFLATED) as z:
        # Com BOM: o Bloco de Notas antigo mostra os acentos certos
        z.writestr("relatorio.txt", limpar(_texto(info), segredos, pessoais).encode("utf-8-sig"))
        z.writestr("relatorio.json", limpar(json.dumps(info, ensure_ascii=False, indent=2), segredos, pessoais))
        pasta_logs = arquivos_de_dados(dados)["logs"]
        for log_arquivo in sorted(pasta_logs.glob("app.log*")) if pasta_logs.is_dir() else []:
            try:
                texto = log_arquivo.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            z.writestr(f"logs/{log_arquivo.name}", limpar(texto, segredos, pessoais))
    os.replace(temporario, arquivo)
    log.info("Relatório de problema gerado (%d KB)", round(arquivo.stat().st_size / 1024))
    return arquivo
