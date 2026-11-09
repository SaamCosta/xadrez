// Tabuleiro de teste: os dois lados são jogados à mão. Serve para conferir as regras e a interface.
// Também é o "Analisar a posição" dos puzzles (3.2): #/teste?fen=…&lances=e2e4,e7e5&cor=pretas&ver=1
// abre numa posição, com os lances já carregados (dá para andar por eles), girado para a cor e mostrando
// o lance `ver`. Mover uma peça no meio dos lances apaga os seguintes e começa uma linha nova.
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { escolherPromocao } from '../componentes/promocao.js';
import {
  COR_CG, NOME_COR, calcularDestinos, desenharLances, novoVisto, teclaDeNavegacao,
} from '../tabuleiro-comum.js';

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

// A posição e os lances pedidos no endereço (ou a posição inicial)
function jogoDoEndereco(parametros) {
  try {
    const jogo = new Chess(parametros.get('fen') || undefined);
    for (const uci of (parametros.get('lances') || '').split(',').filter(Boolean)) {
      jogo.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
    }
    return jogo;
  } catch {
    return new Chess();
  }
}

export function montar(raiz, parametros = new URLSearchParams()) {
  const analise = parametros.has('fen');
  raiz.innerHTML = `
    <section class="partida">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel">
        <h2>${analise ? 'Analisar a posição' : 'Tabuleiro livre <small>(teste)</small>'}</h2>
        <p class="painel-dica">${analise ? 'Os lances do puzzle estão na lista: ande por eles com ← →. Você move as peças dos dois lados para testar outras ideias; mover no meio da lista começa uma linha nova.'
    : 'Você move as peças dos dois lados. Arraste a peça ou clique nela e depois na casa de destino.'}</p>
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

  const jogo = jogoDoEndereco(parametros);
  const fenInicial = jogo.history({ verbose: true })[0]?.before ?? jogo.fen();
  // quantos lances estão aplicados na posição mostrada
  let visto = Math.min(Number(parametros.get('ver')) || jogo.history().length, jogo.history().length);
  let escolhendoPromocao = false;

  const cg = Chessground(elTabuleiro, {
    orientation: parametros.get('cor') === 'pretas' ? 'black' : 'white',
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
    const sitVista = noFim ? sit : situacao(posicao);
    const podeMover = !sitVista.resultado;

    cg.set({
      fen,
      turnColor: COR_CG[vez],
      lastMove: visto > 0 ? [lances[visto - 1].from, lances[visto - 1].to] : undefined,
      check: posicao.inCheck() ? COR_CG[vez] : false,
      movable: { color: podeMover ? COR_CG[vez] : undefined, dests: podeMover ? calcularDestinos(posicao) : new Map() },
    });

    if (noFim) {
      elStatus.textContent = sit.texto;
      elStatus.className = 'status' + (sit.resultado ? ' status-fim' : sit.xeque ? ' status-xeque' : '');
    } else {
      elStatus.textContent = `Vendo o lance ${visto} de ${lances.length}. ${sitVista.texto} Mover uma peça daqui apaga os lances seguintes.`;
      elStatus.className = 'status status-historico';
    }
    desenharLances(elLances, lances.map((l) => l.san), visto, sit.resultado, { fenInicial });
  }

  async function aoMover(origem, destino) {
    const lances = historico();
    const atual = visto === lances.length ? jogo : new Chess(visto === 0 ? fenInicial : lances[visto - 1].after);
    const peca = atual.get(origem);
    let promocao;
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return atualizar(); // cancelou: o peão volta para a casa de origem
    }
    try {
      new Chess(atual.fen()).move({ from: origem, to: destino, promotion: promocao });
      // No meio da lista: os lances seguintes são apagados e começa uma linha nova
      while (jogo.history().length > visto) jogo.undo();
      jogo.move({ from: origem, to: destino, promotion: promocao });
    } catch {
      // Lance recusado pelas regras: desfaz o movimento na tela
    }
    visto = jogo.history().length;
    atualizar(); // sincroniza a tela (en passant, roque e promoção mudam outras casas)
  }

  function irPara(alvo) {
    visto = novoVisto(alvo, visto, jogo.history().length);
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
      jogo.load(fenInicial);
      visto = 0;
      atualizar();
    }
  });

  function aoTeclar(evento) {
    const alvo = escolhendoPromocao ? null : teclaDeNavegacao(evento);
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
