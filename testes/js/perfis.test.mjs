// Testes das contas da tela de perfis (8.3). Rodados pelo pytest (test_notacao_js.py).
import assert from 'node:assert/strict';
import {
  chaveDoNome, devePerguntar, inicial, limparNome, nomeNoTopo, textoApagar,
} from '../../app/web/js/perfis-comum.js';

const lista = [{ id: 'p1', nome: 'Jogador 1' }, { id: 'p2', nome: 'João Silva' }];

// O nome: espaços, tamanho, repetido (sem acento e sem diferença de maiúsculas)
assert.deepEqual(limparNome('  Ana   Maria ', lista), { nome: 'Ana Maria', erro: null });
assert.equal(limparNome('   ', lista).erro, 'Escreva o nome do perfil.');
assert.equal(limparNome(null, lista).erro, 'Escreva o nome do perfil.');
assert.equal(limparNome('x'.repeat(31), lista).erro, 'O nome pode ter até 30 letras.');
assert.equal(limparNome('x'.repeat(30), lista).erro, null);
assert.equal(limparNome('JOAO silva', lista).erro, 'Já existe um perfil com esse nome.');
assert.equal(limparNome('joão silva', lista, 'p2').erro, null);     // renomear o próprio
assert.equal(chaveDoNome(' Ação  Já '), 'acao ja');

// A letra do avatar
assert.equal(inicial('ana'), 'A');
assert.equal(inicial('  élio'), 'É');
assert.equal(inicial('2º ano'), '2');
assert.equal(inicial(''), '?');

// Perguntar ao abrir: só com dois perfis ou mais e se ninguém escolheu ainda
assert.equal(devePerguntar({ perguntar: true, perfis: lista }), true);
assert.equal(devePerguntar({ perguntar: false, perfis: lista }), false);
assert.equal(devePerguntar({ perguntar: true, perfis: [lista[0]] }), false);
assert.equal(devePerguntar(null), false);

// O nome no topo: só com dois ou mais
assert.equal(nomeNoTopo({ perfis: lista, nome_ativo: 'João Silva' }), 'João Silva');
assert.equal(nomeNoTopo({ perfis: [lista[0]], nome_ativo: 'Jogador 1' }), null);
assert.equal(nomeNoTopo(null), null);

assert.match(textoApagar('Ana'), /^Apagar o perfil "Ana"\?.*backup com todos os perfis/);
console.log('perfis: ok');
