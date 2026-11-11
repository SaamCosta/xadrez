// Contas e textos do treino de aberturas (4.3), sem DOM. Testados por testes/js/aberturas.test.mjs.
import { sanParaPt } from './notacao.js';

// "3. Bc4" (lance das brancas) ou "3… Bc5" (das pretas). `ply` = índice do lance a partir da posição inicial.
export function rotuloLance(ply, san) {
  const numero = Math.floor(ply / 2) + 1;
  return `${numero}${ply % 2 === 0 ? '.' : '…'} ${sanParaPt(san)}`;
}

// Os lances de uma linha, numerados em português: "1. e4 e5 2. Cf3 Cc6 3. Bc4"
export function textoDaLinha(sans) {
  return sans.map((san, ply) => (ply % 2 === 0 ? `${ply / 2 + 1}. ${sanParaPt(san)}` : sanParaPt(san))).join(' ');
}

// "12/11" a partir de "2026-11-12"
export function dataCurta(iso) {
  if (!iso) return '';
  const [, mes, dia] = iso.split('-');
  return `${dia}/${mes}`;
}

function diasEntre(deIso, ateIso) {
  return Math.round((Date.parse(`${ateIso}T00:00:00Z`) - Date.parse(`${deIso}T00:00:00Z`)) / 86400000);
}

// "amanhã", "em 3 dias (14/11)"
export function quando(iso, hojeIso) {
  const dias = diasEntre(hojeIso, iso);
  if (dias <= 0) return 'hoje';
  if (dias === 1) return 'amanhã';
  return `em ${dias} dias (${dataCurta(iso)})`;
}

// O que aconteceu com a posição na repetição espaçada, depois de uma resposta certa
export function textoSituacao(situacao, hojeIso) {
  if (!situacao) return '';
  if (situacao.dominada && situacao.mudou) return 'Posição dominada! Ela sai da revisão.';
  if (!situacao.mudou) return '';
  if (situacao.nova) return `Posição nova: ela volta ${quando(situacao.proxima, hojeIso)} para você conferir se lembrou.`;
  return `Ela volta ${quando(situacao.proxima, hojeIso)}.`;
}

// A revisão do dia, para a lista de aberturas
export function textoRevisao(revisao) {
  if (revisao.pendentes) {
    return revisao.pendentes === 1 ? '1 posição para revisar hoje' : `${revisao.pendentes} posições para revisar hoje`;
  }
  if (revisao.proxima) return `Nada para revisar hoje. A próxima revisão é ${quando(revisao.proxima, revisao.data)}.`;
  return 'Pratique uma linha: cada posição que você jogar entra na revisão (volta em 1, 3, 7 e 14 dias).';
}

// Como as estrelas da abertura são contadas (o mesmo que treino_aberturas.estrelas_da_abertura)
export const REGRA_ESTRELAS_ABERTURA = '1 estrela: viu todas as linhas. 2: praticou todas. 3: praticou todas sem errar.';

// "3 de 7 linhas vistas"
export function textoAndamento(abertura) {
  const partes = [`${abertura.vistas} de ${abertura.linhas} linhas vistas`];
  if (abertura.praticadas) partes.push(`${abertura.praticadas} ${abertura.praticadas === 1 ? 'praticada' : 'praticadas'}`);
  if (abertura.dominadas) partes.push(`${abertura.dominadas} ${abertura.dominadas === 1 ? 'posição dominada' : 'posições dominadas'}`);
  return partes.join(' · ');
}

// O resultado de uma linha praticada
export function textoFimPratica(fim) {
  if (!fim.erros) return 'Linha completa, sem nenhum erro!';
  return fim.erros === 1 ? 'Linha completa, com 1 erro.' : `Linha completa, com ${fim.erros} erros.`;
}

// A peça promovida, se o lance for de um peão até a última fileira (raro na abertura, mas possível)
export function ucidoLance(origem, destino, peca) {
  const promove = peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1');
  return origem + destino + (promove ? 'q' : '');
}
