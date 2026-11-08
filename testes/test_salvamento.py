"""Partidas salvas no banco, relógio, desfazer e ajudas (sem precisar do Stockfish)."""

import chess
import chess.pgn
import io
import pytest

from app.servidor.partidas import ErroPartida, Partidas


class TempoFalso:
    def __init__(self):
        self.t = 5000.0

    def __call__(self):
        return self.t

    def passar(self, segundos):
        self.t += segundos


def jogar(partida, *ucis):
    """Joga os lances alternando jogador e computador, conforme a vez."""
    for uci in ucis:
        if partida.board.turn == partida.cor_jogador:
            assert partida.jogar_lance_do_jogador(uci) is not None
        else:
            assert partida.jogar_lance_do_computador(chess.Move.from_uci(uci))


@pytest.fixture
def arquivo(tmp_path):
    return tmp_path / "dados" / "xadrez.db"


# ---- Salvar e continuar ----------------------------------------------------------------------

def test_cada_lance_e_gravado_e_a_partida_continua_depois_de_fechar(arquivo):
    tempo = TempoFalso()
    partidas = Partidas(arquivo, agora=tempo)
    p = partidas.criar(3, "brancas", "treino", "5+3")
    jogar(p, "e2e4", "e7e5", "g1f3")
    tempo.passar(7)  # as pretas (computador) pensam 7 s
    jogar(p, "b8c6")
    p.registrar_uso("dicas")
    partidas.salvar(p)
    tempo.passar(4)  # o jogador pensa 4 s e fecha o app
    partidas.salvar_abertas()
    partidas.fechar()

    tempo.passar(3600)  # o app ficou fechado uma hora
    reaberto = Partidas(arquivo, agora=tempo)
    q = reaberto.obter(p.id)
    assert q is not p
    assert [m.uci() for m in q.board.move_stack] == ["e2e4", "e7e5", "g1f3", "b8c6"]
    assert (q.nivel, q.modo, q.cor_jogador) == (3, "treino", chess.WHITE)
    assert q.usadas["dicas"] == 1 and q.ajudas == p.ajudas
    relogio = q.relogio.estado()
    assert relogio["texto"] == "5+3" and relogio["correndo"] == "brancas"
    # Brancas: 300 - 4 (o primeiro lance não conta, o segundo levou 0 s + 3 de incremento e mais 4 s pensando)
    assert relogio["brancas_ms"] == 300_000 + 3_000 - 4_000
    assert relogio["pretas_ms"] == 300_000 - 7_000 + 3_000
    assert reaberto.em_andamento()["id"] == p.id


def test_partida_terminada_fica_na_lista_e_sai_da_memoria(arquivo):
    partidas = Partidas(arquivo)
    p = partidas.criar(1, "pretas", "livre")
    jogar(p, "f2f3", "e7e5", "g2g4", "d8h4")
    partidas.salvar(p)
    assert p.fim["motivo"] == "xeque-mate" and p.fim["vencedor"] == "jogador"
    lista = partidas.listar()
    assert len(lista) == 1
    item = lista[0]
    assert item["vencedor"] == "jogador" and item["lances"] == 2 and item["resultado"] == "0-1"
    assert item["relogio"] is None and not item["em_andamento"]
    assert partidas.em_andamento() is None
    # Carregada de novo do banco, para o visualizador
    q = partidas.obter(p.id)
    assert q.fim["titulo"] == "Você venceu!" and len(q.board.move_stack) == 4
    with pytest.raises(ErroPartida):
        q.jogar_lance_do_jogador("a7a6")


def test_filtros_da_lista(arquivo):
    partidas = Partidas(arquivo)
    vitoria = partidas.criar(1, "pretas", "livre")
    jogar(vitoria, "f2f3", "e7e5", "g2g4", "d8h4")
    partidas.salvar(vitoria)
    derrota = partidas.criar(2, "brancas", "treino")
    jogar(derrota, "e2e4", "e7e5")
    derrota.desistir()
    partidas.salvar(derrota)
    andamento = partidas.criar(5, "brancas", "treino", "10+0")
    jogar(andamento, "d2d4")
    partidas.salvar(andamento)

    def ids(**filtros):
        return [p["id"] for p in partidas.listar(**filtros)]

    assert ids() == [andamento.id, derrota.id, vitoria.id]
    assert ids(resultado="vitorias") == [vitoria.id]
    assert ids(resultado="derrotas") == [derrota.id]
    assert ids(resultado="andamento") == [andamento.id]
    assert ids(resultado="empates") == []
    assert ids(nivel=2) == [derrota.id]
    assert ids(modo="livre") == [vitoria.id]
    with pytest.raises(ErroPartida):
        partidas.listar(resultado="talvez")


def test_partida_sem_lances_some_quando_outra_comeca(arquivo):
    partidas = Partidas(arquivo)
    vazia = partidas.criar(1, "brancas", "treino")
    com_lance = partidas.criar(1, "pretas", "treino")
    jogar(com_lance, "e2e4")
    partidas.salvar(com_lance)
    partidas.criar(2, "brancas", "treino")
    with pytest.raises(ErroPartida):
        partidas.obter(vazia.id)
    assert partidas.obter(com_lance.id).board.move_stack


def test_pgn_tem_as_informacoes_da_partida(arquivo):
    tempo = TempoFalso()
    partidas = Partidas(arquivo, agora=tempo)
    p = partidas.criar(4, "pretas", "treino", "3+2")
    jogar(p, "e2e4", "c7c5", "g1f3")
    tempo.passar(5)
    jogar(p, "d7d6")
    p.registrar_uso("dicas")
    p.registrar_uso("avisos")
    p.desistir()
    jogo = chess.pgn.read_game(io.StringIO(p.pgn()))
    h = jogo.headers
    assert h["White"] == "Computador nível 4 (Casual)" and h["Black"] == "Você"
    assert h["Result"] == "1-0" and h["TimeControl"] == "180+2" and h["Nivel"] == "4"
    assert h["Modo"] == "treino" and h["MotivoFim"] == "desistência" and h["Termination"] == "normal"
    assert h["Ajudas"] == "dicas: 1, avisos de lance: 1"
    assert h["Event"] == "Partida contra o computador (Treino)"
    relogios = [no.clock() for no in jogo.mainline()]
    assert relogios == [180, 180, 182, 177]  # o 4º lance levou 5 s (e ganhou 2 de incremento)


# ---- Relógio --------------------------------------------------------------------------------------

def test_derrota_por_tempo(arquivo):
    tempo = TempoFalso()
    partidas = Partidas(arquivo, agora=tempo)
    p = partidas.criar(1, "brancas", "livre", "1+0")
    jogar(p, "e2e4", "e7e5")
    tempo.passar(60.5)
    assert p.jogar_lance_do_jogador("g1f3") is None  # chegou tarde: o tempo já tinha acabado
    assert p.fim["motivo"] == "tempo" and p.fim["vencedor"] == "computador"
    assert p.fim["resultado"] == "0-1" and p.relogio.estado()["brancas_ms"] == 0
    assert "tempo acabou" in p.fim["texto"]


def test_computador_tambem_perde_por_tempo(arquivo):
    tempo = TempoFalso()
    partidas = Partidas(arquivo, agora=tempo)
    p = partidas.criar(1, "brancas", "livre", "1+0")
    jogar(p, "e2e4", "e7e5", "g1f3")
    tempo.passar(61)
    assert p.jogar_lance_do_computador(chess.Move.from_uci("b8c6")) is False
    assert p.fim["vencedor"] == "jogador" and p.fim["titulo"] == "Você venceu!"


def test_tempo_esgotado_sem_material_do_outro_lado_e_empate(arquivo):
    tempo = TempoFalso()
    partidas = Partidas(arquivo, agora=tempo)
    p = partidas.criar(1, "brancas", "livre", "1+0")
    # O computador (pretas) só tem o rei: não pode vencer por tempo
    p.board = chess.Board("4k3/8/8/8/8/8/4P3/R3K3 w - - 0 1")
    jogar(p, "a1a2", "e8d8")
    tempo.passar(70)
    assert p.conferir_tempo()
    assert p.fim["resultado"] == "1/2-1/2" and p.fim["motivo"] == "tempo"


def test_tempo_acaba_com_o_app_fechado_nao_conta(arquivo):
    tempo = TempoFalso()
    partidas = Partidas(arquivo, agora=tempo)
    p = partidas.criar(1, "brancas", "livre", "1+0")
    jogar(p, "e2e4", "e7e5")
    tempo.passar(50)
    partidas.salvar_abertas()
    partidas.fechar()
    tempo.passar(500)
    q = Partidas(arquivo, agora=tempo).obter(p.id)
    assert not q.conferir_tempo()
    assert 9_000 <= q.relogio.restante(chess.WHITE) <= 10_000


# ---- Desfazer e ajudas -------------------------------------------------------------------------

def test_desfazer_volta_o_lance_do_jogador_e_a_resposta(arquivo):
    partidas = Partidas(arquivo)
    p = partidas.criar(1, "brancas", "treino")
    with pytest.raises(ErroPartida, match="nenhum lance seu"):
        p.desfazer()
    jogar(p, "e2e4", "e7e5", "g1f3", "b8c6")
    p.desfazer()
    assert [m.uci() for m in p.board.move_stack] == ["e2e4", "e7e5"]
    assert p.usadas["desfazer"] == 1 and p.vez_do_jogador


def test_desfazer_limitado_no_nivel_3(arquivo):
    partidas = Partidas(arquivo)
    p = partidas.criar(3, "pretas", "treino")
    jogar(p, "e2e4", "e7e5", "g1f3")
    for _ in range(3):
        p.desfazer()
        jogar(p, "e7e5", "g1f3")
    assert p.resumo_ajudas()["restantes"]["desfazer"] == 0
    assert not p.resumo_ajudas()["pode_desfazer"]
    with pytest.raises(ErroPartida, match="todas"):
        p.desfazer()


def test_sem_desfazer_com_relogio_no_livre_e_nos_niveis_altos(arquivo):
    partidas = Partidas(arquivo)
    com_relogio = partidas.criar(1, "brancas", "treino", "10+5")
    jogar(com_relogio, "e2e4", "e7e5")
    assert com_relogio.resumo_ajudas()["desfazer_bloqueado"]
    with pytest.raises(ErroPartida, match="relógio"):
        com_relogio.desfazer()
    livre = partidas.criar(1, "brancas", "livre")
    jogar(livre, "e2e4", "e7e5")
    with pytest.raises(ErroPartida, match="Livre"):
        livre.desfazer()
    nivel5 = partidas.criar(5, "brancas", "treino")
    jogar(nivel5, "e2e4", "e7e5")
    with pytest.raises(ErroPartida, match="desligada"):
        nivel5.desfazer()


def test_ajudas_por_nivel_modo_e_engrenagem(arquivo):
    partidas = Partidas(arquivo)
    livre = partidas.criar(1, "brancas", "livre")
    assert livre.resumo_ajudas()["ativas"] is False
    with pytest.raises(ErroPartida, match="Livre"):
        livre.exigir_ajuda("dicas")
    with pytest.raises(ErroPartida, match="Livre"):
        livre.ajustar_ajudas(dict(livre.ajudas))

    p = partidas.criar(8, "brancas", "treino")
    with pytest.raises(ErroPartida, match="desligada"):
        p.exigir_ajuda("dicas")
    # Na engrenagem, o jogador liga 1 dica
    p.ajustar_ajudas({**p.ajudas, "dicas": 1})
    p.exigir_ajuda("dicas")
    p.registrar_uso("dicas")
    with pytest.raises(ErroPartida, match="todas"):
        p.exigir_ajuda("dicas")
    with pytest.raises(ErroPartida, match="inválido"):
        p.ajustar_ajudas({**p.ajudas, "dicas": 7})
    # O ajuste fica salvo com a partida
    partidas.salvar(p)
    assert Partidas(arquivo).obter(p.id).ajudas["dicas"] == 1
