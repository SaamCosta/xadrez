// Gráfico da avaliação da partida inteira (SVG próprio). A área clara é a chance de vitória
// das brancas (win%) depois de cada lance; os pontos coloridos marcam imprecisões, erros e
// capivaradas. Clicar pula para o lance. Navegar só move a linha do lance mostrado.
import { CLASSES, plyNoGrafico, pontosDoGrafico } from '../revisao-comum.js';

const SVG = 'http://www.w3.org/2000/svg';
const ALTURA = 64;
const MARCADAS = ['imprecisao', 'erro', 'capivarada'];

function elemento(nome, atributos = {}) {
  const el = document.createElementNS(SVG, nome);
  for (const [chave, valor] of Object.entries(atributos)) el.setAttribute(chave, valor);
  return el;
}

// `aoEscolher(ply)` é chamado no clique. Devolve { desenhar(wins, lances, rotulo), marcar(visto), limpar() }
export function criarGrafico(el, { aoEscolher }) {
  el.classList.add('grafico');
  let dados = null;
  let visto = 0;
  let linhaAtual = null;
  let largura = 0;

  function desenhar(wins, lances, rotulo) {
    dados = { wins, lances, rotulo };
    largura = el.clientWidth || 300;
    el.replaceChildren();
    if (wins.length < 2) return;
    const svg = elemento('svg', { width: largura, height: ALTURA, viewBox: `0 0 ${largura} ${ALTURA}`, role: 'img',
      'aria-label': 'Gráfico da avaliação: a área clara é a chance de vitória das brancas. Clique para ir ao lance.' });
    const pontos = pontosDoGrafico(wins, largura, ALTURA);
    svg.append(elemento('rect', { class: 'grafico-fundo', x: 0, y: 0, width: largura, height: ALTURA }));
    const caminho = `M0 ${ALTURA} ${pontos.map(([x, y]) => `L${x.toFixed(1)} ${y.toFixed(1)}`).join(' ')} L${largura} ${ALTURA} Z`;
    svg.append(elemento('path', { class: 'grafico-area', d: caminho }));
    svg.append(elemento('line', { class: 'grafico-meio', x1: 0, y1: ALTURA / 2, x2: largura, y2: ALTURA / 2 }));
    linhaAtual = elemento('line', { class: 'grafico-atual', y1: 0, y2: ALTURA });
    svg.append(linhaAtual);
    for (const lance of lances) {
      if (!MARCADAS.includes(lance.classificacao)) continue;
      const [x, y] = pontos[lance.ply];
      const ponto = elemento('circle', { class: `grafico-ponto grafico-${lance.classificacao}`, cx: x, cy: y, r: 3.5 });
      const titulo = elemento('title');
      titulo.textContent = `${rotulo(lance)}${CLASSES[lance.classificacao].simbolo} · ${CLASSES[lance.classificacao].nome}`;
      ponto.append(titulo);
      svg.append(ponto);
    }
    el.append(svg);
    marcar(visto);
  }

  function marcar(novo) {
    visto = novo;
    if (!linhaAtual || !dados) return;
    const x = dados.wins.length > 1 ? (visto * largura) / (dados.wins.length - 1) : 0;
    linhaAtual.setAttribute('x1', x);
    linhaAtual.setAttribute('x2', x);
  }

  function aoClicar(evento) {
    if (!dados || dados.wins.length < 2) return;
    const caixa = el.getBoundingClientRect();
    aoEscolher(plyNoGrafico(evento.clientX - caixa.left, caixa.width, dados.wins.length - 1));
  }

  // Redesenha se a largura mudar (janela redimensionada)
  const observador = new ResizeObserver(() => {
    if (dados && el.clientWidth && Math.abs(el.clientWidth - largura) > 1) desenhar(dados.wins, dados.lances, dados.rotulo);
  });
  observador.observe(el);
  el.addEventListener('click', aoClicar);

  return {
    desenhar,
    marcar,
    limpar() { observador.disconnect(); },
  };
}
