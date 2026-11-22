// Tela "Minhas partidas": lista das partidas salvas, com filtros simples.
// Subfase 5.3: também as partidas importadas do Lichess e do Chess.com (filtro por origem, o adversário pelo
// nome e rating) e o bloco "Importar novas partidas", com o progresso de cada site e "Cancelar".
import { avisar, enviar, obter } from '../api.js';
import {
  MOTIVOS_FIM, NOME_SITE, formatarData, resultadoDoJogador, textoAdversario, textoConta, textoImportacaoSite,
  textoOnde, textoTempo,
} from '../partidas-comum.js';
import { escaparHtml } from '../revisao-comum.js';

const INTERVALO_MS = 700;

function linha(p) {
  const resultado = resultadoDoJogador(p);
  const motivo = p.motivo_fim ? `<small>${escaparHtml(MOTIVOS_FIM[p.motivo_fim] || p.motivo_fim)}</small>` : '';
  const acao = p.em_andamento
    ? `<a class="botao" href="#/partida?id=${p.id}">Continuar</a>`
    : `<a class="botao botao-secundario" href="#/revisar?id=${p.id}">Revisar</a>`;
  const humano = p.adversario?.humano;
  const adversario = humano
    ? `<span class="adversario-pessoa" title="Uma pessoa, no ${escaparHtml(NOME_SITE[p.origem])}">${escaparHtml(textoAdversario(p))}</span>`
      + (p.adversario.jogador_rating ? `<small>você: ${p.adversario.jogador_rating}</small>` : '')
    : `<span class="nivel-numero">${p.nivel.numero}</span> ${escaparHtml(p.nivel.nome)}`;
  const onde = humano ? `<span class="selo-site selo-${p.origem}">${escaparHtml(textoOnde(p))}</span>` : textoOnde(p);
  return `
    <tr>
      <td>${formatarData(p.iniciada_em)}</td>
      <td>${adversario}</td>
      <td>${p.cor_jogador === 'brancas' ? 'Brancas' : 'Pretas'}</td>
      <td>${escaparHtml(textoTempo(p))}</td>
      <td>${onde}</td>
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
      <div class="importar-partidas" hidden></div>
      <form class="filtros">
        <label>Origem
          <select name="origem">
            <option value="">Todas</option>
            <option value="app">Jogadas aqui</option>
            <option value="lichess">Lichess</option>
            <option value="chesscom">Chess.com</option>
          </select>
        </label>
        <label>Resultado
          <select name="resultado">
            <option value="">Todos</option>
            <option value="vitorias">Vitórias</option>
            <option value="derrotas">Derrotas</option>
            <option value="empates">Empates</option>
            <option value="andamento">Em andamento</option>
          </select>
        </label>
        <label title="Só nas partidas jogadas aqui, contra o computador">Nível
          <select name="nivel">
            <option value="">Todos</option>
            ${[1, 2, 3, 4, 5, 6, 7, 8].map((n) => `<option value="${n}">${n}</option>`).join('')}
          </select>
        </label>
        <label title="Só nas partidas jogadas aqui">Modo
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
  const elImportar = raiz.querySelector('.importar-partidas');
  let ativo = true;
  let pedido = 0;
  let temporizador = null;
  let estadoAnterior = null;

  // ---- Lista ---------------------------------------------------------------------------------

  // O nível e o modo só existem nas partidas do app: com um site escolhido, ficam desligados
  function ajustarFiltros() {
    const site = ['lichess', 'chesscom'].includes(form.origem.value);
    for (const nome of ['nivel', 'modo']) {
      form[nome].disabled = site;
      if (site) form[nome].value = '';
    }
  }

  async function carregar() {
    const numero = ++pedido;
    ajustarFiltros();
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
            <th>Data</th><th>Adversário</th><th>Suas peças</th><th>Tempo</th><th>Onde</th>
            <th>Resultado</th><th class="numero">Lances</th><th class="numero">Precisão</th><th></th>
          </tr></thead>
          <tbody>${partidas.map(linha).join('')}</tbody>
        </table>`;
    } catch (erro) {
      if (!ativo) return;
      elLista.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
      avisar(erro.message);
    }
  }

  // ---- Importar novas partidas (5.3) ---------------------------------------------------------

  function desenharImportacao(s) {
    elImportar.hidden = false;
    const contas = Object.entries(s.contas).filter(([, c]) => c.usuario);
    const importando = s.estado === 'importando';
    if (!contas.length && !importando) {
      elImportar.innerHTML = `
        <p class="importar-texto">Jogou no <strong>Lichess</strong> ou no <strong>Chess.com</strong>? Grave o seu nome de
          usuário em <a href="#/configuracoes">Configurações</a> e traga as suas partidas para revisar aqui.</p>`;
      return;
    }
    const quem = contas.map(([, c]) => `<li><strong>${escaparHtml(c.nome)}:</strong> ${escaparHtml(c.usuario)}
      <span class="importar-quando">· ${escaparHtml(textoConta(c))}</span></li>`).join('');
    const sites = s.sites.map((site) => {
      const classe = site.estado === 'erro' ? 'importar-erro' : site.estado === 'importando' ? 'status-pensando' : '';
      return `<li class="${classe}">${escaparHtml(textoImportacaoSite(site))}</li>`;
    }).join('');
    const mostrarResultado = s.sites.length && s.estado !== 'parado';
    elImportar.innerHTML = `
      <div class="importar-topo">
        <div>
          <p class="importar-texto">Partidas do Lichess e do Chess.com</p>
          <ul class="importar-contas">${quem}</ul>
        </div>
        <div class="importar-acoes">
          ${importando
    ? '<button type="button" class="botao botao-secundario" data-acao="cancelar">Cancelar</button>'
    : '<button type="button" class="botao" data-acao="importar">Importar novas partidas</button>'}
        </div>
      </div>
      ${mostrarResultado ? `<ul class="importar-sites" aria-live="polite">${sites}</ul>` : ''}
      ${importando ? '<p class="campo-dica">Pode usar o resto do app enquanto isso.</p>' : ''}
      ${!importando && s.sites.some((x) => x.novas) ? `<p class="campo-dica">${s.analise_automatica
    ? `As ${s.analisar_ao_importar} mais recentes de cada site já estão sendo analisadas; as outras, abra e use "Analisar partida".`
    : 'Para ver os acertos e erros, abra a partida e use "Analisar partida".'}</p>` : ''}`;
  }

  async function acompanhar() {
    clearTimeout(temporizador);
    let s;
    try {
      s = await obter('/api/importacao');
    } catch {
      return; // sem a importação, a lista continua igual
    }
    if (!ativo) return;
    desenharImportacao(s);
    if (s.estado === 'importando') {
      temporizador = setTimeout(acompanhar, INTERVALO_MS);
      // Mostra as partidas novas aos poucos
      if (s.sites.some((x) => x.novas)) carregar();
    } else if (estadoAnterior === 'importando') {
      carregar();
    }
    estadoAnterior = s.estado;
  }

  elImportar.addEventListener('click', async (e) => {
    const acao = e.target.closest('[data-acao]')?.dataset.acao;
    if (!acao) return;
    e.target.disabled = true;
    try {
      const s = await enviar(acao === 'importar' ? '/api/importacao' : '/api/importacao/cancelar');
      if (!ativo) return;
      estadoAnterior = 'importando';
      desenharImportacao(s);
      acompanhar();
    } catch (erro) {
      avisar(erro.message);
      e.target.disabled = false;
    }
  });

  form.addEventListener('change', carregar);
  carregar();
  acompanhar();
  return () => {
    ativo = false;
    clearTimeout(temporizador);
  };
}
