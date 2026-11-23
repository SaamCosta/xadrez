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
// Numa partida de outras pessoas (8.1, de um PGN) o resultado é pela cor: "Brancas venceram"
export function resultadoDoJogador({ em_andamento: andamento, vencedor, de_outros: deOutros, resultado }) {
  if (andamento) return { texto: 'Em andamento', classe: 'res-andamento' };
  if (deOutros) {
    if (resultado === '1-0') return { texto: 'Brancas venceram', classe: 'res-outros' };
    if (resultado === '0-1') return { texto: 'Pretas venceram', classe: 'res-outros' };
    return { texto: 'Empate', classe: 'res-empate' };
  }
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

// ---- Partidas importadas do Lichess e do Chess.com (subfase 5.3) --------------------------------

export const NOME_SITE = { app: 'Este app', lichess: 'Lichess', chesscom: 'Chess.com', pgn: 'Arquivo PGN' };
export const NOME_RITMO = {
  ultraBullet: 'ultrabullet', bullet: 'bullet', blitz: 'blitz', rapid: 'rápida', classical: 'clássica',
  daily: 'diária', correspondence: 'correspondência',
};

export const MOTIVOS_FIM = {
  'xeque-mate': 'xeque-mate', afogamento: 'afogamento', 'material insuficiente': 'material insuficiente',
  repetição: 'repetição', '50 lances': 'regra dos 50 lances', desistência: 'desistência',
  'empate combinado': 'empate combinado', tempo: 'tempo', abandono: 'abandono', derrota: 'derrota',
  'trapaça detectada': 'trapaça detectada',
};

// "Fulano (1450)" para uma pessoa; "Nível 3 · Aprendiz" para o computador do app
// Numa partida de outras pessoas (8.1): "Brancas × Pretas" (os dois nomes do PGN)
export function textoAdversario(p) {
  const a = p.adversario;
  if (!a?.humano) return p.nivel ? `Nível ${p.nivel.numero} · ${p.nivel.nome}` : 'Computador';
  if (a.de_outros) return `${a.conta || 'Brancas'} × ${a.nome || 'Pretas'}`;
  return a.rating ? `${a.nome} (${a.rating})` : a.nome;
}

// O tempo da partida: "3+2", "Sem relógio" ou, numa importada sem relógio de partida, o ritmo ("diária")
export function textoTempo(p) {
  if (p.relogio) return p.relogio;
  const ritmo = p.adversario?.ritmo;
  return ritmo ? (NOME_RITMO[ritmo] || ritmo) : 'Sem relógio';
}

// Onde a partida foi jogada: "Treino"/"Livre" (no app) ou o site
export function textoOnde(p) {
  if (p.modo === 'importada') return NOME_SITE[p.origem] || p.origem;
  return p.modo === 'treino' ? 'Treino' : 'Livre';
}

// Debaixo do campo de usuário nas Configurações
export function textoConta(conta) {
  if (!conta.usuario) return 'Nenhum usuário gravado.';
  if (!conta.ultima_em) return 'Ainda não importou nenhuma partida deste usuário.';
  return `Última importação: ${formatarData(conta.ultima_em)}.`;
}

function plural(n, um, varios) {
  return `${n} ${n === 1 ? um : varios}`;
}

// O resumo de um site depois (ou durante) a importação
export function textoImportacaoSite(s) {
  const nome = s.nome;
  if (s.estado === 'sem_usuario') return `${nome}: ${s.mensagem}`;
  if (s.estado === 'esperando') return `${nome}: na fila…`;
  if (s.estado === 'importando' && !s.lidas) return `${nome}: buscando as partidas…`;
  const partes = [];
  if (s.estado === 'importando') partes.push(plural(s.lidas, 'partida lida', 'partidas lidas'));
  if (s.novas || s.estado !== 'importando') partes.push(s.novas ? plural(s.novas, 'nova', 'novas') : 'nenhuma nova');
  if (s.repetidas) partes.push(`${plural(s.repetidas, 'já estava', 'já estavam')} no app`);
  if (s.ignoradas) {
    const motivos = Object.keys(s.motivos_ignoradas || {}).join(', ');
    partes.push(`${plural(s.ignoradas, 'ficou', 'ficaram')} de fora${motivos ? ` (${motivos})` : ''}`);
  }
  let texto = `${nome}: ${partes.join(', ')}.`;
  if (s.estado === 'erro') texto = `${nome}: ${s.mensagem}${s.novas ? ` (${plural(s.novas, 'partida nova entrou', 'partidas novas entraram')} antes disso.)` : ''}`;
  if (s.estado === 'cancelada') texto += ' Importação cancelada.';
  if (s.mais) texto += ' Ainda há partidas novas: clique de novo para trazer mais.';
  return texto;
}
