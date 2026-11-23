// Testes das contas e textos dos puzzles (3.2). Rodados pelo pytest (test_notacao_js.py) se o Node existir.
import assert from 'node:assert/strict';
import {
  dataCurta, diasEntre, nomePeca, notaSequencia, pecaComArtigo, quandoVolta, resumoRevisao, textoDiferenca, textoHoje, textoRating,
  textoRevisaoDoFim, textoSequencia, textoTaxa, tituloDoFim, urlAnalise,
} from '../../app/web/js/puzzles-comum.js';

assert.equal(nomePeca('knight'), 'cavalo');
assert.equal(pecaComArtigo('rook'), 'a torre');
assert.equal(pecaComArtigo('bishop'), 'o bispo');

assert.equal(textoRating({ valor: 812, provisorio: true }), '812?');
assert.equal(textoRating({ valor: 1250, provisorio: false }), '1250');
assert.equal(textoDiferenca(14), '+14');
assert.equal(textoDiferenca(-9), '−9');
assert.equal(textoDiferenca(0), '±0');

assert.equal(textoSequencia({ dias: 0, hoje_feito: false }), 'Faça um puzzle hoje para começar uma sequência.');
assert.equal(textoSequencia({ dias: 1, hoje_feito: true }), '1 dia');
assert.equal(textoSequencia({ dias: 4, hoje_feito: true }), '4 dias seguidos');
assert.match(textoSequencia({ dias: 4, hoje_feito: false }), /não perder/);
assert.equal(notaSequencia({ dias: 0, hoje_feito: false }), 'Faça um puzzle hoje para começar.');
assert.equal(notaSequencia({ dias: 2, hoje_feito: true }), 'Você já treinou hoje.');
assert.equal(notaSequencia({ dias: 2, hoje_feito: false }), 'Faça um hoje para não perder.');
assert.equal(textoHoje({ feitos: 0, certos: 0 }), 'Nenhum puzzle ainda');
assert.equal(textoHoje({ feitos: 1, certos: 1 }), '1 puzzle · 1 certo');
assert.equal(textoHoje({ feitos: 5, certos: 3 }), '5 puzzles · 3 certos');

assert.equal(textoTaxa({ tentativas: 0, acertos: 0 }), 'ainda não fez');
assert.equal(textoTaxa({ tentativas: 5, acertos: 3 }), '3 de 5 (60%)');

assert.equal(dataCurta('2026-11-12'), '12/11');
assert.equal(diasEntre('2026-11-09', '2026-11-12'), 3);
assert.equal(diasEntre('2026-12-31', '2027-01-01'), 1);
assert.equal(quandoVolta('2026-11-10', '2026-11-09'), 'amanhã');
assert.equal(quandoVolta('2026-11-16', '2026-11-09'), 'em 7 dias (16/11)');
assert.equal(quandoVolta('2026-11-09', '2026-11-09'), 'hoje');

assert.equal(resumoRevisao({ pendentes: 2, na_fila: 3, proxima: '2026-11-12' }, '2026-11-09'), '2 puzzles para revisar hoje.');
assert.equal(resumoRevisao({ pendentes: 1, na_fila: 1, proxima: null }, '2026-11-09'), '1 puzzle para revisar hoje.');
assert.equal(resumoRevisao({ pendentes: 0, na_fila: 1, proxima: '2026-11-10' }, '2026-11-09'), 'Nada para hoje. O próximo volta amanhã.');
assert.match(resumoRevisao({ pendentes: 0, na_fila: 0, proxima: null }, '2026-11-09'), /1, 3, 7 e 14 dias/);

assert.equal(textoRevisaoDoFim(null, true, '2026-11-09'), '');
assert.equal(textoRevisaoDoFim({ proxima: null, intervalo: null, saiu: false }, true, '2026-11-09'), '');
assert.equal(textoRevisaoDoFim({ proxima: '2026-11-10', intervalo: 1, saiu: false }, false, '2026-11-09'),
  'Ele volta para você revisar amanhã.');
assert.equal(textoRevisaoDoFim({ proxima: '2026-11-12', intervalo: 3, saiu: false }, true, '2026-11-09'),
  'Acertou na revisão! Ele volta em 3 dias (12/11) para fixar.');
assert.match(textoRevisaoDoFim({ proxima: null, intervalo: null, saiu: true }, true, '2026-11-09'), /saiu da lista/);

assert.equal(tituloDoFim({ acertou: true }), 'Muito bem, resolvido!');
assert.equal(tituloDoFim({ acertou: false, viu_solucao: true, dica: false, erros: 0 }), 'Esta é a solução');
assert.equal(tituloDoFim({ acertou: false, viu_solucao: false, dica: true, erros: 0 }), 'Resolvido com dica');
assert.equal(tituloDoFim({ acertou: false, viu_solucao: false, dica: false, erros: 2 }), 'Resolvido, depois de errar');

const url = urlAnalise({ fen_antes: 'k7/8/2K5/8/4Q3/5p2/8/8 b - - 0 1', lance_adversario: 'a8b8', solucao: ['c6b6', 'b8c8', 'e4e8'], cor: 'brancas' });
assert.ok(url.startsWith('#/analise?'));
const parametros = new URLSearchParams(url.split('?')[1]);
assert.equal(parametros.get('fen'), 'k7/8/2K5/8/4Q3/5p2/8/8 b - - 0 1');
assert.equal(parametros.get('lances'), 'a8b8,c6b6,b8c8,e4e8');
assert.equal(parametros.get('cor'), 'brancas');
assert.equal(parametros.get('ver'), '1');

console.log('puzzles-comum: ok');
