// Tela inicial: cartões para cada parte do app. O que ainda não existe aparece como "em breve".
import { enviar, obter } from '../api.js';
import { abrirModal } from '../componentes/modal.js';

const CARTOES = [
  { titulo: 'Jogar', icone: '♞', texto: 'Partidas contra o computador, do nível 1 ao 8.', rota: '/nova-partida' },
  { titulo: 'Minhas partidas', icone: '♜', texto: 'Suas partidas salvas e as do Lichess e do Chess.com, para rever ou continuar.', rota: '/partidas' },
  { titulo: 'Puzzles', icone: '♝', texto: 'Exercícios de tática para treinar o olho.', rota: '/puzzles' },
  { titulo: 'Aprender', icone: '♛', texto: 'Lições passo a passo e o treino de aberturas e de finais.', rota: '/aprender' },
  { titulo: 'Progresso', icone: '♚', texto: 'Sua evolução e o que estudar hoje.', rota: null },
  { titulo: 'Configurações', icone: '⚙', texto: 'A IA opcional, a análise e seus usuários do Lichess e do Chess.com.', rota: '/configuracoes' },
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

// "Continuar partida em andamento?" aparece uma vez por abertura do app
let jaOfereceu = false;

async function oferecerContinuar() {
  if (jaOfereceu) return;
  jaOfereceu = true;
  let partida;
  try {
    ({ partida } = await obter('/api/partidas/em-andamento'));
  } catch {
    return;
  }
  if (!partida) return;
  const n = partida.nivel;
  const escolha = await abrirModal({
    titulo: 'Continuar partida em andamento?',
    texto: `Nível ${n.numero} (${n.nome}) · você com as ${partida.cor_jogador} · ${partida.lances} lances · ${partida.relogio || 'sem relógio'}`,
    botoes: [
      { texto: 'Continuar', valor: 'continuar' },
      { texto: 'Desistir dela', valor: 'desistir', classe: 'botao-secundario botao-perigo' },
      { texto: 'Agora não', valor: null, classe: 'botao-texto' },
    ],
  });
  if (escolha === 'continuar') location.hash = `#/partida?id=${partida.id}`;
  if (escolha === 'desistir') await enviar(`/api/partidas/${partida.id}/desistir`).catch(() => {});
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
  oferecerContinuar();
}
