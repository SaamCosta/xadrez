// Testes dos textos das lições (4.1). Rodados pelo pytest (test_notacao_js.py) se o Node existir.
import assert from 'node:assert/strict';
import {
  acaoDaLicao, comArtigo, frasePorEstrelas, marcas, porcentagemDoPasso, textoContagem, textoCurto, textoEstrelas, textoFalhas,
  textoObjetivo, textoParaHtml,
} from '../../app/web/js/licoes-comum.js';

assert.equal(textoParaHtml('Um **peão** vale 1.'), '<p>Um <strong>peão</strong> vale 1.</p>');
assert.equal(textoParaHtml('a\nb\n\nc'), '<p>a<br>b</p><p>c</p>');
assert.equal(textoParaHtml('- um\n- **dois**'), '<ul><li>um</li><li><strong>dois</strong></li></ul>');
assert.equal(textoParaHtml('1. capturar\n2. fugir'), '<ol><li>capturar</li><li>fugir</li></ol>');
assert.equal(textoParaHtml('<b>x</b> & "y"'), '<p>&lt;b&gt;x&lt;/b&gt; &amp; &quot;y&quot;</p>');
assert.equal(textoParaHtml(''), '');
assert.equal(textoCurto('um **garfo** <b>\nok'), 'um <strong>garfo</strong> &lt;b&gt; ok');
assert.equal(textoCurto(''), '');

assert.equal(textoEstrelas(2), '★★☆');
assert.equal(textoEstrelas(0), '☆☆☆');
assert.equal(textoEstrelas(5), '★★★');
assert.equal(frasePorEstrelas(3), 'Perfeito! Sem nenhum erro nem dica.');
assert.equal(textoFalhas(0, 0), 'Sem erros nem dicas');
assert.equal(textoFalhas(1, 2), '1 erro e 2 dicas');
assert.equal(textoFalhas(3, 0), '3 erros');

assert.equal(comArtigo('torre'), 'a torre');
assert.equal(comArtigo('cavalo'), 'o cavalo');

assert.equal(textoObjetivo({ tipo: 'mate', lances: 15 }), 'Dê xeque-mate em até 15 lances.');
assert.equal(textoObjetivo({ tipo: 'nao_perder', lances: 1 }), 'Jogue 1 lance sem perder material.');
assert.equal(textoObjetivo({ tipo: 'promover', lances: 8 }), 'Promova um peão em até 8 lances.');
assert.equal(textoContagem({ lances: 2, limite: 15 }), 'Lance 3 de 15');
assert.equal(textoContagem({ lances: 15, limite: 15 }), 'Lance 15 de 15');
// Depois de uma falha (7.1): o lance em que ela aconteceu, não um a mais
assert.equal(textoContagem({ lances: 2, limite: 15, falhou: true }), 'Lance 2 de 15');
assert.equal(textoContagem({ lances: 15, limite: 15, falhou: true }), 'Lance 15 de 15');

assert.deepEqual(marcas([{ de: 'e2', para: 'e4', cor: 'green' }], [{ casa: 'f7', cor: 'red' }]),
  [{ orig: 'e2', dest: 'e4', brush: 'green' }, { orig: 'f7', brush: 'red' }]);
assert.deepEqual(marcas(), []);

assert.deepEqual(acaoDaLicao({ situacao: 'bloqueada' }), { texto: 'Bloqueada', pode: false });
assert.equal(acaoDaLicao({ situacao: 'concluida' }).texto, 'Refazer');
assert.equal(porcentagemDoPasso(0, 10, false), 0);
assert.equal(porcentagemDoPasso(4, 8, true), 63);
assert.equal(porcentagemDoPasso(0, 0, false), 0);

console.log('licoes.test.mjs: ok');
