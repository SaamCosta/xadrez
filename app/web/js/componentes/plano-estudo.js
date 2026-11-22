// "O que fazer hoje" (5.4): de 2 a 3 atividades, cada uma com o botão que leva direto ao treino.
// Usado na tela inicial e no topo do painel de progresso. O texto vem pronto do servidor.
import { textoDias } from '../progresso-comum.js';

const ICONES = {
  fraqueza: '♝', revisao_puzzles: '↻', revisao_aberturas: '↻', primeira_licao: '♛', proxima_licao: '♛',
  final_em_andamento: '♚', final_novo: '♚', puzzles_nivel: '♝', baixar_puzzles: '⤓', abertura_nova: '♘', partida: '♞',
};

// Os textos do servidor vão para o DOM como texto (nada de HTML)
function bloco(atividade, indice) {
  const item = document.createElement('li');
  item.className = 'plano-item';
  const icone = document.createElement('span');
  icone.className = 'plano-icone';
  icone.setAttribute('aria-hidden', 'true');
  icone.textContent = ICONES[atividade.tipo] || '•';
  const corpo = document.createElement('div');
  corpo.className = 'plano-corpo';
  const titulo = document.createElement('strong');
  titulo.textContent = `${indice + 1}. ${atividade.titulo}`;
  const texto = document.createElement('span');
  texto.className = 'plano-texto';
  texto.textContent = atividade.texto;
  corpo.append(titulo, texto);
  const botao = document.createElement('a');
  botao.className = 'botao plano-botao';
  botao.href = atividade.link;
  botao.textContent = atividade.botao;
  item.append(icone, corpo, botao);
  return item;
}

export function desenharPlano(el, { plano, dias }, { comLink = true } = {}) {
  el.classList.add('plano');
  const topo = document.createElement('div');
  topo.className = 'plano-topo';
  const titulo = document.createElement('h3');
  titulo.textContent = 'O que fazer hoje';
  const sequencia = document.createElement('span');
  sequencia.className = 'plano-dias';
  sequencia.textContent = textoDias(dias);
  topo.append(titulo, sequencia);
  const lista = document.createElement('ol');
  lista.className = 'plano-lista';
  lista.append(...plano.map(bloco));
  el.replaceChildren(topo, lista);
  if (comLink) {
    const rodape = document.createElement('a');
    rodape.className = 'plano-mais';
    rodape.href = '#/progresso';
    rodape.textContent = 'Ver o seu progresso →';
    el.append(rodape);
  }
}
