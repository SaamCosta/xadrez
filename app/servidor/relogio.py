"""Relógio de xadrez. O servidor é a fonte do tempo: a tela só mostra o que ele diz.

- O tempo é contado com time.monotonic() (não muda se o relógio do Windows mudar).
- O relógio só começa a correr depois do primeiro lance de cada lado (como no Lichess):
  o primeiro lance das brancas e o primeiro das pretas não gastam tempo nem ganham incremento.
- Ao apertar o relógio (fim de um lance), quem jogou perde o tempo gasto e ganha o incremento.
- Quando o app fecha no meio da partida, o tempo restante é gravado e o relógio
  continua de onde parou quando a partida for aberta de novo.
"""

import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext

import chess

# Controles de tempo oferecidos na tela "Nova partida": texto -> (minutos, incremento em segundos)
PREDEFINICOES: dict[str, tuple[int, int]] = {
    "30+0": (30, 0),
    "15+10": (15, 10),
    "10+5": (10, 5),
    "10+0": (10, 0),
    "5+3": (5, 3),
    "3+2": (3, 2),
    "1+0": (1, 0),
}

NOME_COR = {chess.WHITE: "brancas", chess.BLACK: "pretas"}
COR_DO_NOME = {nome: cor for cor, nome in NOME_COR.items()}


def ler_controle(texto: str | None) -> tuple[int, int] | None:
    """"3+2" -> (180, 2) em segundos. None ou "" = sem relógio."""
    if not texto:
        return None
    if texto not in PREDEFINICOES:
        raise ValueError(f"Controle de tempo desconhecido: {texto}")
    minutos, incremento = PREDEFINICOES[texto]
    return minutos * 60, incremento


def texto_controle(base_s: int, incremento_s: int) -> str:
    return f"{base_s // 60}+{incremento_s}" if base_s % 60 == 0 else f"{base_s}s+{incremento_s}"


class Relogio:
    def __init__(self, base_s: int, incremento_s: int, agora: Callable[[], float] = time.monotonic):
        self.base_s = base_s
        self.incremento_s = incremento_s
        self._agora = agora
        self.restante_ms = {chess.WHITE: base_s * 1000, chess.BLACK: base_s * 1000}
        self.correndo: chess.Color | None = None  # de quem é o tempo que está passando
        self._desde: float = 0.0  # quando o tempo de quem está correndo começou a passar
        # Tempo restante de quem jogou, depois de cada meio-lance (vai para o PGN como [%clk])
        self.historico_ms: list[int] = []

    # ---- Leitura ------------------------------------------------------------------------

    def restante(self, cor: chess.Color) -> int:
        """Milissegundos que `cor` tem agora (descontando o tempo que está correndo)."""
        ms = self.restante_ms[cor]
        if self.correndo == cor:
            ms -= int((self._agora() - self._desde) * 1000)
        return max(0, ms)

    def esgotou(self, cor: chess.Color) -> bool:
        return self.restante(cor) <= 0

    def estado(self) -> dict:
        return {
            "base_s": self.base_s,
            "incremento_s": self.incremento_s,
            "texto": texto_controle(self.base_s, self.incremento_s),
            "brancas_ms": self.restante(chess.WHITE),
            "pretas_ms": self.restante(chess.BLACK),
            "correndo": NOME_COR[self.correndo] if self.correndo is not None else None,
        }

    # ---- Mudanças -----------------------------------------------------------------------

    def apertar(self, cor: chess.Color, plies_antes: int) -> None:
        """`cor` terminou o seu lance (o meio-lance número `plies_antes` + 1). Passa a vez."""
        if plies_antes >= 2:
            self.restante_ms[cor] = self.restante(cor) + self.incremento_s * 1000
        self.historico_ms.append(self.restante_ms[cor])
        self.correndo = None
        # Depois do primeiro lance de cada lado, o tempo do próximo começa a correr
        if plies_antes + 1 >= 2:
            self.correr(not cor)

    def correr(self, cor: chess.Color) -> None:
        """Começa (ou recomeça, ao abrir uma partida salva) a contar o tempo de `cor`."""
        self.congelar()
        self.correndo = cor
        self._desde = self._agora()

    def congelar(self) -> None:
        """Desconta o tempo que já passou de quem está correndo (o relógio continua correndo)."""
        if self.correndo is not None:
            agora = self._agora()
            self.restante_ms[self.correndo] = self.restante(self.correndo)
            self._desde = agora

    @contextmanager
    def sem_contar(self) -> Iterator[None]:
        """O tempo gasto dentro do bloco não conta para quem está jogando.

        Usado nas contas do Stockfish para as ajudas: esse tempo é do app, não do jogador.
        """
        inicio = self._agora()
        try:
            yield
        finally:
            if self.correndo is not None:
                self._desde += self._agora() - inicio

    def parar(self) -> None:
        self.congelar()
        self.correndo = None

    # ---- Gravação -----------------------------------------------------------------------

    def para_json(self) -> dict:
        self.congelar()
        return {
            "base_s": self.base_s,
            "incremento_s": self.incremento_s,
            "brancas_ms": self.restante_ms[chess.WHITE],
            "pretas_ms": self.restante_ms[chess.BLACK],
            "historico_ms": list(self.historico_ms),
        }

    @classmethod
    def de_json(cls, dados: dict, agora: Callable[[], float] = time.monotonic) -> "Relogio":
        relogio = cls(dados["base_s"], dados["incremento_s"], agora)
        relogio.restante_ms = {chess.WHITE: dados["brancas_ms"], chess.BLACK: dados["pretas_ms"]}
        relogio.historico_ms = list(dados.get("historico_ms", []))
        return relogio


def sem_contar(relogio: "Relogio | None"):
    """`with sem_contar(partida.relogio):` funciona também nas partidas sem relógio."""
    return relogio.sem_contar() if relogio else nullcontext()


def tempo_do_computador(restante_s: float, incremento_s: float, fator: float) -> float:
    """Quanto o computador "pensa" com relógio: uma fração do tempo que resta, mais parte do incremento.

    Assim ele gasta tempo de forma proporcional ao controle (pensa mais no 15+10 que no 1+0)
    e nunca perde por tempo de propósito. `fator` (sorteado, perto de 1) dá a variação natural.
    """
    alvo = (restante_s / 45 + incremento_s * 0.6) * fator
    alvo = min(alvo, 12.0, restante_s * 0.15)  # sem esperas longas demais, nem arriscar o tempo
    return max(0.2, alvo) if restante_s > 2 else 0.1
