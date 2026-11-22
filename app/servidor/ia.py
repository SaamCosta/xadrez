"""IA opcional (subfase 5.1): provedores, configuração e um cliente HTTP único com fallback.

OpenRouter, NVIDIA e Groq falam o mesmo formato (o da OpenAI): `POST {base_url}/chat/completions`.
O cliente tenta os provedores na ordem de prioridade; erro, limite de uso (429), demora acima do
tempo limite ou resposta vazia → o próximo. Se todos falharem, quem chamou usa a explicação
automática da 2.3.

Chaves de API (regra 3 do ROADMAP): ficam só em dados/config.json. Nunca vão para o log, para as
mensagens de erro nem para as respostas da API (a tela recebe só "configurada" e o final da chave).
O log registra só o provedor, o modelo, o código HTTP e o tempo; nunca cabeçalhos nem corpos.
"""

import copy
import logging
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import httpx

log = logging.getLogger(__name__)

# A ordem aqui é a ordem padrão de prioridade
PROVEDORES: dict[str, dict] = {
    "groq": {
        "nome": "Groq",
        "base_url": "https://api.groq.com/openai/v1",
        "modelo": "openai/gpt-oss-120b",
        "site": "console.groq.com/keys",
    },
    "openrouter": {
        "nome": "OpenRouter",
        "base_url": "https://openrouter.ai/api/v1",
        "modelo": "google/gemma-4-31b-it:free",
        "site": "openrouter.ai/keys",
    },
    "nvidia": {
        "nome": "NVIDIA",
        "base_url": "https://integrate.api.nvidia.com/v1",
        # 7.1, com uma chave de verdade: o google/gemma-4-31b-it passou de 60 s duas vezes; este respondeu em 10–23 s
        "modelo": "nvidia/nemotron-3-ultra-550b-a55b",
        "site": "build.nvidia.com",
        "feminino": True,  # "a NVIDIA" (para os textos)
    },
}
ORDEM_PADRAO = list(PROVEDORES)
TEMPO_LIMITE_PADRAO = 25  # segundos de espera por provedor antes de passar ao próximo
TEMPOS_LIMITE = (10, 15, 25, 40, 60)

PADRAO_IA: dict = {
    "ligada": False,
    "ordem": ORDEM_PADRAO,
    "tempo_limite_s": TEMPO_LIMITE_PADRAO,
    "provedores": {pid: {"chave": "", "modelo": p["modelo"]} for pid, p in PROVEDORES.items()},
}

# Uma chave de API é um texto curto sem espaços (letras, números e alguns sinais)
_CHAVE_VALIDA = re.compile(r"^[A-Za-z0-9_\-.:=+/]{8,300}$")
_MODELO_VALIDO = re.compile(r"^[A-Za-z0-9_\-.:/@]{1,200}$")
_PENSAMENTO = re.compile(r"<think>.*?(</think>|$)", re.S | re.I)


def _o(nome: str) -> str:
    """"o Groq", "a NVIDIA" (o artigo certo nas mensagens)."""
    feminino = any(p["nome"] == nome and p.get("feminino") for p in PROVEDORES.values())
    return f"{'a' if feminino else 'o'} {nome}"


def _O(nome: str) -> str:
    texto = _o(nome)
    return texto[0].upper() + texto[1:]


def _do(nome: str) -> str:
    return ("da " if _o(nome).startswith("a ") else "do ") + nome


class ErroConfigIA(ValueError):
    """Configuração da IA inválida (a mensagem vai para a tela e nunca contém a chave)."""


# ---- Configuração ---------------------------------------------------------------------------

def normalizar(ia: dict | None) -> dict:
    """A seção "ia" do config.json completa e com valores válidos (o que estiver errado volta ao padrão)."""
    ia = ia if isinstance(ia, dict) else {}
    resultado = copy.deepcopy(PADRAO_IA)
    resultado["ligada"] = ia.get("ligada") is True
    ordem = [p for p in ia.get("ordem", []) if p in PROVEDORES] if isinstance(ia.get("ordem"), list) else []
    resultado["ordem"] = list(dict.fromkeys(ordem)) + [p for p in ORDEM_PADRAO if p not in ordem]
    tempo = ia.get("tempo_limite_s")
    if isinstance(tempo, (int, float)) and not isinstance(tempo, bool) and 3 <= tempo <= 120:
        resultado["tempo_limite_s"] = tempo
    provedores = ia.get("provedores") if isinstance(ia.get("provedores"), dict) else {}
    for pid in PROVEDORES:
        dados = provedores.get(pid) if isinstance(provedores.get(pid), dict) else {}
        chave = dados.get("chave")
        if isinstance(chave, str) and _CHAVE_VALIDA.match(chave.strip()):
            resultado["provedores"][pid]["chave"] = chave.strip()
        modelo = dados.get("modelo")
        if isinstance(modelo, str) and _MODELO_VALIDO.match(modelo.strip()):
            resultado["provedores"][pid]["modelo"] = modelo.strip()
    return resultado


def final_da_chave(chave: str) -> str | None:
    """Os 4 últimos caracteres, só quando a chave é longa o bastante para isso não revelar nada."""
    return chave[-4:] if len(chave) >= 16 else None


def publico(ia: dict) -> dict:
    """O que a tela pode ver: nada da chave além de "configurada" e o final dela."""
    ia = normalizar(ia)
    return {
        "ligada": ia["ligada"],
        "ordem": ia["ordem"],
        "tempo_limite_s": ia["tempo_limite_s"],
        "tempos_limite": list(TEMPOS_LIMITE),
        "provedores": [
            {
                "id": pid,
                "nome": PROVEDORES[pid]["nome"],
                "site": PROVEDORES[pid]["site"],
                "modelo": ia["provedores"][pid]["modelo"],
                "modelo_sugerido": PROVEDORES[pid]["modelo"],
                "chave_configurada": bool(ia["provedores"][pid]["chave"]),
                "chave_final": final_da_chave(ia["provedores"][pid]["chave"]),
            }
            for pid in ia["ordem"]
        ],
        "com_chave": sum(1 for pid in PROVEDORES if ia["provedores"][pid]["chave"]),
    }


def validar_chave(chave: str) -> str:
    chave = chave.strip()
    if chave.lower().startswith("bearer "):
        chave = chave[7:].strip()
    if not _CHAVE_VALIDA.match(chave):
        # Nunca repetir a chave na mensagem
        raise ErroConfigIA("Essa chave não parece certa: ela deve ser um texto sem espaços, copiado inteiro do site.")
    return chave


def aplicar_mudancas(ia: dict, mudancas: dict) -> dict:
    """Aplica o que veio da tela de Configurações sobre a seção "ia". `chave` vazia ou ausente = manter."""
    ia = normalizar(ia)
    if "ligada" in mudancas and mudancas["ligada"] is not None:
        ia["ligada"] = bool(mudancas["ligada"])
    if mudancas.get("ordem") is not None:
        ordem = mudancas["ordem"]
        if not isinstance(ordem, list) or sorted(ordem) != sorted(PROVEDORES):
            raise ErroConfigIA("A ordem dos provedores veio incompleta.")
        ia["ordem"] = list(ordem)
    if mudancas.get("tempo_limite_s") is not None:
        tempo = mudancas["tempo_limite_s"]
        if tempo not in TEMPOS_LIMITE:
            raise ErroConfigIA("Tempo limite inválido.")
        ia["tempo_limite_s"] = tempo
    for pid, dados in (mudancas.get("provedores") or {}).items():
        if pid not in PROVEDORES:
            raise ErroConfigIA("Provedor desconhecido.")
        if not isinstance(dados, dict):
            continue
        if dados.get("apagar_chave"):
            ia["provedores"][pid]["chave"] = ""
        elif isinstance(dados.get("chave"), str) and dados["chave"].strip():
            ia["provedores"][pid]["chave"] = validar_chave(dados["chave"])
        if dados.get("modelo") is not None:
            modelo = str(dados["modelo"]).strip() or PROVEDORES[pid]["modelo"]
            if not _MODELO_VALIDO.match(modelo):
                raise ErroConfigIA(f"O nome do modelo {_do(PROVEDORES[pid]['nome'])} tem caracteres que não valem.")
            ia["provedores"][pid]["modelo"] = modelo
    return ia


# ---- Cliente ---------------------------------------------------------------------------------

@dataclass
class Tentativa:
    """O resultado de um pedido a um provedor (para a tela e o log; nunca tem a chave)."""
    provedor: str
    nome: str
    ok: bool
    motivo: str = ""  # sem_chave, chave, limite, demora, rede, servidor, recusado, vazia, rejeitada
    mensagem: str = ""
    segundos: float = 0.0
    status: int | None = None  # código HTTP, quando houve resposta

    def publico(self) -> dict:
        return {"provedor": self.provedor, "nome": self.nome, "ok": self.ok, "motivo": self.motivo,
                "mensagem": self.mensagem}


@dataclass
class RespostaIA:
    texto: str
    provedor: str
    nome: str
    modelo: str
    tentativas: list[Tentativa] = field(default_factory=list)


class IAIndisponivel(Exception):
    """Nenhum provedor respondeu. `mensagem` é amigável; `tentativas` diz o que houve com cada um."""

    def __init__(self, mensagem: str, tentativas: list[Tentativa] | None = None):
        super().__init__(mensagem)
        self.mensagem = mensagem
        self.tentativas = tentativas or []


class RespostaRejeitada(Exception):
    """O texto chegou, mas quem pediu não aceitou (ex.: citou lances que não estão nos dados)."""


def _limpar_texto(texto: str) -> str:
    """Tira o "pensamento" que alguns modelos escrevem entre <think> e </think>."""
    return _PENSAMENTO.sub("", texto).strip()


def _mensagem_http(nome: str, status: int) -> tuple[str, str]:
    if status in (401, 403):
        return "chave", f"{_O(nome)} recusou a chave. Confira se ela foi copiada inteira."
    if status in (402, 429):
        return "limite", f"{_O(nome)} está no limite de uso agora. Tente mais tarde."
    if status == 404:
        return "recusado", f"{_O(nome)} não encontrou o modelo escolhido. Confira o nome do modelo."
    if status >= 500:
        return "servidor", f"{_O(nome)} está com problemas agora (erro {status})."
    return "recusado", f"{_O(nome)} recusou o pedido (erro {status}). Confira o nome do modelo."


class ClienteIA:
    """Um cliente para todos os provedores. `config` devolve a seção "ia" do config.json (lida a
    cada pedido). `transporte` troca a rede de verdade por uma falsa (testes)."""

    def __init__(self, config: Callable[[], dict], transporte: httpx.BaseTransport | None = None,
                 relogio: Callable[[], float] = time.monotonic):
        self.config = config
        self.transporte = transporte
        self.relogio = relogio

    def _pedir(self, pid: str, chave: str, modelo: str, mensagens: list[dict], max_tokens: int,
               temperatura: float, tempo_limite: float) -> str:
        """Um pedido a um provedor. Devolve o texto ou levanta Tentativa (como exceção de controle)."""
        corpo = {"model": modelo, "messages": mensagens, "max_tokens": max_tokens, "temperature": temperatura}
        cabecalhos = {"Authorization": f"Bearer {chave}", "Content-Type": "application/json"}
        if pid == "openrouter":
            cabecalhos["X-Title"] = "Xadrez"
        timeout = httpx.Timeout(tempo_limite, connect=min(8.0, tempo_limite))
        with httpx.Client(base_url=PROVEDORES[pid]["base_url"], timeout=timeout, transport=self.transporte) as cliente:
            resposta = cliente.post("/chat/completions", json=corpo, headers=cabecalhos)
        if resposta.status_code != 200:
            raise _Falha(*_mensagem_http(PROVEDORES[pid]["nome"], resposta.status_code), status=resposta.status_code)
        try:
            dados = resposta.json()
            texto = dados["choices"][0]["message"].get("content") or ""
        except (ValueError, KeyError, IndexError, TypeError, AttributeError):
            raise _Falha("vazia", f"{_O(PROVEDORES[pid]['nome'])} mandou uma resposta que o app não entendeu.") from None
        return _limpar_texto(str(texto))

    def conversar(self, mensagens: list[dict], max_tokens: int = 1200, temperatura: float = 0.4,
                  aceitar: Callable[[str], str] | None = None, somente: str | None = None,
                  chave: str | None = None, modelo: str | None = None) -> RespostaIA:
        """Pede a resposta aos provedores, na ordem, até um dar certo.

        `aceitar(texto)` pode ajustar o texto ou levantar RespostaRejeitada (aí tenta o próximo).
        `somente`: só esse provedor (o "Testar conexão"), com `chave`/`modelo` opcionais ainda não salvos.
        """
        ia = normalizar(self.config())
        tentativas: list[Tentativa] = []
        ordem = [somente] if somente else ia["ordem"]
        for pid in ordem:
            nome = PROVEDORES[pid]["nome"]
            chave_usada = chave if (somente and chave) else ia["provedores"][pid]["chave"]
            modelo_usado = modelo if (somente and modelo) else ia["provedores"][pid]["modelo"]
            if not chave_usada:
                tentativas.append(Tentativa(pid, nome, False, "sem_chave", f"{_O(nome)} está sem chave."))
                continue
            inicio = self.relogio()
            try:
                texto = self._pedir(pid, chave_usada, modelo_usado, mensagens, max_tokens, temperatura,
                                    ia["tempo_limite_s"])
                if not texto:
                    raise _Falha("vazia", f"{_O(nome)} respondeu sem texto.")
                if aceitar:
                    texto = aceitar(texto)
            except _Falha as falha:
                tentativas.append(Tentativa(pid, nome, False, falha.motivo, falha.mensagem, self.relogio() - inicio,
                                            falha.status))
            except RespostaRejeitada as erro:
                tentativas.append(Tentativa(pid, nome, False, "rejeitada",
                                            f"A resposta {_do(nome)} foi descartada porque {erro}",
                                            self.relogio() - inicio))
            except httpx.TimeoutException:
                tentativas.append(Tentativa(pid, nome, False, "demora",
                                            f"{_O(nome)} demorou mais de {ia['tempo_limite_s']:g} s para responder.",
                                            self.relogio() - inicio))
            except httpx.TransportError:
                tentativas.append(Tentativa(pid, nome, False, "rede",
                                            f"Não deu para falar com {_o(nome)}. Confira a internet.",
                                            self.relogio() - inicio))
            except Exception as erro:  # nunca derrubar a tela; o log não leva a mensagem (poderia ter dados)
                log.error("IA: erro inesperado com %s (%s)", nome, type(erro).__name__)
                tentativas.append(Tentativa(pid, nome, False, "servidor", f"Algo deu errado ao falar com {_o(nome)}.",
                                            self.relogio() - inicio))
            else:
                segundos = self.relogio() - inicio
                tentativas.append(Tentativa(pid, nome, True, segundos=segundos))
                log.info("IA: %s (%s) respondeu em %.1f s", nome, modelo_usado, segundos)
                return RespostaIA(texto, pid, nome, modelo_usado, tentativas)
            t = tentativas[-1]
            log.warning("IA: %s falhou (%s%s) em %.1f s", nome, t.motivo,
                        f", HTTP {t.status}" if t.status else "", t.segundos)
        raise IAIndisponivel(_resumo_das_falhas(tentativas), tentativas)

    def testar(self, pid: str, chave: str | None = None, modelo: str | None = None) -> dict:
        """"Testar conexão": um pedido bem curto ao provedor. Não grava nada."""
        if pid not in PROVEDORES:
            raise ErroConfigIA("Provedor desconhecido.")
        if chave:
            chave = validar_chave(chave)
        mensagens = [{"role": "user", "content": "Responda apenas com a palavra: ok"}]
        try:
            resposta = self.conversar(mensagens, max_tokens=300, temperatura=0, somente=pid, chave=chave,
                                      modelo=modelo)
        except IAIndisponivel as erro:
            t = erro.tentativas[-1] if erro.tentativas else None
            # Uma resposta sem texto ainda prova que a chave e o modelo funcionam
            if t and t.motivo == "vazia":
                return {"ok": True, "mensagem": f"Conexão com {_o(t.nome)} funcionando."}
            return {"ok": False, "mensagem": t.mensagem if t else erro.mensagem}
        return {"ok": True, "mensagem": f"Conexão com {_o(resposta.nome)} funcionando ({resposta.modelo})."}


class _Falha(Exception):
    def __init__(self, motivo: str, mensagem: str, status: int | None = None):
        super().__init__(mensagem)
        self.motivo = motivo
        self.mensagem = mensagem
        self.status = status


def _resumo_das_falhas(tentativas: list[Tentativa]) -> str:
    if not tentativas or all(t.motivo == "sem_chave" for t in tentativas):
        return "Nenhum provedor de IA tem chave. Cole uma chave em Configurações."
    partes = [t.mensagem for t in tentativas if t.motivo != "sem_chave"]
    return "A IA não respondeu agora. " + " ".join(partes)
