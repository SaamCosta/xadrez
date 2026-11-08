"""Configurações do usuário em dados/config.json."""

import copy
import json
import logging
import os
from pathlib import Path

log = logging.getLogger(__name__)

PADRAO: dict = {
    "janela": {"largura": None, "altura": None, "x": None, "y": None, "maximizada": False},
    # Última escolha da tela "Nova partida", para já vir marcada na próxima vez
    "nova_partida": {"nivel": 1, "cor": "brancas", "modo": "treino", "relogio": None},
    # Análise das partidas (subfase 2.1): analisar sozinho quando a partida termina; profundidade
    # fixa do Stockfish ou, se tempo_por_lance_s tiver um número, tempo fixo por posição
    "analise": {"automatica": True, "profundidade": 16, "tempo_por_lance_s": None},
}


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
