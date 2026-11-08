// Testes das contas e textos da tela de revisão (2.2). Rodados pelo pytest (test_notacao_js.py) se o Node existir.
import assert from 'node:assert/strict';
import {
  descreverVantagem, escaparHtml, numeracao, plyNoGrafico, pontosDoGrafico, proximoErro, rotuloLance, textoAvaliacao, textoLinha,
  temMotivo, winsDaPartida,
} from '../../app/web/js/revisao-comum.js';

const INICIAL = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
const PRETAS_NO_3 = 'r1bqkbnr/pppp1ppp/2n5/4p3/2B1P3/5N2/PPPP1PPP/RNBQK2R b KQkq - 0 3';

assert.deepEqual(numeracao(INICIAL), { numero: 1, pretasComecam: false });
assert.deepEqual(numeracao(PRETAS_NO_3), { numero: 3, pretasComecam: true });

assert.equal(rotuloLance(1, 'e4', INICIAL), '1. e4');
assert.equal(rotuloLance(4, 'Qh4', INICIAL), '2... Dh4');
assert.equal(rotuloLance(1, 'Nf6', PRETAS_NO_3), '3... Cf6');
assert.equal(rotuloLance(2, 'Ng5', PRETAS_NO_3), '4. Cg5');

assert.equal(textoLinha('Nf3 Nc6 Bb5', INICIAL), '1. Cf3 Cc6 2. Bb5');
assert.equal(textoLinha('Nf6 Ng5 d5', PRETAS_NO_3), '3... Cf6 4. Cg5 d5');
assert.equal(textoLinha('', INICIAL), '');

assert.equal(textoAvaliacao({ cp: 123, mate: null }), '+1,2');
assert.equal(textoAvaliacao({ cp: -40, mate: null }), '−0,4');
assert.equal(textoAvaliacao({ cp: 3, mate: null }), '0,0');
assert.equal(textoAvaliacao({ cp: null, mate: 3 }), 'M3');
assert.equal(textoAvaliacao({ cp: null, mate: -2 }), '−M2');
assert.equal(textoAvaliacao({ cp: null, mate: 0 }), '#');

assert.equal(descreverVantagem(52), 'A posição está equilibrada.');
assert.equal(descreverVantagem(60), 'Vantagem pequena para as brancas.');
assert.equal(descreverVantagem(25), 'Vantagem clara para as pretas.');
assert.equal(descreverVantagem(95), 'As brancas estão ganhando.');

const lances = [
  { ply: 1, cor: 'brancas', classificacao: 'melhor', win_antes: 52, win_depois: 53 },
  { ply: 2, cor: 'pretas', classificacao: 'capivarada', win_antes: 53, win_depois: 95 },
  { ply: 3, cor: 'brancas', classificacao: 'erro', win_antes: 95, win_depois: 80 },
  { ply: 4, cor: 'pretas', classificacao: 'bom', win_antes: 80, win_depois: 81 },
  { ply: 5, cor: 'brancas', classificacao: 'capivarada', win_antes: 81, win_depois: 20 },
];
assert.deepEqual(winsDaPartida(lances), [52, 53, 95, 80, 81, 20]);
assert.equal(proximoErro(lances, 'brancas', 0), 3);
assert.equal(proximoErro(lances, 'brancas', 3), 5);
assert.equal(proximoErro(lances, 'brancas', 5), 3); // volta ao começo
assert.equal(proximoErro(lances, 'pretas', 2), 2);
assert.equal(proximoErro(lances.slice(0, 1), 'brancas', 0), null);

assert.deepEqual(pontosDoGrafico([100, 50, 0], 200, 80), [[0, 0], [100, 40], [200, 80]]);
assert.equal(plyNoGrafico(0, 200, 10), 0);
assert.equal(plyNoGrafico(104, 200, 10), 5);
assert.equal(plyNoGrafico(500, 200, 10), 10);

// Subfase 2.3
assert.equal(escaparHtml('a <b> & "c"'), 'a &lt;b&gt; &amp; &quot;c&quot;');
assert.equal(escaparHtml(null), '');
const comMate = { motivos: [{ lance: 'jogado', tipo: 'mate', em: 1 }, { lance: 'melhor', tipo: 'garfo' }] };
assert.equal(temMotivo(comMate, 'mate', 'jogado'), true);
assert.equal(temMotivo(comMate, 'mate', 'melhor'), false);
assert.equal(temMotivo({}, 'garfo', 'melhor'), false);
console.log('ok: revisão');
