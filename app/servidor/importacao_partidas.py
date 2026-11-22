"""Importar partidas do Lichess e do Chess.com (subfase 5.3).

Como funciona:
1. O usuário grava o nome de usuário de cada site nas Configurações (`config.json` → `importacao`).
2. "Importar novas partidas" busca, site por site e um pedido por vez (o Lichess pede um pedido por vez;
   o Chess.com, pedidos em série), as partidas terminadas desse usuário:
   - **Lichess:** `GET https://lichess.org/api/games/user/{usuario}` em NDJSON (uma partida por linha, com o
     PGN junto: `pgnInJson`). Na primeira vez vêm as `PRIMEIRA_VEZ` mais recentes; depois, só as criadas depois
     da última importada (`since`, em ordem crescente), no máximo `MAXIMO_POR_VEZ` por clique.
   - **Chess.com:** `GET https://api.chess.com/pub/player/{usuario}/games/archives` (a lista dos meses com
     partidas) e depois cada arquivo mensal. Na primeira vez, dos meses mais novos para os mais velhos até
     juntar `PRIMEIRA_VEZ`; depois, só os meses a partir da última importada e as partidas que terminaram
     depois dela.
3. Cada partida é conferida (`ler_partida_lichess` / `ler_partida_chesscom`): variantes (Chess960, Crazyhouse…),
   partidas que não terminaram (canceladas, abortadas), com menos de `MINIMO_LANCES` meios-lances, com uma
   posição inicial que não vale pelas regras normais ou com um PGN ilegível ficam de fora (contadas por motivo).
4. A partida entra em `partidas` com modo `importada`, a origem, o id do site (`id_externo`, com índice único:
   nada se repete), a cor, o resultado, o motivo do fim, o controle de tempo, as datas e o PGN do site, mais o
   adversário (nome e rating), o rating do jogador, a conta, o link e o ritmo (migração 8).
5. `config.json` → `importacao.<site>.desde` guarda até onde já se importou (o `createdAt` em ms do Lichess ou o
   `end_time` em s do Chess.com da partida mais nova vista) e `ultima_em`, a data da última importação.

Sem internet, com o site fora do ar, usuário que não existe ou limite de pedidos (429), o site para com uma
mensagem amigável e o resto do app continua igual. O `User-Agent` identifica só o app (nada do usuário).
"""

import io
import json
import logging
import re
import threading
from collections import Counter
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import chess
import chess.pgn
import httpx

from . import VERSAO
from .config import atualizar_config, carregar_config
from .partidas import Partidas, agora_texto

log = logging.getLogger(__name__)

SITES = {"lichess": "Lichess", "chesscom": "Chess.com"}
USER_AGENT = f"Xadrez/{VERSAO} (app local de estudo de xadrez; importa as partidas do proprio usuario)"
TEMPO_LIMITE = httpx.Timeout(30.0, connect=10.0)  # a leitura de cada pedaço; o Lichess manda aos poucos
PRIMEIRA_VEZ = 50  # partidas mais recentes trazidas na primeira importação de cada site
MAXIMO_POR_VEZ = 200  # partidas lidas por clique nas importações seguintes (o resto vem no próximo clique)
MAXIMO_MESES = 36  # meses do Chess.com olhados, no máximo, numa importação
MINIMO_LANCES = 2  # meios-lances: menos que isso não serve para revisar
ANALISAR_AO_IMPORTAR = 5  # com a análise automática ligada, só as N mais recentes de cada importação

# Lichess: 2 a 30 letras, números, _ e -; Chess.com: 3 a 25. Uma regra que serve aos dois.
USUARIO_VALIDO = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{1,29}$")

PADRAO_IMPORTACAO = {site: {"usuario": "", "desde": None, "ultima_em": None} for site in SITES}

URL_LICHESS = "https://lichess.org/api/games/user/{usuario}"
URL_CHESSCOM = "https://api.chess.com/pub/player/{usuario}/games/archives"
INICIO_ARQUIVO_CHESSCOM = "https://api.chess.com/pub/player/"

# Motivos de uma partida ficar de fora (contados e mostrados na tela)
IGNORADA_VARIANTE = "variante"
IGNORADA_NAO_TERMINOU = "não terminou"
IGNORADA_SEM_LANCES = "sem lances"
IGNORADA_POSICAO = "posição inicial inválida"
IGNORADA_ILEGIVEL = "ilegível"
IGNORADA_NAO_E_SUA = "não é do usuário"


class ErroImportacao(Exception):
    """Falha de um site (rede, usuário, limite). A mensagem é amigável e vai para a tela."""

    def __init__(self, mensagem: str):
        super().__init__(mensagem)
        self.mensagem = mensagem


@dataclass
class Ignorada:
    motivo: str


# ---- Configuração ----------------------------------------------------------------------------

def normalizar_config(importacao: dict | None) -> dict:
    """A seção `importacao` do config.json sempre com os dois sites e os campos certos."""
    resultado = {}
    for site in SITES:
        atual = (importacao or {}).get(site) or {}
        usuario = atual.get("usuario") if isinstance(atual.get("usuario"), str) else ""
        desde = atual.get("desde")
        resultado[site] = {"usuario": usuario.strip(),
                           "desde": desde if isinstance(desde, int) and not isinstance(desde, bool) else None,
                           "ultima_em": atual.get("ultima_em") if isinstance(atual.get("ultima_em"), str) else None}
    return resultado


def validar_usuario(usuario: str) -> str:
    """O nome limpo ("" = apagar). Recusa o que não pode ser um nome de usuário dos sites."""
    usuario = (usuario or "").strip().lstrip("@")
    if usuario and not USUARIO_VALIDO.match(usuario):
        raise ValueError("Esse nome de usuário não parece certo: use só letras, números, _ e - (de 2 a 30).")
    return usuario


def publico_config(importacao: dict | None) -> dict:
    config = normalizar_config(importacao)
    return {site: {"nome": nome, "usuario": config[site]["usuario"], "ultima_em": config[site]["ultima_em"],
                   "ja_importou": config[site]["desde"] is not None}
            for site, nome in SITES.items()}


# ---- Leitura de cada partida ------------------------------------------------------------------

MOTIVO_LICHESS = {"mate": "xeque-mate", "resign": "desistência", "stalemate": "afogamento",
                  "timeout": "abandono", "outoftime": "tempo", "insufficientMaterialClaim": "material insuficiente",
                  "cheat": "trapaça detectada"}

# Chess.com: o código de quem perdeu (ou o de empate, que vem nos dois lados)
MOTIVO_CHESSCOM = {"checkmated": "xeque-mate", "resigned": "desistência", "timeout": "tempo",
                   "abandoned": "abandono", "lose": "derrota", "agreed": "empate combinado",
                   "repetition": "repetição", "stalemate": "afogamento", "insufficient": "material insuficiente",
                   "50move": "50 lances", "timevsinsufficient": "tempo"}
EMPATES_CHESSCOM = {"agreed", "repetition", "stalemate", "insufficient", "50move", "timevsinsufficient"}


def _data_local(segundos: float | None) -> str | None:
    """Um instante (segundos desde 1970, UTC) na hora local do computador, como o resto do app grava."""
    if segundos is None:
        return None
    return datetime.fromtimestamp(segundos).isoformat(timespec="seconds")


def _ler_pgn(pgn: str) -> tuple[chess.pgn.Game, chess.Board, list[chess.Move]] | Ignorada:
    """O jogo, a posição inicial e os lances, conferidos com as regras normais do xadrez."""
    try:
        jogo = chess.pgn.read_game(io.StringIO(pgn or ""))
    except (ValueError, IndexError):
        return Ignorada(IGNORADA_ILEGIVEL)
    if jogo is None or jogo.errors:
        return Ignorada(IGNORADA_ILEGIVEL)
    variante = jogo.headers.get("Variant", "Standard").lower()
    if variante not in ("standard", "from position", "fromposition"):
        return Ignorada(IGNORADA_VARIANTE)
    try:
        inicial = jogo.board()
    except ValueError:
        return Ignorada(IGNORADA_POSICAO)
    if inicial.chess960 or type(inicial) is not chess.Board:
        return Ignorada(IGNORADA_VARIANTE)
    if not inicial.is_valid():
        return Ignorada(IGNORADA_POSICAO)
    lances = list(jogo.mainline_moves())
    board = inicial.copy()
    for lance in lances:
        if not board.is_legal(lance):
            return Ignorada(IGNORADA_ILEGIVEL)
        board.push(lance)
    if len(lances) < MINIMO_LANCES:
        return Ignorada(IGNORADA_SEM_LANCES)
    return jogo, inicial, lances


def _final(inicial: chess.Board, lances: list[chess.Move]) -> chess.Board:
    board = inicial.copy()
    for lance in lances:
        board.push(lance)
    return board


def _motivo_do_empate(final: chess.Board) -> str:
    """O Lichess só diz "draw": as regras dizem se foi repetição, 50 lances ou material; senão, combinado."""
    if final.is_stalemate():
        return "afogamento"
    if final.is_insufficient_material():
        return "material insuficiente"
    if final.can_claim_fifty_moves() or final.is_fifty_moves():
        return "50 lances"
    if final.can_claim_threefold_repetition() or final.is_repetition(3):
        return "repetição"
    return "empate combinado"


def ler_partida_lichess(jogo: dict, usuario: str) -> dict | Ignorada:
    """Uma linha do NDJSON do Lichess → o registro para `Partidas.gravar_importada` (ou o motivo de ficar fora)."""
    if jogo.get("variant") not in ("standard", "fromPosition"):
        return Ignorada(IGNORADA_VARIANTE)
    status = jogo.get("status")
    if status not in (*MOTIVO_LICHESS, "draw"):  # created, started, aborted, noStart, unknownFinish…
        return Ignorada(IGNORADA_VARIANTE if status == "variantEnd" else IGNORADA_NAO_TERMINOU)
    jogadores = jogo.get("players") or {}
    alvo = usuario.lower()
    cores = [cor for cor in ("white", "black")
             if ((jogadores.get(cor) or {}).get("user") or {}).get("id", "").lower() == alvo
             or ((jogadores.get(cor) or {}).get("user") or {}).get("name", "").lower() == alvo]
    if len(cores) != 1:
        return Ignorada(IGNORADA_NAO_E_SUA)
    minha = cores[0]
    outra = "black" if minha == "white" else "white"
    lido = _ler_pgn(jogo.get("pgn", ""))
    if isinstance(lido, Ignorada):
        return lido
    _, inicial, lances = lido
    vencedor = jogo.get("winner")
    resultado = {"white": "1-0", "black": "0-1"}.get(vencedor, "1/2-1/2")
    motivo = _motivo_do_empate(_final(inicial, lances)) if status == "draw" else MOTIVO_LICHESS[status]
    if status == "outoftime" and not vencedor:
        motivo = "tempo"
    adversario = jogadores.get(outra) or {}
    if adversario.get("aiLevel"):
        nome_adversario = f"Computador do Lichess (nível {adversario['aiLevel']})"
    else:
        nome_adversario = (adversario.get("user") or {}).get("name") or "Anônimo"
    relogio = jogo.get("clock") or {}
    criada = jogo.get("createdAt")
    return {
        "origem": "lichess",
        "id_externo": str(jogo["id"]),
        "iniciada_em": _data_local(criada / 1000 if criada else None) or agora_texto(),
        "terminada_em": _data_local(jogo["lastMoveAt"] / 1000) if jogo.get("lastMoveAt") else None,
        "cor_jogador": "brancas" if minha == "white" else "pretas",
        "tempo_base_s": relogio.get("initial"),
        "incremento_s": relogio.get("increment") if relogio else None,
        "resultado": resultado,
        "motivo_fim": motivo,
        "fen_inicial": inicial.fen(),
        "pgn": jogo["pgn"].strip() + "\n",
        "lances": len(lances),
        "adversario": nome_adversario,
        "adversario_rating": adversario.get("rating"),
        "jogador_rating": (jogadores.get(minha) or {}).get("rating"),
        "conta": ((jogadores.get(minha) or {}).get("user") or {}).get("name") or usuario,
        "link": f"https://lichess.org/{jogo['id']}" + ("/black" if minha == "black" else ""),
        "ritmo": jogo.get("speed"),
        "_marca": criada,
    }


def _controle_chesscom(texto: str | None) -> tuple[int | None, int | None]:
    """"180" → (180, 0); "180+2" → (180, 2); "1/86400" (diária: dias por lance) → (None, None)."""
    if not texto or "/" in texto:
        return None, None
    base, _, incremento = texto.partition("+")
    try:
        return int(base), int(incremento or 0)
    except ValueError:
        return None, None


def _inicio_chesscom(jogo: dict, pgn: chess.pgn.Game) -> float | None:
    if jogo.get("start_time"):
        return jogo["start_time"]
    data, hora = pgn.headers.get("UTCDate"), pgn.headers.get("UTCTime")
    try:
        quando = datetime.strptime(f"{data} {hora}", "%Y.%m.%d %H:%M:%S").replace(tzinfo=timezone.utc)
    except (TypeError, ValueError):
        return None
    return quando.timestamp()


def ler_partida_chesscom(jogo: dict, usuario: str) -> dict | Ignorada:
    """Uma partida de um arquivo mensal do Chess.com → o registro (ou o motivo de ficar fora)."""
    if jogo.get("rules") != "chess":
        return Ignorada(IGNORADA_VARIANTE)
    brancas, pretas = jogo.get("white") or {}, jogo.get("black") or {}
    alvo = usuario.lower()
    cores = [cor for cor, dados in (("white", brancas), ("black", pretas))
             if (dados.get("username") or "").lower() == alvo]
    if len(cores) != 1:
        return Ignorada(IGNORADA_NAO_E_SUA)
    minha = cores[0]
    eu, outro = (brancas, pretas) if minha == "white" else (pretas, brancas)
    lido = _ler_pgn(jogo.get("pgn", ""))
    if isinstance(lido, Ignorada):
        return lido
    pgn, inicial, lances = lido
    res_brancas, res_pretas = brancas.get("result"), pretas.get("result")
    if res_brancas == "win":
        resultado, codigo = "1-0", res_pretas
    elif res_pretas == "win":
        resultado, codigo = "0-1", res_brancas
    elif res_brancas in EMPATES_CHESSCOM:
        resultado, codigo = "1/2-1/2", res_brancas
    else:
        return Ignorada(IGNORADA_NAO_TERMINOU)
    base, incremento = _controle_chesscom(jogo.get("time_control"))
    return {
        "origem": "chesscom",
        "id_externo": str(jogo.get("uuid") or jogo.get("url")),
        "iniciada_em": _data_local(_inicio_chesscom(jogo, pgn)) or _data_local(jogo.get("end_time")) or agora_texto(),
        "terminada_em": _data_local(jogo.get("end_time")),
        "cor_jogador": "brancas" if minha == "white" else "pretas",
        "tempo_base_s": base,
        "incremento_s": incremento,
        "resultado": resultado,
        "motivo_fim": MOTIVO_CHESSCOM.get(codigo, codigo or None),
        "fen_inicial": inicial.fen(),
        "pgn": jogo["pgn"].strip() + "\n",
        "lances": len(lances),
        "adversario": outro.get("username") or "Adversário",
        "adversario_rating": outro.get("rating"),
        "jogador_rating": eu.get("rating"),
        "conta": eu.get("username") or usuario,
        "link": jogo.get("url") if str(jogo.get("url", "")).startswith("https://www.chess.com/") else None,
        "ritmo": jogo.get("time_class"),
        "_marca": jogo.get("end_time"),
    }


# ---- Pedidos aos sites -------------------------------------------------------------------------

def _mensagem_http(site: str, status: int, usuario: str) -> str:
    nome = SITES[site]
    if status == 404:
        return f"O {nome} não encontrou o usuário \"{usuario}\". Confira o nome em Configurações."
    if status == 429:
        return f"O {nome} pediu para esperar um pouco (muitos pedidos seguidos). Tente de novo daqui a um minuto."
    if status in (401, 403):
        return f"O {nome} recusou o pedido agora. Tente de novo mais tarde."
    if status == 410:
        return f"A conta \"{usuario}\" foi fechada no {nome}."
    if status >= 500:
        return f"O {nome} está fora do ar ou com problemas agora. Tente de novo mais tarde."
    return f"O {nome} respondeu com um erro ({status}). Tente de novo mais tarde."


def _mensagem_rede(site: str, erro: Exception) -> str:
    nome = SITES[site]
    if isinstance(erro, httpx.TimeoutException):
        return f"O {nome} demorou demais para responder. Confira a internet e tente de novo."
    return f"Sem conexão com o {nome}. Confira a internet e tente de novo."


class Buscador:
    """Os pedidos HTTP de uma importação, um de cada vez. `cancelado()` é olhado entre uma parte e outra."""

    def __init__(self, transporte: httpx.BaseTransport | None, cancelado: Callable[[], bool]):
        self.cliente = httpx.Client(transport=transporte, timeout=TEMPO_LIMITE, follow_redirects=True,
                                    headers={"User-Agent": USER_AGENT})
        self.cancelado = cancelado

    def fechar(self) -> None:
        self.cliente.close()

    def lichess(self, usuario: str, desde: int | None) -> Iterator[dict]:
        """As partidas do Lichess, uma por vez (NDJSON). Sem `desde`: as PRIMEIRA_VEZ mais recentes;
        com `desde` (createdAt em ms): as criadas depois, das mais velhas para as mais novas."""
        parametros = {"pgnInJson": "true", "clocks": "true", "opening": "false", "finished": "true",
                      "ongoing": "false"}
        if desde is None:
            parametros["max"] = str(PRIMEIRA_VEZ)
        else:
            parametros.update(since=str(desde + 1), sort="dateAsc", max=str(MAXIMO_POR_VEZ))
        url = URL_LICHESS.format(usuario=quote(usuario, safe=""))
        try:
            with self.cliente.stream("GET", url, params=parametros,
                                     headers={"Accept": "application/x-ndjson"}) as resposta:
                if resposta.status_code != 200:
                    raise ErroImportacao(_mensagem_http("lichess", resposta.status_code, usuario))
                for linha in resposta.iter_lines():
                    if self.cancelado():
                        return
                    if not linha.strip():
                        continue
                    try:
                        dados = json.loads(linha)
                    except ValueError:
                        log.warning("Lichess: linha ilegível na lista de partidas")
                        continue
                    if isinstance(dados, dict):
                        yield dados
        except httpx.HTTPError as erro:
            raise ErroImportacao(_mensagem_rede("lichess", erro)) from None

    def _json(self, url: str, usuario: str) -> dict:
        try:
            resposta = self.cliente.get(url, headers={"Accept": "application/json"})
        except httpx.HTTPError as erro:
            raise ErroImportacao(_mensagem_rede("chesscom", erro)) from None
        if resposta.status_code != 200:
            raise ErroImportacao(_mensagem_http("chesscom", resposta.status_code, usuario))
        try:
            dados = resposta.json()
        except ValueError:
            raise ErroImportacao("O Chess.com mandou uma resposta que o app não entendeu. Tente de novo mais tarde.") from None
        if not isinstance(dados, dict):
            raise ErroImportacao("O Chess.com mandou uma resposta que o app não entendeu. Tente de novo mais tarde.")
        return dados

    def chesscom(self, usuario: str, desde: int | None) -> Iterator[dict]:
        """As partidas do Chess.com. Sem `desde`: dos meses mais novos para os mais velhos (cada mês da partida
        mais nova para a mais velha); com `desde` (end_time em s): os meses a partir dele, em ordem crescente."""
        dados = self._json(URL_CHESSCOM.format(usuario=quote(usuario.lower(), safe="")), usuario)
        arquivos = [a for a in dados.get("archives") or [] if isinstance(a, str) and a.startswith(INICIO_ARQUIVO_CHESSCOM)]
        if desde is None:
            meses = list(reversed(arquivos))[:MAXIMO_MESES]
        else:
            inicio = datetime.fromtimestamp(desde, tz=timezone.utc)
            meses = [a for a in arquivos if _mes_do_arquivo(a) >= (inicio.year, inicio.month)][:MAXIMO_MESES]
        for url in meses:
            if self.cancelado():
                return
            mes = self._json(url, usuario)
            jogos = [j for j in mes.get("games") or [] if isinstance(j, dict)]
            jogos.sort(key=lambda j: j.get("end_time") or 0, reverse=desde is None)
            for jogo in jogos:
                if self.cancelado():
                    return
                if desde is not None and (jogo.get("end_time") or 0) <= desde:
                    continue
                yield jogo


def _mes_do_arquivo(url: str) -> tuple[int, int]:
    partes = url.rstrip("/").split("/")
    try:
        return int(partes[-2]), int(partes[-1])
    except (ValueError, IndexError):
        return 0, 0


# ---- A importação ------------------------------------------------------------------------------

@dataclass
class ResultadoSite:
    site: str
    usuario: str
    estado: str = "esperando"  # esperando | importando | concluida | cancelada | erro | sem_usuario
    lidas: int = 0
    novas: int = 0
    repetidas: int = 0
    ignoradas: Counter = field(default_factory=Counter)
    mensagem: str = ""
    mais: bool = False  # chegou ao máximo por clique: ainda pode haver partidas novas
    novos_ids: list[int] = field(default_factory=list)
    desde: int | None = None  # até onde já se importou (o `desde` a gravar no config.json)

    def publico(self) -> dict:
        return {"site": self.site, "nome": SITES[self.site], "usuario": self.usuario, "estado": self.estado,
                "lidas": self.lidas, "novas": self.novas, "repetidas": self.repetidas,
                "ignoradas": sum(self.ignoradas.values()), "motivos_ignoradas": dict(self.ignoradas),
                "mensagem": self.mensagem, "mais": self.mais}


def importar_site(partidas: Partidas, buscador: Buscador, site: str, usuario: str, desde: int | None,
                  resultado: ResultadoSite, cancelado: Callable[[], bool]) -> None:
    """Importa as partidas de um site. O novo `desde` fica em `resultado.desde`.

    Na primeira importação (sem `desde`) as partidas vêm das mais novas para as mais velhas: o `desde` só vale
    se ela chegar ao fim (cancelada ou com erro, a próxima começa de novo; as já gravadas não se repetem). Nas
    seguintes, elas vêm em ordem crescente e o `desde` avança a cada partida lida (mesmo se parar no meio).
    Um `ErroImportacao` (rede, usuário, 429) sobe para quem chamou.
    """
    primeira = desde is None
    resultado.desde = desde
    maior = desde
    jogos = buscador.lichess(usuario, desde) if site == "lichess" else buscador.chesscom(usuario, desde)
    ler = ler_partida_lichess if site == "lichess" else ler_partida_chesscom
    limite = PRIMEIRA_VEZ if primeira else MAXIMO_POR_VEZ
    contadas = 0  # na primeira vez do Chess.com, só as que servem; nas outras, todas as lidas
    for jogo in jogos:
        if cancelado():
            break
        resultado.lidas += 1
        try:
            registro = ler(jogo, usuario)
        except (KeyError, TypeError, ValueError):
            log.exception("%s: partida em formato inesperado", SITES[site])
            registro = Ignorada(IGNORADA_ILEGIVEL)
        marca = registro.get("_marca") if isinstance(registro, dict) else (
            jogo.get("createdAt") if site == "lichess" else jogo.get("end_time"))
        if isinstance(registro, Ignorada):
            resultado.ignoradas[registro.motivo] += 1
        else:
            dados = {k: v for k, v in registro.items() if not k.startswith("_")}
            novo = partidas.gravar_importada(dados)
            if novo is None:
                resultado.repetidas += 1
            else:
                resultado.novas += 1
                resultado.novos_ids.append(novo)
        if isinstance(marca, int) and not isinstance(marca, bool):
            maior = marca if maior is None else max(maior, marca)
            if not primeira:
                resultado.desde = maior
        if site == "chesscom" and primeira:
            contadas += 0 if isinstance(registro, Ignorada) else 1
        else:
            contadas += 1
        if contadas >= limite:
            resultado.mais = not primeira
            break
    if primeira and not cancelado():
        resultado.desde = maior


class ImportadorPartidas:
    """"Importar novas partidas": uma importação por vez, numa thread, site por site, com progresso e cancelamento.

    `transporte`: troca a rede por uma falsa (testes). `ao_importar(ids)`: chamado no fim de cada site com os ids
    das partidas novas (a análise automática das mais recentes)."""

    def __init__(self, partidas: Partidas, arquivo_config: Path, transporte: httpx.BaseTransport | None = None,
                 ao_importar: Callable[[list[int]], None] | None = None):
        self.partidas = partidas
        self.arquivo_config = arquivo_config
        self.transporte = transporte
        self.ao_importar = ao_importar
        self._trava = threading.Lock()
        self._cancelar = threading.Event()
        self._thread: threading.Thread | None = None
        self._estado = "parado"  # parado | importando | concluida | cancelada | erro
        self._resultados: list[ResultadoSite] = []
        self._encerrado = False

    def config(self) -> dict:
        return normalizar_config(carregar_config(self.arquivo_config).get("importacao"))

    def situacao(self) -> dict:
        with self._trava:
            return self._situacao_sem_trava()

    def iniciar(self, sites: list[str] | None = None) -> dict:
        config = self.config()
        escolhidos = [s for s in (sites or list(SITES)) if s in SITES]
        com_usuario = [s for s in escolhidos if config[s]["usuario"]]
        with self._trava:
            if self._encerrado:
                return self._situacao_sem_trava()
            if self._thread is not None and self._thread.is_alive():
                return self._situacao_sem_trava()
            if not com_usuario:
                self._estado = "erro"
                self._resultados = [ResultadoSite(s, "", estado="sem_usuario",
                                                  mensagem="Grave o seu nome de usuário em Configurações.")
                                    for s in escolhidos]
                return self._situacao_sem_trava()
            self._cancelar.clear()
            self._estado = "importando"
            self._resultados = [ResultadoSite(s, config[s]["usuario"]) for s in com_usuario]
            self._thread = threading.Thread(target=self._trabalhar, name="importar-partidas", daemon=True)
            self._thread.start()
            return self._situacao_sem_trava()

    def _situacao_sem_trava(self) -> dict:
        config = carregar_config(self.arquivo_config)
        return {"estado": self._estado, "sites": [r.publico() for r in self._resultados],
                "contas": publico_config(config.get("importacao")),
                # A análise automática das importadas vale só para as N mais recentes de cada importação
                "analise_automatica": (config.get("analise") or {}).get("automatica", True) is not False,
                "analisar_ao_importar": ANALISAR_AO_IMPORTAR}

    def cancelar(self) -> dict:
        self._cancelar.set()
        return self.situacao()

    def esperar(self, segundos: float = 30) -> None:
        """Espera a importação terminar (testes)."""
        thread = self._thread
        if thread is not None:
            thread.join(segundos)

    def encerrar(self) -> None:
        with self._trava:
            self._encerrado = True
        self._cancelar.set()
        self.esperar(5)

    def _trabalhar(self) -> None:
        buscador = Buscador(self.transporte, self._cancelar.is_set)
        try:
            for resultado in self._resultados:
                if self._cancelar.is_set():
                    resultado.estado = "cancelada"
                    continue
                self._um_site(buscador, resultado)
        finally:
            buscador.fechar()
            with self._trava:
                estados = {r.estado for r in self._resultados}
                if self._cancelar.is_set():
                    self._estado = "cancelada"
                elif estados == {"erro"}:
                    self._estado = "erro"
                else:
                    self._estado = "concluida"

    def _um_site(self, buscador: Buscador, resultado: ResultadoSite) -> None:
        site, usuario = resultado.site, resultado.usuario
        desde = self.config()[site]["desde"]
        resultado.estado = "importando"
        log.info("Importando partidas do %s (%s)", SITES[site], "primeira vez" if desde is None else "novas")
        try:
            importar_site(self.partidas, buscador, site, usuario, desde, resultado, self._cancelar.is_set)
            resultado.estado = "cancelada" if self._cancelar.is_set() else "concluida"
        except ErroImportacao as erro:
            resultado.estado, resultado.mensagem = "erro", erro.mensagem
            log.warning("Importação do %s parou: %s", SITES[site], erro.mensagem)
        except Exception:
            resultado.estado = "erro"
            resultado.mensagem = "Algo deu errado na importação. Os detalhes foram gravados no log."
            log.exception("Erro na importação do %s", SITES[site])
        self._gravar_progresso(site, usuario, resultado.desde, resultado)
        log.info("%s: %d lidas, %d novas, %d repetidas, %d ignoradas (%s)", SITES[site], resultado.lidas,
                 resultado.novas, resultado.repetidas, sum(resultado.ignoradas.values()), resultado.estado)
        if resultado.novos_ids and self.ao_importar:
            try:
                self.ao_importar(list(resultado.novos_ids))
            except Exception:
                log.exception("Não foi possível agendar a análise das partidas importadas")

    def _gravar_progresso(self, site: str, usuario: str, desde: int | None, resultado: ResultadoSite) -> None:
        def mudar(config: dict) -> None:
            importacao = normalizar_config(config.get("importacao"))
            atual = importacao[site]
            if atual["usuario"] != usuario:  # o usuário trocou o nome no meio da importação
                return
            if desde is not None:
                atual["desde"] = desde
            if resultado.estado == "concluida":
                atual["ultima_em"] = agora_texto()
            config["importacao"] = importacao
        try:
            atualizar_config(self.arquivo_config, mudar)
        except OSError:
            log.exception("Não foi possível gravar o progresso da importação")
