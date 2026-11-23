// Tela de resolver um puzzle (3.2): #/puzzle?modo=nivel | modo=tema&tema=fork | modo=revisao.
// O tabuleiro mostra a posição de antes, anima o lance do adversário e o jogador acha a sequência.
// O servidor confere cada lance (a tela não conhece a solução): lance errado mostra "não é esse" e a
// peça volta; "Dica" destaca a peça a mover; "Ver solução" mostra os lances. No fim: o resultado, a
// mudança do rating, os temas, a revisão e "Analisar a posição" (tabuleiro livre com o puzzle).
// Subfase 5.2: "Perguntar ao professor" sobre a posição mostrada, só depois de o puzzle terminar.
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar, obter } from '../api.js';
import { criarChatTreino } from '../componentes/chat-professor.js';
import { escolherPromocao } from '../componentes/promocao.js';
import { sanParaPt } from '../notacao.js';
import {
  TITULOS_MODO, pecaComArtigo, textoDiferenca, textoHoje, textoRating, textoRevisaoDoFim, textoSequencia,
  tituloDoFim, urlAnalise,
} from '../puzzles-comum.js';
import { escaparHtml, textoLinha } from '../revisao-comum.js';
import {
  COR_CG, calcularDestinos, desenharLances, novoVisto, teclaDeNavegacao,
} from '../tabuleiro-comum.js';

const COR_LETRA = { brancas: 'w', pretas: 'b' };
const PAUSA_ADVERSARIO_MS = 600; // antes de animar o lance do adversário
const PAUSA_RESPOSTA_MS = 350;   // antes da resposta do adversário a um lance certo
const PAUSA_SOLUCAO_MS = 800;    // entre os lances de "Ver solução"
const VOLTA_MS = 700;            // tempo que um lance errado fica no tabuleiro antes de voltar

function moverUci(jogo, uci) {
  return jogo.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
}

const esperar = (ms) => new Promise((resolver) => { setTimeout(resolver, ms); });

export function montar(raiz, parametros) {
  const modo = ['nivel', 'tema', 'revisao'].includes(parametros.get('modo')) ? parametros.get('modo') : 'nivel';
  const tema = parametros.get('tema');
  raiz.innerHTML = `
    <section class="partida tela-puzzle">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel painel-puzzle">
        <h2 class="painel-titulo">${TITULOS_MODO[modo]}</h2>
        <div class="placar placar-compacto" hidden></div>
        <p class="status" aria-live="polite">Escolhendo um puzzle…</p>
        <div class="comentario" aria-live="polite"></div>
        <ol class="lances" aria-label="Lances do puzzle"></ol>
        <div class="navegacao" hidden>
          <button type="button" data-ir="inicio" title="Início (Home)" aria-label="Ir para o início">⏮</button>
          <button type="button" data-ir="anterior" title="Lance anterior (←)" aria-label="Lance anterior">◀</button>
          <button type="button" data-ir="proximo" title="Próximo lance (→)" aria-label="Próximo lance">▶</button>
          <button type="button" data-ir="fim" title="Último lance (End)" aria-label="Ir para o último lance">⏭</button>
        </div>
        <div class="acoes acoes-puzzle">
          <button type="button" class="botao botao-secundario" data-acao="dica" disabled title="Destaca a peça que deve se mover. Conta como erro.">Dica</button>
          <button type="button" class="botao botao-secundario" data-acao="solucao" disabled title="Mostra a solução. Conta como erro.">Ver solução</button>
        </div>
        <div class="acoes acoes-fim-puzzle" hidden>
          <button type="button" class="botao" data-acao="proximo">Próximo puzzle</button>
          <a class="botao botao-secundario" data-acao="analisar" href="#/analise">Analisar a posição</a>
          <a class="botao botao-texto" href="#/puzzles">Voltar aos puzzles</a>
        </div>
        <div class="chat-lugar"></div>
      </aside>
    </section>`;

  const elTabuleiro = raiz.querySelector('.tabuleiro');
  const elTitulo = raiz.querySelector('.painel-titulo');
  const elPlacar = raiz.querySelector('.placar');
  const elStatus = raiz.querySelector('.status');
  const elComentario = raiz.querySelector('.comentario');
  const elLances = raiz.querySelector('.lances');
  const elNavegacao = raiz.querySelector('.navegacao');
  const botoes = Object.fromEntries([...raiz.querySelectorAll('[data-acao]')].map((b) => [b.dataset.acao, b]));
  const acoesResolver = raiz.querySelector('.acoes-puzzle');
  const acoesFim = raiz.querySelector('.acoes-fim-puzzle');

  let p = null;         // o puzzle aberto (resposta de /api/puzzles/proximo)
  let jogo = null;      // a posição aceita (chess.js), a partir de fen_antes
  let estado = 'carregando'; // carregando | animando | pensando | conferindo | fim
  let errou = false;    // já errou (ou pediu dica): o puzzle conta como erro
  let dicaCasa = null;
  let alternativo = false; // achou outro caminho para o mate (aceito pelo Stockfish)
  let visto = 0;        // no fim, a posição mostrada (quantos lances desde fen_antes)
  let desmontado = false;
  let escolhendoPromocao = false;

  const cg = Chessground(elTabuleiro, {
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 250 },
    premovable: { enabled: false },
    drawable: { enabled: true },
    movable: { free: false, showDests: true, events: { after: aoMover } },
  });

  const minhaCor = () => COR_LETRA[p.puzzle.cor];
  const chat = criarChatTreino(raiz.querySelector('.chat-lugar'), {
    tipo: 'puzzle',
    contexto: () => {
      if (!p || !jogo) return null;
      const lances = historico();
      const ver = estado === 'fim' ? visto : lances.length;
      const fen = ver === 0 ? p.puzzle.fen_antes : lances[ver - 1].after;
      if (estado !== 'fim') {
        return { fen, sessao: p.tentativa, titulo: 'Puzzle em andamento.',
          bloqueio: 'Termine o puzzle primeiro (ou veja a solução): depois, o professor explica a posição.' };
      }
      return { fen, sessao: p.tentativa, titulo: ver === lances.length ? 'Sobre a posição final do puzzle.'
        : `Sobre a posição depois de ${ver} lance${ver === 1 ? '' : 's'} do puzzle (use ← → para mudar).` };
    },
  });
  const historico = () => jogo.history({ verbose: true });

  // ---- Desenho ---------------------------------------------------------------------------

  function desenharPlacar(painel) {
    if (!painel) return;
    elPlacar.hidden = false;
    elPlacar.innerHTML = `
      <span title="Rating de puzzles"><small>Rating</small> <strong>${textoRating(painel.rating)}</strong></span>
      <span><small>Hoje</small> <strong>${textoHoje(painel.hoje)}</strong></span>
      <span title="${textoSequencia(painel.sequencia)}"><small>Sequência</small> <strong>${painel.sequencia.dias} ${painel.sequencia.dias === 1 ? 'dia' : 'dias'}</strong></span>`;
  }

  // Mostra a posição aceita (ou, no fim, a do lance escolhido na lista)
  function desenharTabuleiro() {
    const lances = historico();
    const ver = estado === 'fim' ? visto : lances.length;
    const fen = ver === 0 ? p.puzzle.fen_antes : lances[ver - 1].after;
    const posicao = new Chess(fen);
    const ultimo = lances[ver - 1];
    const podeMover = estado === 'pensando';
    cg.set({
      fen,
      turnColor: COR_CG[posicao.turn()],
      lastMove: ultimo ? [ultimo.from, ultimo.to] : undefined,
      check: posicao.inCheck() ? COR_CG[posicao.turn()] : false,
      movable: { color: podeMover ? COR_CG[minhaCor()] : undefined, dests: podeMover ? calcularDestinos(jogo) : new Map() },
    });
    cg.setAutoShapes(dicaCasa && estado !== 'fim' ? [{ orig: dicaCasa, brush: 'green' }] : []);
    desenharLances(elLances, lances.map((l) => l.san), ver, null, { fenInicial: p.puzzle.fen_antes });
    botoes.dica.disabled = !podeMover;
    botoes.solucao.disabled = !podeMover;
    chat.atualizar();
  }

  function status(texto, classe = '') {
    elStatus.textContent = texto;
    elStatus.className = `status ${classe}`.trim();
  }

  function comentario(html, classe) {
    elComentario.innerHTML = html ? `<p class="${classe}">${html}</p>` : '';
  }

  function textoDaVez() {
    return `Sua vez: ache o melhor lance para as ${p.puzzle.cor}.`;
  }

  // ---- Fluxo ------------------------------------------------------------------------------

  async function carregar() {
    estado = 'carregando';
    errou = false;
    dicaCasa = null;
    alternativo = false;
    acoesFim.hidden = true;
    acoesResolver.hidden = false;
    elNavegacao.hidden = true;
    comentario('');
    status('Escolhendo um puzzle…');
    try {
      p = await enviar('/api/puzzles/proximo', { modo, tema });
    } catch (erro) {
      if (desmontado) return;
      status(erro.message, 'status-fim');
      acoesResolver.hidden = true;
      elComentario.innerHTML = `<p><a class="botao botao-secundario" href="#/puzzles">Voltar aos puzzles</a></p>`;
      return;
    }
    if (desmontado) return;
    if (p.tema) elTitulo.textContent = `Por tema: ${p.tema.nome}`;
    jogo = new Chess(p.puzzle.fen_antes);
    cg.set({ orientation: COR_CG[minhaCor()] });
    estado = 'animando';
    status(`Você joga com as ${p.puzzle.cor}. Veja o lance do adversário…`);
    if (!p.primeira) comentario('Você já viu este puzzle: ele não muda o rating.', 'comentario-suave');
    desenharTabuleiro();
    await esperar(PAUSA_ADVERSARIO_MS);
    if (desmontado) return;
    moverUci(jogo, p.puzzle.lance_adversario);
    estado = 'pensando';
    status(textoDaVez());
    desenharTabuleiro();
  }

  async function aoMover(origem, destino) {
    if (estado !== 'pensando') return;
    const peca = jogo.get(origem);
    let promocao = '';
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return desenharTabuleiro();
    }
    const uci = origem + destino + promocao;
    const tentativa = new Chess(jogo.fen());
    try {
      moverUci(tentativa, uci);
    } catch {
      return desenharTabuleiro();
    }
    estado = 'conferindo';
    status('Conferindo…', 'status-pensando');
    // Mostra o lance tentado enquanto o servidor confere
    cg.set({ fen: tentativa.fen(), lastMove: [origem, destino], movable: { color: undefined, dests: new Map() } });
    botoes.dica.disabled = true;
    botoes.solucao.disabled = true;
    let r;
    try {
      r = await enviar(`/api/puzzles/tentativas/${p.tentativa}/lance`, { uci });
    } catch (erro) {
      if (desmontado) return;
      avisar(erro.message);
      estado = 'pensando';
      status(textoDaVez());
      return desenharTabuleiro();
    }
    if (desmontado) return;
    if (!r.certo) {
      const primeiro = !errou;
      errou = true;
      status('Não é esse. Tente de novo.', 'status-xeque');
      comentario(primeiro ? `<strong>${sanParaPt(r.san)}</strong> não é o lance do puzzle. Agora ele já conta como erro, mas você pode continuar tentando.`
        : `<strong>${sanParaPt(r.san)}</strong> também não é. Tente outro, peça uma dica ou veja a solução.`, 'comentario-alerta');
      await esperar(VOLTA_MS);
      if (desmontado) return;
      estado = 'pensando';
      return desenharTabuleiro();
    }
    moverUci(jogo, r.uci);
    dicaCasa = null;
    alternativo ||= Boolean(r.alternativo);
    if (r.terminou) return mostrarFim(r.fim);
    estado = 'animando';
    status(r.alternativo ? 'Outro caminho que também leva ao mate. Continue!' : 'Certo! Continue.', 'status-fim');
    comentario('');
    desenharTabuleiro();
    await esperar(PAUSA_RESPOSTA_MS);
    if (desmontado) return;
    moverUci(jogo, r.resposta.uci);
    estado = 'pensando';
    const caminho = r.alternativo ? 'Outro caminho que também leva ao mate! ' : '';
    status(`${caminho}O adversário respondeu ${sanParaPt(r.resposta.san)}. ${textoDaVez()}`);
    desenharTabuleiro();
  }

  async function pedirDica() {
    if (estado !== 'pensando') return;
    botoes.dica.disabled = true;
    try {
      const r = await enviar(`/api/puzzles/tentativas/${p.tentativa}/dica`);
      if (desmontado) return;
      errou = true;
      dicaCasa = r.casa;
      status(textoDaVez());
      comentario(`Mova ${pecaComArtigo(r.peca)} destacada (casa ${r.casa}). A dica conta como erro.`, 'comentario-motivo');
    } catch (erro) {
      avisar(erro.message);
    }
    if (!desmontado) desenharTabuleiro();
  }

  async function verSolucao() {
    if (estado !== 'pensando') return;
    estado = 'animando';
    desenharTabuleiro();
    let r;
    try {
      r = await enviar(`/api/puzzles/tentativas/${p.tentativa}/solucao`);
    } catch (erro) {
      avisar(erro.message);
      estado = 'pensando';
      return desenharTabuleiro();
    }
    if (desmontado) return;
    dicaCasa = null;
    if (r.reiniciar) {
      // O jogador estava num caminho alternativo: a solução do puzzle recomeça do início
      jogo = new Chess(p.puzzle.fen_antes);
      moverUci(jogo, p.puzzle.lance_adversario);
    }
    status('A solução:', '');
    comentario('');
    desenharTabuleiro();
    for (const lance of r.lances) {
      await esperar(PAUSA_SOLUCAO_MS);
      if (desmontado) return;
      moverUci(jogo, lance.uci);
      desenharTabuleiro();
    }
    await esperar(300);
    if (!desmontado) mostrarFim(r.fim);
  }

  function mostrarFim(fim) {
    estado = 'fim';
    visto = historico().length;
    acoesResolver.hidden = true;
    acoesFim.hidden = false;
    elNavegacao.hidden = false;
    botoes.analisar.href = urlAnalise(fim.puzzle);
    status(tituloDoFim(fim), fim.acertou ? 'status-fim' : 'status-historico');
    const partes = [];
    if (fim.rating) {
      const classe = fim.rating.diferenca >= 0 ? 'ok' : 'falha';
      partes.push(`<p>Rating de puzzles: ${fim.rating.antes} → <strong>${fim.rating.depois}</strong> <strong class="${classe}">(${textoDiferenca(fim.rating.diferenca)})</strong></p>`);
    } else {
      partes.push('<p class="comentario-suave">Este puzzle não mudou o rating: você já o tinha visto.</p>');
    }
    const revisao = textoRevisaoDoFim(fim.revisao, fim.acertou, fim.painel.data);
    if (revisao) partes.push(`<p class="comentario-suave">${revisao}</p>`);
    const temas = fim.puzzle.temas.filter((t) => !t.descritivo);
    const outros = fim.puzzle.temas.filter((t) => t.descritivo);
    if (temas.length) {
      partes.push(`<div class="puzzle-temas"><span>Tema:</span> ${temas.map((t) => `<span class="tema-chip" title="${escaparHtml(t.descricao)}">${escaparHtml(t.nome)}</span>`).join(' ')}</div>`);
      const principal = temas[0]; // o servidor manda o mais importante primeiro
      partes.push(`<p class="comentario-motivo">${escaparHtml(principal.nome)}: ${escaparHtml(principal.descricao)}</p>`);
    }
    const detalhes = [`puzzle de rating ${fim.puzzle.rating}`, ...outros.map((t) => t.nome.toLowerCase())];
    partes.push(`<p class="comentario-suave">${detalhes.join(' · ')}</p>`);
    if (alternativo && !fim.viu_solucao) {
      partes.push('<p class="comentario-ok">Você achou outro caminho para o mate, e ele também vale!</p>');
    }
    partes.push(`<p class="comentario-linha"><span>Solução${alternativo && !fim.viu_solucao ? ' do puzzle' : ''}:</span> ${textoLinha(fim.puzzle.solucao_san.join(' '), fim.puzzle.fen)}</p>`);
    elComentario.innerHTML = partes.join('');
    desenharPlacar(fim.painel);
    desenharTabuleiro();
  }

  function irPara(alvo) {
    if (estado !== 'fim') return;
    visto = novoVisto(alvo, visto, historico().length);
    desenharTabuleiro();
  }

  // ---- Eventos -----------------------------------------------------------------------------

  raiz.querySelector('.painel-puzzle').addEventListener('click', (e) => {
    const ir = e.target.closest('button[data-ir]');
    if (ir) return irPara(ir.dataset.ir);
    const lance = e.target.closest('button[data-ply]');
    if (lance) return irPara(lance.dataset.ply);
    const acao = e.target.closest('button[data-acao]')?.dataset.acao;
    if (acao === 'dica') pedirDica();
    if (acao === 'solucao') verSolucao();
    if (acao === 'proximo') carregar();
  });

  function aoTeclar(evento) {
    if (escolhendoPromocao || estado !== 'fim') return;
    // Enter no fim = "Próximo puzzle" (como o Continuar das lições), a não ser num botão ou no chat
    if (evento.key === 'Enter' && !['BUTTON', 'A', 'INPUT', 'TEXTAREA', 'SELECT'].includes(evento.target.tagName)) {
      evento.preventDefault();
      carregar();
      return;
    }
    const alvo = teclaDeNavegacao(evento);
    if (alvo) {
      evento.preventDefault();
      irPara(alvo);
    }
  }
  const aoRedimensionar = () => document.body.dispatchEvent(new Event('chessground.resize'));
  document.addEventListener('keydown', aoTeclar);
  window.addEventListener('resize', aoRedimensionar);

  obter('/api/puzzles/painel').then((painel) => { if (!desmontado) desenharPlacar(painel); }).catch(() => {});
  carregar();

  return () => {
    desmontado = true;
    document.removeEventListener('keydown', aoTeclar);
    window.removeEventListener('resize', aoRedimensionar);
    cg.destroy();
  };
}
