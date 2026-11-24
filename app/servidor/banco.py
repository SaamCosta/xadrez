"""Banco SQLite (dados/xadrez.db) com migrações versionadas por PRAGMA user_version.

Regra: cada mudança de esquema é uma nova migração no fim da lista MIGRACOES.
Uma migração nunca apaga dados do usuário e nunca é editada depois de publicada.
"""

import logging
import sqlite3
from pathlib import Path

log = logging.getLogger(__name__)

MIGRACAO_1 = """
CREATE TABLE partidas (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    iniciada_em     TEXT NOT NULL,
    terminada_em    TEXT,
    modo            TEXT NOT NULL CHECK (modo IN ('treino', 'livre', 'importada', 'teste')),
    nivel           INTEGER,
    cor_jogador     TEXT CHECK (cor_jogador IN ('brancas', 'pretas')),
    tempo_base_s    INTEGER,
    incremento_s    INTEGER,
    resultado       TEXT NOT NULL DEFAULT '*' CHECK (resultado IN ('1-0', '0-1', '1/2-1/2', '*')),
    motivo_fim      TEXT,
    fen_inicial     TEXT,
    pgn             TEXT NOT NULL DEFAULT '',
    relogios        TEXT,
    origem          TEXT NOT NULL DEFAULT 'app' CHECK (origem IN ('app', 'lichess', 'chesscom')),
    id_externo      TEXT,
    analisada       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX idx_partidas_iniciada_em ON partidas (iniciada_em);
CREATE UNIQUE INDEX idx_partidas_externa ON partidas (origem, id_externo) WHERE id_externo IS NOT NULL;

CREATE TABLE analises_lances (
    partida_id          INTEGER NOT NULL REFERENCES partidas (id) ON DELETE CASCADE,
    ply                 INTEGER NOT NULL,
    fen_antes           TEXT NOT NULL,
    lance_uci           TEXT NOT NULL,
    lance_san           TEXT NOT NULL,
    aval_antes_cp       INTEGER,
    aval_antes_mate     INTEGER,
    aval_depois_cp      INTEGER,
    aval_depois_mate    INTEGER,
    melhor_uci          TEXT,
    pv_san              TEXT,
    perda_win_pct       REAL,
    classificacao       TEXT,
    motivos             TEXT,
    explicacao          TEXT,
    explicacao_ia       TEXT,
    PRIMARY KEY (partida_id, ply)
);

CREATE TABLE ratings (
    tipo            TEXT PRIMARY KEY CHECK (tipo IN ('partidas', 'puzzles')),
    valor           REAL NOT NULL,
    rd              REAL NOT NULL,
    volatilidade    REAL NOT NULL,
    atualizado_em   TEXT NOT NULL
);

CREATE TABLE historico_ratings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo            TEXT NOT NULL CHECK (tipo IN ('partidas', 'puzzles')),
    valor           REAL NOT NULL,
    rd              REAL NOT NULL,
    registrado_em   TEXT NOT NULL
);
CREATE INDEX idx_historico_ratings_tipo ON historico_ratings (tipo, registrado_em);

CREATE TABLE puzzles_progresso (
    puzzle_id       TEXT PRIMARY KEY,
    tentativas      INTEGER NOT NULL DEFAULT 0,
    acertos         INTEGER NOT NULL DEFAULT 0,
    ultimo_em       TEXT,
    proxima_revisao TEXT,
    intervalo_dias  INTEGER
);

CREATE TABLE licoes_progresso (
    id              TEXT PRIMARY KEY,
    status          TEXT NOT NULL DEFAULT 'bloqueada',
    estrelas        INTEGER NOT NULL DEFAULT 0,
    iniciada_em     TEXT,
    concluida_em    TEXT,
    tentativas      INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE aberturas_progresso (
    id              TEXT PRIMARY KEY,
    status          TEXT NOT NULL DEFAULT 'nova',
    estrelas        INTEGER NOT NULL DEFAULT 0,
    ultimo_em       TEXT,
    proxima_revisao TEXT,
    acertos         INTEGER NOT NULL DEFAULT 0,
    erros           INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE finais_progresso (
    id                  TEXT PRIMARY KEY,
    status              TEXT NOT NULL DEFAULT 'novo',
    estrelas            INTEGER NOT NULL DEFAULT 0,
    ultimo_em           TEXT,
    sucessos_seguidos   INTEGER NOT NULL DEFAULT 0,
    tentativas          INTEGER NOT NULL DEFAULT 0
);
"""

# Subfase 1.3: partidas salvas lance a lance (ajudas usadas, número de meios-lances e última gravação)
MIGRACAO_2 = """
ALTER TABLE partidas ADD COLUMN ajudas TEXT;
ALTER TABLE partidas ADD COLUMN lances INTEGER NOT NULL DEFAULT 0;
ALTER TABLE partidas ADD COLUMN atualizada_em TEXT;
CREATE INDEX idx_partidas_resultado ON partidas (resultado);
"""

# Subfase 2.1: análise das partidas. Resumo por partida (precisão de cada lado e como foi analisada)
# e, em cada lance, a precisão do lance e as marcas de mate perdido e mate permitido.
# As avaliações de analises_lances são do ponto de vista das brancas; mate 0 = a posição é xeque-mate
# (só aparece em aval_depois: quem acabou de jogar deu o mate).
MIGRACAO_3 = """
CREATE TABLE analises_partidas (
    partida_id          INTEGER PRIMARY KEY REFERENCES partidas (id) ON DELETE CASCADE,
    analisada_em        TEXT NOT NULL,
    profundidade        INTEGER,
    tempo_por_lance_s   REAL,
    precisao_brancas    REAL,
    precisao_pretas     REAL,
    contagens           TEXT
);
ALTER TABLE analises_lances ADD COLUMN precisao REAL;
ALTER TABLE analises_lances ADD COLUMN mate_perdido INTEGER NOT NULL DEFAULT 0;
ALTER TABLE analises_lances ADD COLUMN mate_permitido INTEGER NOT NULL DEFAULT 0;
"""

# Subfase 3.2: cada tentativa de puzzle (para a sequência de dias, o "hoje", a taxa de acerto por tema
# e o histórico). Os temas e o rating do puzzle são copiados porque o puzzles.db é refeito a cada download.
# `primeira` = primeira vez que o jogador viu o puzzle (só essas mudam o rating e entram na taxa por tema);
# `acertou` = resolveu sem nenhum erro, dica ou solução vista; `data` = dia local (AAAA-MM-DD).
MIGRACAO_4 = """
CREATE TABLE puzzles_tentativas (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    puzzle_id       TEXT NOT NULL,
    feita_em        TEXT NOT NULL,
    data            TEXT NOT NULL,
    modo            TEXT NOT NULL CHECK (modo IN ('nivel', 'tema', 'revisao')),
    tema            TEXT,
    primeira        INTEGER NOT NULL,
    acertou         INTEGER NOT NULL,
    erros           INTEGER NOT NULL DEFAULT 0,
    dica            INTEGER NOT NULL DEFAULT 0,
    viu_solucao     INTEGER NOT NULL DEFAULT 0,
    concluiu        INTEGER NOT NULL DEFAULT 0,
    rating_puzzle   INTEGER NOT NULL,
    temas           TEXT NOT NULL,
    rating_antes    REAL,
    rating_depois   REAL
);
CREATE INDEX idx_puzzles_tentativas_data ON puzzles_tentativas (data);
CREATE INDEX idx_puzzles_tentativas_puzzle ON puzzles_tentativas (puzzle_id);
CREATE INDEX idx_puzzles_progresso_revisao ON puzzles_progresso (proxima_revisao);
"""

# Subfase 4.3: treino de aberturas. `aberturas_progresso` (da migração 1) guarda o resumo de cada abertura;
# aqui entram a repetição espaçada por posição (`posicao` = a posição em que o jogador tem a vez, sem os
# contadores de lances; `intervalo_dias` 1, 3, 7 ou 14; `proxima_revisao` vazia com intervalo 14 = dominada)
# e o que o jogador já fez em cada linha (`linha` = os lances da linha em SAN).
MIGRACAO_5 = """
CREATE TABLE aberturas_posicoes (
    abertura        TEXT NOT NULL,
    posicao         TEXT NOT NULL,
    acertos         INTEGER NOT NULL DEFAULT 0,
    erros           INTEGER NOT NULL DEFAULT 0,
    ultimo_em       TEXT,
    proxima_revisao TEXT,
    intervalo_dias  INTEGER,
    PRIMARY KEY (abertura, posicao)
);
CREATE INDEX idx_aberturas_posicoes_revisao ON aberturas_posicoes (proxima_revisao);
CREATE TABLE aberturas_linhas (
    abertura        TEXT NOT NULL,
    linha           TEXT NOT NULL,
    vista_em        TEXT,
    praticada_em    TEXT,
    praticas        INTEGER NOT NULL DEFAULT 0,
    sem_erro        INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (abertura, linha)
);
"""

# Subfase 5.1: o "Resumo da partida" feito pela IA (JSON com a chave dos dados usados), guardado com a
# análise para não gastar a cota pedindo de novo. As explicações por lance usam analises_lances.explicacao_ia.
MIGRACAO_6 = """
ALTER TABLE analises_partidas ADD COLUMN resumo_ia TEXT;
"""

# Subfase 5.2: o chat com o professor na revisão. Cada linha é uma pergunta e a resposta da IA, ligada à
# partida e à posição (`ply` = a posição depois de quantos lances; 0 = a inicial; `tentativa` = 1 quando a
# pergunta foi feita no "Tentar de novo", na posição de antes do lance ply + 1, em que a resposta fica
# escondida). Não depende de analises_lances: "Analisar de novo" não apaga o chat.
# `avisos` e `citados` (os lances da pergunta que o computador conferiu) são JSON.
MIGRACAO_7 = """
CREATE TABLE chat_professor (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    partida_id      INTEGER NOT NULL REFERENCES partidas (id) ON DELETE CASCADE,
    ply             INTEGER NOT NULL,
    tentativa       INTEGER NOT NULL DEFAULT 0,
    fen             TEXT NOT NULL,
    pergunta        TEXT NOT NULL,
    resposta        TEXT NOT NULL,
    provedor        TEXT,
    nome            TEXT,
    modelo          TEXT,
    avisos          TEXT,
    citados         TEXT,
    criada_em       TEXT NOT NULL
);
CREATE INDEX idx_chat_professor_partida ON chat_professor (partida_id, ply, tentativa);
"""

# Subfase 5.3: partidas importadas do Lichess e do Chess.com (modo 'importada', origem 'lichess'/'chesscom',
# id_externo = o id da partida no site). O adversário é uma pessoa: nome e rating dele, o rating do jogador
# naquela partida, a conta do jogador no site (`conta`), o link da partida e o ritmo do site
# (bullet, blitz, rapid, classical, daily, correspondence). As partidas do app deixam tudo vazio.
MIGRACAO_8 = """
ALTER TABLE partidas ADD COLUMN adversario TEXT;
ALTER TABLE partidas ADD COLUMN adversario_rating INTEGER;
ALTER TABLE partidas ADD COLUMN jogador_rating INTEGER;
ALTER TABLE partidas ADD COLUMN conta TEXT;
ALTER TABLE partidas ADD COLUMN link TEXT;
ALTER TABLE partidas ADD COLUMN ritmo TEXT;
CREATE INDEX idx_partidas_origem ON partidas (origem, iniciada_em);
"""

# Subfase 5.4: os dias em que o jogador estudou lições, aberturas e finais (para a sequência de dias do painel
# de progresso). As tabelas de progresso dessas três guardam só a última data, e refazer uma lição apagaria o
# dia anterior; as partidas e os puzzles já têm o histórico inteiro (partidas.iniciada_em e
# puzzles_tentativas.data). `vezes` = quantas coisas o jogador fez naquele dia. As datas que já estão gravadas
# entram como ponto de partida. O índice por classificação serve aos "erros mais comuns" (só erros e capivaradas).
MIGRACAO_9 = """
CREATE TABLE dias_de_estudo (
    data    TEXT NOT NULL,
    tipo    TEXT NOT NULL CHECK (tipo IN ('licao', 'abertura', 'final')),
    vezes   INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (data, tipo)
);
INSERT OR IGNORE INTO dias_de_estudo (data, tipo)
    SELECT substr(iniciada_em, 1, 10), 'licao' FROM licoes_progresso WHERE iniciada_em IS NOT NULL
    UNION SELECT substr(concluida_em, 1, 10), 'licao' FROM licoes_progresso WHERE concluida_em IS NOT NULL
    UNION SELECT substr(ultimo_em, 1, 10), 'abertura' FROM aberturas_posicoes WHERE ultimo_em IS NOT NULL
    UNION SELECT substr(vista_em, 1, 10), 'abertura' FROM aberturas_linhas WHERE vista_em IS NOT NULL
    UNION SELECT substr(praticada_em, 1, 10), 'abertura' FROM aberturas_linhas WHERE praticada_em IS NOT NULL
    UNION SELECT substr(ultimo_em, 1, 10), 'abertura' FROM aberturas_progresso WHERE ultimo_em IS NOT NULL
    UNION SELECT substr(ultimo_em, 1, 10), 'final' FROM finais_progresso WHERE ultimo_em IS NOT NULL;
CREATE INDEX idx_analises_lances_classe ON analises_lances (classificacao, partida_id);
"""

# Subfase 7.1: as sessões dos treinos em andamento (lição, final, linha de abertura), para fechar o app no meio
# e continuar do mesmo ponto. `chave` = o id da lição/do final, ou "praticar:<abertura>" / "revisao:<abertura ou *>";
# `versao` = a impressão digital do conteúdo usado (se o conteúdo mudar numa versão nova, a sessão é descartada);
# `estado` = JSON (ver sessoes_salvas.py). Uma sessão terminada sai da tabela.
MIGRACAO_10 = """
CREATE TABLE sessoes_treino (
    tipo            TEXT NOT NULL CHECK (tipo IN ('licao', 'final', 'abertura')),
    chave           TEXT NOT NULL,
    versao          TEXT NOT NULL,
    estado          TEXT NOT NULL,
    atualizada_em   TEXT NOT NULL,
    PRIMARY KEY (tipo, chave)
);
"""

# Subfase 8.1: partidas abertas de um arquivo PGN (origem 'pgn') e as posições salvas pelo professor.
# O SQLite não muda o CHECK de uma coluna: a tabela `partidas` é refeita (os 12 passos da documentação do SQLite),
# copiando todas as linhas com os mesmos ids, e as chaves estrangeiras ficam desligadas durante a troca (`migrar`;
# com elas ligadas, o DROP apagaria as análises e o chat em cascata). Nada é apagado: a cópia é conferida
# (`_conferencia`: o mesmo número de linhas e nenhuma chave estrangeira solta) antes do COMMIT. Coluna nova:
# `de_outros` = 1 numa partida entre outras pessoas (importada para estudar): fica fora do progresso do jogador.
# `posicoes`: título, anotação, pasta (texto livre, "" = sem pasta), FEN, o lado de baixo do tabuleiro e as setas
# e círculos desenhados (JSON da lista de formas do chessground: {orig, dest?, brush}).
MIGRACAO_11 = """
CREATE TEMP TABLE _conferencia (linhas INTEGER, seq INTEGER);
INSERT INTO _conferencia SELECT (SELECT COUNT(*) FROM partidas),
    (SELECT seq FROM sqlite_sequence WHERE name = 'partidas');
CREATE TABLE partidas_nova (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    iniciada_em         TEXT NOT NULL,
    terminada_em        TEXT,
    modo                TEXT NOT NULL CHECK (modo IN ('treino', 'livre', 'importada', 'teste')),
    nivel               INTEGER,
    cor_jogador         TEXT CHECK (cor_jogador IN ('brancas', 'pretas')),
    tempo_base_s        INTEGER,
    incremento_s        INTEGER,
    resultado           TEXT NOT NULL DEFAULT '*' CHECK (resultado IN ('1-0', '0-1', '1/2-1/2', '*')),
    motivo_fim          TEXT,
    fen_inicial         TEXT,
    pgn                 TEXT NOT NULL DEFAULT '',
    relogios            TEXT,
    origem              TEXT NOT NULL DEFAULT 'app' CHECK (origem IN ('app', 'lichess', 'chesscom', 'pgn')),
    id_externo          TEXT,
    analisada           INTEGER NOT NULL DEFAULT 0,
    ajudas              TEXT,
    lances              INTEGER NOT NULL DEFAULT 0,
    atualizada_em       TEXT,
    adversario          TEXT,
    adversario_rating   INTEGER,
    jogador_rating      INTEGER,
    conta               TEXT,
    link                TEXT,
    ritmo               TEXT,
    de_outros           INTEGER NOT NULL DEFAULT 0
);
INSERT INTO partidas_nova (id, iniciada_em, terminada_em, modo, nivel, cor_jogador, tempo_base_s, incremento_s,
    resultado, motivo_fim, fen_inicial, pgn, relogios, origem, id_externo, analisada, ajudas, lances, atualizada_em,
    adversario, adversario_rating, jogador_rating, conta, link, ritmo)
    SELECT id, iniciada_em, terminada_em, modo, nivel, cor_jogador, tempo_base_s, incremento_s,
    resultado, motivo_fim, fen_inicial, pgn, relogios, origem, id_externo, analisada, ajudas, lances, atualizada_em,
    adversario, adversario_rating, jogador_rating, conta, link, ritmo FROM partidas;
DROP TABLE partidas;
ALTER TABLE partidas_nova RENAME TO partidas;
UPDATE sqlite_sequence SET seq = MAX(seq, (SELECT IFNULL(seq, 0) FROM _conferencia)) WHERE name = 'partidas';
INSERT INTO sqlite_sequence (name, seq) SELECT 'partidas', seq FROM _conferencia
    WHERE seq IS NOT NULL AND NOT EXISTS (SELECT 1 FROM sqlite_sequence WHERE name = 'partidas');
CREATE INDEX idx_partidas_iniciada_em ON partidas (iniciada_em);
CREATE UNIQUE INDEX idx_partidas_externa ON partidas (origem, id_externo) WHERE id_externo IS NOT NULL;
CREATE INDEX idx_partidas_resultado ON partidas (resultado);
CREATE INDEX idx_partidas_origem ON partidas (origem, iniciada_em);
CREATE TEMP TABLE _confere (ok INTEGER CHECK (ok = 1));
INSERT INTO _confere SELECT (SELECT COUNT(*) FROM partidas) = (SELECT linhas FROM _conferencia)
    AND NOT EXISTS (SELECT 1 FROM pragma_foreign_key_check);
DROP TABLE _confere;
DROP TABLE _conferencia;

CREATE TABLE posicoes (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo          TEXT NOT NULL,
    anotacao        TEXT NOT NULL DEFAULT '',
    pasta           TEXT NOT NULL DEFAULT '',
    fen             TEXT NOT NULL,
    orientacao      TEXT NOT NULL DEFAULT 'brancas' CHECK (orientacao IN ('brancas', 'pretas')),
    desenhos        TEXT,
    criada_em       TEXT NOT NULL,
    atualizada_em   TEXT NOT NULL
);
CREATE INDEX idx_posicoes_pasta ON posicoes (pasta, titulo);
"""

# Subfase 8.2: as fichas de exercícios geradas (os exercícios e o gabarito como saíram), para abrir de novo pelo
# código mesmo que o puzzles.db seja trocado ou uma posição mude. Só acrescenta.
MIGRACAO_12 = """
CREATE TABLE fichas (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    codigo          TEXT NOT NULL UNIQUE,
    titulo          TEXT NOT NULL,
    turma           TEXT NOT NULL DEFAULT '',
    origem          TEXT NOT NULL CHECK (origem IN ('puzzles', 'posicoes')),
    parametros      TEXT NOT NULL,
    itens           TEXT NOT NULL,
    criada_em       TEXT NOT NULL,
    impressa_em     TEXT
);
CREATE INDEX idx_fichas_criada_em ON fichas (criada_em);
"""

# Subfase 8.4: as listas de exercícios que o professor monta (para editar e salvar como arquivo .xadrez-licao) e as
# lições que o aluno importou de um arquivo (o conteúdo já conferido e limpo, com o progresso dela). Só acrescenta.
MIGRACAO_13 = """
CREATE TABLE listas_professor (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    uid             TEXT NOT NULL UNIQUE,
    titulo          TEXT NOT NULL,
    resumo          TEXT NOT NULL DEFAULT '',
    autor           TEXT NOT NULL DEFAULT '',
    exercicios      TEXT NOT NULL DEFAULT '[]',
    criada_em       TEXT NOT NULL,
    atualizada_em   TEXT NOT NULL,
    salva_em        TEXT
);
CREATE TABLE licoes_importadas (
    uid             TEXT PRIMARY KEY,
    titulo          TEXT NOT NULL,
    autor           TEXT NOT NULL DEFAULT '',
    conteudo        TEXT NOT NULL,
    impressao       TEXT NOT NULL,
    importada_em    TEXT NOT NULL,
    atualizada_em   TEXT NOT NULL,
    status          TEXT CHECK (status IN ('iniciada', 'concluida')),
    estrelas        INTEGER NOT NULL DEFAULT 0 CHECK (estrelas BETWEEN 0 AND 3),
    tentativas      INTEGER NOT NULL DEFAULT 0,
    iniciada_em     TEXT,
    concluida_em    TEXT
);
"""

# A posição na lista é o número da migração (a primeira é a 1)
MIGRACOES: list[str] = [MIGRACAO_1, MIGRACAO_2, MIGRACAO_3, MIGRACAO_4, MIGRACAO_5, MIGRACAO_6, MIGRACAO_7,
                        MIGRACAO_8, MIGRACAO_9, MIGRACAO_10, MIGRACAO_11, MIGRACAO_12, MIGRACAO_13]


def marcar_dia(conexao: sqlite3.Connection, tipo: str, quando: str) -> None:
    """Conta mais uma atividade de `tipo` (licao, abertura, final) no dia de `quando` (ISO, hora local).
    Chamado dentro da transação de quem grava o progresso."""
    conexao.execute("INSERT INTO dias_de_estudo (data, tipo) VALUES (?, ?) "
                    "ON CONFLICT (data, tipo) DO UPDATE SET vezes = vezes + 1", (quando[:10], tipo))


def conectar(arquivo: Path | str, compartilhada: bool = False) -> sqlite3.Connection:
    """`compartilhada=True` permite usar a conexão em várias threads (quem usa protege com uma trava).
    `arquivo=":memory:"` cria um banco só na memória (testes)."""
    if str(arquivo) != ":memory:":
        Path(arquivo).parent.mkdir(parents=True, exist_ok=True)
    conexao = sqlite3.connect(arquivo, check_same_thread=not compartilhada)
    conexao.row_factory = sqlite3.Row
    conexao.execute("PRAGMA foreign_keys = ON")
    conexao.execute("PRAGMA journal_mode = WAL")
    return conexao


def versao_esquema(conexao: sqlite3.Connection) -> int:
    return conexao.execute("PRAGMA user_version").fetchone()[0]


def migrar(conexao: sqlite3.Connection) -> int:
    """Aplica as migrações pendentes, cada uma numa transação. Devolve a versão final."""
    atual = versao_esquema(conexao)
    if atual > len(MIGRACOES):
        raise RuntimeError(
            f"O banco está na versão {atual}, mais nova que este app ({len(MIGRACOES)}). "
            "Atualize o app em vez de usar uma versão antiga."
        )
    if atual == len(MIGRACOES):
        return atual
    # Chaves estrangeiras desligadas durante as migrações (só vale fora de uma transação): uma migração que refaz
    # uma tabela (a 11) não pode apagar em cascata o que aponta para ela. Cada migração confere o que precisa.
    fk_ligadas = conexao.execute("PRAGMA foreign_keys").fetchone()[0]
    conexao.execute("PRAGMA foreign_keys = OFF")
    try:
        for numero in range(atual + 1, len(MIGRACOES) + 1):
            log.info("Aplicando migração %d do banco", numero)
            script = MIGRACOES[numero - 1]
            # executescript faz COMMIT antes; por isso a transação é aberta dentro do próprio script
            try:
                conexao.executescript(f"BEGIN;\n{script}\nPRAGMA user_version = {numero};\nCOMMIT;")
            except sqlite3.Error:
                if conexao.in_transaction:
                    conexao.execute("ROLLBACK")
                log.exception("Falha na migração %d; o banco ficou na versão %d", numero, numero - 1)
                raise
    finally:
        conexao.execute(f"PRAGMA foreign_keys = {'ON' if fk_ligadas else 'OFF'}")
    return versao_esquema(conexao)


def preparar_banco(arquivo: Path) -> int:
    """Cria o banco, se preciso, e aplica as migrações. Devolve a versão do esquema."""
    conexao = conectar(arquivo)
    try:
        return migrar(conexao)
    finally:
        conexao.close()
