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
// Opções: `fenInicial` (a numeração começa nela, ex.: "15... Cf6" se as pretas começam) e
// `marcas` (por lance: { simbolo, classe, titulo }, usadas na revisão para ?!, ? e ??).
export function desenharLances(elLances, sans, visto, resultado, { fenInicial = '', marcas = [] } = {}) {
  elLances.replaceChildren();
  const campos = fenInicial.split(' ');
  const primeiro = Number(campos[5]) || 1;
  const deslocamento = campos[1] === 'b' ? 1 : 0; // as pretas começam: a primeira linha só tem o lance delas
  for (let v = 0; v < sans.length + deslocamento; v += 2) {
    const linha = document.createElement('li');
    linha.innerHTML = `<span class="lance-numero">${primeiro + v / 2}.</span>`;
    for (const ply of [v - deslocamento, v + 1 - deslocamento]) {
      if (ply >= sans.length) break;
      if (ply < 0) {
        linha.insertAdjacentHTML('beforeend', '<span class="lance lance-vazio">…</span>');
        continue;
      }
      const botao = document.createElement('button');
      botao.type = 'button';
      const marca = marcas[ply];
      botao.className = 'lance' + (marca?.classe ? ` ${marca.classe}` : '');
      botao.textContent = sanParaPt(sans[ply]) + (marca?.simbolo || '');
      if (marca?.titulo) botao.title = marca.titulo;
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
  marcarLanceAtual(elLances, visto, sans.length);
}

// Destaca o lance mostrado sem redesenhar a lista. No fim, rola até o último lance e o resultado;
// no histórico, até o lance mostrado.
export function marcarLanceAtual(elLances, visto, total) {
  for (const botao of elLances.querySelectorAll('.lance-atual')) botao.classList.remove('lance-atual');
  const atual = elLances.querySelector(`button[data-ply="${visto}"]`);
  atual?.classList.add('lance-atual');
  if (visto === total) elLances.scrollTop = elLances.scrollHeight;
  else if (visto === 0) elLances.scrollTop = 0;
  else atual?.scrollIntoView({ block: 'nearest' });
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
