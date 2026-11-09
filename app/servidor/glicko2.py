"""Rating Glicko-2 (Glickman, "Example of the Glicko-2 system", 2013). Implementação própria e simples.

Usado no rating de puzzles (3.2): cada puzzle é um "jogo" contra o puzzle, que tem rating e desvio
próprios (os do Lichess). Resolver sem erro = vitória (1); qualquer erro, dica ou solução vista =
derrota (0). Cada puzzle é um período de rating (como no Lichess).

- `rating`: a força estimada (começa em 800 para um iniciante).
- `rd` (desvio): a incerteza; começa alta (350) e cai a cada puzzle. Volta a crescer com os dias
  parados (`envelhecer`).
- `volatilidade`: quanto o rating costuma oscilar.
"""

import math
from dataclasses import dataclass

ESCALA = 173.7178  # converte a escala do Glicko (1500, 350) para a do Glicko-2 (0, 2,015)
TAU = 0.5          # restringe a mudança da volatilidade (Glickman sugere de 0,3 a 1,2)
EPSILON = 1e-6     # precisão da iteração da volatilidade

RATING_INICIAL = 800.0
RD_INICIAL = 350.0
VOLATILIDADE_INICIAL = 0.06
RD_MAXIMO = 350.0
RD_MINIMO = 45.0       # sem um piso, o rating quase para de mexer depois de muitos puzzles
RATING_MINIMO = 100.0
RD_PROVISORIO = 110.0  # acima disto o rating ainda está "calibrando" (como no Lichess)


@dataclass(frozen=True)
class Rating:
    valor: float = RATING_INICIAL
    rd: float = RD_INICIAL
    volatilidade: float = VOLATILIDADE_INICIAL

    @property
    def provisorio(self) -> bool:
        return self.rd > RD_PROVISORIO


def _g(phi: float) -> float:
    return 1 / math.sqrt(1 + 3 * phi ** 2 / math.pi ** 2)


def _esperado(mu: float, mu_j: float, phi_j: float) -> float:
    return 1 / (1 + math.exp(-_g(phi_j) * (mu - mu_j)))


def _nova_volatilidade(sigma: float, phi: float, v: float, delta: float, tau: float) -> float:
    """Passo 5 do Glickman: resolve f(x) = 0 pelo método de Illinois (regula falsi)."""
    a = math.log(sigma ** 2)

    def f(x: float) -> float:
        ex = math.exp(x)
        return (ex * (delta ** 2 - phi ** 2 - v - ex) / (2 * (phi ** 2 + v + ex) ** 2)) - (x - a) / tau ** 2

    grande_a = a
    if delta ** 2 > phi ** 2 + v:
        grande_b = math.log(delta ** 2 - phi ** 2 - v)
    else:
        k = 1
        while f(a - k * tau) < 0:
            k += 1
        grande_b = a - k * tau
    f_a, f_b = f(grande_a), f(grande_b)
    while abs(grande_b - grande_a) > EPSILON:
        grande_c = grande_a + (grande_a - grande_b) * f_a / (f_b - f_a)
        f_c = f(grande_c)
        if f_c * f_b <= 0:
            grande_a, f_a = grande_b, f_b
        else:
            f_a /= 2
        grande_b, f_b = grande_c, f_c
    return math.exp(grande_a / 2)


def atualizar(atual: Rating, jogos: list[tuple[float, float, float]], tau: float = TAU,
              limitar: bool = True) -> Rating:
    """Novo rating depois de um período com `jogos` = [(rating do adversário, rd do adversário, resultado)],
    resultado 1 (vitória), 0,5 (empate) ou 0 (derrota). `limitar=False` desliga os pisos e o teto do app
    (para conferir com o exemplo do artigo)."""
    mu = (atual.valor - 1500) / ESCALA
    phi = atual.rd / ESCALA
    sigma = atual.volatilidade
    if not jogos:
        # Período sem jogos: só a incerteza cresce
        rd = math.sqrt(phi ** 2 + sigma ** 2) * ESCALA
        return Rating(atual.valor, min(rd, RD_MAXIMO) if limitar else rd, sigma)

    soma_v = soma_delta = 0.0
    for rating_j, rd_j, resultado in jogos:
        mu_j, phi_j = (rating_j - 1500) / ESCALA, rd_j / ESCALA
        g, e = _g(phi_j), _esperado(mu, mu_j, phi_j)
        soma_v += g ** 2 * e * (1 - e)
        soma_delta += g * (resultado - e)
    v = 1 / soma_v
    delta = v * soma_delta

    sigma_nova = _nova_volatilidade(sigma, phi, v, delta, tau)
    phi_estrela = math.sqrt(phi ** 2 + sigma_nova ** 2)
    phi_nova = 1 / math.sqrt(1 / phi_estrela ** 2 + 1 / v)
    mu_nova = mu + phi_nova ** 2 * soma_delta

    valor = mu_nova * ESCALA + 1500
    rd = phi_nova * ESCALA
    if limitar:
        valor = max(RATING_MINIMO, valor)
        rd = min(RD_MAXIMO, max(RD_MINIMO, rd))
    return Rating(valor, rd, sigma_nova)


def envelhecer(atual: Rating, dias: int) -> Rating:
    """A incerteza cresce com os dias sem puzzles (um período de rating sem jogos por dia), até o teto."""
    if dias <= 0:
        return atual
    phi = atual.rd / ESCALA
    rd = math.sqrt(phi ** 2 + dias * atual.volatilidade ** 2) * ESCALA
    return Rating(atual.valor, min(RD_MAXIMO, rd), atual.volatilidade)
