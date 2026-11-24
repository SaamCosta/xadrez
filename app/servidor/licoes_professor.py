"""Lições e listas do professor (subfase 8.4).

O professor monta uma **lista de exercícios** a partir de "Minhas posições" (cada exercício: a posição, a(s)
resposta(s), um texto, a dica, o acerto e os retornos dos erros comuns) e salva como um arquivo `.xadrez-licao`.
O aluno importa o arquivo e faz a lista como uma lição da trilha (estrelas, dicas, sessão salva da 7.1), na
seção "Lições dos professores".

O arquivo (JSON em UTF-8):

    {"formato": "xadrez-licao", "versao": 1, "id": "<16 letras hexadecimais>", "titulo": "...",
     "resumo": "...", "autor": "...", "criada_em": "AAAA-MM-DDTHH:MM:SS",
     "passos": [{"tipo": "exercicio", "titulo", "texto", "fen", "orientacao", "pergunta", "respostas": [SAN],
                 "dica", "acerto", "retorno_errado", "erros_comuns": [{"lance": SAN, "retorno"}],
                 "conceitual": false}, ...]}

Os lances em SAN inglês e os textos com o "markdown" mínimo das lições, como no conteúdo da trilha (4.1). Cada
exercício é conferido por `licoes.normalizar_exercicio` (FEN, lances legais, respostas que existem) e, ao salvar
o arquivo, pelo Stockfish (`conferencia_licoes`, o critério do `test_licoes_conteudo.py`).

**Um arquivo de outra pessoa é dado, não código:** ao importar, tudo é conferido de novo (tamanho, JSON, só as
chaves conhecidas, textos com limite e sem caracteres de controle, FEN, lances legais) e só a versão limpa é
gravada; nada do arquivo é executado e os textos vão para a tela escapados (licoes-comum.js).

Tudo fica no banco do perfil (migração 13): `listas_professor` (as listas do professor) e `licoes_importadas`
(as lições importadas, com o progresso). A lição importada usa o id `prof:<id do arquivo>` na condução
(`treino_licoes`) e nas sessões salvas.
"""

import json
import logging
import re
import secrets
import sqlite3
import threading
from collections import OrderedDict
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import chess

from . import conferencia_licoes, licoes
from .arquivos_pgn import nome_seguro
from .banco import conectar, marcar_dia, migrar
from .motor import MotorIndisponivel
from .partidas import ErroPartida
from .sessoes_salvas import impressao
from .tabuleiro_analise import conferir_fen

log = logging.getLogger(__name__)

FORMATO = "xadrez-licao"
VERSAO_FORMATO = 1
EXTENSAO = ".xadrez-licao"
PREFIXO = "prof:"
MAX_BYTES = 256 * 1024       # um arquivo de 30 exercícios com todos os textos no limite tem ~80 KB
MAX_EXERCICIOS = 30
MAX_RESPOSTAS = 8
MAX_ERROS = 8
MAX_IMPORTADAS = 200
MAX_LISTAS = 200
LIMITES = {"titulo": 80, "resumo": 300, "autor": 60}
LIMITES_PASSO = {"titulo": 80, "texto": 1000, "pergunta": 200, "dica": 300, "acerto": 400, "retorno_errado": 300}
MAX_RETORNO = 300
MAX_LANCE = 12               # "exd8=Q+" tem 7 letras
UID = re.compile(r"^[0-9a-f]{16}$")
# Fora dos textos: os caracteres de controle (menos a quebra de linha) e os que invertem a direção do texto
_ESTRANHOS = re.compile(r"[\x00-\x09\x0b-\x1f\x7f\u200e\u200f\u202a-\u202e\u2066-\u2069]")
PERGUNTA_PADRAO = {"brancas": "Brancas jogam: encontre o melhor lance.",
                   "pretas": "Pretas jogam: encontre o melhor lance."}
MAX_PROBLEMAS_NA_MENSAGEM = 3


class ErroArquivo(ErroPartida):
    """O arquivo não é uma lição que o app consegue abrir (a lista diz por quê)."""

    def __init__(self, problemas: list[str]):
        self.problemas = problemas
        mostrar = problemas[:MAX_PROBLEMAS_NA_MENSAGEM]
        mais = len(problemas) - len(mostrar)
        texto = "; ".join(mostrar) + (f" (e mais {mais} problema{'s' if mais > 1 else ''})" if mais > 0 else "")
        super().__init__(f"Este arquivo não pôde ser aberto como lição: {texto}.", 400)


def e_do_professor(licao_id: str) -> bool:
    return isinstance(licao_id, str) and licao_id.startswith(PREFIXO)


def novo_uid() -> str:
    return secrets.token_hex(8)


# ---- Textos e a forma do arquivo -----------------------------------------------------------------------

def limpar_texto(valor: object, maximo: int, problemas: list[str] | None, onde: str) -> str:
    """O texto sem caracteres estranhos, com as quebras de linha normalizadas. Passar do limite é um problema
    (`problemas`) ou, sem a lista (o rascunho do editor), corta no limite."""
    if valor is None:
        return ""
    if not isinstance(valor, str):
        if problemas is not None:
            problemas.append(f"{onde} não é um texto")
        return ""
    texto = valor.replace("\r\n", "\n").replace("\r", "\n").replace("\t", " ")
    texto = _ESTRANHOS.sub("", texto)
    texto = "\n".join(linha.rstrip() for linha in texto.strip().split("\n"))
    texto = re.sub(r"\n{3,}", "\n\n", texto)
    if len(texto) > maximo:
        if problemas is not None:
            problemas.append(f"{onde} passa de {maximo} letras")
        texto = texto[:maximo].rstrip()
    return texto


def _lances(valor: object, maximo: int, problemas: list[str] | None, onde: str) -> list[str]:
    if valor is None:
        return []
    if not isinstance(valor, list) or not all(isinstance(san, str) and 0 < len(san) <= MAX_LANCE for san in valor):
        if problemas is not None:
            problemas.append(f"{onde}: a lista de lances está estragada")
        return [san for san in valor if isinstance(san, str) and 0 < len(san) <= MAX_LANCE][:maximo] \
            if isinstance(valor, list) else []
    if len(valor) > maximo:
        if problemas is not None:
            problemas.append(f"{onde}: no máximo {maximo} lances")
        valor = valor[:maximo]
    return [san.strip() for san in valor]


def limpar_exercicio(bruto: object, numero: int, problemas: list[str] | None) -> dict:
    """Um exercício só com as chaves conhecidas e os textos limpos (sem conferir as regras do xadrez)."""
    onde = f"exercício {numero}"
    if not isinstance(bruto, dict):
        if problemas is not None:
            problemas.append(f"{onde} não é um objeto")
        return {}
    if bruto.get("tipo", "exercicio") != "exercicio" and problemas is not None:
        problemas.append(f"{onde}: só exercícios (\"encontre o lance\") são aceitos")
    limpo: dict = {"tipo": "exercicio"}
    for chave, maximo in LIMITES_PASSO.items():
        limpo[chave] = limpar_texto(bruto.get(chave), maximo, problemas, f"{onde}: o texto \"{chave}\"")
    fen = bruto.get("fen")
    limpo["fen"] = " ".join(fen.split())[:120] if isinstance(fen, str) else ""
    limpo["orientacao"] = "pretas" if bruto.get("orientacao") == "pretas" else "brancas"
    limpo["respostas"] = _lances(bruto.get("respostas"), MAX_RESPOSTAS, problemas, f"{onde}, respostas")
    erros = bruto.get("erros_comuns") or []
    if not isinstance(erros, list):
        if problemas is not None:
            problemas.append(f"{onde}: os erros comuns estão estragados")
        erros = []
    if len(erros) > MAX_ERROS:
        if problemas is not None:
            problemas.append(f"{onde}: no máximo {MAX_ERROS} erros comuns")
        erros = erros[:MAX_ERROS]
    limpo["erros_comuns"] = []
    for item in erros:
        if not isinstance(item, dict) or not isinstance(item.get("lance"), str) or not 0 < len(item["lance"]) <= MAX_LANCE:
            if problemas is not None:
                problemas.append(f"{onde}: um erro comum está estragado")
            continue
        limpo["erros_comuns"].append({
            "lance": item["lance"].strip(),
            "retorno": limpar_texto(item.get("retorno"), MAX_RETORNO, problemas, f"{onde}: o retorno do erro comum"),
        })
    limpo["conceitual"] = bruto.get("conceitual") is True
    if "posicao_id" in bruto and isinstance(bruto["posicao_id"], int) and not isinstance(bruto["posicao_id"], bool):
        limpo["posicao_id"] = bruto["posicao_id"]   # só no rascunho do professor (não vai para o arquivo)
    return limpo


def _para_normalizar(exercicio: dict) -> dict:
    """O exercício no formato do licoes.py (a pergunta padrão, os erros comuns sem retorno vazio)."""
    dados = {chave: valor for chave, valor in exercicio.items() if chave != "posicao_id"}
    if not dados.get("pergunta"):
        dados["pergunta"] = PERGUNTA_PADRAO[dados.get("orientacao", "brancas")]
    for chave in ("titulo", "texto", "dica", "acerto", "retorno_errado"):
        if not dados.get(chave):
            dados.pop(chave, None)
    return dados


def normalizar(limpo: dict) -> tuple[dict, list[str]]:
    """A lição no formato da condução (treino_licoes) e os problemas pelas regras do xadrez (licoes.py)."""
    problemas: list[str] = []
    passos = []
    for numero, exercicio in enumerate(limpo["passos"], start=1):
        onde = f"exercício {numero}"
        dados = _para_normalizar(exercicio)
        for erro in dados.get("erros_comuns", []):
            if not erro["retorno"]:
                problemas.append(f"{onde}: escreva o retorno do erro comum {erro['lance']}")
        if not dados.get("respostas"):
            problemas.append(f"{onde}: falta a resposta (jogue o lance certo no tabuleiro)")
            continue
        passo, achados = licoes.normalizar_exercicio(dados, onde)
        problemas += achados
        if not achados:
            # A orientação vem do arquivo (o professor escolheu o lado de baixo na posição)
            passo["orientacao"] = exercicio["orientacao"]
            passos.append(passo)
    licao = {"id": PREFIXO + limpo["id"], "titulo": limpo["titulo"], "resumo": limpo["resumo"],
             "autor": limpo["autor"], "passos": passos, "modulo": None}
    return licao, problemas


def limpar_arquivo(dados: object) -> dict:
    """O arquivo inteiro conferido e limpo (só as chaves conhecidas). Levanta ErroArquivo com os problemas."""
    problemas: list[str] = []
    if not isinstance(dados, dict) or dados.get("formato") != FORMATO:
        raise ErroArquivo(["não é um arquivo de lição do app de Xadrez"])
    versao = dados.get("versao")
    if not isinstance(versao, int) or isinstance(versao, bool) or versao < 1:
        raise ErroArquivo(["a versão do arquivo está estragada"])
    if versao > VERSAO_FORMATO:
        raise ErroArquivo(["ele foi feito numa versão mais nova do app; atualize o app para abrir"])
    uid = dados.get("id")
    if not isinstance(uid, str) or not UID.match(uid):
        problemas.append("a identificação do arquivo está estragada")
        uid = ""
    limpo = {"formato": FORMATO, "versao": VERSAO_FORMATO, "id": uid}
    for chave, maximo in LIMITES.items():
        limpo[chave] = limpar_texto(dados.get(chave), maximo, problemas, f"o texto \"{chave}\"")
    if not limpo["titulo"]:
        problemas.append("falta o título")
    criada = dados.get("criada_em")
    limpo["criada_em"] = criada[:19] if isinstance(criada, str) and re.match(r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d", criada) \
        else ""
    passos = dados.get("passos")
    if not isinstance(passos, list) or not passos:
        problemas.append("não há nenhum exercício")
        passos = []
    if len(passos) > MAX_EXERCICIOS:
        problemas.append(f"no máximo {MAX_EXERCICIOS} exercícios")
        passos = passos[:MAX_EXERCICIOS]
    limpo["passos"] = []
    for numero, bruto in enumerate(passos, start=1):
        exercicio = limpar_exercicio(bruto, numero, problemas)
        exercicio.pop("posicao_id", None)
        limpo["passos"].append(exercicio)
    if problemas:
        raise ErroArquivo(problemas)
    _, problemas = normalizar(limpo)
    if problemas:
        raise ErroArquivo(problemas)
    return limpo


def ler_texto(texto: str) -> dict:
    """O texto de um arquivo .xadrez-licao (lido na tela pelo FileReader) → o arquivo limpo."""
    if not isinstance(texto, str) or not texto.strip():
        raise ErroArquivo(["o arquivo está vazio"])
    if len(texto.encode("utf-8")) > MAX_BYTES:
        raise ErroArquivo([f"ele é grande demais (o máximo é {MAX_BYTES // 1024} KB)"])
    try:
        dados = json.loads(texto.lstrip("\ufeff"))
    except (ValueError, RecursionError):
        raise ErroArquivo(["o conteúdo está estragado (não é um JSON válido)"]) from None
    return limpar_arquivo(dados)


def texto_do_arquivo(limpo: dict) -> str:
    return json.dumps(limpo, ensure_ascii=False, indent=1) + "\n"


def salvar_arquivo(texto: str, titulo: str, pasta: Path) -> Path:
    """Grava `pasta/Lição - <título>.xadrez-licao` (com " (2)", " (3)"… se já existir)."""
    pasta.mkdir(parents=True, exist_ok=True)
    base = nome_seguro(f"Lição - {titulo}")
    arquivo = pasta / f"{base}{EXTENSAO}"
    n = 2
    while arquivo.exists():
        arquivo = pasta / f"{base} ({n}){EXTENSAO}"
        n += 1
    temporario = arquivo.with_name(arquivo.name + ".tmp")
    temporario.write_text(texto, encoding="utf-8")
    temporario.replace(arquivo)
    return arquivo


# ---- O banco do perfil ---------------------------------------------------------------------------------

class _Banco:
    def __init__(self, arquivo: Path | str | None, agora: Callable[[], datetime]):
        self.arquivo = arquivo or ":memory:"
        self.agora = agora
        self._trava = threading.RLock()
        self._conexao: sqlite3.Connection | None = None

    def _banco(self) -> sqlite3.Connection:
        if self._conexao is None:
            conexao = conectar(self.arquivo, compartilhada=True)
            migrar(conexao)
            self._conexao = conexao
        return self._conexao

    def fechar(self) -> None:
        with self._trava:
            if self._conexao is not None:
                self._conexao.close()
                self._conexao = None

    def _quando(self) -> str:
        return self.agora().isoformat(timespec="seconds")


# ---- As listas que o professor monta -------------------------------------------------------------------

def _rascunho(linha: sqlite3.Row) -> dict:
    exercicios = json.loads(linha["exercicios"] or "[]")
    return {"id": linha["id"], "uid": linha["uid"], "titulo": linha["titulo"], "resumo": linha["resumo"],
            "autor": linha["autor"], "exercicios": exercicios, "criada_em": linha["criada_em"],
            "atualizada_em": linha["atualizada_em"], "salva_em": linha["salva_em"]}


class ListasProfessor(_Banco):
    """O rascunho de cada lista (conferido de leve: os textos, o tamanho e a posição; as respostas e o
    Stockfish só ao conferir/salvar o arquivo)."""

    def __init__(self, arquivo: Path | str | None = None, motor=None, agora: Callable[[], datetime] = datetime.now):
        super().__init__(arquivo, agora)
        self.motor = motor
        self._notas: OrderedDict[str, conferencia_licoes.Notas] = OrderedDict()   # cache por FEN (128)

    def listar(self) -> list[dict]:
        with self._trava:
            linhas = self._banco().execute(
                "SELECT * FROM listas_professor ORDER BY atualizada_em DESC, id DESC").fetchall()
        return [{**{k: v for k, v in _rascunho(l).items() if k != "exercicios"},
                 "exercicios": len(json.loads(l["exercicios"] or "[]"))} for l in linhas]

    def obter(self, lista_id: int) -> dict:
        with self._trava:
            linha = self._banco().execute("SELECT * FROM listas_professor WHERE id = ?", (lista_id,)).fetchone()
        if linha is None:
            raise ErroPartida("Lista não encontrada.", 404)
        return _rascunho(linha)

    def _validar(self, dados: dict) -> dict:
        campos = {}
        for chave, maximo in LIMITES.items():
            if chave in dados and dados[chave] is not None:
                campos[chave] = limpar_texto(dados[chave], maximo, None, chave)
        if "titulo" in campos and not campos["titulo"]:
            raise ErroPartida('Dê um título à lista (por exemplo, "Garfos — aula 5").')
        if dados.get("exercicios") is not None:
            exercicios = dados["exercicios"]
            if not isinstance(exercicios, list):
                raise ErroPartida("A lista de exercícios está estragada.")
            if len(exercicios) > MAX_EXERCICIOS:
                raise ErroPartida(f"Uma lista tem no máximo {MAX_EXERCICIOS} exercícios.")
            limpos = []
            for numero, bruto in enumerate(exercicios, start=1):
                exercicio = limpar_exercicio(bruto, numero, None)
                conferida = conferir_fen(exercicio.get("fen", ""))
                if not conferida["ok"] or conferida["fim"]:
                    raise ErroPartida(f"O exercício {numero} não tem uma posição que vale para um exercício.")
                exercicio["fen"] = conferida["fen"]
                limpos.append(exercicio)
            campos["exercicios"] = json.dumps(limpos, ensure_ascii=False)
        return campos

    def criar(self, dados: dict) -> dict:
        campos = self._validar({"titulo": "", **dados})
        with self._trava:
            conexao = self._banco()
            if conexao.execute("SELECT COUNT(*) FROM listas_professor").fetchone()[0] >= MAX_LISTAS:
                raise ErroPartida(f"Já há {MAX_LISTAS} listas. Apague as que não usa mais.", 409)
            quando = self._quando()
            with conexao:
                cursor = conexao.execute(
                    "INSERT INTO listas_professor (uid, titulo, resumo, autor, exercicios, criada_em, atualizada_em)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (novo_uid(), campos["titulo"], campos.get("resumo", ""), campos.get("autor", ""),
                     campos.get("exercicios", "[]"), quando, quando))
        return self.obter(cursor.lastrowid)

    def atualizar(self, lista_id: int, dados: dict) -> dict:
        self.obter(lista_id)
        campos = self._validar(dados)
        if campos:
            sets = ", ".join(f"{c} = ?" for c in campos)
            with self._trava:
                conexao = self._banco()
                with conexao:
                    conexao.execute(f"UPDATE listas_professor SET {sets}, atualizada_em = ? WHERE id = ?",
                                    (*campos.values(), self._quando(), lista_id))
        return self.obter(lista_id)

    def apagar(self, lista_id: int) -> None:
        self.obter(lista_id)
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute("DELETE FROM listas_professor WHERE id = ?", (lista_id,))

    # ---- Conferir e montar o arquivo ----------------------------------------------------------------

    def arquivo_da_lista(self, lista: dict) -> dict:
        """O arquivo que sai desta lista (antes de conferir)."""
        return {"formato": FORMATO, "versao": VERSAO_FORMATO, "id": lista["uid"], "titulo": lista["titulo"],
                "resumo": lista["resumo"], "autor": lista["autor"], "criada_em": lista["criada_em"],
                "passos": [{k: v for k, v in e.items() if k != "posicao_id"} for e in lista["exercicios"]]}

    def _notas_de(self, board: chess.Board) -> conferencia_licoes.Notas:
        chave = board.fen()
        with self._trava:
            if chave in self._notas:
                self._notas.move_to_end(chave)
                return self._notas[chave]
        aval = conferencia_licoes.notas(self.motor, board)
        if len(aval) == board.legal_moves.count():
            with self._trava:
                self._notas[chave] = aval
                while len(self._notas) > 128:
                    self._notas.popitem(last=False)
        return aval

    def conferir(self, lista_id: int) -> dict:
        """As regras (licoes.py) e as respostas pelo Stockfish. {ok, problemas: [{exercicio, textos}], arquivo}."""
        lista = self.obter(lista_id)
        if not lista["exercicios"]:
            return {"ok": False, "problemas": [{"exercicio": None, "textos": ["Ponha pelo menos um exercício na lista."]}]}
        bruto = self.arquivo_da_lista(lista)
        por_exercicio: dict[int | None, list[str]] = {}

        def anotar(texto: str) -> None:
            achado = re.match(r"^exercício (\d+)(?:, [^:]*)?: (.*)$", texto)
            if achado:
                por_exercicio.setdefault(int(achado.group(1)), []).append(achado.group(2))
            else:
                por_exercicio.setdefault(None, []).append(texto[:1].upper() + texto[1:])

        try:
            limpo = limpar_arquivo(bruto)
        except ErroArquivo as erro:
            for texto in erro.problemas:
                anotar(texto)
            return {"ok": False, "problemas": _ordenar(por_exercicio)}
        if self.motor is None or not self.motor.disponivel:
            raise MotorIndisponivel("Sem o Stockfish não dá para conferir as respostas. Rode o instalar.bat.")
        licao, _ = normalizar(limpo)
        for numero, passo in enumerate(licao["passos"], start=1):
            for texto in conferencia_licoes.problemas_do_exercicio(passo, self._notas_de):
                anotar(f"exercício {numero}: {texto}")
        if por_exercicio:
            return {"ok": False, "problemas": _ordenar(por_exercicio)}
        return {"ok": True, "problemas": [], "arquivo": limpo}

    def marcar_salva(self, lista_id: int) -> None:
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute("UPDATE listas_professor SET salva_em = ? WHERE id = ?", (self._quando(), lista_id))


def _ordenar(por_exercicio: dict) -> list[dict]:
    chaves = sorted(por_exercicio, key=lambda n: -1 if n is None else n)
    return [{"exercicio": n, "textos": por_exercicio[n]} for n in chaves]


# ---- As lições que o aluno importou --------------------------------------------------------------------

class LicoesImportadas(_Banco):
    """As lições importadas de arquivos (várias ao mesmo tempo) e o progresso de cada uma (como o de
    `licoes_progresso`: a tentativa ao começar, o melhor número de estrelas ao concluir)."""

    def __init__(self, arquivo: Path | str | None = None, agora: Callable[[], datetime] = datetime.now):
        super().__init__(arquivo, agora)
        self._cache: dict[str, tuple[str, dict]] = {}   # uid -> (impressão, lição normalizada)

    def importar(self, texto: str) -> dict:
        """Confere e grava. A mesma lista de novo (o mesmo id) troca o conteúdo e mantém as estrelas."""
        limpo = ler_texto(texto)
        conteudo = json.dumps(limpo, ensure_ascii=False)
        marca = impressao(limpo["passos"])
        quando = self._quando()
        with self._trava:
            conexao = self._banco()
            antes = conexao.execute("SELECT impressao FROM licoes_importadas WHERE uid = ?", (limpo["id"],)).fetchone()
            if antes is None and conexao.execute("SELECT COUNT(*) FROM licoes_importadas").fetchone()[0] >= MAX_IMPORTADAS:
                raise ErroPartida(f"Já há {MAX_IMPORTADAS} lições importadas. Remova as que não usa mais.", 409)
            with conexao:
                conexao.execute(
                    "INSERT INTO licoes_importadas (uid, titulo, autor, conteudo, impressao, importada_em, atualizada_em)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (uid) DO UPDATE SET titulo = excluded.titulo,"
                    " autor = excluded.autor, conteudo = excluded.conteudo, impressao = excluded.impressao,"
                    " atualizada_em = excluded.atualizada_em",
                    (limpo["id"], limpo["titulo"], limpo["autor"], conteudo, marca, quando, quando))
            self._cache.pop(limpo["id"], None)
        situacao = "nova" if antes is None else ("igual" if antes["impressao"] == marca else "atualizada")
        log.info("Lição de professor importada (%s, %d exercícios, %s)", limpo["id"], len(limpo["passos"]), situacao)
        return {"id": PREFIXO + limpo["id"], "uid": limpo["id"], "titulo": limpo["titulo"],
                "exercicios": len(limpo["passos"]), "situacao": situacao}

    def listar(self) -> dict:
        with self._trava:
            linhas = self._banco().execute(
                "SELECT uid, titulo, autor, conteudo, importada_em, atualizada_em, status, estrelas, tentativas,"
                " concluida_em FROM licoes_importadas ORDER BY importada_em DESC, rowid DESC").fetchall()
        itens = []
        for linha in linhas:
            conteudo = json.loads(linha["conteudo"])
            situacao = {"concluida": "concluida", "iniciada": "iniciada"}.get(linha["status"], "disponivel")
            itens.append({"id": PREFIXO + linha["uid"], "uid": linha["uid"], "titulo": linha["titulo"],
                          "autor": linha["autor"], "resumo": conteudo.get("resumo", ""),
                          "exercicios": len(conteudo.get("passos", [])), "situacao": situacao,
                          "estrelas": linha["estrelas"], "importada_em": linha["importada_em"],
                          "atualizada_em": linha["atualizada_em"], "concluida_em": linha["concluida_em"]})
        concluidas = [i for i in itens if i["situacao"] == "concluida"]
        return {"licoes": itens, "total": {"licoes": len(itens), "concluidas": len(concluidas),
                                           "estrelas": sum(i["estrelas"] for i in itens), "estrelas_max": 3 * len(itens)}}

    def licao(self, licao_id: str) -> dict | None:
        """A lição normalizada para a condução (`prof:<uid>`), ou None."""
        uid = licao_id[len(PREFIXO):] if e_do_professor(licao_id) else ""
        with self._trava:
            linha = self._banco().execute("SELECT conteudo, impressao FROM licoes_importadas WHERE uid = ?",
                                          (uid,)).fetchone()
            if linha is None:
                return None
            guardada = self._cache.get(uid)
            if guardada and guardada[0] == linha["impressao"]:
                return guardada[1]
        licao, problemas = normalizar(json.loads(linha["conteudo"]))
        if problemas or not licao["passos"]:
            log.error("Lição importada %s com problemas: %s", uid, problemas)
            return None
        with self._trava:
            self._cache[uid] = (linha["impressao"], licao)
        return licao

    def progresso(self, licao_id: str) -> dict | None:
        uid = licao_id[len(PREFIXO):]
        with self._trava:
            linha = self._banco().execute("SELECT status, estrelas, tentativas FROM licoes_importadas WHERE uid = ?",
                                          (uid,)).fetchone()
        return dict(linha) if linha and linha["status"] else None

    def iniciar(self, licao_id: str) -> None:
        uid = licao_id[len(PREFIXO):]
        quando = self._quando()
        with self._trava:
            conexao = self._banco()
            with conexao:
                conexao.execute("UPDATE licoes_importadas SET tentativas = tentativas + 1,"
                                " status = COALESCE(status, 'iniciada'), iniciada_em = COALESCE(iniciada_em, ?)"
                                " WHERE uid = ?", (quando, uid))
                marcar_dia(conexao, "licao", quando)

    def concluir(self, licao_id: str, estrelas: int) -> dict:
        uid = licao_id[len(PREFIXO):]
        quando = self._quando()
        with self._trava:
            conexao = self._banco()
            antes = conexao.execute("SELECT status, estrelas FROM licoes_importadas WHERE uid = ?", (uid,)).fetchone()
            if antes is None:   # removida no meio da lição: nada a gravar
                return {"primeira_vez": True, "estrelas_antes": 0, "melhor": estrelas}
            primeira_vez = antes["status"] != "concluida"
            melhor = max(estrelas, antes["estrelas"])
            with conexao:
                conexao.execute("UPDATE licoes_importadas SET status = 'concluida', estrelas = ?,"
                                " concluida_em = COALESCE(concluida_em, ?) WHERE uid = ?", (melhor, quando, uid))
                marcar_dia(conexao, "licao", quando)
        return {"primeira_vez": primeira_vez, "estrelas_antes": antes["estrelas"], "melhor": melhor}

    def remover(self, licao_id: str) -> None:
        uid = licao_id[len(PREFIXO):] if e_do_professor(licao_id) else licao_id
        with self._trava:
            conexao = self._banco()
            with conexao:
                apagadas = conexao.execute("DELETE FROM licoes_importadas WHERE uid = ?", (uid,)).rowcount
                conexao.execute("DELETE FROM sessoes_treino WHERE tipo = 'licao' AND chave = ?", (PREFIXO + uid,))
            self._cache.pop(uid, None)
        if not apagadas:
            raise ErroPartida("Lição não encontrada.", 404)
