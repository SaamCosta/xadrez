"""Conversão da notação algébrica (SAN) entre inglês e português.

O PGN salvo usa a notação padrão em inglês (K, Q, R, B, N). Na tela, os lances
aparecem em português: R (rei), D (dama), T (torre), B (bispo), C (cavalo).
Ex.: "Nf3" -> "Cf3", "Qxd5+" -> "Dxd5+", "e8=Q#" -> "e8=D#". Roques (O-O) não mudam.

Em SAN, letras maiúsculas só aparecem como peça (no início do lance ou depois
do "=" da promoção); as colunas são minúsculas. Por isso basta trocar as maiúsculas.
"""

EN_PARA_PT = {"K": "R", "Q": "D", "R": "T", "B": "B", "N": "C"}
PT_PARA_EN = {pt: en for en, pt in EN_PARA_PT.items()}

NOMES_PECAS = {"R": "rei", "D": "dama", "T": "torre", "B": "bispo", "C": "cavalo", "": "peão"}


def _trocar_pecas(san: str, tabela: dict[str, str]) -> str:
    if san.startswith(("O-O", "0-0")):
        return san
    return "".join(tabela.get(letra, letra) for letra in san)


def san_para_pt(san: str) -> str:
    """Converte um lance SAN em inglês para português."""
    return _trocar_pecas(san, EN_PARA_PT)


def pt_para_san(lance: str) -> str:
    """Converte um lance em português para SAN em inglês."""
    return _trocar_pecas(lance, PT_PARA_EN)


def lances_para_pt(lances: list[str]) -> list[str]:
    return [san_para_pt(san) for san in lances]


def texto_lances_pt(lances_san: list[str], primeiro_lance: int = 1, brancas_comecam: bool = True) -> str:
    """Monta o texto numerado em português. Ex.: "1. e4 e5 2. Cf3 Cc6"."""
    partes = []
    numero = primeiro_lance
    vez_brancas = brancas_comecam
    for indice, san in enumerate(lances_san):
        if vez_brancas:
            partes.append(f"{numero}.")
        elif indice == 0:
            partes.append(f"{numero}...")
        partes.append(san_para_pt(san))
        if not vez_brancas:
            numero += 1
        vez_brancas = not vez_brancas
    return " ".join(partes)
