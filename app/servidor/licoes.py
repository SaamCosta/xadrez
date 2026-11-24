"""Lições (4.1): lê e valida o conteúdo escrito à mão em app/conteudo/licoes/.

- `trilha.json`: os módulos, em ordem, com a lista de lições de cada um.
- `<id>.json`: uma lição, com os passos. Tipos de passo:
    texto         explicação curta, com o tabuleiro mostrando uma posição;
    demonstracao  lances animados, cada um com um comentário, setas e destaques;
    exercicio     "encontre o lance": uma ou mais respostas certas, retorno específico para os erros
                  comuns e, se quiser, uma continuação (resposta do adversário + outro lance);
    jogar_ate     jogar contra o computador a partir da posição até cumprir um objetivo
                  (`mate`, `promover` ou `nao_perder`);
    quiz          múltipla escolha sobre a posição;
    puzzle        (4.2) alguns puzzles do banco (dados/puzzles.db) de um `tema`, perto de um `rating`
                  baixo; sem o banco baixado, o passo vira um aviso e a lição segue.

Os lances são escritos em SAN padrão (inglês: K, Q, R, B, N), como no PGN; os textos, em português.
Tudo é conferido aqui (FEN válida, lances legais, respostas que existem): um erro de digitação no
conteúdo aparece como uma lista de problemas, e não como um defeito no meio da lição.

`carregar()` devolve a `Trilha` já normalizada (lances em UCI, FEN de cada posição); `publico()`
tira as respostas do que vai para a tela (o servidor é quem confere).
"""

import json
import logging
from dataclasses import dataclass, field
from pathlib import Path

import chess

from .caminhos import CONTEUDO
from .temas import TEMAS, e_descritivo

log = logging.getLogger(__name__)

PASTA = CONTEUDO / "licoes"
TIPOS = ("texto", "demonstracao", "exercicio", "jogar_ate", "quiz", "puzzle")
INTERATIVOS = ("exercicio", "jogar_ate", "quiz", "puzzle")
# Passo "puzzle": limites do rating-alvo ("rating baixo") e de quantos puzzles cabem num passo
RATING_PUZZLE = (400, 1600)
MAXIMO_PUZZLES = 5
# Cores das setas e dos destaques (nomes dos pincéis do chessground)
CORES_MARCA = {"verde": "green", "vermelho": "red", "azul": "blue", "amarelo": "yellow"}
OBJETIVOS = ("mate", "promover", "nao_perder")
ORIENTACOES = ("brancas", "pretas")
NOME_COR = {chess.WHITE: "brancas", chess.BLACK: "pretas"}
FEN_INICIAL = chess.STARTING_FEN
PERGUNTA_SEGUINTE = "E agora, qual é o lance?"
RETORNO_ERRADO = "Não é esse. Olhe de novo para a posição e tente outro lance."


class ErroConteudo(Exception):
    """O conteúdo das lições tem problemas (a lista diz onde)."""

    def __init__(self, problemas: list[str]):
        super().__init__("Conteúdo das lições com problemas:\n- " + "\n- ".join(problemas))
        self.problemas = problemas


@dataclass
class Trilha:
    modulos: list[dict] = field(default_factory=list)   # {id, numero, titulo, descricao, licoes: [ids]}
    licoes: dict[str, dict] = field(default_factory=dict)  # id -> lição normalizada
    ordem: list[str] = field(default_factory=list)       # ids na ordem da trilha

    def anterior(self, licao_id: str) -> str | None:
        indice = self.ordem.index(licao_id)
        return self.ordem[indice - 1] if indice > 0 else None

    def proxima(self, licao_id: str) -> str | None:
        indice = self.ordem.index(licao_id)
        return self.ordem[indice + 1] if indice + 1 < len(self.ordem) else None


# ---- Pedaços comuns ------------------------------------------------------------------------------

class _Problemas:
    """Junta os problemas de uma lição, com o lugar de cada um ("lição x, passo 3 (exercicio): ...")."""

    def __init__(self):
        self.lista: list[str] = []
        self.onde = ""

    def __call__(self, texto: str) -> None:
        self.lista.append(f"{self.onde}: {texto}" if self.onde else texto)


def _texto(dados: dict, chave: str, problema: _Problemas, obrigatorio: bool = True) -> str:
    valor = dados.get(chave, "")
    if not isinstance(valor, str) or (obrigatorio and not valor.strip()):
        problema(f'falta o texto "{chave}"')
        return ""
    return valor.strip()


def _posicao(fen: object, problema: _Problemas) -> chess.Board | None:
    if not isinstance(fen, str):
        problema("falta a posição (fen)")
        return None
    try:
        board = chess.Board(fen)
    except ValueError:
        problema(f"FEN inválida: {fen}")
        return None
    if not board.is_valid():
        problema(f"posição impossível pelas regras ({board.status().name}): {fen}")
        return None
    return board


def _casa(nome: object, problema: _Problemas) -> str | None:
    if isinstance(nome, str) and nome in chess.SQUARE_NAMES:
        return nome
    problema(f"casa inválida: {nome!r}")
    return None


def _cor_marca(cor: object, problema: _Problemas) -> str:
    if cor not in CORES_MARCA:
        problema(f"cor desconhecida: {cor!r} (use {', '.join(CORES_MARCA)})")
        return "green"
    return CORES_MARCA[cor]


def _setas(dados: dict, problema: _Problemas) -> list[dict]:
    """`setas`: [["e2", "e4"], ["d1", "h5", "vermelho"]]."""
    setas = []
    for item in dados.get("setas", []):
        if not isinstance(item, list) or len(item) not in (2, 3):
            problema(f"seta inválida: {item!r}")
            continue
        de, para = _casa(item[0], problema), _casa(item[1], problema)
        cor = _cor_marca(item[2] if len(item) == 3 else "verde", problema)
        if de and para:
            setas.append({"de": de, "para": para, "cor": cor})
    return setas


def _destaques(dados: dict, problema: _Problemas) -> list[dict]:
    """`destaques`: ["e4", ["f7", "vermelho"]]."""
    destaques = []
    for item in dados.get("destaques", []):
        par = [item] if isinstance(item, str) else item
        if not isinstance(par, list) or len(par) not in (1, 2):
            problema(f"destaque inválido: {item!r}")
            continue
        casa = _casa(par[0], problema)
        cor = _cor_marca(par[1] if len(par) == 2 else "verde", problema)
        if casa:
            destaques.append({"casa": casa, "cor": cor})
    return destaques


def _lance(board: chess.Board, san: object, problema: _Problemas, o_que: str = "lance") -> chess.Move | None:
    if not isinstance(san, str):
        problema(f"{o_que} inválido: {san!r}")
        return None
    try:
        return board.parse_san(san)
    except ValueError:
        problema(f"{o_que} {san!r} não é legal na posição {board.fen()}")
        return None


def _tem_mate(board: chess.Board) -> bool:
    """Existe algum lance que dá xeque-mate?"""
    for lance in board.legal_moves:
        board.push(lance)
        mate = board.is_checkmate()
        board.pop()
        if mate:
            return True
    return False


def _orientacao(dados: dict, padrao: str, problema: _Problemas) -> str:
    valor = dados.get("orientacao", padrao)
    if valor not in ORIENTACOES:
        problema(f"orientação desconhecida: {valor!r}")
        return padrao
    return valor


# ---- Cada tipo de passo --------------------------------------------------------------------------

def _passo_texto(dados: dict, problema: _Problemas) -> dict:
    board = _posicao(dados.get("fen", FEN_INICIAL), problema)
    return {
        "texto": _texto(dados, "texto", problema),
        "fen": board.fen() if board else FEN_INICIAL,
        "orientacao": _orientacao(dados, "brancas", problema),
        "setas": _setas(dados, problema),
        "destaques": _destaques(dados, problema),
    }


def _passo_demonstracao(dados: dict, problema: _Problemas) -> dict:
    board = _posicao(dados.get("fen", FEN_INICIAL), problema)
    passo = {
        "texto": _texto(dados, "texto", problema),
        "fen": board.fen() if board else FEN_INICIAL,
        "orientacao": _orientacao(dados, "brancas", problema),
        "setas": _setas(dados, problema),
        "destaques": _destaques(dados, problema),
        "lances": [],
    }
    lances = dados.get("lances")
    if not isinstance(lances, list) or not lances:
        problema("a demonstração precisa de pelo menos um lance")
        return passo
    for item in lances:
        if not isinstance(item, dict):
            problema(f"lance da demonstração inválido: {item!r}")
            break
        if board is None:
            break
        lance = _lance(board, item.get("lance"), problema)
        if lance is None:
            break
        san = board.san(lance)
        board.push(lance)
        passo["lances"].append({
            "uci": lance.uci(), "san": san, "fen": board.fen(),
            "comentario": _texto(item, "comentario", problema),
            "setas": _setas(item, problema), "destaques": _destaques(item, problema),
        })
    return passo


def _etapa(dados: dict, board: chess.Board, problema: _Problemas, primeira: bool = True) -> dict:
    """Um lance do jogador dentro de um exercício: as respostas certas e os retornos."""
    etapa = {
        "pergunta": _texto(dados, "pergunta", problema, obrigatorio=primeira) or PERGUNTA_SEGUINTE,
        "respostas": [], "erros": {}, "aceita_mate": False,
        "retorno_errado": _texto(dados, "retorno_errado", problema, obrigatorio=False) or RETORNO_ERRADO,
        "dica": _texto(dados, "dica", problema, obrigatorio=False),
        "acerto": _texto(dados, "acerto", problema, obrigatorio=False),
        "adversario": None,
    }
    respostas = dados.get("respostas")
    if not isinstance(respostas, list) or not respostas:
        problema("o exercício precisa de pelo menos uma resposta")
        return etapa
    for san in respostas:
        lance = _lance(board, san, problema, "resposta")
        if lance is None:
            continue
        if lance.uci() in etapa["respostas"]:
            problema(f"resposta repetida: {san}")
            continue
        etapa["respostas"].append(lance.uci())
        depois = board.copy(stack=False)
        depois.push(lance)
        # Se a resposta dá mate, qualquer outro mate também vale
        etapa["aceita_mate"] = etapa["aceita_mate"] or depois.is_checkmate()
    for item in dados.get("erros_comuns", []):
        if not isinstance(item, dict):
            problema(f"erro comum inválido: {item!r}")
            continue
        retorno = _texto(item, "retorno", problema)
        sans = item.get("lances", [item.get("lance")])
        for san in sans if isinstance(sans, list) else [sans]:
            lance = _lance(board, san, problema, "erro comum")
            if lance is None:
                continue
            if lance.uci() in etapa["respostas"]:
                problema(f"{san} está nas respostas e nos erros comuns")
            elif lance.uci() in etapa["erros"]:
                problema(f"erro comum repetido: {san}")
            else:
                etapa["erros"][lance.uci()] = retorno
    return etapa


def _passo_exercicio(dados: dict, problema: _Problemas) -> dict:
    board = _posicao(dados.get("fen"), problema)
    passo = {
        "texto": _texto(dados, "texto", problema, obrigatorio=False),
        "fen": board.fen() if board else FEN_INICIAL,
        "orientacao": _orientacao(dados, NOME_COR[board.turn] if board else "brancas", problema),
        "setas": _setas(dados, problema),
        "destaques": _destaques(dados, problema),
        "conceitual": bool(dados.get("conceitual", False)),
        "etapas": [],
    }
    if board is None:
        return passo
    if board.is_game_over():
        problema("a posição do exercício já terminou")
        return passo
    passo["cor"] = NOME_COR[board.turn]
    continuacao = dados.get("continuacao", [])
    if not isinstance(continuacao, list):
        problema('"continuacao" tem de ser uma lista')
        continuacao = []
    # Cada etapa é conferida em todas as posições a que as respostas anteriores podem levar
    posicoes = [board]
    for indice, bloco in enumerate([dados, *continuacao]):
        if not isinstance(bloco, dict):
            problema(f"continuação inválida: {bloco!r}")
            break
        etapa = _etapa(bloco, posicoes[0], problema, primeira=indice == 0)
        for outra in posicoes[1:]:
            # Noutro caminho a resposta pode não existir (ex.: a torre parou em outra casa); aí vale
            # "qualquer mate", desde que haja um
            if etapa["aceita_mate"] and _tem_mate(outra):
                continue
            for uci in etapa["respostas"]:
                if chess.Move.from_uci(uci) not in outra.legal_moves:
                    problema(f"a resposta {uci} da etapa {indice + 1} não é legal em {outra.fen()}")
        passo["etapas"].append(etapa)
        if indice == len(continuacao):
            break
        # A resposta do adversário (escrita no bloco seguinte) tem de servir para todas as respostas
        san_adversario = continuacao[indice].get("adversario") if isinstance(continuacao[indice], dict) else None
        seguintes = []
        for posicao in posicoes:
            for uci in etapa["respostas"]:
                if chess.Move.from_uci(uci) not in posicao.legal_moves:
                    continue
                depois = posicao.copy(stack=False)
                depois.push_uci(uci)
                if depois.is_game_over():
                    problema(f"a resposta {uci} termina a partida, mas o exercício continua")
                    continue
                resposta = _lance(depois, san_adversario, problema, "resposta do adversário")
                if resposta is None:
                    continue
                if etapa["adversario"] and etapa["adversario"]["uci"] != resposta.uci():
                    problema(f"a resposta do adversário ({san_adversario}) muda conforme a resposta do jogador")
                etapa["adversario"] = {"uci": resposta.uci(), "san": depois.san(resposta)}
                depois.push(resposta)
                if depois.is_game_over():
                    problema("a partida termina na resposta do adversário, mas o exercício continua")
                    continue
                seguintes.append(depois)
        if not seguintes:
            break
        posicoes = seguintes
    return passo


def _passo_quiz(dados: dict, problema: _Problemas) -> dict:
    board = _posicao(dados.get("fen", FEN_INICIAL), problema)
    passo = {
        "texto": _texto(dados, "texto", problema, obrigatorio=False),
        "pergunta": _texto(dados, "pergunta", problema),
        "fen": board.fen() if board else FEN_INICIAL,
        "orientacao": _orientacao(dados, "brancas", problema),
        "setas": _setas(dados, problema),
        "destaques": _destaques(dados, problema),
        "opcoes": [],
    }
    opcoes = dados.get("opcoes")
    if not isinstance(opcoes, list) or len(opcoes) < 2:
        problema("o quiz precisa de pelo menos duas opções")
        return passo
    for item in opcoes:
        if not isinstance(item, dict):
            problema(f"opção inválida: {item!r}")
            continue
        passo["opcoes"].append({
            "texto": _texto(item, "texto", problema),
            "certa": item.get("certa") is True,
            "retorno": _texto(item, "retorno", problema),
        })
    if not any(opcao["certa"] for opcao in passo["opcoes"]):
        problema("o quiz não tem nenhuma opção certa")
    if all(opcao["certa"] for opcao in passo["opcoes"]):
        problema("todas as opções do quiz estão certas")
    return passo


def _passo_jogar_ate(dados: dict, problema: _Problemas) -> dict:
    board = _posicao(dados.get("fen"), problema)
    objetivo = dados.get("objetivo") if isinstance(dados.get("objetivo"), dict) else {}
    tipo = objetivo.get("tipo")
    lances = objetivo.get("lances")
    passo = {
        "texto": _texto(dados, "texto", problema),
        "fen": board.fen() if board else FEN_INICIAL,
        "orientacao": _orientacao(dados, NOME_COR[board.turn] if board else "brancas", problema),
        "setas": _setas(dados, problema),
        "destaques": _destaques(dados, problema),
        "dica": _texto(dados, "dica", problema, obrigatorio=False),
        "acerto": _texto(dados, "acerto", problema, obrigatorio=False),
        "objetivo": {"tipo": tipo, "lances": lances},
        "adversario": dados.get("adversario", "forte"),
    }
    if tipo not in OBJETIVOS:
        problema(f"objetivo desconhecido: {tipo!r} (use {', '.join(OBJETIVOS)})")
    if not isinstance(lances, int) or isinstance(lances, bool) or not 1 <= lances <= 60:
        problema('o objetivo precisa de "lances" (de 1 a 60): o limite de lances do jogador')
    adversario = passo["adversario"]
    if adversario != "forte" and not (isinstance(adversario, int) and not isinstance(adversario, bool)
                                      and 1 <= adversario <= 8):
        problema(f'adversário desconhecido: {adversario!r} (use "forte" ou um nível de 1 a 8)')
    if board is None:
        return passo
    passo["cor"] = NOME_COR[board.turn]
    if board.is_game_over():
        problema("a posição já terminou")
    if tipo == "promover" and not board.pieces(chess.PAWN, board.turn):
        problema("o objetivo é promover, mas o jogador não tem peão")
    return passo


def _passo_puzzle(dados: dict, problema: _Problemas) -> dict:
    """Puzzles do banco: `tema` (um tema do Lichess, de temas.py), `rating` (o alvo) e `quantidade`."""
    tema, rating, quantidade = dados.get("tema"), dados.get("rating"), dados.get("quantidade", 1)
    if tema not in TEMAS or e_descritivo(tema):
        problema(f"tema de puzzle desconhecido: {tema!r}")
        tema = None
    if not isinstance(rating, int) or isinstance(rating, bool) or not RATING_PUZZLE[0] <= rating <= RATING_PUZZLE[1]:
        problema(f'o passo de puzzle precisa de "rating" (de {RATING_PUZZLE[0]} a {RATING_PUZZLE[1]})')
        rating = RATING_PUZZLE[0]
    if not isinstance(quantidade, int) or isinstance(quantidade, bool) or not 1 <= quantidade <= MAXIMO_PUZZLES:
        problema(f'"quantidade" tem de ser de 1 a {MAXIMO_PUZZLES}')
        quantidade = 1
    return {
        "texto": _texto(dados, "texto", problema),
        "fen": FEN_INICIAL, "orientacao": "brancas", "setas": [], "destaques": [],
        "tema": {"tema": tema, "nome": TEMAS[tema]["nome"]} if tema else None,
        "rating": rating, "quantidade": quantidade,
    }


_PASSOS = {
    "texto": _passo_texto,
    "demonstracao": _passo_demonstracao,
    "exercicio": _passo_exercicio,
    "quiz": _passo_quiz,
    "jogar_ate": _passo_jogar_ate,
    "puzzle": _passo_puzzle,
}


# ---- Lição e trilha ------------------------------------------------------------------------------

def normalizar_licao(dados: object, licao_id: str) -> tuple[dict, list[str]]:
    """Confere uma lição e devolve (lição normalizada, problemas encontrados)."""
    problema = _Problemas()
    problema.onde = f"lição {licao_id}"
    licao = {"id": licao_id, "titulo": "", "resumo": "", "passos": []}
    if not isinstance(dados, dict):
        problema("o arquivo não é um objeto JSON")
        return licao, problema.lista
    if dados.get("id") != licao_id:
        problema(f'o "id" do arquivo ({dados.get("id")!r}) é diferente do nome do arquivo')
    licao["titulo"] = _texto(dados, "titulo", problema)
    licao["resumo"] = _texto(dados, "resumo", problema)
    passos = dados.get("passos")
    if not isinstance(passos, list) or not passos:
        problema("a lição não tem passos")
        return licao, problema.lista
    for numero, bruto in enumerate(passos, start=1):
        tipo = bruto.get("tipo") if isinstance(bruto, dict) else None
        problema.onde = f"lição {licao_id}, passo {numero} ({tipo})"
        if tipo not in TIPOS:
            problema(f"tipo de passo desconhecido (use {', '.join(TIPOS)})")
            continue
        passo = _PASSOS[tipo](bruto, problema)
        passo["tipo"] = tipo
        passo["titulo"] = _texto(bruto, "titulo", problema, obrigatorio=False)
        licao["passos"].append(passo)
    return licao, problema.lista


def normalizar_exercicio(dados: object, onde: str) -> tuple[dict, list[str]]:
    """Confere um passo "exercicio" solto (as listas do professor, 8.4) com as mesmas regras das lições da
    trilha. Devolve (passo normalizado, problemas); cada problema começa por `onde` ("exercício 3")."""
    problema = _Problemas()
    problema.onde = onde
    if not isinstance(dados, dict):
        problema("não é um objeto JSON")
        return {}, problema.lista
    passo = _passo_exercicio(dados, problema)
    passo["tipo"] = "exercicio"
    passo["titulo"] = _texto(dados, "titulo", problema, obrigatorio=False)
    return passo, problema.lista


def _ler_json(arquivo: Path, problemas: list[str]) -> object:
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except FileNotFoundError:
        problemas.append(f"arquivo não encontrado: {arquivo.name}")
    except (OSError, ValueError) as erro:
        problemas.append(f"{arquivo.name}: não é um JSON válido ({erro})")
    return None


def carregar(pasta: Path = PASTA) -> Trilha:
    """Lê a trilha e todas as lições. Levanta ErroConteudo com a lista completa dos problemas."""
    problemas: list[str] = []
    trilha = Trilha()
    indice = _ler_json(pasta / "trilha.json", problemas)
    modulos = indice.get("modulos") if isinstance(indice, dict) else None
    if not isinstance(modulos, list) or not modulos:
        raise ErroConteudo(problemas or ["trilha.json: falta a lista de módulos"])
    for numero, bruto in enumerate(modulos, start=1):
        if not isinstance(bruto, dict) or not isinstance(bruto.get("licoes"), list) or not bruto["licoes"]:
            problemas.append(f"trilha.json, módulo {numero}: falta a lista de lições")
            continue
        aviso = _Problemas()
        aviso.onde = f"trilha.json, módulo {numero}"
        modulo = {
            "id": _texto(bruto, "id", aviso), "numero": numero,
            "titulo": _texto(bruto, "titulo", aviso), "descricao": _texto(bruto, "descricao", aviso),
            "licoes": [],
        }
        problemas += aviso.lista
        for licao_id in bruto["licoes"]:
            if not isinstance(licao_id, str) or licao_id in trilha.licoes:
                problemas.append(f"trilha.json, módulo {numero}: lição repetida ou inválida: {licao_id!r}")
                continue
            dados = _ler_json(pasta / f"{licao_id}.json", problemas)
            if dados is None:
                continue
            licao, erros = normalizar_licao(dados, licao_id)
            problemas += erros
            licao["modulo"] = modulo["id"]
            trilha.licoes[licao_id] = licao
            trilha.ordem.append(licao_id)
            modulo["licoes"].append(licao_id)
        trilha.modulos.append(modulo)
    fora = sorted(arquivo.stem for arquivo in pasta.glob("*.json")
                  if arquivo.stem != "trilha" and arquivo.stem not in trilha.licoes)
    if fora:
        problemas.append(f"lições fora da trilha.json: {', '.join(fora)}")
    if problemas:
        raise ErroConteudo(problemas)
    return trilha


# ---- O que vai para a tela -------------------------------------------------------------------------

def publico(passo: dict) -> dict:
    """O passo sem as respostas (o servidor confere os lances e as escolhas)."""
    comum = {chave: passo[chave] for chave in ("tipo", "titulo", "texto", "fen", "orientacao", "setas", "destaques")}
    tipo = passo["tipo"]
    if tipo == "demonstracao":
        comum["lances"] = passo["lances"]
    elif tipo == "exercicio":
        comum["cor"] = passo["cor"]
        comum["pergunta"] = passo["etapas"][0]["pergunta"]
        comum["etapas"] = len(passo["etapas"])
    elif tipo == "quiz":
        comum["pergunta"] = passo["pergunta"]
        comum["opcoes"] = [opcao["texto"] for opcao in passo["opcoes"]]
    elif tipo == "jogar_ate":
        comum["cor"] = passo["cor"]
        comum["objetivo"] = passo["objetivo"]
    elif tipo == "puzzle":
        comum["tema"] = passo["tema"]
        comum["quantidade"] = passo["quantidade"]
    return comum
