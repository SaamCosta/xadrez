"""Subfase 2.3: detectores de motivos táticos e a frase em português.

As posições são construídas à mão; as linhas do computador também (é o que a análise grava:
`pv_san` a partir da posição e, para o lance jogado, a linha do lance seguinte).
"""

import json

import chess
import pytest

from app.servidor import analise as an
from app.servidor import motivos as mo
from app.servidor.partidas import Partidas

RAPIDO = {"profundidade": 12}


def dados(fen, uci, classificacao="erro", melhor=None, pv="", resposta="", **extra):
    return mo.DadosLance(fen_antes=fen, uci=uci, classificacao=classificacao, melhor_uci=melhor, pv_san=pv,
                         resposta_san=resposta, **extra)


def um(motivos, tipo, lance):
    achados = [m for m in motivos if m["tipo"] == tipo and m["lance"] == lance]
    assert achados, f"sem {tipo}/{lance} em {motivos}"
    return achados[0]


def tipos(motivos):
    return {(m["tipo"], m["lance"]) for m in motivos}


# ---- Contas -----------------------------------------------------------------------------------

def test_material_e_fim_da_linha_contam_depois_da_resposta():
    board = chess.Board("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1")
    assert mo.material(board, chess.WHITE) == 0
    linha = mo.linha_de_san(board, "exd5 Kd7 Kd2 Kd6")
    assert mo.ganho_na_linha(board, linha) == 1
    # Linha ímpar: o último lance (uma captura pela metade) não conta
    assert mo.ganho_na_linha(board, linha[:1]) == 1 and mo.ganho_na_linha(board, linha[:3]) == 1
    assert mo.linha_de_san(board, "exd5 lixo Kd2") == linha[:1]


def test_peca_defendida_por_peca_cravada_conta_como_sem_defesa():
    # O cavalo de d7 defende o bispo de e5, mas está cravado no rei pelo bispo de b5
    board = chess.Board("4k3/3n4/8/1B2b3/8/8/8/4RK2 w - - 0 1")
    assert mo.perda_se_capturada(board, chess.E5) == 3


# ---- Peça pendurada (o lance jogado) ----------------------------------------------------------

def test_pendurada_a_peca_foi_para_uma_casa_sem_defesa():
    # Partida nº 4: 5.Dg4?? Cxg4
    d = dados("r1bqkb1r/pp1ppppp/5n2/2p5/3NP3/8/PPP2PPP/RNBQKB1R w KQkq - 1 5", "d1g4", "capivarada",
              melhor="e4e5", pv="e5 cxd4 exf6 e5", resposta="Nxg4 Nf3 e6 a4")
    m = um(mo.detectar(d), "pendurada", "jogado")
    assert (m["como"], m["peca"], m["casa"], m["sem_defesa"]) == ("foi_para", "dama", "g4", True)
    assert mo.frase(mo.detectar(d), "capivarada", voce_jogou=True) == (
        "Você levou a dama para g4, onde ela ficava sem defesa: o computador podia capturá-la de graça com Cxg4.")
    # Do lado do computador, as pessoas trocam
    assert mo.frase(mo.detectar(d), "capivarada", voce_jogou=False).startswith("O computador levou a dama para g4")
    assert "você podia capturá-la de graça" in mo.frase(mo.detectar(d), "capivarada", voce_jogou=False)


def test_pendurada_tirou_o_defensor():
    # O cavalo de c2 defendia o bispo de e3; Cb4?? e a dama captura
    d = dados("6k1/5ppp/8/4q3/8/4B3/2N3PP/6K1 w - - 0 1", "c2b4", resposta="Qxe3+ Kh1 g6 Nd3")
    m = um(mo.detectar(d), "pendurada", "jogado")
    assert (m["como"], m["movida"], m["casa"]) == ("tirou_defensor", "cavalo", "e3")
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "Ao mover o cavalo, você deixou o bispo de e3 sem defesa: o computador podia capturá-lo de graça com Dxe3+.")


def test_pendurada_nao_salvou_a_peca_atacada():
    d = dados("6k1/5ppp/8/8/4p3/5N2/7P/6K1 w - - 0 1", "h2h3", resposta="exf3 Kf2 g5 Kxf3")
    m = um(mo.detectar(d), "pendurada", "jogado")
    assert m["como"] == "nao_salvou"
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "O cavalo de f3 estava atacado e continuou sem defesa: o computador podia capturá-lo de graça com exf3.")


def test_pendurada_abriu_caminho():
    # O cavalo de e4 tapava a diagonal do bispo de b7 até a torre de h1
    d = dados("6k1/1b3ppp/8/8/4N3/8/PP6/1K5R w - - 0 1", "e4c3", resposta="Bxh1 Kc2 Bf3 Kd3")
    m = um(mo.detectar(d), "pendurada", "jogado")
    assert m["como"] == "abriu_linha" and m["atacante"] == {"peca": "bispo", "casa": "b7"}
    assert mo.frase(mo.detectar(d), "erro", True).startswith(
        "Ao mover o cavalo, você abriu caminho para o bispo de b7 atacar a torre de h1")


def test_peca_atacada_por_peca_menor():
    # O cavalo de f3 está defendido pelo peão de g2, mas um peão vale menos
    d = dados("6k1/5ppp/8/8/4p3/5N2/6PP/6K1 w - - 0 1", "h2h3", resposta="exf3 gxf3 g5 Kg2")
    m = um(mo.detectar(d), "pendurada", "jogado")
    assert not m["sem_defesa"]
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "O cavalo de f3 estava atacado pelo peão de e4, que vale menos, e ficou lá: o computador ganhava material com exf3.")


def test_troca_ruim():
    # 4.Bxf7+?? Rxf7: o bispo por um peão
    d = dados("rnbqk2r/pppp1ppp/5n2/2b1p3/2B1P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4", "c4f7", "capivarada",
              resposta="Kxf7 O-O d6 c3")
    m = um(mo.detectar(d), "troca_ruim", "jogado")
    assert (m["deu"], m["recebeu"]) == ("bispo", "peão")
    assert ("pendurada", "jogado") not in tipos(mo.detectar(d))
    assert mo.frase(mo.detectar(d), "capivarada", True) == (
        "Você deu o bispo por um peão: o computador recapturava em f7 com Rxf7.")


# ---- O melhor lance: capturas -------------------------------------------------------------------

def test_podia_capturar_de_graca_e_capturou():
    # Partida nº 4: 5...Da5+? em vez de Cxg4
    fen = "r1bqkb1r/pp1ppppp/5n2/2p5/3NP1Q1/8/PPP2PPP/RNB1KB1R b KQkq - 2 5"
    d = dados(fen, "d8a5", "capivarada", melhor="f6g4", pv="Nxg4 Nf3 e6 a4")
    m = um(mo.detectar(d), "pendurada", "melhor")
    assert m["como"] == "de_graca"
    assert mo.frase(mo.detectar(d), "capivarada", voce_jogou=False) == (
        "O computador podia capturar a dama de g4 de graça com Cxg4.")
    feito = dados(fen, "f6g4", "melhor", melhor="f6g4", pv="Nxg4 Nf3 e6 a4")
    assert mo.frase(mo.detectar(feito), "melhor", voce_jogou=False) == "O computador capturou a dama de g4 de graça."


def test_faltou_recapturar():
    # Partida nº 4: 4...Cf6? em vez de cxd4 (o cavalo branco acabou de capturar em d4)
    d = dados("r1bqkbnr/pp1ppppp/8/2p5/3NP3/8/PPP2PPP/RNBQKB1R b KQkq - 0 4", "g8f6", "capivarada",
              melhor="c5d4", pv="cxd4 Qxd4 e6 Nc3", capturado_antes=(chess.D4, 1))
    assert um(mo.detectar(d), "pendurada", "melhor")["como"] == "recaptura"
    assert mo.frase(mo.detectar(d), "capivarada", True) == "Faltou recapturar: cxd4 tomava de volta o cavalo de d4."


def test_troca_nao_vira_ganho_de_material():
    # Partida nº 7: 5...cxd4 6.exf6: cada lado captura um cavalo (é só uma troca)
    troca = dados("r1bqkb1r/pp1ppppp/5n2/2p1P3/3N4/8/PPP2PPP/RNBQKB1R b KQkq - 0 5", "c5d4", "melhor",
                  melhor="c5d4", pv="cxd4 exf6 e5 c3 Qxf6 cxd4 exd4 Bd3 Qe6+ Qe2")
    assert mo.detectar(troca) == []
    # E a captura de volta não é "ganhou material"
    volta = dados("r1bqkb1r/pp1ppppp/5n2/4P3/3p4/8/PPP2PPP/RNBQKB1R w KQkq - 0 6", "e5f6", "melhor",
                  melhor="e5f6", pv="exf6 e5 c3 Qxf6 cxd4 exd4", capturado_antes=(chess.D4, 3))
    assert mo.frase(mo.detectar(volta), "melhor", True) == ""


def test_captura_que_a_linha_desmente_nao_conta():
    # O peão de d5 "está sem defesa", mas na linha as pretas recuperam material logo em seguida
    d = dados("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e1e2", "erro", melhor="e4d5", pv="exd5 Kd7")
    assert um(mo.detectar(d), "pendurada", "melhor")  # aqui confirma (+1)
    falsa = dados("4k3/8/8/3p4/4P3/8/8/4K3 w - - 0 1", "e1e2", "erro", melhor="e4d5", pv="exd5")
    assert mo.detectar(falsa)  # linha curta: conta até o fim
    desmentida = dados("4k3/8/2b5/3p4/4P3/8/8/4K3 w - - 0 1", "e1e2", "erro", melhor="e4d5",
                       pv="exd5 Bxd5 Kd2 Kd7")
    assert ("pendurada", "melhor") not in tipos(mo.detectar(desmentida))


# ---- Táticas ---------------------------------------------------------------------------------------

def test_garfo_perdido():
    d = dados("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "e1e2", "capivarada", melhor="d5c7", pv="Nc7+ Kd7 Nxa8 Kc6")
    m = um(mo.detectar(d), "garfo", "melhor")
    assert [a["peca"] for a in m["alvos"]] == ["rei", "torre"]
    assert mo.frase(mo.detectar(d), "capivarada", True) == (
        "Havia um garfo: Cc7+ atacava o rei e a torre de a8 ao mesmo tempo.")


def test_garfo_aproveitado():
    d = dados("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "d5c7", "melhor", melhor="d5c7", pv="Nc7+ Kd7 Nxa8 Kc6")
    assert mo.frase(mo.detectar(d), "melhor", True) == (
        "Você aproveitou um garfo: Cc7+ ataca o rei e a torre de a8 ao mesmo tempo.")


def test_garfo_permitido():
    # 1.h3?? e o cavalo das pretas dá o garfo em c2
    d = dados("4k3/8/8/8/3n4/8/7P/R3K3 w - - 0 1", "h2h3", resposta="Nc2+ Kd2 Nxa1 Kc1")
    um(mo.detectar(d), "garfo", "jogado")
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "Este lance permitia um garfo: Cc2+ atacava o rei e a torre de a1 ao mesmo tempo.")


def test_garfo_que_nao_ganha_nada_nao_conta():
    # O cavalo ataca rei e torre, mas a torre de b7 o captura na hora
    d = dados("r3k3/1r6/8/3N4/8/8/8/4K3 w - - 0 1", "e1e2", "erro", melhor="d5c7", pv="Nc7+ Rxc7 Ke2 Kd7")
    assert ("garfo", "melhor") not in tipos(mo.detectar(d))


def test_cravada_absoluta():
    d = dados("4k3/pp5p/2n5/8/3P4/8/8/5BK1 w - - 0 1", "g1g2", melhor="f1b5",
              pv="Bb5 Kd7 d5 Kd6 dxc6 bxc6 Ba4 Kc5")
    m = um(mo.detectar(d), "cravada", "melhor")
    assert m["variante"] == "absoluta" and m["frente"] == {"peca": "cavalo", "casa": "c6"}
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "Havia uma cravada: Bb5 cravava o cavalo de c6 no rei, e ele não podia sair do lugar.")


def test_cravada_relativa():
    d = dados("3q3k/p6p/5n2/8/4N3/8/8/2B3K1 w - - 0 1", "g1g2", melhor="c1g5", pv="Bg5 h6 Bxf6 Qxf6 Nxf6 a6")
    m = um(mo.detectar(d), "cravada", "melhor")
    assert m["variante"] == "relativa" and m["atras"]["peca"] == "dama"
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "Havia uma cravada: Bg5 cravava o cavalo de f6 na dama de d8; se ele saísse, a dama de d8 ficaria exposta.")


def test_cravada_explorada():
    # O cavalo de f6 já estava cravado no rei pelo bispo de b2; g5 o ataca
    d = dados("7k/p6p/5n2/8/6P1/8/1B6/6K1 w - - 0 1", "g1f2", melhor="g4g5", pv="g5 a6 gxf6 Kg8")
    m = um(mo.detectar(d), "cravada", "melhor")
    assert m["variante"] == "explorada"
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "Havia uma peça cravada: o cavalo de f6 estava cravado no rei, e g5 o atacava sem que ele pudesse fugir.")


def test_espeto():
    d = dados("3k3r/1pp5/8/8/8/8/6PP/R5K1 w - - 0 1", "h2h3", melhor="a1a8", pv="Ra8+ Kd7 Rxh8 Ke6")
    m = um(mo.detectar(d), "espeto", "melhor")
    assert m["frente"]["peca"] == "rei" and m["atras"] == {"peca": "torre", "casa": "h8"}
    assert ("cravada", "melhor") not in tipos(mo.detectar(d))
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "Havia um espeto: Ta8+ atacava o rei, e atrás dele estava a torre de h8.")


def test_xeque_descoberto():
    d = dados("4k3/1q5p/8/8/4N3/8/6PP/4R1K1 w - - 0 1", "h2h3", "capivarada", melhor="e4c5",
              pv="Nc5+ Kd8 Nxb7+ Kc7")
    m = um(mo.detectar(d), "xeque_descoberto", "melhor")
    assert not m["duplo"]
    assert mo.frase(mo.detectar(d), "capivarada", True) == (
        "Havia um xeque descoberto: com Cc5+, o cavalo saía da frente e a torre de e1 dava xeque.")


def test_ataque_descoberto():
    d = dados("3q2k1/5ppp/8/8/8/3B4/5PPP/3R2K1 w - - 0 1", "h2h3", "capivarada", melhor="d3h7",
              pv="Bxh7+ Kxh7 Rxd8 f6")
    m = um(mo.detectar(d), "ataque_descoberto", "melhor")
    assert m["alvo"] == {"peca": "dama", "casa": "d8"}
    assert mo.frase(mo.detectar(d), "capivarada", True) == (
        "Havia um ataque descoberto: com Bxh7+, o bispo saía da frente e a torre de d1 passava a atacar a dama de d8.")


def test_peca_presa():
    # g5 ataca o bispo de h4, que não tem casa segura (g3 é atacada pelo peão de f4)
    d = dados("1k6/6p1/7p/8/5p1B/8/5P2/1K6 b - - 0 1", "b8c8", melhor="g7g5", pv="g5 Bg3 fxg3 fxg3")
    m = um(mo.detectar(d), "peca_presa", "melhor")
    assert m["presa"] == {"peca": "bispo", "casa": "h4"}
    assert mo.frase(mo.detectar(d), "erro", False) == (
        "Havia uma peça presa: com g5, o bispo de h4 ficava atacado e sem casa segura para fugir.")


def test_peca_com_fuga_nao_esta_presa():
    # Sem o peão de f4, o bispo foge para g3
    d = dados("1k6/6p1/7p/8/7B/8/5P2/1K6 b - - 0 1", "b8c8", melhor="g7g5", pv="g5 Bg3 Kc7 Kc2")
    assert mo.detectar(d) == []


# ---- Mate, promoção e rei exposto ------------------------------------------------------------------

def test_mate_perdido():
    d = dados("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "h2h3", "erro", melhor="a1a8", pv="Ra8#",
              mate_perdido=True, mate_a_favor=1)
    um(mo.detectar(d), "mate", "melhor")
    assert mo.frase(mo.detectar(d), "erro", True) == "Havia xeque-mate em um lance: Ta8#."
    em_dois = dados("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "h2h3", "erro", melhor="a1a8", pv="Ra8#",
                    mate_perdido=True, mate_a_favor=2)
    assert mo.frase(mo.detectar(em_dois), "erro", True) == (
        "Havia um xeque-mate forçado em 2 lances, começando com Ta8#.")


def test_mate_permitido():
    d = dados("6k1/5ppp/8/8/8/8/5PPP/R5K1 b - - 0 1", "g8h8", "capivarada", resposta="Ra8#",
              mate_permitido=True, mate_contra=1)
    um(mo.detectar(d), "mate", "jogado")
    assert mo.frase(mo.detectar(d), "capivarada", True) == "Este lance permitia xeque-mate em um lance: Ta8#."


def test_xeque_mate_dado():
    d = dados("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1", "a1a8", "melhor", melhor="a1a8", pv="Ra8#", mate_contra=0)
    assert mo.frase(mo.detectar(d), "melhor", True) == "Xeque-mate!"


def test_promocao_perdida():
    d = dados("8/4P3/8/8/8/8/k7/6K1 w - - 0 1", "g1f2", "erro", melhor="e7e8q", pv="e8=Q Kb3")
    um(mo.detectar(d), "promocao", "melhor")
    assert mo.frase(mo.detectar(d), "erro", True) == "Você podia promover o peão com e8=D."


def test_rei_exposto_quando_o_melhor_era_o_roque():
    d = dados("rnbqkbnr/pppp1ppp/8/8/8/5N2/PPPPBPPP/RNBQK2R w KQkq - 0 4", "a2a3", "erro", melhor="e1g1", pv="O-O")
    um(mo.detectar(d), "rei_exposto", "jogado")
    assert mo.frase(mo.detectar(d), "erro", True) == (
        "Seu rei ainda está no centro, sem roque, e a coluna e está aberta: fica mais fácil atacá-lo. "
        "Fazer o roque (O-O) punha o rei em segurança.")
    # Com o peão do rei no lugar, o centro não está aberto
    fechado = dados("rnbqkbnr/pppp1ppp/8/8/4P3/5N2/PPPPBPPP/RNBQK2R w KQkq - 0 4", "a2a3", "erro", melhor="e1g1",
                    pv="O-O")
    assert mo.detectar(fechado) == []


def test_lance_bom_nao_tem_motivo():
    d = dados("r3k3/8/8/3N4/8/8/8/4K3 w - - 0 1", "e1e2", "bom", melhor="d5c7", pv="Nc7+ Kd7 Nxa8 Kc6")
    assert mo.detectar(d) == [] and mo.frase([], "bom", True) == ""


def test_lance_sem_motivo_seguro_fica_sem_frase():
    # Um erro "posicional": nenhuma captura nem tática na linha
    d = dados(chess.STARTING_FEN, "g2g4", "imprecisao", melhor="e2e4", pv="e4 e5 Nf3 Nc6", resposta="d5 h3 e5 d3")
    assert mo.detectar(d) == [] and mo.frase([], "imprecisao", True) == ""


def test_so_jogado_nao_conta_o_melhor_lance():
    d = dados("r1bqkb1r/pp1ppppp/5n2/2p5/3NP3/8/PPP2PPP/RNBQKB1R w KQkq - 1 5", "d1g4", "capivarada",
              melhor="d4b5", pv="Nb5 a6", resposta="Nxg4 Nf3 e6 a4")
    texto = mo.frase(mo.detectar(d), "capivarada", True, so_jogado=True)
    assert "Cxg4" in texto and "Cb5" not in texto


def test_tentativa():
    motivos = mo.motivos_da_tentativa(
        "r1bqkb1r/pp1ppppp/5n2/2p5/3NP3/8/PPP2PPP/RNBQKB1R w KQkq - 1 5", "d1g4",
        mo.linha_de_san(chess.Board("r1bqkb1r/pp1ppppp/5n2/2p5/3NP1Q1/8/PPP2PPP/RNB1KB1R b KQkq - 2 5"),
                        "Nxg4 Nf3 e6 a4"),
        "capivarada", mate_permitido=False, mate_contra=None)
    assert ("pendurada", "jogado") in tipos(motivos)
    assert mo.motivos_da_tentativa(chess.STARTING_FEN, "e2e4", [], "bom", False, None) == []


# ---- A partida inteira e o JSON ----------------------------------------------------------------------

def linha_banco(ply, fen, uci, classificacao, melhor, pv, antes_mate=None, depois_mate=None, perdido=0, permitido=0):
    return {"ply": ply, "fen_antes": fen, "lance_uci": uci, "classificacao": classificacao, "melhor_uci": melhor,
            "pv_san": pv, "aval_antes_mate": antes_mate, "aval_depois_mate": depois_mate,
            "mate_perdido": perdido, "mate_permitido": permitido}


def test_motivos_da_partida_usa_a_linha_do_lance_seguinte():
    # 1.e4 e5 2.Bc4 Cc6 3.Dh5 Cf6?? 4.Dxf7#: o mate vem da linha gravada no lance 7 (as pretas jogam com
    # o mate contra elas); o banco grava as avaliações do ponto de vista das brancas
    board = chess.Board()
    linhas = []
    for ply, san in enumerate("e4 e5 Bc4 Nc6 Qh5 Nf6 Qxf7#".split(), start=1):
        lance = board.parse_san(san)
        linhas.append(linha_banco(ply, board.fen(), lance.uci(), "melhor", lance.uci(), san))
        board.push(lance)
    linhas[5].update(classificacao="capivarada", melhor_uci="d8e7", pv_san="Qe7", aval_depois_mate=1, mate_permitido=1)
    linhas[6].update(aval_antes_mate=1, aval_depois_mate=0)
    motivos = mo.motivos_da_partida(linhas)
    assert um(motivos[5], "mate", "jogado") == {"lance": "jogado", "tipo": "mate", "em": 1, "san": "Qxf7#"}
    assert mo.frase(motivos[5], "capivarada", voce_jogou=False) == "Este lance permitia xeque-mate em um lance: Dxf7#."
    assert mo.frase(motivos[6], "melhor", voce_jogou=True) == "Xeque-mate!"


def test_json_tem_versao():
    texto = mo.para_json([{"lance": "jogado", "tipo": "pendurada"}])
    assert json.loads(texto)["versao"] == mo.VERSAO
    assert mo.de_json(texto) == [{"lance": "jogado", "tipo": "pendurada"}]
    assert mo.de_json(None) is None and mo.de_json("lixo") is None
    assert mo.de_json(json.dumps({"versao": mo.VERSAO - 1, "motivos": []})) is None  # versão antiga: refazer
    assert mo.de_json(mo.para_json([])) == []


# ---- Com a análise de verdade (Stockfish) --------------------------------------------------------------

def test_analise_grava_motivos_e_le_os_antigos(motor):
    from test_analise import esperar, partida_salva

    partidas = Partidas()
    analisador = an.Analisador(motor, partidas, lambda: RAPIDO)
    try:
        pid = partida_salva(partidas, "e4 e5 Nf3 Qh4 Nxh4", "1-0")  # o jogador é das brancas
        analisador.agendar(pid)
        lances = esperar(analisador, pid)["analise"]["lances"]
        assert lances[3]["explicacao"] == (
            "O computador levou a dama para h4, onde ela ficava sem defesa: você podia capturá-la de graça com Cxh4.")
        assert ("pendurada", "jogado") in tipos(lances[3]["motivos"])
        assert lances[4]["explicacao"] == "Você capturou a dama de h4 de graça."
        gravadas = partidas.consultar("SELECT motivos, explicacao FROM analises_lances WHERE partida_id = ? AND ply = 4",
                                      (pid,))[0]
        assert mo.de_json(gravadas["motivos"]) == lances[3]["motivos"] and gravadas["explicacao"] == lances[3]["explicacao"]

        # Uma análise de antes da 2.3 (sem motivos) ou de outra versão ganha os motivos na leitura
        partidas.executar("UPDATE analises_lances SET motivos = NULL, explicacao = NULL WHERE partida_id = ?", (pid,))
        partidas.executar("UPDATE analises_lances SET motivos = ? WHERE partida_id = ? AND ply = 1",
                          (json.dumps({"versao": 0, "motivos": []}), pid))
        relidos = an.ler(partidas, pid)["lances"]
        assert [l["explicacao"] for l in relidos] == [l["explicacao"] for l in lances]
        assert all(mo.de_json(l["motivos"]) is not None
                   for l in partidas.consultar("SELECT motivos FROM analises_lances WHERE partida_id = ?", (pid,)))
    finally:
        analisador.encerrar()
        partidas.fechar()


@pytest.mark.parametrize("cor, esperado", [("pretas", "Você levou a dama"), ("brancas", "O computador levou a dama")])
def test_frase_segue_a_cor_do_jogador(cor, esperado):
    partidas = Partidas()
    try:
        cursor = partidas.executar(
            "INSERT INTO partidas (iniciada_em, modo, nivel, cor_jogador, resultado, fen_inicial, pgn, lances)"
            " VALUES ('2026-11-08T10:00:00', 'treino', 1, ?, '1-0', ?, '', 2)", (cor, chess.STARTING_FEN))
        pid = cursor.lastrowid
        partidas.executar("INSERT INTO analises_partidas (partida_id, analisada_em, contagens) VALUES (?, 'x', '{}')",
                          (pid,))
        fen_dh4 = "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"
        fen_cxh4 = "rnb1kbnr/pppp1ppp/8/4p3/4P2q/5N2/PPPP1PPP/RNBQKB1R w KQkq - 2 3"
        for ply, fen, uci, classe, melhor, pv in ((4, fen_dh4, "d8h4", "capivarada", "b8c6", "Nc6"),
                                                 (5, fen_cxh4, "f3h4", "melhor", "f3h4", "Nxh4 Nc6 Nf3 d6")):
            partidas.executar(
                "INSERT INTO analises_lances (partida_id, ply, fen_antes, lance_uci, lance_san, classificacao,"
                " melhor_uci, pv_san) VALUES (?, ?, ?, ?, '', ?, ?, ?)", (pid, ply, fen, uci, classe, melhor, pv))
        lance = an.ler(partidas, pid)["lances"][0]
        assert lance["explicacao"].startswith(esperado)
    finally:
        partidas.fechar()
