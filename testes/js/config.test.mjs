// Testes dos textos de Configurações (6.1): tamanho das letras e backups. Rodados pelo pytest (test_notacao_js.py).
import assert from 'node:assert/strict';
import {
  aplicarFonte, opcoesFonte, pxDaFonte, resumoBackups, textoDataBackup, textoTamanho,
} from '../../app/web/js/config-comum.js';

const tamanhos = { normal: 16, muito_grande: 20, pequena: 14, grande: 18 };
assert.deepEqual(opcoesFonte(tamanhos).map((o) => o.nome), ['Pequena', 'Normal', 'Grande', 'Muito grande']);
assert.deepEqual(opcoesFonte(null), []);
assert.equal(pxDaFonte('grande', tamanhos), 18);
assert.equal(pxDaFonte('enorme', tamanhos), 16);

const falso = { documentElement: { dataset: {}, style: {} } };
aplicarFonte(falso, 'muito_grande', tamanhos);
assert.equal(falso.documentElement.dataset.fonte, 'muito_grande');
assert.equal(falso.documentElement.style.fontSize, '20px');

assert.equal(textoTamanho(300), '1 KB');
assert.equal(textoTamanho(512 * 1024), '512 KB');
assert.equal(textoTamanho(1.44 * 1024 * 1024), '1,4 MB');
assert.equal(textoDataBackup('2026-11-22T08:15:30'), '22/11/2026 às 08:15');
assert.equal(textoDataBackup('2026-11-22'), '22/11/2026');

assert.equal(resumoBackups({ backups: [] }), 'Ainda não há nenhum backup. O primeiro é feito sozinho ao abrir o app.');
assert.equal(resumoBackups({ backups: [{ data: '2026-11-22T08:15:30', nome_tipo: 'diário automático' }] }),
  'Último backup: 22/11/2026 às 08:15 (diário automático). 1 backup guardado.');
assert.equal(resumoBackups({ backups: [{ data: '2026-11-22T08:15:30', nome_tipo: 'feito por você' }, {}] }),
  'Último backup: 22/11/2026 às 08:15 (feito por você). 2 backups guardados.');
console.log('config.test.mjs ok');
