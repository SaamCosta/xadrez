// Textos das boas-vindas e das Novidades (subfase 7.3), sem DOM. As respostas ficam em dados/config.json
// (o servidor escolhe o ponto de partida: primeiro_uso.recomendacao); nada vai para o navegador.
import { escaparHtml } from './revisao-comum.js';

export const PERGUNTAS = [
  {
    id: 'regras',
    titulo: 'Você sabe as regras do xadrez?',
    opcoes: [
      { valor: 'sim', texto: 'Sei, sim', detalhe: 'Sei como cada peça anda e o que são o xeque e o xeque-mate.' },
      { valor: 'mais_ou_menos', texto: 'Mais ou menos', detalhe: 'Faz tempo que não jogo e esqueci algumas coisas.' },
      { valor: 'nao', texto: 'Ainda não', detalhe: 'Estou começando agora.' },
    ],
  },
  {
    id: 'experiencia',
    titulo: 'Você já jogou xadrez?',
    opcoes: [
      { valor: 'nunca', texto: 'Quase nunca', detalhe: 'Joguei pouquíssimas partidas.' },
      { valor: 'as_vezes', texto: 'Às vezes', detalhe: 'Com amigos ou com a família, sem estudar.' },
      { valor: 'clube_online', texto: 'Bastante', detalhe: 'Em clube, em torneio ou na internet (Lichess, Chess.com).' },
    ],
  },
];

// Cada ponto de partida: o que a tela final mostra e para onde o botão leva
export function textoPontoDePartida(ponto, nivel = 1) {
  if (ponto === 'puzzles') {
    return {
      titulo: 'Comece pelos puzzles do seu nível',
      texto: 'São exercícios curtos de tática. O app escolhe pelo seu rating de puzzles, que se ajusta a cada um.',
      link: '#/puzzle?modo=nivel', botao: 'Resolver um puzzle', curto: 'puzzles',
    };
  }
  if (ponto === 'partida') {
    return {
      titulo: `Jogue uma partida contra o nível ${nivel}`,
      texto: 'O nível já fica marcado na Nova partida. Pelos resultados, o app estima o seu rating e indica o próximo nível.',
      link: `#/nova-partida?nivel=${nivel}`, botao: 'Jogar', curto: `uma partida no nível ${nivel}`,
    };
  }
  return {
    titulo: 'Comece pela trilha de lições',
    texto: 'A primeira lição, "O valor das peças", leva poucos minutos. Cada lição concluída libera a próxima.',
    link: '#/aprender', botao: 'Abrir a trilha', curto: 'a trilha de lições',
  };
}

// Os outros dois pontos de partida, para quem quiser escolher diferente
export function outrosPontos(ponto, nivel) {
  return ['licoes', 'puzzles', 'partida'].filter((p) => p !== ponto).map((p) => textoPontoDePartida(p, nivel));
}

// Avisos da tela final: o que fica para depois e é opcional
export function avisosFinais(regras) {
  const avisos = [];
  if (regras === 'nao') {
    avisos.push('As lições começam pelo valor das peças, sem ensinar como cada peça anda. Se ainda não sabe, ' +
      'peça a alguém para mostrar e treine os movimentos no Tabuleiro de análise (um cartão da tela inicial).');
  }
  avisos.push('A **IA que explica os lances** é opcional: precisa de internet e de uma chave gratuita, ' +
    'colada em Configurações. Sem ela, o app explica os erros sozinho.');
  avisos.push('**Importar as suas partidas** do Lichess e do Chess.com também é opcional (em Configurações).');
  return avisos;
}

// O resumo das respostas mostrado em Configurações
export function resumoRespostas(respostas) {
  if (!respostas || !respostas.feita) return 'Você ainda não respondeu às perguntas do começo.';
  if (respostas.pulada && !respostas.regras) return 'Você pulou as perguntas do começo.';
  const nome = (pergunta, valor) =>
    PERGUNTAS.find((p) => p.id === pergunta)?.opcoes.find((o) => o.valor === valor)?.texto.toLowerCase() || '?';
  const ponto = textoPontoDePartida(respostas.ponto_de_partida, respostas.nivel);
  return `Sabe as regras: ${nome('regras', respostas.regras)} · já jogou: ${nome('experiencia', respostas.experiencia)}. ` +
    `Ponto de partida sugerido: ${ponto.curto}.`;
}

// **negrito** → <strong>, com todo o resto escapado (o NOVIDADES.md e os avisos vão para a tela como texto)
export function comNegrito(texto) {
  return escaparHtml(texto || '').replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
}

// O título da janela de novidades: uma versão ou várias (quem pulou uma versão vê as duas)
export function tituloNovidades(novidades) {
  const versoes = novidades?.versoes || [];
  if (versoes.length > 1) return `Novidades até a versão ${novidades.versao}`;
  return `Novidades da versão ${versoes[0]?.versao || novidades?.versao || ''}`.trim();
}

// O HTML do corpo da janela (cada versão com a data e os itens)
export function htmlNovidades(novidades, { titulos = null } = {}) {
  const versoes = novidades?.versoes || [];
  const comTitulo = titulos ?? versoes.length > 1;
  return versoes.map((v) => `
    <section class="novidades-versao">
      ${comTitulo ? `<h3>Versão ${escaparHtml(v.versao)}${v.data ? ` <small>(${escaparHtml(v.data)})</small>` : ''}</h3>` : ''}
      <ul>${v.itens.map((item) => `<li>${comNegrito(item)}</li>`).join('')}</ul>
    </section>`).join('');
}
