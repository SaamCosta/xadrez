// Roteador simples por hash: cada tela é um módulo com montar(raiz, parametros) que devolve uma função de limpeza.
// Ex.: #/partida?id=3 abre a tela '/partida' com parametros.get('id') === '3'.
import { avisar, obter } from './api.js';
import { fecharModais } from './componentes/modal.js';
import { aplicarFonte } from './config-comum.js';

const TELAS = {
  '/': () => import('./telas/menu.js'),
  // O antigo tabuleiro de teste virou o Tabuleiro de análise (8.1); #/teste continua abrindo-o
  '/teste': () => import('./telas/analise.js'),
  '/analise': () => import('./telas/analise.js'),
  '/posicoes': () => import('./telas/posicoes.js'),
  '/fichas': () => import('./telas/fichas.js'),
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
  '/boas-vindas': () => import('./telas/boas-vindas.js'),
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

// Tamanho das letras de todas as telas (6.1): a preferência vem do config.json, pelo servidor
async function carregarFonte() {
  try {
    const r = await obter('/api/config/interface');
    aplicarFonte(document, r.fonte, r.tamanhos);
  } catch {
    // Sem a preferência, fica o tamanho normal do CSS
  }
}

window.addEventListener('hashchange', mostrarTela);
window.addEventListener('error', (evento) => console.error(evento.error || evento.message));
// A fonte antes da primeira tela, para ela não "pular" de tamanho (o pedido é local: poucos ms)
carregarFonte().finally(mostrarTela);
