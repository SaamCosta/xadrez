"""PGN de arquivos (subfase 8.1): ler para o Tabuleiro de análise, importar para Minhas partidas e salvar um arquivo.

- `ler_texto`: as partidas de um texto PGN (uma ou várias), com a linha principal conferida pelas regras. As
  variantes (lances entre parênteses) e os comentários ficam de fora; uma partida com um lance ilegal vem até o
  lance de antes, com o problema escrito (o tabuleiro de análise ainda pode mostrar o que deu para ler).
- `importar`: grava as partidas terminadas em `partidas` com a origem `pgn` (modo `importada`). O `id_externo` é
  uma impressão digital da partida (posição inicial, lances, resultado, nomes e data): importar o mesmo arquivo
  de novo não duplica nada (o índice único (origem, id_externo)). "De quem é a partida": do usuário (o nome dele
  no PGN escolhe a cor) ou de outras pessoas (`de_outros` = 1: fica fora do progresso do jogador). Os nomes ficam
  no banco e na tela, como os do Lichess (5.3), e nunca vão para a IA.
- `salvar`: grava um .pgn na área de trabalho (ou em dados/, sem ela), sem sobrescrever nenhum arquivo.
"""

import hashlib
import io
import logging
import re
from datetime import datetime
from pathlib import Path

import chess
import chess.pgn

from .partidas import ErroPartida, Partidas, agora_texto, fim_pelas_regras

log = logging.getLogger(__name__)

MAXIMO_TEXTO = 5_000_000      # caracteres de um texto PGN mandado pela tela (~5 MB)
MAXIMO_PARTIDAS = 1000        # partidas lidas de um texto, no máximo
MINIMO_LANCES = 2             # meios-lances: menos que isso não serve para revisar (como na 5.3)

# Motivos de uma partida ficar de fora da importação (contados e mostrados na tela)
FORA_ILEGIVEL = "PGN ilegível"
FORA_LANCE_ILEGAL = "lance ilegal"
FORA_VARIANTE = "variante (Chess960 e outras)"
FORA_POSICAO = "posição inicial inválida"
FORA_SEM_LANCES = "sem lances"
FORA_SEM_RESULTADO = "sem resultado"

RESULTADOS = {"1-0", "0-1", "1/2-1/2"}
NOME_COR = {chess.WHITE: "brancas", chess.BLACK: "pretas"}


class ErroPgn(ErroPartida):
    """Um problema com o PGN, com a mensagem amigável (vira {"erro": …} na API, como os erros das partidas)."""


# ---- Ler ------------------------------------------------------------------------------------------

def _tem_variantes(jogo: chess.pgn.Game) -> bool:
    no = jogo
    while no.variations:
        if len(no.variations) > 1:
            return True
        no = no.variations[0]
    return False


def ler_partida(jogo: chess.pgn.Game) -> dict:
    """Uma partida lida pelo python-chess → o que a tela e a importação usam. `problema` (ou None) diz por que
    ela não pode ser importada; `lances` vem até onde as regras deixaram ler."""
    cab = jogo.headers
    variante = cab.get("Variant", "Standard").strip().lower()
    base = {"cabecalho": {k: v for k, v in cab.items() if v and v != "?"}, "fen_inicial": chess.STARTING_FEN,
            "lances": [], "resultado": cab.get("Result", "*").strip(), "variantes": _tem_variantes(jogo),
            "problema": None, "aviso": None}
    if variante not in ("standard", "from position", "fromposition"):
        return {**base, "problema": FORA_VARIANTE}
    try:
        inicial = jogo.board()
    except ValueError:
        return {**base, "problema": FORA_POSICAO}
    if type(inicial) is not chess.Board or inicial.chess960 or not inicial.is_valid():
        return {**base, "problema": FORA_POSICAO}
    base["fen_inicial"] = inicial.fen()
    board = inicial.copy()
    lances = []
    for lance in jogo.mainline_moves():
        if not board.is_legal(lance):
            break
        lances.append({"uci": lance.uci(), "san": board.san(lance)})
        board.push(lance)
    base["lances"] = lances
    if jogo.errors:
        # O python-chess para de ler a linha no primeiro lance que não entende ou que as regras não deixam
        base["problema"] = FORA_LANCE_ILEGAL
        base["aviso"] = (f"Um lance do PGN não vale pelas regras (ou não foi entendido) depois de {len(lances)} "
                         f"meio{'s' if len(lances) != 1 else ''}-lance{'s' if len(lances) != 1 else ''}; "
                         "a partida foi aberta até ali.")
    elif len(lances) < MINIMO_LANCES:
        base["problema"] = FORA_SEM_LANCES
    elif base["resultado"] not in RESULTADOS:
        base["problema"] = FORA_SEM_RESULTADO
    return base


CABECALHO_DEPOIS_DE_LANCES = re.compile(r'(?m)^((?!\[)[^\n]*\S[^\n]*)\n(?=\[[A-Za-z0-9_]+\s+")')


def _separar_partidas(texto: str) -> str:
    """Um PGN colado às vezes vem sem a linha em branco entre o fim de uma partida e os cabeçalhos da seguinte;
    sem ela o python-chess engole os cabeçalhos da segunda. Também tira o BOM e o "\\r" do Windows."""
    texto = texto.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    return CABECALHO_DEPOIS_DE_LANCES.sub(lambda m: m.group(1) + "\n\n", texto)


def _tem_conteudo(jogo: chess.pgn.Game) -> bool:
    """Um "jogo" sem lances e sem nenhum cabeçalho de verdade é só texto solto (o python-chess lê qualquer coisa)."""
    if next(iter(jogo.mainline_moves()), None) is not None:
        return True
    vazios = {"?", "", "*", "????.??.??"}
    return any(valor.strip() not in vazios for valor in jogo.headers.values())


def ler_texto(texto: str, maximo: int = MAXIMO_PARTIDAS) -> dict:
    """Todas as partidas de um texto PGN (até `maximo`). `mais` = o texto tinha mais partidas que o máximo."""
    if len(texto) > MAXIMO_TEXTO:
        raise ErroPgn("O arquivo é grande demais (mais de 5 MB). Divida-o em arquivos menores.", 413)
    fluxo = io.StringIO(_separar_partidas(texto))
    partidas, mais = [], False
    while True:
        try:
            jogo = chess.pgn.read_game(fluxo)
        except (ValueError, IndexError, UnicodeError):
            log.warning("PGN ilegível depois de %d partidas", len(partidas))
            break
        if jogo is None:
            break
        if len(partidas) >= maximo:
            mais = True
            break
        if not _tem_conteudo(jogo):
            continue
        partidas.append(ler_partida(jogo))
        partidas[-1]["texto"] = str(jogo)
    if not partidas:
        raise ErroPgn("Não achei nenhuma partida nesse texto. Um PGN tem os lances com as letras em inglês, como "
                      "\"1. e4 e5 2. Nf3 Nc6\" (N = cavalo, B = bispo, R = torre, Q = dama, K = rei), e "
                      "de preferência cabeçalhos como [White \"…\"].")
    return {"partidas": partidas, "mais": mais}


def publico(partida: dict, indice: int) -> dict:
    """Para a tela do Tabuleiro de análise (sem o texto inteiro)."""
    cab = partida["cabecalho"]
    return {"indice": indice, "brancas": cab.get("White", ""), "pretas": cab.get("Black", ""),
            "evento": cab.get("Event", ""), "data": cab.get("Date", ""), "resultado": partida["resultado"],
            "fen_inicial": partida["fen_inicial"], "lances": partida["lances"], "variantes": partida["variantes"],
            "aviso": partida["aviso"],
            "problema": partida["problema"] if partida["problema"] in (FORA_VARIANTE, FORA_POSICAO) else None}


# ---- Importar para Minhas partidas ------------------------------------------------------------------

def _data(cab: dict) -> str | None:
    """"2024.03.15" (com ?? nas partes que faltam) → "2024-03-15T12:00:00" (hora do UTCTime/Time, se houver)."""
    m = re.match(r"^\s*(\d{4})[.\-/](\d{2}|\?\?)[.\-/](\d{2}|\?\?)", cab.get("Date") or cab.get("UTCDate") or "")
    if not m:
        return None
    ano, mes, dia = m.group(1), m.group(2), m.group(3)
    mes = mes if mes.isdigit() and 1 <= int(mes) <= 12 else "01"
    dia = dia if dia.isdigit() and 1 <= int(dia) <= 31 else "01"
    hora = re.match(r"^\s*(\d{2}):(\d{2}):(\d{2})", cab.get("Time") or cab.get("UTCTime") or "")
    hms = ":".join(hora.groups()) if hora else "12:00:00"
    try:
        return datetime.fromisoformat(f"{ano}-{mes}-{dia}T{hms}").isoformat(timespec="seconds")
    except ValueError:
        return f"{ano}-{mes}-01T12:00:00"


def _controle(texto: str | None) -> tuple[int | None, int | None]:
    m = re.match(r"^\s*(\d+)(?:\+(\d+))?\s*$", texto or "")
    if not m or int(m.group(1)) <= 0:
        return None, None
    return int(m.group(1)), int(m.group(2) or 0)


def _rating(texto: str | None) -> int | None:
    return int(texto) if texto and texto.strip().isdigit() and 0 < int(texto) < 4000 else None


def _normalizar_nome(nome: str) -> str:
    return re.sub(r"[\s,.]+", " ", nome or "").strip().casefold()


def _motivo(final: chess.Board, resultado: str, cab: dict) -> str | None:
    """Como a partida terminou: pelas regras na posição final; senão, pela tag Termination (só o tempo e o
    abandono são claros); senão, nada (um PGN não diz se foi desistência)."""
    fim = fim_pelas_regras(final)
    if fim:
        return fim[1]
    termino = (cab.get("Termination") or "").strip().lower()
    if "time" in termino:
        return "tempo"
    if "abandon" in termino:
        return "abandono"
    if resultado == "1/2-1/2":
        return "empate combinado"
    return None


def impressao_digital(partida: dict) -> str:
    """O id_externo de uma partida de arquivo: a mesma partida dá sempre o mesmo número."""
    cab = partida["cabecalho"]
    partes = [partida["fen_inicial"], " ".join(l["uci"] for l in partida["lances"]), partida["resultado"],
              _normalizar_nome(cab.get("White", "")), _normalizar_nome(cab.get("Black", "")),
              (cab.get("Date") or "").strip()]
    return hashlib.sha1("|".join(partes).encode("utf-8")).hexdigest()[:24]


def registro(partida: dict, dono: str, nome: str = "") -> tuple[dict, bool]:
    """O registro para `Partidas.gravar_importada` e se o nome do usuário foi achado (dono = "meu").
    dono = "meu": a cor é a do lado com o nome `nome`; sem ele, a partida fica como de outras pessoas.
    dono = "outros": `de_outros` = 1, as brancas no lugar do "jogador" (a revisão mostra do lado delas)."""
    cab = partida["cabecalho"]
    brancas, pretas = cab.get("White", "").strip(), cab.get("Black", "").strip()
    cor = None
    if dono == "meu" and _normalizar_nome(nome):
        alvo = _normalizar_nome(nome)
        lados = [c for c, n in ((chess.WHITE, brancas), (chess.BLACK, pretas)) if _normalizar_nome(n) == alvo]
        cor = lados[0] if len(lados) == 1 else None
    de_outros = cor is None
    cor = chess.WHITE if cor is None else cor
    eu, outro = (brancas, pretas) if cor == chess.WHITE else (pretas, brancas)
    rating_eu, rating_outro = ((cab.get("WhiteElo"), cab.get("BlackElo")) if cor == chess.WHITE
                               else (cab.get("BlackElo"), cab.get("WhiteElo")))
    inicial = chess.Board(partida["fen_inicial"])
    final = inicial.copy()
    for lance in partida["lances"]:
        final.push_uci(lance["uci"])
    base, incremento = _controle(cab.get("TimeControl"))
    quando = _data(cab) or agora_texto()
    dados = {
        "origem": "pgn",
        "id_externo": impressao_digital(partida),
        "iniciada_em": quando,
        "terminada_em": quando,
        "cor_jogador": NOME_COR[cor],
        "tempo_base_s": base,
        "incremento_s": incremento,
        "resultado": partida["resultado"],
        "motivo_fim": _motivo(final, partida["resultado"], cab),
        "fen_inicial": partida["fen_inicial"],
        "pgn": partida["texto"].strip() + "\n",
        "lances": len(partida["lances"]),
        "adversario": (outro or ("Pretas" if cor == chess.WHITE else "Brancas"))[:80],
        "adversario_rating": _rating(rating_outro),
        "jogador_rating": _rating(rating_eu),
        "conta": (eu or ("Brancas" if cor == chess.WHITE else "Pretas"))[:80],
        "link": None,
        "ritmo": None,
        "de_outros": int(de_outros),
    }
    return dados, dono == "meu" and not de_outros


def importar(partidas: Partidas, texto: str, dono: str = "outros", nome: str = "") -> dict:
    """Importa as partidas de um texto PGN. Devolve o resumo para a tela e os ids novos."""
    if dono not in ("meu", "outros"):
        raise ErroPgn("Escolha de quem são as partidas.")
    if dono == "meu" and not _normalizar_nome(nome):
        raise ErroPgn("Escreva o seu nome como ele aparece no PGN (nas tags White e Black).")
    lido = ler_texto(texto)
    novas, repetidas, sem_nome = [], 0, 0
    fora: dict[str, int] = {}
    for partida in lido["partidas"]:
        if partida["problema"]:
            fora[partida["problema"]] = fora.get(partida["problema"], 0) + 1
            continue
        dados, achou = registro(partida, dono, nome)
        partida_id = partidas.gravar_importada(dados)
        if partida_id is None:
            repetidas += 1
            continue
        novas.append(partida_id)
        if dono == "meu" and not achou:
            sem_nome += 1
    log.info("PGN importado: %d novas, %d repetidas, %d de fora", len(novas), repetidas, sum(fora.values()))
    return {"lidas": len(lido["partidas"]), "novas": len(novas), "ids": novas, "repetidas": repetidas,
            "fora": fora, "sem_nome": sem_nome, "mais": lido["mais"], "maximo": MAXIMO_PARTIDAS}


# ---- Salvar um arquivo .pgn ------------------------------------------------------------------------

def nome_seguro(texto: str) -> str:
    """Um pedaço de nome de arquivo sem caracteres que o Windows recusa."""
    limpo = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", texto or "")
    limpo = re.sub(r"\s+", " ", limpo).strip(" .")
    return limpo[:100].rstrip(" .") or "partida"


def salvar(texto: str, nome: str, pasta: Path) -> Path:
    """Grava `texto` em `pasta/nome.pgn` (com " (2)", " (3)"… se já existir). Devolve o caminho."""
    pasta.mkdir(parents=True, exist_ok=True)
    base = nome_seguro(nome)
    arquivo = pasta / f"{base}.pgn"
    n = 2
    while arquivo.exists():
        arquivo = pasta / f"{base} ({n}).pgn"
        n += 1
    temporario = arquivo.with_name(arquivo.name + ".tmp")
    temporario.write_text(texto.strip() + "\n", encoding="utf-8")
    temporario.replace(arquivo)
    return arquivo


def conferir_texto(texto: str) -> str:
    """O PGN mandado pela tela para salvar (o do Tabuleiro de análise), conferido: tem de ter uma partida
    que o python-chess lê. Devolve o texto normalizado pelo python-chess."""
    lido = ler_texto(texto, maximo=1)
    return lido["partidas"][0]["texto"]
