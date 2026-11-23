// Testes das contas do Tabuleiro de análise e de Minhas posições (8.1). Rodados pelo pytest (test_notacao_js.py).
import assert from 'node:assert/strict';
import {
  FEN_INICIAL, casasDoTabuleiro, desenhosParaSalvar, fenDoEditor, letraDaPeca, linhaEmPortugues, nomeDaPeca,
  nomeDoArquivo, partesDoFen, resumoAnotacao, roquesPossiveis, rotuloPartidaPgn, textoDaAvaliacao,
  textoImportacaoPgn, textoVez,
} from '../../app/web/js/analise-comum.js';
import { resultadoDoJogador, textoAdversario } from '../../app/web/js/partidas-comum.js';

const inicial = FEN_INICIAL.split(' ')[0];

// Casas e roque possível pelo tabuleiro
assert.equal(casasDoTabuleiro(inicial).e1, 'K');
assert.equal(casasDoTabuleiro(inicial).a8, 'r');
assert.equal(casasDoTabuleiro('8/8/8/4k3/8/8/4P3/4K3').e5, 'k');
assert.deepEqual(roquesPossiveis(inicial), { K: true, Q: true, k: true, q: true });
assert.deepEqual(roquesPossiveis('r3k3/8/8/8/8/8/8/4K2R'), { K: true, Q: false, k: false, q: true });
assert.deepEqual(roquesPossiveis('8/8/8/8/8/8/8/8'), { K: false, Q: false, k: false, q: false });

// O FEN do editor: só os roques que o tabuleiro permite; sem en passant; contagem dos 50 lances zerada
assert.equal(fenDoEditor({ tabuleiro: inicial, vez: 'w', roques: { K: true, Q: true, k: true, q: true } }), FEN_INICIAL);
assert.equal(fenDoEditor({ tabuleiro: 'r3k3/8/8/8/8/8/8/4K2R', vez: 'b', roques: { K: true, Q: true, k: true, q: true } }),
  'r3k3/8/8/8/8/8/8/4K2R b Kq - 0 1');
assert.equal(fenDoEditor({ tabuleiro: '4k3/8/8/8/8/8/8/4K3', vez: 'w', roques: {} }), '4k3/8/8/8/8/8/8/4K3 w - - 0 1');
assert.equal(fenDoEditor({ tabuleiro: '4k3/8/8/8/8/8/8/4K3', vez: 'x', roques: {}, numero: 30 }), '4k3/8/8/8/8/8/8/4K3 w - - 0 30');

// As partes de um FEN
const partes = partesDoFen('r3k3/8/8/8/8/8/8/4K2R b Kq e3 4 30');
assert.equal(partes.vez, 'b');
assert.deepEqual(partes.roques, { K: true, Q: false, k: false, q: true });
assert.equal(partes.enPassant, 'e3');
assert.equal(partes.numero, 30);
assert.equal(partesDoFen('').tabuleiro, '8/8/8/8/8/8/8/8');
assert.equal(textoVez(FEN_INICIAL), 'Brancas jogam');
assert.equal(textoVez('4k3/8/8/8/8/8/8/4K3 b - - 0 1'), 'Pretas jogam');

// Peças da paleta
assert.equal(letraDaPeca({ color: 'white', role: 'knight' }), 'N');
assert.equal(letraDaPeca({ color: 'black', role: 'queen' }), 'q');
assert.equal(nomeDaPeca({ color: 'white', role: 'king' }), 'rei branco');
assert.equal(nomeDaPeca({ color: 'black', role: 'queen' }), 'dama preta');
assert.equal(nomeDaPeca({ color: 'black', role: 'rook' }), 'torre preta');

// A lista de partidas de um PGN
assert.equal(rotuloPartidaPgn({ brancas: 'Paul Morphy', pretas: 'Duke', evento: 'Paris', data: '1858.??.??', resultado: '1-0',
  lances: new Array(33) }), 'Paul Morphy × Duke · Paris, 1858 · 1-0 · 17 lances');
assert.equal(rotuloPartidaPgn({ brancas: '', pretas: '', data: '????.??.??', resultado: '1/2-1/2', lances: [1] }),
  'Partida sem nomes · ½-½ · 1 lance');

// O resumo da importação
assert.equal(textoImportacaoPgn({ novas: 3, repetidas: 0, fora: {}, sem_nome: 0, mais: false }), '3 partidas novas.');
assert.equal(textoImportacaoPgn({ novas: 0, repetidas: 2, fora: { 'sem resultado': 1 }, sem_nome: 0, mais: false }),
  'Nenhuma partida nova, 2 já estavam aqui, 1 ficou de fora (sem resultado).');
assert.equal(textoImportacaoPgn({ novas: 1, repetidas: 1, fora: { 'sem resultado': 1, 'lance ilegal': 2 }, sem_nome: 1,
  mais: true, maximo: 1000 }),
'1 partida nova, 1 já estava aqui, 3 ficaram de fora (sem resultado: 1, lance ilegal: 2). Em 1 partida o seu nome '
  + 'não apareceu: ela ficou como de outras pessoas. O arquivo tem mais de 1000 partidas: só as 1000 primeiras foram lidas.');

// A avaliação e a linha do computador
assert.equal(textoDaAvaliacao({ cp: 120, mate: null, texto: 'vantagem clara das brancas' }), '+1,2 · vantagem clara das brancas');
assert.equal(textoDaAvaliacao({ cp: null, mate: -2, texto: 'as pretas têm xeque-mate forçado em 2 lances' }),
  '−M2 · as pretas têm xeque-mate forçado em 2 lances');
assert.equal(textoDaAvaliacao(null), '');
assert.equal(linhaEmPortugues(['Nf3', 'Nc6', 'Bb5'], FEN_INICIAL), '1. Cf3 Cc6 2. Bb5');
assert.equal(linhaEmPortugues(['Kxd7', 'Rd1+'], '3k4/3Q4/8/8/8/8/8/R3K3 b - - 0 30'), '30... Rxd7 31. Td1+');

// Anotação, desenhos e nome do arquivo
assert.equal(resumoAnotacao('  linha 1\n\nlinha   2 '), 'linha 1 linha 2');
assert.equal(resumoAnotacao('x'.repeat(200), 10), `${'x'.repeat(9)}…`);
assert.deepEqual(desenhosParaSalvar([{ orig: 'e2', dest: 'e4', brush: 'green', modifiers: {} }, { orig: 'd5', dest: 'd5' },
  { brush: 'red' }, null]), [{ orig: 'e2', brush: 'green', dest: 'e4' }, { orig: 'd5', brush: 'green' }]);
assert.equal(nomeDoArquivo({ White: 'Paul Morphy', Black: 'Duke: "Karl"' }), 'Xadrez - Paul Morphy x Duke Karl');
assert.equal(nomeDoArquivo({}), 'Xadrez - análise');

// Minhas partidas: partida de outras pessoas (de um PGN)
const deOutros = { modo: 'importada', origem: 'pgn', de_outros: true, resultado: '1-0', em_andamento: false,
  vencedor: 'jogador', adversario: { humano: true, de_outros: true, conta: 'Paul Morphy', nome: 'Duke' } };
assert.equal(textoAdversario(deOutros), 'Paul Morphy × Duke');
assert.deepEqual(resultadoDoJogador(deOutros), { texto: 'Brancas venceram', classe: 'res-outros' });
assert.deepEqual(resultadoDoJogador({ ...deOutros, resultado: '0-1' }), { texto: 'Pretas venceram', classe: 'res-outros' });
assert.deepEqual(resultadoDoJogador({ ...deOutros, resultado: '1/2-1/2', vencedor: 'empate' }), { texto: 'Empate', classe: 'res-empate' });
assert.deepEqual(resultadoDoJogador({ ...deOutros, de_outros: false }), { texto: 'Vitória', classe: 'res-vitoria' });

console.log('analise: ok');
