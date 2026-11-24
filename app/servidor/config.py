"""Configurações do usuário em dados/config.json."""

import copy
import json
import logging
import os
import threading
from collections.abc import Callable
from pathlib import Path

from .ia import PADRAO_IA

log = logging.getLogger(__name__)

# Tamanho do texto de todas as telas (subfase 6.1): nome → tamanho da fonte base, em px.
# Fica aqui, e não no navegador; a tela de Configurações muda e a interface aplica ao abrir.
TAMANHOS_FONTE: dict[str, int] = {"pequena": 14, "normal": 16, "grande": 18, "muito_grande": 20}

PADRAO: dict = {
    "janela": {"largura": None, "altura": None, "x": None, "y": None, "maximizada": False},
    # Última escolha da tela "Nova partida", para já vir marcada na próxima vez
    "interface": {"fonte": "normal"},
    "nova_partida": {"nivel": 1, "cor": "brancas", "modo": "treino", "relogio": None},
    # Análise das partidas (subfase 2.1): analisar sozinho quando a partida termina; profundidade
    # fixa do Stockfish ou, se tempo_por_lance_s tiver um número, tempo fixo por posição
    "analise": {"automatica": True, "profundidade": 16, "tempo_por_lance_s": None},
    # IA opcional (subfase 5.1): ligada, ordem de prioridade, tempo limite e, por provedor, a chave
    # (só aqui, nunca no log nem na tela) e o modelo. Ver ia.py.
    "ia": PADRAO_IA,
    # Importar partidas (subfase 5.3): por site, o nome de usuário, até onde já se importou ("desde": createdAt
    # em ms no Lichess, end_time em s no Chess.com) e a data da última importação. Ver importacao_partidas.py.
    "importacao": {
        "lichess": {"usuario": "", "desde": None, "ultima_em": None},
        "chesscom": {"usuario": "", "desde": None, "ultima_em": None},
    },
    # Boas-vindas da primeira abertura (subfase 7.3): as respostas, o ponto de partida e o nível escolhidos
    # (ou "pulada"). Ver primeiro_uso.py.
    "boas_vindas": {"feita": False, "pulada": False, "em": None, "regras": None, "experiencia": None,
                    "ponto_de_partida": None, "nivel": None},
    # A última versão cujas novidades o jogador viu (a janela "Novidades da versão X", 7.3)
    "novidades": {"versao_vista": None},
}

# Perfis (8.3): estas seções ficam no dados/config.json de fora dos perfis e valem para todos; o resto é
# de cada perfil (dados/perfis/<id>/config.json). A lista dos perfis ("perfis") também fica só no de fora.
COMPARTILHADAS = ("janela", "ia")
SO_DE_FORA = ("perfis",)
DO_PERFIL = tuple(chave for chave in PADRAO if chave not in COMPARTILHADAS)

# Quem lê, muda e grava o config.json usa esta trava (duas telas salvando ao mesmo tempo)
TRAVA = threading.Lock()


def arquivo_de_fora(arquivo: Path) -> Path | None:
    """O config.json compartilhado, se `arquivo` for o de um perfil (dados/perfis/<id>/config.json)."""
    arquivo = Path(arquivo)
    if arquivo.name == "config.json" and arquivo.parent.parent.name == "perfis":
        return arquivo.parent.parent.parent / "config.json"
    return None


def ler_cru(arquivo: Path) -> dict:
    """O conteúdo do arquivo como está (sem o padrão); {} se faltar ou estiver ilegível."""
    try:
        dados = json.loads(Path(arquivo).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as erro:
        log.warning("config.json ilegível (%s); usando o padrão", erro)
        return {}
    if not isinstance(dados, dict):
        log.warning("config.json não contém um objeto; usando o padrão")
        return {}
    return dados


def _gravar_json(arquivo: Path, dados: dict) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_suffix(".json.tmp")
    temporario.write_text(json.dumps(dados, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporario, arquivo)


def _mesclar(base: dict, novo: dict) -> dict:
    """Mescla `novo` sobre `base`, recursivamente, sem perder chaves do padrão."""
    resultado = copy.deepcopy(base)
    for chave, valor in novo.items():
        if isinstance(valor, dict) and isinstance(resultado.get(chave), dict):
            resultado[chave] = _mesclar(resultado[chave], valor)
        else:
            resultado[chave] = valor
    return resultado


def carregar_config(arquivo: Path) -> dict:
    """O config com o padrão por baixo. O de um perfil vem junto com as seções compartilhadas (a IA e a
    janela, do config.json de fora), então quem lê não precisa saber dos perfis."""
    arquivo = Path(arquivo)
    config = _mesclar(PADRAO, ler_cru(arquivo))
    de_fora = arquivo_de_fora(arquivo)
    if de_fora is not None:
        compartilhado = ler_cru(de_fora)
        for chave in COMPARTILHADAS:
            config[chave] = _mesclar(PADRAO[chave], compartilhado.get(chave) or {})
        for chave in SO_DE_FORA:
            config.pop(chave, None)
    return config


def salvar_config(arquivo: Path, config: dict) -> None:
    """Grava de forma atômica: escreve num temporário e troca, para não corromper o arquivo.

    Perfis (8.3): no config de um perfil, as seções compartilhadas vão para o config.json de fora; no de fora
    (quando já tem a lista dos perfis), as seções de cada perfil não são gravadas. Quem grava segura a TRAVA
    (`atualizar_config`)."""
    arquivo = Path(arquivo)
    de_fora = arquivo_de_fora(arquivo)
    if de_fora is not None:
        compartilhado = ler_cru(de_fora)
        mudou = False
        for chave in COMPARTILHADAS:
            if chave in config and compartilhado.get(chave) != config[chave]:
                compartilhado[chave] = config[chave]
                mudou = True
        if mudou:
            _gravar_json(de_fora, compartilhado)
        config = {chave: valor for chave, valor in config.items()
                  if chave not in COMPARTILHADAS and chave not in SO_DE_FORA}
    elif isinstance(config.get("perfis"), dict) and config["perfis"].get("lista"):
        config = {chave: valor for chave, valor in config.items() if chave not in DO_PERFIL}
    _gravar_json(arquivo, config)


def atualizar_config(arquivo: Path, mudar: Callable[[dict], None]) -> dict:
    """Lê, aplica `mudar(config)` e grava de forma atômica, tudo sob a trava. Devolve o config novo."""
    with TRAVA:
        config = carregar_config(arquivo)
        mudar(config)
        salvar_config(arquivo, config)
        return config


def fonte_valida(config: dict) -> str:
    """O nome do tamanho de fonte gravado, ou "normal" se for desconhecido."""
    fonte = (config.get("interface") or {}).get("fonte")
    return fonte if fonte in TAMANHOS_FONTE else "normal"
