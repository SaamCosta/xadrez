"""Fichas de exercícios para imprimir (subfase 8.2).

Uma ficha é uma folha A4 com 1 a 12 diagramas numerados (6 a 12 quando vêm do banco de puzzles) e o gabarito numa
folha separada, com os lances em português. A origem é o banco de puzzles (tema, faixa de rating, quem joga e o
tamanho da resposta) ou as "Minhas posições" da 8.1 (uma pasta inteira ou escolhidas uma a uma).

**O código da ficha** (6 letras e números, sem I, L, O e U: "K7Q-2MX") é a semente do sorteio: `montar_itens`
com os mesmos parâmetros e o mesmo código dá sempre os mesmos exercícios, na mesma ordem (a ordem é o SHA-1 do
código com o id de cada puzzle, como o sorteio repetível da seleção dos puzzles da 3.1). Cada ficha gerada fica
gravada (tabela `fichas`, migração 12) com os exercícios e o gabarito como saíram: abrir pelo código depois mostra a
mesma ficha mesmo que o puzzles.db seja trocado por um download novo ou que uma posição seja editada ou apagada.

**A resposta de uma posição salva** vem da anotação (o professor escreve ali a solução, com as palavras dele) ou,
quando a anotação está vazia ou o professor pede, do Stockfish (a `Calculadora` do chat, 5.2: profundidade 14,
teto de 2,5 s) — o melhor lance e a continuação, em português, com a avaliação em palavras.
"""

import hashlib
import json
import logging
import os
import re
import secrets
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path

import chess

from . import puzzles
from .chat_professor import Calculadora
from .motor import MotorIndisponivel
from .notacao import san_para_pt
from .partidas import ErroPartida, Partidas, agora_texto
from .posicoes import Posicoes
from .tabuleiro_analise import avaliar
from .temas import TEMAS, e_descritivo, nome_do_tema

log = logging.getLogger(__name__)

# O alfabeto de Crockford: sem I, L, O e U (não se confundem com 1, 0 e V). Em duas partes: 32 letras e números
# seguidos têm cara de chave de API para a conferência do pacote (gerar_pacote.py)
ALFABETO = "0123456789" + "ABCDEFGHJKMNPQRSTVWXYZ"
TAM_CODIGO = 6
TROCAS_CODIGO = str.maketrans({"O": "0", "I": "1", "L": "1"})

MAX_TITULO = 80
MAX_TURMA = 60
MIN_PUZZLES, MAX_PUZZLES = 6, 12
MAX_DIAGRAMAS = 12
RATING_MIN, RATING_MAX = 400, 2600
LANCES_COMPUTADOR = 5          # meios-lances da linha do computador mostrados no gabarito
MAX_LISTA = 100                # fichas mostradas na lista "Fichas feitas"
TEMPO_PDF_S = 60

QUEM_JOGA = ("tanto_faz", "brancas", "pretas")
ORIENTACOES = ("quem_joga", "brancas", "como_salva")
RESPOSTAS = ("anotacao", "computador")


class ErroFicha(ErroPartida):
    pass


# ---- O código --------------------------------------------------------------------------------------

def normalizar_codigo(texto: str | None) -> str | None:
    """"k7q-2mx", "K7Q 2MX" e "K7Q2MX" são o mesmo código; O vira 0, I e L viram 1. None se não for um código."""
    limpo = re.sub(r"[\s\-_.]+", "", str(texto or "")).upper().translate(TROCAS_CODIGO)
    if len(limpo) != TAM_CODIGO or any(letra not in ALFABETO for letra in limpo):
        return None
    return limpo


def codigo_bonito(codigo: str) -> str:
    """Como o código aparece na folha e na tela: "K7Q-2MX"."""
    return f"{codigo[:3]}-{codigo[3:]}"


def novo_codigo(existe: Callable[[str], bool], sorteio=secrets) -> str:
    while True:
        codigo = "".join(sorteio.choice(ALFABETO) for _ in range(TAM_CODIGO))
        if not existe(codigo):
            return codigo


def _ordem(codigo: str, chave) -> str:
    """A posição de um puzzle (ou de uma posição salva) no sorteio da ficha: repetível pelo código."""
    return hashlib.sha1(f"{codigo}:{chave}".encode()).hexdigest()


# ---- Os parâmetros -------------------------------------------------------------------------------

def _texto(valor, maximo: int) -> str:
    return " ".join(str(valor or "").split())[:maximo]


def _inteiro(valor, padrao: int) -> int:
    try:
        return int(valor)
    except (TypeError, ValueError):
        return padrao


def validar_parametros(dados: dict) -> dict:
    """Os parâmetros da ficha, conferidos e completos (o que vai para `montar_itens` e fica gravado)."""
    origem = dados.get("origem")
    if origem not in ("puzzles", "posicoes"):
        raise ErroFicha("Escolha de onde vêm os exercícios: do banco de puzzles ou de Minhas posições.")
    orientacao = dados.get("orientacao") if dados.get("orientacao") in ORIENTACOES else "quem_joga"
    if orientacao == "como_salva" and origem != "posicoes":
        orientacao = "quem_joga"
    params: dict = {"origem": origem, "titulo": _texto(dados.get("titulo"), MAX_TITULO),
                    "turma": _texto(dados.get("turma"), MAX_TURMA), "orientacao": orientacao}
    if origem == "puzzles":
        tema = dados.get("tema") or None
        if tema is not None and (not isinstance(tema, str) or tema not in TEMAS or e_descritivo(tema)):
            raise ErroFicha("Esse tema não existe no banco de puzzles. Escolha outro na lista.")
        minimo = _inteiro(dados.get("rating_min"), 600)
        maximo = _inteiro(dados.get("rating_max"), 900)
        minimo, maximo = max(RATING_MIN, min(minimo, RATING_MAX)), max(RATING_MIN, min(maximo, RATING_MAX))
        if minimo > maximo:
            minimo, maximo = maximo, minimo
        quantidade = _inteiro(dados.get("quantidade"), 8)
        if not MIN_PUZZLES <= quantidade <= MAX_PUZZLES:
            raise ErroFicha(f"Uma ficha tem de {MIN_PUZZLES} a {MAX_PUZZLES} exercícios.")
        quem = dados.get("quem_joga") if dados.get("quem_joga") in QUEM_JOGA else "tanto_faz"
        max_lances = _inteiro(dados.get("max_lances"), 0)
        params.update({"tema": tema, "rating_min": minimo, "rating_max": maximo, "quantidade": quantidade,
                       "quem_joga": quem, "max_lances": max(0, min(max_lances, 5))})
        if not params["titulo"]:
            params["titulo"] = f"{nome_do_tema(tema)}: exercícios" if tema else "Exercícios de tática"
    else:
        ids = dados.get("ids")
        pasta = dados.get("pasta")
        if ids:
            if not isinstance(ids, list) or not all(isinstance(i, int) for i in ids):
                raise ErroFicha("Escolha as posições da ficha.")
            ids = list(dict.fromkeys(ids))  # sem repetir, na ordem em que foram escolhidas
            if len(ids) > MAX_DIAGRAMAS:
                raise ErroFicha(f"Uma ficha tem no máximo {MAX_DIAGRAMAS} posições: tire {len(ids) - MAX_DIAGRAMAS}.")
            params.update({"ids": ids, "pasta": None})
        elif isinstance(pasta, str):
            params.update({"ids": None, "pasta": _texto(pasta, 40)})
        else:
            raise ErroFicha("Escolha uma pasta de Minhas posições ou marque as posições da ficha.")
        params["resposta"] = dados.get("resposta") if dados.get("resposta") in RESPOSTAS else "anotacao"
        if not params["titulo"]:
            params["titulo"] = params["pasta"] or "Exercícios"
    return params


# ---- Os lances em português ------------------------------------------------------------------------

def lances_pt(board: chess.Board, lances: list[chess.Move]) -> list[dict]:
    """A linha em português, um item por meio-lance: {"numero": "17." | "17..." | "", "lance": "Dxh7#",
    "jogador": True para os lances de quem tem a vez na posição (os que o aluno precisa achar)}."""
    copia = board.copy(stack=False)
    vez = board.turn
    itens = []
    for indice, lance in enumerate(lances):
        if not copia.is_legal(lance):
            break
        if copia.turn == chess.WHITE:
            numero = f"{copia.fullmove_number}."
        else:
            numero = f"{copia.fullmove_number}..." if indice == 0 else ""
        itens.append({"numero": numero, "lance": san_para_pt(copia.san(lance)), "jogador": copia.turn == vez})
        copia.push(lance)
    return itens


def texto_da_linha(itens: list[dict]) -> str:
    """"17. Dxh7+ Rxh7 18. Th3#" (o mesmo que a folha mostra, sem o negrito)."""
    return " ".join(f"{i['numero']} {i['lance']}" if i["numero"] else i["lance"] for i in itens)


def _vez(board: chess.Board) -> str:
    return "brancas" if board.turn == chess.WHITE else "pretas"


def _de_baixo(vez: str, orientacao: str, salva: str = "brancas") -> str:
    if orientacao == "brancas":
        return "brancas"
    if orientacao == "como_salva":
        return salva
    return vez


# ---- Os exercícios ---------------------------------------------------------------------------------

def _consulta_puzzles(params: dict) -> tuple[str, list]:
    filtros, valores = [], []
    if params["tema"]:
        sql = ("SELECT p.id, p.url_partida FROM puzzles_temas t JOIN puzzles p ON p.id = t.puzzle_id"
               " WHERE t.tema = ? AND t.rating BETWEEN ? AND ?")
        valores += [params["tema"], params["rating_min"], params["rating_max"]]
    else:
        sql = "SELECT p.id, p.url_partida FROM puzzles p WHERE p.rating BETWEEN ? AND ?"
        valores += [params["rating_min"], params["rating_max"]]
    if params["quem_joga"] != "tanto_faz":
        filtros.append("p.cor = ?")
        valores.append(params["quem_joga"])
    if params["max_lances"]:
        filtros.append("p.lances_jogador <= ?")
        valores.append(params["max_lances"])
    return sql + "".join(f" AND {f}" for f in filtros), valores


def contar_puzzles(arquivo: Path, params: dict) -> int:
    if not puzzles.banco_valido(arquivo):
        return 0
    sql, valores = _consulta_puzzles(params)
    conexao = puzzles.conectar(arquivo)
    try:
        return conexao.execute(f"SELECT COUNT(*) FROM ({sql})", valores).fetchone()[0]
    finally:
        conexao.close()


def escolher_puzzles(arquivo: Path, params: dict, codigo: str) -> list[dict]:
    """Os puzzles da ficha: os que passam nos filtros, na ordem do sorteio pelo código, sem repetir puzzle e sem
    dois da mesma partida do Lichess (dois momentos da mesma partida dariam exercícios quase iguais)."""
    if not puzzles.banco_valido(arquivo):
        raise ErroFicha("O banco de puzzles ainda não foi baixado. Em Puzzles, aperte \"Baixar puzzles\" (ou use "
                        "Minhas posições).", 409)
    sql, valores = _consulta_puzzles(params)
    conexao = puzzles.conectar(arquivo)
    try:
        # Só o id e a partida de cada candidato (podem ser os 100 mil do banco); depois, só os escolhidos inteiros
        linhas = conexao.execute(sql, valores).fetchall()
        candidatos = sorted(linhas, key=lambda linha: _ordem(codigo, linha["id"]))
        escolhidos = _sem_repetir(candidatos, params["quantidade"])
        completos = {linha["id"]: linha for linha in conexao.execute(
            f"SELECT * FROM puzzles WHERE id IN ({', '.join('?' * len(escolhidos))})", escolhidos)} if escolhidos else {}
    finally:
        conexao.close()
    if len(escolhidos) < params["quantidade"]:
        quantos = len(escolhidos)
        raise ErroFicha(f"Com esses filtros só há {quantos} puzzle{'s' if quantos != 1 else ''} (a ficha pede "
                        f"{params['quantidade']}). Alargue a faixa de rating, escolha outro tema ou deixe "
                        "\"Quem joga\" e \"Tamanho da resposta\" em \"tanto faz\".")
    return [puzzles._puzzle(completos[puzzle_id]) for puzzle_id in escolhidos]


def _sem_repetir(candidatos: list, quantidade: int) -> list[str]:
    """Os ids, na ordem do sorteio, sem repetir puzzle nem partida do Lichess."""
    escolhidos, partidas_usadas, ids = [], set(), set()
    for linha in candidatos:
        partida = (linha["url_partida"] or "").split("#")[0]
        if linha["id"] in ids or (partida and partida in partidas_usadas):
            continue
        escolhidos.append(linha["id"])
        ids.add(linha["id"])
        if partida:
            partidas_usadas.add(partida)
        if len(escolhidos) == quantidade:
            break
    return escolhidos


def item_do_puzzle(puzzle: dict, orientacao: str) -> dict:
    board = chess.Board(puzzle["fen"])
    linha = lances_pt(board, [chess.Move.from_uci(u) for u in puzzle["solucao"]])
    temas = [nome_do_tema(t) for t in puzzle["temas"] if not e_descritivo(t)]
    vez = _vez(board)
    return {"fen": board.fen(), "vez": vez, "de_baixo": _de_baixo(vez, orientacao),
            "resposta": {"fonte": "banco", "linha": linha, "texto": texto_da_linha(linha)},
            "origem": {"tipo": "puzzle", "id": puzzle["id"], "rating": puzzle["rating"], "temas": temas}}


def posicoes_da_ficha(lista: list[dict], params: dict, codigo: str) -> list[dict]:
    """As posições escolhidas, na ordem escolhida; uma pasta com mais de 12 posições: 12 sorteadas pelo código,
    na ordem em que foram salvas."""
    if params["ids"]:
        por_id = {p["id"]: p for p in lista}
        faltam = [i for i in params["ids"] if i not in por_id]
        if faltam:
            raise ErroFicha("Uma das posições escolhidas não existe mais em Minhas posições. Escolha de novo.", 404)
        return [por_id[i] for i in params["ids"]]
    da_pasta = sorted((p for p in lista if p["pasta"] == params["pasta"]), key=lambda p: p["id"])
    if not da_pasta:
        raise ErroFicha("Essa pasta não tem nenhuma posição.")
    if len(da_pasta) > MAX_DIAGRAMAS:
        sorteadas = sorted(da_pasta, key=lambda p: _ordem(codigo, p["id"]))[:MAX_DIAGRAMAS]
        da_pasta = sorted(sorteadas, key=lambda p: p["id"])
    return da_pasta


def resposta_do_computador(calc: Calculadora, fen: str) -> dict:
    """O melhor lance do Stockfish e a continuação (até 5 meios-lances), com a avaliação em palavras."""
    board = chess.Board(fen)
    try:
        avaliado = avaliar(calc, fen)
    except MotorIndisponivel:
        raise ErroFicha("O computador (Stockfish) não respondeu, e uma posição sem anotação precisa dele para o "
                        "gabarito. Escreva a resposta na anotação da posição ou rode o instalar.bat.", 503) from None
    if avaliado.get("fim"):
        return {"fonte": "computador", "linha": [], "texto": avaliado["fim"], "avaliacao": None}
    if not avaliado.get("linhas"):
        return {"fonte": "computador", "linha": [], "texto": "O computador não achou um lance.", "avaliacao": None}
    principal = avaliado["linhas"][0]
    lances = [chess.Move.from_uci(u) for u in principal["uci"][:LANCES_COMPUTADOR]]
    linha = lances_pt(board, lances)
    return {"fonte": "computador", "linha": linha, "texto": texto_da_linha(linha),
            "avaliacao": principal["texto"]}


def item_da_posicao(posicao: dict, params: dict, calc: Calculadora) -> dict:
    board = chess.Board(posicao["fen"])
    anotacao = posicao["anotacao"].strip()
    if params["resposta"] == "anotacao" and anotacao:
        resposta = {"fonte": "anotacao", "linha": [], "texto": anotacao}
    else:
        resposta = resposta_do_computador(calc, posicao["fen"])
        resposta["sem_anotacao"] = params["resposta"] == "anotacao"
    vez = _vez(board)
    return {"fen": board.fen(), "vez": vez, "de_baixo": _de_baixo(vez, params["orientacao"], posicao["orientacao"]),
            "resposta": resposta,
            "origem": {"tipo": "posicao", "id": posicao["id"], "titulo": posicao["titulo"], "pasta": posicao["pasta"]}}


def montar_itens(params: dict, codigo: str, arquivo_puzzles: Path, posicoes: list[dict],
                 calc: Calculadora | None) -> list[dict]:
    """Os exercícios e o gabarito da ficha. Mesmos parâmetros + mesmo código = os mesmos exercícios."""
    if params["origem"] == "puzzles":
        return [item_do_puzzle(p, params["orientacao"]) for p in escolher_puzzles(arquivo_puzzles, params, codigo)]
    return [item_da_posicao(p, params, calc) for p in posicoes_da_ficha(posicoes, params, codigo)]


# ---- As fichas gravadas ----------------------------------------------------------------------------

def _publica(linha) -> dict:
    return {"codigo": linha["codigo"], "codigo_bonito": codigo_bonito(linha["codigo"]), "titulo": linha["titulo"],
            "turma": linha["turma"], "origem": linha["origem"], "parametros": json.loads(linha["parametros"]),
            "itens": json.loads(linha["itens"]), "criada_em": linha["criada_em"], "impressa_em": linha["impressa_em"]}


def descricao(params: dict) -> str:
    """Uma linha para a lista "Fichas feitas": "Garfo · rating 600–900 · 8 exercícios"."""
    if params["origem"] == "puzzles":
        partes = [nome_do_tema(params["tema"]) if params["tema"] else "Todos os temas",
                  f"rating {params['rating_min']}–{params['rating_max']}"]
        if params["quem_joga"] != "tanto_faz":
            partes.append(f"{params['quem_joga']} jogam")
        return " · ".join(partes)
    if params["ids"]:
        return "Minhas posições (escolhidas)"
    return f"Minhas posições: {params['pasta'] or 'sem pasta'}"


class Fichas:
    """As fichas geradas (tabela `fichas`), com a conexão compartilhada de `Partidas`."""

    def __init__(self, partidas: Partidas, arquivo_puzzles: Path, calc: Calculadora | None):
        self.partidas = partidas
        self.arquivo_puzzles = arquivo_puzzles
        self.calc = calc
        self.posicoes = Posicoes(partidas)

    def _existe(self, codigo: str) -> bool:
        return bool(self.partidas.consultar("SELECT 1 FROM fichas WHERE codigo = ?", (codigo,)))

    def gerar(self, dados: dict, substituir: str | None = None, codigo: str | None = None) -> dict:
        """Gera e grava uma ficha com um código novo (ou com `codigo`, se ainda não houver uma ficha com ele).
        `substituir`: o código da ficha que esta substitui ("Sortear outros exercícios"); ela é apagada se nunca
        foi impressa nem salva em PDF."""
        params = validar_parametros(dados)
        if codigo is not None:
            codigo = normalizar_codigo(codigo)
            if codigo is None:
                raise ErroFicha("O código tem 6 letras e números (por exemplo, K7Q-2MX).")
            if self._existe(codigo):
                raise ErroFicha(f"Já existe uma ficha com o código {codigo_bonito(codigo)}: abra-a pela lista.", 409)
        else:
            codigo = novo_codigo(self._existe)
        lista = self.posicoes.listar()["posicoes"] if params["origem"] == "posicoes" else []
        itens = montar_itens(params, codigo, self.arquivo_puzzles, lista, self.calc)
        self.partidas.executar(
            "INSERT INTO fichas (codigo, titulo, turma, origem, parametros, itens, criada_em)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (codigo, params["titulo"], params["turma"], params["origem"], json.dumps(params, ensure_ascii=False),
             json.dumps(itens, ensure_ascii=False), agora_texto()))
        anterior = normalizar_codigo(substituir) if substituir else None
        if anterior and anterior != codigo:
            self.partidas.executar("DELETE FROM fichas WHERE codigo = ? AND impressa_em IS NULL", (anterior,))
        log.info("Ficha gerada: %s, %d exercícios", params["origem"], len(itens))
        return self.obter(codigo)

    def obter(self, codigo: str) -> dict:
        normal = normalizar_codigo(codigo)
        linhas = self.partidas.consultar("SELECT * FROM fichas WHERE codigo = ?", (normal,)) if normal else []
        if not linhas:
            raise ErroFicha("Nenhuma ficha com esse código neste computador.", 404)
        return _publica(linhas[0])

    def listar(self) -> dict:
        linhas = self.partidas.consultar("SELECT * FROM fichas ORDER BY criada_em DESC, id DESC LIMIT ?", (MAX_LISTA,))
        total = self.partidas.consultar("SELECT COUNT(*) FROM fichas")[0][0]
        fichas = []
        for linha in linhas:
            params = json.loads(linha["parametros"])
            fichas.append({"codigo": linha["codigo"], "codigo_bonito": codigo_bonito(linha["codigo"]),
                           "titulo": linha["titulo"], "turma": linha["turma"], "origem": linha["origem"],
                           "descricao": descricao(params), "quantos": len(json.loads(linha["itens"])),
                           "criada_em": linha["criada_em"], "impressa_em": linha["impressa_em"]})
        return {"fichas": fichas, "total": total}

    def marcar_impressa(self, codigo: str) -> None:
        ficha = self.obter(codigo)
        self.partidas.executar("UPDATE fichas SET impressa_em = COALESCE(impressa_em, ?) WHERE codigo = ?",
                               (agora_texto(), ficha["codigo"]))

    def apagar(self, codigo: str) -> None:
        ficha = self.obter(codigo)
        self.partidas.executar("DELETE FROM fichas WHERE codigo = ?", (ficha["codigo"],))


# ---- O PDF -----------------------------------------------------------------------------------------

def nome_do_arquivo(ficha: dict, parte: str) -> str:
    from .arquivos_pgn import nome_seguro
    sufixo = " - gabarito" if parte == "gabarito" else ""
    return nome_seguro(f"Ficha {ficha['codigo_bonito']} - {ficha['titulo']}{sufixo}")


def caminho_livre(pasta: Path, base: str, extensao: str) -> Path:
    arquivo = pasta / f"{base}{extensao}"
    n = 2
    while arquivo.exists():
        arquivo = pasta / f"{base} ({n}){extensao}"
        n += 1
    return arquivo


def gerar_pdf(html: str, destino: Path, edge: str, tempo_limite: float = TEMPO_PDF_S) -> None:
    """Imprime a página em PDF pelo Edge sem janela (`--headless --print-to-pdf`), com um perfil temporário (não
    mexe no Edge do usuário, aberto ou não). A página é gravada num arquivo temporário: não depende do servidor."""
    with tempfile.TemporaryDirectory(prefix="xadrez-ficha-") as pasta:
        pagina = Path(pasta) / "ficha.html"
        pagina.write_text(html, encoding="utf-8")
        saida = Path(pasta) / "ficha.pdf"
        comando = [edge, "--headless", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                   "--disable-extensions", "--disable-sync", f"--user-data-dir={Path(pasta) / 'perfil'}",
                   "--no-pdf-header-footer", "--print-to-pdf-no-header", f"--print-to-pdf={saida}",
                   pagina.as_uri()]
        criacao = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        try:
            subprocess.run(comando, capture_output=True, timeout=tempo_limite, creationflags=criacao)
        except subprocess.TimeoutExpired:
            raise ErroFicha("O Edge demorou demais para criar o PDF. Tente de novo ou use \"Imprimir\" e escolha "
                            "\"Microsoft Print to PDF\".", 504) from None
        if not saida.is_file() or saida.stat().st_size < 500 or not saida.read_bytes().startswith(b"%PDF"):
            raise ErroFicha("O Edge não conseguiu criar o PDF. Use \"Imprimir\" e escolha \"Microsoft Print to "
                            "PDF\".", 500)
        destino.parent.mkdir(parents=True, exist_ok=True)
        temporario = destino.with_name(destino.name + ".tmp")
        temporario.write_bytes(saida.read_bytes())
        temporario.replace(destino)


def paginas_do_pdf(conteudo: bytes) -> int:
    """Quantas páginas tem um PDF (conta os objetos /Type /Page; serve para os PDFs do Chromium, sem compressão
    dos objetos de página)."""
    return len(re.findall(rb"/Type\s*/Page(?![a-zA-Z])", conteudo))
