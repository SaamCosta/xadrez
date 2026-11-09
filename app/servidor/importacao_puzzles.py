"""Importação do banco de puzzles do Lichess (subfase 3.1).

Etapas:
1. **Baixar** `lichess_db_puzzle.csv.zst` (licença CC0) para `dados/downloads/`, em streaming e com
   progresso. O arquivo é gravado como `.parcial` e só ganha o nome final quando chega inteiro; se a
   conexão cair (ou a importação for cancelada), a próxima vez continua de onde parou (cabeçalho Range).
2. **Selecionar**: lê o arquivo compactado em streaming (zstandard, sem descompactar em disco) e escolhe
   cerca de 100 mil puzzles de boa qualidade, estratificados por faixa de rating e por tema (`Selecao`).
3. **Gravar** em `puzzles.db.tmp` e trocar o `puzzles.db` antigo só no fim (nunca fica um banco pela
   metade). Depois apaga o arquivo baixado.

Usado pelo app (`ImportadorPuzzles`, numa thread, com progresso e cancelamento) e pelo script
`ferramentas/importar_puzzles.py`.
"""

from __future__ import annotations

import csv
import hashlib
import heapq
import io
import json
import logging
import os
import shutil
import sqlite3
import threading
import time
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from datetime import datetime
from pathlib import Path

import chess
import httpx
import zstandard

from .puzzles import ESQUEMA, FAIXAS, INDICES, VERSAO_FORMATO, indice_da_faixa
from .temas import TEMAS, e_descritivo

log = logging.getLogger(__name__)

URL_PUZZLES = "https://database.lichess.org/lichess_db_puzzle.csv.zst"
NOME_ARQUIVO = "lichess_db_puzzle.csv.zst"
TAMANHO_APROXIMADO_MB = 300  # conferido em nov/2026: 309.751.173 bytes
COLUNAS = ("PuzzleId", "FEN", "Moves", "Rating", "RatingDeviation", "Popularity", "NbPlays", "Themes",
           "GameUrl", "OpeningTags")

# ---- Critérios da seleção (ajustáveis) -----------------------------------------------------------
TOTAL_ALVO = 100_000
# Peso de cada faixa de rating (400–599, 600–799, …, 2400–2599): mais material para quem está começando
PESOS_FAIXAS = (11, 12, 12, 12, 11, 10, 9, 8, 6, 5, 4)
# Qualidade: bem votado, jogado muitas vezes (rating confiável) e com rating estável
POPULARIDADE_MINIMA = 80
JOGADAS_MINIMAS = 300
DESVIO_MAXIMO = 90
# Cota mínima de cada tema em cada faixa (fração do alvo da faixa). Os temas básicos têm cotas maiores;
# os outros temas de tática, mate e final ficam com COTA_MINIMA; os descritivos (tamanho, fase, origem,
# objetivo) não têm cota. O resto da faixa é preenchido por sorteio entre todos os candidatos.
COTAS_TEMAS = {
    "mateIn1": 0.10, "mateIn2": 0.10, "fork": 0.10, "hangingPiece": 0.08, "endgame": 0.08, "pin": 0.07,
    "discoveredAttack": 0.06, "skewer": 0.05, "backRankMate": 0.05, "mateIn3": 0.03, "trappedPiece": 0.03,
    "doubleCheck": 0.02, "promotion": 0.02, "attraction": 0.02, "deflection": 0.02, "capturingDefender": 0.02,
    "exposedKing": 0.01, "pawnEndgame": 0.01, "rookEndgame": 0.01,
}
COTA_MINIMA = 0.002
SEMENTE = b"xadrez-puzzles"  # o sorteio é repetível: o mesmo arquivo dá a mesma seleção

FOLGA_DISCO = 150 * 2**20  # além do download: o banco (~50 MB) e margem
USER_AGENT = "Xadrez (app local de estudo de xadrez)"

Progresso = Callable[[dict], None]


class ImportacaoCancelada(Exception):
    pass


class ErroImportacao(Exception):
    """Erro com mensagem amigável, para mostrar ao usuário."""


def _conferir(cancelar: threading.Event | None) -> None:
    if cancelar is not None and cancelar.is_set():
        raise ImportacaoCancelada()


def _nada(_: dict) -> None:
    pass


# ---- 1. Download --------------------------------------------------------------------------------

def _ler_meta(arquivo: Path) -> dict:
    try:
        return json.loads(arquivo.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _gravar_meta(arquivo: Path, meta: dict) -> None:
    arquivo.write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")


def caminhos_download(pasta: Path) -> dict[str, Path]:
    final = pasta / NOME_ARQUIVO
    return {"final": final, "parcial": pasta / (NOME_ARQUIVO + ".parcial"), "meta": pasta / (NOME_ARQUIVO + ".json")}


def baixar(pasta: Path, url: str = URL_PUZZLES, cliente: httpx.Client | None = None,
           progresso: Progresso = _nada, cancelar: threading.Event | None = None) -> Path:
    """Baixa o arquivo para `pasta` e devolve o caminho. Continua um download interrompido."""
    pasta.mkdir(parents=True, exist_ok=True)
    arquivos = caminhos_download(pasta)
    meta = _ler_meta(arquivos["meta"])
    if arquivos["final"].is_file() and meta.get("completo") and meta.get("url") == url:
        log.info("Usando o arquivo de puzzles já baixado (%s)", arquivos["final"])
        return arquivos["final"]

    proprio = cliente is None
    cliente = cliente or httpx.Client(follow_redirects=True, timeout=httpx.Timeout(30, read=60),
                                      headers={"User-Agent": USER_AGENT})
    try:
        for _ in range(2):  # a 2ª volta só acontece se o servidor recusar a retomada (416)
            if _baixar_uma_vez(cliente, url, arquivos, progresso, cancelar):
                break
        else:
            raise ErroImportacao("O site do Lichess recusou a retomada do download. Tente de novo.")
    except httpx.HTTPStatusError as erro:
        log.warning("Download dos puzzles: HTTP %s", erro.response.status_code)
        raise ErroImportacao(f"O site do Lichess respondeu com um erro ({erro.response.status_code}). "
                             "Tente de novo mais tarde.") from erro
    except httpx.HTTPError as erro:
        log.warning("Download dos puzzles interrompido: %r", erro)
        ja = arquivos["parcial"].stat().st_size if arquivos["parcial"].exists() else 0
        guardado = (f" Os {ja / 2**20:.0f} MB já baixados ficam guardados: a próxima tentativa continua "
                    "de onde parou.") if ja else ""
        raise ErroImportacao("Não foi possível baixar os puzzles: sem conexão com a internet, ou a conexão "
                             f"caiu.{guardado}") from erro
    finally:
        if proprio:
            cliente.close()
    return arquivos["final"]


def _baixar_uma_vez(cliente: httpx.Client, url: str, arquivos: dict[str, Path], progresso: Progresso,
                    cancelar: threading.Event | None) -> bool:
    """Um pedido GET (do zero ou continuando o `.parcial`). Devolve False se for preciso recomeçar."""
    meta = _ler_meta(arquivos["meta"])
    parcial = arquivos["parcial"]
    inicio = parcial.stat().st_size if parcial.exists() and meta.get("url") == url else 0
    cabecalhos = {}
    if inicio:
        cabecalhos["Range"] = f"bytes={inicio}-"
        # If-Range: se o arquivo mudou no servidor, ele manda o arquivo novo inteiro (200)
        validador = meta.get("etag") or meta.get("last_modified")
        if validador:
            cabecalhos["If-Range"] = validador

    progresso({"etapa": "conectando", "feitos": 0, "total": 0})
    with cliente.stream("GET", url, headers=cabecalhos) as resposta:
        if resposta.status_code == 416:
            parcial.unlink(missing_ok=True)
            return False
        resposta.raise_for_status()
        if resposta.status_code == 206 and inicio:
            total = int(resposta.headers.get("content-range", "").rsplit("/", 1)[-1] or 0)
            modo = "ab"
        else:
            inicio = 0
            total = int(resposta.headers.get("content-length") or 0)
            modo = "wb"
        _conferir_espaco(parcial.parent, max(total - inicio, 0))
        _gravar_meta(arquivos["meta"], {"url": url, "etag": resposta.headers.get("etag"),
                                        "last_modified": resposta.headers.get("last-modified"),
                                        "total": total, "completo": False})
        if inicio:
            log.info("Continuando o download dos puzzles a partir de %.1f MB", inicio / 2**20)
        else:
            log.info("Baixando os puzzles do Lichess (%.1f MB)", total / 2**20)

        recebido = inicio
        comeco = time.monotonic()
        ultimo_aviso = 0.0
        with open(parcial, modo) as destino:
            for bloco in resposta.iter_bytes():  # sem tamanho fixo: nada fica retido se a conexão cair
                _conferir(cancelar)
                destino.write(bloco)
                recebido += len(bloco)
                agora = time.monotonic()
                if agora - ultimo_aviso >= 0.25:
                    ultimo_aviso = agora
                    velocidade = (recebido - inicio) / max(agora - comeco, 1e-6)
                    progresso({"etapa": "baixando", "feitos": recebido, "total": total,
                               "velocidade": round(velocidade)})

    if total and recebido != total:
        raise httpx.ReadError(f"download incompleto: {recebido} de {total} bytes")
    os.replace(parcial, arquivos["final"])
    meta = _ler_meta(arquivos["meta"])
    _gravar_meta(arquivos["meta"], {**meta, "total": recebido, "completo": True})
    progresso({"etapa": "baixando", "feitos": recebido, "total": recebido})
    log.info("Download dos puzzles concluído (%.1f MB)", recebido / 2**20)
    return True


def _conferir_espaco(pasta: Path, faltam: int) -> None:
    livre = shutil.disk_usage(pasta).free
    precisa = faltam + FOLGA_DISCO
    if livre < precisa:
        raise ErroImportacao(f"Falta espaço no disco: são precisos uns {precisa / 2**20:.0f} MB livres "
                             f"e há {livre / 2**20:.0f} MB.")


def apagar_download(pasta: Path) -> None:
    for arquivo in caminhos_download(pasta).values():
        arquivo.unlink(missing_ok=True)


# ---- 2. Leitura e seleção -----------------------------------------------------------------------

def ler_linhas(arquivo: Path, progresso: Progresso = _nada,
               cancelar: threading.Event | None = None) -> Iterator[dict]:
    """Lê o CSV (compactado com zstd, ou um .csv comum) em streaming e devolve cada linha como dicionário
    com as colunas de `COLUNAS`. O progresso é medido pelos bytes do arquivo já lidos."""
    tamanho = max(arquivo.stat().st_size, 1)
    with open(arquivo, "rb") as bruto:
        if arquivo.suffix == ".zst":
            leitor = zstandard.ZstdDecompressor(max_window_size=2**31).stream_reader(bruto)
        else:
            leitor = bruto
        texto = io.TextIOWrapper(leitor, encoding="utf-8", newline="")
        linhas = csv.reader(texto)
        try:
            cabecalho = next(linhas)
        except (StopIteration, zstandard.ZstdError, UnicodeDecodeError) as erro:
            raise ErroImportacao("O arquivo de puzzles está vazio ou corrompido. Tente baixar de novo.") from erro
        faltam = [coluna for coluna in COLUNAS if coluna not in cabecalho]
        if faltam:
            raise ErroImportacao("O formato do arquivo do Lichess mudou (faltam as colunas "
                                 f"{', '.join(faltam)}). O app precisa ser atualizado.")
        posicoes = [cabecalho.index(coluna) for coluna in COLUNAS]
        maior = max(posicoes)
        lidas = 0
        try:
            for campos in linhas:
                lidas += 1
                if lidas % 20_000 == 0:
                    _conferir(cancelar)
                    progresso({"etapa": "selecionando", "feitos": bruto.tell(), "total": tamanho, "linhas": lidas})
                if len(campos) <= maior:
                    continue
                yield dict(zip(COLUNAS, (campos[p] for p in posicoes)))
        except (zstandard.ZstdError, UnicodeDecodeError, csv.Error) as erro:
            raise ErroImportacao("O arquivo de puzzles está corrompido. Tente baixar de novo.") from erro
        progresso({"etapa": "selecionando", "feitos": tamanho, "total": tamanho, "linhas": lidas})


def _distribuir(total: int, pesos: Iterable[int]) -> list[int]:
    """Divide `total` proporcionalmente aos pesos (maiores restos), somando exatamente `total`."""
    pesos = list(pesos)
    soma = sum(pesos)
    partes = [total * peso // soma for peso in pesos]
    restos = sorted(range(len(pesos)), key=lambda i: -(total * pesos[i] % soma))
    for i in restos[: total - sum(partes)]:
        partes[i] += 1
    return partes


def cota_do_tema(tema: str) -> float:
    if tema in COTAS_TEMAS:
        return COTAS_TEMAS[tema]
    return 0.0 if e_descritivo(tema) else COTA_MINIMA


class Selecao:
    """Escolhe os puzzles numa só passada pelo arquivo, sem guardar milhões de linhas na memória.

    Cada candidato recebe um número pseudoaleatório fixo (hash do id). Em cada faixa de rating:
    - para cada tema com cota, ficam os `cota` candidatos com os menores números (um heap limitado);
    - e, separado, os `alvo` candidatos com os menores números entre todos.
    No fim, a faixa leva a união das cotas dos temas e completa o alvo com o sorteio geral. É uma
    amostra aleatória e repetível, com um mínimo garantido de cada tema em cada faixa.
    """

    def __init__(self, total: int = TOTAL_ALVO, pesos: Iterable[int] = PESOS_FAIXAS, semente: bytes = SEMENTE):
        self.alvos = _distribuir(total, pesos)
        if len(self.alvos) != len(FAIXAS):
            raise ValueError("Um peso para cada faixa de rating")
        self.semente = semente
        self._gerais: list[list] = [[] for _ in FAIXAS]
        self._por_tema: dict[tuple[int, str], list] = {}
        self._cotas: dict[tuple[int, str], int] = {}
        self.lidas = 0
        self.candidatos = 0
        self.temas_vistos: Counter = Counter()

    def _cota(self, faixa: int, tema: str) -> int:
        chave = (faixa, tema)
        if chave not in self._cotas:
            self._cotas[chave] = round(cota_do_tema(tema) * self.alvos[faixa])
        return self._cotas[chave]

    @staticmethod
    def _por(heap: list, limite: int, item: tuple) -> None:
        # heap de máximo pelo número sorteado (guardado negativo): fica com os `limite` menores
        if len(heap) < limite:
            heapq.heappush(heap, item)
        elif item[0] > heap[0][0]:
            heapq.heapreplace(heap, item)

    def considerar(self, linha: dict) -> bool:
        """Avalia uma linha do CSV. Devolve True se ela passou nos critérios de qualidade."""
        self.lidas += 1
        try:
            rating = int(linha["Rating"])
            desvio = int(linha["RatingDeviation"])
            popularidade = int(linha["Popularity"])
            jogadas = int(linha["NbPlays"])
        except ValueError:
            return False
        faixa = indice_da_faixa(rating)
        temas = linha["Themes"].split()
        self.temas_vistos.update(temas)
        if (faixa is None or popularidade < POPULARIDADE_MINIMA or jogadas < JOGADAS_MINIMAS
                or desvio > DESVIO_MAXIMO or len(linha["Moves"].split()) < 2):
            return False
        self.candidatos += 1
        id_ = linha["PuzzleId"]
        numero = int.from_bytes(hashlib.blake2b(id_.encode(), digest_size=8, key=self.semente).digest(), "big")
        item = (-numero, id_, "\x1f".join(linha[coluna] for coluna in COLUNAS))
        self._por(self._gerais[faixa], self.alvos[faixa], item)
        for tema in temas:
            cota = self._cota(faixa, tema)
            if cota:
                self._por(self._por_tema.setdefault((faixa, tema), []), cota, item)
        return True

    def escolhidos(self) -> list[dict]:
        """Os puzzles escolhidos (linhas do CSV), faixa por faixa."""
        resultado = []
        for faixa, alvo in enumerate(self.alvos):
            unidos: dict[str, tuple] = {}
            for (f, _tema), heap in self._por_tema.items():
                if f == faixa:
                    for item in heap:
                        unidos[item[1]] = item
            itens = sorted(unidos.values(), reverse=True)[:alvo]  # menores números primeiro
            ja = {item[1] for item in itens}
            for item in sorted(self._gerais[faixa], reverse=True):
                if len(itens) >= alvo:
                    break
                if item[1] not in ja:
                    itens.append(item)
                    ja.add(item[1])
            resultado.extend(dict(zip(COLUNAS, item[2].split("\x1f"))) for item in itens)
        return resultado


def preparar_puzzle(linha: dict) -> dict | None:
    """Converte uma linha do Lichess para o formato do banco, já depois do lance do adversário.
    Devolve None se a posição ou os lances forem inválidos."""
    lances = linha["Moves"].split()
    if len(lances) < 2 or len(lances) % 2:
        return None  # o lance do adversário + a solução, que sempre termina num lance do jogador
    try:
        tabuleiro = chess.Board(linha["FEN"])
        fen_antes = tabuleiro.fen()
        for uci in lances:
            lance = chess.Move.from_uci(uci)
            if not tabuleiro.is_legal(lance):
                return None
            tabuleiro.push(lance)
            if len(tabuleiro.move_stack) == 1:
                fen = tabuleiro.fen()
                cor = "brancas" if tabuleiro.turn == chess.WHITE else "pretas"
    except ValueError:
        return None
    return {
        "id": linha["PuzzleId"],
        "fen": fen,
        "solucao": " ".join(lances[1:]),
        "fen_antes": fen_antes,
        "lance_adversario": lances[0],
        "cor": cor,
        "lances_jogador": len(lances) // 2,
        "rating": int(linha["Rating"]),
        "rating_desvio": int(linha["RatingDeviation"]),
        "popularidade": int(linha["Popularity"]),
        "jogadas": int(linha["NbPlays"]),
        "temas": " ".join(linha["Themes"].split()),
        "url_partida": linha["GameUrl"] or None,
        "aberturas": " ".join(linha["OpeningTags"].split()) or None,
    }


# ---- 3. Gravação --------------------------------------------------------------------------------

CAMPOS_PUZZLE = ("id", "fen", "solucao", "fen_antes", "lance_adversario", "cor", "lances_jogador", "rating",
                 "rating_desvio", "popularidade", "jogadas", "temas", "url_partida", "aberturas")


def gravar_banco(linhas: list[dict], destino: Path, info: dict, progresso: Progresso = _nada,
                 cancelar: threading.Event | None = None) -> dict:
    """Grava os puzzles em `destino` (via arquivo temporário). Devolve as contagens."""
    temporario = destino.with_name(destino.name + ".tmp")
    for sobra in (temporario, temporario.with_name(temporario.name + "-journal")):
        sobra.unlink(missing_ok=True)
    destino.parent.mkdir(parents=True, exist_ok=True)
    gravados = invalidos = 0
    conexao = sqlite3.connect(temporario)
    try:
        conexao.execute("PRAGMA journal_mode = OFF")  # é um arquivo novo; se falhar, é apagado
        conexao.execute("PRAGMA synchronous = OFF")
        conexao.executescript(ESQUEMA)
        sql_puzzle = f"INSERT INTO puzzles ({', '.join(CAMPOS_PUZZLE)}) VALUES ({', '.join('?' * len(CAMPOS_PUZZLE))})"
        for numero, linha in enumerate(linhas, 1):
            if numero % 500 == 0:
                _conferir(cancelar)
                progresso({"etapa": "gravando", "feitos": numero, "total": len(linhas)})
            puzzle = preparar_puzzle(linha)
            if puzzle is None:
                invalidos += 1
                continue
            conexao.execute(sql_puzzle, [puzzle[campo] for campo in CAMPOS_PUZZLE])
            conexao.executemany("INSERT OR IGNORE INTO puzzles_temas (tema, rating, puzzle_id) VALUES (?, ?, ?)",
                                [(tema, puzzle["rating"], puzzle["id"]) for tema in puzzle["temas"].split()])
            gravados += 1
        conexao.executescript(INDICES)
        info = {**info, "total": str(gravados), "importado_em": datetime.now().isoformat(timespec="seconds")}
        conexao.executemany("INSERT INTO info (chave, valor) VALUES (?, ?)", list(info.items()))
        conexao.execute(f"PRAGMA user_version = {VERSAO_FORMATO}")
        conexao.commit()
        conexao.execute("ANALYZE")
        conexao.commit()
    except BaseException:
        conexao.close()
        temporario.unlink(missing_ok=True)
        raise
    conexao.close()
    progresso({"etapa": "gravando", "feitos": len(linhas), "total": len(linhas)})
    _trocar(temporario, destino)
    if invalidos:
        log.warning("%d puzzles com posição ou lances inválidos foram ignorados", invalidos)
    return {"gravados": gravados, "invalidos": invalidos}


def _trocar(temporario: Path, destino: Path) -> None:
    # No Windows a troca falha se o banco antigo estiver aberto; uma leitura dura pouco, então tenta de novo
    for tentativa in range(20):
        try:
            os.replace(temporario, destino)
            return
        except PermissionError:
            time.sleep(0.25)
    temporario.unlink(missing_ok=True)
    raise ErroImportacao("O banco de puzzles antigo está em uso e não pôde ser trocado. Feche o app e "
                         "tente de novo.")


# ---- Tudo junto ---------------------------------------------------------------------------------

def importar(dados: Path, arquivo: Path | None = None, url: str = URL_PUZZLES, total: int = TOTAL_ALVO,
             cliente: httpx.Client | None = None, progresso: Progresso = _nada,
             cancelar: threading.Event | None = None, manter_download: bool = False) -> dict:
    """Baixa (se `arquivo` não for dado), seleciona e grava `dados/puzzles.db`. Devolve um resumo.

    O arquivo baixado é apagado no fim, a menos que `manter_download`. Um `arquivo` dado nunca é apagado."""
    pasta_download = dados / "downloads"
    baixado = arquivo is None
    if baixado:
        arquivo = baixar(pasta_download, url, cliente, progresso, cancelar)
    inicio = time.monotonic()
    selecao = Selecao(total)
    for linha in ler_linhas(arquivo, progresso, cancelar):
        selecao.considerar(linha)
    escolhidos = selecao.escolhidos()
    if not escolhidos:
        raise ErroImportacao("Nenhum puzzle do arquivo passou nos critérios de qualidade.")
    desconhecidos = sorted(t for t in selecao.temas_vistos if t not in TEMAS)
    if desconhecidos:
        log.warning("Temas sem tradução (aparecem com o nome original): %s", ", ".join(desconhecidos))
    log.info("Puzzles lidos: %d; candidatos: %d; escolhidos: %d (%.0f s)", selecao.lidas, selecao.candidatos,
             len(escolhidos), time.monotonic() - inicio)
    meta = _ler_meta(caminhos_download(pasta_download)["meta"]) if baixado else {}
    info = {"fonte": url if baixado else str(arquivo), "versao_lichess": meta.get("last_modified") or "",
            "lidos": str(selecao.lidas), "candidatos": str(selecao.candidatos)}
    contagem = gravar_banco(escolhidos, dados / "puzzles.db", info, progresso, cancelar)
    if baixado and not manter_download:
        apagar_download(pasta_download)
    return {"lidos": selecao.lidas, "candidatos": selecao.candidatos, **contagem,
            "temas_desconhecidos": desconhecidos}


class ImportadorPuzzles:
    """Roda a importação numa thread, com progresso e cancelamento (usado pelas rotas da API)."""

    def __init__(self, dados: Path, url: str = URL_PUZZLES, total: int = TOTAL_ALVO,
                 cliente: Callable[[], httpx.Client] | None = None):
        self.dados = dados
        self.url = url
        self.total = total
        self.cliente = cliente  # fábrica de clientes HTTP (os testes usam um transporte falso)
        self._trava = threading.Lock()
        self._cancelar = threading.Event()
        self._thread: threading.Thread | None = None
        self._estado = {"estado": "nenhuma", "etapa": None, "feitos": 0, "total": 0, "mensagem": ""}

    def situacao(self) -> dict:
        with self._trava:
            return dict(self._estado)

    def rodando(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def iniciar(self) -> dict:
        with self._trava:
            if not self.rodando():
                self._cancelar.clear()
                self._estado = {"estado": "rodando", "etapa": "conectando", "feitos": 0, "total": 0, "mensagem": ""}
                self._thread = threading.Thread(target=self._trabalhar, name="importar-puzzles", daemon=True)
                self._thread.start()
            return dict(self._estado)

    def cancelar(self) -> dict:
        self._cancelar.set()
        return self.situacao()

    def encerrar(self) -> None:
        self._cancelar.set()
        if self._thread is not None:
            self._thread.join(timeout=10)

    def esperar(self, tempo: float | None = None) -> None:
        if self._thread is not None:
            self._thread.join(tempo)

    def _progresso(self, dados: dict) -> None:
        with self._trava:
            self._estado.update({"velocidade": None, "linhas": None, **dados})

    def _terminar(self, estado: str, mensagem: str, **extra) -> None:
        with self._trava:
            self._estado = {"estado": estado, "etapa": None, "feitos": 0, "total": 0, "mensagem": mensagem, **extra}

    def _trabalhar(self) -> None:
        log.info("Importação de puzzles iniciada")
        cliente = self.cliente() if self.cliente else None
        try:
            resultado = importar(self.dados, url=self.url, total=self.total, cliente=cliente,
                                 progresso=self._progresso, cancelar=self._cancelar)
        except ImportacaoCancelada:
            log.info("Importação de puzzles cancelada")
            self._terminar("cancelada", "Importação cancelada. O que já foi baixado fica guardado para a "
                                        "próxima vez.")
        except ErroImportacao as erro:
            log.warning("Importação de puzzles: %s", erro)
            self._terminar("erro", str(erro))
        except Exception:
            log.exception("Erro inesperado na importação de puzzles")
            self._terminar("erro", "Algo deu errado na importação. Os detalhes foram gravados no log.")
        else:
            log.info("Importação de puzzles concluída: %s", resultado)
            numero = f"{resultado['gravados']:,}".replace(",", ".")
            self._terminar("concluida", f"Pronto! {numero} puzzles importados.", resultado=resultado)
        finally:
            if cliente is not None:
                cliente.close()
