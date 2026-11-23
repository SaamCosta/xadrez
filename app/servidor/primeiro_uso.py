"""Primeiro uso e versões novas (subfase 7.3): as boas-vindas e a janela "Novidades da versão X".

**Boas-vindas:** na primeira abertura de quem ainda não tem nada no banco (nenhuma partida, nenhum puzzle,
lição, abertura ou final), duas perguntas simples escolhem o ponto de partida e o nível da primeira partida;
uma terceira escolhe o tamanho das letras. As respostas vão para `config.json` → `boas_vindas` (nada no
navegador); "Pular" também é gravado. Dá para responder de novo em Configurações.

**Novidades:** `config.json` → `novidades.versao_vista` guarda a última versão cujas novidades o jogador viu.
Numa instalação nova ela já começa na versão do app (não há novidade para quem acabou de chegar). Numa versão
nova, o app mostra as seções do `NOVIDADES.md` (na raiz) mais novas que a vista; fechar a janela grava a
versão atual. Quem atualizou de uma versão anterior à 7.3 (sem `versao_vista`, mas com dados) vê as
novidades depois da `ULTIMA_SEM_NOVIDADES`.
"""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from . import VERSAO
from .caminhos import RAIZ
from .config import TAMANHOS_FONTE, atualizar_config, carregar_config

log = logging.getLogger(__name__)

ARQUIVO_NOVIDADES = RAIZ / "NOVIDADES.md"
# A última versão sem a janela de Novidades (a do primeiro pacote, 7.2): quem atualiza dela vê o que veio depois
ULTIMA_SEM_NOVIDADES = "1.2.0"

# As respostas aceitas (a tela mostra os textos; ver js/boas-vindas-comum.js)
REGRAS = ("sim", "mais_ou_menos", "nao")
EXPERIENCIA = ("nunca", "as_vezes", "clube_online")
PONTOS_DE_PARTIDA = ("licoes", "puzzles", "partida")

# Tabelas que mostram que o jogador já usou o app (o progresso dos treinos e as partidas, inclusive importadas)
TABELAS_DE_USO = ("partidas", "puzzles_tentativas", "puzzles_progresso", "licoes_progresso", "aberturas_progresso",
                  "finais_progresso", "dias_de_estudo", "sessoes_treino")


class ErroBoasVindas(ValueError):
    pass


def recomendacao(regras: str, experiencia: str) -> dict:
    """O ponto de partida e o nível da primeira partida (o nível também vai para a "Nova partida").

    Quem não sabe as regras direito ou nunca jogou começa pela trilha de lições, no nível 1; quem joga às vezes
    começa pelos puzzles do nível (o rating começa em 800) e joga contra o nível 2; quem joga em clube ou online
    vai direto a uma partida contra o nível 4 (rating ~1200), que o rating de partidas ajusta depois."""
    if regras not in REGRAS or experiencia not in EXPERIENCIA:
        raise ErroBoasVindas("Resposta inválida.")
    if regras != "sim" or experiencia == "nunca":
        return {"ponto_de_partida": "licoes", "nivel": 1}
    if experiencia == "as_vezes":
        return {"ponto_de_partida": "puzzles", "nivel": 2}
    return {"ponto_de_partida": "partida", "nivel": 4}


# ---- Novidades ----------------------------------------------------------------------------------------

_TITULO_VERSAO = re.compile(r"^##\s+(?:Versão\s+)?(\d+\.\d+\.\d+)\s*(?:[—–-]\s*(.*?))?\s*$")


def chave_versao(versao: str) -> tuple[int, ...]:
    """"1.10.0" → (1, 10, 0), para comparar versões como números. Texto estranho = (0,)."""
    try:
        return tuple(int(parte) for parte in str(versao).split("."))
    except ValueError:
        return (0,)


def ler_novidades(arquivo: Path = ARQUIVO_NOVIDADES) -> list[dict]:
    """As seções do NOVIDADES.md, da mais nova para a mais velha: `## 1.3.0 — 22/11/2026` seguido de itens
    `- …` (um item pode continuar nas linhas de baixo, com recuo). O texto vai para a tela como texto; só o
    **negrito** vira HTML lá (o mesmo das lições). Sem o arquivo, nenhuma novidade."""
    try:
        linhas = arquivo.read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    secoes: list[dict] = []
    atual: dict | None = None
    for linha in linhas:
        titulo = _TITULO_VERSAO.match(linha.strip())
        if titulo:
            atual = {"versao": titulo.group(1), "data": (titulo.group(2) or "").strip(), "itens": []}
            secoes.append(atual)
        elif linha.startswith("#"):
            atual = None  # outro título (o do arquivo, por exemplo)
        elif atual is not None:
            texto = linha.strip()
            if texto.startswith("- "):
                atual["itens"].append(texto[2:].strip())
            elif texto and atual["itens"] and linha[:1].isspace():
                atual["itens"][-1] += " " + texto
    secoes = [s for s in secoes if s["itens"]]
    return sorted(secoes, key=lambda s: chave_versao(s["versao"]), reverse=True)


def novidades_entre(secoes: list[dict], vista: str, atual: str = VERSAO) -> list[dict]:
    """As seções mais novas que `vista` e até a `atual` (a mais nova primeiro)."""
    de, ate = chave_versao(vista), chave_versao(atual)
    return [s for s in secoes if de < chave_versao(s["versao"]) <= ate]


# ---- Tudo junto ---------------------------------------------------------------------------------------


class PrimeiroUso:
    """`contar(sql)` devolve um número (a conexão compartilhada do app); `agora` e `versao` são trocáveis nos
    testes, como o arquivo das novidades."""

    def __init__(self, arquivo_config: Path, contar: Callable[[str], int], versao: str = VERSAO,
                 arquivo_novidades: Path = ARQUIVO_NOVIDADES, agora: Callable[[], datetime] = datetime.now):
        self.arquivo_config = arquivo_config
        self.contar = contar
        self.versao = versao
        self.arquivo_novidades = arquivo_novidades
        self.agora = agora

    def usuario_novo(self) -> bool:
        try:
            return all(self.contar(f"SELECT COUNT(*) FROM {tabela}") == 0 for tabela in TABELAS_DE_USO)
        except Exception:
            log.exception("Não foi possível saber se o usuário é novo")
            return False  # na dúvida, não mostra as boas-vindas a quem talvez já use o app

    def respostas(self) -> dict:
        return dict(carregar_config(self.arquivo_config).get("boas_vindas") or {})

    def ao_abrir(self) -> dict:
        """Chamado uma vez a cada abertura do app (pela tela inicial): mostrar as boas-vindas? Há novidades?"""
        config = carregar_config(self.arquivo_config)
        vista = (config.get("novidades") or {}).get("versao_vista")
        boas_vindas = config.get("boas_vindas") or {}
        novo = self.usuario_novo()
        novidades = None
        if vista is None and novo:
            # Instalação nova: a versão atual já é a "vista" (as novidades são para quem já usava o app)
            self.marcar_vista()
        else:
            secoes = novidades_entre(ler_novidades(self.arquivo_novidades), vista or ULTIMA_SEM_NOVIDADES,
                                     self.versao)
            if secoes:
                novidades = {"versao": self.versao, "versoes": secoes}
            elif vista is None or chave_versao(vista) < chave_versao(self.versao):
                self.marcar_vista()  # versão nova sem nada escrito no NOVIDADES.md: nada a mostrar
        return {"boas_vindas": bool(novo and not boas_vindas.get("feita")), "novidades": novidades}

    def marcar_vista(self) -> None:
        def mudar(config: dict) -> None:
            config.setdefault("novidades", {})["versao_vista"] = self.versao
        atualizar_config(self.arquivo_config, mudar)

    def todas_as_novidades(self) -> dict:
        return {"versao": self.versao, "versoes": ler_novidades(self.arquivo_novidades)}

    def responder(self, regras: str, experiencia: str, fonte: str | None = None) -> dict:
        """Grava as respostas, o tamanho das letras e o nível da próxima "Nova partida". Devolve a recomendação."""
        if fonte is not None and fonte not in TAMANHOS_FONTE:
            raise ErroBoasVindas("Tamanho de letra inválido.")
        escolha = recomendacao(regras, experiencia)

        def mudar(config: dict) -> None:
            config["boas_vindas"] = {"feita": True, "pulada": False,
                                     "em": self.agora().replace(microsecond=0).isoformat(),
                                     "regras": regras, "experiencia": experiencia, **escolha}
            if fonte is not None:
                config.setdefault("interface", {})["fonte"] = fonte
            config.setdefault("nova_partida", {})["nivel"] = escolha["nivel"]
        atualizar_config(self.arquivo_config, mudar)
        log.info("Boas-vindas respondidas: começar por %s, nível %s", escolha["ponto_de_partida"], escolha["nivel"])
        return escolha

    def pular(self) -> None:
        def mudar(config: dict) -> None:
            anteriores = config.get("boas_vindas") or {}
            if anteriores.get("feita") and not anteriores.get("pulada"):
                return  # já respondeu antes (pulou ao rever em Configurações): as respostas ficam
            config["boas_vindas"] = {**anteriores, "feita": True, "pulada": True,
                                     "em": self.agora().replace(microsecond=0).isoformat()}
        atualizar_config(self.arquivo_config, mudar)

    def nivel_inicial(self) -> int | None:
        """O nível escolhido nas boas-vindas (para o "O que fazer hoje" de quem ainda não jogou)."""
        respostas = self.respostas()
        nivel = respostas.get("nivel")
        return nivel if respostas.get("feita") and not respostas.get("pulada") and isinstance(nivel, int) \
            and 1 <= nivel <= 8 else None
