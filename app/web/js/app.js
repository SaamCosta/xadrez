// Roteador simples por hash: cada tela é um módulo com montar(raiz) que devolve uma função de limpeza.
import { avisar } from './api.js';

const TELAS = {
  '/': () => import('./telas/menu.js'),
  '/teste': () => import('./telas/tabuleiro-teste.js'),
};

const raiz = document.getElementById('tela');
const voltar = document.querySelector('.topo-voltar');
let desmontar = null;

async function mostrarTela() {
  const rota = location.hash.replace(/^#/, '') || '/';
  const carregar = TELAS[rota] || TELAS['/'];
  if (desmontar) {
    desmontar();
    desmontar = null;
  }
  raiz.replaceChildren();
  voltar.hidden = rota === '/';
  try {
    const modulo = await carregar();
    desmontar = modulo.montar(raiz) || null;
  } catch (erro) {
    console.error(erro);
    raiz.innerHTML = '<p class="erro">Não foi possível abrir esta tela.</p>';
    avisar('Algo deu errado ao abrir a tela. Tente de novo.');
  }
}

window.addEventListener('hashchange', mostrarTela);
window.addEventListener('error', (evento) => console.error(evento.error || evento.message));
mostrarTela();
