// Roteador simples por hash: cada tela é um módulo com montar(raiz, parametros) que devolve uma função de limpeza.
// Ex.: #/partida?id=3 abre a tela '/partida' com parametros.get('id') === '3'.
import { avisar } from './api.js';
import { fecharModais } from './componentes/modal.js';

const TELAS = {
  '/': () => import('./telas/menu.js'),
  '/teste': () => import('./telas/tabuleiro-teste.js'),
  '/nova-partida': () => import('./telas/nova-partida.js'),
  '/partida': () => import('./telas/partida.js'),
  '/partidas': () => import('./telas/partidas.js'),
  '/revisar': () => import('./telas/revisar.js'),
  '/puzzles': () => import('./telas/puzzles.js'),
  '/puzzle': () => import('./telas/puzzle.js'),
  '/aprender': () => import('./telas/aprender.js'),
  '/licao': () => import('./telas/licao.js'),
  '/aberturas': () => import('./telas/aberturas.js'),
  '/abertura': () => import('./telas/abertura.js'),
  '/finais': () => import('./telas/finais.js'),
  '/final': () => import('./telas/final.js'),
  '/configuracoes': () => import('./telas/configuracoes.js'),
  '/progresso': () => import('./telas/progresso.js'),
};

const raiz = document.getElementById('tela');
const voltar = document.querySelector('.topo-voltar');
let desmontar = null;

async function mostrarTela() {
  const [caminho, consulta = ''] = location.hash.replace(/^#/, '').split('?');
  const rota = caminho || '/';
  const carregar = TELAS[rota] || TELAS['/'];
  fecharModais();
  if (desmontar) {
    desmontar();
    desmontar = null;
  }
  raiz.replaceChildren();
  voltar.hidden = rota === '/';
  try {
    const modulo = await carregar();
    desmontar = modulo.montar(raiz, new URLSearchParams(consulta)) || null;
  } catch (erro) {
    console.error(erro);
    raiz.innerHTML = '<p class="erro">Não foi possível abrir esta tela.</p>';
    avisar('Algo deu errado ao abrir a tela. Tente de novo.');
  }
}

window.addEventListener('hashchange', mostrarTela);
window.addEventListener('error', (evento) => console.error(evento.error || evento.message));
mostrarTela();
