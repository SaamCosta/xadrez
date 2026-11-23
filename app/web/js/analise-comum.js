// Contas e textos do Tabuleiro de análise e de Minhas posições (8.1), sem DOM.
// Testados por testes/js/analise.test.mjs.
import { sanParaPt } from './notacao.js';
import { textoAvaliacao } from './revisao-comum.js';

export const FEN_INICIAL = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
export const TABULEIRO_VAZIO = '8/8/8/8/8/8/8/8';

// As peças da paleta do "Montar posição", na ordem (rei, dama, torre, bispo, cavalo, peão)
export const PAPEIS = ['king', 'queen', 'rook', 'bishop', 'knight', 'pawn'];
export const NOME_PAPEL = { king: 'rei', queen: 'dama', rook: 'torre', bishop: 'bispo', knight: 'cavalo', pawn: 'peão' };
const LETRA = { king: 'k', queen: 'q', rook: 'r', bishop: 'b', knight: 'n', pawn: 'p' };

// O roque que o tabuleiro ainda permite (rei e torre nas casas iniciais), por lado: K Q (brancas) e k q (pretas)
export function roquesPossiveis(tabuleiro) {
  const casas = casasDoTabuleiro(tabuleiro);
  return {
    K: casas.e1 === 'K' && casas.h1 === 'R',
    Q: casas.e1 === 'K' && casas.a1 === 'R',
    k: casas.e8 === 'k' && casas.h8 === 'r',
    q: casas.e8 === 'k' && casas.a8 === 'r',
  };
}

// A parte das peças de um FEN → { e1: 'K', … } (letra do FEN em cada casa ocupada)
export function casasDoTabuleiro(tabuleiro) {
  const casas = {};
  const fileiras = (tabuleiro || '').split(' ')[0].split('/');
  fileiras.forEach((fileira, i) => {
    let coluna = 0;
    for (const c of fileira) {
      if (/\d/.test(c)) coluna += Number(c);
      else {
        casas[`${'abcdefgh'[coluna]}${8 - i}`] = c;
        coluna += 1;
      }
    }
  });
  return casas;
}

// As partes de um FEN completo: { tabuleiro, vez: 'w'|'b', roques: {K,Q,k,q}, enPassant, meio, numero }
export function partesDoFen(fen) {
  const [tabuleiro = TABULEIRO_VAZIO, vez = 'w', roque = '-', enPassant = '-', meio = '0', numero = '1'] =
    (fen || '').trim().split(/\s+/).filter(Boolean);
  return {
    tabuleiro,
    vez: vez === 'b' ? 'b' : 'w',
    roques: { K: roque.includes('K'), Q: roque.includes('Q'), k: roque.includes('k'), q: roque.includes('q') },
    enPassant,
    meio: Number(meio) || 0,
    numero: Math.max(1, Number(numero) || 1),
  };
}

// O FEN do editor: o tabuleiro, a vez e os roques marcados (só os que o tabuleiro permite). Sem en passant;
// a contagem dos 50 lances recomeça e o número do lance é o pedido (1 se não vier).
export function fenDoEditor({ tabuleiro, vez, roques, numero = 1 }) {
  const possiveis = roquesPossiveis(tabuleiro);
  const roque = ['K', 'Q', 'k', 'q'].filter((r) => roques?.[r] && possiveis[r]).join('') || '-';
  return `${tabuleiro} ${vez === 'b' ? 'b' : 'w'} ${roque} - 0 ${Math.max(1, Number(numero) || 1)}`;
}

// A letra do FEN de uma peça do chessground ({ color: 'white', role: 'knight' } → 'N')
export function letraDaPeca(peca) {
  const letra = LETRA[peca.role];
  return peca.color === 'white' ? letra.toUpperCase() : letra;
}

// O nome de uma peça da paleta: "cavalo branco", "dama preta"
export function nomeDaPeca(peca) {
  const nome = NOME_PAPEL[peca.role];
  const feminino = ['queen', 'rook'].includes(peca.role);
  const cor = peca.color === 'white' ? (feminino ? 'branca' : 'branco') : (feminino ? 'preta' : 'preto');
  return `${nome} ${cor}`;
}

// Uma linha da lista de partidas de um PGN: "Paul Morphy × Duke Karl · Paris, 1858 · 1-0 · 17 lances"
export function rotuloPartidaPgn(p) {
  const nomes = p.brancas || p.pretas ? `${p.brancas || '?'} × ${p.pretas || '?'}` : 'Partida sem nomes';
  const ano = (p.data || '').slice(0, 4);
  const onde = [p.evento, /^\d{4}$/.test(ano) ? ano : ''].filter(Boolean).join(', ');
  const lances = Math.ceil((p.lances?.length || 0) / 2);
  const resultado = p.resultado && p.resultado !== '*' ? p.resultado.replace('1/2-1/2', '½-½') : '';
  return [nomes, onde, resultado, `${lances} ${lances === 1 ? 'lance' : 'lances'}`].filter(Boolean).join(' · ');
}

// O resumo da importação de um arquivo PGN para Minhas partidas
export function textoImportacaoPgn(r) {
  const partes = [];
  partes.push(r.novas === 0 ? 'Nenhuma partida nova' : `${r.novas} ${r.novas === 1 ? 'partida nova' : 'partidas novas'}`);
  if (r.repetidas) partes.push(`${r.repetidas} já ${r.repetidas === 1 ? 'estava' : 'estavam'} aqui`);
  const fora = Object.entries(r.fora || {});
  const totalFora = fora.reduce((soma, [, n]) => soma + n, 0);
  if (totalFora) {
    const motivos = fora.map(([motivo, n]) => (fora.length > 1 ? `${motivo}: ${n}` : motivo)).join(', ');
    partes.push(`${totalFora} ${totalFora === 1 ? 'ficou' : 'ficaram'} de fora (${motivos})`);
  }
  let texto = `${partes.join(', ')}.`;
  if (r.sem_nome) {
    texto += ` Em ${r.sem_nome} ${r.sem_nome === 1 ? 'partida' : 'partidas'} o seu nome não apareceu: `
      + `${r.sem_nome === 1 ? 'ela ficou' : 'elas ficaram'} como de outras pessoas.`;
  }
  if (r.mais) texto += ` O arquivo tem mais de ${r.maximo} partidas: só as ${r.maximo} primeiras foram lidas.`;
  return texto;
}

// A avaliação do computador para o professor: "+1,2 · vantagem clara das brancas"
export function textoDaAvaliacao(av) {
  if (!av) return '';
  return `${textoAvaliacao(av)} · ${av.texto}`;
}

// A linha do computador em português, numerada a partir do FEN: "12. Cf3 Cc6 13. Bb5"
export function linhaEmPortugues(sans, fen) {
  const { vez, numero } = partesDoFen(fen);
  let n = numero;
  let pretas = vez === 'b';
  const partes = [];
  sans.forEach((san, i) => {
    if (!pretas) partes.push(`${n}.`);
    else if (i === 0) partes.push(`${n}...`);
    partes.push(sanParaPt(san));
    if (pretas) n += 1;
    pretas = !pretas;
  });
  return partes.join(' ');
}

// Uma posição salva numa linha curta para a lista: o começo da anotação (sem quebras), no máximo `max` letras
export function resumoAnotacao(texto, max = 140) {
  const limpo = (texto || '').replace(/\s+/g, ' ').trim();
  return limpo.length > max ? `${limpo.slice(0, max - 1).trimEnd()}…` : limpo;
}

// Quem tem a vez numa posição salva: "Brancas jogam" / "Pretas jogam"
export function textoVez(fen) {
  return partesDoFen(fen).vez === 'b' ? 'Pretas jogam' : 'Brancas jogam';
}

// As setas e círculos do chessground só com o que o servidor guarda ({ orig, dest?, brush })
export function desenhosParaSalvar(formas) {
  return (formas || []).filter((f) => f && f.orig).map((f) => {
    const item = { orig: f.orig, brush: f.brush || 'green' };
    if (f.dest && f.dest !== f.orig) item.dest = f.dest;
    return item;
  });
}

// O nome do arquivo do PGN baixado do tabuleiro (sem caracteres que o Windows recusa)
export function nomeDoArquivo(cabecalho) {
  const nomes = [cabecalho.White, cabecalho.Black].filter((n) => n && n !== '?');
  const base = nomes.length === 2 ? `${nomes[0]} x ${nomes[1]}` : 'análise';
  return `Xadrez - ${base}`.replace(/[<>:"/\\|?*]+/g, ' ').replace(/\s+/g, ' ').trim();
}

// Lê um arquivo .pgn escolhido na tela (FileReader: fica só na memória da página). PGN costuma ser UTF-8; um
// arquivo antigo em Latin-1 traz o caractere de substituição (U+FFFD): aí é lido de novo como windows-1252.
export function lerArquivoPgn(arquivo) {
  const ler = (codificacao) => new Promise((resolver, rejeitar) => {
    const leitor = new FileReader();
    leitor.onload = () => resolver(leitor.result);
    leitor.onerror = () => rejeitar(leitor.error);
    leitor.readAsText(arquivo, codificacao);
  });
  return ler('utf-8').then((texto) => (texto.includes('�') ? ler('windows-1252') : texto));
}
