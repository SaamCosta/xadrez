// Testes de app/web/js/finais-comum.js (rodados pelo test_notacao_js.py com o Node).
import assert from 'node:assert/strict';
import {
  rotuloDica, textoContagemFinal, textoObjetivoFinal, textoProgressoFinal, textoResultado,
} from '../../app/web/js/finais-comum.js';

assert.equal(textoObjetivoFinal({ tipo: 'mate', lances: 30 }), 'Dê xeque-mate em até 30 lances.');
assert.match(textoObjetivoFinal({ tipo: 'promover', lances: 1 }), /^Promova o peão em até 1 lance /);
assert.equal(textoObjetivoFinal({ tipo: 'empatar', lances: 12 }), 'Segure o empate por 12 lances (ou empate antes).');
assert.equal(textoObjetivoFinal({ tipo: 'outro', lances: 3 }), '');

assert.equal(textoContagemFinal({ lances: 0, limite: 30, situacao: 'jogando' }), 'Lance 1 de 30');
assert.equal(textoContagemFinal({ lances: 30, limite: 30, situacao: 'jogando' }), 'Lance 30 de 30');
assert.equal(textoContagemFinal({ lances: 1, limite: 30, situacao: 'cumpriu' }), '1 lance jogado de 30');
assert.equal(textoContagemFinal({ lances: 12, limite: 30, situacao: 'falhou' }), '12 lances jogados de 30');

const base = { para_dominar: 3, sucessos_seguidos: 0, tentativas: 0, status: 'novo' };
assert.equal(textoProgressoFinal(base), 'Ainda não treinado');
assert.equal(textoProgressoFinal({ ...base, tentativas: 2, status: 'tentado' }), '2 tentativas, nenhum sucesso ainda');
assert.equal(textoProgressoFinal({ ...base, tentativas: 3, status: 'vencido', sucessos_seguidos: 2 }), '2 de 3 sucessos seguidos para dominar');
assert.match(textoProgressoFinal({ ...base, tentativas: 3, status: 'vencido' }), /faça 3 seguidos sem a seta/);
assert.equal(textoProgressoFinal({ ...base, tentativas: 9, status: 'dominado' }), 'Dominado ✓');

const r = { para_dominar: 3, status: 'vencido', dominou_agora: false };
assert.equal(textoResultado(null), '');
assert.equal(textoResultado({ ...r, sucesso: true, com_seta: false, sucessos_seguidos: 1 }), '1 de 3 sucessos seguidos: faltam mais 2 para dominar.');
assert.equal(textoResultado({ ...r, sucesso: true, com_seta: false, sucessos_seguidos: 2 }), '2 de 3 sucessos seguidos: falta mais um para dominar.');
assert.match(textoResultado({ ...r, sucesso: true, com_seta: false, sucessos_seguidos: 3, status: 'dominado', dominou_agora: true }), /^Final dominado!/);
assert.match(textoResultado({ ...r, sucesso: true, com_seta: true, sucessos_seguidos: 0 }), /seta/);
assert.equal(textoResultado({ ...r, sucesso: false, sucessos_seguidos: 0, sucessos_antes: 2 }), 'A sequência de 2 sucessos voltou a zero.');
assert.equal(textoResultado({ ...r, sucesso: false, sucessos_seguidos: 0, sucessos_antes: 1 }), 'A sequência de 1 sucesso voltou a zero.');
assert.equal(textoResultado({ ...r, sucesso: false, sucessos_seguidos: 0, sucessos_antes: 0 }), 'Ainda não foi desta vez neste final.');
assert.equal(textoResultado({ ...r, sucesso: false, status: 'dominado' }), 'Este final continua dominado.');

assert.equal(rotuloDica('texto'), 'Dica: a técnica');
assert.equal(rotuloDica('seta'), 'Dica: seta do computador');

console.log('finais-comum: ok');
