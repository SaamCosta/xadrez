"""Temas dos puzzles do Lichess: tradução para o português e ligação com os motivos da 2.3.

Tabela única (`TEMAS`), usada pela importação (3.1), pela tela de puzzles (3.2) e pelo painel de
progresso (5.4), que recomenda puzzles pelos erros mais comuns do jogador (`temas_do_motivo`).

Cada tema tem:
- `nome`: o nome curto em português;
- `descricao`: uma frase para quem está voltando ao xadrez;
- `grupo`: `mate`, `tatica`, `final`, `objetivo` (o que o puzzle pede), `tamanho` (quantos lances),
  `fase` (abertura/meio-jogo) ou `origem` (de onde veio a partida);
- `motivos`: os tipos de motivo da 2.3 (`motivos.py`) que correspondem a este tema;
- `basico`: tema dos fundamentos, que a seleção garante em todas as faixas de rating.

Temas que o Lichess criar depois e que não estiverem aqui aparecem com o nome original (`nome_do_tema`).
"""

GRUPOS = {
    "mate": "Xeque-mate",
    "tatica": "Táticas",
    "final": "Finais",
    "objetivo": "Objetivo",
    "tamanho": "Tamanho",
    "fase": "Fase da partida",
    "origem": "Origem",
}


def _tema(nome: str, descricao: str, grupo: str, motivos: tuple[str, ...] = (), basico: bool = False) -> dict:
    return {"nome": nome, "descricao": descricao, "grupo": grupo, "motivos": motivos, "basico": basico}


TEMAS: dict[str, dict] = {
    # ---- Xeque-mate ----------------------------------------------------------------------------
    "mate": _tema("Xeque-mate", "Termine a partida com um xeque-mate.", "mate", ("mate",)),
    "mateIn1": _tema("Mate em 1", "Dê xeque-mate em um lance.", "mate", ("mate",), basico=True),
    "mateIn2": _tema("Mate em 2", "Dê xeque-mate em dois lances.", "mate", ("mate",), basico=True),
    "mateIn3": _tema("Mate em 3", "Dê xeque-mate em três lances.", "mate", ("mate",), basico=True),
    "mateIn4": _tema("Mate em 4", "Dê xeque-mate em quatro lances.", "mate", ("mate",)),
    "mateIn5": _tema("Mate em 5 ou mais", "Encontre uma longa sequência que termina em xeque-mate.", "mate",
                     ("mate",)),
    "backRankMate": _tema("Mate do corredor", "Mate no rei preso na última fileira pelos próprios peões.",
                          "mate", ("mate",), basico=True),
    "smotheredMate": _tema("Mate sufocado", "Mate de cavalo num rei cercado pelas próprias peças.", "mate",
                           ("mate",)),
    "anastasiaMate": _tema("Mate de Anastácia", "Cavalo e torre (ou dama) prendem o rei na beira do tabuleiro.",
                           "mate", ("mate",)),
    "arabianMate": _tema("Mate árabe", "Cavalo e torre dão mate no rei encurralado no canto.", "mate",
                         ("mate",)),
    "bodenMate": _tema("Mate de Boden", "Dois bispos em diagonais cruzadas dão mate no rei.", "mate",
                       ("mate",)),
    "doubleBishopMate": _tema("Mate com dois bispos", "Dois bispos em diagonais vizinhas dão mate no rei.",
                              "mate", ("mate",)),
    "dovetailMate": _tema("Mate de Cozio", "A dama dá mate colada ao rei, que tem as duas casas de fuga "
                          "tapadas pelas próprias peças.", "mate", ("mate",)),
    "swallowstailMate": _tema("Mate Guéridon", "A dama dá mate na frente do rei, que tem as casas dos lados "
                              "tapadas pelas próprias peças.", "mate", ("mate",)),
    "hookMate": _tema("Mate do gancho", "Torre, cavalo e peão se juntam para dar mate.", "mate", ("mate",)),
    "killBoxMate": _tema("Mate da caixa", "Torre e dama fecham o rei numa caixa de casas.", "mate", ("mate",)),
    "vukovicMate": _tema("Mate de Vuković", "Torre e cavalo dão mate no rei na beira do tabuleiro.", "mate",
                         ("mate",)),
    "triangleMate": _tema("Mate do triângulo", "Dama e torre formam um triângulo em volta do rei.", "mate",
                          ("mate",)),
    "balestraMate": _tema("Mate de Balestra", "Bispo e dama dão mate de longe.", "mate", ("mate",)),
    "blindSwineMate": _tema("Mate dos porcos cegos", "Duas torres na sétima fileira dão mate.", "mate",
                            ("mate",)),
    "cornerMate": _tema("Mate do canto", "O rei preso no canto leva mate de torre ou cavalo.", "mate",
                        ("mate",)),
    "epauletteMate": _tema("Mate das dragonas", "O rei leva mate de frente, com as próprias peças dos dois "
                           "lados.", "mate", ("mate",)),
    "morphysMate": _tema("Mate de Morphy", "Bispo e torre dão mate no rei no canto.", "mate", ("mate",)),
    "operaMate": _tema("Mate da Ópera", "Torre e bispo dão mate na última fileira, como Morphy na Ópera.",
                       "mate", ("mate",)),
    "pillsburysMate": _tema("Mate de Pillsbury", "Torre e bispo dão mate no rei que fez o roque.", "mate",
                            ("mate",)),

    # ---- Táticas -------------------------------------------------------------------------------
    "hangingPiece": _tema("Peça pendurada", "Uma peça sem defesa (ou mal defendida) pode ser capturada.",
                          "tatica", ("pendurada", "troca_ruim"), basico=True),
    "fork": _tema("Garfo", "Uma peça ataca duas peças do adversário ao mesmo tempo.", "tatica", ("garfo",),
                  basico=True),
    "pin": _tema("Cravada", "A peça atacada não pode sair do lugar sem expor uma peça mais valiosa atrás dela.",
                 "tatica", ("cravada",), basico=True),
    "skewer": _tema("Espeto", "Ataca uma peça valiosa; quando ela sai, a peça de trás é capturada.", "tatica",
                    ("espeto",), basico=True),
    "discoveredAttack": _tema("Ataque descoberto", "Uma peça sai do caminho e revela o ataque de outra.",
                              "tatica", ("ataque_descoberto", "xeque_descoberto"), basico=True),
    "discoveredCheck": _tema("Xeque descoberto", "Uma peça sai do caminho e revela um xeque de outra.",
                             "tatica", ("xeque_descoberto",)),
    "doubleCheck": _tema("Xeque duplo", "Duas peças dão xeque ao mesmo tempo: o rei é obrigado a fugir.",
                         "tatica", ("xeque_descoberto",), basico=True),
    "trappedPiece": _tema("Peça presa", "Uma peça sem casa para fugir acaba capturada.", "tatica",
                          ("peca_presa",), basico=True),
    "exposedKing": _tema("Rei exposto", "Ataque ao rei com poucos defensores por perto.", "tatica",
                         ("rei_exposto",), basico=True),
    "attraction": _tema("Atração", "Força uma peça do adversário a ir para uma casa ruim, muitas vezes com "
                        "um sacrifício.", "tatica", basico=True),
    "deflection": _tema("Desvio", "Tira uma peça do adversário da sua função, como defender outra peça.",
                        "tatica", basico=True),
    "capturingDefender": _tema("Remover o defensor", "Captura a peça que defendia outra, que fica sem "
                               "proteção.", "tatica", ("pendurada",), basico=True),
    "sacrifice": _tema("Sacrifício", "Entrega material agora para ganhar mais depois.", "tatica"),
    "intermezzo": _tema("Lance intermediário", "Antes do lance esperado, um lance com ameaça maior.",
                        "tatica"),
    "quietMove": _tema("Lance silencioso", "Um lance sem xeque nem captura que prepara uma ameaça "
                       "imparável.", "tatica"),
    "defensiveMove": _tema("Lance defensivo", "O lance certo para evitar perder material ou a partida.",
                           "tatica"),
    "clearance": _tema("Abrir caminho", "Tira uma peça do caminho para liberar uma casa, linha ou "
                       "diagonal.", "tatica"),
    "interference": _tema("Interferência", "Põe uma peça entre duas peças do adversário e corta a defesa.",
                          "tatica"),
    "xRayAttack": _tema("Raio-X", "Uma peça ataca ou defende uma casa através de uma peça do adversário.",
                        "tatica"),
    "collinearMove": _tema("Lance colinear", "Duas peças adversárias se encaram na mesma linha, e uma delas "
                           "desliza por essa linha sem capturar a outra.", "tatica"),
    "zugzwang": _tema("Zugzwang", "O adversário é obrigado a jogar, e qualquer lance piora a posição dele.",
                      "tatica"),
    "attackingF2F7": _tema("Ataque em f2/f7", "Ataque à casa mais fraca no começo da partida, perto do rei.",
                           "tatica"),
    "kingsideAttack": _tema("Ataque na ala do rei", "Ataque ao rei que fez o roque pequeno.", "tatica",
                            ("rei_exposto",)),
    "queensideAttack": _tema("Ataque na ala da dama", "Ataque ao rei que fez o roque grande.", "tatica",
                             ("rei_exposto",)),
    "advancedPawn": _tema("Peão avançado", "Um peão perto de promover decide a partida.", "tatica",
                          ("promocao",)),
    "promotion": _tema("Promoção", "Promova um peão a dama (ou a outra peça).", "tatica", ("promocao",),
                       basico=True),
    "underPromotion": _tema("Subpromoção", "Promova a cavalo, bispo ou torre em vez de dama.", "tatica",
                            ("promocao",)),
    "castling": _tema("Roque", "Proteja o rei e ative a torre com o roque.", "tatica"),
    "enPassant": _tema("En passant", "A captura especial do peão que acabou de andar duas casas.", "tatica"),

    # ---- Finais --------------------------------------------------------------------------------
    "endgame": _tema("Final", "Tática na última fase da partida, com poucas peças.", "final", basico=True),
    "pawnEndgame": _tema("Final de peões", "Só reis e peões no tabuleiro.", "final", basico=True),
    "rookEndgame": _tema("Final de torres", "Só reis, torres e peões.", "final", basico=True),
    "bishopEndgame": _tema("Final de bispos", "Só reis, bispos e peões.", "final"),
    "knightEndgame": _tema("Final de cavalos", "Só reis, cavalos e peões.", "final"),
    "queenEndgame": _tema("Final de damas", "Só reis, damas e peões.", "final"),
    "queenRookEndgame": _tema("Final de dama e torre", "Só reis, damas, torres e peões.", "final"),

    # ---- Objetivo (o que o puzzle pede) --------------------------------------------------------
    "advantage": _tema("Vantagem", "Ganhe uma vantagem decisiva (de 2 a 6 peões).", "objetivo"),
    "crushing": _tema("Vantagem esmagadora", "Ganhe uma vantagem enorme (mais de 6 peões).", "objetivo"),
    "equality": _tema("Salvar a partida", "Saia de uma posição perdida e chegue ao empate ou a uma posição "
                      "igual.", "objetivo"),

    # ---- Tamanho -------------------------------------------------------------------------------
    "oneMove": _tema("Um lance", "A solução tem um lance só.", "tamanho"),
    "short": _tema("Curto", "A solução tem dois lances.", "tamanho"),
    "long": _tema("Longo", "A solução tem três lances.", "tamanho"),
    "veryLong": _tema("Muito longo", "A solução tem quatro lances ou mais.", "tamanho"),

    # ---- Fase da partida -----------------------------------------------------------------------
    "opening": _tema("Abertura", "Tática nos primeiros lances da partida.", "fase"),
    "middlegame": _tema("Meio-jogo", "Tática no meio da partida.", "fase"),

    # ---- Origem --------------------------------------------------------------------------------
    "master": _tema("Partida de mestre", "Puzzle de uma partida de jogador titulado.", "origem"),
    "masterVsMaster": _tema("Mestre contra mestre", "Puzzle de uma partida entre dois jogadores titulados.",
                            "origem"),
    "superGM": _tema("Partida de super GM", "Puzzle de uma partida entre os melhores do mundo.", "origem"),
}

# Grupos que só descrevem o puzzle (tamanho, fase, origem, objetivo): não são escolhidos como "tema"
# na seleção nem no modo "Por tema"
GRUPOS_DESCRITIVOS = frozenset({"objetivo", "tamanho", "fase", "origem"})


def nome_do_tema(tema: str) -> str:
    """Nome em português; um tema desconhecido (novo no Lichess) aparece com o nome original."""
    info = TEMAS.get(tema)
    return info["nome"] if info else tema


def info_do_tema(tema: str) -> dict:
    """Tudo sobre um tema, inclusive os desconhecidos (grupo `tatica`, sem descrição)."""
    info = TEMAS.get(tema)
    if info is None:
        return {"tema": tema, "nome": tema, "descricao": "", "grupo": "tatica", "motivos": [], "basico": False}
    return {"tema": tema, **info, "motivos": list(info["motivos"])}


def e_descritivo(tema: str) -> bool:
    info = TEMAS.get(tema)
    return info is not None and info["grupo"] in GRUPOS_DESCRITIVOS


def temas_do_motivo(motivo: str) -> list[str]:
    """Temas de puzzle para treinar um motivo da 2.3 (ex.: `garfo` → `["fork"]`).

    Os temas básicos vêm primeiro (são os que têm mais puzzles em todas as faixas)."""
    temas = [tema for tema, info in TEMAS.items() if motivo in info["motivos"]]
    return sorted(temas, key=lambda tema: not TEMAS[tema]["basico"])


def lista_de_temas() -> list[dict]:
    """A tabela inteira, na ordem dos grupos (para a API e a interface)."""
    return [info_do_tema(tema) for tema in TEMAS]
