// Tela "Nova partida": escolher o nível do computador, a cor e o modo.
import { avisar, enviar, obter } from '../api.js';

const CORES = [
  { valor: 'brancas', titulo: 'Brancas', texto: 'Você começa.' },
  { valor: 'pretas', titulo: 'Pretas', texto: 'O computador começa.' },
  { valor: 'sorteio', titulo: 'Sorteio', texto: 'O app escolhe.' },
];

const MODOS = [
  { valor: 'treino', titulo: 'Treino', texto: 'Para aprender: o app vai ajudar com avisos e dicas (as ajudas chegam em breve).' },
  { valor: 'livre', titulo: 'Livre', texto: 'Sem nenhuma ajuda, como uma partida de verdade.' },
];

// O relógio chega na subfase 1.3; por enquanto o campo existe, mas só "Sem relógio" vale
const RELOGIOS = ['Sem relógio', '30+0', '15+10', '10+5', '10+0', '5+3', '3+2', '1+0'];

function opcao(nome, valor, conteudo, marcada) {
  return `
    <label class="opcao">
      <input type="radio" name="${nome}" value="${valor}" ${marcada ? 'checked' : ''}>
      <span class="opcao-corpo">${conteudo}</span>
    </label>`;
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="nova-partida">
      <h2>Nova partida</h2>
      <p class="carregando">Carregando…</p>
    </section>`;
  const secao = raiz.querySelector('.nova-partida');
  let ativo = true;

  obter('/api/niveis')
    .then(({ niveis, ultima_escolha: ultima }) => {
      if (ativo) desenhar(niveis, ultima);
    })
    .catch((erro) => {
      if (!ativo) return;
      secao.querySelector('.carregando').textContent = erro.message;
      avisar(erro.message);
    });

  function desenhar(niveis, ultima) {
    secao.innerHTML = `
      <h2>Nova partida</h2>
      <form class="formulario">
        <fieldset>
          <legend>Contra qual nível?</legend>
          <p class="campo-dica">O número ao lado do nome é o rating aproximado. Na dúvida, comece pelo 1 e vá subindo.</p>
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
        </fieldset>
        <fieldset>
          <legend>Relógio</legend>
          <select name="relogio" aria-describedby="relogio-dica">
            ${RELOGIOS.map((r, i) => `<option ${i ? 'disabled' : 'selected'}>${r}${i ? ' (em breve)' : ''}</option>`).join('')}
          </select>
          <p class="campo-dica" id="relogio-dica">As partidas com tempo chegam na próxima versão.</p>
        </fieldset>
        <div class="formulario-acoes">
          <button type="submit" class="botao botao-grande">Começar partida</button>
        </div>
      </form>`;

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
