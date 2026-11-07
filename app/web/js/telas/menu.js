// Tela inicial: cartões para cada parte do app. O que ainda não existe aparece como "em breve".
import { obter } from '../api.js';

const CARTOES = [
  { titulo: 'Jogar', icone: '♞', texto: 'Partidas contra o computador, do nível 1 ao 8.', rota: '/nova-partida' },
  { titulo: 'Minhas partidas', icone: '♜', texto: 'Reveja suas partidas com dicas e explicações.', rota: null },
  { titulo: 'Puzzles', icone: '♝', texto: 'Exercícios de tática para treinar o olho.', rota: null },
  { titulo: 'Aprender', icone: '♛', texto: 'Lições, aberturas e finais, passo a passo.', rota: null },
  { titulo: 'Progresso', icone: '♚', texto: 'Sua evolução e o que estudar hoje.', rota: null },
  { titulo: 'Configurações', icone: '⚙', texto: 'Preferências e a IA opcional.', rota: null },
];

function criarCartao({ titulo, icone, texto, rota }) {
  const cartao = document.createElement(rota ? 'a' : 'div');
  cartao.className = 'cartao' + (rota ? '' : ' cartao-em-breve');
  if (rota) cartao.href = `#${rota}`;
  else cartao.setAttribute('aria-disabled', 'true');
  cartao.innerHTML = `
    <span class="cartao-icone" aria-hidden="true">${icone}</span>
    <span class="cartao-titulo">${titulo}</span>
    <span class="cartao-texto">${texto}</span>
    ${rota ? '' : '<span class="selo">Em breve</span>'}`;
  return cartao;
}

async function mostrarSaude(rodape) {
  try {
    const saude = await obter('/api/saude');
    const motor = saude.stockfish.encontrado
      ? `<span class="ok">●</span> ${saude.stockfish.nome} pronto`
      : '<span class="falha">●</span> Stockfish não encontrado: rode o instalar.bat';
    rodape.innerHTML = `${motor} · versão ${saude.versao}`;
  } catch (erro) {
    rodape.innerHTML = `<span class="falha">●</span> ${erro.message}`;
  }
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="menu">
      <p class="menu-boas-vindas">Bem-vindo de volta ao tabuleiro. O que vamos fazer hoje?</p>
      <div class="cartoes"></div>
      <div class="ferramentas">
        <a class="botao botao-secundario" href="#/teste">Tabuleiro livre (teste)</a>
        <span class="ferramentas-dica">Você move as peças dos dois lados. Serve para conferir as regras.</span>
      </div>
      <footer class="menu-rodape">Verificando o motor de xadrez…</footer>
    </section>`;
  raiz.querySelector('.cartoes').append(...CARTOES.map(criarCartao));
  mostrarSaude(raiz.querySelector('.menu-rodape'));
}
