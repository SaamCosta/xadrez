// Testes dos textos de Minhas partidas e da importação (5.3). Rodados pelo pytest (test_notacao_js.py).
import assert from 'node:assert/strict';
import {
  resultadoDoJogador, textoAdversario, textoConta, textoImportacaoSite, textoOnde, textoTempo,
} from '../../app/web/js/partidas-comum.js';

const app = { modo: 'treino', origem: 'app', nivel: { numero: 3, nome: 'Aprendiz' }, relogio: null,
  adversario: { humano: false, nome: 'Computador nível 3 (Aprendiz)' } };
const lichess = { modo: 'importada', origem: 'lichess', nivel: null, relogio: '3+2',
  adversario: { humano: true, nome: 'Fulano', rating: 1450, ritmo: 'blitz' } };
const diaria = { modo: 'importada', origem: 'chesscom', nivel: null, relogio: null,
  adversario: { humano: true, nome: 'Beltrano', rating: null, ritmo: 'daily' } };

assert.equal(textoAdversario(app), 'Nível 3 · Aprendiz');
assert.equal(textoAdversario(lichess), 'Fulano (1450)');
assert.equal(textoAdversario(diaria), 'Beltrano');
assert.equal(textoTempo(app), 'Sem relógio');
assert.equal(textoTempo(lichess), '3+2');
assert.equal(textoTempo(diaria), 'diária');
assert.equal(textoOnde(app), 'Treino');
assert.equal(textoOnde(lichess), 'Lichess');
assert.equal(textoOnde(diaria), 'Chess.com');
assert.equal(resultadoDoJogador({ em_andamento: false, vencedor: 'computador' }).texto, 'Derrota');

assert.equal(textoConta({ usuario: '' }), 'Nenhum usuário gravado.');
assert.equal(textoConta({ usuario: 'x', ultima_em: null }), 'Ainda não importou nenhuma partida deste usuário.');
assert.equal(textoConta({ usuario: 'x', ultima_em: '2026-11-22T06:47:42' }), 'Última importação: 22/11/2026 06:47.');

const base = { nome: 'Lichess', lidas: 6, novas: 4, repetidas: 0, ignoradas: 2,
  motivos_ignoradas: { variante: 1, 'não terminou': 1 }, mensagem: '', mais: false };
assert.equal(textoImportacaoSite({ ...base, estado: 'concluida' }),
  'Lichess: 4 novas, 2 ficaram de fora (variante, não terminou).');
assert.equal(textoImportacaoSite({ ...base, estado: 'concluida', novas: 0, ignoradas: 0, repetidas: 1 }),
  'Lichess: nenhuma nova, 1 já estava no app.');
assert.equal(textoImportacaoSite({ ...base, estado: 'importando', novas: 0, ignoradas: 0, lidas: 0 }),
  'Lichess: buscando as partidas…');
assert.equal(textoImportacaoSite({ ...base, estado: 'importando', ignoradas: 0 }), 'Lichess: 6 partidas lidas, 4 novas.');
assert.equal(textoImportacaoSite({ ...base, estado: 'erro', novas: 0, mensagem: 'Sem conexão com o Lichess.' }),
  'Lichess: Sem conexão com o Lichess.');
assert.equal(textoImportacaoSite({ ...base, estado: 'concluida', ignoradas: 0, mais: true }),
  'Lichess: 4 novas. Ainda há partidas novas: clique de novo para trazer mais.');
assert.equal(textoImportacaoSite({ ...base, estado: 'cancelada', ignoradas: 0 }), 'Lichess: 4 novas. Importação cancelada.');
console.log('partidas: ok');
