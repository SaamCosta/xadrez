// Testes das contas da tela de fichas de exercícios (8.2). Rodados pelo pytest (test_notacao_js.py).
import assert from 'node:assert/strict';
import {
  alternarEscolha, dataCurta, normalizarCodigo, parametrosDaTela, textoDisponiveis, textoPdf, zoomDaPrevia,
} from '../../app/web/js/fichas-comum.js';

// O código: como no servidor (O vira 0; I e L viram 1; sem U)
assert.equal(normalizarCodigo('k7q-2mx'), 'K7Q2MX');
assert.equal(normalizarCodigo(' K7Q 2MX '), 'K7Q2MX');
assert.equal(normalizarCodigo('ko1-l2i'), 'K01121');
assert.equal(normalizarCodigo('K7Q2M'), null);
assert.equal(normalizarCodigo('K7Q-2MU'), null);
assert.equal(normalizarCodigo(null), null);

// Quantos puzzles servem
assert.equal(textoDisponiveis(null, 8), '');
assert.match(textoDisponiveis(0, 8), /^Nenhum puzzle serve/);
assert.equal(textoDisponiveis(1, 8), 'Só 1 puzzle serve com esses filtros, e a ficha pede 8. Alargue a faixa de rating ou peça menos exercícios.');
assert.match(textoDisponiveis(5, 8), /^Só 5 puzzles servem/);
assert.equal(textoDisponiveis(2077, 8), '2.077 puzzles servem; a ficha sorteia 8.');

// Marcar as posições: a ordem dos cliques; no máximo 12
let r = alternarEscolha([], 5);
assert.deepEqual(r, { lista: [5], recusada: false });
r = alternarEscolha([5, 2], 5);
assert.deepEqual(r.lista, [2]);
r = alternarEscolha([1, 2, 3], 4, 3);
assert.deepEqual(r, { lista: [1, 2, 3], recusada: true });

// O zoom da pré-visualização
assert.equal(zoomDaPrevia(1000), 1);
assert.equal(zoomDaPrevia(420), 0.5);
assert.equal(zoomDaPrevia(10), 0.3);
assert.equal(zoomDaPrevia(0), 1);

assert.equal(dataCurta('2026-11-23T10:00:00'), '23/11/2026');
assert.equal(dataCurta(''), '');

// Os parâmetros que vão para o servidor
const puzzles = parametrosDaTela({ origem: 'puzzles', titulo: ' Garfos ', turma: '', orientacao: 'brancas', tema: 'fork',
  rating_min: '600', rating_max: '900', quantidade: '8', quem_joga: 'pretas', max_lances: '2', pasta: '', resposta: '' }, []);
assert.deepEqual(puzzles, { origem: 'puzzles', titulo: 'Garfos', turma: '', orientacao: 'brancas', tema: 'fork',
  rating_min: 600, rating_max: 900, quantidade: 8, quem_joga: 'pretas', max_lances: 2 });
assert.equal(parametrosDaTela({ origem: 'puzzles', tema: '' }, []).tema, null);
const pasta = parametrosDaTela({ origem: 'posicoes', pasta: 'Aula 3', resposta: 'computador', orientacao: 'como_salva' }, [3, 1]);
assert.deepEqual(pasta, { origem: 'posicoes', titulo: '', turma: '', orientacao: 'como_salva', pasta: 'Aula 3', ids: null,
  resposta: 'computador' });
const umaAUma = parametrosDaTela({ origem: 'posicoes', pasta: '__escolher__' }, [3, 1]);
assert.deepEqual([umaAUma.pasta, umaAUma.ids, umaAUma.resposta], [null, [3, 1], 'anotacao']);

assert.equal(textoPdf({ nomes: ['Ficha A.pdf', 'Ficha A - gabarito.pdf'], onde: 'na área de trabalho' }),
  'Salvos na área de trabalho: "Ficha A.pdf" (para os alunos) e "Ficha A - gabarito.pdf" (o gabarito).');

console.log('fichas: ok');
