// Gráfico de linhas em SVG próprio (5.4): uma ou duas séries sobre o mesmo eixo X (pontos em sequência ou
// semanas). Valores vazios quebram a linha; cada ponto com valor tem um marcador. Ao passar o mouse (ou com
// as setas do teclado), uma linha vertical acompanha o ponto mais perto e a caixinha mostra o valor de cada
// série. O eixo Y tem marcas "redondas"; o X mostra o primeiro, o último e alguns rótulos no meio.
import { escalaY, indiceMaisPerto, trechos } from '../progresso-comum.js';

const SVG = 'http://www.w3.org/2000/svg';
const ALTURA = 190;
const MARGEM = { cima: 12, baixo: 26, esquerda: 44, direita: 14 };
const LARGURA_ROTULO_X = 64; // espaço de cada rótulo do eixo X (em pixels)

function elemento(nome, atributos = {}) {
  const el = document.createElementNS(SVG, nome);
  for (const [chave, valor] of Object.entries(atributos)) el.setAttribute(chave, valor);
  return el;
}

// `series`: [{ nome, classe, valores: [número | null] }]; `rotulos`: o texto de cada X (curto, no eixo);
// `detalhe(i)`: o texto do topo da caixinha (ex.: a data e o resultado); `formato(v)`: como escrever um valor.
// `escala`: opções do eixo Y (piso, teto). Devolve { limpar() }.
export function criarGraficoLinhas(el, { series, rotulos, detalhe = (i) => rotulos[i], formato = String,
  escala = {}, descricao = '' }) {
  el.classList.add('grafico-linhas');
  const n = rotulos.length;
  let largura = 0;
  let svg = null;
  let guia = null;
  let destaques = [];
  let indice = null;
  const caixa = document.createElement('div');
  caixa.className = 'grafico-caixinha';
  caixa.hidden = true;

  const y = escalaY(series.flatMap((s) => s.valores), escala);
  const xDe = (i) => (n <= 1 ? (MARGEM.esquerda + largura - MARGEM.direita) / 2
    : MARGEM.esquerda + (i * (largura - MARGEM.esquerda - MARGEM.direita)) / (n - 1));
  const yDe = (v) => MARGEM.cima + ((y.max - v) * (ALTURA - MARGEM.cima - MARGEM.baixo)) / (y.max - y.min);

  function desenhar() {
    largura = el.clientWidth || 320;
    svg = elemento('svg', { width: largura, height: ALTURA, viewBox: `0 0 ${largura} ${ALTURA}`, role: 'img',
      'aria-label': descricao, tabindex: 0 });
    // Grade e eixo Y
    for (const marca of y.marcas) {
      const posY = yDe(marca);
      svg.append(elemento('line', { class: 'gl-grade', x1: MARGEM.esquerda, x2: largura - MARGEM.direita, y1: posY, y2: posY }));
      const texto = elemento('text', { class: 'gl-eixo', x: MARGEM.esquerda - 6, y: posY + 4, 'text-anchor': 'end' });
      texto.textContent = formato(marca);
      svg.append(texto);
    }
    // Eixo X: alguns rótulos espalhados, sempre o primeiro e o último
    const cabem = Math.max(2, Math.floor((largura - MARGEM.esquerda - MARGEM.direita) / LARGURA_ROTULO_X));
    const passo = Math.max(1, Math.ceil(n / cabem));
    let anterior = null;
    rotulos.forEach((rotulo, i) => {
      if (i % passo !== 0 && i !== n - 1) return;
      if (i !== n - 1 && n - 1 - i < passo / 2) return; // não encosta no último
      if (rotulo === anterior) return; // vários pontos no mesmo dia: o rótulo aparece uma vez
      anterior = rotulo;
      const texto = elemento('text', { class: 'gl-eixo', x: xDe(i), y: ALTURA - 8,
        'text-anchor': n === 1 ? 'middle' : i === 0 ? 'start' : i === n - 1 ? 'end' : 'middle' });
      texto.textContent = rotulo;
      svg.append(texto);
    });
    guia = elemento('line', { class: 'gl-guia', y1: MARGEM.cima, y2: ALTURA - MARGEM.baixo, visibility: 'hidden' });
    svg.append(guia);
    // As séries: linhas (por trechos) e os marcadores
    destaques = [];
    for (const serie of series) {
      for (const trecho of trechos(serie.valores)) {
        if (trecho.length > 1) {
          svg.append(elemento('polyline', { class: `gl-linha ${serie.classe}`,
            points: trecho.map(([i, v]) => `${xDe(i).toFixed(1)},${yDe(v).toFixed(1)}`).join(' ') }));
        }
      }
      const marcadores = n <= 60;
      serie.valores.forEach((v, i) => {
        if (v === null || v === undefined) return;
        if (marcadores || trechos(serie.valores).some((t) => t.length === 1 && t[0][0] === i)) {
          svg.append(elemento('circle', { class: `gl-ponto ${serie.classe}`, cx: xDe(i), cy: yDe(v), r: 3.5 }));
        }
      });
      const destaque = elemento('circle', { class: `gl-destaque ${serie.classe}`, r: 5, visibility: 'hidden' });
      destaques.push(destaque);
      svg.append(destaque);
    }
    el.replaceChildren(svg, caixa);
    if (indice !== null) mostrar(indice);
  }

  function mostrar(i) {
    indice = i;
    const x = xDe(i);
    guia.setAttribute('x1', x);
    guia.setAttribute('x2', x);
    guia.setAttribute('visibility', 'visible');
    caixa.replaceChildren();
    const topo = document.createElement('strong');
    topo.textContent = detalhe(i);
    caixa.append(topo);
    series.forEach((serie, s) => {
      const v = serie.valores[i];
      const destaque = destaques[s];
      if (v === null || v === undefined) {
        destaque.setAttribute('visibility', 'hidden');
      } else {
        destaque.setAttribute('cx', x);
        destaque.setAttribute('cy', yDe(v));
        destaque.setAttribute('visibility', 'visible');
      }
      const linha = document.createElement('span');
      linha.className = 'gl-caixinha-linha';
      const marca = document.createElement('i');
      marca.className = `gl-marca ${serie.classe}`;
      const valor = document.createElement('b');
      valor.textContent = v === null || v === undefined ? '—' : formato(v);
      linha.append(marca, valor, document.createTextNode(` ${serie.nome}`));
      caixa.append(linha);
    });
    caixa.hidden = false;
    // A caixinha fica do lado oposto ao ponteiro, sem sair do gráfico
    const larguraCaixa = caixa.offsetWidth || 160;
    const esquerda = x + 12 + larguraCaixa > largura ? x - 12 - larguraCaixa : x + 12;
    caixa.style.left = `${Math.max(0, esquerda)}px`;
  }

  function esconder() {
    indice = null;
    caixa.hidden = true;
    guia?.setAttribute('visibility', 'hidden');
    destaques.forEach((d) => d.setAttribute('visibility', 'hidden'));
  }

  function aoMover(evento) {
    const area = el.getBoundingClientRect();
    mostrar(indiceMaisPerto(evento.clientX - area.left, n, MARGEM.esquerda, largura - MARGEM.direita));
  }

  function aoTeclar(evento) {
    if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(evento.key)) return;
    evento.preventDefault();
    const atual = indice ?? n - 1;
    const novo = { ArrowLeft: atual - 1, ArrowRight: atual + 1, Home: 0, End: n - 1 }[evento.key];
    mostrar(Math.max(0, Math.min(n - 1, novo)));
  }

  desenhar();
  el.addEventListener('pointermove', aoMover);
  el.addEventListener('pointerleave', esconder);
  el.addEventListener('keydown', aoTeclar);
  el.addEventListener('focusout', esconder);
  const observador = new ResizeObserver(() => {
    if (el.clientWidth && Math.abs(el.clientWidth - largura) > 1) desenhar();
  });
  observador.observe(el);
  return { limpar() { observador.disconnect(); } };
}
