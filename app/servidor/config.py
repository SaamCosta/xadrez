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

# Quem lê, muda e grava o config.json usa esta trava (duas telas salvando ao mesmo tempo)
TRAVA = threading.Lock()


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
    if not arquivo.exists():
        return copy.deepcopy(PADRAO)
    try:
        dados = json.loads(arquivo.read_text(encoding="utf-8"))
        if not isinstance(dados, dict):
            raise ValueError("config.json não contém um objeto")
    except (OSError, ValueError) as erro:
        log.warning("config.json ilegível (%s); usando o padrão", erro)
        return copy.deepcopy(PADRAO)
    return _mesclar(PADRAO, dados)


def salvar_config(arquivo: Path, config: dict) -> None:
    """Grava de forma atômica: escreve num temporário e troca, para não corromper o arquivo."""
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    temporario = arquivo.with_suffix(".json.tmp")
    temporario.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporario, arquivo)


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
