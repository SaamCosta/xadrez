// Testes do módulo de notação do front-end. Rodados pelo pytest (test_notacao_js.py) se o Node existir.
import assert from 'node:assert/strict';
import { sanParaPt, ptParaSan } from '../../app/web/js/notacao.js';

const casos = [
  ['e4', 'e4'], ['Nf3', 'Cf3'], ['Qxd5+', 'Dxd5+'], ['Kxe2', 'Rxe2'], ['Rad1', 'Tad1'],
  ['Bb5', 'Bb5'], ['bxc3', 'bxc3'], ['Nbd7', 'Cbd7'], ['e8=Q#', 'e8=D#'], ['exf8=N+', 'exf8=C+'],
  ['O-O', 'O-O'], ['O-O-O+', 'O-O-O+'],
];
for (const [san, pt] of casos) {
  assert.equal(sanParaPt(san), pt, `sanParaPt(${san})`);
  assert.equal(ptParaSan(pt), san, `ptParaSan(${pt})`);
}
console.log(`ok: ${casos.length} casos`);
