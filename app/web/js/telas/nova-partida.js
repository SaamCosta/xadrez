// Tela "Nova partida": escolher o nível do computador, a cor, o modo e o relógio.
import { avisar, enviar, obter } from '../api.js';
import { resumoAjudas } from '../partidas-comum.js';

const CORES = [
  { valor: 'brancas', titulo: 'Brancas', texto: 'Você começa.' },
  { valor: 'pretas', titulo: 'Pretas', texto: 'O computador começa.' },
  { valor: 'sorteio', titulo: 'Sorteio', texto: 'O app escolhe.' },
];

const MODOS = [
  { valor: 'treino', titulo: 'Treino', texto: 'Para aprender: o app ajuda com avisos e dicas, conforme o nível.' },
  { valor: 'livre', titulo: 'Livre', texto: 'Sem nenhuma ajuda, como uma partida de verdade.' },
];

// "3+2" = 3 minutos para cada lado, mais 2 segundos a cada lance
const TIPOS_RELOGIO = { '30+0': 'clássico', '15+10': 'rápido', '10+5': 'rápido', '10+0': 'rápido',
  '5+3': 'blitz', '3+2': 'blitz', '1+0': 'bullet' };

function nomeRelogio(r) {
  const [min, inc] = r.split('+');
  const extra = inc === '0' ? '' : ` + ${inc} s por lance`;
  return `${r} · ${min} min${extra} (${TIPOS_RELOGIO[r] || ''})`;
}

function opcao(nome, valor, conteudo, marcada) {
  return `
    <label class="opcao">
      <input type="radio" name="${nome}" value="${valor}" ${marcada ? 'checked' : ''}>
      <span class="opcao-corpo">${conteudo}</span>
    </label>`;
}

// `#/nova-partida?nivel=3` (o plano de estudo) já vem com o nível escolhido
export function montar(raiz, parametros = new URLSearchParams()) {
  raiz.innerHTML = `
    <section class="nova-partida">
      <h2>Nova partida</h2>
      <p class="carregando">Carregando…</p>
    </section>`;
  const secao = raiz.querySelector('.nova-partida');
  let ativo = true;

  obter('/api/niveis')
    .then(({ niveis, ultima_escolha: ultima, relogios }) => {
      const pedido = Number(parametros.get('nivel'));
      const nivel = niveis.some((n) => n.numero === pedido) ? pedido : ultima.nivel;
      if (ativo) desenhar(niveis, { ...ultima, nivel }, relogios);
    })
    .catch((erro) => {
      if (!ativo) return;
      secao.querySelector('.carregando').textContent = erro.message;
      avisar(erro.message);
    });

  function desenhar(niveis, ultima, relogios) {
    secao.innerHTML = `
      <h2>Nova partida</h2>
      <form class="formulario">
        <fieldset>
          <legend>Contra qual nível?</legend>
          <p class="campo-dica">O número ao lado do nome é o rating aproximado do nível (a pontuação de força usada no xadrez: quanto maior, mais forte). Na dúvida, comece pelo 1 e vá subindo.</p>
          <div class="niveis">
            ${niveis.map((n) => opcao('nivel', n.numero, `
              <span class="nivel-topo"><span class="nivel-numero">${n.numero}</span>
                <span class="nivel-nome">${n.nome}</span><span class="nivel-elo">${n.elo}</span></span>
              <span class="nivel-texto">${n.descricao}</span>`, n.numero === ultima.nivel)).join('')}
          </div>
        </fieldset>
        <fieldset>
          <legend>Suas peças</legend>
          <div class="opcoes-linha">
            ${CORES.map((c) => opcao('cor', c.valor, `<strong>${c.titulo}</strong><small>${c.texto}</small>`, c.valor === ultima.cor)).join('')}
          </div>
        </fieldset>
        <fieldset>
          <legend>Modo</legend>
          <div class="opcoes-linha">
            ${MODOS.map((m) => opcao('modo', m.valor, `<strong>${m.titulo}</strong><small>${m.texto}</small>`, m.valor === ultima.modo)).join('')}
          </div>
          <p class="campo-dica resumo-ajudas" aria-live="polite"></p>
        </fieldset>
        <fieldset>
          <legend>Relógio</legend>
          <select name="relogio" aria-describedby="relogio-dica">
            <option value="">Sem relógio</option>
            ${relogios.map((r) => `<option value="${r}" ${r === ultima.relogio ? 'selected' : ''}>${nomeRelogio(r)}</option>`).join('')}
          </select>
          <p class="campo-dica" id="relogio-dica"></p>
        </fieldset>
        <div class="formulario-acoes">
          <button type="submit" class="botao botao-grande">Começar partida</button>
        </div>
      </form>`;

    const elResumo = secao.querySelector('.resumo-ajudas');
    const elRelogioDica = secao.querySelector('#relogio-dica');
    function atualizarDicas() {
      const dados = new FormData(secao.querySelector('form'));
      const nivel = niveis.find((n) => n.numero === Number(dados.get('nivel')));
      elResumo.textContent = dados.get('modo') === 'livre'
        ? 'No modo Livre não há nenhuma ajuda, em qualquer nível. A partida fica salva do mesmo jeito.'
        : resumoAjudas(nivel.ajudas);
      elRelogioDica.textContent = dados.get('relogio')
        ? 'Cada lado tem o seu tempo. Quem deixar o tempo acabar perde. Com relógio, não dá para desfazer lances.'
        : 'Sem pressa: pense o quanto quiser em cada lance.';
    }
    secao.querySelector('form').addEventListener('change', atualizarDicas);
    atualizarDicas();

    const form = secao.querySelector('form');
    form.addEventListener('submit', async (evento) => {
      evento.preventDefault();
      const dados = new FormData(form);
      const botao = form.querySelector('button[type="submit"]');
      botao.disabled = true;
      try {
        const partida = await enviar('/api/partidas', {
          nivel: Number(dados.get('nivel')),
          cor: dados.get('cor'),
          modo: dados.get('modo'),
          relogio: dados.get('relogio') || null,
        });
        location.hash = `#/partida?id=${partida.id}`;
      } catch (erro) {
        avisar(erro.message);
        botao.disabled = false;
      }
    });
  }

  return () => { ativo = false; };
}
