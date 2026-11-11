// Contas e textos do treino de finais (4.4), sem DOM. Testados por testes/js/finais.test.mjs.

// Como as estrelas são contadas (o mesmo que o servidor: progresso_finais.estrelas_do_resultado)
export const REGRA_ESTRELAS_FINAL = '1 estrela ao cumprir o objetivo; 2 sem a seta do computador; 3 = dominado (3 vezes seguidas sem a seta).';

const plural = (n, um, varios) => (n === 1 ? `1 ${um}` : `${n} ${varios}`);

// O objetivo, para mostrar acima do tabuleiro
export function textoObjetivoFinal(objetivo) {
  const lances = plural(objetivo.lances, 'lance', 'lances');
  return {
    mate: `Dê xeque-mate em até ${lances}.`,
    promover: `Promova o peão em até ${lances} (sem perder a peça nova).`,
    empatar: `Segure o empate por ${lances} (ou empate antes).`,
  }[objetivo.tipo] || '';
}

// "Lance 3 de 30" (enquanto joga) ou "3 lances jogados" (no fim)
export function textoContagemFinal(jogo) {
  if (jogo.situacao !== 'jogando') return `${plural(jogo.lances, 'lance jogado', 'lances jogados')} de ${jogo.limite}`;
  return `Lance ${Math.min(jogo.lances + 1, jogo.limite)} de ${jogo.limite}`;
}

// O andamento de um final na lista e na tela de treino
export function textoProgressoFinal(progresso) {
  const { status, sucessos_seguidos: seguidos, para_dominar: meta, tentativas } = progresso;
  if (status === 'dominado') return 'Dominado ✓';
  if (!tentativas) return 'Ainda não treinado';
  if (seguidos > 0) return `${seguidos} de ${meta} sucessos seguidos para dominar`;
  return status === 'vencido' ? `Já cumpriu · faça ${meta} seguidos sem a seta para dominar` : `${plural(tentativas, 'tentativa', 'tentativas')}, nenhum sucesso ainda`;
}

// O que a tentativa mudou no progresso (o `resultado` gravado pelo servidor)
export function textoResultado(resultado) {
  if (!resultado) return '';
  if (resultado.dominou_agora) return `Final dominado! Foram ${resultado.para_dominar} sucessos seguidos sem a seta.`;
  if (!resultado.sucesso) {
    if (resultado.status === 'dominado') return 'Este final continua dominado.';
    if (resultado.sucessos_antes > 0) return `A sequência de ${plural(resultado.sucessos_antes, 'sucesso', 'sucessos')} voltou a zero.`;
    return 'Ainda não foi desta vez neste final.';
  }
  if (resultado.com_seta) return 'Valeu, mas com a seta do computador: não conta para o "dominado". Tente sem ela.';
  if (resultado.status === 'dominado') return 'Mais um sucesso num final que você já domina.';
  const falta = resultado.para_dominar - resultado.sucessos_seguidos;
  return `${resultado.sucessos_seguidos} de ${resultado.para_dominar} sucessos seguidos: ${falta === 1 ? 'falta mais um' : `faltam mais ${falta}`} para dominar.`;
}

// O botão da dica: a próxima é uma frase da técnica ou a seta do computador
export function rotuloDica(proxima) {
  return proxima === 'seta' ? 'Dica: seta do computador' : 'Dica: a técnica';
}
