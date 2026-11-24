// Roteador simples por hash: cada tela é um módulo com montar(raiz, parametros) que devolve uma função de limpeza.
// Ex.: #/partida?id=3 abre a tela '/partida' com parametros.get('id') === '3'.
import { avisar, obter } from './api.js';
import { fecharModais } from './componentes/modal.js';
import { aplicarFonte } from './config-comum.js';
import { devePerguntar, nomeNoTopo } from './perfis-comum.js';

const TELAS = {
  '/': () => import('./telas/menu.js'),
  // O antigo tabuleiro de teste virou o Tabuleiro de análise (8.1); #/teste continua abrindo-o
  '/teste': () => import('./telas/analise.js'),
  '/analise': () => import('./telas/analise.js'),
  '/posicoes': () => import('./telas/posicoes.js'),
  '/fichas': () => import('./telas/fichas.js'),
  '/listas': () => import('./telas/listas.js'),
  '/licoes-professor': () => import('./telas/licoes-professor.js'),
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
  '/perfis': () => import('./telas/perfis.js'),
};

const raiz = document.getElementById('tela');
const voltar = document.querySelector('.topo-voltar');
const topoPerfil = document.querySelector('.topo-perfil');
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
  // Na pergunta "Quem vai jogar?" da abertura (8.3), sem o "← Menu": primeiro escolhe-se o perfil
  voltar.hidden = rota === '/' || (rota === '/perfis' && consulta.includes('abrir=1'));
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

// Perfis (8.3): o nome do perfil aberto no topo (com dois ou mais) e, ao abrir o app, "Quem vai jogar?"
async function carregarPerfis() {
  try {
    const situacao = await obter('/api/perfis');
    const nome = nomeNoTopo(situacao);
    topoPerfil.hidden = !nome;
    topoPerfil.querySelector('span:last-child').textContent = nome || '';
    topoPerfil.title = nome ? `Perfil aberto: ${nome}. Clique para trocar.` : '';
    return situacao;
  } catch {
    topoPerfil.hidden = true;
    return null;
  }
}

window.addEventListener('hashchange', mostrarTela);
window.addEventListener('error', (evento) => console.error(evento.error || evento.message));
document.addEventListener('perfis-mudaram', carregarPerfis);
// A fonte antes da primeira tela, para ela não "pular" de tamanho (os pedidos são locais: poucos ms)
Promise.all([carregarFonte(), carregarPerfis()]).then(([, situacao]) => {
  // replaceState: troca o endereço sem disparar o hashchange (a tela é mostrada uma vez só, logo abaixo)
  if (devePerguntar(situacao)) history.replaceState(null, '', '#/perfis?abrir=1');
}).finally(mostrarTela);
