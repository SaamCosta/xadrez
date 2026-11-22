// Testes dos textos do chat com o professor (5.2). Rodados pelo pytest (test_notacao_js.py) se o Node existir.
import assert from 'node:assert/strict';
import {
  avisoDaIa, chaveDaRevisao, MAX_PERGUNTA, pareceChave, problemaDaPergunta, sugestoes, textoCitados, tituloDaRevisao,
} from '../../app/web/js/chat-comum.js';

assert.ok(pareceChave('minha chave gsk_teste_1234567890abcd'));
assert.ok(pareceChave('sk-or-v1-abcdef123456') && pareceChave('nvapi-AAAA1111bbbb'));
assert.ok(pareceChave('Abc123Abc123Abc123Abc123Abc123Abc123'));
assert.ok(!pareceChave('Por que não posso jogar Cxe5? E o roque O-O-O?'));
assert.ok(!pareceChave('rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1'));

assert.equal(problemaDaPergunta('  '), 'Escreva uma pergunta.');
assert.match(problemaDaPergunta('a'.repeat(MAX_PERGUNTA + 1)), /pergunta curta/);
assert.match(problemaDaPergunta('chave gsk_teste_1234567890abcd'), /Configurações/);
assert.equal(problemaDaPergunta('Por que não Cxe5?'), '');

assert.equal(sugestoes(false).length, 3);
assert.ok(sugestoes(true).every((s) => !/melhor lance/i.test(s)));

assert.equal(textoCitados([]), '');
assert.equal(textoCitados([
  { texto: 'Cxe5', legal: true, classe: 'imprecisao' },
  { texto: 'Dxf7', legal: false, motivo: 'x' },
  { texto: 'Cxh4', legal: true, classe: 'melhor' },
  { texto: 'Cxh4', legal: true, jogado: true },
  { texto: 'd4', legal: true, classe: 'bom', no_lugar: true },
]), 'Conferido pelo computador: Cxe5?!, Dxf7 (não é permitido), Cxh4 (o melhor), Cxh4 (o lance jogado), '
  + 'd4 no lugar do último lance');

assert.equal(chaveDaRevisao(4, false), '4:0');
assert.equal(chaveDaRevisao(4, true), '4:1');
assert.equal(tituloDaRevisao(0, 'a posição inicial', false), 'Sobre a posição inicial da partida.');
assert.equal(tituloDaRevisao(5, '3. Cxh4', false), 'Sobre a posição depois de 3. Cxh4.');
assert.match(tituloDaRevisao(4, '3. Cxh4', true), /sem contar a resposta/);

assert.equal(avisoDaIa(null), null);
assert.match(avisoDaIa({ ligada: false, com_chave: 1 }), /desligada/);
assert.match(avisoDaIa({ ligada: true, com_chave: 0 }), /Nenhum provedor/);
assert.equal(avisoDaIa({ ligada: true, com_chave: 1 }), null);
console.log('chat: ok');
