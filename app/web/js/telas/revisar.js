// Visualizador de uma partida salva, com o bloco da análise (subfase 2.1).
// A tela de revisão completa (gráfico, setas, momentos decisivos) é da 2.2.
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { obter } from '../api.js';
import { montarAnalise } from '../componentes/analise.js';
import { formatarData } from '../partidas-comum.js';
import { COR_CG, desenharLances, novoVisto, teclaDeNavegacao } from '../tabuleiro-comum.js';

export function montar(raiz, parametros) {
  const id = Number(parametros.get('id'));
  raiz.innerHTML = `
    <section class="partida">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel">
        <h2 class="painel-titulo">Revisar partida</h2>
        <p class="painel-dica painel-info">Carregando…</p>
        <p class="status"></p>
        <div class="analise-bloco"></div>
        <ol class="lances" aria-label="Lances da partida"></ol>
        <div class="navegacao">
          <button type="button" data-ir="inicio" aria-label="Ir para o início">⏮</button>
          <button type="button" data-ir="anterior" aria-label="Lance anterior">◀</button>
          <button type="button" data-ir="proximo" aria-label="Próximo lance">▶</button>
          <button type="button" data-ir="fim" aria-label="Ir para o último lance">⏭</button>
        </div>
        <div class="acoes">
          <a class="botao botao-secundario" href="#/partidas">Minhas partidas</a>
        </div>
      </aside>
    </section>`;
  const elInfo = raiz.querySelector('.painel-info');
  const elStatus = raiz.querySelector('.status');
  const elLances = raiz.querySelector('.lances');
  const cg = Chessground(raiz.querySelector('.tabuleiro'), { coordinates: true, viewOnly: true });
  let jogo = new Chess();
  let inicial = jogo.fen();
  let visto = 0;
  let resultado = null;
  let desmontarAnalise = () => {};

  function atualizar() {
    const lances = jogo.history({ verbose: true });
    const fen = visto === 0 ? inicial : lances[visto - 1].after;
    const vez = new Chess(fen).turn();
    cg.set({ fen, turnColor: COR_CG[vez], lastMove: visto > 0 ? [lances[visto - 1].from, lances[visto - 1].to] : undefined });
    desenharLances(elLances, lances.map((l) => l.san), visto, resultado);
  }
  function irPara(alvo) {
    visto = novoVisto(alvo, visto, jogo.history().length);
    atualizar();
  }

  obter(`/api/partidas/${id}`).then((estado) => {
    inicial = estado.fen_inicial;
    jogo = new Chess(inicial);
    for (const l of estado.lances) jogo.move({ from: l.uci.slice(0, 2), to: l.uci.slice(2, 4), promotion: l.uci[4] });
    visto = estado.lances.length;
    resultado = estado.fim?.resultado ?? null;
    cg.set({ orientation: estado.cor_jogador === 'brancas' ? 'white' : 'black' });
    const n = estado.nivel;
    elInfo.textContent = `${formatarData(estado.iniciada_em)} · Nível ${n.numero} (${n.nome}) · você com as ${estado.cor_jogador}`
      + (estado.relogio ? ` · ${estado.relogio.texto}` : '');
    elStatus.textContent = estado.fim ? `${estado.fim.titulo} (${estado.fim.motivo})` : 'Partida em andamento.';
    atualizar();
    desmontarAnalise = montarAnalise(raiz.querySelector('.analise-bloco'),
      { id, corJogador: estado.cor_jogador, terminada: Boolean(estado.fim) && estado.lances.length > 0 });
  }).catch((erro) => { elInfo.textContent = erro.message; });

  raiz.querySelector('.navegacao').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-ir]');
    if (b) irPara(b.dataset.ir);
  });
  elLances.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-ply]');
    if (b) irPara(b.dataset.ply);
  });
  function aoTeclar(evento) {
    const alvo = teclaDeNavegacao(evento);
    if (alvo) { evento.preventDefault(); irPara(alvo); }
  }
  document.addEventListener('keydown', aoTeclar);
  return () => { document.removeEventListener('keydown', aoTeclar); desmontarAnalise(); cg.destroy(); };
}
