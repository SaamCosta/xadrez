// Textos comuns às telas de partida: tempo do relógio, datas, resultado e ajudas.

// 185000 -> "3:05"; abaixo de 10 s mostra os décimos: 9400 -> "0:09.4"
export function formatarTempo(ms) {
  const total = Math.max(0, ms);
  if (total < 10_000) return `0:0${(Math.floor(total / 100) / 10).toFixed(1)}`;
  const segundos = Math.floor(total / 1000);
  const min = Math.floor(segundos / 60);
  return `${min}:${String(segundos % 60).padStart(2, '0')}`;
}

// "2026-11-07T19:30:12" -> "07/11/2026 19:30"
export function formatarData(iso) {
  if (!iso) return '';
  const [data, hora = ''] = iso.split('T');
  const [a, m, d] = data.split('-');
  return `${d}/${m}/${a}${hora ? ` ${hora.slice(0, 5)}` : ''}`;
}

// Resultado do ponto de vista do jogador: { texto, classe }
export function resultadoDoJogador({ em_andamento: andamento, vencedor }) {
  if (andamento) return { texto: 'Em andamento', classe: 'res-andamento' };
  if (vencedor === 'jogador') return { texto: 'Vitória', classe: 'res-vitoria' };
  if (vencedor === 'computador') return { texto: 'Derrota', classe: 'res-derrota' };
  return { texto: 'Empate', classe: 'res-empate' };
}

export function textoRelogio(relogio) {
  return relogio ? `${relogio} (min + s por lance)` : 'Sem relógio';
}

// Resumo das ajudas de um nível no modo Treino (tela "Nova partida")
export function resumoAjudas(a) {
  const partes = [];
  if (a.aviso === 'sempre') partes.push('avisa antes de você entregar uma peça');
  if (a.aviso === 'grandes') partes.push('avisa antes de perdas grandes (torre ou dama)');
  if (a.penduradas === 'sempre') partes.push('mostra suas peças em perigo e as ameaças do computador');
  if (a.penduradas === 'pedir') partes.push('mostra peças em perigo e ameaças quando você pedir');
  if (a.dicas === -1) partes.push('dá dicas à vontade');
  else if (a.dicas > 0) partes.push(`dá ${a.dicas} ${a.dicas === 1 ? 'dica' : 'dicas'}`);
  if (a.desfazer === -1) partes.push('deixa desfazer lances à vontade');
  else if (a.desfazer > 0) partes.push(`deixa desfazer ${a.desfazer} ${a.desfazer === 1 ? 'vez' : 'vezes'}`);
  if (!partes.length) return 'Neste nível não há ajudas, nem no Treino. Dá para ligar alguma na engrenagem ⚙ durante a partida.';
  const ultima = partes.pop();
  return `No Treino, este nível ${partes.length ? `${partes.join(', ')} e ${ultima}` : ultima}.`;
}
