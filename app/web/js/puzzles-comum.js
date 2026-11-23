// Contas e textos dos puzzles (3.2), sem DOM: placar (rating, hoje, sequência), revisão, taxa por tema
// e o endereço do tabuleiro livre para analisar a posição. Testados por testes/js/puzzles.test.mjs.

const PECAS = { pawn: 'peão', knight: 'cavalo', bishop: 'bispo', rook: 'torre', queen: 'dama', king: 'rei' };
const ARTIGOS = { 'peão': 'o', cavalo: 'o', bispo: 'o', torre: 'a', dama: 'a', rei: 'o' };

export const TITULOS_MODO = { nivel: 'Puzzles do meu nível', tema: 'Por tema', revisao: 'Revisar erros' };

export function nomePeca(nome) {
  return PECAS[nome] || nome;
}

// "a torre", "o cavalo"
export function pecaComArtigo(nome) {
  const pt = nomePeca(nome);
  return `${ARTIGOS[pt] || 'a'} ${pt}`;
}

export function textoRating(rating) {
  return `${rating.valor}${rating.provisorio ? '?' : ''}`;
}

export function textoDiferenca(diferenca) {
  if (diferenca > 0) return `+${diferenca}`;
  if (diferenca < 0) return `−${-diferenca}`;
  return '±0';
}

export function textoSequencia(sequencia) {
  const { dias, hoje_feito: hojeFeito } = sequencia;
  if (dias === 0) return 'Faça um puzzle hoje para começar uma sequência.';
  const total = dias === 1 ? '1 dia' : `${dias} dias seguidos`;
  return hojeFeito ? total : `${total} · faça um hoje para não perder`;
}

// A nota embaixo do número de dias da sequência
export function notaSequencia(sequencia) {
  if (sequencia.dias === 0) return 'Faça um puzzle hoje para começar.';
  return sequencia.hoje_feito ? 'Você já treinou hoje.' : 'Faça um hoje para não perder.';
}

export function textoHoje(hoje) {
  if (hoje.feitos === 0) return 'Nenhum puzzle ainda';
  const puzzles = hoje.feitos === 1 ? '1 puzzle' : `${hoje.feitos} puzzles`;
  const certos = hoje.certos === 1 ? '1 certo' : `${hoje.certos} certos`;
  return `${puzzles} · ${certos}`;
}

// Taxa de acerto de primeira num tema: "3 de 5 (60%)"
export function textoTaxa(tema) {
  if (!tema.tentativas) return 'ainda não fez';
  return `${tema.acertos} de ${tema.tentativas} (${Math.round((100 * tema.acertos) / tema.tentativas)}%)`;
}

export function dataCurta(iso) {
  const [, mes, dia] = iso.split('-');
  return `${dia}/${mes}`;
}

// Diferença em dias entre duas datas AAAA-MM-DD
export function diasEntre(de, ate) {
  return Math.round((Date.parse(`${ate}T12:00:00Z`) - Date.parse(`${de}T12:00:00Z`)) / 86400000);
}

export function quandoVolta(iso, hoje) {
  const dias = diasEntre(hoje, iso);
  if (dias <= 0) return 'hoje';
  if (dias === 1) return 'amanhã';
  return `em ${dias} dias (${dataCurta(iso)})`;
}

// Texto do cartão "Revisar erros"
export function resumoRevisao(revisao, hoje) {
  if (revisao.pendentes === 1) return '1 puzzle para revisar hoje.';
  if (revisao.pendentes > 1) return `${revisao.pendentes} puzzles para revisar hoje.`;
  if (revisao.proxima) return `Nada para hoje. O próximo volta ${quandoVolta(revisao.proxima, hoje)}.`;
  return 'Os puzzles que você errar voltam depois de 1, 3, 7 e 14 dias, até você acertar.';
}

// O que acontece com o puzzle na revisão, depois de terminado
export function textoRevisaoDoFim(revisao, acertou, hoje) {
  if (!revisao) return '';
  if (revisao.saiu) return 'Você acertou na última revisão: este puzzle saiu da lista de erros.';
  if (!revisao.proxima) return '';
  const volta = quandoVolta(revisao.proxima, hoje);
  return acertou ? `Acertou na revisão! Ele volta ${volta} para fixar.` : `Ele volta para você revisar ${volta}.`;
}

// Título do fim do puzzle
export function tituloDoFim(fim) {
  if (fim.acertou) return 'Muito bem, resolvido!';
  if (fim.viu_solucao) return 'Esta é a solução';
  if (fim.dica && fim.erros === 0) return 'Resolvido com dica';
  return 'Resolvido, depois de errar';
}

// Tabuleiro de análise (8.1) com o puzzle carregado: a posição de antes do lance do adversário, o lance dele e a
// solução; a tela abre na posição em que o jogador estava na vez.
export function urlAnalise(puzzle) {
  const lances = [puzzle.lance_adversario, ...puzzle.solucao].join(',');
  const parametros = new URLSearchParams({ fen: puzzle.fen_antes, lances, cor: puzzle.cor, ver: '1' });
  return `#/analise?${parametros}`;
}
