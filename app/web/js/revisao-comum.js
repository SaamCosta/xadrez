// Contas e textos da tela de revisão (subfase 2.2), sem DOM, para poder testar no Node.
import { sanParaPt } from './notacao.js';

// Classificações da análise (2.1): nome, símbolo e explicação curta
export const CLASSES = {
  melhor: { nome: 'Melhor', simbolo: '', dica: 'O mesmo lance que o computador jogaria.' },
  bom: { nome: 'Bom', simbolo: '', dica: 'Quase tão bom quanto o melhor.' },
  imprecisao: { nome: 'Imprecisão', simbolo: '?!', dica: 'Piorou um pouco a posição.' },
  erro: { nome: 'Erro', simbolo: '?', dica: 'Piorou bastante a posição.' },
  capivarada: { nome: 'Capivarada', simbolo: '??', dica: 'Um erro grave, que muda o rumo da partida.' },
};

// Lances que "Próximo erro meu" visita e em que dá para "Tentar de novo"
export const ERROS = ['erro', 'capivarada'];
export const TENTAVEIS = ['imprecisao', 'erro', 'capivarada'];

// Número do primeiro lance e de quem é a vez numa posição (FEN). Ex.: "... b KQkq - 0 3" -> { numero: 3, pretasComecam: true }
export function numeracao(fen) {
  const campos = (fen || '').split(' ');
  return { numero: Number(campos[5]) || 1, pretasComecam: campos[1] === 'b' };
}

// Rótulo de um lance da partida: ply 1 = primeiro lance depois de `fenInicial`. Ex.: "7. Dg4" ou "7... Cf6"
export function rotuloLance(ply, san, fenInicial) {
  const { numero, pretasComecam } = numeracao(fenInicial);
  const v = ply - 1 + (pretasComecam ? 1 : 0);
  const n = numero + Math.floor(v / 2);
  return `${n}${v % 2 === 1 ? '...' : '.'} ${sanParaPt(san)}`;
}

// Linha principal (SAN em inglês, separada por espaços) em português e numerada, a partir de `fen`
export function textoLinha(pvSan, fen) {
  const sans = (pvSan || '').split(' ').filter(Boolean);
  let { numero, pretasComecam: pretas } = numeracao(fen);
  const partes = [];
  sans.forEach((san, i) => {
    if (!pretas) partes.push(`${numero}.`);
    else if (i === 0) partes.push(`${numero}...`);
    partes.push(sanParaPt(san));
    if (pretas) numero += 1;
    pretas = !pretas;
  });
  return partes.join(' ');
}

// Avaliação do ponto de vista das brancas ({ cp, mate }) em texto curto: "+1,2", "−0,4", "M3", "−M2", "#"
export function textoAvaliacao(aval) {
  if (!aval) return '';
  if (aval.mate === 0) return '#';
  if (aval.mate !== null && aval.mate !== undefined) return `${aval.mate < 0 ? '−' : ''}M${Math.abs(aval.mate)}`;
  const peoes = (aval.cp || 0) / 100;
  const texto = Math.abs(peoes).toFixed(1).replace('.', ',');
  if (texto === '0,0') return '0,0';
  return `${peoes > 0 ? '+' : '−'}${texto}`;
}

// Frase sobre a vantagem, pela chance de vitória das brancas (0 a 100)
export function descreverVantagem(winBrancas) {
  const lado = winBrancas >= 50 ? 'as brancas' : 'as pretas';
  const forca = Math.abs(winBrancas - 50);
  if (forca < 5) return 'A posição está equilibrada.';
  if (forca < 15) return `Vantagem pequena para ${lado}.`;
  if (forca < 30) return `Vantagem clara para ${lado}.`;
  return `${lado[0].toUpperCase()}${lado.slice(1)} estão ganhando.`;
}

// Win% das brancas em cada posição (a inicial e depois de cada lance), para o gráfico e a barra
export function winsDaPartida(lances) {
  if (!lances.length) return [];
  return [lances[0].win_antes, ...lances.map((l) => l.win_depois)];
}

// Próximo lance (ply) depois de `visto` que é um erro ou capivarada de `cor`; volta ao começo no fim. null = nenhum
export function proximoErro(lances, cor, visto) {
  const erros = lances.filter((l) => l.cor === cor && ERROS.includes(l.classificacao)).map((l) => l.ply);
  if (!erros.length) return null;
  return erros.find((ply) => ply > visto) ?? erros[0];
}

// Pontos (x, y) do gráfico: x de 0 a largura (um ponto por posição), y = 0 no topo (100% das brancas)
export function pontosDoGrafico(wins, largura, altura) {
  const passo = wins.length > 1 ? largura / (wins.length - 1) : 0;
  return wins.map((w, i) => [i * passo, altura * (1 - Math.max(0, Math.min(100, w)) / 100)]);
}

// Posição (ply) mais perto de um x clicado no gráfico
export function plyNoGrafico(x, largura, total) {
  if (total <= 0 || largura <= 0) return 0;
  return Math.max(0, Math.min(total, Math.round((x / largura) * total)));
}

// Texto vindo do servidor dentro de HTML (as frases dos motivos, subfase 2.3)
export function escaparHtml(texto) {
  return String(texto ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
}

// O lance tem um motivo de `tipo` ("mate", "garfo"…) do lado `lado` ("jogado" ou "melhor")?
export function temMotivo(lance, tipo, lado) {
  return (lance?.motivos || []).some((m) => m.tipo === tipo && m.lance === lado);
}
