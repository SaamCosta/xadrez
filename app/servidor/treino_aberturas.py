"""Treino de aberturas (4.3): Aprender, Praticar e a repetição espaçada por posição.

O servidor é a autoridade, como nos puzzles e nas lições:
- Aprender: a tela recebe a abertura com as linhas e as explicações (é o modo de "mostrar").
- Praticar: o servidor sorteia UMA linha (de preferência das menos praticadas) e a tela só recebe os
  lances já jogados. O jogador joga a cor do repertório e o servidor responde com os lances da linha
  sorteada. Lance fora do repertório: conta um erro na posição, a resposta diz o que o repertório joga
  e por quê, e o jogador tenta de novo.
- Revisão: as posições cuja data chegou (de todas as aberturas, ou de uma), uma de cada vez.

Cada resposta do jogador numa posição é gravada uma vez por sessão (o primeiro lance tentado ali),
em `ProgressoAberturas.registrar_posicao`. As sessões ficam na memória (as 20 últimas).
"""

import itertools
import logging
import random
import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from pathlib import Path

import chess

from . import aberturas
from .notacao import texto_lances_pt
from .partidas import ErroPartida
from .progresso_aberturas import ProgressoAberturas
from .sessoes_salvas import SessoesSalvas, impressao

log = logging.getLogger(__name__)

MAXIMO_SESSOES = 20


def estrelas_da_abertura(total: int, vistas: int, praticadas: int, sem_erro: int) -> int:
    """0 a 3: 1 = viu (ou praticou) todas as linhas; 2 = praticou todas; 3 = todas sem erro."""
    if total and sem_erro >= total:
        return 3
    if total and praticadas >= total:
        return 2
    if total and vistas >= total:
        return 1
    return 0


@dataclass
class Sessao:
    id: int
    modo: str                      # praticar | revisao
    abertura: dict
    nos: list[dict]                # os lances da linha (praticar) ou até a posição (revisão) + o esperado
    indice: int = 0                # quantos lances de `nos` já estão no tabuleiro
    linha: dict | None = None      # praticar: a linha sorteada
    errou_aqui: bool = False       # já errou (ou pediu a resposta) na posição atual
    acertos: int = 0
    erros: int = 0
    situacoes: list[dict] = field(default_factory=list)   # o que mudou na repetição espaçada
    terminou: bool = False
    # Revisão: a fila de (abertura, posição) e qual está no tabuleiro
    fila: list[tuple[str, str]] = field(default_factory=list)
    item: int = 0
    resolvido: bool = False
    chave: str = ""                # revisão: "revisao:<abertura ou *>" (a chave da sessão gravada)
    trava: threading.Lock = field(default_factory=threading.Lock)

    @property
    def esperado(self) -> dict:
        return self.nos[self.indice]

    # Campos simples gravados como estão (7.1); o conteúdo (linha, nós) é refeito a partir do repertório
    CAMPOS = ("indice", "errou_aqui", "acertos", "erros", "situacoes", "item", "resolvido")

    def para_json(self) -> dict:
        dados = {campo: getattr(self, campo) for campo in self.CAMPOS}
        dados["modo"] = self.modo
        if self.modo == "praticar":
            dados["abertura"] = self.abertura["id"]
            dados["linha"] = self.linha["chave"]
        else:
            dados["fila"] = [list(item) for item in self.fila]
        return dados


class TreinoAberturas:
    def __init__(self, progresso: ProgressoAberturas, pasta: Path = aberturas.PASTA,
                 sorteio: random.Random | None = None, sessoes: SessoesSalvas | None = None):
        self.progresso = progresso
        self.sessoes = sessoes          # as sessões gravadas no banco (7.1); None = só na memória
        self.pasta = pasta
        self.sorteio = sorteio or random.Random()
        self._repertorio: aberturas.Repertorio | None = None
        self._sessoes: OrderedDict[int, Sessao] = OrderedDict()
        self._ids = itertools.count(1)
        self._trava = threading.Lock()

    # ---- Conteúdo e resumo ---------------------------------------------------------------------

    @property
    def conteudo(self) -> aberturas.Repertorio:
        if self._repertorio is None:
            try:
                self._repertorio = aberturas.carregar(self.pasta)
            except aberturas.ErroConteudo as erro:
                log.error("%s", erro)
                raise ErroPartida("O repertório de aberturas está com um problema no conteúdo. "
                                  "Os detalhes foram gravados no log.", 500) from erro
        return self._repertorio

    def _abertura(self, abertura_id: str) -> dict:
        abertura = self.conteudo.aberturas.get(abertura_id)
        if abertura is None:
            raise ErroPartida("Abertura não encontrada.", 404)
        return abertura

    def _resumo(self, abertura: dict, gravado: dict | None = None) -> dict:
        linhas = self.progresso.linhas(abertura["id"])
        posicoes = self.progresso.posicoes(abertura["id"])
        hoje = self.progresso.hoje().isoformat()
        chaves = [linha["chave"] for linha in abertura["linhas"]]
        vistas = sum(1 for c in chaves if c in linhas and (linhas[c]["vista_em"] or linhas[c]["praticas"]))
        praticadas = sum(1 for c in chaves if c in linhas and linhas[c]["praticas"])
        sem_erro = sum(1 for c in chaves if c in linhas and linhas[c]["sem_erro"])
        do_repertorio = [p for chave, p in posicoes.items() if chave in abertura["posicoes"]]
        return {
            "id": abertura["id"], "titulo": abertura["titulo"], "cor": abertura["cor"], "lances": abertura["lances"],
            "resumo": abertura["resumo"],
            "linhas": len(chaves), "vistas": vistas, "praticadas": praticadas, "sem_erro": sem_erro,
            "estrelas": max(estrelas_da_abertura(len(chaves), vistas, praticadas, sem_erro),
                            (gravado or {}).get("estrelas", 0)),
            "posicoes": len(abertura["posicoes"]),
            "treinadas": len(do_repertorio),
            "dominadas": sum(1 for p in do_repertorio if p["intervalo_dias"] == 14 and not p["proxima_revisao"]),
            "pendentes": sum(1 for p in do_repertorio if p["proxima_revisao"] and p["proxima_revisao"] <= hoje),
        }

    def lista(self) -> dict:
        """As aberturas do repertório com o progresso de cada uma e a revisão do dia."""
        conteudo = self.conteudo
        gravados = self.progresso.aberturas()
        itens = [self._resumo(conteudo.aberturas[i], gravados.get(i)) for i in conteudo.ordem]
        revisao = self.progresso.resumo_revisao()
        revisao["pendentes"] = sum(item["pendentes"] for item in itens)   # só as que ainda estão no repertório
        return {"aberturas": itens, "revisao": revisao}

    def detalhe(self, abertura_id: str) -> dict:
        """A abertura inteira, para o modo Aprender: o plano e cada linha com as explicações."""
        abertura = self._abertura(abertura_id)
        feitas = self.progresso.linhas(abertura_id)
        linhas = []
        for linha in abertura["linhas"]:
            feita = feitas.get(linha["chave"], {})
            linhas.append({
                "indice": linha["indice"], "nome": linha["nome"], "resumo": linha["resumo"],
                "lances": [aberturas.lance_publico(no) for no in linha["nos"]],
                "vista": bool(feita.get("vista_em")), "praticas": feita.get("praticas", 0),
                "sem_erro": feita.get("sem_erro", 0),
            })
        return {**self._resumo(abertura, self.progresso.aberturas().get(abertura_id)), "plano": abertura["plano"],
                "fen_inicial": chess.STARTING_FEN, "linhas_detalhe": linhas}

    def _linha(self, abertura: dict, indice: int) -> dict:
        if not 0 <= indice < len(abertura["linhas"]):
            raise ErroPartida("Linha não encontrada.", 404)
        return abertura["linhas"][indice]

    def _gravar_estrelas(self, abertura: dict) -> dict:
        resumo = self._resumo(abertura)
        self.progresso.gravar_estrelas(abertura["id"], resumo["estrelas"])
        return resumo

    def marcar_vista(self, abertura_id: str, indice: int) -> dict:
        """O jogador chegou ao fim de uma linha no Aprender."""
        abertura = self._abertura(abertura_id)
        self.progresso.marcar_vista(abertura_id, self._linha(abertura, indice)["chave"])
        return self._gravar_estrelas(abertura)

    # ---- Sessões -----------------------------------------------------------------------------------

    def _guardar(self, sessao: Sessao) -> Sessao:
        with self._trava:
            self._sessoes[sessao.id] = sessao
            while len(self._sessoes) > MAXIMO_SESSOES:
                self._sessoes.popitem(last=False)
        return sessao

    def sessao(self, sessao_id: int) -> Sessao:
        with self._trava:
            s = self._sessoes.get(sessao_id)
        if s is None:
            raise ErroPartida("Este treino não está mais aberto. Comece de novo pela tela de aberturas.", 404)
        return s

    def _sortear_linha(self, abertura: dict) -> dict:
        """Uma das linhas menos praticadas, ao acaso."""
        feitas = self.progresso.linhas(abertura["id"])
        praticas = {linha["indice"]: feitas.get(linha["chave"], {}).get("praticas", 0) for linha in abertura["linhas"]}
        minimo = min(praticas.values())
        return self.sorteio.choice([linha for linha in abertura["linhas"] if praticas[linha["indice"]] == minimo])

    def praticar(self, abertura_id: str, linha: int | None = None, nova: bool = False) -> dict:
        """Continua a linha em andamento desta abertura (a da memória ou a gravada) ou sorteia uma.
        `linha` escolhe a linha (uma em andamento de outra linha é deixada de lado); `nova` sempre sorteia outra."""
        abertura = self._abertura(abertura_id)
        continuar, aviso = (None, None) if nova else self._em_andamento(f"praticar:{abertura_id}")
        if continuar is not None and (linha is None or continuar.linha["indice"] == linha):
            return {**self._estado(continuar), "continuando": True}
        with self._trava:   # a de antes (se havia) deixa de ser a "em andamento"
            for velha in [v for v in self._sessoes.values() if v.modo == "praticar" and v.abertura["id"] == abertura_id]:
                velha.terminou = True
        escolhida = self._linha(abertura, linha) if linha is not None else self._sortear_linha(abertura)
        s = Sessao(next(self._ids), "praticar", abertura, escolhida["nos"], linha=escolhida)
        self._lances_do_adversario(s)
        self._salvar(s)
        return {**self._estado(self._guardar(s)), "continuando": False, "aviso": aviso}

    def revisar(self, abertura_id: str | None = None) -> dict:
        if abertura_id is not None:
            self._abertura(abertura_id)
        continuar, _ = self._em_andamento(f"revisao:{abertura_id or '*'}")
        if continuar is not None:
            return {**self._estado(continuar), "continuando": True}
        fila = []
        for abertura, posicao in self.progresso.revisoes_pendentes(abertura_id):
            conteudo = self.conteudo.aberturas.get(abertura)
            if conteudo is None or posicao not in conteudo["posicoes"]:
                self.progresso.tirar_da_revisao(abertura, posicao)   # saiu do repertório
                continue
            fila.append((abertura, posicao))
        if not fila:
            return {"vazia": True, "revisao": self.progresso.resumo_revisao()}
        s = Sessao(next(self._ids), "revisao", {}, [], fila=fila)
        s.chave = f"revisao:{abertura_id or '*'}"
        self._por_item(s)
        self._salvar(s)
        return {**self._estado(self._guardar(s)), "continuando": False}

    # ---- Sessões gravadas no banco (7.1) -------------------------------------------------------------

    @staticmethod
    def _chave(s: Sessao) -> str:
        return f"praticar:{s.abertura['id']}" if s.modo == "praticar" else s.chave

    def _salvar(self, s: Sessao) -> None:
        """Grava a sessão depois de cada mudança (o dia vai junto: a revisão é do dia); a terminada sai do banco."""
        if self.sessoes is None:
            return
        if s.terminou:
            self.sessoes.apagar("abertura", self._chave(s))
            return
        versao = impressao([s.abertura["cor"], s.linha["chave"]]) if s.modo == "praticar" else "revisao"
        self.sessoes.salvar("abertura", self._chave(s), versao, {**s.para_json(), "dia": self.progresso.hoje().isoformat()})

    def _em_andamento(self, chave: str) -> tuple[Sessao | None, str | None]:
        """A sessão em andamento com esta chave: a da memória ou a gravada no banco (depois de fechar o app)."""
        with self._trava:
            na_memoria = next((s for s in reversed(self._sessoes.values())
                               if not s.terminou and self._chave(s) == chave), None)
        if na_memoria is not None:
            return na_memoria, None
        if self.sessoes is None:
            return None, None
        salva = self.sessoes.ler("abertura", chave)
        if salva is None:
            return None, None
        versao, dados = salva
        try:
            s, aviso = self._restaurar(chave, versao, dados)
        except (KeyError, TypeError, ValueError, IndexError):
            log.warning("Sessão salva de abertura %s não pôde ser lida", chave, exc_info=True)
            s, aviso = None, None
        if s is None:
            self.sessoes.apagar("abertura", chave)
            return None, aviso
        self._guardar(s)
        self._salvar(s)
        return s, None

    def _restaurar(self, chave: str, versao: str, dados: dict) -> tuple[Sessao | None, str | None]:
        """Refaz a sessão a partir do repertório atual. Uma linha (ou posição) que saiu do repertório, ou uma
        revisão de outro dia, não continua: o que o jogador já respondeu ficou gravado na repetição espaçada."""
        if dados["modo"] == "praticar":
            abertura = self.conteudo.aberturas.get(dados["abertura"])
            linha = next((l for l in abertura["linhas"] if l["chave"] == dados["linha"]), None) if abertura else None
            if linha is None or versao != impressao([abertura["cor"], linha["chave"]]):
                log.info("A linha da sessão salva (%s) saiu do repertório: começa outra", chave)
                return None, "A linha que você estava praticando mudou numa versão nova do app; começou outra."
            s = Sessao(next(self._ids), "praticar", abertura, linha["nos"], linha=linha)
        else:
            if dados.get("dia") != self.progresso.hoje().isoformat():
                return None, None   # outro dia: a revisão é refeita com as posições de hoje
            fila = [tuple(item) for item in dados["fila"]]
            for abertura_id, posicao in fila:
                conteudo = self.conteudo.aberturas.get(abertura_id)
                if conteudo is None or posicao not in conteudo["posicoes"]:
                    return None, None
            s = Sessao(next(self._ids), "revisao", {}, [], fila=fila)
            s.chave = chave
        for campo in Sessao.CAMPOS:
            setattr(s, campo, dados[campo])
        if s.modo == "praticar":
            if not 0 <= s.indice < len(s.nos) or s.nos[s.indice]["de"] != "jogador":
                raise ValueError("lance fora da linha")
            return s, None
        if not 0 <= s.item < len(s.fila):
            raise ValueError("posição fora da revisão")
        resolvido, errou = s.resolvido, s.errou_aqui
        if resolvido:
            # A posição da vez já foi respondida: continua na próxima
            if s.item + 1 >= len(s.fila):
                return None, None
            s.item += 1
            self._por_item(s)
        else:
            self._por_item(s)
            s.errou_aqui = errou
        return s, None

    def _por_item(self, s: Sessao) -> None:
        """Revisão: põe no tabuleiro a posição da vez (os lances até ela e, escondido, o esperado)."""
        abertura_id, posicao = s.fila[s.item]
        s.abertura = self.conteudo.aberturas[abertura_id]
        ficha = s.abertura["posicoes"][posicao]
        s.nos = [*ficha["caminho"], ficha["no"]]
        s.indice = len(ficha["caminho"])
        s.errou_aqui = False
        s.resolvido = False

    @staticmethod
    def _lances_do_adversario(s: Sessao) -> list[dict]:
        """Praticar: joga os lances do adversário até ser a vez do jogador (ou a linha acabar)."""
        jogados = []
        while s.indice < len(s.nos) and s.nos[s.indice]["de"] == "adversario":
            jogados.append(s.nos[s.indice])
            s.indice += 1
        return jogados

    def _estado(self, s: Sessao) -> dict:
        jogados = s.nos[:s.indice]
        estado = {
            "sessao": s.id, "modo": s.modo,
            "abertura": {"id": s.abertura["id"], "titulo": s.abertura["titulo"], "cor": s.abertura["cor"]},
            "fen_inicial": chess.STARTING_FEN,
            "lances": [aberturas.lance_publico(no) for no in jogados],
            "fen": jogados[-1]["fen"] if jogados else chess.STARTING_FEN,
            "acertos": s.acertos, "erros": s.erros, "terminou": s.terminou,
        }
        if s.modo == "praticar":
            do_jogador = [no for no in s.nos if no["de"] == "jogador"]
            estado["progresso"] = {"feitos": sum(no["de"] == "jogador" for no in jogados), "total": len(do_jogador)}
        else:
            estado["revisao"] = {"indice": s.item, "total": len(s.fila), "resolvido": s.resolvido}
        return estado

    # ---- Lances --------------------------------------------------------------------------------------

    def _esperado_publico(self, s: Sessao) -> dict:
        no = s.esperado
        return {"san": no["san"], "uci": no["uci"], "ideia": no["ideia"]}

    def _registrar(self, s: Sessao, acertou: bool) -> dict | None:
        """Grava a primeira resposta do jogador na posição atual (as seguintes, na mesma sessão, não contam)."""
        if s.errou_aqui:
            return None
        if acertou:
            s.acertos += 1
        else:
            s.erros += 1
            s.errou_aqui = True
        situacao = self.progresso.registrar_posicao(s.abertura["id"], s.esperado["posicao_antes"], acertou)
        s.situacoes.append(situacao)
        return situacao

    def lance(self, sessao_id: int, uci: str) -> dict:
        s = self.sessao(sessao_id)
        with s.trava:
            if s.terminou or (s.modo == "revisao" and s.resolvido):
                raise ErroPartida("Não há lance para jogar agora.", 409)
            no = s.esperado
            board = chess.Board(no["fen_antes"])
            try:
                lance = chess.Move.from_uci(uci)
            except ValueError:
                lance = None
            if lance is None or lance not in board.legal_moves:
                raise ErroPartida("Esse lance não é possível nesta posição.", 400)
            if lance.uci() != no["uci"]:
                primeira = not s.errou_aqui
                self._registrar(s, acertou=False)
                self._salvar(s)
                pronto = s.abertura["em_vez_de"].get(no["posicao_antes"], {}).get(lance.uci())
                return {
                    "certo": False, "san": board.san(lance), "uci": lance.uci(), "retorno": pronto,
                    "primeira": primeira, "esperado": self._esperado_publico(s), "estado": self._estado(s),
                }
            de_primeira = not s.errou_aqui
            situacao = self._registrar(s, acertou=True)
            s.errou_aqui = False
            s.indice += 1
            resposta = {"certo": True, "de_primeira": de_primeira, "lance": aberturas.lance_publico(no),
                        "situacao": situacao, "respostas": []}
            if s.modo == "revisao":
                s.resolvido = True
            else:
                resposta["respostas"] = [aberturas.lance_publico(n) for n in self._lances_do_adversario(s)]
                if s.indice >= len(s.nos):
                    resposta["fim"] = self._terminar_pratica(s)
            self._salvar(s)
            resposta["estado"] = self._estado(s)
            return resposta

    def revelar(self, sessao_id: int) -> dict:
        """"Não lembro": mostra o lance do repertório. Conta como erro na posição."""
        s = self.sessao(sessao_id)
        with s.trava:
            if s.terminou or (s.modo == "revisao" and s.resolvido):
                raise ErroPartida("Não há lance para mostrar agora.", 409)
            self._registrar(s, acertou=False)
            self._salvar(s)
            return {"esperado": self._esperado_publico(s), "estado": self._estado(s)}

    def avancar(self, sessao_id: int) -> dict:
        """Revisão: passa para a próxima posição (ou termina)."""
        s = self.sessao(sessao_id)
        with s.trava:
            if s.modo != "revisao" or not s.resolvido:
                raise ErroPartida("Jogue o lance do repertório antes de continuar.", 409)
            if s.item + 1 >= len(s.fila):
                s.terminou = True
                self._salvar(s)
                return {"estado": self._estado(s), "fim": {
                    "posicoes": len(s.fila), "acertos": s.acertos, "erros": s.erros,
                    "revisao": self.progresso.resumo_revisao(),
                }}
            s.item += 1
            self._por_item(s)
            self._salvar(s)
            return {"estado": self._estado(s)}

    def _terminar_pratica(self, s: Sessao) -> dict:
        s.terminou = True
        self.progresso.registrar_pratica(s.abertura["id"], s.linha["chave"], sem_erro=s.erros == 0)
        resumo = self._gravar_estrelas(s.abertura)
        novas = sum(1 for situacao in s.situacoes if situacao["nova"])
        return {
            "linha": {"indice": s.linha["indice"], "nome": s.linha["nome"], "resumo": s.linha["resumo"]},
            "acertos": s.acertos, "erros": s.erros, "fen": s.nos[-1]["fen"],
            "lances_pt": texto_lances_pt([no["san"] for no in s.nos]),
            "novas": novas, "para_amanha": sum(1 for situacao in s.situacoes if situacao["intervalo"] == 1
                                               and situacao["mudou"]),
            "abertura": resumo, "revisao": self.progresso.resumo_revisao(),
        }
