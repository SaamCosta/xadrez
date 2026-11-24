"""Chat com o professor (subfase 5.2): perguntas curtas sobre a posição do tabuleiro.

Regra de ouro (a mesma da 5.1): a IA não calcula xadrez. A cada pergunta, o app calcula com o
Stockfish o contexto da posição (os melhores lances com MultiPV, a avaliação e a linha de cada um) e,
se a pergunta cita um lance ("por que não posso jogar Cxe5?"), confere esse lance antes de enviar:
é permitido pelas regras? (se não, por quê); qual a melhor resposta do adversário; quanto ele perde
(a mesma classificação da análise) e o que o detector de táticas da 2.3 vê nele. A IA recebe tudo isso
como DADOS e só redige. A resposta passa pelo conferidor: frase com lance fora dos dados sai com um
aviso; se sobrar pouco, a resposta é recusada e o próximo provedor é tentado.

Modo "sem a resposta" (`esconder`): no "Tentar de novo" da revisão o aluno está procurando o lance
sozinho. Os DADOS não levam os melhores lances (só a avaliação em palavras e os lances que ele mesmo
citou), e o professor é instruído a não entregar a solução.

Onde fica o histórico:
- Revisão: tabela `chat_professor` (migração 7), ligada à partida e à posição; volta ao reabrir.
- Treinos (puzzles, lições, aberturas, finais): só na tela, enquanto ela está aberta (não grava nada).
  O servidor só aceita a pergunta quando não há exercício em andamento (o chat não entrega respostas).

Chaves de API: uma pergunta que parece ter uma chave (o prefixo de uma, ou uma chave já configurada) é
recusada antes de ir a qualquer lugar: não vai para a IA, para o banco nem para o log.
"""

import json
import logging
import re
import threading
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field

import chess
import chess.engine

from . import analise as an
from . import conferidor
from . import motivos as mo
from .explicacoes_ia import (NOMES_CLASSE, SISTEMA, _aceitar, _avaliacao, _linha_pt, _pecas, _sans_dos_motivos,
                             NOTA_DE_OUTROS, descricao_adversario, fatos_do_lance, limpar_markdown)
from .ia import ClienteIA, IAIndisponivel, normalizar
from .motor import PRIORIDADE_PARTIDA, Motor, MotorIndisponivel
from .notacao import pt_para_san, san_para_pt
from .partidas import ErroPartida, Partidas, agora_texto, fim_pelas_regras, lados_da_partida, ler_pgn
from .temas import nome_do_tema

log = logging.getLogger(__name__)

PROFUNDIDADE = 14       # busca de cada pergunta (o aluno está esperando)
TEMPO_MAXIMO_S = 2.5    # teto de cada busca
MULTIPV = 3             # os melhores lances mandados à IA
MAX_PERGUNTA = 300      # caracteres ("perguntas curtas")
MAX_CITADOS = 3         # lances da pergunta conferidos pelo computador
MAX_HISTORICO = 4       # pares pergunta/resposta da mesma posição mandados junto (para a conversa seguir)
MAX_RESPOSTA = 1500     # caracteres de uma resposta guardada ou mandada de volta no histórico
MAX_CACHE = 64          # posições e lances calculados guardados na memória
MAX_TOKENS = 1000

NOMES_PECA = {chess.KING: "rei", chess.QUEEN: "dama", chess.ROOK: "torre", chess.BISHOP: "bispo",
              chess.KNIGHT: "cavalo", chess.PAWN: "peão"}
FEMININO = {chess.QUEEN, chess.ROOK}
COR = {chess.WHITE: "brancas", chess.BLACK: "pretas"}
TIPOS_TREINO = ("puzzle", "licao", "abertura", "final", "analise")  # "analise": o Tabuleiro de análise (8.1)

REGRAS_CHAT = """Agora você conversa com o aluno sobre a posição do tabuleiro que ele está vendo. A cada pergunta chegam DADOS novos, calculados pelo computador para esta posição; use só eles.
- Responda em 2 a 5 frases curtas, num parágrafo só, direto ao que foi perguntado.
- Se a pergunta citar um lance, os DADOS dizem se ele é permitido e o que acontece depois dele: explique com isso.
- Se os DADOS não bastam para responder, diga com sinceridade que o computador não mostrou isso, em vez de adivinhar.
- Se a pergunta não for sobre xadrez, diga com gentileza que você só ajuda com o xadrez."""

PEDIDO_ESCONDER = ("ATENÇÃO: o aluno está tentando achar o melhor lance sozinho, como um exercício. Não diga qual é "
                   "o melhor lance nem a solução, mesmo que ele peça: os DADOS não trazem a solução de propósito. "
                   "Dê só pistas gerais (o que observar, que peça está atacada, o que o adversário quer) e incentive. "
                   "Se ele citou um lance, pode dizer se esse lance é bom ou ruim e por quê, pelos DADOS.")

# Começos de chaves de API conhecidos (Groq, OpenRouter, NVIDIA, OpenAI e parecidos) e um "token" longo
_PARECE_CHAVE = re.compile(r"(gsk_|sk-|nvapi-|xai-|Bearer\s)[A-Za-z0-9_\-]{6,}|(?=[A-Za-z0-9_\-]*\d)"
                           r"(?=[A-Za-z0-9_\-]*[A-Za-z])[A-Za-z0-9_\-]{32,}", re.I)
_LANCE_DA_PERGUNTA = re.compile(r"^(?P<peca>[RDTBCKQN])?(?P<de_col>[a-h])?(?P<de_lin>[1-8])?(?P<x>x)?"
                                r"(?P<casa>[a-h][1-8])(?:=?(?P<promo>[DTBCQRN]))?$")
PROMOCAO = {"D": chess.QUEEN, "Q": chess.QUEEN, "T": chess.ROOK, "R": chess.ROOK, "B": chess.BISHOP,
            "C": chess.KNIGHT, "N": chess.KNIGHT}


class ErroChat(ErroPartida):
    """Pergunta que não pode ser feita agora (a mensagem é amigável e nunca repete a pergunta)."""


def parece_chave(texto: str, chaves: list[str] = ()) -> bool:
    """A pergunta parece levar uma chave de API (de qualquer provedor ou uma das configuradas)."""
    if any(c and c in texto for c in chaves):
        return True
    return bool(_PARECE_CHAVE.search(texto))


# ---- Lances citados na pergunta ------------------------------------------------------------

def _o(tipo: int) -> str:
    return ("a " if tipo in FEMININO else "o ") + NOMES_PECA[tipo]


def descrever(board: chess.Board, lance: chess.Move) -> str:
    """O lance em palavras: "o cavalo de f3 vai para e5 e captura o peão"."""
    if board.is_castling(lance):
        return "roque " + ("pequeno, do lado do rei" if chess.square_file(lance.to_square) == 6
                           else "grande, do lado da dama")
    peca = board.piece_at(lance.from_square)
    texto = f"{_o(peca.piece_type)} de {chess.square_name(lance.from_square)} vai para {chess.square_name(lance.to_square)}"
    if board.is_en_passant(lance):
        texto += " e captura o peão en passant"
    elif board.is_capture(lance):
        texto += f" e captura {_o(board.piece_at(lance.to_square).piece_type)}"
    if lance.promotion:
        texto += f" e vira {NOMES_PECA[lance.promotion]}"
    return texto


def interpretar(board: chess.Board, texto: str) -> list[chess.Move]:
    """Os lances legais que `texto` pode ser nesta posição (português ou inglês; "cf3" = "Cf3")."""
    candidatos = [texto, *conferidor.leituras(texto)]
    if len(texto) > 2 and texto[0] in "rdtbckqn" and not texto.startswith(("O-O", "0-0")):
        maiuscula = texto[0].upper() + texto[1:]
        candidatos += [maiuscula, *conferidor.leituras(maiuscula)]
    encontrados: list[chess.Move] = []
    for candidato in candidatos:
        try:
            lance = board.parse_san(conferidor.normalizar(candidato))
        except ValueError:
            continue
        if lance not in encontrados:
            encontrados.append(lance)
    return encontrados


def _tipos_da_letra(letra: str | None) -> set[int]:
    if not letra:
        return {chess.PAWN}
    tipos = set()
    for leitura in {letra, pt_para_san(letra)}:
        tipos.add({"K": chess.KING, "Q": chess.QUEEN, "R": chess.ROOK, "B": chess.BISHOP, "N": chess.KNIGHT}
                  .get(leitura, -1))
    return tipos - {-1}


def por_que_ilegal(board: chess.Board, texto: str) -> str:
    """Por que o lance citado não pode ser jogado nesta posição (pelas regras, sem motor)."""
    vez, outro = COR[board.turn], COR[not board.turn]
    normal = conferidor.normalizar(texto)
    if normal.startswith("O-O"):
        lado = "pequeno" if normal == "O-O" else "grande"
        if not board.has_castling_rights(board.turn):
            return f"o roque {lado} não é mais possível: o rei ou a torre das {vez} já se moveram (ou foram capturados)"
        if board.is_check():
            return f"o roque não vale com o rei em xeque (as {vez} estão em xeque)"
        return (f"o roque {lado} não é possível agora: há peças entre o rei e a torre, ou o rei passaria "
                f"por uma casa atacada")
    texto = texto[0].upper() + texto[1:] if len(texto) > 2 and texto[0] in "rdtbckqn" else texto
    m = _LANCE_DA_PERGUNTA.match(conferidor.normalizar(texto).replace("=", ""))
    if not m:
        return "não deu para entender esse lance"
    casa = chess.parse_square(m["casa"])
    tipos = _tipos_da_letra(m["peca"])

    def combina(lance: chess.Move, b: chess.Board) -> bool:
        peca = b.piece_at(lance.from_square)
        if lance.to_square != casa or peca is None or peca.piece_type not in tipos:
            return False
        if m["de_col"] and chess.square_file(lance.from_square) != "abcdefgh".index(m["de_col"]):
            return False
        return not (m["de_lin"] and chess.square_rank(lance.from_square) != int(m["de_lin"]) - 1)

    pseudo = [lance for lance in board.pseudo_legal_moves if combina(lance, board)]
    if pseudo:
        peca = board.piece_at(pseudo[0].from_square)
        quem = f"{_o(peca.piece_type)} de {chess.square_name(pseudo[0].from_square)}"
        if peca.piece_type == chess.KING:
            return f"o rei não pode ir para {m['casa']}: a casa está atacada pelas {outro}"
        if board.is_check():
            return (f"as {vez} estão em xeque, e esse lance não tira o rei do xeque: {quem} não pode ir para "
                    f"{m['casa']} agora")
        ela = peca.piece_type in FEMININO
        return (f"{quem} está {'cravada' if ela else 'cravado'}: se {'ela' if ela else 'ele'} sair, o rei das "
                f"{vez} fica em xeque")
    # O lance seria do outro lado?
    trocado = board.copy(stack=False)
    trocado.turn = not board.turn
    trocado.ep_square = None
    if not trocado.is_check() and any(combina(lance, trocado) for lance in trocado.legal_moves):
        return f"esse lance seria das {outro}, mas agora é a vez das {vez}"
    nomes = " ou ".join(sorted(NOMES_PECA[t] for t in tipos))
    alvo = board.piece_at(casa)
    if alvo and alvo.color == board.turn:
        return f"a casa {m['casa']} está ocupada por uma peça das próprias {vez}"
    if m["x"] and not alvo:
        return f"não há nenhuma peça para capturar em {m['casa']}"
    if alvo and tipos == {chess.PAWN} and not m["x"]:
        return (f"a casa {m['casa']} está ocupada {'pela' if alvo.piece_type in FEMININO else 'pelo'} "
                f"{NOMES_PECA[alvo.piece_type]} das {outro}, e o peão não anda para uma casa ocupada "
                "(ele só captura na diagonal)")
    if not any(board.pieces(t, board.turn) for t in tipos):
        return f"as {vez} não têm {nomes} no tabuleiro"
    return f"nenhuma peça desse tipo ({nomes}) das {vez} chega a {m['casa']} nesta posição"


# Na pergunta, "e5 ou d4?" e "Cf3 e e5" citam lances: "e"/"ou" antes de uma casa não fazem dela só uma casa
CASA_NA_PERGUNTA = conferidor.CASA_DEPOIS_DE - {"e", "ou"}


def citados_na(pergunta: str) -> list[str]:
    """Os lances escritos na pergunta, sem repetir, na ordem."""
    achados = conferidor.achar_lances(pergunta, CASA_NA_PERGUNTA)
    return list(dict.fromkeys(lance for lance, _ in achados))[:MAX_CITADOS + 2]


# ---- Contas com o Stockfish ------------------------------------------------------------------

@dataclass
class Linha:
    score: chess.engine.PovScore  # a avaliação da posição em que a linha começa
    pv: list[chess.Move]


def _branco(score: chess.engine.PovScore) -> tuple[int | None, int | None]:
    """A avaliação do ponto de vista das brancas no formato do banco (cp, mate)."""
    branco = score.white()
    if branco.is_mate():
        return None, branco.mate()
    return branco.score(), None


def _texto_aval(score: chess.engine.PovScore) -> str:
    return _avaliacao(*_branco(score))


class Calculadora:
    """O Stockfish do app (a fila de motor.py), com o teto de tempo e um cache pequeno na memória:
    perguntar de novo sobre a mesma posição não refaz a busca."""

    def __init__(self, motor: Motor | None, limite: chess.engine.Limit | None = None):
        self.motor = motor
        self.limite = limite or chess.engine.Limit(depth=PROFUNDIDADE, time=TEMPO_MAXIMO_S)
        self._cache: OrderedDict = OrderedDict()
        self._trava = threading.Lock()

    def _guardado(self, chave, calcular: Callable):
        with self._trava:
            if chave in self._cache:
                self._cache.move_to_end(chave)
                return self._cache[chave]
        valor = calcular()
        with self._trava:
            self._cache[chave] = valor
            while len(self._cache) > MAX_CACHE:
                self._cache.popitem(last=False)
        return valor

    def _motor(self) -> Motor:
        if self.motor is None or not getattr(self.motor, "disponivel", True):
            raise MotorIndisponivel("O Stockfish não foi encontrado. Rode o instalar.bat.")
        return self.motor

    def melhores(self, board: chess.Board) -> list[Linha]:
        """Os MULTIPV melhores lances (o melhor primeiro), com a avaliação de cada um."""
        def calcular():
            infos = self._motor().analisar(board, self.limite, multipv=MULTIPV, jogo=("chat",),
                                           prioridade=PRIORIDADE_PARTIDA)
            return [Linha(info["score"], list(info.get("pv", []))[:an.PV_MAXIMO]) for info in infos]
        return self._guardado(("melhores", board.fen()), calcular)

    def posicao(self, board: chess.Board) -> Linha:
        """A avaliação e a linha de uma posição (as posições finais vêm das regras)."""
        def calcular():
            p = an.avaliar_posicao(self._motor(), board, self.limite, jogo=("chat",), prioridade=PRIORIDADE_PARTIDA)
            return Linha(p.score, p.pv)
        return self._guardado(("posicao", board.fen()), calcular)


# ---- Os DADOS ------------------------------------------------------------------------------------

@dataclass
class Contexto:
    """O que vai para a IA sobre a posição: as linhas "- …", os lances permitidos no texto e os citados."""
    fen: str
    dados: list[str] = field(default_factory=list)
    permitidos: list[str] = field(default_factory=list)
    citados: list[dict] = field(default_factory=list)  # para a tela: o que o computador conferiu


def _sans(board: chess.Board, lances: list[chess.Move]) -> list[str]:
    copia = board.copy(stack=False)
    sans = []
    for lance in lances:
        if not copia.is_legal(lance):
            break
        sans.append(copia.san(lance))
        copia.push(lance)
    return sans


def _texto_material(diferenca: int, cor: chess.Color) -> str:
    if diferenca == 0:
        return f"o material fica igual ao de agora para as {COR[cor]}"
    n = abs(diferenca)
    return (f"as {COR[cor]} ficam com {n} ponto{'s' if n > 1 else ''} de material a "
            f"{'mais' if diferenca > 0 else 'menos'} do que agora (peão = 1, cavalo e bispo = 3, torre = 5, dama = 9)")


def _fim_em_palavras(board: chess.Board) -> str | None:
    fim = fim_pelas_regras(board)
    if not fim:
        return None
    resultado, motivo = fim
    if motivo == "xeque-mate":
        return f"xeque-mate: as {COR[not board.turn]} venceram"
    return f"empate por {motivo}"


def analisar_citado(calc: Calculadora, board: chess.Board, lance: chess.Move, melhores: list[Linha],
                    cor_aluno: chess.Color | None,
                    adversario: str = "o computador") -> tuple[list[str], list[str], dict]:
    """Confere um lance citado que é legal em `board`: as linhas de DADOS, os lances permitidos e o
    resumo para a tela. `adversario`: como a frase da 2.3 chama o outro lado."""
    quem = board.turn
    san = board.san(lance)
    pt = san_para_pt(san)
    depois = board.copy(stack=False)
    depois.push(lance)
    dados = [f"  * {pt} ({descrever(board, lance)}): é permitido pelas regras."]
    permitidos = [san]
    resumo = {"texto": pt, "legal": True}
    fim = _fim_em_palavras(depois)
    if fim:
        dados.append(f"    - Depois dele a partida termina: {fim}.")
        resumo["classe"] = "melhor" if depois.is_checkmate() else None
        return dados, permitidos, resumo
    melhor = melhores[0] if melhores else None
    na_lista = next((i for i, l in enumerate(melhores) if l.pv and l.pv[0] == lance), None)
    if na_lista is not None:
        linha_depois = Linha(melhores[na_lista].score, melhores[na_lista].pv[1:])
    else:
        linha_depois = calc.posicao(depois)
    if melhor is not None and melhor.pv:
        c = an.classificar(melhor.score, linha_depois.score, quem, foi_o_melhor=(na_lista == 0))
        if na_lista == 0:
            dados.append("    - É o melhor lance desta posição, segundo o computador.")
        else:
            dados.append(f"    - O computador o classifica como {NOMES_CLASSE.get(c.classe, c.classe)}.")
        if c.mate_permitido:
            dados.append("    - Ele deixa o adversário com um xeque-mate forçado.")
        if c.mate_perdido:
            dados.append("    - Havia um xeque-mate forçado nesta posição, e com este lance ele escapa.")
        resumo["classe"] = c.classe
    else:
        c = None
    dados.append(f"    - Avaliação depois dele: {_texto_aval(linha_depois.score)}.")
    resposta = _sans(depois, linha_depois.pv)
    if resposta:
        dados.append(f"    - A melhor resposta do adversário é {san_para_pt(resposta[0])}. Linha do computador depois "
                     f"dele: {_linha_pt(depois.fen(), resposta)}.")
        permitidos += resposta
        fim_linha = mo.fim_da_linha(depois, linha_depois.pv[:len(resposta)])
        dados.append(f"    - Seguindo essa linha, {_texto_material(mo.material(fim_linha, quem) - mo.material(board, quem), quem)}.")
    if c is not None and c.classe not in ("melhor", "bom"):
        mate_contra = linha_depois.score.pov(not quem).mate()
        motivos = mo.motivos_da_tentativa(board.fen(), lance.uci(), linha_depois.pv, c.classe, c.mate_permitido,
                                          mate_contra if mate_contra and mate_contra > 0 else None)
        frase = mo.frase(motivos, c.classe, voce_jogou=(cor_aluno is None or quem == cor_aluno), so_jogado=True,
                         adversario=adversario)
        if frase:
            dados.append(f"    - O detector de táticas do app diz: {frase}")
            permitidos += _sans_dos_motivos(motivos)
    return dados, permitidos, resumo


def montar_contexto(calc: Calculadora, board: chess.Board, pergunta: str, *, cor_aluno: chess.Color | None,
                    descricao: list[str], esconder: bool = False, anterior: chess.Board | None = None,
                    ultimo: chess.Move | None = None, citados_antes: list[str] = (),
                    adversario: str = "o computador") -> Contexto:
    """Os DADOS de uma pergunta sobre `board`.

    `descricao`: linhas sobre onde o aluno está (a partida, o treino). `anterior`/`ultimo`: a posição de
    antes do último lance e esse lance (revisão), para conferir lances citados "no lugar" dele.
    `citados_antes`: lances citados nas perguntas anteriores sobre esta posição (continuam valendo).
    """
    ctx = Contexto(board.fen())
    vez = COR[board.turn]
    ctx.dados += descricao
    quem_vez = "" if cor_aluno is None else (" (o aluno)" if board.turn == cor_aluno else " (o adversário do aluno)")
    ctx.dados.append(f"- Agora é a vez das {vez}{quem_vez}." + (f" As {vez} estão em xeque." if board.is_check() else ""))
    fim = _fim_em_palavras(board)
    melhores: list[Linha] = []
    if fim:
        ctx.dados.append(f"- A partida terminou nesta posição: {fim}.")
    else:
        melhores = calc.melhores(board)
        if melhores:
            ctx.dados.append(f"- Avaliação da posição, segundo o computador: {_texto_aval(melhores[0].score)}.")
        if melhores and not esconder:
            ctx.dados.append(f"- Os melhores lances para as {vez} nesta posição, segundo o computador (Stockfish), "
                             "do melhor para o pior:")
            for n, linha in enumerate(melhores, 1):
                sans = _sans(board, linha.pv)
                if not sans:
                    continue
                lance = board.parse_san(sans[0])
                ctx.dados.append(f"  {n}. {san_para_pt(sans[0])} ({descrever(board, lance)}): "
                                 f"{_texto_aval(linha.score)}. Linha: {_linha_pt(board.fen(), sans)}.")
                ctx.permitidos += sans
    # Os lances citados (os desta pergunta primeiro)
    textos = list(dict.fromkeys([*citados_na(pergunta), *citados_antes]))[:MAX_CITADOS]
    if textos:
        ctx.dados.append("- Lances citados pelo aluno, conferidos pelo computador:")
    for texto in textos:
        lances = interpretar(board, texto)
        if lances and not fim:
            for lance in lances[:2]:
                dados, permitidos, resumo = analisar_citado(calc, board, lance, melhores, cor_aluno, adversario)
                ctx.dados += dados
                ctx.permitidos += permitidos
                ctx.citados.append(resumo)
            continue
        if fim:
            ctx.dados.append(f"  * {texto}: a partida já terminou nesta posição; não há lances.")
            ctx.citados.append({"texto": texto, "legal": False, "motivo": "a partida já terminou"})
            continue
        if ultimo is not None and anterior is not None:
            if any(l == ultimo for l in interpretar(anterior, texto)):
                pt = san_para_pt(anterior.san(ultimo))
                ctx.dados.append(f"  * {pt}: é o último lance jogado, o que levou a esta posição (veja a análise "
                                 "dele acima).")
                ctx.citados.append({"texto": pt, "legal": True, "jogado": True})
                continue
            no_lugar = interpretar(anterior, texto)
            if no_lugar:
                lance = no_lugar[0]
                ctx.dados.append(f"  * {san_para_pt(anterior.san(lance))} não pode ser jogado agora, mas podia ser "
                                 f"jogado no lugar do último lance ({san_para_pt(anterior.san(ultimo))}), na posição "
                                 "de antes dele:")
                dados, permitidos, resumo = analisar_citado(calc, anterior, lance, calc.melhores(anterior), cor_aluno,
                                                            adversario)
                ctx.dados += dados
                ctx.permitidos += permitidos
                ctx.citados.append(resumo | {"no_lugar": True})
                continue
        motivo = por_que_ilegal(board, texto)
        ctx.dados.append(f"  * {texto}: NÃO é permitido nesta posição: {motivo}.")
        ctx.citados.append({"texto": texto, "legal": False, "motivo": motivo})
    ctx.dados.append(f"- Peças no tabuleiro: {_pecas(board)}.")
    ctx.dados.append(f"- Posição (FEN): {board.fen()}")
    return ctx


def montar_mensagens(ctx: Contexto, pergunta: str, historico: list[dict], esconder: bool) -> list[dict]:
    mensagens = [{"role": "system", "content": SISTEMA + "\n\n" + REGRAS_CHAT}]
    for par in historico[-MAX_HISTORICO:]:
        mensagens.append({"role": "user", "content": f"PERGUNTA DO ALUNO: {par['pergunta']}"})
        mensagens.append({"role": "assistant", "content": par["resposta"][:MAX_RESPOSTA]})
    pedido = "Responda à pergunta do aluno, como professor, usando só os DADOS."
    if esconder:
        pedido = PEDIDO_ESCONDER + "\n" + pedido
    mensagens.append({"role": "user", "content": "DADOS (calculados agora pelo computador)\n" + "\n".join(ctx.dados)
                      + f"\n\nPERGUNTA DO ALUNO: {pergunta}\n\n{pedido}"})
    return mensagens


# ---- O professor ------------------------------------------------------------------------------

def _cor(nome: str | None) -> chess.Color | None:
    return {"brancas": chess.WHITE, "pretas": chess.BLACK}.get(nome or "")


def _ler_lista(texto: str | None) -> list:
    try:
        valor = json.loads(texto) if texto else []
    except ValueError:
        return []
    return valor if isinstance(valor, list) else []


def _publico(linha) -> dict:
    return {"id": linha["id"], "ply": linha["ply"], "tentativa": bool(linha["tentativa"]),
            "pergunta": linha["pergunta"], "resposta": linha["resposta"], "provedor": linha["provedor"],
            "nome": linha["nome"], "modelo": linha["modelo"], "avisos": _ler_lista(linha["avisos"]),
            "citados": _ler_lista(linha["citados"]), "criada_em": linha["criada_em"], "origem": "ia"}


class ChatProfessor:
    """As perguntas ao professor: na revisão (com o histórico no banco) e nos treinos (sem gravar)."""

    def __init__(self, partidas: Partidas, cliente: ClienteIA, motor: Motor | None,
                 treinos: dict | None = None, limite: chess.engine.Limit | None = None):
        self.partidas = partidas
        self.cliente = cliente
        self.calc = Calculadora(motor, limite)
        self.treinos = treinos or {}

    # ---- Estado da IA e a pergunta ---------------------------------------------------------

    def estado_ia(self) -> dict:
        ia = normalizar(self.cliente.config())
        return {"ligada": ia["ligada"], "com_chave": sum(1 for p in ia["provedores"].values() if p["chave"])}

    def _limpar_pergunta(self, pergunta: str) -> str:
        pergunta = re.sub(r"\s+", " ", str(pergunta or "")).strip()
        if not pergunta:
            raise ErroChat("Escreva uma pergunta.")
        if len(pergunta) > MAX_PERGUNTA:
            raise ErroChat(f"A pergunta ficou longa. Faça perguntas curtas (até {MAX_PERGUNTA} letras).")
        chaves = [p["chave"] for p in normalizar(self.cliente.config())["provedores"].values()]
        if parece_chave(pergunta, chaves):
            raise ErroChat("Parece que a pergunta tem uma chave de API. As chaves ficam só em Configurações: "
                           "a pergunta não foi enviada nem guardada.")
        return pergunta

    def _sem_ia(self) -> dict | None:
        """A mensagem amigável quando a IA está desligada ou sem chave (aí nem o Stockfish é usado)."""
        estado = self.estado_ia()
        if not estado["ligada"]:
            return {"ok": False, "erro": "A IA está desligada. Você pode ligá-la em Configurações.", "configurar": True}
        if not estado["com_chave"]:
            return {"ok": False, "erro": "Nenhum provedor de IA tem chave. Cole uma chave em Configurações.",
                    "configurar": True}
        return None

    def _responder(self, pergunta: str, historico: list[dict], montar: Callable[[], Contexto],
                   esconder: bool) -> tuple[dict | None, dict | None]:
        """(resposta, None) ou (None, falha amigável)."""
        falha = self._sem_ia()
        if falha:
            return None, falha
        try:
            ctx = montar()
        except MotorIndisponivel:
            return None, {"ok": False, "erro": "O motor de xadrez (Stockfish) não respondeu agora, e sem ele o "
                                               "professor não consegue olhar a posição. Tente de novo."}
        mensagens = montar_mensagens(ctx, pergunta, historico, esconder)
        dados = {"permitidos": ctx.permitidos, "fen": ctx.fen}
        avisos: list[str] = []
        try:
            resposta = self.cliente.conversar(mensagens, max_tokens=MAX_TOKENS, aceitar=_aceitar(dados, avisos))
        except IAIndisponivel as erro:
            return None, {"ok": False, "erro": erro.mensagem, "tentativas": [t.publico() for t in erro.tentativas],
                          "configurar": all(t.motivo in ("sem_chave", "chave") for t in erro.tentativas)}
        texto = limpar_markdown(resposta.texto)[:MAX_RESPOSTA]
        return {"pergunta": pergunta, "resposta": texto, "provedor": resposta.provedor, "nome": resposta.nome,
                "modelo": resposta.modelo, "avisos": list(avisos), "citados": ctx.citados, "origem": "ia"}, None

    # ---- Revisão -------------------------------------------------------------------------------

    def _partida(self, partida_id: int):
        linhas = self.partidas.consultar("SELECT * FROM partidas WHERE id = ?", (partida_id,))
        if not linhas:
            raise ErroPartida("Partida não encontrada.", 404)
        return linhas[0]

    def historico(self, partida_id: int) -> dict:
        self._partida(partida_id)
        linhas = self.partidas.consultar("SELECT * FROM chat_professor WHERE partida_id = ? ORDER BY id", (partida_id,))
        return {"ia": self.estado_ia(), "mensagens": [_publico(l) for l in linhas]}

    def perguntar_partida(self, partida_id: int, ply: int, pergunta: str, tentativa: bool = False) -> dict:
        """Uma pergunta sobre a posição depois de `ply` lances da partida. `tentativa`: no "Tentar de novo"
        (a posição de antes do lance ply + 1, sem mostrar a resposta)."""
        partida = self._partida(partida_id)
        if partida["resultado"] == "*":
            raise ErroChat("O professor conversa sobre partidas terminadas. Termine a partida primeiro.", 409)
        pergunta = self._limpar_pergunta(pergunta)
        board_final = ler_pgn(partida["pgn"], partida["fen_inicial"])
        lances = list(board_final.move_stack)
        if not 0 <= ply <= len(lances) or (tentativa and ply >= len(lances)):
            raise ErroChat("Essa posição não existe nesta partida.", 404)
        inicial = chess.Board(partida["fen_inicial"]) if partida["fen_inicial"] else chess.Board()
        posicoes = [inicial.copy(stack=False)]
        for lance in lances:
            b = posicoes[-1].copy(stack=False)
            b.push(lance)
            posicoes.append(b)
        board = posicoes[ply]
        cor_aluno = _cor(partida["cor_jogador"]) if partida["cor_jogador"] else chess.WHITE
        lados = lados_da_partida(partida)
        anteriores = self.partidas.consultar(
            "SELECT pergunta, resposta FROM chat_professor WHERE partida_id = ? AND ply = ? AND tentativa = ?"
            " ORDER BY id DESC LIMIT ?", (partida_id, ply, int(tentativa), MAX_HISTORICO))
        historico = [{"pergunta": l["pergunta"], "resposta": l["resposta"]} for l in reversed(anteriores)]

        def montar() -> Contexto:
            descricao, permitidos = self._descricao_partida(partida, partida_id, ply, tentativa, posicoes, lances,
                                                            cor_aluno, lados)
            citados_antes = [c for par in historico for c in citados_na(par["pergunta"])]
            ultimo = lances[ply - 1] if ply > 0 and not tentativa else None
            ctx = montar_contexto(self.calc, board, pergunta, cor_aluno=cor_aluno, descricao=descricao,
                                  esconder=tentativa, anterior=posicoes[ply - 1] if ultimo else None, ultimo=ultimo,
                                  citados_antes=citados_antes, adversario=lados["adversario"])
            ctx.permitidos += permitidos
            return ctx

        resposta, falha = self._responder(pergunta, historico, montar, esconder=tentativa)
        if falha:
            return falha
        cursor = self.partidas.executar(
            "INSERT INTO chat_professor (partida_id, ply, tentativa, fen, pergunta, resposta, provedor, nome, modelo,"
            " avisos, citados, criada_em) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (partida_id, ply, int(tentativa), board.fen(), pergunta, resposta["resposta"], resposta["provedor"],
             resposta["nome"], resposta["modelo"], json.dumps(resposta["avisos"], ensure_ascii=False),
             json.dumps(resposta["citados"], ensure_ascii=False), agora_texto()))
        log.info("Chat: pergunta na partida %d (posição %d%s) respondida por %s", partida_id, ply,
                 ", tentar de novo" if tentativa else "", resposta["nome"])
        linha = self.partidas.consultar("SELECT * FROM chat_professor WHERE id = ?", (cursor.lastrowid,))[0]
        return {"ok": True, "conversa": _publico(linha)}

    def _descricao_partida(self, partida, partida_id: int, ply: int, tentativa: bool, posicoes: list,
                           lances: list, cor_aluno: chess.Color, lados: dict) -> tuple[list[str], list[str]]:
        """As linhas sobre a partida e o lance que levou à posição (a análise gravada, se houver).
        Numa partida importada (5.3) o adversário é uma pessoa (sem nível; o nome não vai para a IA)."""
        if lados["humano"]:
            descricao = [NOTA_DE_OUTROS] if lados.get("de_outros") else []
            descricao.append(f"- O aluno jogou com as {COR[cor_aluno]} {descricao_adversario(lados)}. "
                             "Ele está revendo a partida.")
        else:
            nivel = f" no nível {partida['nivel']} (de 1 a 8)" if partida["nivel"] else ""
            descricao = [f"- O aluno joga com as {COR[cor_aluno]} contra o computador{nivel}. Ele está revendo a partida."]
        permitidos: list[str] = []
        analisadas = self.partidas.consultar("SELECT * FROM analises_lances WHERE partida_id = ? ORDER BY ply",
                                             (partida_id,))
        if len(analisadas) != len(lances):
            analisadas = []
        motivos = an.motivos_gravados(self.partidas, partida_id, analisadas) if analisadas else []
        if tentativa:
            jogado = posicoes[ply].san(lances[ply])
            linha = analisadas[ply] if analisadas else None
            classe = f", que o computador classificou como {NOMES_CLASSE.get(linha['classificacao'], '')}" if linha else ""
            descricao.append(f"- Esta é a posição de antes do lance {san_para_pt(jogado)} que o aluno "
                             f"jogou na partida{classe}. Ele está tentando achar um lance melhor.")
            permitidos.append(jogado)
            if linha:
                frase = mo.frase(motivos[ply], linha["classificacao"], voce_jogou=True, so_jogado=True,
                                 adversario=lados["adversario"])
                if frase:
                    descricao.append(f"- O que o detector de táticas viu no lance da partida: {frase}")
                    permitidos += [s for m in motivos[ply] if m.get("lance") == "jogado"
                                   for s in _sans_dos_motivos([m])]
            return descricao, permitidos
        if ply == 0:
            descricao.append("- Posição mostrada: a posição inicial da partida, antes do primeiro lance.")
            return descricao, permitidos
        san = posicoes[ply - 1].san(lances[ply - 1])
        quem = "do aluno" if posicoes[ply - 1].turn == cor_aluno else (
            "do adversário" if lados["humano"] else "do computador")
        descricao.append(f"- Posição mostrada: depois do lance {san_para_pt(san)} ({quem}). O último lance foi este.")
        permitidos.append(san)
        if analisadas:
            fatos = fatos_do_lance(analisadas, ply - 1, motivos[ply - 1], cor_aluno, lados)
            descricao.append("- A análise da partida sobre esse último lance:")
            descricao += ["  " + d for d in fatos["dados"] if not d.startswith(("- Peças", "- Posição antes", "- Atenção"))]
            permitidos += fatos["permitidos"]
        return descricao, permitidos

    # ---- Treinos -------------------------------------------------------------------------------

    def perguntar_treino(self, tipo: str, fen: str, pergunta: str, historico: list[dict] | None = None,
                         sessao: int | None = None, abertura: str | None = None) -> dict:
        """Uma pergunta sobre a posição de um treino. Nada é gravado; o histórico vem da tela."""
        if tipo not in TIPOS_TREINO:
            raise ErroChat("Treino desconhecido.")
        pergunta = self._limpar_pergunta(pergunta)
        try:
            board = chess.Board(fen)
        except ValueError:
            raise ErroChat("Posição inválida.") from None
        if not board.is_valid():
            raise ErroChat("Posição inválida.")
        descricao, cor_aluno = self._treino(tipo, sessao, abertura)
        pares = []
        for par in (historico or [])[-MAX_HISTORICO:]:
            if isinstance(par, dict) and isinstance(par.get("pergunta"), str) and isinstance(par.get("resposta"), str):
                p = par["pergunta"][:MAX_PERGUNTA]
                if not parece_chave(p):
                    pares.append({"pergunta": p, "resposta": par["resposta"][:MAX_RESPOSTA]})

        def montar() -> Contexto:
            citados_antes = [c for par in pares for c in citados_na(par["pergunta"])]
            return montar_contexto(self.calc, board, pergunta, cor_aluno=cor_aluno, descricao=descricao,
                                   citados_antes=citados_antes)

        resposta, falha = self._responder(pergunta, pares, montar, esconder=False)
        if falha:
            return falha
        log.info("Chat: pergunta no treino (%s) respondida por %s", tipo, resposta["nome"])
        return {"ok": True, "conversa": resposta}

    def _treino(self, tipo: str, sessao: int | None, abertura: str | None) -> tuple[list[str], chess.Color | None]:
        """Onde o aluno está e a cor dele. Recusa a pergunta se houver um exercício em andamento."""
        em_andamento = ErroChat("Termine o exercício primeiro: durante ele, o professor não pode ajudar "
                                "(seria entregar a resposta).", 409)
        if tipo == "analise":
            # O Tabuleiro de análise (8.1): uma posição qualquer, montada ou de um PGN, sem exercício nem aluno
            return (["- A posição está no tabuleiro de análise do app: o usuário (um professor de xadrez ou um "
                     "aluno) montou a posição ou abriu uma partida e quer entender a posição. Explique para as "
                     "brancas e para as pretas, chamando os lados de \"as brancas\" e \"as pretas\"."], None)
        treino = self.treinos.get(tipo)
        if treino is None:
            raise ErroChat("Este treino não está disponível.", 404)
        if tipo == "puzzle":
            t = treino.tentativa(int(sessao or 0))
            if not t.terminou:
                raise em_andamento
            temas = ", ".join(nome_do_tema(tema) for tema in t.puzzle.get("temas", [])[:4])
            return ([f"- O aluno acabou de fazer um puzzle (exercício de tática) jogando com as {t.puzzle['cor']}."
                     f" Temas do puzzle: {temas}. O puzzle já terminou."], _cor(t.puzzle["cor"]))
        if tipo == "licao":
            s = treino.sessao(int(sessao or 0))
            if not (s.terminou or s.resolvido or s.puzzle_feito):
                raise em_andamento
            if s.licao["id"].startswith("prof:"):
                # Lição de um professor (8.4): o título é texto livre de outra pessoa (pode ter nomes) e não vai
                return ([f"- O aluno está numa lista de exercícios feita por um professor (exercício {s.passo + 1} de "
                         f"{len(s.licao['passos'])})."], None)
            return ([f"- O aluno está numa lição do app: \"{s.licao['titulo']}\" (passo {s.passo + 1} de "
                     f"{len(s.licao['passos'])})."], None)
        if tipo == "final":
            s = treino.sessao(int(sessao or 0))
            if not s.terminou:
                raise em_andamento
            return ([f"- O aluno acabou de treinar o final \"{s.final['titulo']}\" (a tentativa terminou)."],
                    s.board.root().turn)
        # abertura: no Aprender não há sessão (a tela mostra tudo); no Praticar/Revisão, só depois da linha
        if sessao is not None:
            s = treino.sessao(int(sessao))
            if not (s.terminou or (s.modo == "revisao" and s.resolvido)):
                raise em_andamento
            ab = s.abertura
        else:
            ab = treino.conteudo.aberturas.get(str(abertura or ""))
            if ab is None:
                raise ErroChat("Abertura não encontrada.", 404)
        return ([f"- O aluno está estudando a abertura \"{ab['titulo']}\" do repertório do app, jogando com as "
                 f"{ab['cor']}."], _cor(ab["cor"]))
