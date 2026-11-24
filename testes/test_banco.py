import sqlite3

import pytest

from app.servidor import banco

TABELAS = {
    "partidas", "analises_lances", "ratings", "historico_ratings", "puzzles_progresso",
    "licoes_progresso", "aberturas_progresso", "finais_progresso", "analises_partidas",
    "puzzles_tentativas", "aberturas_posicoes", "aberturas_linhas", "chat_professor", "dias_de_estudo",
    "sessoes_treino",
}
ULTIMA = len(banco.MIGRACOES)


def tabelas(conexao):
    linhas = conexao.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    return {linha[0] for linha in linhas}


def test_migracoes_criam_tabelas(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    assert banco.preparar_banco(arquivo) == ULTIMA
    conexao = banco.conectar(arquivo)
    assert TABELAS <= tabelas(conexao)
    assert banco.versao_esquema(conexao) == ULTIMA
    colunas = {linha["name"] for linha in conexao.execute("PRAGMA table_info(partidas)")}
    assert {"ajudas", "lances", "atualizada_em"} <= colunas
    colunas = {linha["name"] for linha in conexao.execute("PRAGMA table_info(analises_lances)")}
    assert {"precisao", "mate_perdido", "mate_permitido"} <= colunas
    conexao.close()


def test_migracao_2_mantem_partidas_da_versao_1(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript(f"BEGIN;{banco.MIGRACAO_1}PRAGMA user_version = 1;COMMIT;")
    conexao.execute("INSERT INTO partidas (iniciada_em, modo, pgn) VALUES ('2026-11-07T10:00:00', 'teste', '1. e4 *')")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    linha = conexao.execute("SELECT pgn, lances, ajudas FROM partidas").fetchone()
    assert tuple(linha) == ("1. e4 *", 0, None)
    conexao.close()


def test_migrar_de_novo_nao_apaga_dados(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    banco.preparar_banco(arquivo)
    conexao = banco.conectar(arquivo)
    conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-07T10:00:00', 'teste')")
    conexao.commit()
    conexao.close()

    assert banco.preparar_banco(arquivo) == ULTIMA
    conexao = banco.conectar(arquivo)
    assert conexao.execute("SELECT COUNT(*) FROM partidas").fetchone()[0] == 1
    conexao.close()


def test_restricoes_do_esquema(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    banco.preparar_banco(arquivo)
    conexao = banco.conectar(arquivo)
    with pytest.raises(sqlite3.IntegrityError):
        conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-07', 'invalido')")
    conexao.close()


def test_banco_mais_novo_que_o_app_e_recusado(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.execute(f"PRAGMA user_version = {len(banco.MIGRACOES) + 1}")
    with pytest.raises(RuntimeError):
        banco.migrar(conexao)
    conexao.close()


def test_migracao_com_erro_nao_muda_a_versao(tmp_path, monkeypatch):
    arquivo = tmp_path / "xadrez.db"
    banco.preparar_banco(arquivo)
    monkeypatch.setattr(banco, "MIGRACOES", banco.MIGRACOES + ["CREATE TABLE nova (x); SELECT * FROM nao_existe;"])
    conexao = banco.conectar(arquivo)
    with pytest.raises(sqlite3.Error):
        banco.migrar(conexao)
    assert banco.versao_esquema(conexao) == len(banco.MIGRACOES) - 1
    assert "nova" not in tabelas(conexao)
    conexao.close()


def test_migracao_3_mantem_partidas_e_analises_antigas(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript(f"BEGIN;{banco.MIGRACAO_1}{banco.MIGRACAO_2}PRAGMA user_version = 2;COMMIT;")
    conexao.execute("INSERT INTO partidas (id, iniciada_em, modo, pgn) VALUES (1, '2026-11-07', 'teste', '1. e4 *')")
    conexao.execute("INSERT INTO analises_lances (partida_id, ply, fen_antes, lance_uci, lance_san, classificacao)"
                    " VALUES (1, 1, 'fen', 'e2e4', 'e4', 'bom')")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    assert conexao.execute("SELECT pgn FROM partidas").fetchone()[0] == "1. e4 *"
    linha = conexao.execute("SELECT classificacao, mate_perdido, mate_permitido, precisao FROM analises_lances").fetchone()
    assert tuple(linha) == ("bom", 0, 0, None)
    conexao.close()


def test_migracao_4_mantem_progresso_antigo_dos_puzzles(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript(f"BEGIN;{banco.MIGRACAO_1}{banco.MIGRACAO_2}{banco.MIGRACAO_3}PRAGMA user_version = 3;COMMIT;")
    conexao.execute("INSERT INTO puzzles_progresso (puzzle_id, tentativas, acertos) VALUES ('0000D', 2, 1)")
    conexao.execute("INSERT INTO ratings (tipo, valor, rd, volatilidade, atualizado_em)"
                    " VALUES ('puzzles', 900, 120, 0.06, '2026-11-08')")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    assert tuple(conexao.execute("SELECT tentativas, acertos FROM puzzles_progresso").fetchone()) == (2, 1)
    assert conexao.execute("SELECT valor FROM ratings").fetchone()[0] == 900
    assert conexao.execute("SELECT COUNT(*) FROM puzzles_tentativas").fetchone()[0] == 0
    conexao.close()


def test_migracao_5_mantem_o_progresso_antigo(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript(f"BEGIN;{banco.MIGRACAO_1}{banco.MIGRACAO_2}{banco.MIGRACAO_3}{banco.MIGRACAO_4}"
                          "PRAGMA user_version = 4;COMMIT;")
    conexao.execute("INSERT INTO licoes_progresso (id, status, estrelas) VALUES ('m1-x', 'concluida', 3)")
    conexao.execute("INSERT INTO aberturas_progresso (id, status, acertos) VALUES ('italiana', 'iniciada', 7)")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    assert tuple(conexao.execute("SELECT status, estrelas FROM licoes_progresso").fetchone()) == ("concluida", 3)
    assert conexao.execute("SELECT acertos FROM aberturas_progresso").fetchone()[0] == 7
    colunas = {linha["name"] for linha in conexao.execute("PRAGMA table_info(aberturas_posicoes)")}
    assert {"abertura", "posicao", "proxima_revisao", "intervalo_dias"} <= colunas
    assert conexao.execute("SELECT COUNT(*) FROM aberturas_linhas").fetchone()[0] == 0
    conexao.close()


def test_migracao_6_mantem_a_analise_e_as_explicacoes(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript(f"BEGIN;{banco.MIGRACAO_1}{banco.MIGRACAO_2}{banco.MIGRACAO_3}{banco.MIGRACAO_4}"
                          f"{banco.MIGRACAO_5}PRAGMA user_version = 5;COMMIT;")
    conexao.execute("INSERT INTO partidas (id, iniciada_em, modo) VALUES (1, '2026-11-20', 'treino')")
    conexao.execute("INSERT INTO analises_partidas (partida_id, analisada_em, precisao_brancas) VALUES (1, 'x', 81.5)")
    conexao.execute("INSERT INTO analises_lances (partida_id, ply, fen_antes, lance_uci, lance_san, explicacao_ia)"
                    " VALUES (1, 1, 'fen', 'e2e4', 'e4', '{\"texto\": \"oi\"}')")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    assert conexao.execute("SELECT precisao_brancas, resumo_ia FROM analises_partidas").fetchone()[:] == (81.5, None)
    assert conexao.execute("SELECT explicacao_ia FROM analises_lances").fetchone()[0] == '{"texto": "oi"}'
    conexao.close()


def test_migracao_7_cria_o_chat_sem_mexer_no_resto(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript("BEGIN;" + "".join(banco.MIGRACOES[:6]) + "PRAGMA user_version = 6;COMMIT;")
    conexao.execute("INSERT INTO partidas (id, iniciada_em, modo) VALUES (1, '2026-11-20', 'treino')")
    conexao.execute("INSERT INTO analises_partidas (partida_id, analisada_em, resumo_ia) VALUES (1, 'x', 'r')")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    assert conexao.execute("SELECT resumo_ia FROM analises_partidas").fetchone()[0] == "r"
    colunas = {linha["name"] for linha in conexao.execute("PRAGMA table_info(chat_professor)")}
    assert {"partida_id", "ply", "tentativa", "fen", "pergunta", "resposta", "nome", "avisos", "citados"} <= colunas
    conexao.execute("INSERT INTO chat_professor (partida_id, ply, fen, pergunta, resposta, criada_em)"
                    " VALUES (1, 0, 'fen', 'p?', 'r.', 'agora')")
    # apagar as linhas da análise ("Analisar de novo") não apaga o chat; apagar a partida, sim
    conexao.execute("DELETE FROM analises_lances WHERE partida_id = 1")
    assert conexao.execute("SELECT COUNT(*) FROM chat_professor").fetchone()[0] == 1
    conexao.execute("DELETE FROM partidas WHERE id = 1")
    assert conexao.execute("SELECT COUNT(*) FROM chat_professor").fetchone()[0] == 0
    conexao.close()


def test_migracao_8_partidas_importadas_sem_mexer_no_resto(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript("BEGIN;" + "".join(banco.MIGRACOES[:7]) + "PRAGMA user_version = 7;COMMIT;")
    conexao.execute("INSERT INTO partidas (id, iniciada_em, modo, nivel, cor_jogador, pgn, lances)"
                    " VALUES (1, '2026-11-20', 'treino', 3, 'brancas', '1. e4 *', 1)")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    linha = conexao.execute("SELECT * FROM partidas WHERE id = 1").fetchone()
    assert (linha["nivel"], linha["pgn"], linha["adversario"], linha["link"]) == (3, "1. e4 *", None, None)
    colunas = {l["name"] for l in conexao.execute("PRAGMA table_info(partidas)")}
    assert {"adversario", "adversario_rating", "jogador_rating", "conta", "link", "ritmo"} <= colunas
    # O índice único (origem, id_externo) da migração 1 continua impedindo a partida repetida
    conexao.execute("INSERT INTO partidas (iniciada_em, modo, origem, id_externo) VALUES ('x', 'importada', 'lichess', 'abc')")
    assert conexao.execute("INSERT OR IGNORE INTO partidas (iniciada_em, modo, origem, id_externo)"
                           " VALUES ('y', 'importada', 'lichess', 'abc')").rowcount == 0
    conexao.close()


def test_migracao_9_dias_de_estudo_com_as_datas_que_ja_existiam(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript("BEGIN;" + "".join(banco.MIGRACOES[:8]) + "PRAGMA user_version = 8;COMMIT;")
    conexao.execute("INSERT INTO licoes_progresso (id, status, estrelas, iniciada_em, concluida_em, tentativas)"
                    " VALUES ('m1-xeque', 'concluida', 2, '2026-11-10T06:31:21', '2026-11-11T07:00:00', 1)")
    conexao.execute("INSERT INTO aberturas_posicoes (abertura, posicao, ultimo_em) VALUES ('italiana', 'x', '2026-11-12T10:00:00')")
    conexao.execute("INSERT INTO finais_progresso (id, status, ultimo_em) VALUES ('dama-e-rei', 'vencido', '2026-11-12 18:00:05')")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    dias = {(l["data"], l["tipo"]) for l in conexao.execute("SELECT data, tipo FROM dias_de_estudo")}
    assert dias == {("2026-11-10", "licao"), ("2026-11-11", "licao"), ("2026-11-12", "abertura"), ("2026-11-12", "final")}
    # Os dados de antes ficam como estavam
    assert conexao.execute("SELECT estrelas FROM licoes_progresso").fetchone()[0] == 2
    banco.marcar_dia(conexao, "licao", "2026-11-10T09:00:00")
    assert conexao.execute("SELECT vezes FROM dias_de_estudo WHERE data = '2026-11-10'").fetchone()[0] == 2
    indices = {l["name"] for l in conexao.execute("PRAGMA index_list(analises_lances)")}
    assert "idx_analises_lances_classe" in indices
    conexao.close()


def test_migracao_10_sessoes_dos_treinos_so_acrescenta(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript("BEGIN;" + "".join(banco.MIGRACOES[:9]) + "PRAGMA user_version = 9;COMMIT;")
    conexao.execute("INSERT INTO licoes_progresso (id, status, estrelas, tentativas) VALUES ('m1-xeque', 'concluida', 3, 2)")
    conexao.execute("INSERT INTO finais_progresso (id, status, tentativas) VALUES ('dama-e-rei', 'tentado', 4)")
    conexao.commit()
    assert banco.migrar(conexao) == ULTIMA
    colunas = [l["name"] for l in conexao.execute("PRAGMA table_info(sessoes_treino)")]
    assert colunas == ["tipo", "chave", "versao", "estado", "atualizada_em"]
    assert conexao.execute("SELECT estrelas, tentativas FROM licoes_progresso").fetchone()[:] == (3, 2)
    assert conexao.execute("SELECT tentativas FROM finais_progresso").fetchone()[0] == 4
    conexao.execute("INSERT INTO sessoes_treino VALUES ('licao', 'm1-xeque', 'v', '{}', '2026-11-22T10:00:00')")
    with pytest.raises(sqlite3.IntegrityError):   # um tipo desconhecido não entra
        conexao.execute("INSERT INTO sessoes_treino VALUES ('puzzle', 'x', 'v', '{}', '2026-11-22T10:00:00')")
    conexao.close()


def test_migracao_11_refaz_partidas_sem_perder_nada(tmp_path):
    """A 11 refaz a tabela `partidas` (origem 'pgn' e `de_outros`): os mesmos ids, as análises, o chat e os
    índices continuam; o próximo id não reaproveita o de uma partida apagada; e nasce a tabela `posicoes`."""
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript("BEGIN;" + "".join(banco.MIGRACOES[:10]) + "PRAGMA user_version = 10;COMMIT;")
    for i in range(1, 5):
        conexao.execute("INSERT INTO partidas (iniciada_em, modo, nivel, cor_jogador, resultado, pgn, lances, origem,"
                        " id_externo, adversario) VALUES (?, ?, 1, 'brancas', '1-0', '1. e4 e5 1-0', 2, ?, ?, ?)",
                        (f"2026-11-0{i}T10:00:00", "importada" if i == 3 else "treino",
                         "lichess" if i == 3 else "app", "abc" if i == 3 else None, "Fulano" if i == 3 else None))
    conexao.execute("INSERT INTO analises_partidas (partida_id, analisada_em, precisao_brancas) VALUES (2, 'x', 91.5)")
    conexao.execute("INSERT INTO analises_lances (partida_id, ply, fen_antes, lance_uci, lance_san) "
                    "VALUES (2, 0, 'fen', 'e2e4', 'e4')")
    conexao.execute("INSERT INTO chat_professor (partida_id, ply, tentativa, fen, pergunta, resposta, criada_em) "
                    "VALUES (2, 1, 0, 'fen', 'por quê?', 'porque sim', 'x')")
    conexao.execute("DELETE FROM partidas WHERE id = 4")  # a última apagada: o id 4 não pode voltar
    conexao.commit()

    assert banco.migrar(conexao) == len(banco.MIGRACOES)
    assert conexao.execute("PRAGMA foreign_keys").fetchone()[0] == 1
    linhas = conexao.execute("SELECT id, modo, origem, id_externo, adversario, de_outros FROM partidas ORDER BY id")
    assert [tuple(l) for l in linhas] == [(1, "treino", "app", None, None, 0), (2, "treino", "app", None, None, 0),
                                          (3, "importada", "lichess", "abc", "Fulano", 0)]
    assert conexao.execute("SELECT precisao_brancas FROM analises_partidas WHERE partida_id = 2").fetchone()[0] == 91.5
    assert conexao.execute("SELECT COUNT(*) FROM analises_lances").fetchone()[0] == 1
    assert conexao.execute("SELECT resposta FROM chat_professor").fetchone()[0] == "porque sim"
    indices = {l[0] for l in conexao.execute("SELECT name FROM sqlite_master WHERE tbl_name = 'partidas' AND type = 'index'")}
    assert {"idx_partidas_iniciada_em", "idx_partidas_externa", "idx_partidas_resultado", "idx_partidas_origem"} <= indices
    assert conexao.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert not conexao.execute("PRAGMA foreign_key_check").fetchall()
    # O id novo continua depois do 4 (apagado), como antes da migração
    cursor = conexao.execute("INSERT INTO partidas (iniciada_em, modo, origem, id_externo) "
                             "VALUES ('2026-11-23T10:00:00', 'importada', 'pgn', 'x1')")
    assert cursor.lastrowid == 5
    with pytest.raises(sqlite3.IntegrityError):   # o índice único (origem, id_externo) continua valendo
        conexao.execute("INSERT INTO partidas (iniciada_em, modo, origem, id_externo) VALUES ('x', 'importada', 'pgn', 'x1')")
    with pytest.raises(sqlite3.IntegrityError):   # uma origem desconhecida continua recusada
        conexao.execute("INSERT INTO partidas (iniciada_em, modo, origem) VALUES ('x', 'importada', 'outro')")
    # As chaves estrangeiras continuam ligadas à tabela nova: apagar a partida leva a análise e o chat
    conexao.execute("DELETE FROM partidas WHERE id = 2")
    assert conexao.execute("SELECT COUNT(*) FROM analises_lances").fetchone()[0] == 0
    assert conexao.execute("SELECT COUNT(*) FROM chat_professor").fetchone()[0] == 0
    colunas = [l["name"] for l in conexao.execute("PRAGMA table_info(posicoes)")]
    assert colunas == ["id", "titulo", "anotacao", "pasta", "fen", "orientacao", "desenhos", "criada_em", "atualizada_em"]
    conexao.close()


def test_migracao_11_num_banco_vazio(tmp_path):
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript("BEGIN;" + "".join(banco.MIGRACOES[:10]) + "PRAGMA user_version = 10;COMMIT;")
    assert banco.migrar(conexao) == len(banco.MIGRACOES)
    cursor = conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('x', 'treino')")
    assert cursor.lastrowid == 1
    conexao.close()


def test_migracao_12_so_acrescenta_a_tabela_das_fichas(tmp_path):
    """Um banco na versão 11 com partidas e posições: a 12 cria `fichas` e não mexe em mais nada."""
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript("BEGIN;" + "".join(banco.MIGRACOES[:11]) + "PRAGMA user_version = 11;COMMIT;")
    conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-23T10:00:00', 'treino')")
    conexao.execute("INSERT INTO posicoes (titulo, fen, criada_em, atualizada_em) VALUES ('P', '8/8/8/8/8/8/8/8 w - - 0 1',"
                    " 'x', 'x')")
    conexao.commit()
    tabelas_antes = {l[0] for l in conexao.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert banco.migrar(conexao) == len(banco.MIGRACOES)
    tabelas = {l[0] for l in conexao.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert {"fichas"} <= tabelas - tabelas_antes
    assert conexao.execute("SELECT COUNT(*) FROM partidas").fetchone()[0] == 1
    assert conexao.execute("SELECT COUNT(*) FROM posicoes").fetchone()[0] == 1
    conexao.execute("INSERT INTO fichas (codigo, titulo, origem, parametros, itens, criada_em)"
                    " VALUES ('K7Q2MX', 'T', 'puzzles', '{}', '[]', 'x')")
    with pytest.raises(sqlite3.IntegrityError):  # o código é único
        conexao.execute("INSERT INTO fichas (codigo, titulo, origem, parametros, itens, criada_em)"
                        " VALUES ('K7Q2MX', 'T', 'puzzles', '{}', '[]', 'x')")
    with pytest.raises(sqlite3.IntegrityError):  # só as duas origens
        conexao.execute("INSERT INTO fichas (codigo, titulo, origem, parametros, itens, criada_em)"
                        " VALUES ('AAAAAA', 'T', 'outra', '{}', '[]', 'x')")
    conexao.close()


def test_migracao_13_so_acrescenta_as_tabelas_das_licoes_do_professor(tmp_path):
    """Um banco na versão 12 com dados em várias tabelas: a 13 cria `listas_professor` e `licoes_importadas` e não
    mexe em mais nada (as contagens de todas as tabelas continuam iguais)."""
    arquivo = tmp_path / "xadrez.db"
    conexao = banco.conectar(arquivo)
    conexao.executescript("BEGIN;" + "".join(banco.MIGRACOES[:12]) + "PRAGMA user_version = 12;COMMIT;")
    conexao.execute("INSERT INTO partidas (iniciada_em, modo) VALUES ('2026-11-23T10:00:00', 'treino')")
    conexao.execute("INSERT INTO posicoes (titulo, fen, criada_em, atualizada_em) VALUES ('P', '8/8/8/8/8/8/8/8 w - - 0 1',"
                    " 'x', 'x')")
    conexao.execute("INSERT INTO licoes_progresso (id, status, estrelas, tentativas) VALUES ('m1-valor', 'concluida', 3, 1)")
    conexao.execute("INSERT INTO sessoes_treino (tipo, chave, versao, estado, atualizada_em) VALUES ('licao', 'x', 'v',"
                    " '{}', 'x')")
    conexao.execute("INSERT INTO fichas (codigo, titulo, origem, parametros, itens, criada_em)"
                    " VALUES ('K7Q2MX', 'T', 'puzzles', '{}', '[]', 'x')")
    conexao.commit()
    tabelas_antes = {l[0] for l in conexao.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    contagens = {t: conexao.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tabelas_antes}
    assert banco.migrar(conexao) == 13 == len(banco.MIGRACOES)
    tabelas = {l[0] for l in conexao.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
    assert tabelas - tabelas_antes == {"listas_professor", "licoes_importadas"}
    assert {t: conexao.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tabelas_antes} == contagens
    conexao.execute("INSERT INTO listas_professor (uid, titulo, criada_em, atualizada_em) VALUES ('a', 'T', 'x', 'x')")
    with pytest.raises(sqlite3.IntegrityError):  # o uid da lista é único
        conexao.execute("INSERT INTO listas_professor (uid, titulo, criada_em, atualizada_em) VALUES ('a', 'U', 'x', 'x')")
    with pytest.raises(sqlite3.IntegrityError):  # só os dois estados
        conexao.execute("INSERT INTO licoes_importadas (uid, titulo, conteudo, impressao, importada_em, atualizada_em,"
                        " status) VALUES ('b', 'T', '{}', 'i', 'x', 'x', 'outro')")
    with pytest.raises(sqlite3.IntegrityError):  # até 3 estrelas
        conexao.execute("INSERT INTO licoes_importadas (uid, titulo, conteudo, impressao, importada_em, atualizada_em,"
                        " estrelas) VALUES ('c', 'T', '{}', 'i', 'x', 'x', 4)")
    conexao.close()
