// Testes dos textos da IA (5.1). Rodados pelo pytest (test_notacao_js.py) se o Node existir.
import assert from 'node:assert/strict';
import {
  avisoEstadoIa, moverNaOrdem, rotuloOrigem, textoChave, textoIaHtml, textoProfundidade,
} from '../../app/web/js/ia-comum.js';

assert.equal(textoChave({ chave_configurada: false }), 'Sem chave');
assert.equal(textoChave({ chave_configurada: true, chave_final: 'abcd' }), 'Chave configurada (termina em …abcd)');
assert.equal(textoChave({ chave_configurada: true, chave_final: null }), 'Chave configurada');

assert.deepEqual(moverNaOrdem(['groq', 'openrouter', 'nvidia'], 'nvidia', -1), ['groq', 'nvidia', 'openrouter']);
assert.deepEqual(moverNaOrdem(['groq', 'openrouter', 'nvidia'], 'groq', -1), ['groq', 'openrouter', 'nvidia']);
assert.deepEqual(moverNaOrdem(['groq', 'openrouter', 'nvidia'], 'groq', 1), ['openrouter', 'groq', 'nvidia']);
assert.deepEqual(moverNaOrdem(['groq', 'openrouter', 'nvidia'], 'nvidia', 1), ['groq', 'openrouter', 'nvidia']);

assert.equal(avisoEstadoIa({ ligada: false, com_chave: 2 }), 'A IA está desligada.');
assert.equal(avisoEstadoIa({ ligada: true, com_chave: 0 }), 'Nenhum provedor de IA tem chave.');
assert.equal(avisoEstadoIa({ ligada: true, com_chave: 1 }), '');
assert.equal(avisoEstadoIa(null), '');

assert.equal(textoIaHtml('1. Cuide da <dama>.\n\n2. Roque cedo.'), '<p>1. Cuide da &lt;dama&gt;.</p><p>2. Roque cedo.</p>');
assert.equal(textoIaHtml(''), '');
assert.equal(rotuloOrigem({ origem: 'ia', nome: 'Groq' }), 'Professor (IA, Groq)');
assert.equal(rotuloOrigem({ origem: 'automatica' }), 'Explicação automática do app');
assert.equal(textoProfundidade(16), '16 (padrão)');
assert.equal(textoProfundidade(10), '10 (rápida, menos precisa)');
assert.equal(textoProfundidade(20), '20 (mais lenta e mais precisa)');
console.log('ia.test.mjs ok');
