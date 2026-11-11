// Testes de app/web/js/aberturas-comum.js (rodados pelo test_notacao_js.py com o Node).
import assert from 'node:assert/strict';
import {
  dataCurta, quando, rotuloLance, textoAndamento, textoDaLinha, textoFimPratica, textoRevisao, textoSituacao,
  ucidoLance,
} from '../../app/web/js/aberturas-comum.js';

assert.equal(rotuloLance(0, 'e4'), '1. e4');
assert.equal(rotuloLance(3, 'Nc6'), '2… Cc6');
assert.equal(rotuloLance(4, 'Bc4'), '3. Bc4');
assert.equal(textoDaLinha(['e4', 'e5', 'Nf3', 'Nc6', 'Bc4']), '1. e4 e5 2. Cf3 Cc6 3. Bc4');
assert.equal(textoDaLinha([]), '');

assert.equal(dataCurta('2026-11-14'), '14/11');
assert.equal(quando('2026-11-11', '2026-11-11'), 'hoje');
assert.equal(quando('2026-11-12', '2026-11-11'), 'amanhã');
assert.equal(quando('2026-11-14', '2026-11-11'), 'em 3 dias (14/11)');
assert.equal(quando('2026-12-02', '2026-11-30'), 'em 2 dias (02/12)');

const hoje = '2026-11-11';
assert.match(textoSituacao({ nova: true, mudou: true, proxima: '2026-11-12' }, hoje), /Posição nova.*amanhã/);
assert.equal(textoSituacao({ nova: false, mudou: true, proxima: '2026-11-18' }, hoje), 'Ela volta em 7 dias (18/11).');
assert.equal(textoSituacao({ dominada: true, mudou: true, proxima: null }, hoje), 'Posição dominada! Ela sai da revisão.');
assert.equal(textoSituacao({ nova: false, mudou: false, proxima: '2026-11-12' }, hoje), '');
assert.equal(textoSituacao(null, hoje), '');

assert.equal(textoRevisao({ pendentes: 1 }), '1 posição para revisar hoje');
assert.equal(textoRevisao({ pendentes: 4 }), '4 posições para revisar hoje');
assert.match(textoRevisao({ pendentes: 0, proxima: '2026-11-12', data: hoje }), /amanhã/);
assert.match(textoRevisao({ pendentes: 0, proxima: null, data: hoje }), /1, 3, 7 e 14 dias/);

assert.equal(textoAndamento({ vistas: 3, linhas: 7, praticadas: 0, dominadas: 0 }), '3 de 7 linhas vistas');
assert.equal(textoAndamento({ vistas: 1, linhas: 7, praticadas: 1, dominadas: 0 }), '1 de 7 linhas vistas · 1 praticada');
assert.equal(textoAndamento({ vistas: 7, linhas: 7, praticadas: 2, dominadas: 1 }),
  '7 de 7 linhas vistas · 2 praticadas · 1 posição dominada');

assert.equal(textoFimPratica({ erros: 0 }), 'Linha completa, sem nenhum erro!');
assert.equal(textoFimPratica({ erros: 2 }), 'Linha completa, com 2 erros.');

assert.equal(ucidoLance('e2', 'e4', { type: 'p' }), 'e2e4');
assert.equal(ucidoLance('a7', 'a8', { type: 'p' }), 'a7a8q');
assert.equal(ucidoLance('g1', 'f3', { type: 'n' }), 'g1f3');

console.log('aberturas-comum: ok');
