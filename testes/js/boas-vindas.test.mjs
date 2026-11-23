// Testes dos textos das boas-vindas e das Novidades (7.3). Rodados pelo pytest (test_notacao_js.py).
import assert from 'node:assert/strict';
import {
  avisosFinais, comNegrito, htmlNovidades, outrosPontos, PERGUNTAS, resumoRespostas, textoPontoDePartida,
  tituloNovidades,
} from '../../app/web/js/boas-vindas-comum.js';

// As respostas da tela são as que o servidor aceita (primeiro_uso.REGRAS / EXPERIENCIA)
assert.deepEqual(PERGUNTAS.map((p) => p.id), ['regras', 'experiencia']);
assert.deepEqual(PERGUNTAS[0].opcoes.map((o) => o.valor), ['sim', 'mais_ou_menos', 'nao']);
assert.deepEqual(PERGUNTAS[1].opcoes.map((o) => o.valor), ['nunca', 'as_vezes', 'clube_online']);

// Cada ponto de partida leva a uma tela que existe
assert.equal(textoPontoDePartida('licoes').link, '#/aprender');
assert.equal(textoPontoDePartida('puzzles').link, '#/puzzle?modo=nivel');
const partida = textoPontoDePartida('partida', 4);
assert.equal(partida.link, '#/nova-partida?nivel=4');
assert.match(partida.titulo, /nível 4/);
assert.equal(textoPontoDePartida('desconhecido').link, '#/aprender');
assert.deepEqual(outrosPontos('puzzles', 2).map((o) => o.link), ['#/aprender', '#/nova-partida?nivel=2']);

// Quem não sabe as regras recebe um aviso a mais; a IA e a importação sempre aparecem como opcionais
assert.equal(avisosFinais('sim').length, 2);
assert.equal(avisosFinais('nao').length, 3);
assert.match(avisosFinais('sim')[0], /opcional/);
assert.match(avisosFinais('sim')[1], /Lichess/);

assert.equal(resumoRespostas(null), 'Você ainda não respondeu às perguntas do começo.');
assert.equal(resumoRespostas({ feita: true, pulada: true }), 'Você pulou as perguntas do começo.');
assert.equal(resumoRespostas({ feita: true, pulada: false, regras: 'sim', experiencia: 'clube_online',
  ponto_de_partida: 'partida', nivel: 4 }),
'Sabe as regras: sei, sim · já jogou: bastante. Ponto de partida sugerido: uma partida no nível 4.');

// O texto vai escapado; só o **negrito** vira HTML
assert.equal(comNegrito('**IA** <script>'), '<strong>IA</strong> &lt;script&gt;');
const uma = { versao: '1.3.0', versoes: [{ versao: '1.3.0', data: '22/11/2026', itens: ['**Novo**: x', 'y'] }] };
assert.equal(tituloNovidades(uma), 'Novidades da versão 1.3.0');
assert.ok(!htmlNovidades(uma).includes('<h3>'));
assert.ok(htmlNovidades(uma).includes('<li><strong>Novo</strong>: x</li>'));
const duas = { versao: '1.4.0', versoes: [{ versao: '1.4.0', data: '', itens: ['a'] }, uma.versoes[0]] };
assert.equal(tituloNovidades(duas), 'Novidades até a versão 1.4.0');
assert.ok(htmlNovidades(duas).includes('<h3>Versão 1.3.0 <small>(22/11/2026)</small></h3>'));
assert.ok(htmlNovidades(uma, { titulos: true }).includes('<h3>Versão 1.3.0'));
assert.equal(htmlNovidades(null), '');

console.log('boas-vindas: ok');
