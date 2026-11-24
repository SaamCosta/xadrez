// Testes das listas e lições do professor (8.4). Rodados pelo pytest (test_notacao_js.py) se o Node existir.
import assert from 'node:assert/strict';
import {
  MAX_LANCES, PERGUNTA_PADRAO, adicionarLance, corDaVez, exercicioDaPosicao, infoDaLicao, linhasDosProblemas,
  moverExercicio, removerLance, semResposta, textoImportacao, textoRespostas, textoSalvo,
} from '../../app/web/js/listas-comum.js';
import { cabecalhoDaLicao, textoCurto, textoParaHtml, voltarDaLicao } from '../../app/web/js/licoes-comum.js';

const posicao = { id: 7, titulo: 'Garfo', fen: '2q3k1/5ppp/8/3N4/8/8/5PPP/6K1 w - - 0 1', orientacao: 'brancas',
  anotacao: 'Ce7+ ganha a dama' };
const e = exercicioDaPosicao(posicao);
assert.equal(e.posicao_id, 7);
assert.equal(e.titulo, 'Garfo');
assert.equal(e.texto, '');   // a anotação (com a resposta) não vira o texto que o aluno vê
assert.deepEqual(e.respostas, []);
assert.equal(exercicioDaPosicao({ ...posicao, orientacao: 'pretas' }).orientacao, 'pretas');
assert.equal(corDaVez(posicao.fen), 'brancas');
assert.equal(corDaVez('6k1/8/8/8/8/8/8/6K1 b - - 0 1'), 'pretas');
assert.equal(PERGUNTA_PADRAO.pretas, 'Pretas jogam: encontre o melhor lance.');

// Respostas e erros comuns: sem repetir, com retorno, no máximo 8
let r = adicionarLance(e, 'Ne7+', 'resposta');
assert.deepEqual(r.exercicio.respostas, ['Ne7+']);
assert.equal(adicionarLance(r.exercicio, 'Ne7+', 'resposta').erro, 'Ce7+ já é uma resposta.');
assert.equal(adicionarLance(r.exercicio, 'Ne7+', 'erro', 'x').erro, 'Ce7+ já é uma resposta.');
assert.equal(adicionarLance(r.exercicio, 'Nf6+', 'erro', '  ').erro, 'Escreva o que o aluno vai ler quando jogar esse lance.');
r = adicionarLance(r.exercicio, 'Nf6+', 'erro', ' gxf6 e o cavalo se perde ');
assert.deepEqual(r.exercicio.erros_comuns, [{ lance: 'Nf6+', retorno: 'gxf6 e o cavalo se perde' }]);
assert.equal(adicionarLance(r.exercicio, 'Nf6+', 'resposta').erro, 'Cf6+ já é um erro comum.');
let cheio = e;
for (let i = 0; i < MAX_LANCES; i += 1) cheio = { ...cheio, respostas: [...cheio.respostas, `h${i}`] };
assert.equal(adicionarLance(cheio, 'g3', 'resposta').erro, 'No máximo 8 respostas.');
assert.equal(textoRespostas(r.exercicio), 'Resposta: Ce7+');
assert.equal(textoRespostas({ respostas: ['Ra8#', 'Qd8#'] }), 'Respostas: Ta8#, Dd8#');
assert.equal(textoRespostas(e), 'Falta a resposta');
assert.deepEqual(removerLance(r.exercicio, 'resposta', 0).respostas, []);
assert.deepEqual(removerLance(r.exercicio, 'erro', 0).erros_comuns, []);
assert.deepEqual(semResposta([e, r.exercicio, e]), [1, 3]);

// Ordem dos exercícios
assert.deepEqual(moverExercicio(['a', 'b', 'c'], 0, 1), ['b', 'a', 'c']);
assert.deepEqual(moverExercicio(['a', 'b', 'c'], 2, -1), ['a', 'c', 'b']);
assert.deepEqual(moverExercicio(['a', 'b'], 0, -1), ['a', 'b']);

// Mensagens
assert.equal(textoImportacao({ titulo: 'Garfos', exercicios: 3, situacao: 'nova' }), 'Lição importada: "Garfos" (3 exercícios).');
assert.equal(textoImportacao({ titulo: 'Garfos', exercicios: 1, situacao: 'igual' }), '"Garfos" já estava aqui, igual. Nada mudou.');
assert.match(textoImportacao({ titulo: 'Garfos', exercicios: 1, situacao: 'atualizada' }), /versão nova do professor \(1 exercício\)\. As estrelas/);
assert.deepEqual(linhasDosProblemas([{ exercicio: null, textos: ['Ponha um exercício.'] },
  { exercicio: 2, textos: ['a', 'b'] }]), ['Ponha um exercício.', 'Exercício 2: a', 'Exercício 2: b']);
assert.match(textoSalvo({ onde: 'na área de trabalho', nome: 'Lição - X.xadrez-licao' }), /^Salvo na área de trabalho: Lição - X\.xadrez-licao\. /);
assert.equal(infoDaLicao({ exercicios: 1, autor: '' }), '1 exercício');
assert.equal(infoDaLicao({ exercicios: 4, autor: 'Prof. Silva' }), '4 exercícios · Prof. Silva');

// A lição do professor na tela da lição: o topo e o "Voltar"
assert.equal(cabecalhoDaLicao({ modulo: { numero: 3, titulo: 'Táticas' }, numero: 12 }), 'Módulo 3: Táticas · Lição 12');
assert.equal(cabecalhoDaLicao({ modulo: null, professor: { autor: 'Prof. Silva' } }), 'Lição do professor · Prof. Silva');
assert.equal(cabecalhoDaLicao({ modulo: null, professor: { autor: '' } }), 'Lição do professor');
assert.deepEqual(voltarDaLicao({ modulo: { numero: 1 } }), { href: '#/aprender', texto: 'Voltar à trilha' });
assert.deepEqual(voltarDaLicao({ modulo: null, professor: { autor: '' } }),
  { href: '#/licoes-professor', texto: 'Voltar às lições dos professores' });

// Os textos de um arquivo de outra pessoa vão escapados para a tela
const perigoso = '**ok** <img src=x onerror="alert(1)"><script>alert(2)</script>';
assert.equal(textoParaHtml(perigoso),
  '<p><strong>ok</strong> &lt;img src=x onerror=&quot;alert(1)&quot;&gt;&lt;script&gt;alert(2)&lt;/script&gt;</p>');
assert.ok(!textoCurto('<svg onload="x">').includes('<svg'));

console.log('listas: ok');
