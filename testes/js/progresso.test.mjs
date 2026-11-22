// Testes das contas e textos do painel de progresso (5.4). Rodados pelo pytest (test_notacao_js.py) se o Node existir.
import assert from 'node:assert/strict';
import {
  dataCompleta, diaMes, escalaY, indiceMaisPerto, notaErros, notaPrecisao, notaRatingPartidas, plural, porcentagem,
  seriesDaPrecisao, textoDias, textoEstrelas, textoPlacarNivel, textoRatingPartidas, textoResultado, trechos,
} from '../../app/web/js/progresso-comum.js';

assert.equal(plural(1, 'dia', 'dias'), '1 dia');
assert.equal(plural(3, 'dia', 'dias'), '3 dias');

assert.equal(textoRatingPartidas({ jogos: 0, valor: null }), '—');
assert.equal(textoRatingPartidas({ jogos: 4, valor: 873, provisorio: true }), '873?');
assert.equal(textoRatingPartidas({ jogos: 40, valor: 1210, provisorio: false }), '1210');
assert.match(notaRatingPartidas({ jogos: 0, fora: {} }), /Jogue uma partida/);
assert.equal(notaRatingPartidas({ jogos: 37, fora: { posicao: 3, curta: 3 } }), '37 partidas contra o computador (6 fora da conta)');
assert.equal(notaRatingPartidas({ jogos: 1, fora: { posicao: 0, curta: 0 } }), '1 partida contra o computador');

assert.equal(diaMes('2026-11-16'), '16/11');
assert.equal(diaMes('2026-11-16T10:00:00'), '16/11');
assert.equal(dataCompleta('2026-11-16 13:25:24'), '16/11/2026');
assert.equal(textoResultado(1), 'vitória');
assert.equal(textoResultado(0.5), 'empate');
assert.equal(textoResultado(0), 'derrota');
assert.equal(porcentagem(0.5), '50%');

assert.equal(textoDias({ dias: 0, total_dias: 0, hoje_feito: false }), 'Estude hoje para começar.');
assert.equal(textoDias({ dias: 0, total_dias: 5, hoje_feito: false }), 'Estude hoje para começar uma nova sequência.');
assert.equal(textoDias({ dias: 1, total_dias: 5, hoje_feito: true }), '1 dia, contando hoje');
assert.equal(textoDias({ dias: 4, total_dias: 5, hoje_feito: false }), '4 dias seguidos · estude hoje para não perder');

// Escala do eixo Y: marcas redondas que cobrem os valores, com piso e teto
const e = escalaY([381, 958]);
assert.ok(e.min <= 381 && e.max >= 958);
assert.ok(e.marcas.length >= 3 && e.marcas.length <= 7, String(e.marcas));
assert.ok(e.marcas.every((m) => m % 50 === 0), String(e.marcas));
const p = escalaY([76.6, 91.8], { piso: 0, teto: 100 });
assert.ok(p.min >= 0 && p.max <= 100 && p.min <= 76.6 && p.max >= 91.8, JSON.stringify(p));
const um = escalaY([800]);
assert.ok(um.min < 800 && um.max > 800);
assert.deepEqual(escalaY([]).marcas.length > 0, true);

assert.equal(indiceMaisPerto(44, 10, 44, 314), 0);
assert.equal(indiceMaisPerto(314, 10, 44, 314), 9);
assert.equal(indiceMaisPerto(500, 10, 44, 314), 9);
assert.equal(indiceMaisPerto(-20, 10, 44, 314), 0);
assert.equal(indiceMaisPerto(180, 10, 44, 314), 5);
assert.equal(indiceMaisPerto(100, 1, 44, 314), 0);

assert.deepEqual(trechos([1, 2, null, 3, null, null, 4, 5]), [[[0, 1], [1, 2]], [[3, 3]], [[6, 4], [7, 5]]]);
assert.deepEqual(trechos([null, null]), []);

const precisao = {
  semanas: [
    { semana: '2026-11-09', app: { media: 76.6, partidas: 29 }, importadas: { media: null, partidas: 0 } },
    { semana: '2026-11-16', app: { media: null, partidas: 0 }, importadas: { media: 91.5, partidas: 5 } },
  ],
  curtas_fora: 9, antes_do_grafico: 0, lances_minimos: 15,
};
const s = seriesDaPrecisao(precisao);
assert.deepEqual(s.rotulos, ['09/11', '16/11']);
assert.deepEqual(s.app, [76.6, null]);
assert.deepEqual(s.importadas, [null, 91.5]);
assert.ok(s.temApp && s.temImportadas);
assert.match(notaPrecisao(precisao), /9 partidas curtas ficaram de fora \(menos de 15 lances seus/);
assert.doesNotMatch(notaPrecisao({ ...precisao, curtas_fora: 0 }), /curtas/);
assert.match(notaPrecisao({ ...precisao, antes_do_grafico: 1 }), /1 partida mais antiga não aparece/);

assert.equal(notaErros({ total: 0 }), '');
assert.equal(notaErros({ total: 203, analisadas: 50, analisadas_importadas: 10, sem_motivo: 148 }),
  '203 erros e capivaradas seus em 50 partidas analisadas (10 importadas). 148 não têm um motivo tático claro (erros de posição, planos, avaliação).');
assert.equal(notaErros({ total: 1, analisadas: 1, analisadas_importadas: 0, sem_motivo: 0 }), '1 erro ou capivarada seus em 1 partida analisada.');
assert.match(notaErros({ total: 3, analisadas: 2, analisadas_importadas: 2, sem_motivo: 1 }), /\(todas importadas\)\. 1 não tem/);

assert.equal(textoPlacarNivel({ vitorias: 3, empates: 0, derrotas: 1 }), '3 vitórias · 1 derrota');
assert.equal(textoEstrelas(2), '★★☆');

console.log('progresso-comum.js: ok');
