// Tela inicial: cartões para cada parte do app. O que ainda não existe aparece como "em breve".
import { enviar, obter } from '../api.js';
import { abrirModal } from '../componentes/modal.js';
import { mostrarNovidades } from '../componentes/novidades.js';
import { desenharPlano } from '../componentes/plano-estudo.js';

const CARTOES = [
  { titulo: 'Jogar', icone: '♞', texto: 'Partidas contra o computador, do nível 1 ao 8.', rota: '/nova-partida' },
  { titulo: 'Minhas partidas', icone: '♜', texto: 'Suas partidas salvas e as do Lichess e do Chess.com, para rever ou continuar.', rota: '/partidas' },
  { titulo: 'Puzzles', icone: '♝', texto: 'Exercícios de tática para treinar o olho.', rota: '/puzzles' },
  { titulo: 'Aprender', icone: '♛', texto: 'Lições passo a passo e o treino de aberturas e de finais.', rota: '/aprender' },
  { titulo: 'Tabuleiro de análise', icone: '♙', texto: 'Monte posições, abra um PGN, desenhe setas e mostre no projetor.', rota: '/analise' },
  { titulo: 'Minhas posições', icone: '♖', texto: 'As posições que você salvou para a aula, por pasta ou tema.', rota: '/posicoes' },
  { titulo: 'Fichas de exercícios', icone: '♘', texto: 'Uma folha A4 com diagramas para imprimir ou salvar em PDF, com o gabarito.', rota: '/fichas' },
  { titulo: 'Progresso', icone: '♚', texto: 'Sua evolução, os erros que mais se repetem e o que estudar hoje.', rota: '/progresso' },
  { titulo: 'Configurações', icone: '⚙', texto: 'O tamanho das letras, a IA opcional, a análise, seus usuários do Lichess e do Chess.com e os backups.', rota: '/configuracoes' },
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

// "O que fazer hoje" (5.4): se falhar, a tela inicial continua só com os cartões
async function mostrarPlano(el, estaAtivo) {
  try {
    const dados = await obter('/api/progresso/plano');
    if (!estaAtivo()) return;
    desenharPlano(el, dados);
    el.hidden = false;
  } catch {
    el.hidden = true;
  }
}

// Uma vez por abertura do app (7.3): as boas-vindas (usuário novo) ou as novidades (versão nova).
// Devolve true se a tela inicial deve continuar (false = foi para as boas-vindas).
let jaConferiu = false;

async function conferirInicio() {
  if (jaConferiu) return true;
  jaConferiu = true;
  let inicio;
  try {
    inicio = await enviar('/api/inicio');
  } catch {
    return true; // sem isso a tela inicial funciona igual
  }
  if (inicio.boas_vindas) {
    location.hash = '#/boas-vindas';
    return false;
  }
  if (inicio.novidades) {
    await mostrarNovidades(inicio.novidades);
    await enviar('/api/novidades/vista').catch(() => {});
  }
  return true;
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
      <p class="menu-boas-vindas">Bem-vindo ao tabuleiro. O que vamos fazer hoje?</p>
      <div class="plano-caixa" hidden></div>
      <div class="cartoes"></div>
      <p class="menu-perfis"><a href="#/perfis">Perfis</a>: vários jogadores neste computador, cada um com o próprio progresso.</p>
      <footer class="menu-rodape">Verificando o motor de xadrez…</footer>
    </section>`;
  raiz.querySelector('.cartoes').append(...CARTOES.map(criarCartao));
  let ativo = true;
  mostrarSaude(raiz.querySelector('.menu-rodape'));
  mostrarPlano(raiz.querySelector('.plano-caixa'), () => ativo);
  conferirInicio().then((seguir) => {
    if (seguir && ativo) oferecerContinuar();
  });
  return () => { ativo = false; };
}
