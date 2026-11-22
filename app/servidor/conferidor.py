"""Conferidor dos lances que a IA cita (subfase 5.1, regra de ouro: a IA não calcula xadrez).

O texto da IA é lido à procura de lances em notação algébrica, em português (Cf3, Dxd5+, O-O) ou
em inglês (Nf3, Qxd5+). Cada lance citado é comparado com os lances que estavam nos dados enviados
(o lance jogado, o melhor lance, as linhas do computador e os motivos da 2.3). Um lance fora dos
dados é "inventado": as frases que o citam são tiradas do texto e a tela recebe um aviso. Se sobrar
pouco do texto, a resposta inteira é recusada (o cliente tenta o próximo provedor).

Ambiguidades tratadas:
- "R" é rei em português e torre (rook) em inglês: "Re1" vale se qualquer uma das leituras estiver nos dados.
- Uma casa sozinha ("e4") pode ser um lance de peão ou só uma casa ("o bispo de e4"). Depois de
  palavras como "de", "em", "para", "casa", ela é tratada como casa e não é conferida.
"""

import re
from collections.abc import Iterable
from dataclasses import dataclass, field

import chess

from .notacao import pt_para_san, san_para_pt

_LANCE = re.compile(
    r"(?<![\w\-])"
    r"(O-O-O|O-O|0-0-0|0-0|[RDTBCKQN]?[a-h]?[1-8]?x?[a-h][1-8](?:=?[DTBCQRN])?)"
    r"([+#]?[!?]{0,2})(?![\w\-])"
)
_SO_CASA = re.compile(r"^[a-h][1-8]$")
# Palavras que, logo antes de uma casa sozinha, indicam que é uma casa e não um lance de peão
CASA_DEPOIS_DE = {
    "de", "da", "do", "das", "dos", "em", "na", "no", "nas", "nos", "para", "pra", "a", "à", "ao", "até",
    "casa", "casas", "sobre", "entre", "pela", "pelo", "pelas", "pelos", "rumo", "contra", "perto", "e", "ou",
    "diagonal", "coluna", "fileira", "atacando", "ataca", "defende", "defendendo", "controla", "controlando",
}
_PALAVRA_ANTES = re.compile(r"([\wÀ-ÿ]+)\W*$")
# Números de lance ("5." "5..." "5…") antes de um lance: não são fim de frase
_INICIO_DE_LANCE = r"(?:[RDTBCKQN]?[a-h]?x?[a-h][1-8](?![\wÀ-ÿ])|[RDTBCKQN]?[a-h]?x?[a-h][1-8][=+#!?]|O-O|0-0)"
_NUMERO_DE_LANCE = re.compile(r"\b(\d+)\s*(\.\.\.|…|\.)(?=\s*" + _INICIO_DE_LANCE + ")")
# "1. " no começo de uma linha é o número de um item de lista (a não ser que venha um lance)
_ITEM_DE_LISTA = re.compile(r"^\s*\d+[.)]\s+(?!" + _INICIO_DE_LANCE + ")")
_FIM_DE_FRASE = re.compile(r"(?<=[.!?…])\s+(?=[\"“(]?[A-ZÀ-Ý0-9])")
MARCA = "\u0001"


def normalizar(lance: str) -> str:
    """Tira xeque, mate e anotações e escreve a promoção sempre com "=" e o roque com a letra O."""
    lance = lance.strip().rstrip("+#!?")
    lance = lance.replace("0", "O") if lance.startswith("0-0") else lance
    m = re.match(r"^(.*[a-h][18])=?([DTBCQRN])$", lance)
    if m and not lance.startswith(("O-O",)):
        lance = f"{m.group(1)}={m.group(2)}"
    return lance


def leituras(lance: str) -> set[str]:
    """As leituras possíveis de um lance citado, em SAN inglês normalizado (português e inglês)."""
    lance = normalizar(lance)
    resultado = {lance}
    if lance.startswith("O-O"):
        return resultado
    resultado.add(normalizar(pt_para_san(lance)))
    return resultado


def formas_permitidas(sans: Iterable[str]) -> set[str]:
    """Os lances dos dados (SAN inglês) nas formas em que podem aparecer no texto."""
    permitidos = set()
    for san in sans:
        if not san:
            continue
        en = normalizar(san)
        permitidos.add(en)
        permitidos.add(normalizar(san_para_pt(san)))
    return permitidos


@dataclass
class Citacao:
    lance: str  # como apareceu no texto (sem o xeque)
    inicio: int
    nos_dados: bool
    legal: bool | None = None  # legal na posição dada (None = não havia posição para conferir)


@dataclass
class Conferencia:
    citacoes: list[Citacao] = field(default_factory=list)

    @property
    def inventados(self) -> list[str]:
        return list(dict.fromkeys(c.lance for c in self.citacoes if not c.nos_dados))


def _e_casa(texto: str, inicio: int, palavras: set[str] = CASA_DEPOIS_DE) -> bool:
    m = _PALAVRA_ANTES.search(texto[max(0, inicio - 30):inicio])
    return bool(m and m.group(1).lower() in palavras)


def _legal(board: chess.Board, lance: str) -> bool:
    for leitura in leituras(lance):
        try:
            board.parse_san(leitura)
            return True
        except ValueError:
            continue
    return False


def achar_lances(texto: str, palavras_de_casa: set[str] = CASA_DEPOIS_DE) -> list[tuple[str, int]]:
    """Os lances citados em `texto` (como aparecem, sem o xeque) e onde começam. Uma casa sozinha
    depois de "de", "em", "para"… (`palavras_de_casa`) é casa, não lance, e fica de fora."""
    achados = []
    for m in _LANCE.finditer(texto):
        lance = m.group(1)
        if _SO_CASA.match(lance) and _e_casa(texto, m.start(), palavras_de_casa):
            continue
        achados.append((lance, m.start()))
    return achados


def conferir(texto: str, permitidos: Iterable[str], fen: str | None = None) -> Conferencia:
    """Encontra os lances citados em `texto` e diz quais estão nos dados (`permitidos`, em SAN inglês)."""
    formas = formas_permitidas(permitidos)
    board = chess.Board(fen) if fen else None
    conferencia = Conferencia()
    for lance, inicio in achar_lances(texto):
        nos_dados = bool(leituras(lance) & formas)
        conferencia.citacoes.append(Citacao(lance, inicio, nos_dados, _legal(board, lance) if board else None))
    return conferencia


def frases(texto: str) -> list[str]:
    """Divide um parágrafo em frases, sem cortar em "5. Cf3"."""
    protegido = _NUMERO_DE_LANCE.sub(lambda m: m.group(1) + m.group(2).replace(".", MARCA).replace("…", MARCA * 3), texto)
    return [f.replace(MARCA, ".") for f in _FIM_DE_FRASE.split(protegido) if f.strip()]


@dataclass
class Limpeza:
    texto: str
    inventados: list[str]
    removidas: int  # frases tiradas
    proporcao: float  # quanto do texto original sobrou (0 a 1)


def limpar(texto: str, permitidos: Iterable[str], fen: str | None = None) -> Limpeza:
    """Tira as frases que citam lances fora dos dados. Mantém as linhas (listas numeradas)."""
    permitidos = list(permitidos)
    inventados: list[str] = []
    removidas = 0
    linhas_saida = []
    for linha in texto.splitlines():
        if not linha.strip():
            linhas_saida.append("")
            continue
        # O número de um item de lista ("1. ") fica de fora da conferência e só volta se sobrar texto
        item = _ITEM_DE_LISTA.match(linha)
        prefixo = item.group(0) if item else ""
        mantidas = []
        for f in frases(linha[len(prefixo):]):
            fora = conferir(f, permitidos, fen).inventados
            if fora:
                inventados.extend(fora)
                removidas += 1
            else:
                mantidas.append(f)
        if mantidas:
            linhas_saida.append(prefixo + " ".join(mantidas))
    resultado = re.sub(r"\n{3,}", "\n\n", "\n".join(linhas_saida)).strip()
    original = len(texto.strip()) or 1
    return Limpeza(resultado, list(dict.fromkeys(inventados)), removidas, len(resultado) / original)
