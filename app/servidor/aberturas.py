"""Treino de aberturas (4.3): lê e valida o repertório escrito à mão em app/conteudo/aberturas/.

- `repertorio.json`: a lista das aberturas, em ordem.
- `<id>.json`: uma abertura do repertório, jogada sempre pela mesma cor (`cor`):
    titulo, lances ("1.e4 e5 2.Cf3 Cc6 3.Bc4", só para mostrar), resumo, plano (texto com o
    "markdown" mínimo das lições);
    linhas      as variações, cada uma com `nome`, `resumo` e `lances` (SAN inglês, desde a posição
                inicial, como no livro do adversário). Juntas, as linhas formam a árvore;
    ideias      a explicação curta de CADA lance da árvore; a chave é a sequência de lances até ele
                ("e4 e5 Nf3" explica Cf3);
    duvidosos   lances do adversário que são fracos de propósito (iscas, erros típicos): a chave é a
                sequência até o lance;
    em_vez_de   respostas prontas para lances fora do repertório que o jogador pode tentar: a chave
                é a sequência ANTES do lance do jogador ("" = a posição inicial).

Regras conferidas aqui (um erro de digitação vira uma lista de problemas, não um defeito no treino):
lances legais; toda linha termina num lance do jogador; em cada posição em que o jogador tem a vez
existe UM lance do repertório (mesmo que a posição apareça por ordens de lances diferentes) e, nesse
caso, com a mesma explicação; todo lance tem explicação e nenhuma explicação sobra.

`carregar()` devolve o `Repertorio` normalizado. O Stockfish confere os lances no teste
(testes/test_aberturas_conteudo.py).
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import chess

from .caminhos import CONTEUDO

log = logging.getLogger(__name__)

PASTA = CONTEUDO / "aberturas"
CORES = {"brancas": chess.WHITE, "pretas": chess.BLACK}
MINIMO_LANCES_JOGADOR = 2   # uma linha tem pelo menos isto de lances do jogador


class ErroConteudo(Exception):
    """O repertório de aberturas tem problemas (a lista diz onde)."""

    def __init__(self, problemas: list[str]):
        super().__init__("Conteúdo das aberturas com problemas:\n- " + "\n- ".join(problemas))
        self.problemas = problemas


@dataclass
class Repertorio:
    aberturas: dict[str, dict] = field(default_factory=dict)   # id -> abertura normalizada
    ordem: list[str] = field(default_factory=list)


def chave_posicao(board: chess.Board) -> str:
    """A posição sem os contadores de lances (peças, vez, roques e en passant possível)."""
    return board.epd()


def _texto(dados: dict, chave: str, problemas: list[str], onde: str) -> str:
    valor = dados.get(chave, "")
    if not isinstance(valor, str) or not valor.strip():
        problemas.append(f'{onde}: falta o texto "{chave}"')
        return ""
    return valor.strip()


def _normalizar(abertura_id: str, dados: dict, problemas: list[str]) -> dict:
    onde = f"abertura {abertura_id}"
    if dados.get("id") != abertura_id:
        problemas.append(f'{onde}: o "id" do arquivo ({dados.get("id")!r}) não bate com o nome')
    cor = dados.get("cor")
    if cor not in CORES:
        problemas.append(f"{onde}: cor desconhecida: {cor!r} (use brancas ou pretas)")
        cor = "brancas"
    cor_jogador = CORES[cor]
    abertura = {
        "id": abertura_id, "cor": cor,
        "titulo": _texto(dados, "titulo", problemas, onde),
        "lances": _texto(dados, "lances", problemas, onde),
        "resumo": _texto(dados, "resumo", problemas, onde),
        "plano": _texto(dados, "plano", problemas, onde),
        "linhas": [], "posicoes": {}, "nos": {},
    }
    ideias = dados.get("ideias")
    if not isinstance(ideias, dict):
        problemas.append(f'{onde}: falta o dicionário "ideias"')
        ideias = {}
    duvidosos = dados.get("duvidosos", [])
    if not isinstance(duvidosos, list):
        problemas.append(f'{onde}: "duvidosos" tem de ser uma lista')
        duvidosos = []
    linhas = dados.get("linhas")
    if not isinstance(linhas, list) or not linhas:
        problemas.append(f"{onde}: falta a lista de linhas")
        linhas = []

    nos: dict[str, dict] = abertura["nos"]            # caminho ("e4 e5 Nf3") -> nó
    posicoes: dict[str, dict] = abertura["posicoes"]  # posição com o jogador na vez -> {no, caminho}
    sequencias: list[tuple[str, ...]] = []
    for numero, linha in enumerate(linhas, start=1):
        lugar = f"{onde}, linha {numero}"
        if not isinstance(linha, dict) or not isinstance(linha.get("lances"), str):
            problemas.append(f"{lugar}: linha inválida")
            continue
        nome = _texto(linha, "nome", problemas, lugar)
        resumo = _texto(linha, "resumo", problemas, lugar)
        board = chess.Board()
        caminho: list[str] = []
        nos_da_linha: list[dict] = []
        valido = True
        for san in linha["lances"].split():
            try:
                lance = board.parse_san(san)
            except ValueError:
                problemas.append(f"{lugar}: o lance {san!r} não é legal depois de {' '.join(caminho) or 'nada'}")
                valido = False
                break
            if board.san(lance) != san:
                problemas.append(f"{lugar}: escreva {board.san(lance)!r} em vez de {san!r}")
            do_jogador = board.turn == cor_jogador
            antes = chave_posicao(board)
            fen_antes = board.fen()
            caminho.append(san)
            chave = " ".join(caminho)
            board.push(lance)
            no = nos.get(chave)
            if no is None:
                ideia = ideias.get(chave)
                if not isinstance(ideia, str) or not ideia.strip():
                    problemas.append(f"{lugar}: falta a ideia do lance {chave!r}")
                    ideia = ""
                no = nos[chave] = {
                    "caminho": chave, "san": san, "uci": lance.uci(), "fen_antes": fen_antes, "fen": board.fen(),
                    "posicao_antes": antes, "de": "jogador" if do_jogador else "adversario",
                    "ideia": ideia.strip(), "duvidoso": chave in duvidosos,
                }
                if do_jogador:
                    outra = posicoes.get(antes)
                    if outra is None:
                        posicoes[antes] = {"no": no, "caminho": list(nos_da_linha)}
                    elif outra["no"]["uci"] != no["uci"]:
                        problemas.append(f"{lugar}: na mesma posição o repertório joga {outra['no']['san']} "
                                         f"({outra['no']['caminho']}) e {san} ({chave})")
                    elif outra["no"]["ideia"] != no["ideia"]:
                        problemas.append(f"{lugar}: a mesma posição e o mesmo lance têm explicações diferentes "
                                         f"({outra['no']['caminho']} e {chave})")
            nos_da_linha.append(no)
        if not valido:
            continue
        if not nos_da_linha or nos_da_linha[-1]["de"] != "jogador":
            problemas.append(f"{lugar}: a linha tem de terminar num lance das {cor}")
        if sum(no["de"] == "jogador" for no in nos_da_linha) < MINIMO_LANCES_JOGADOR:
            problemas.append(f"{lugar}: linha curta demais")
        sequencias.append(tuple(caminho))
        abertura["linhas"].append({
            "indice": len(abertura["linhas"]), "chave": " ".join(caminho), "nome": nome, "resumo": resumo,
            "nos": nos_da_linha,
        })

    for i, sequencia in enumerate(sequencias):
        for j, outra in enumerate(sequencias):
            if i != j and outra[:len(sequencia)] == sequencia:
                problemas.append(f"{onde}: a linha {' '.join(sequencia)!r} "
                                 + ("está repetida" if outra == sequencia else "é o começo de outra linha"))
    for chave in ideias:
        if chave not in nos:
            problemas.append(f"{onde}: a ideia {chave!r} não pertence a nenhuma linha")
    for chave in duvidosos:
        if chave not in nos:
            problemas.append(f"{onde}: o lance duvidoso {chave!r} não pertence a nenhuma linha")
        elif nos[chave]["de"] != "adversario":
            problemas.append(f"{onde}: {chave!r} é um lance do repertório e não pode ser duvidoso")

    abertura["em_vez_de"] = _em_vez_de(dados.get("em_vez_de", {}), abertura, cor_jogador, problemas, onde)
    return abertura


def _em_vez_de(dados: object, abertura: dict, cor_jogador: chess.Color, problemas: list[str],
               onde: str) -> dict[str, dict[str, str]]:
    """{posição: {uci: retorno}} para os lances fora do repertório com resposta pronta."""
    resultado: dict[str, dict[str, str]] = {}
    if not isinstance(dados, dict):
        problemas.append(f'{onde}: "em_vez_de" tem de ser um dicionário')
        return resultado
    for caminho, itens in dados.items():
        lugar = f"{onde}, em_vez_de {caminho!r}"
        board = chess.Board()
        try:
            for san in caminho.split():
                board.push_san(san)
        except ValueError:
            problemas.append(f"{lugar}: sequência de lances inválida")
            continue
        esperado = abertura["posicoes"].get(chave_posicao(board))
        if board.turn != cor_jogador or esperado is None or (caminho and caminho not in abertura["nos"]):
            problemas.append(f"{lugar}: não é uma posição do repertório com o jogador na vez")
            continue
        for item in itens if isinstance(itens, list) else []:
            retorno = _texto(item if isinstance(item, dict) else {}, "retorno", problemas, lugar)
            try:
                lance = board.parse_san(item.get("lance", ""))
            except (ValueError, AttributeError):
                problemas.append(f"{lugar}: lance inválido: {item!r}")
                continue
            if lance.uci() == esperado["no"]["uci"]:
                problemas.append(f"{lugar}: {item['lance']} é o próprio lance do repertório")
                continue
            resultado.setdefault(chave_posicao(board), {})[lance.uci()] = retorno
    return resultado


def carregar(pasta: Path = PASTA) -> Repertorio:
    """Lê e confere todo o repertório. Levanta ErroConteudo com a lista de problemas."""
    problemas: list[str] = []
    repertorio = Repertorio()
    try:
        indice = json.loads((pasta / "repertorio.json").read_text(encoding="utf-8"))
        ids = indice["aberturas"]
        if not isinstance(ids, list) or not ids or not all(isinstance(i, str) for i in ids):
            raise ValueError("lista vazia ou inválida")
    except (OSError, ValueError, KeyError, TypeError) as erro:
        raise ErroConteudo([f"repertorio.json: {erro}"]) from erro
    if len(set(ids)) != len(ids):
        problemas.append("repertorio.json: abertura repetida")
    for abertura_id in dict.fromkeys(ids):
        try:
            dados = json.loads((pasta / f"{abertura_id}.json").read_text(encoding="utf-8"))
            if not isinstance(dados, dict):
                raise ValueError("o arquivo tem de ser um objeto JSON")
        except (OSError, ValueError) as erro:
            problemas.append(f"abertura {abertura_id}: não foi possível ler o arquivo ({erro})")
            continue
        repertorio.aberturas[abertura_id] = _normalizar(abertura_id, dados, problemas)
        repertorio.ordem.append(abertura_id)
    if problemas:
        raise ErroConteudo(problemas)
    return repertorio


def lance_publico(no: dict) -> dict:
    """Um lance já mostrado ao jogador (com a explicação)."""
    return {"san": no["san"], "uci": no["uci"], "fen": no["fen"], "de": no["de"], "ideia": no["ideia"],
            "duvidoso": no["duvidoso"]}
