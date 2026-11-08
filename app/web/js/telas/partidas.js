// Tela "Minhas partidas": lista das partidas salvas, com filtros simples.
import { avisar, obter } from '../api.js';
import { formatarData, resultadoDoJogador } from '../partidas-comum.js';

const MOTIVOS = {
  'xeque-mate': 'xeque-mate', afogamento: 'afogamento', 'material insuficiente': 'material insuficiente',
  repetição: 'repetição', '50 lances': 'regra dos 50 lances', desistência: 'desistência',
  'empate combinado': 'empate combinado', tempo: 'tempo',
};

function linha(p) {
  const resultado = resultadoDoJogador(p);
  const motivo = p.motivo_fim ? `<small>${MOTIVOS[p.motivo_fim] || p.motivo_fim}</small>` : '';
  const acao = p.em_andamento
    ? `<a class="botao" href="#/partida?id=${p.id}">Continuar</a>`
    : `<a class="botao botao-secundario" href="#/revisar?id=${p.id}">Revisar</a>`;
  return `
    <tr>
      <td>${formatarData(p.iniciada_em)}</td>
      <td><span class="nivel-numero">${p.nivel.numero}</span> ${p.nivel.nome}</td>
      <td>${p.cor_jogador === 'brancas' ? 'Brancas' : 'Pretas'}</td>
      <td>${p.relogio || 'Sem relógio'}</td>
      <td>${p.modo === 'treino' ? 'Treino' : 'Livre'}</td>
      <td><span class="resultado ${resultado.classe}">${resultado.texto}</span>${motivo}</td>
      <td class="numero">${p.lances}</td>
      <td class="numero" title="Sua precisão na análise da partida">${p.precisao === null ? '—' : `${Math.round(p.precisao)}%`}</td>
      <td class="acao">${acao}</td>
    </tr>`;
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="minhas-partidas">
      <div class="minhas-topo">
        <h2>Minhas partidas</h2>
        <a class="botao" href="#/nova-partida">Nova partida</a>
      </div>
      <form class="filtros">
        <label>Resultado
          <select name="resultado">
            <option value="">Todos</option>
            <option value="vitorias">Vitórias</option>
            <option value="derrotas">Derrotas</option>
            <option value="empates">Empates</option>
            <option value="andamento">Em andamento</option>
          </select>
        </label>
        <label>Nível
          <select name="nivel">
            <option value="">Todos</option>
            ${[1, 2, 3, 4, 5, 6, 7, 8].map((n) => `<option value="${n}">${n}</option>`).join('')}
          </select>
        </label>
        <label>Modo
          <select name="modo">
            <option value="">Todos</option>
            <option value="treino">Treino</option>
            <option value="livre">Livre</option>
          </select>
        </label>
        <span class="filtros-total" aria-live="polite"></span>
      </form>
      <div class="lista-partidas"><p class="carregando">Carregando…</p></div>
      <p class="campo-dica">"Revisar" mostra os lances e a análise da partida. A precisão aparece depois que a partida é analisada (quanto mais perto de 100%, mais perto dos lances do computador).</p>
    </section>`;

  const form = raiz.querySelector('.filtros');
  const elLista = raiz.querySelector('.lista-partidas');
  const elTotal = raiz.querySelector('.filtros-total');
  let ativo = true;
  let pedido = 0;

  async function carregar() {
    const numero = ++pedido;
    const filtros = new URLSearchParams([...new FormData(form)].filter(([, valor]) => valor));
    try {
      const { partidas } = await obter(`/api/partidas?${filtros}`);
      if (!ativo || numero !== pedido) return;
      elTotal.textContent = `${partidas.length} ${partidas.length === 1 ? 'partida' : 'partidas'}`;
      if (!partidas.length) {
        const algumFiltro = [...filtros].length > 0;
        elLista.innerHTML = algumFiltro
          ? '<p class="vazio">Nenhuma partida com esses filtros.</p>'
          : '<p class="vazio">Você ainda não jogou nenhuma partida. <a href="#/nova-partida">Que tal começar uma?</a></p>';
        return;
      }
      elLista.innerHTML = `
        <table class="tabela-partidas">
          <thead><tr>
            <th>Data</th><th>Adversário</th><th>Suas peças</th><th>Tempo</th><th>Modo</th>
            <th>Resultado</th><th class="numero">Lances</th><th class="numero">Precisão</th><th></th>
          </tr></thead>
          <tbody>${partidas.map(linha).join('')}</tbody>
        </table>`;
    } catch (erro) {
      if (!ativo) return;
      elLista.innerHTML = `<p class="erro">${erro.message}</p>`;
      avisar(erro.message);
    }
  }

  form.addEventListener('change', carregar);
  carregar();
  return () => { ativo = false; };
}
