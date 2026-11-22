// Tela de treino de um final (4.4): #/final?id=dama-e-rei. O servidor sorteia uma das posições do final e
// é a autoridade: cada lance vai para ele, que responde com o lance do Stockfish (força máxima) e diz se o
// objetivo foi cumprido ou se a tentativa falhou (afogou, perdeu a peça, estourou o limite, posição perdida).
// Dica em degraus: as frases da técnica e, depois, a seta do computador (que não conta para o "dominado").
// Subfase 5.2: "Perguntar ao professor" sobre a posição, só depois de a tentativa terminar.
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar } from '../api.js';
import { criarChatTreino } from '../componentes/chat-professor.js';
import { escolherPromocao } from '../componentes/promocao.js';
import {
  REGRA_ESTRELAS_FINAL, rotuloDica, textoContagemFinal, textoObjetivoFinal, textoProgressoFinal, textoResultado,
} from '../finais-comum.js';
import { comArtigo, textoCurto, textoEstrelas, textoParaHtml } from '../licoes-comum.js';
import { sanParaPt } from '../notacao.js';
import { escaparHtml } from '../revisao-comum.js';
import { COR_CG, calcularDestinos, desenharLances } from '../tabuleiro-comum.js';

const COR_LETRA = { brancas: 'w', pretas: 'b' };
const RESPOSTA_MS = 450;   // pausa antes de mostrar a resposta do computador

const esperar = (ms) => new Promise((resolver) => { setTimeout(resolver, ms); });

function moverUci(jogo, uci) {
  return jogo.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
}

export function montar(raiz, parametros) {
  const finalId = parametros.get('id') || '';
  raiz.innerHTML = `
    <section class="partida tela-licao tela-final">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel painel-licao">
        <div class="licao-cabecalho">
          <p class="licao-modulo">Treino de finais</p>
          <h2 class="painel-titulo">Carregando o final…</h2>
          <p class="final-andamento"></p>
        </div>
        <p class="jogo-objetivo" hidden></p>
        <details class="final-tecnica">
          <summary>A técnica</summary>
          <div class="passo-texto"></div>
          <p class="final-licoes" hidden></p>
        </details>
        <div class="retorno" aria-live="polite"></div>
        <div class="final-fim" hidden></div>
        <ol class="lances lances-final" aria-label="Lances"></ol>
        <div class="acoes acoes-licao acoes-final">
          <button type="button" class="botao botao-secundario" data-acao="dica" hidden>Dica</button>
          <button type="button" class="botao botao-secundario" data-acao="mesma" hidden title="Se você já jogou algum lance, a tentativa conta como falha.">Recomeçar esta posição</button>
          <button type="button" class="botao botao-secundario" data-acao="outra" hidden title="Se você já jogou algum lance, a tentativa conta como falha.">Outra posição</button>
        </div>
        <div class="chat-lugar"></div>
        <p class="licao-rodape"><a class="botao-texto" href="#/finais">Voltar aos finais</a></p>
      </aside>
    </section>`;

  const $ = (seletor) => raiz.querySelector(seletor);
  const elTabuleiro = $('.tabuleiro');
  const el = {
    titulo: $('.painel-titulo'), andamento: $('.final-andamento'), objetivo: $('.jogo-objetivo'),
    tecnica: $('.final-tecnica'), texto: $('.final-tecnica .passo-texto'), licoes: $('.final-licoes'),
    retorno: $('.retorno'), fim: $('.final-fim'), lances: $('.lances-final'), acoes: $('.acoes-final'),
  };
  const botoes = Object.fromEntries([...raiz.querySelectorAll('[data-acao]')].map((b) => [b.dataset.acao, b]));

  let final = null;     // o final (público): título, objetivo, explicação…
  let progresso = null; // o progresso do jogador neste final
  let estado = null;    // o estado da tentativa no servidor
  let jogo = null;      // a posição aceita
  let ocupado = false;
  let dicaMarcas = [];
  let desmontado = false;
  let escolhendoPromocao = false;

  const cg = Chessground(elTabuleiro, {
    fen: '8/8/8/8/8/8/8/8',   // vazio até o servidor sortear a posição
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 250 },
    premovable: { enabled: false },
    drawable: { enabled: true },
    movable: { free: false, showDests: true, events: { after: aoMover } },
  });

  const minhaCor = () => COR_LETRA[estado.cor];
  const jogando = () => estado && !estado.terminou;
  const chat = criarChatTreino(raiz.querySelector('.chat-lugar'), {
    tipo: 'final',
    contexto: () => {
      if (!estado || !jogo) return null;
      return { fen: jogo.fen(), sessao: estado.sessao, titulo: 'Sobre a posição do tabuleiro.',
        bloqueio: estado.terminou ? null : 'Termine a tentativa primeiro: durante o treino, o professor não ajuda (seria entregar a técnica pronta).' };
    },
  });

  // ---- Desenho -----------------------------------------------------------------------------------

  function retorno(html, classe = '') {
    el.retorno.innerHTML = html ? `<p class="${classe}">${html}</p>` : '';
  }

  function desenharJogo() {
    const historico = jogo.history({ verbose: true });
    const ultimo = historico.at(-1);
    const podeMover = jogando() && !ocupado && jogo.turn() === minhaCor() && !jogo.isGameOver();
    cg.set({
      fen: jogo.fen(),
      turnColor: COR_CG[jogo.turn()],
      lastMove: ultimo ? [ultimo.from, ultimo.to] : undefined,
      check: jogo.inCheck() ? COR_CG[jogo.turn()] : false,
      movable: { color: podeMover ? COR_CG[minhaCor()] : undefined, dests: podeMover ? calcularDestinos(jogo) : new Map() },
    });
    cg.setAutoShapes(dicaMarcas);
    if (estado.sans.length) desenharLances(el.lances, estado.sans, estado.sans.length, '', { fenInicial: estado.fen_inicial });
    else el.lances.replaceChildren();
    chat.atualizar();
  }

  function desenharCabecalho() {
    el.andamento.innerHTML = `<span class="licao-estrelas" title="${REGRA_ESTRELAS_FINAL}">${textoEstrelas(progresso.estrelas)}</span> ${textoProgressoFinal(progresso)}`;
    const contagem = textoContagemFinal(estado.jogo);
    el.objetivo.hidden = false;
    el.objetivo.innerHTML = `<strong>Objetivo:</strong> ${textoObjetivoFinal(final.objetivo)} <span class="jogo-contagem">${contagem} · posição ${estado.posicao} de ${estado.posicoes} · você joga com as ${estado.cor}</span>`;
  }

  function atualizarBotoes() {
    botoes.dica.hidden = !jogando();
    botoes.dica.disabled = ocupado;
    botoes.dica.textContent = rotuloDica(estado.proxima_dica);
    botoes.mesma.hidden = false;
    botoes.outra.hidden = estado.posicoes < 2;
    botoes.mesma.disabled = ocupado;
    botoes.outra.disabled = ocupado;
    botoes.mesma.textContent = estado.terminou ? 'Tentar de novo' : 'Recomeçar esta posição';
    botoes.mesma.className = `botao${estado.terminou && estado.jogo.situacao === 'falhou' ? '' : ' botao-secundario'}`;
    botoes.outra.className = `botao${estado.terminou && estado.jogo.situacao === 'cumpriu' ? '' : ' botao-secundario'}`;
    desenharCabecalho();
  }

  function mostrarFim() {
    const r = estado.resultado;
    if (!estado.terminou) {
      el.fim.hidden = true;
      return;
    }
    const cumpriu = estado.jogo.situacao === 'cumpriu';
    el.fim.hidden = false;
    el.fim.innerHTML = `
      <h3>${cumpriu ? 'Objetivo cumprido!' : 'Não foi desta vez'}</h3>
      ${cumpriu ? `<p class="fim-estrelas" title="${REGRA_ESTRELAS_FINAL}">${textoEstrelas(r?.estrelas)}</p>` : ''}
      <p class="${r?.dominou_agora ? 'comentario-ok' : 'comentario-suave'}">${escaparHtml(textoResultado(r))}</p>
      <p class="comentario-suave">${cumpriu ? 'Treine outra posição deste final.' : 'Leia a técnica (acima), tente de novo a mesma posição ou peça uma dica.'}</p>`;
  }

  // ---- Lances --------------------------------------------------------------------------------------

  async function aoMover(origem, destino) {
    if (ocupado || !jogando()) return;
    const peca = jogo.get(origem);
    let promocao = '';
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return desenharJogo();
    }
    const uci = origem + destino + promocao;
    const tentativa = new Chess(jogo.fen());
    try {
      moverUci(tentativa, uci);
    } catch {
      return desenharJogo();
    }
    ocupado = true;
    dicaMarcas = [];
    cg.set({ fen: tentativa.fen(), lastMove: [origem, destino], movable: { color: undefined, dests: new Map() } });
    cg.setAutoShapes([]);
    atualizarBotoes();
    retorno('O computador está pensando…', 'comentario-suave status-pensando');
    let r;
    try {
      r = await enviar(`/api/finais/sessoes/${estado.sessao}/lance`, { uci });
    } catch (erro) {
      if (desmontado) return;
      avisar(erro.message);
      ocupado = false;
      retorno('');
      desenharJogo();
      return atualizarBotoes();
    }
    if (desmontado) return;
    moverUci(jogo, r.uci);
    if (r.resposta) {
      cg.set({ fen: jogo.fen(), lastMove: [r.uci.slice(0, 2), r.uci.slice(2, 4)] });
      await esperar(RESPOSTA_MS);
      if (desmontado) return;
      moverUci(jogo, r.resposta.uci);
    }
    estado = r.estado;
    if (estado.resultado) progresso = { ...progresso, ...resumoDoResultado(estado.resultado) };
    ocupado = false;
    const resposta = r.resposta ? `O computador jogou <strong>${sanParaPt(r.resposta.san)}</strong>. ` : '';
    if (r.situacao === 'cumpriu') retorno(`${resposta}${textoCurto(r.mensagem)}`, 'comentario-ok');
    else if (r.situacao === 'falhou') retorno(`${resposta}${textoCurto(r.mensagem)}`, 'comentario-alerta');
    else retorno(`${resposta}Sua vez.`);
    desenharJogo();
    atualizarBotoes();
    mostrarFim();
    if (estado.terminou) {
      el.tecnica.open = false;   // o resultado e os botões ficam à vista
      el.fim.scrollIntoView?.({ block: 'nearest' });
    }
  }

  // O progresso na tela depois de uma tentativa (o mesmo formato da lista)
  function resumoDoResultado(r) {
    return { status: r.status, estrelas: r.estrelas, sucessos_seguidos: r.sucessos_seguidos, para_dominar: r.para_dominar };
  }

  // ---- Dica ------------------------------------------------------------------------------------------

  async function pedirDica() {
    if (ocupado || !jogando()) return;
    ocupado = true;
    atualizarBotoes();
    let r;
    try {
      r = await enviar(`/api/finais/sessoes/${estado.sessao}/dica`);
    } catch (erro) {
      if (desmontado) return;
      avisar(erro.message);
      ocupado = false;
      return atualizarBotoes();
    }
    if (desmontado) return;
    ocupado = false;
    estado = r.estado;
    if (r.tipo === 'texto') {
      retorno(`💡 ${textoCurto(r.texto)}`, 'comentario-motivo');
    } else {
      dicaMarcas = [{ orig: r.de, dest: r.para, brush: 'green' }];
      retorno(`💡 O computador jogaria ${comArtigo(r.peca)} de ${r.de} para ${r.para} (seta verde). Com a seta, este sucesso não conta para o "dominado".`, 'comentario-motivo');
    }
    desenharJogo();
    atualizarBotoes();
  }

  // ---- Abrir (primeira vez, mesma posição ou outra) ----------------------------------------------------

  async function abrir(pedido = {}) {
    if (ocupado) return;
    ocupado = true;
    if (estado) atualizarBotoes();
    let r;
    try {
      r = await enviar(`/api/finais/${encodeURIComponent(finalId)}/abrir`, pedido);
    } catch (erro) {
      if (desmontado) return;
      ocupado = false;
      if (!estado) {
        el.titulo.textContent = 'Não foi possível abrir o final';
        retorno(escaparHtml(erro.message), 'comentario-alerta');
        el.acoes.hidden = true;
        el.tecnica.hidden = true;
        return;
      }
      avisar(erro.message);
      return atualizarBotoes();
    }
    if (desmontado) return;
    const primeira = !final;
    ({ final, progresso, estado } = r);
    ocupado = false;
    dicaMarcas = [];
    jogo = new Chess(estado.fen);
    if (primeira) {
      el.titulo.textContent = final.titulo;
      el.texto.innerHTML = textoParaHtml(final.explicacao);
      el.tecnica.open = progresso.status !== 'dominado' && progresso.tentativas <= 1;
      if (final.licoes.length) {
        el.licoes.hidden = false;
        el.licoes.innerHTML = `Para rever antes: ${final.licoes.map((l) => `<a href="#/licao?id=${encodeURIComponent(l.id)}">${escaparHtml(l.titulo)}</a>`).join(', ')}.`;
      }
    }
    cg.set({ orientation: COR_CG[minhaCor()] });
    if (r.aviso) retorno(escaparHtml(r.aviso), 'comentario-alerta');
    else if (r.continuando) retorno(`Continuando de onde você parou (posição ${estado.posicao} de ${estado.posicoes}, com as ${estado.cor}). Sua vez.`, 'comentario-suave');
    else retorno(pedido.mesma_de ? 'A mesma posição, do começo. Sua vez.' : `Posição ${estado.posicao} de ${estado.posicoes}. Você joga com as ${estado.cor}; o computador responde a cada lance.`, 'comentario-suave');
    desenharJogo();
    atualizarBotoes();
    mostrarFim();
  }

  // ---- Eventos ---------------------------------------------------------------------------------------------

  raiz.querySelector('.painel-licao').addEventListener('click', (e) => {
    const acao = e.target.closest('[data-acao]')?.dataset.acao;
    if (acao === 'dica') pedirDica();
    if (acao === 'mesma') abrir({ mesma_de: estado.sessao });
    if (acao === 'outra') abrir({ anterior: estado.sessao });
  });

  function aoTeclar(evento) {
    if (escolhendoPromocao || !estado || evento.target.closest?.('input, textarea, select, summary')) return;
    if (evento.key === 'Enter' && estado.terminou && evento.target.tagName !== 'BUTTON' && evento.target.tagName !== 'A') {
      evento.preventDefault();
      abrir(estado.jogo.situacao === 'falhou' ? { mesma_de: estado.sessao } : { anterior: estado.sessao });
    }
  }
  const aoRedimensionar = () => document.body.dispatchEvent(new Event('chessground.resize'));
  document.addEventListener('keydown', aoTeclar);
  window.addEventListener('resize', aoRedimensionar);

  abrir();

  return () => {
    desmontado = true;
    document.removeEventListener('keydown', aoTeclar);
    window.removeEventListener('resize', aoRedimensionar);
    cg.destroy();
  };
}
