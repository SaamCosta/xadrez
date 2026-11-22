// Painel de chat com o professor (subfase 5.2): perguntas curtas sobre a posição do tabuleiro.
// Usado na revisão (aba "Professor", com o histórico gravado no servidor) e nos treinos (na memória da tela).
//
// criarChat(caixa, opcoes):
//   opcoes.contexto() → { chave, titulo, bloqueio?, escondida? } — a posição mostrada agora. `bloqueio` (texto)
//     desliga o envio (ex.: exercício em andamento); `escondida` = "Tentar de novo" (sugestões sem a resposta).
//   opcoes.perguntar(pergunta, historico, chave) → Promise da resposta do servidor ({ ok, conversa } ou
//     { ok: false, erro, configurar }).
//   opcoes.outras?() → [{ chave, rotulo }] — outras posições com conversa (botões para ir até elas).
//   opcoes.aoIr?(chave) — o jogador clicou numa delas.
// Devolve { atualizar(), carregar(mensagens, chaveDe), definirEstado(estadoIa), conversa(chave) }.
import { enviar, obter } from '../api.js';
import { rotuloOrigem, textoIaHtml } from '../ia-comum.js';
import { avisoDaIa, MAX_PERGUNTA, problemaDaPergunta, sugestoes, textoCitados } from '../chat-comum.js';
import { escaparHtml } from '../revisao-comum.js';

const LINK_CONFIG = '<a href="#/configuracoes">Abrir Configurações</a>';

export function criarChat(caixa, opcoes) {
  caixa.innerHTML = `
    <div class="chat">
      <p class="chat-posicao"></p>
      <div class="chat-mensagens" aria-live="polite"></div>
      <div class="chat-outras" hidden></div>
      <form class="chat-form" autocomplete="off">
        <input type="text" name="pergunta" maxlength="${MAX_PERGUNTA}" placeholder="Pergunte sobre esta posição…"
          aria-label="Pergunta ao professor">
        <button type="submit" class="botao">Enviar</button>
      </form>
    </div>`;
  const elPosicao = caixa.querySelector('.chat-posicao');
  const elMensagens = caixa.querySelector('.chat-mensagens');
  const elOutras = caixa.querySelector('.chat-outras');
  const form = caixa.querySelector('.chat-form');
  const campo = form.querySelector('input');
  const botao = form.querySelector('button');

  const conversas = new Map(); // chave da posição → [{ pergunta, resposta, nome, avisos, citados, origem }]
  const pendentes = new Map(); // chave → a pergunta que está sendo respondida
  const falhas = new Map();    // chave → { texto, configurar }
  let estadoIa = null;

  function conversa(chave) {
    if (!conversas.has(chave)) conversas.set(chave, []);
    return conversas.get(chave);
  }

  function htmlMensagem(m) {
    const avisos = (m.avisos || []).map((a) => `<p class="comentario-ia-aviso">${escaparHtml(a)}</p>`).join('');
    const citados = textoCitados(m.citados);
    return `
      <div class="chat-aluno"><p>${escaparHtml(m.pergunta)}</p></div>
      <div class="chat-professor comentario-ia">
        <p class="comentario-ia-rotulo">${escaparHtml(rotuloOrigem(m))}</p>
        ${textoIaHtml(m.resposta)}
        ${citados ? `<p class="chat-citados">${escaparHtml(citados)}</p>` : ''}${avisos}
      </div>`;
  }

  function htmlFalha(f) {
    return `<p class="comentario-alerta">${escaparHtml(f.texto)}${f.configurar ? ` ${LINK_CONFIG}` : ''}</p>`;
  }

  function atualizar() {
    const ctx = opcoes.contexto();
    if (!ctx) {
      elPosicao.textContent = 'Carregando…';
      elMensagens.innerHTML = '';
      campo.disabled = true;
      botao.disabled = true;
      return;
    }
    elPosicao.textContent = ctx.titulo;
    const lista = conversa(ctx.chave);
    const partes = lista.map(htmlMensagem);
    const pendente = pendentes.get(ctx.chave);
    if (pendente) {
      partes.push(`<div class="chat-aluno"><p>${escaparHtml(pendente)}</p></div>`);
      partes.push('<p class="comentario-suave status-pensando">O professor está olhando a posição com o computador…</p>');
    }
    if (falhas.has(ctx.chave)) partes.push(htmlFalha(falhas.get(ctx.chave)));
    const semIa = avisoDaIa(estadoIa);
    const bloqueio = ctx.bloqueio || semIa;
    if (!lista.length && !pendente) {
      if (bloqueio) {
        partes.push(`<p class="comentario-suave">${escaparHtml(bloqueio)}${semIa && !ctx.bloqueio ? ` ${LINK_CONFIG}` : ''}</p>`);
      } else {
        partes.unshift(`<p class="comentario-suave">Pergunte o que quiser sobre esta posição, com palavras simples
          (pode citar lances: "por que não Cxe5?"). O computador confere os lances antes de o professor responder.</p>
          <div class="chat-sugestoes">${sugestoes(ctx.escondida).map((s) => `<button type="button" class="tema-chip"
            data-sugestao="${escaparHtml(s)}">${escaparHtml(s)}</button>`).join('')}</div>`);
      }
    } else if (bloqueio && !pendente) {
      partes.push(`<p class="comentario-suave">${escaparHtml(bloqueio)}${semIa && !ctx.bloqueio ? ` ${LINK_CONFIG}` : ''}</p>`);
    }
    elMensagens.innerHTML = partes.join('');
    elMensagens.scrollTop = elMensagens.scrollHeight;
    const travado = Boolean(bloqueio || pendente);
    campo.disabled = Boolean(bloqueio);
    botao.disabled = travado;
    campo.placeholder = ctx.escondida ? 'Peça uma pista (sem a resposta)…' : 'Pergunte sobre esta posição…';
    const outras = opcoes.outras?.() ?? [];
    elOutras.hidden = !outras.length;
    elOutras.innerHTML = outras.length ? `<span>Você também perguntou em:</span> ${outras.map((o) =>
      `<button type="button" class="botao-texto" data-ir-chave="${escaparHtml(o.chave)}">${escaparHtml(o.rotulo)}</button>`).join(' ')}` : '';
  }

  async function enviar(texto) {
    const ctx = opcoes.contexto();
    if (!ctx || ctx.bloqueio || avisoDaIa(estadoIa) || pendentes.has(ctx.chave)) return;
    const pergunta = String(texto ?? '').trim().replace(/\s+/g, ' ');
    const problema = problemaDaPergunta(pergunta);
    if (problema) {
      falhas.set(ctx.chave, { texto: problema });
      atualizar();
      return;
    }
    const chave = ctx.chave;
    campo.value = '';
    falhas.delete(chave);
    pendentes.set(chave, pergunta);
    atualizar();
    let r;
    try {
      r = await opcoes.perguntar(pergunta, conversa(chave).map((m) => ({ pergunta: m.pergunta, resposta: m.resposta })), chave);
    } catch (erro) {
      r = { ok: false, erro: erro.message };
    }
    pendentes.delete(chave);
    if (r.ok) conversa(chave).push(r.conversa);
    else {
      falhas.set(chave, { texto: r.erro || 'O professor não respondeu agora.', configurar: Boolean(r.configurar) });
      if (!campo.value) campo.value = pergunta; // para tentar de novo sem digitar
    }
    if (caixa.isConnected) atualizar();
  }

  form.addEventListener('submit', (e) => {
    e.preventDefault();
    enviar(campo.value);
  });
  elMensagens.addEventListener('click', (e) => {
    const s = e.target.closest('[data-sugestao]');
    if (s) enviar(s.dataset.sugestao);
  });
  elOutras.addEventListener('click', (e) => {
    const b = e.target.closest('[data-ir-chave]');
    if (b) opcoes.aoIr?.(b.dataset.irChave);
  });

  return {
    atualizar,
    conversa,
    // A conversa gravada (revisão): `chaveDe(mensagem)` diz a posição de cada uma
    carregar(mensagens, chaveDe) {
      conversas.clear();
      for (const m of mensagens) conversa(chaveDe(m)).push(m);
      atualizar();
    },
    chaves: () => [...conversas.entries()].filter(([, l]) => l.length).map(([c]) => c),
    definirEstado(estado) {
      estadoIa = estado;
      atualizar();
    },
    focar: () => campo.focus(),
  };
}

// Nos treinos: um quadro "💬 Perguntar ao professor" que abre e fecha. Nada é gravado: a conversa vive na
// tela (por posição) e vai junto em cada pergunta. `contexto()` → { fen, titulo, sessao?, abertura?, bloqueio? }
// (null = ainda carregando). O servidor também recusa a pergunta se houver um exercício em andamento.
export function criarChatTreino(elemento, { tipo, contexto }) {
  elemento.innerHTML = `<details class="chat-treino"><summary>💬 Perguntar ao professor</summary>
    <div class="chat-caixa"></div></details>`;
  const detalhes = elemento.querySelector('details');
  const chaveDe = (c) => `${c.sessao ?? c.abertura ?? ''}|${c.fen}`;
  const chat = criarChat(elemento.querySelector('.chat-caixa'), {
    contexto: () => {
      const c = contexto();
      return c && { chave: chaveDe(c), titulo: c.titulo, bloqueio: c.bloqueio };
    },
    perguntar: (pergunta, historico) => {
      const c = contexto();
      return enviarPergunta({ tipo, fen: c.fen, sessao: c.sessao ?? null, abertura: c.abertura ?? null, pergunta,
        historico });
    },
  });
  let estadoCarregado = false;
  detalhes.addEventListener('toggle', async () => {
    chat.atualizar();
    if (detalhes.open) detalhes.scrollIntoView({ block: 'nearest' }); // o painel do treino pode rolar
    if (!detalhes.open || estadoCarregado) return;
    estadoCarregado = true;
    try {
      const config = await obter('/api/config');
      chat.definirEstado({ ligada: config.ia.ligada, com_chave: config.ia.com_chave });
    } catch {
      estadoCarregado = false;
    }
  });
  return {
    // Chamar sempre que a posição ou o estado do exercício mudar (só redesenha com o quadro aberto)
    atualizar: () => { if (detalhes.open) chat.atualizar(); },
  };
}

function enviarPergunta(corpo) {
  return enviar('/api/professor/perguntar', corpo);
}
