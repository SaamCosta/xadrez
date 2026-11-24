"""Painel de progresso e plano de estudo (5.4). Só lê o que os outros módulos gravaram; não usa motor nem IA.

- Rating de partidas (`rating_partidas.py`), refeito das partidas; o rating de puzzles (3.2); e o rating de
  cada site nas partidas importadas, à parte (outra escala).
- Precisão média por semana (segunda a domingo), separando as partidas do app e as importadas. Partidas com
  menos de `LANCES_PRECISAO` lances do jogador ficam fora da média (a fórmula do Lichess é dura com poucos
  lances: uma capivarada em 7 lances deixa a precisão perto de 15%).
- Erros mais comuns: os motivos da 2.3 nos erros e capivaradas do jogador (as partidas do app e as importadas).
  As partidas de outras pessoas abertas de um arquivo PGN (8.1, `de_outros`) ficam fora de tudo: não são do jogador.
  "jogado" = o que o lance permitiu; "melhor" = o que ele deixou passar. Com menos de `MINIMO_ERROS` erros
  analisados não há porcentagem, e um tipo só aparece entre os "mais comuns" se se repetiu (`MINIMO_REPETICOES`).
- Lições, aberturas, finais, puzzles e a sequência de dias (qualquer estudo: partida do app, puzzle, lição,
  abertura ou final; as importadas não contam, foram jogadas fora do app).
- "O que fazer hoje": de 2 a 3 atividades, cada uma com o link que leva direto ao treino.
"""

import json
import logging
from collections.abc import Callable
from datetime import date, datetime, timedelta
from pathlib import Path

from . import analise, glicko2, motivos as mo, puzzles, rating_partidas, temas
from .adversario import NIVEIS
from .partidas import NOME_ORIGEM, NOME_RITMO, Partidas
from .progresso_puzzles import ProgressoPuzzles, sequencia_de_dias

log = logging.getLogger(__name__)

LANCES_PRECISAO = 15      # menos lances do jogador que isto: a partida fica fora da média de precisão
SEMANAS_PRECISAO = 16     # quantas semanas o gráfico mostra (até a semana de hoje)
MINIMO_ERROS = 5          # abaixo disto, os "erros mais comuns" não dão porcentagem
MINIMO_REPETICOES = 2     # um tipo de erro só é "comum" se apareceu pelo menos isto
MINIMO_PUZZLES_TEMA = 5   # para dizer que um tema de puzzle vai mal
TAXA_RUIM_TEMA = 0.5
CLASSES_ERRO = ("erro", "capivarada")
PUZZLES_SUGERIDOS = 10
LICAO_ANTES_DAS_ABERTURAS = "m4-centro"   # o treino de aberturas só é sugerido depois desta lição

MODOS_DO_APP = "('treino', 'livre')"

# O que cada motivo quer dizer do ponto de vista do jogador. A chave é "lado:tipo"; o "pendurada" do lado do
# melhor lance se divide entre "podia capturar" e "faltou recapturar" (motivos.py, `como`).
TEXTOS_ERRO = {
    "jogado:pendurada": "deixou peça pendurada (sem defesa)",
    "jogado:troca_ruim": "fez uma troca ruim",
    "jogado:garfo": "permitiu um garfo",
    "jogado:cravada": "caiu numa cravada",
    "jogado:espeto": "permitiu um espeto",
    "jogado:ataque_descoberto": "permitiu um ataque descoberto",
    "jogado:xeque_descoberto": "permitiu um xeque descoberto",
    "jogado:peca_presa": "deixou uma peça presa",
    "jogado:mate": "permitiu um xeque-mate",
    "jogado:promocao": "deixou o adversário promover um peão",
    "jogado:rei_exposto": "deixou o rei exposto no centro",
    "melhor:pendurada": "não capturou uma peça que estava solta",
    "melhor:recapturar": "esqueceu de recapturar",
    "melhor:garfo": "não viu um garfo",
    "melhor:cravada": "não viu uma cravada",
    "melhor:espeto": "não viu um espeto",
    "melhor:ataque_descoberto": "não viu um ataque descoberto",
    "melhor:xeque_descoberto": "não viu um xeque descoberto",
    "melhor:peca_presa": "não viu que podia prender uma peça",
    "melhor:mate": "deixou passar um xeque-mate",
    "melhor:promocao": "não promoveu um peão",
}

# O plano junta os dois lados de cada tipo ("permitiu um garfo" + "não viu um garfo" = garfos)
NOMES_DO_TIPO = {
    "pendurada": "peças penduradas", "troca_ruim": "trocas ruins", "garfo": "garfos", "cravada": "cravadas",
    "espeto": "espetos", "ataque_descoberto": "ataques descobertos", "xeque_descoberto": "xeques descobertos",
    "peca_presa": "peças presas", "mate": "xeque-mates", "promocao": "promoções de peão",
    "rei_exposto": "o rei no centro",
}
# A lição da trilha que ensina cada tipo (usada quando o banco de puzzles não foi baixado)
LICAO_DO_TIPO = {
    "pendurada": "m1-peca-pendurada", "troca_ruim": "m1-trocas", "garfo": "m3-garfo", "cravada": "m3-cravada",
    "espeto": "m3-espeto", "ataque_descoberto": "m3-ataque-descoberto", "xeque_descoberto": "m3-ataque-descoberto",
    "mate": "m2-mates-em-1-e-2", "promocao": "m5-peao-passado", "rei_exposto": "m4-roque",
}

# Prioridade de cada atividade do plano (maior primeiro) e o grupo: no máximo uma atividade por grupo
PRIORIDADES = {
    "fraqueza": 90, "primeira_licao": 88, "revisao_puzzles": 80, "revisao_aberturas": 75, "proxima_licao": 60,
    "final_em_andamento": 45, "puzzles_nivel": 30, "baixar_puzzles": 28, "final_novo": 25, "abertura_nova": 22,
}


def segunda_da_semana(dia: date) -> date:
    return dia - timedelta(days=dia.weekday())


def chave_do_motivo(m: dict) -> str:
    lado, tipo = m.get("lance"), m.get("tipo")
    if lado == "melhor" and tipo == "pendurada" and m.get("como") in ("recaptura", "recupera"):
        return "melhor:recapturar"
    return f"{lado}:{tipo}"


def _pct(parte: int, todo: int) -> int:
    return round(100 * parte / todo) if todo else 0


def agregar_erros(lances: list[dict]) -> dict:
    """Os erros mais comuns. `lances`: os erros e capivaradas do jogador, cada um com `classificacao`,
    `motivos` (lista da 2.3), `partida` e, se for de uma partida importada, `importada`. Cada lance conta uma vez por chave (e uma vez por tipo)."""
    total = len(lances)
    capivaradas = sum(1 for l in lances if l["classificacao"] == "capivarada")
    contagem: dict[str, dict] = {}
    por_tipo: dict[str, int] = {}
    sem_motivo = 0
    for lance in lances:
        chaves = {chave_do_motivo(m) for m in lance["motivos"] if chave_do_motivo(m) in TEXTOS_ERRO}
        tipos = {m["tipo"] for m in lance["motivos"] if chave_do_motivo(m) in TEXTOS_ERRO}
        if not chaves:
            sem_motivo += 1
        for chave in chaves:
            item = contagem.setdefault(chave, {"vezes": 0, "capivaradas": 0})
            item["vezes"] += 1
            item["capivaradas"] += lance["classificacao"] == "capivarada"
        for tipo in tipos:
            por_tipo[tipo] = por_tipo.get(tipo, 0) + 1
    suficiente = total >= MINIMO_ERROS
    itens = []
    for chave, item in sorted(contagem.items(), key=lambda par: (-par[1]["vezes"], -par[1]["capivaradas"], par[0])):
        tipo = chave.split(":")[1]
        tipo = "pendurada" if tipo == "recapturar" else tipo
        itens.append({"chave": chave, "texto": TEXTOS_ERRO[chave], "tipo": tipo, "vezes": item["vezes"],
                      "capivaradas": item["capivaradas"], "pct": _pct(item["vezes"], total) if suficiente else None,
                      "comum": suficiente and item["vezes"] >= MINIMO_REPETICOES})
    return {
        "total": total, "capivaradas": capivaradas, "erros": total - capivaradas, "sem_motivo": sem_motivo,
        "partidas": len({l["partida"] for l in lances}),
        "partidas_importadas": len({l["partida"] for l in lances if l.get("importada")}), "suficiente": suficiente,
        "itens": itens, "frase": frase_dos_erros(itens, total, capivaradas),
        "por_tipo": dict(sorted(por_tipo.items(), key=lambda par: (-par[1], par[0]))),
    }


def frase_dos_erros(itens: list[dict], total: int, capivaradas: int) -> str:
    """A frase de destaque ("Em 40% das suas capivaradas você deixou peça pendurada."), com cuidado
    em amostras pequenas: sem frase com menos de MINIMO_ERROS erros ou quando nada se repetiu."""
    if total == 0:
        return "Nenhum erro ou capivarada nas partidas analisadas. Continue assim!"
    if total < MINIMO_ERROS:
        plural = "erro analisado" if total == 1 else "erros analisados"
        return f"Ainda há poucos erros para tirar conclusões ({total} {plural}). Jogue e analise mais partidas."
    if capivaradas >= MINIMO_ERROS:
        nas_capivaradas = max(itens, key=lambda i: (i["capivaradas"], i["vezes"]), default=None)
        if nas_capivaradas and nas_capivaradas["capivaradas"] >= MINIMO_REPETICOES:
            return (f"Em {_pct(nas_capivaradas['capivaradas'], capivaradas)}% das suas capivaradas você "
                    f"{nas_capivaradas['texto']}.")
    comum = next((i for i in itens if i["comum"]), None)
    if comum:
        return f"Em {comum['pct']}% dos seus erros e capivaradas você {comum['texto']}."
    return "Nenhum tipo de erro se repetiu ainda: seus erros estão variados."


def fraqueza_principal(erros: dict, taxas_temas: list[dict]) -> dict | None:
    """O ponto fraco para o plano: o tipo de erro que mais aparece nas partidas (somando "permitiu" e "não viu")
    ou, sem isso, o tema de puzzle com a pior taxa de acerto (com puzzles suficientes)."""
    if erros["suficiente"]:
        for tipo, vezes in erros["por_tipo"].items():
            if vezes < MINIMO_REPETICOES:
                break
            temas_do_tipo = temas.temas_do_motivo(tipo)
            if temas_do_tipo or tipo in LICAO_DO_TIPO:
                return {"origem": "partidas", "tipo": tipo, "nome": NOMES_DO_TIPO.get(tipo, tipo), "vezes": vezes,
                        "total": erros["total"], "tema": temas_do_tipo[0] if temas_do_tipo else None,
                        "licao": LICAO_DO_TIPO.get(tipo)}
    ruins = [t for t in taxas_temas if t["tentativas"] >= MINIMO_PUZZLES_TEMA and t["taxa"] < TAXA_RUIM_TEMA]
    if ruins:
        pior = min(ruins, key=lambda t: (t["taxa"], -t["tentativas"]))
        return {"origem": "puzzles", "tipo": None, "nome": pior["nome"], "tema": pior["tema"], "licao": None,
                "vezes": pior["tentativas"] - pior["acertos"], "total": pior["tentativas"]}
    return None


def escolher_atividades(candidatas: list[dict], partida: dict) -> list[dict]:
    """As duas atividades de maior prioridade (uma por grupo) e, por último, a partida (o objetivo é voltar a jogar)."""
    escolhidas: list[dict] = []
    grupos: set[str] = set()
    for atividade in sorted(candidatas, key=lambda a: -a["prioridade"]):
        if atividade["grupo"] in grupos:
            continue
        escolhidas.append(atividade)
        grupos.add(atividade["grupo"])
        if len(escolhidas) == 2:
            break
    return escolhidas + [partida]


class Progresso:
    def __init__(self, partidas: Partidas, progresso_puzzles: ProgressoPuzzles, treino_licoes, treino_aberturas,
                 treino_finais, arquivo_puzzles: Path, agora: Callable[[], datetime] = datetime.now,
                 nivel_inicial: Callable[[], int | None] | None = None):
        self.partidas = partidas
        # O nível escolhido nas boas-vindas (7.3), para quem ainda não jogou nenhuma partida
        self.nivel_inicial = nivel_inicial or (lambda: None)
        self.puzzles = progresso_puzzles
        self.licoes = treino_licoes
        self.aberturas = treino_aberturas
        self.finais = treino_finais
        self.arquivo_puzzles = arquivo_puzzles
        self.agora = agora

    def hoje(self) -> date:
        return self.agora().date()

    # ---- Ratings ---------------------------------------------------------------------------------------

    def rating_partidas(self) -> dict:
        linhas = self.partidas.consultar(
            "SELECT id, nivel, cor_jogador, resultado, motivo_fim, lances, fen_inicial,"
            " COALESCE(terminada_em, iniciada_em) AS quando FROM partidas"
            f" WHERE origem = 'app' AND modo IN {MODOS_DO_APP} AND resultado != '*'"
            " ORDER BY quando, id")
        return rating_partidas.calcular([dict(l) for l in linhas], self.hoje())

    def ratings_dos_sites(self) -> list[dict]:
        """O último rating do jogador em cada site e ritmo (o número do próprio site)."""
        linhas = self.partidas.consultar(
            "SELECT origem, ritmo, COUNT(*) AS partidas, jogador_rating, MAX(iniciada_em) AS em FROM partidas"
            " WHERE modo = 'importada' AND origem != 'pgn' AND jogador_rating IS NOT NULL GROUP BY origem, ritmo"
            " ORDER BY partidas DESC")
        return [{"origem": l["origem"], "site": NOME_ORIGEM.get(l["origem"], l["origem"]),
                 "ritmo": NOME_RITMO.get(l["ritmo"], l["ritmo"] or ""), "rating": l["jogador_rating"],
                 "partidas": l["partidas"], "em": l["em"]} for l in linhas]

    # ---- Precisão por semana ------------------------------------------------------------------------------

    def precisao_por_semana(self) -> dict:
        linhas = self.partidas.consultar(
            "SELECT p.iniciada_em, p.modo, p.cor_jogador, a.precisao_brancas, a.precisao_pretas, a.contagens"
            " FROM analises_partidas a JOIN partidas p ON p.id = a.partida_id"
            f" WHERE ((p.origem = 'app' AND p.modo IN {MODOS_DO_APP}) OR p.modo = 'importada') AND p.de_outros = 0")
        semanas: dict[date, dict] = {}
        curtas = 0
        contadas = 0
        for l in linhas:
            cor = l["cor_jogador"]
            precisao = l["precisao_brancas"] if cor == "brancas" else l["precisao_pretas"]
            if precisao is None:
                continue
            contagens = json.loads(l["contagens"] or "{}").get(cor, {})
            if sum(contagens.get(c, 0) for c in analise.CLASSES) < LANCES_PRECISAO:
                curtas += 1
                continue
            contadas += 1
            semana = segunda_da_semana(date.fromisoformat(l["iniciada_em"][:10]))
            grupo = semanas.setdefault(semana, {"app": [], "importadas": []})
            grupo["importadas" if l["modo"] == "importada" else "app"].append(precisao)
        fim = segunda_da_semana(self.hoje())
        inicio = fim - timedelta(weeks=SEMANAS_PRECISAO - 1)
        resultado = []
        semana = inicio
        while semana <= fim:
            grupo = semanas.get(semana, {"app": [], "importadas": []})
            resultado.append({"semana": semana.isoformat(), **{
                lado: {"media": round(sum(v) / len(v), 1) if v else None, "partidas": len(v)}
                for lado, v in grupo.items()}})
            semana += timedelta(weeks=1)
        antigas = sum(len(g["app"]) + len(g["importadas"]) for s, g in semanas.items() if s < inicio)
        return {"semanas": resultado, "curtas_fora": curtas, "contadas": contadas, "antes_do_grafico": antigas,
                "lances_minimos": LANCES_PRECISAO}

    # ---- Erros mais comuns -------------------------------------------------------------------------------

    def erros_do_jogador(self) -> list[dict]:
        """Os erros e capivaradas do jogador (partidas do app e importadas), com os motivos da 2.3."""
        sql = ("SELECT al.partida_id, al.ply, al.classificacao, al.motivos, p.modo FROM analises_lances al"
               " JOIN partidas p ON p.id = al.partida_id"
               f" WHERE al.classificacao IN {CLASSES_ERRO}"
               f" AND ((p.origem = 'app' AND p.modo IN {MODOS_DO_APP}) OR p.modo = 'importada') AND p.de_outros = 0"
               " AND (substr(al.fen_antes, instr(al.fen_antes, ' ') + 1, 1) = 'w') = (p.cor_jogador = 'brancas')")
        linhas = self.partidas.consultar(sql)
        # Análises anteriores à 2.3 (ou de outra versão dos detectores): os motivos são refeitos uma vez
        faltando = sorted({l["partida_id"] for l in linhas if mo.de_json(l["motivos"]) is None})
        for partida_id in faltando:
            completas = self.partidas.consultar("SELECT * FROM analises_lances WHERE partida_id = ? ORDER BY ply",
                                                (partida_id,))
            try:
                analise.motivos_gravados(self.partidas, partida_id, completas)
            except Exception:
                # Um problema numa análise antiga não pode derrubar o painel: esses lances ficam sem motivo
                log.exception("Não foi possível calcular os motivos da partida %d para o painel", partida_id)
        if faltando:
            linhas = self.partidas.consultar(sql)
        return [{"partida": l["partida_id"], "ply": l["ply"], "classificacao": l["classificacao"],
                 "motivos": mo.de_json(l["motivos"]) or [], "importada": l["modo"] == "importada"} for l in linhas]

    def erros(self) -> dict:
        contas = self.partidas.consultar(
            "SELECT COUNT(*) AS todas, SUM(p.modo = 'importada') AS importadas FROM analises_partidas a"
            " JOIN partidas p ON p.id = a.partida_id"
            f" WHERE ((p.origem = 'app' AND p.modo IN {MODOS_DO_APP}) OR p.modo = 'importada') AND p.de_outros = 0")[0]
        return {**agregar_erros(self.erros_do_jogador()), "analisadas": contas["todas"],
                "analisadas_importadas": contas["importadas"] or 0}

    # ---- Puzzles ---------------------------------------------------------------------------------------------

    def taxas_dos_temas(self) -> list[dict]:
        itens = []
        for tema, conta in self.puzzles.acertos_por_tema().items():
            if temas.e_descritivo(tema):
                continue
            itens.append({"tema": tema, "nome": temas.nome_do_tema(tema), "tentativas": conta["tentativas"],
                          "acertos": conta["acertos"], "taxa": conta["acertos"] / conta["tentativas"],
                          "poucos": conta["tentativas"] < MINIMO_PUZZLES_TEMA})
        return sorted(itens, key=lambda t: (-t["tentativas"], t["nome"]))

    # ---- Dias de estudo ---------------------------------------------------------------------------------------

    def dias_de_estudo(self) -> dict:
        hoje = self.hoje().isoformat()
        linhas = self.partidas.consultar(
            "SELECT data FROM dias_de_estudo"
            " UNION SELECT data FROM puzzles_tentativas"
            f" UNION SELECT substr(iniciada_em, 1, 10) FROM partidas WHERE origem = 'app' AND modo IN {MODOS_DO_APP}"
            " AND lances > 0")
        datas = [date.fromisoformat(l[0]) for l in linhas]
        de_hoje = self.partidas.consultar(
            "SELECT 'partidas', COUNT(*) FROM partidas WHERE origem = 'app'"
            f" AND modo IN {MODOS_DO_APP} AND lances > 0 AND substr(iniciada_em, 1, 10) = ?"
            " UNION ALL SELECT 'puzzles', COUNT(*) FROM puzzles_tentativas WHERE data = ?"
            " UNION ALL SELECT tipo, vezes FROM dias_de_estudo WHERE data = ?", (hoje, hoje, hoje))
        return {**sequencia_de_dias(datas, self.hoje()), "total_dias": len(set(datas)),
                "hoje": {tipo: vezes for tipo, vezes in de_hoje}}

    # ---- Estudo (lições, aberturas, finais) ---------------------------------------------------------------------

    def estudo(self) -> dict:
        trilha = self.licoes.trilha()
        lista_aberturas = self.aberturas.lista()
        lista_finais = self.finais.lista()
        aberturas = lista_aberturas["aberturas"]
        finais = [f for grupo in lista_finais["grupos"] for f in grupo["finais"]]
        return {
            "licoes": {**trilha["total"], "proxima": trilha["proxima"], "modulos": [
                {"titulo": m["titulo"], "concluidas": m["concluidas"], "licoes": len(m["licoes"])}
                for m in trilha["modulos"]]},
            "aberturas": {
                "total": len(aberturas), "dominadas": sum(1 for a in aberturas if a.get("estrelas", 0) >= 3),
                "comecadas": sum(1 for a in aberturas if a["vistas"] or a["praticadas"] or a["treinadas"]),
                "posicoes": sum(a["posicoes"] for a in aberturas),
                "posicoes_treinadas": sum(a["treinadas"] for a in aberturas),
                "posicoes_dominadas": sum(a["dominadas"] for a in aberturas),
                "pendentes": lista_aberturas["revisao"]["pendentes"],
                "lista": [{"id": a["id"], "titulo": a["titulo"], "estrelas": a.get("estrelas", 0),
                           "dominadas": a["dominadas"], "posicoes": a["posicoes"]} for a in aberturas],
            },
            "finais": {**lista_finais["total"], "lista": [
                {"id": f["id"], "titulo": f["titulo"], "status": f["progresso"]["status"],
                 "estrelas": f["progresso"]["estrelas"], "sucessos_seguidos": f["progresso"]["sucessos_seguidos"]}
                for f in finais]},
            # As lições dos professores (8.4): só as estrelas, numa seção à parte (o "O que fazer hoje" não usa)
            "licoes_professor": self._licoes_professor(),
            "_trilha": trilha, "_finais": finais, "_aberturas": aberturas,
        }

    def _licoes_professor(self) -> dict:
        importadas = getattr(self.licoes, "importadas", None)
        if importadas is None:
            return {"licoes": 0, "concluidas": 0, "estrelas": 0, "estrelas_max": 0, "lista": []}
        dados = importadas.listar()
        return {**dados["total"], "lista": [
            {"id": i["id"], "titulo": i["titulo"], "autor": i["autor"], "situacao": i["situacao"],
             "estrelas": i["estrelas"], "exercicios": i["exercicios"]} for i in dados["licoes"]]}

    # ---- O que fazer hoje -------------------------------------------------------------------------------

    def plano(self, rating: dict | None = None, erros: dict | None = None, estudo: dict | None = None,
              taxas: list[dict] | None = None) -> list[dict]:
        rating = rating or self.rating_partidas()
        erros = erros or self.erros()
        estudo = estudo or self.estudo()
        taxas = taxas if taxas is not None else self.taxas_dos_temas()
        tem_puzzles = puzzles.banco_valido(self.arquivo_puzzles)
        trilha = estudo["_trilha"]
        licoes = {item["id"]: item for m in trilha["modulos"] for item in m["licoes"]}
        candidatas: list[dict] = []

        def candidata(chave: str, grupo: str, titulo: str, texto: str, link: str, botao: str) -> None:
            candidatas.append({"tipo": chave, "grupo": grupo, "prioridade": PRIORIDADES[chave], "titulo": titulo,
                               "texto": texto, "link": link, "botao": botao})

        # Ponto fraco: puzzles do tema (ou, sem o banco de puzzles, a lição que ensina o tipo)
        fraqueza = fraqueza_principal(erros, taxas)
        if fraqueza:
            if fraqueza["origem"] == "partidas":
                motivo = (f"{fraqueza['vezes']} dos seus {fraqueza['total']} erros e capivaradas nas partidas "
                          f"envolvem {fraqueza['nome']}.")
            else:
                motivo = (f"Você errou {fraqueza['vezes']} dos {fraqueza['total']} puzzles de "
                          f"{fraqueza['nome']} que fez.")
            if tem_puzzles and fraqueza["tema"]:
                nome_tema = temas.nome_do_tema(fraqueza["tema"])
                candidata("fraqueza", "puzzles", f"Faça {PUZZLES_SUGERIDOS} puzzles de {nome_tema}", motivo,
                          f"#/puzzle?modo=tema&tema={fraqueza['tema']}", "Treinar agora")
            elif fraqueza["licao"] in licoes and licoes[fraqueza["licao"]]["situacao"] != "bloqueada":
                licao = licoes[fraqueza["licao"]]
                candidata("fraqueza", "licoes", f"Reveja a lição {licao['titulo']}", motivo,
                          f"#/licao?id={licao['id']}", "Abrir a lição")
        # Revisões que venceram (repetição espaçada)
        if tem_puzzles:
            pendentes = self.puzzles.resumo_revisao()["pendentes"]
            if pendentes:
                plural = "o puzzle" if pendentes == 1 else f"os {pendentes} puzzles"
                candidata("revisao_puzzles", "puzzles", f"Revise {plural} que você errou",
                          "Rever no dia certo é o que fixa o padrão na memória.", "#/puzzle?modo=revisao", "Revisar")
        pendentes_aberturas = estudo["aberturas"]["pendentes"]
        if pendentes_aberturas:
            plural = "posição" if pendentes_aberturas == 1 else "posições"
            candidata("revisao_aberturas", "aberturas", f"Revise {pendentes_aberturas} {plural} de abertura",
                      "Elas venceram hoje: responder agora mantém o repertório vivo.", "#/abertura?modo=revisao",
                      "Revisar")
        # A próxima lição da trilha
        proxima = trilha["proxima"]
        if proxima:
            licao = licoes[proxima]
            if trilha["total"]["concluidas"] == 0 and licao["situacao"] == "disponivel":
                candidata("primeira_licao", "licoes", f"Comece pela lição {licao['titulo']}",
                          "A trilha de lições é o melhor caminho para voltar ao xadrez, passo a passo.",
                          f"#/licao?id={proxima}", "Começar")
            else:
                verbo = "Continue" if licao["situacao"] == "iniciada" else "Próxima"
                candidata("proxima_licao", "licoes", f"{verbo} lição: {licao['titulo']}",
                          f"Lição {licao['numero']} de {trilha['total']['licoes']} da trilha.",
                          f"#/licao?id={proxima}", "Abrir a lição")
        # Um final ainda não dominado (o que já está em andamento primeiro)
        finais = estudo["_finais"]
        em_andamento = [f for f in finais if f["progresso"]["status"] in ("tentado", "vencido")]
        if em_andamento:
            final = max(em_andamento, key=lambda f: (f["progresso"]["sucessos_seguidos"], f["progresso"]["estrelas"]))
            p = final["progresso"]
            candidata("final_em_andamento", "finais", f"Treine o final {final['titulo']}",
                      f"Faltam {p['para_dominar'] - p['sucessos_seguidos']} sucessos seguidos para dominá-lo "
                      f"({p['sucessos_seguidos']} de {p['para_dominar']}).", f"#/final?id={final['id']}", "Treinar")
        else:
            # Um final novo só depois das lições que ele pede (os mates básicos pedem as lições de mate)
            concluidas = {i for i, item in licoes.items() if item["situacao"] == "concluida"}
            novo = next((f for f in finais if f["progresso"]["status"] == "novo"
                         and set(f.get("licoes") or []) <= concluidas), None)
            if novo:
                candidata("final_novo", "finais", f"Treine um final: {novo['titulo']}",
                          "Finais com poucas peças ensinam a técnica que decide muitas partidas.",
                          f"#/final?id={novo['id']}", "Treinar")
        # Puzzles: do nível do jogador ou, sem o banco, baixá-los
        if tem_puzzles:
            r = self.puzzles.rating()
            candidata("puzzles_nivel", "puzzles", "Faça alguns puzzles do seu nível",
                      f"Seu rating de puzzles: {round(r.valor)}{'?' if r.provisorio else ''}.",
                      "#/puzzle?modo=nivel", "Resolver")
        else:
            candidata("baixar_puzzles", "puzzles", "Baixe os puzzles para treinar tática",
                      "São cerca de 300 MB, uma vez só. Sem eles, o resto do app funciona normalmente.",
                      "#/puzzles", "Ver os puzzles")
        antes = licoes.get(LICAO_ANTES_DAS_ABERTURAS)
        if not estudo["aberturas"]["comecadas"] and antes and antes["situacao"] == "concluida":
            primeira = estudo["_aberturas"][0] if estudo["_aberturas"] else None
            if primeira:
                candidata("abertura_nova", "aberturas", f"Conheça uma abertura: {primeira['titulo']}",
                          "Aprender um repertório pequeno ajuda a sair bem da abertura.",
                          f"#/abertura?id={primeira['id']}&modo=aprender", "Aprender")
        # A partida contra o nível que combina com o rating estimado
        n = rating["nivel_indicado"]
        escolhido = None if rating["jogos"] else self.nivel_inicial()
        if escolhido:
            n = escolhido
        nivel = NIVEIS[n]
        if rating["jogos"]:
            texto = (f"Seu rating estimado em partidas é {rating['valor']}{'?' if rating['provisorio'] else ''}: "
                     f"o nível {n} (rating {nivel.elo}) é um bom desafio.")
        elif escolhido and escolhido > 1:
            texto = (f"Pelo que você contou nas boas-vindas, o nível {n} (rating {nivel.elo}) é um bom começo. "
                     "Depois das primeiras partidas o app ajusta sozinho.")
        else:
            texto = "Para começar, o nível 1 erra como um iniciante: dá para pegar o jeito de novo."
        partida = {"tipo": "partida", "grupo": "partida", "prioridade": 0,
                   "titulo": f"Jogue uma partida contra o nível {n} ({nivel.nome})", "texto": texto,
                   "link": f"#/nova-partida?nivel={n}", "botao": "Jogar"}
        return [{k: v for k, v in a.items() if k != "prioridade"} for a in escolher_atividades(candidatas, partida)]

    # ---- O painel inteiro ---------------------------------------------------------------------------------

    def painel(self) -> dict:
        rating = self.rating_partidas()
        erros = self.erros()
        estudo = self.estudo()
        taxas = self.taxas_dos_temas()
        plano = self.plano(rating, erros, estudo, taxas)
        painel_puzzles = self.puzzles.painel()
        return {
            "data": self.hoje().isoformat(),
            "plano": plano,
            "rating_partidas": rating,
            "rating_puzzles": {**painel_puzzles["rating"], "inicial": round(glicko2.RATING_INICIAL),
                               "historico": self.puzzles.historico(limite=1000),
                               "hoje": painel_puzzles["hoje"], "revisao": painel_puzzles["revisao"]},
            "puzzles_baixados": puzzles.banco_valido(self.arquivo_puzzles),
            "sites": self.ratings_dos_sites(),
            "precisao": self.precisao_por_semana(),
            "erros": {k: v for k, v in erros.items() if k != "por_tipo"},
            "temas_puzzles": taxas,
            "estudo": {k: v for k, v in estudo.items() if not k.startswith("_")},
            "dias": self.dias_de_estudo(),
        }
