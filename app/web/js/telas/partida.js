// Partida contra o computador. O servidor confere cada lance e escolhe o lance do computador;
// a tela só mostra o estado que o servidor devolve (o chess.js aqui serve para os destinos e o histórico).
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar, obter } from '../api.js';
import { abrirModal, haModalAberto } from '../componentes/modal.js';
import { escolherPromocao } from '../componentes/promocao.js';
import { sanParaPt } from '../notacao.js';
import {
  COR_CG, calcularDestinos, desenharLances, novoVisto, teclaDeNavegacao,
} from '../tabuleiro-comum.js';

const COR_LETRA = { brancas: 'w', pretas: 'b' };

function moverUci(jogo, uci) {
  return jogo.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
}

export function montar(raiz, parametros) {
  const id = Number(parametros.get('id'));
  raiz.innerHTML = `
    <section class="partida">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel">
        <h2 class="painel-titulo">Partida</h2>
        <p class="painel-dica painel-info"></p>
        <p class="status" aria-live="polite">Carregando…</p>
        <button type="button" class="botao botao-secundario tentar-de-novo" hidden>Tentar de novo</button>
        <ol class="lances" aria-label="Lances da partida"></ol>
        <div class="navegacao">
          <button type="button" data-ir="inicio" title="Início (Home)" aria-label="Ir para o início">⏮</button>
          <button type="button" data-ir="anterior" title="Lance anterior (←)" aria-label="Lance anterior">◀</button>
          <button type="button" data-ir="proximo" title="Próximo lance (→)" aria-label="Próximo lance">▶</button>
          <button type="button" data-ir="fim" title="Último lance (End)" aria-label="Ir para o último lance">⏭</button>
        </div>
        <div class="acoes acoes-jogo">
          <button type="button" class="botao botao-secundario" data-acao="girar">Girar tabuleiro</button>
          <button type="button" class="botao botao-secundario" data-acao="empate">Oferecer empate</button>
          <button type="button" class="botao botao-secundario botao-perigo" data-acao="desistir">Desistir</button>
        </div>
        <div class="acoes acoes-fim" hidden>
          <a class="botao" href="#/nova-partida">Nova partida</a>
          <button type="button" class="botao botao-secundario" data-acao="revanche">Revanche</button>
          <button type="button" class="botao botao-secundario" data-acao="ver-resultado">Ver resultado</button>
        </div>
      </aside>
    </section>`;

  const elTabuleiro = raiz.querySelector('.tabuleiro');
  const elTitulo = raiz.querySelector('.painel-titulo');
  const elInfo = raiz.querySelector('.painel-info');
  const elStatus = raiz.querySelector('.status');
  const elLances = raiz.querySelector('.lances');
  const elTentar = raiz.querySelector('.tentar-de-novo');
  const elAcoesJogo = raiz.querySelector('.acoes-jogo');
  const elAcoesFim = raiz.querySelector('.acoes-fim');

  let estado = null; // como o servidor vê a partida
  let jogo = new Chess();
  let visto = 0; // quantos lances estão aplicados na posição mostrada
  let esperando = null; // 'jogador' (conferindo o lance), 'computador' (pensando) ou 'empate'
  let falhouComputador = false;
  let escolhendoPromocao = false;
  let desmontado = false;
  let ultimoDoComputador = null;

  const cg = Chessground(elTabuleiro, {
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 250 },
    premovable: { enabled: false },
    draggable: { showGhost: true },
    movable: { free: false, showDests: true, events: { after: aoMover } },
  });

  // ---- Estado vindo do servidor ----------------------------------------------------

  function aplicarEstado(novo) {
    const primeiraVez = estado === null;
    estado = novo;
    jogo = new Chess(estado.fen_inicial);
    for (const lance of estado.lances) moverUci(jogo, lance.uci);
    visto = jogo.history().length;
    if (primeiraVez) {
      cg.set({ orientation: estado.cor_jogador === 'brancas' ? 'white' : 'black' });
      const n = estado.nivel;
      elTitulo.innerHTML = `Nível ${n.numero} · ${n.nome} <small>${n.elo}</small>`;
      elInfo.textContent = `Você joga com as ${estado.cor_jogador} · Modo ${estado.modo}`;
    }
    atualizar();
  }

  async function carregar() {
    try {
      aplicarEstado(await obter(`/api/partidas/${id}`));
    } catch (erro) {
      if (desmontado) return;
      elStatus.textContent = erro.message;
      elStatus.className = 'status status-xeque';
      elAcoesJogo.hidden = true;
      elAcoesFim.hidden = false;
      elAcoesFim.querySelector('[data-acao="revanche"]').hidden = true;
      elAcoesFim.querySelector('[data-acao="ver-resultado"]').hidden = true;
      return;
    }
    await seguir();
  }

  // Depois de cada mudança: mostra o fim ou chama o computador se for a vez dele
  async function seguir() {
    if (desmontado || !estado) return;
    if (estado.fim) return mostrarFim();
    if (!estado.vez_do_jogador) await vezDoComputador();
  }

  async function vezDoComputador() {
    esperando = 'computador';
    falhouComputador = false;
    atualizar();
    try {
      const novo = await enviar(`/api/partidas/${id}/computador`);
      if (desmontado) return;
      ultimoDoComputador = novo.lance_computador;
      esperando = null;
      aplicarEstado(novo);
    } catch (erro) {
      if (desmontado) return;
      esperando = null;
      falhouComputador = true;
      avisar(erro.message, 6000);
      atualizar();
      return;
    }
    if (estado.fim) mostrarFim();
  }

  // ---- Lance do jogador --------------------------------------------------------------

  async function aoMover(origem, destino) {
    const peca = jogo.get(origem);
    let promocao = '';
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return atualizar(); // cancelou: o peão volta para a casa de origem
    }
    const uci = origem + destino + promocao;
    try {
      moverUci(jogo, uci); // mostra o lance na hora; o servidor confirma em seguida
    } catch {
      return atualizar();
    }
    ultimoDoComputador = null;
    visto = jogo.history().length;
    esperando = 'jogador';
    atualizar();
    try {
      const novo = await enviar(`/api/partidas/${id}/lance`, { uci });
      if (desmontado) return;
      esperando = null;
      aplicarEstado(novo);
    } catch (erro) {
      if (desmontado) return;
      esperando = null;
      avisar(erro.message);
      try {
        aplicarEstado(await obter(`/api/partidas/${id}`)); // volta ao que o servidor tem
      } catch { /* o aviso já foi mostrado */ }
      return;
    }
    await seguir();
  }

  // ---- Tela -----------------------------------------------------------------------------

  function textoStatus() {
    if (estado.fim) return { texto: `${estado.fim.titulo} (${estado.fim.motivo})`, classe: 'status-fim' };
    if (esperando === 'computador' || esperando === 'jogador') {
      return { texto: 'O computador está pensando…', classe: 'status-pensando' };
    }
    if (esperando === 'empate') return { texto: 'O computador está pensando na sua oferta de empate…', classe: 'status-pensando' };
    if (falhouComputador) return { texto: 'O computador não conseguiu jogar. Tente de novo.', classe: 'status-xeque' };
    if (!estado.vez_do_jogador) return { texto: 'Vez do computador.', classe: '' };
    const antes = ultimoDoComputador ? `O computador jogou ${sanParaPt(ultimoDoComputador.san)}. ` : '';
    if (jogo.inCheck()) return { texto: `${antes}Xeque! Proteja o seu rei.`, classe: 'status-xeque' };
    return { texto: `${antes}Sua vez.`, classe: '' };
  }

  function atualizar() {
    if (!estado) return;
    const lances = jogo.history({ verbose: true });
    visto = Math.min(visto, lances.length);
    const noFim = visto === lances.length;
    const fen = visto === 0 ? estado.fen_inicial : lances[visto - 1].after;
    const posicao = noFim ? jogo : new Chess(fen);
    const vez = posicao.turn();
    const minhaCor = COR_LETRA[estado.cor_jogador];
    const podeMover = noFim && !estado.fim && !esperando && !falhouComputador && jogo.turn() === minhaCor;

    cg.set({
      fen,
      turnColor: COR_CG[vez],
      lastMove: visto > 0 ? [lances[visto - 1].from, lances[visto - 1].to] : undefined,
      check: posicao.inCheck() ? COR_CG[vez] : false,
      movable: {
        color: podeMover ? COR_CG[minhaCor] : undefined,
        dests: podeMover ? calcularDestinos(jogo) : new Map(),
      },
    });

    if (noFim || esperando === 'computador') {
      const { texto, classe } = textoStatus();
      elStatus.textContent = texto;
      elStatus.className = 'status' + (classe ? ` ${classe}` : '');
    } else {
      elStatus.textContent = `Vendo o lance ${visto} de ${lances.length}. Vá até o último lance (→ ou ⏭) para continuar jogando.`;
      elStatus.className = 'status status-historico';
    }
    elTentar.hidden = !falhouComputador;
    elAcoesJogo.hidden = Boolean(estado.fim);
    elAcoesFim.hidden = !estado.fim;
    for (const botao of elAcoesJogo.querySelectorAll('[data-acao="empate"], [data-acao="desistir"]')) {
      botao.disabled = Boolean(esperando);
    }
    desenharLances(elLances, lances.map((l) => l.san), visto, estado.fim?.resultado);
  }

  function irPara(alvo) {
    visto = novoVisto(alvo, visto, jogo.history().length);
    atualizar();
  }

  // ---- Fim de jogo, empate e desistência -----------------------------------------------

  async function mostrarFim() {
    if (desmontado || haModalAberto()) return;
    const { fim, nivel } = estado;
    const total = Math.ceil(estado.lances.length / 2);
    const escolha = await abrirModal({
      titulo: fim.titulo,
      texto: fim.texto,
      detalhe: `Nível ${nivel.numero} · ${nivel.nome} · ${total} ${total === 1 ? 'lance' : 'lances'} · ${fim.resultado.replace('1/2-1/2', '½-½')}`,
      botoes: [
        { texto: 'Nova partida', valor: 'nova' },
        { texto: 'Revanche', valor: 'revanche', classe: 'botao-secundario' },
        { texto: 'Revisar', valor: 'revisar', classe: 'botao-secundario', desabilitado: true,
          dica: 'A revisão de partidas, com dicas e explicações, chega numa próxima versão.' },
        { texto: 'Ver o tabuleiro', valor: null, classe: 'botao-texto' },
      ],
    });
    if (escolha === 'nova') location.hash = '#/nova-partida';
    if (escolha === 'revanche') revanche();
  }

  async function revanche() {
    try {
      const nova = await enviar('/api/partidas', {
        nivel: estado.nivel.numero,
        cor: estado.cor_jogador === 'brancas' ? 'pretas' : 'brancas',
        modo: estado.modo,
        lembrar: false,
      });
      location.hash = `#/partida?id=${nova.id}`;
    } catch (erro) {
      avisar(erro.message);
    }
  }

  async function oferecerEmpate() {
    esperando = 'empate';
    atualizar();
    try {
      const resposta = await enviar(`/api/partidas/${id}/empate`);
      if (desmontado) return;
      esperando = null;
      aplicarEstado(resposta.estado);
      if (resposta.aceito) mostrarFim();
      else avisar(resposta.mensagem, 5000);
    } catch (erro) {
      if (desmontado) return;
      esperando = null;
      atualizar();
      avisar(erro.message);
    }
  }

  async function desistir() {
    const certeza = await abrirModal({
      titulo: 'Desistir da partida?',
      texto: 'A partida termina agora e conta como derrota.',
      botoes: [
        { texto: 'Continuar jogando', valor: false },
        { texto: 'Desistir', valor: true, classe: 'botao-secundario botao-perigo' },
      ],
    });
    if (!certeza || desmontado) return;
    try {
      aplicarEstado(await enviar(`/api/partidas/${id}/desistir`));
      mostrarFim();
    } catch (erro) {
      avisar(erro.message);
    }
  }

  // ---- Eventos -------------------------------------------------------------------------

  raiz.querySelector('.navegacao').addEventListener('click', (evento) => {
    const botao = evento.target.closest('button[data-ir]');
    if (botao) irPara(botao.dataset.ir);
  });
  elLances.addEventListener('click', (evento) => {
    const botao = evento.target.closest('button[data-ply]');
    if (botao) irPara(botao.dataset.ply);
  });
  elTentar.addEventListener('click', () => vezDoComputador());
  raiz.querySelector('.painel').addEventListener('click', (evento) => {
    const acao = evento.target.closest('button[data-acao]')?.dataset.acao;
    if (!acao || !estado) return;
    if (acao === 'girar') cg.toggleOrientation();
    if (acao === 'empate') oferecerEmpate();
    if (acao === 'desistir') desistir();
    if (acao === 'revanche') revanche();
    if (acao === 'ver-resultado') mostrarFim();
  });

  function aoTeclar(evento) {
    const alvo = escolhendoPromocao || haModalAberto() ? null : teclaDeNavegacao(evento);
    if (alvo) {
      evento.preventDefault();
      irPara(alvo);
    }
  }
  const aoRedimensionar = () => document.body.dispatchEvent(new Event('chessground.resize'));

  document.addEventListener('keydown', aoTeclar);
  window.addEventListener('resize', aoRedimensionar);
  carregar();

  return () => {
    desmontado = true;
    document.removeEventListener('keydown', aoTeclar);
    window.removeEventListener('resize', aoRedimensionar);
    cg.destroy();
  };
}
