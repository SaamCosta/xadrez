"""Finais (4.4): lê e valida o conteúdo escrito à mão em app/conteudo/finais/.

- `lista.json`: os grupos de finais, em ordem (`titulo`, `descricao`, `finais`: a lista de ids).
- `<id>.json`: um final:
    titulo, resumo   o nome e uma frase curta para a lista;
    explicacao       a técnica, no "markdown" das lições (parágrafos, listas, **negrito**);
    objetivo         {"tipo": "mate" | "promover" | "empatar", "lances": N}: dar xeque-mate, promover um
                     peão (e a peça nova sobreviver) ou segurar o empate, em até N lances do jogador;
    dicas            1 a 3 frases da técnica, mostradas uma de cada vez antes da seta do computador;
    acerto           (opcional) o texto do fim, quando o jogador cumpre o objetivo;
    licoes           (opcional) lições da trilha que ajudam (pré-requisito, só para mostrar);
    posicoes         2 a 6 FEN; uma é sorteada a cada tentativa (o jogador não decora). O jogador
                     joga com a cor que tem a vez.

Tudo é conferido aqui (FEN válida, objetivo conhecido, limite de lances, material que faz sentido para
o objetivo): um erro de digitação aparece como uma lista de problemas, como nas lições e nas aberturas.
O limite de lances vai até 50: os mates têm de sair antes da regra dos 50 lances.
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import chess

from .caminhos import CONTEUDO
from .licoes import NOME_COR

log = logging.getLogger(__name__)

PASTA = CONTEUDO / "finais"
OBJETIVOS = ("mate", "promover", "empatar")
LIMITE_LANCES = (1, 50)
POSICOES = (2, 6)
MAXIMO_DICAS = 3


class ErroConteudo(Exception):
    """O conteúdo dos finais tem problemas (a lista diz onde)."""

    def __init__(self, problemas: list[str]):
        super().__init__("Conteúdo dos finais com problemas:\n- " + "\n- ".join(problemas))
        self.problemas = problemas


@dataclass
class Finais:
    grupos: list[dict] = field(default_factory=list)     # {titulo, descricao, finais: [ids]}
    finais: dict[str, dict] = field(default_factory=dict)  # id -> final normalizado
    ordem: list[str] = field(default_factory=list)


def _texto(dados: dict, chave: str, problemas: list[str], onde: str, obrigatorio: bool = True) -> str:
    valor = dados.get(chave, "")
    if not isinstance(valor, str) or (obrigatorio and not valor.strip()):
        problemas.append(f'{onde}: falta o texto "{chave}"')
        return ""
    return valor.strip()


def _posicao(fen: object, objetivo: str | None, problemas: list[str], onde: str) -> chess.Board | None:
    if not isinstance(fen, str):
        problemas.append(f"{onde}: posição inválida: {fen!r}")
        return None
    try:
        board = chess.Board(fen)
    except ValueError:
        problemas.append(f"{onde}: FEN inválida: {fen}")
        return None
    if not board.is_valid():
        problemas.append(f"{onde}: posição impossível pelas regras ({board.status().name}): {fen}")
        return None
    if board.is_game_over():
        problemas.append(f"{onde}: a posição já terminou: {fen}")
        return None
    jogador, outro = board.turn, not board.turn
    if objetivo == "mate" and board.has_insufficient_material(jogador):
        problemas.append(f"{onde}: o objetivo é dar mate, mas o jogador não tem material para isso: {fen}")
    if objetivo == "promover" and not board.pieces(chess.PAWN, jogador):
        problemas.append(f"{onde}: o objetivo é promover, mas o jogador não tem peão: {fen}")
    if objetivo == "empatar" and board.has_insufficient_material(outro):
        problemas.append(f"{onde}: o objetivo é empatar, mas o adversário nem tem material para vencer: {fen}")
    return board


def normalizar_final(dados: object, final_id: str) -> tuple[dict, list[str]]:
    """Confere um final e devolve (final normalizado, problemas encontrados)."""
    onde = f"final {final_id}"
    problemas: list[str] = []
    final = {"id": final_id, "titulo": "", "resumo": "", "explicacao": "", "objetivo": {}, "dicas": [],
             "acerto": "", "licoes": [], "posicoes": []}
    if not isinstance(dados, dict):
        return final, [f"{onde}: o arquivo não é um objeto JSON"]
    if dados.get("id") != final_id:
        problemas.append(f'{onde}: o "id" do arquivo ({dados.get("id")!r}) é diferente do nome do arquivo')
    for chave in ("titulo", "resumo", "explicacao"):
        final[chave] = _texto(dados, chave, problemas, onde)
    final["acerto"] = _texto(dados, "acerto", problemas, onde, obrigatorio=False)

    objetivo = dados.get("objetivo") if isinstance(dados.get("objetivo"), dict) else {}
    tipo, lances = objetivo.get("tipo"), objetivo.get("lances")
    if tipo not in OBJETIVOS:
        problemas.append(f"{onde}: objetivo desconhecido: {tipo!r} (use {', '.join(OBJETIVOS)})")
        tipo = None
    if not isinstance(lances, int) or isinstance(lances, bool) or not LIMITE_LANCES[0] <= lances <= LIMITE_LANCES[1]:
        problemas.append(f'{onde}: o objetivo precisa de "lances" (de {LIMITE_LANCES[0]} a {LIMITE_LANCES[1]})')
        lances = None
    final["objetivo"] = {"tipo": tipo, "lances": lances}

    dicas = dados.get("dicas")
    if not isinstance(dicas, list) or not 1 <= len(dicas) <= MAXIMO_DICAS \
            or not all(isinstance(d, str) and d.strip() for d in dicas):
        problemas.append(f'{onde}: "dicas" tem de ser uma lista de 1 a {MAXIMO_DICAS} frases')
    else:
        final["dicas"] = [d.strip() for d in dicas]

    licoes = dados.get("licoes", [])
    if not isinstance(licoes, list) or not all(isinstance(i, str) for i in licoes):
        problemas.append(f'{onde}: "licoes" tem de ser uma lista de ids de lições')
    else:
        final["licoes"] = list(licoes)

    posicoes = dados.get("posicoes")
    if not isinstance(posicoes, list) or not POSICOES[0] <= len(posicoes) <= POSICOES[1]:
        problemas.append(f"{onde}: o final precisa de {POSICOES[0]} a {POSICOES[1]} posições")
        posicoes = posicoes if isinstance(posicoes, list) else []
    vistas = set()
    for numero, fen in enumerate(posicoes, start=1):
        board = _posicao(fen, tipo, problemas, f"{onde}, posição {numero}")
        if board is None:
            continue
        chave = board.epd()
        if chave in vistas:
            problemas.append(f"{onde}, posição {numero}: posição repetida")
            continue
        vistas.add(chave)
        final["posicoes"].append({"fen": board.fen(), "cor": NOME_COR[board.turn]})
    return final, problemas


def _ler_json(arquivo: Path, problemas: list[str]) -> object:
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except FileNotFoundError:
        problemas.append(f"arquivo não encontrado: {arquivo.name}")
    except (OSError, ValueError) as erro:
        problemas.append(f"{arquivo.name}: não é um JSON válido ({erro})")
    return None


def carregar(pasta: Path = PASTA, licoes_validas: set[str] | None = None) -> Finais:
    """Lê a lista e todos os finais. Levanta ErroConteudo com a lista completa dos problemas.
    `licoes_validas`: os ids das lições da trilha, para conferir os pré-requisitos (None = não confere)."""
    problemas: list[str] = []
    conteudo = Finais()
    indice = _ler_json(pasta / "lista.json", problemas)
    grupos = indice.get("grupos") if isinstance(indice, dict) else None
    if not isinstance(grupos, list) or not grupos:
        raise ErroConteudo(problemas or ["lista.json: falta a lista de grupos"])
    for numero, bruto in enumerate(grupos, start=1):
        onde = f"lista.json, grupo {numero}"
        if not isinstance(bruto, dict) or not isinstance(bruto.get("finais"), list) or not bruto["finais"]:
            problemas.append(f"{onde}: falta a lista de finais")
            continue
        grupo = {"titulo": _texto(bruto, "titulo", problemas, onde),
                 "descricao": _texto(bruto, "descricao", problemas, onde), "finais": []}
        for final_id in bruto["finais"]:
            if not isinstance(final_id, str) or final_id in conteudo.finais:
                problemas.append(f"{onde}: final repetido ou inválido: {final_id!r}")
                continue
            dados = _ler_json(pasta / f"{final_id}.json", problemas)
            if dados is None:
                continue
            final, erros = normalizar_final(dados, final_id)
            problemas += erros
            if licoes_validas is not None:
                problemas += [f"final {final_id}: lição desconhecida em \"licoes\": {i}"
                              for i in final["licoes"] if i not in licoes_validas]
            conteudo.finais[final_id] = final
            conteudo.ordem.append(final_id)
            grupo["finais"].append(final_id)
        conteudo.grupos.append(grupo)
    fora = sorted(a.stem for a in pasta.glob("*.json") if a.stem != "lista" and a.stem not in conteudo.finais)
    if fora:
        problemas.append(f"finais fora da lista.json: {', '.join(fora)}")
    if problemas:
        raise ErroConteudo(problemas)
    return conteudo


def publico(final: dict) -> dict:
    """O final para a tela: sem as dicas (vêm uma de cada vez) nem as outras posições."""
    return {chave: final[chave] for chave in ("id", "titulo", "resumo", "explicacao", "objetivo", "licoes")} \
        | {"posicoes": len(final["posicoes"]), "dicas": len(final["dicas"])}
