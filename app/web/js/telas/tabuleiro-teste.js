// Tabuleiro de teste: os dois lados são jogados à mão. Serve para conferir as regras e a interface.
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { sanParaPt } from '../notacao.js';
import { escolherPromocao } from '../componentes/promocao.js';

const COR_CG = { w: 'white', b: 'black' };
const NOME_COR = { w: 'brancas', b: 'pretas' };

function calcularDestinos(jogo) {
  const destinos = new Map();
  for (const lance of jogo.moves({ verbose: true })) {
    if (!destinos.has(lance.from)) destinos.set(lance.from, []);
    destinos.get(lance.from).push(lance.to);
  }
  return destinos;
}

// Situação da partida na posição final: texto para o jogador e resultado ('1-0', '0-1', '½-½' ou null)
function situacao(jogo) {
  const vez = jogo.turn();
  if (jogo.isCheckmate()) {
    const vencedor = vez === 'w' ? 'pretas' : 'brancas';
    return { texto: `Xeque-mate! As ${vencedor} venceram.`, resultado: vez === 'w' ? '0-1' : '1-0' };
  }
  if (jogo.isStalemate()) {
    return {
      texto: `Afogamento: empate. As ${NOME_COR[vez]} não estão em xeque, mas não têm nenhum lance legal.`,
      resultado: '½-½',
    };
  }
  if (jogo.isInsufficientMaterial()) {
    return { texto: 'Empate: não sobrou material suficiente para dar xeque-mate.', resultado: '½-½' };
  }
  if (jogo.isThreefoldRepetition()) {
    return { texto: 'Empate por repetição: a mesma posição apareceu três vezes.', resultado: '½-½' };
  }
  if (jogo.isDrawByFiftyMoves()) {
    return { texto: 'Empate pela regra dos 50 lances: nenhuma captura nem lance de peão em 50 lances de cada lado.', resultado: '½-½' };
  }
  if (jogo.inCheck()) return { texto: `Xeque! Vez das ${NOME_COR[vez]}.`, resultado: null, xeque: true };
  return { texto: `Vez das ${NOME_COR[vez]}.`, resultado: null };
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="partida">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel">
        <h2>Tabuleiro livre <small>(teste)</small></h2>
        <p class="painel-dica">Você move as peças dos dois lados. Arraste a peça ou clique nela e depois na casa de destino.</p>
        <p class="status" aria-live="polite"></p>
        <ol class="lances" aria-label="Lances da partida"></ol>
        <div class="navegacao">
          <button type="button" data-ir="inicio" title="Início (Home)" aria-label="Ir para o início">⏮</button>
          <button type="button" data-ir="anterior" title="Lance anterior (←)" aria-label="Lance anterior">◀</button>
          <button type="button" data-ir="proximo" title="Próximo lance (→)" aria-label="Próximo lance">▶</button>
          <button type="button" data-ir="fim" title="Último lance (End)" aria-label="Ir para o último lance">⏭</button>
        </div>
        <div class="acoes">
          <button type="button" class="botao botao-secundario" data-acao="girar">Girar tabuleiro</button>
          <button type="button" class="botao botao-secundario" data-acao="reiniciar">Recomeçar</button>
        </div>
      </aside>
    </section>`;

  const elTabuleiro = raiz.querySelector('.tabuleiro');
  const elStatus = raiz.querySelector('.status');
  const elLances = raiz.querySelector('.lances');

  const jogo = new Chess();
  let visto = 0; // quantos lances estão aplicados na posição mostrada
  let escolhendoPromocao = false;

  const cg = Chessground(elTabuleiro, {
    orientation: 'white',
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 200 },
    premovable: { enabled: false },
    draggable: { showGhost: true },
    movable: { free: false, showDests: true, events: { after: aoMover } },
  });

  function historico() {
    return jogo.history({ verbose: true });
  }

  function atualizar() {
    const lances = historico();
    visto = Math.min(visto, lances.length);
    const noFim = visto === lances.length;
    const fen = visto === 0 ? (lances[0]?.before ?? jogo.fen()) : lances[visto - 1].after;
    const posicao = noFim ? jogo : new Chess(fen);
    const sit = situacao(jogo);
    const vez = posicao.turn();
    const podeMover = noFim && !sit.resultado;

    cg.set({
      fen,
      turnColor: COR_CG[vez],
      lastMove: visto > 0 ? [lances[visto - 1].from, lances[visto - 1].to] : undefined,
      check: posicao.inCheck() ? COR_CG[vez] : false,
      movable: { color: podeMover ? COR_CG[vez] : undefined, dests: podeMover ? calcularDestinos(jogo) : new Map() },
    });

    if (noFim) {
      elStatus.textContent = sit.texto;
      elStatus.className = 'status' + (sit.resultado ? ' status-fim' : sit.xeque ? ' status-xeque' : '');
    } else {
      elStatus.textContent = `Vendo o lance ${visto} de ${lances.length}. Vá até o último lance (→ ou ⏭) para continuar jogando.`;
      elStatus.className = 'status status-historico';
    }
    desenharLances(lances, sit.resultado);
  }

  function desenharLances(lances, resultado) {
    elLances.replaceChildren();
    for (let i = 0; i < lances.length; i += 2) {
      const linha = document.createElement('li');
      linha.innerHTML = `<span class="lance-numero">${i / 2 + 1}.</span>`;
      for (const ply of [i, i + 1]) {
        if (ply >= lances.length) break;
        const botao = document.createElement('button');
        botao.type = 'button';
        botao.className = 'lance' + (ply + 1 === visto ? ' lance-atual' : '');
        botao.textContent = sanParaPt(lances[ply].san);
        botao.dataset.ply = ply + 1;
        linha.append(botao);
      }
      elLances.append(linha);
    }
    if (resultado) {
      const fim = document.createElement('li');
      fim.className = 'lances-resultado';
      fim.textContent = resultado;
      elLances.append(fim);
    }
    // No fim, rola até o último lance e o resultado; no histórico, até o lance mostrado
    if (visto === lances.length) elLances.scrollTop = elLances.scrollHeight;
    else elLances.querySelector('.lance-atual')?.scrollIntoView({ block: 'nearest' });
  }

  async function aoMover(origem, destino) {
    const peca = jogo.get(origem);
    let promocao;
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return atualizar(); // cancelou: o peão volta para a casa de origem
    }
    try {
      jogo.move({ from: origem, to: destino, promotion: promocao });
    } catch {
      // Lance recusado pelas regras: desfaz o movimento na tela
    }
    visto = jogo.history().length;
    atualizar(); // sincroniza a tela (en passant, roque e promoção mudam outras casas)
  }

  function irPara(alvo) {
    const total = jogo.history().length;
    const novo = { inicio: 0, anterior: visto - 1, proximo: visto + 1, fim: total }[alvo] ?? Number(alvo);
    visto = Math.max(0, Math.min(total, novo));
    atualizar();
  }

  raiz.querySelector('.navegacao').addEventListener('click', (evento) => {
    const botao = evento.target.closest('button[data-ir]');
    if (botao) irPara(botao.dataset.ir);
  });
  elLances.addEventListener('click', (evento) => {
    const botao = evento.target.closest('button[data-ply]');
    if (botao) irPara(botao.dataset.ply);
  });
  raiz.querySelector('.acoes').addEventListener('click', (evento) => {
    const acao = evento.target.closest('button')?.dataset.acao;
    if (acao === 'girar') cg.toggleOrientation();
    if (acao === 'reiniciar' && (jogo.history().length === 0 || confirm('Começar uma nova partida de teste?'))) {
      jogo.reset();
      visto = 0;
      atualizar();
    }
  });

  function aoTeclar(evento) {
    if (escolhendoPromocao || evento.target.closest?.('input, textarea, select')) return;
    const alvo = { ArrowLeft: 'anterior', ArrowRight: 'proximo', Home: 'inicio', End: 'fim' }[evento.key];
    if (alvo) {
      evento.preventDefault();
      irPara(alvo);
    }
  }
  const aoRedimensionar = () => document.body.dispatchEvent(new Event('chessground.resize'));

  document.addEventListener('keydown', aoTeclar);
  window.addEventListener('resize', aoRedimensionar);
  atualizar();

  return () => {
    document.removeEventListener('keydown', aoTeclar);
    window.removeEventListener('resize', aoRedimensionar);
    cg.destroy();
  };
}
