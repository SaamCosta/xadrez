"""Explicações da IA na revisão (subfase 5.1): "Explicar com IA" (por lance) e "Resumo da partida".

Regra de ouro: a IA não calcula xadrez. Ela recebe o que o app já sabe (a FEN, o lance jogado, o
melhor lance, as linhas do computador em português, as avaliações em palavras, a classificação, os
motivos da 2.3 e a frase automática) e só redige. Os lances que ela cita passam pelo conferidor:
frases com lance fora dos dados saem do texto; se sobrar pouco, a resposta é recusada e o próximo
provedor é tentado. Se nenhum responder, vale a frase automática da 2.3.

Cache: `analises_lances.explicacao_ia` e `analises_partidas.resumo_ia` (migração 6) guardam um JSON
com o texto e a `chave` (um hash das mensagens enviadas). Se a análise for refeita e os dados
mudarem, a chave não bate e a explicação antiga deixa de ser mostrada.
"""

import hashlib
import json
import logging
import re

import chess

from . import analise as an
from . import conferidor
from . import motivos as mo
from .adversario import win_pct
from .ia import ClienteIA, IAIndisponivel, RespostaRejeitada, normalizar
from .notacao import san_para_pt, texto_lances_pt
from .partidas import NOME_ORIGEM, ErroPartida, Partidas, agora_texto, texto_ritmo

log = logging.getLogger(__name__)

# Aumentar quando o prompt mudar: as explicações guardadas são refeitas ao pedir.
# 2 (subfase 5.3): nas partidas importadas o adversário é uma pessoa (sem nível).
VERSAO_PROMPT = 2
PROPORCAO_MINIMA = 0.5  # se o conferidor tirar mais da metade do texto, a resposta é recusada
MAX_MOMENTOS = 6  # lances do jogador mandados no resumo da partida

NOMES_CLASSE = {
    "melhor": "o melhor lance (o mesmo que o computador escolheria)",
    "bom": "um bom lance",
    "imprecisao": "uma imprecisão (?!): um lance um pouco pior que o melhor",
    "erro": "um erro (?): perdeu boa parte da vantagem",
    "capivarada": "uma capivarada (??): um erro muito grave",
}
NOMES_CURTOS = {"melhor": "melhor", "bom": "bom", "imprecisao": "imprecisão", "erro": "erro",
                "capivarada": "capivarada"}
SIMBOLOS = {"imprecisao": "?!", "erro": "?", "capivarada": "??"}
NOMES_PECAS = {chess.KING: ("rei", "reis"), chess.QUEEN: ("dama", "damas"), chess.ROOK: ("torre", "torres"),
               chess.BISHOP: ("bispo", "bispos"), chess.KNIGHT: ("cavalo", "cavalos"), chess.PAWN: ("peão", "peões")}

SISTEMA = """Você é um professor de xadrez paciente e animado. Seu aluno sabe as regras, mas ficou muito tempo sem jogar: explique como para um iniciante, em português do Brasil, com frases curtas e sem jargão. Se usar um termo como "garfo", "cravada" ou "peça pendurada", explique em poucas palavras o que é.

Regras que você nunca quebra:
1. Você não calcula xadrez. Tudo o que se sabe da posição está nos DADOS, que vêm do computador (Stockfish) e do detector de táticas do app. Não invente lances, ameaças nem variantes, e não diga nada que os DADOS não sustentem.
2. Só cite lances que aparecem nos DADOS, escritos exatamente como lá, na notação em português: R = rei, D = dama, T = torre, B = bispo, C = cavalo, peão sem letra, O-O = roque. Para falar de uma casa, escreva "a casa e5" ou "em e5".
3. Não fale de centipeões, porcentagens nem números de avaliação: diga "vantagem pequena", "posição ganha" e assim por diante.
4. Responda só com o texto pedido, sem títulos e sem markdown (nada de asteriscos)."""


# ---- Textos dos dados -------------------------------------------------------------------------

def _sans_da_linha(fen: str, sans: str) -> list[str]:
    """Os lances da linha (SAN inglês) que são legais a partir da posição, na ordem."""
    board = chess.Board(fen)
    resultado = []
    for lance in mo.linha_de_san(board, sans or ""):
        resultado.append(board.san(lance))
        board.push(lance)
    return resultado


def _linha_pt(fen: str, sans: list[str]) -> str:
    board = chess.Board(fen)
    return texto_lances_pt(sans, board.fullmove_number, board.turn == chess.WHITE)


def _avaliacao(cp: int | None, mate: int | None) -> str:
    """A avaliação (do ponto de vista das brancas, como no banco) em palavras."""
    if mate is not None:
        if mate == 0:
            return "xeque-mate no tabuleiro"
        lado, n = ("as brancas", mate) if mate > 0 else ("as pretas", -mate)
        return f"{lado} têm xeque-mate forçado em {n} lance{'s' if n > 1 else ''}"
    win = win_pct(max(-1000, min(1000, cp or 0)))
    lado = "das brancas" if win >= 50 else "das pretas"
    folga = abs(win - 50)
    if folga < 5:
        return "posição equilibrada"
    if folga < 15:
        return f"pequena vantagem {lado}"
    if folga < 33:
        return f"vantagem clara {lado}"
    return f"posição ganha para as {'brancas' if win >= 50 else 'pretas'}"


def _pecas(board: chess.Board) -> str:
    partes = []
    for cor, nome in ((chess.WHITE, "brancas"), (chess.BLACK, "pretas")):
        grupos = []
        for tipo in (chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN):
            casas = [chess.square_name(c) for c in board.pieces(tipo, cor)]
            if casas:
                singular, plural = NOMES_PECAS[tipo]
                lista = casas[0] if len(casas) == 1 else ", ".join(casas[:-1]) + " e " + casas[-1]
                grupos.append(f"{singular if len(casas) == 1 else plural} em {lista}")
        partes.append(f"{nome}: " + "; ".join(grupos))
    return " | ".join(partes)


def _motivos_pt(motivos: list[dict]) -> list[dict]:
    """Os motivos da 2.3 com os lances em português (as chaves "san…" e "roque")."""
    def trocar(valor, chave=""):
        if isinstance(valor, dict):
            return {k: trocar(v, k) for k, v in valor.items()}
        if isinstance(valor, list):
            return [trocar(v, chave) for v in valor]
        if isinstance(valor, str) and (chave.startswith("san") or chave == "roque"):
            return san_para_pt(valor)
        return valor
    return [trocar(m) for m in motivos]


def _sans_dos_motivos(motivos: list[dict]) -> list[str]:
    encontrados = []

    def juntar(valor, chave=""):
        if isinstance(valor, dict):
            for k, v in valor.items():
                juntar(v, k)
        elif isinstance(valor, list):
            for v in valor:
                juntar(v, chave)
        elif isinstance(valor, str) and (chave.startswith("san") or chave == "roque"):
            encontrados.append(valor)
    juntar(motivos)
    return encontrados


def _rotulo(fen: str, san: str) -> str:
    board = chess.Board(fen)
    return f"{board.fullmove_number}.{'' if board.turn == chess.WHITE else '..'} {san_para_pt(san)}"


def chave_das(mensagens: list[dict]) -> str:
    texto = json.dumps({"versao": VERSAO_PROMPT, "mensagens": mensagens}, ensure_ascii=False, sort_keys=True)
    return hashlib.sha256(texto.encode("utf-8")).hexdigest()[:24]


# ---- Um lance ---------------------------------------------------------------------------------

def _humano(lados: dict | None) -> bool:
    return bool(lados and lados.get("humano"))


def descricao_adversario(lados: dict | None) -> str:
    """O adversário para os DADOS: o computador do app (com o nível) ou uma pessoa, de uma partida importada.
    O nome do adversário e a conta do aluno nunca vão para a IA (só o site, o ritmo e os ratings)."""
    if not _humano(lados):
        nivel = lados.get("nivel") if lados else None
        return f"contra o computador no nível {nivel} (de 1 a 8)" if nivel else "contra o computador"
    if lados.get("origem") == "pgn":
        partes = ["contra outra pessoa, numa partida importada de um arquivo PGN"]
    else:
        site = NOME_ORIGEM.get(lados.get("origem"), "um site de xadrez")
        partes = [f"contra outra pessoa, numa partida jogada no {site}"]
    ritmo = texto_ritmo(lados.get("ritmo"), lados.get("tempo_base_s"), lados.get("incremento_s"))
    extras = [f"ritmo {ritmo}"] if ritmo else []
    if lados.get("jogador_rating"):
        extras.append(f"rating do aluno {lados['jogador_rating']}")
    if lados.get("adversario_rating"):
        extras.append(f"rating do adversário {lados['adversario_rating']}")
    if extras:
        partes.append(f"({'; '.join(extras)})")
    return " ".join(partes)


# Partida entre outras pessoas (8.1): os DADOS continuam falando do "aluno" (o lado das brancas), com este aviso
NOTA_DE_OUTROS = ("- Atenção: esta partida NÃO é do aluno. É uma partida entre outras pessoas, importada de um "
                  "arquivo PGN para ele estudar. Nestes DADOS, \"o aluno\" quer dizer o lado das brancas e "
                  "\"o adversário\", o lado das pretas. Ao escrever, não diga \"você\" sobre os lances: diga "
                  "\"as brancas\" e \"as pretas\".")


def de_outros(lados: dict | None) -> bool:
    return bool(lados and lados.get("de_outros"))


def fatos_do_lance(linhas: list, i: int, motivos: list[dict], cor_jogador: chess.Color,
                   lados: dict | None = None) -> dict:
    """Os DADOS de um lance analisado (uma lista de linhas "- …"), os lances que eles citam (SAN inglês),
    a frase da 2.3 e a classificação. Usado na explicação do lance e no chat com o professor (5.2).
    `lados` (partidas.lados_da_partida): numa partida importada, o adversário é uma pessoa."""
    linha = linhas[i]
    fen = linha["fen_antes"]
    board = chess.Board(fen)
    quem = board.turn
    lance = chess.Move.from_uci(linha["lance_uci"])
    depois = board.copy(stack=False)
    depois.push(lance)
    classe = linha["classificacao"]
    melhor_san = None
    if linha["melhor_uci"]:
        melhor = chess.Move.from_uci(linha["melhor_uci"])
        melhor_san = board.san(melhor) if board.is_legal(melhor) else None
    pv = _sans_da_linha(fen, linha["pv_san"])
    seguinte = linhas[i + 1] if i + 1 < len(linhas) and linhas[i + 1]["ply"] == linha["ply"] + 1 else None
    resposta = _sans_da_linha(depois.fen(), seguinte["pv_san"]) if seguinte else []
    do_aluno = quem == cor_jogador
    cor = "brancas" if quem == chess.WHITE else "pretas"
    humano = _humano(lados)
    adversario = "o adversário do aluno (uma pessoa)" if humano else "o computador, adversário do aluno"

    dados = [NOTA_DE_OUTROS] if de_outros(lados) else []
    dados += [
        f"- Quem jogou: {'o aluno (fale com ele usando você)' if do_aluno else adversario}, com as {cor}.",
        f"- Lance jogado: {_rotulo(fen, linha['lance_san'])}. O computador classificou como {NOMES_CLASSE.get(classe, classe)}.",
    ]
    if melhor_san and classe != "melhor":
        dados.append(f"- Melhor lance segundo o computador: {san_para_pt(melhor_san)}.")
    if pv:
        dados.append(f"- Linha do computador a partir da posição de antes do lance (começa pelo melhor lance): {_linha_pt(fen, pv)}.")
    if resposta:
        dados.append(f"- Linha do computador depois do lance jogado (a melhor resposta do adversário): {_linha_pt(depois.fen(), resposta)}.")
    dados.append(f"- Avaliação antes do lance: {_avaliacao(linha['aval_antes_cp'], linha['aval_antes_mate'])}.")
    dados.append(f"- Avaliação depois do lance: {_avaliacao(linha['aval_depois_cp'], linha['aval_depois_mate'])}.")
    if linha["mate_perdido"]:
        dados.append("- Havia um xeque-mate forçado para quem jogou, e ele escapou com este lance.")
    if linha["mate_permitido"]:
        dados.append("- Este lance deixou o adversário com um xeque-mate forçado.")
    frase = mo.frase(motivos, classe, voce_jogou=do_aluno, adversario="o adversário" if humano else "o computador")
    if frase:
        dados.append(f"- O que o detector de táticas do app encontrou: {frase}")
    if motivos:
        dados.append(f"- Os motivos detectados, em JSON: {json.dumps(_motivos_pt(motivos), ensure_ascii=False)}")
    dados.append(f"- Peças no tabuleiro antes do lance: {_pecas(board)}.")
    dados.append(f"- Posição antes do lance (FEN): {fen}")
    permitidos = [linha["lance_san"], melhor_san, *pv, *resposta, *_sans_dos_motivos(motivos)]
    return {"dados": dados, "permitidos": [s for s in permitidos if s], "fen": fen, "frase": frase,
            "classe": classe}


def dados_do_lance(linhas: list, i: int, motivos: list[dict], cor_jogador: chess.Color,
                   lados: dict | None = None) -> dict:
    """As mensagens para a IA, os lances permitidos no texto (SAN inglês) e a posição, de um lance."""
    fatos = fatos_do_lance(linhas, i, motivos, cor_jogador, lados)
    dados, classe = fatos["dados"], fatos["classe"]
    if classe in ("melhor", "bom"):
        pedido = ("Explique em 3 a 5 frases, num parágrafo só, por que este lance é bom e qual ideia ele "
                  "mostra, para o aluno lembrar nas próximas partidas.")
    else:
        pedido = ("Explique em 3 a 5 frases, num parágrafo só, o que deu errado com este lance, o que o melhor "
                  "lance fazia e uma ideia simples para o aluno não repetir o erro.")
    mensagens = [{"role": "system", "content": SISTEMA},
                 {"role": "user", "content": "DADOS\n" + "\n".join(dados) + "\n\n" + pedido}]
    return {"mensagens": mensagens, "permitidos": fatos["permitidos"], "fen": fatos["fen"],
            "frase": fatos["frase"], "chave": chave_das(mensagens)}


# ---- O resumo da partida -----------------------------------------------------------------------

def _momentos(linhas: list, motivos: list[list[dict]], cor_jogador: chess.Color) -> list[int]:
    """Os índices dos lances ruins do jogador que mais custaram (no máximo MAX_MOMENTOS), na ordem da partida."""
    ruins = [i for i, l in enumerate(linhas)
             if chess.Board(l["fen_antes"]).turn == cor_jogador and l["classificacao"] in SIMBOLOS]
    ruins.sort(key=lambda i: -(linhas[i]["perda_win_pct"] or 0))
    return sorted(ruins[:MAX_MOMENTOS])


def dados_do_resumo(partida, linhas: list, motivos: list[list[dict]], cor_jogador: chess.Color,
                    precisao: dict, lados: dict | None = None) -> dict:
    cor = "brancas" if cor_jogador == chess.WHITE else "pretas"
    humano = _humano(lados)
    outro = "o adversário" if humano else "o computador"
    resultado = partida["resultado"]
    venceu = {"1-0": chess.WHITE, "0-1": chess.BLACK}.get(resultado)
    fim = ("empate" if resultado == "1/2-1/2" else "o aluno venceu" if venceu == cor_jogador
           else f"{outro} venceu" if venceu is not None else "partida sem resultado")
    sans = [l["lance_san"] for l in linhas]
    inicial = chess.Board(linhas[0]["fen_antes"]) if linhas else chess.Board()
    contra = (descricao_adversario(lados) if humano
              else f"contra o computador no nível {partida['nivel']} (de 1 a 8)")
    dados = [NOTA_DE_OUTROS] if de_outros(lados) else []
    dados += [
        f"- O aluno jogou com as {cor} {contra}.",
        f"- Resultado: {fim}{f' ({partida['motivo_fim']})' if partida['motivo_fim'] else ''}.",
        f"- Lances da partida: {texto_lances_pt(sans, inicial.fullmove_number, inicial.turn == chess.WHITE)}",
    ]
    p = precisao.get(cor)
    if p is not None:
        dados.append(f"- Precisão do aluno (0 a 100, como no Lichess): {round(p)}.")
    momentos = _momentos(linhas, motivos, cor_jogador)
    permitidos = list(sans)
    if momentos:
        dados.append("- Os lances do aluno que mais custaram, segundo o computador:")
    for i in momentos:
        l = linhas[i]
        board = chess.Board(l["fen_antes"])
        item = f"  * {_rotulo(l['fen_antes'], l['lance_san'])}: {NOMES_CURTOS[l['classificacao']]}"
        if l["melhor_uci"]:
            melhor = chess.Move.from_uci(l["melhor_uci"])
            if board.is_legal(melhor):
                melhor_san = board.san(melhor)
                item += f"; o melhor era {san_para_pt(melhor_san)}"
                permitidos.append(melhor_san)
        frase = mo.frase(motivos[i], l["classificacao"], voce_jogou=True, adversario=outro)
        if frase:
            item += f". Detector de táticas: {frase}"
            permitidos.extend(_sans_dos_motivos(motivos[i]))
        if l["mate_permitido"]:
            item += f". Este lance deixou {outro} com um xeque-mate forçado"
        if l["mate_perdido"]:
            item += ". Havia um xeque-mate forçado, e ele escapou"
        dados.append(item + ".")
    if not momentos:
        dados.append("- O aluno não cometeu imprecisões, erros nem capivaradas nesta partida.")
    pedido = ("Escreva os 3 principais aprendizados desta partida para o aluno, do mais importante para o "
              "menos importante. Use exatamente 3 linhas, começando por \"1.\", \"2.\" e \"3.\", cada uma com 1 ou 2 "
              "frases curtas: o que aconteceu (citando o lance, se ajudar) e o que fazer da próxima vez. "
              "Se não houve erros, fale do que ele fez bem e do que treinar.")
    mensagens = [{"role": "system", "content": SISTEMA},
                 {"role": "user", "content": "DADOS\n" + "\n".join(dados) + "\n\n" + pedido}]
    return {"mensagens": mensagens, "permitidos": permitidos, "fen": None, "momentos": momentos,
            "chave": chave_das(mensagens)}


def resumo_automatico(linhas: list, motivos: list[list[dict]], momentos: list[int],
                      adversario: str = "o computador") -> str:
    """O resumo sem IA, a partir das frases da 2.3 (quando a IA está desligada ou não responde)."""
    if not momentos:
        return "1. Você não cometeu erros graves nesta partida. Continue conferindo as peças atacadas antes de cada lance."
    piores = sorted(momentos, key=lambda i: -(linhas[i]["perda_win_pct"] or 0))[:3]
    itens = []
    for n, i in enumerate(sorted(piores), 1):
        l = linhas[i]
        frase = mo.frase(motivos[i], l["classificacao"], voce_jogou=True, adversario=adversario)
        if not frase and l["melhor_uci"]:
            board = chess.Board(l["fen_antes"])
            melhor = chess.Move.from_uci(l["melhor_uci"])
            frase = f"O melhor era {san_para_pt(board.san(melhor))}." if board.is_legal(melhor) else ""
        itens.append(f"{n}. {_rotulo(l['fen_antes'], l['lance_san'])}{SIMBOLOS[l['classificacao']]}: "
                     f"{frase or 'aqui a vantagem caiu bastante.'}")
    return "\n".join(itens)


# ---- Texto da IA --------------------------------------------------------------------------------

def limpar_markdown(texto: str) -> str:
    texto = re.sub(r"\*\*|__|`", "", texto)
    texto = re.sub(r"^\s{0,3}#+\s*", "", texto, flags=re.M)
    texto = re.sub(r"^\s*[*\-•]\s+", "", texto, flags=re.M)
    return re.sub(r"[ \t]+", " ", texto).strip()


def _aceitar(dados: dict, avisos: list[str]):
    def aceitar(texto: str) -> str:
        limpeza = conferidor.limpar(limpar_markdown(texto), dados["permitidos"], dados["fen"])
        avisos.clear()
        if limpeza.inventados and (not limpeza.texto or limpeza.proporcao < PROPORCAO_MINIMA):
            raise RespostaRejeitada(f"citou lances que não estão na análise ({', '.join(limpeza.inventados)}).")
        if limpeza.inventados:
            n = limpeza.removidas
            avisos.append(f"{'Uma frase foi tirada' if n == 1 else f'{n} frases foram tiradas'} porque "
                          f"citava{'m' if n > 1 else ''} lance{'s' if len(limpeza.inventados) > 1 else ''} que não "
                          f"está{'ão' if len(limpeza.inventados) > 1 else ''} na análise do computador "
                          f"({', '.join(limpeza.inventados)}).")
        return limpeza.texto
    return aceitar


def _publico(guardada: dict, ply: int | None = None) -> dict:
    resposta = {"origem": "ia", "texto": guardada["texto"], "provedor": guardada.get("provedor"),
                "nome": guardada.get("nome"), "modelo": guardada.get("modelo"),
                "avisos": guardada.get("avisos", []), "criada_em": guardada.get("criada_em"),
                "guardada": True, "mensagem": ""}
    if ply is not None:
        resposta["ply"] = ply
    return resposta


def _ler_json(texto: str | None) -> dict | None:
    if not texto:
        return None
    try:
        dados = json.loads(texto)
    except ValueError:
        return None
    return dados if isinstance(dados, dict) and isinstance(dados.get("texto"), str) else None


class ExplicacoesIA:
    """As explicações da IA de uma partida analisada, com o cache no banco."""

    def __init__(self, partidas: Partidas, cliente: ClienteIA):
        self.partidas = partidas
        self.cliente = cliente

    def _analise(self, partida_id: int) -> tuple[list, list[list[dict]], dict]:
        """As linhas da análise, os motivos de cada lance e quem é quem (`lados`: a cor do aluno e o adversário)."""
        linhas = self.partidas.consultar("SELECT * FROM analises_lances WHERE partida_id = ? ORDER BY ply",
                                         (partida_id,))
        if not linhas:
            raise ErroPartida("Esta partida ainda não foi analisada. Analise a partida primeiro.", 404)
        motivos = an.motivos_gravados(self.partidas, partida_id, linhas)
        return linhas, motivos, an._lados(self.partidas, partida_id)

    def _estado_ia(self) -> dict:
        ia = normalizar(self.cliente.config())
        return {"ligada": ia["ligada"], "com_chave": sum(1 for p in ia["provedores"].values() if p["chave"])}

    def guardadas(self, partida_id: int) -> dict:
        """As explicações já feitas que ainda valem (a chave bate com a análise atual), e o estado da IA."""
        resposta = {"ia": self._estado_ia(), "lances": {}, "resumo": None}
        linhas = self.partidas.consultar("SELECT * FROM analises_lances WHERE partida_id = ? ORDER BY ply",
                                         (partida_id,))
        if not linhas:
            return resposta
        motivos = an.motivos_gravados(self.partidas, partida_id, linhas)
        lados = an._lados(self.partidas, partida_id)
        for i, linha in enumerate(linhas):
            guardada = _ler_json(linha["explicacao_ia"])
            if guardada and guardada.get("chave") == dados_do_lance(linhas, i, motivos[i], lados["cor"], lados)["chave"]:
                resposta["lances"][linha["ply"]] = _publico(guardada, linha["ply"])
        resumo = self._resumo_guardado(partida_id, linhas, motivos, lados)
        if resumo:
            resposta["resumo"] = _publico(resumo)
        return resposta

    def explicar(self, partida_id: int, ply: int, refazer: bool = False) -> dict:
        linhas, motivos, lados = self._analise(partida_id)
        indice = next((i for i, l in enumerate(linhas) if l["ply"] == ply), None)
        if indice is None:
            raise ErroPartida("Esse lance não foi analisado.", 404)
        dados = dados_do_lance(linhas, indice, motivos[indice], lados["cor"], lados)
        guardada = _ler_json(linhas[indice]["explicacao_ia"])
        if guardada and guardada.get("chave") == dados["chave"] and not refazer:
            return _publico(guardada, ply)
        automatica = {"ply": ply, "origem": "automatica", "texto": dados["frase"], "avisos": [], "guardada": False}
        sufixo = ("Fica valendo a explicação automática do app." if dados["frase"]
                  else "Para este lance, vale a análise do computador acima.")
        texto = self._pedir(dados, automatica, max_tokens=1200, sufixo=sufixo)
        if texto is None:
            return automatica
        self.partidas.executar("UPDATE analises_lances SET explicacao_ia = ? WHERE partida_id = ? AND ply = ?",
                               (json.dumps(texto, ensure_ascii=False), partida_id, ply))
        return _publico(texto, ply) | {"guardada": False}

    def resumir(self, partida_id: int, refazer: bool = False) -> dict:
        linhas, motivos, lados = self._analise(partida_id)
        partida, precisao = self._partida(partida_id)
        dados = dados_do_resumo(partida, linhas, motivos, lados["cor"], precisao, lados)
        guardado = _ler_json(self._resumo_cru(partida_id))
        if guardado and guardado.get("chave") == dados["chave"] and not refazer:
            return _publico(guardado)
        automatica = {"origem": "automatica", "avisos": [], "guardada": False,
                      "texto": resumo_automatico(linhas, motivos, dados["momentos"], lados["adversario"])}
        texto = self._pedir(dados, automatica, max_tokens=1600, sufixo="Acima, o resumo automático do app.")
        if texto is None:
            return automatica
        self.partidas.executar("UPDATE analises_partidas SET resumo_ia = ? WHERE partida_id = ?",
                               (json.dumps(texto, ensure_ascii=False), partida_id))
        return _publico(texto) | {"guardada": False}

    # ---- Auxiliares ----------------------------------------------------------------------------

    def _pedir(self, dados: dict, automatica: dict, max_tokens: int, sufixo: str) -> dict | None:
        """Pede à IA. Devolve o que guardar, ou None (e preenche a mensagem em `automatica`)."""
        estado = self._estado_ia()
        if not estado["ligada"]:
            automatica["mensagem"] = "A IA está desligada. Você pode ligá-la em Configurações."
            return None
        avisos: list[str] = []
        try:
            resposta = self.cliente.conversar(dados["mensagens"], max_tokens=max_tokens,
                                              aceitar=_aceitar(dados, avisos))
        except IAIndisponivel as erro:
            automatica["mensagem"] = f"{erro.mensagem} {sufixo}"
            automatica["tentativas"] = [t.publico() for t in erro.tentativas]
            return None
        return {"versao": VERSAO_PROMPT, "chave": dados["chave"], "texto": resposta.texto,
                "provedor": resposta.provedor, "nome": resposta.nome, "modelo": resposta.modelo,
                "avisos": list(avisos), "criada_em": agora_texto()}

    def _partida(self, partida_id: int) -> tuple:
        partida = self.partidas.consultar("SELECT * FROM partidas WHERE id = ?", (partida_id,))
        if not partida:
            raise ErroPartida("Partida não encontrada.", 404)
        resumo = self.partidas.consultar("SELECT precisao_brancas, precisao_pretas FROM analises_partidas"
                                         " WHERE partida_id = ?", (partida_id,))
        precisao = {"brancas": resumo[0]["precisao_brancas"], "pretas": resumo[0]["precisao_pretas"]} if resumo else {}
        return partida[0], precisao

    def _resumo_cru(self, partida_id: int) -> str | None:
        linha = self.partidas.consultar("SELECT resumo_ia FROM analises_partidas WHERE partida_id = ?", (partida_id,))
        return linha[0]["resumo_ia"] if linha else None

    def _resumo_guardado(self, partida_id: int, linhas: list, motivos: list[list[dict]], lados: dict) -> dict | None:
        guardado = _ler_json(self._resumo_cru(partida_id))
        if not guardado:
            return None
        partida, precisao = self._partida(partida_id)
        chave = dados_do_resumo(partida, linhas, motivos, lados["cor"], precisao, lados)["chave"]
        return guardado if guardado.get("chave") == chave else None
