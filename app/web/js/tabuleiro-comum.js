// Peças comuns às telas com tabuleiro: lances legais para o chessground, lista de lances e teclas.
import { sanParaPt } from './notacao.js';

export const COR_CG = { w: 'white', b: 'black' };
export const NOME_COR = { w: 'brancas', b: 'pretas' };

// Casas de destino de cada peça, no formato que o chessground espera
export function calcularDestinos(jogo) {
  const destinos = new Map();
  for (const lance of jogo.moves({ verbose: true })) {
    if (!destinos.has(lance.from)) destinos.set(lance.from, []);
    destinos.get(lance.from).push(lance.to);
  }
  return destinos;
}

// Lista numerada de lances em português. `sans` em inglês; `visto` = quantos lances estão na tela.
export function desenharLances(elLances, sans, visto, resultado) {
  elLances.replaceChildren();
  for (let i = 0; i < sans.length; i += 2) {
    const linha = document.createElement('li');
    linha.innerHTML = `<span class="lance-numero">${i / 2 + 1}.</span>`;
    for (const ply of [i, i + 1]) {
      if (ply >= sans.length) break;
      const botao = document.createElement('button');
      botao.type = 'button';
      botao.className = 'lance' + (ply + 1 === visto ? ' lance-atual' : '');
      botao.textContent = sanParaPt(sans[ply]);
      botao.dataset.ply = ply + 1;
      linha.append(botao);
    }
    elLances.append(linha);
  }
  if (resultado) {
    const fim = document.createElement('li');
    fim.className = 'lances-resultado';
    fim.textContent = resultado.replace('1/2-1/2', '½-½');
    elLances.append(fim);
  }
  // No fim, rola até o último lance e o resultado; no histórico, até o lance mostrado
  if (visto === sans.length) elLances.scrollTop = elLances.scrollHeight;
  else elLances.querySelector('.lance-atual')?.scrollIntoView({ block: 'nearest' });
}

// Tecla de navegação pelos lances (← → Home End), ou null
export function teclaDeNavegacao(evento) {
  if (evento.target.closest?.('input, textarea, select')) return null;
  return { ArrowLeft: 'anterior', ArrowRight: 'proximo', Home: 'inicio', End: 'fim' }[evento.key] ?? null;
}

// Novo índice de lance a mostrar, a partir do alvo ('inicio', 'anterior', 'proximo', 'fim' ou um número)
export function novoVisto(alvo, visto, total) {
  const novo = { inicio: 0, anterior: visto - 1, proximo: visto + 1, fim: total }[alvo] ?? Number(alvo);
  return Math.max(0, Math.min(total, novo));
}
