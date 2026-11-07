// Conversão da notação algébrica (SAN) entre inglês e português.
// O PGN usa inglês (K, Q, R, B, N); na tela os lances aparecem em português:
// R (rei), D (dama), T (torre), B (bispo), C (cavalo). Ex.: Nf3 -> Cf3, e8=Q -> e8=D.
// Em SAN, maiúsculas só aparecem como peça; as colunas são minúsculas.

export const EN_PARA_PT = { K: 'R', Q: 'D', R: 'T', B: 'B', N: 'C' };
export const PT_PARA_EN = Object.fromEntries(Object.entries(EN_PARA_PT).map(([en, pt]) => [pt, en]));

export const NOMES_PECAS = { k: 'rei', q: 'dama', r: 'torre', b: 'bispo', n: 'cavalo', p: 'peão' };

function trocarPecas(san, tabela) {
  if (san.startsWith('O-O') || san.startsWith('0-0')) return san;
  return [...san].map((letra) => tabela[letra] ?? letra).join('');
}

export function sanParaPt(san) {
  return trocarPecas(san, EN_PARA_PT);
}

export function ptParaSan(lance) {
  return trocarPecas(lance, PT_PARA_EN);
}
