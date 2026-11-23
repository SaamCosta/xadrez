// Tela "Minhas partidas": lista das partidas salvas, com filtros simples.
// Subfase 5.3: também as partidas importadas do Lichess e do Chess.com (filtro por origem, o adversário pelo
// nome e rating) e o bloco "Importar novas partidas", com o progresso de cada site e "Cancelar".
// Subfase 8.1: "Importar um arquivo PGN" (as partidas vão para a lista com a origem "Arquivo PGN"; de quem são:
// do jogador, pelo nome no PGN, ou de outras pessoas, para estudar) e o filtro dessa origem.
import { avisar, enviar, obter } from '../api.js';
import { lerArquivoPgn, textoImportacaoPgn } from '../analise-comum.js';
import { abrirModal } from '../componentes/modal.js';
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
  const deOutros = p.de_outros;
  const dica = deOutros ? 'Partida de outras pessoas (brancas × pretas)' : `Uma pessoa, no ${NOME_SITE[p.origem]}`;
  const adversario = humano
    ? `<span class="adversario-pessoa" title="${escaparHtml(dica)}">${escaparHtml(textoAdversario(p))}</span>`
      + (p.adversario.jogador_rating && !deOutros ? `<small>você: ${p.adversario.jogador_rating}</small>` : '')
    : `<span class="nivel-numero">${p.nivel.numero}</span> ${escaparHtml(p.nivel.nome)}`;
  const onde = humano ? `<span class="selo-site selo-${p.origem}">${escaparHtml(textoOnde(p))}</span>` : textoOnde(p);
  return `
    <tr>
      <td>${formatarData(p.iniciada_em)}</td>
      <td>${adversario}</td>
      <td>${deOutros ? '<span title="Partida de outras pessoas">—</span>' : p.cor_jogador === 'brancas' ? 'Brancas' : 'Pretas'}</td>
      <td>${escaparHtml(textoTempo(p))}</td>
      <td>${onde}</td>
      <td><span class="resultado ${resultado.classe}">${resultado.texto}</span>${motivo}</td>
      <td class="numero">${p.lances}</td>
      <td class="numero" title="${deOutros ? 'Precisão das brancas' : 'Sua precisão'} na análise da partida">${p.precisao === null ? '—' : `${Math.round(p.precisao)}%`}</td>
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
      <div class="importar-pgn">
        <p class="importar-texto">Tem partidas num arquivo <strong>PGN</strong> (de um torneio, de um aluno, de um livro)?</p>
        <button type="button" class="botao botao-secundario" data-acao="importar-pgn">Importar um arquivo PGN</button>
        <p class="importar-pgn-resultado campo-dica" aria-live="polite" hidden></p>
      </div>
      <form class="filtros">
        <label>Origem
          <select name="origem">
            <option value="">Todas</option>
            <option value="app">Jogadas aqui</option>
            <option value="lichess">Lichess</option>
            <option value="chesscom">Chess.com</option>
            <option value="pgn">Arquivo PGN</option>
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
    const site = ['lichess', 'chesscom', 'pgn'].includes(form.origem.value);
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

  // ---- Importar um arquivo PGN (8.1) ------------------------------------------------------------

  const elPgn = raiz.querySelector('.importar-pgn');
  const elPgnResultado = raiz.querySelector('.importar-pgn-resultado');

  async function importarPgn() {
    let contas = [];
    try {
      const s = await obter('/api/importacao');
      contas = Object.values(s.contas || {}).map((c) => c.usuario).filter(Boolean);
    } catch {
      // sem as contas, o nome fica vazio
    }
    const caixa = document.createElement('form');
    caixa.className = 'ajustes form-pgn';
    caixa.innerHTML = `
      <p class="campo-dica">Escolha o arquivo <code>.pgn</code> (ou cole o texto). As partidas terminadas entram em Minhas
        partidas e podem ser analisadas e revisadas como as outras. Importar o mesmo arquivo de novo não repete nada.</p>
      <p><input type="file" name="arquivo" accept=".pgn,.txt,text/plain"></p>
      <label class="ajuste ajuste-coluna"><span>Ou cole o PGN</span>
        <textarea name="texto" rows="5" spellcheck="false"></textarea></label>
      <fieldset class="editor-grupo"><legend>De quem são as partidas?</legend>
        <label><input type="radio" name="dono" value="outros" checked> De outras pessoas (para estudar)</label>
        <label><input type="radio" name="dono" value="meu"> Minhas. Meu nome no PGN:</label>
        <input type="text" name="nome" maxlength="80" list="nomes-pgn" placeholder="como está nas tags White e Black">
        <datalist id="nomes-pgn">${contas.map((c) => `<option value="${escaparHtml(c)}"></option>`).join('')}</datalist>
      </fieldset>
      <p class="campo-dica">As partidas de outras pessoas não entram no seu progresso. Os nomes ficam só aqui: nunca
        vão para a IA.</p>`;
    let textoArquivo = null;
    caixa.arquivo.addEventListener('change', async () => {
      const arquivo = caixa.arquivo.files[0];
      if (!arquivo) return;
      if (arquivo.size > 5_000_000) {
        avisar('O arquivo é grande demais (mais de 5 MB). Divida-o em arquivos menores.');
        caixa.arquivo.value = '';
        return;
      }
      try {
        textoArquivo = await lerArquivoPgn(arquivo);
        caixa.texto.value = textoArquivo.length > 20000 ? `${textoArquivo.slice(0, 20000)}\n…` : textoArquivo;
        caixa.texto.readOnly = true;
      } catch {
        avisar('Não foi possível ler esse arquivo.');
      }
    });
    caixa.nome.addEventListener('focus', () => { caixa.querySelector('input[value="meu"]').checked = true; });
    const ok = await abrirModal({ titulo: 'Importar um arquivo PGN', conteudo: caixa,
      botoes: [{ texto: 'Importar', valor: true }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!ok || !ativo) return;
    const texto = textoArquivo ?? caixa.texto.value;
    if (!texto.trim()) {
      avisar('Escolha um arquivo ou cole o PGN.');
      return;
    }
    const dono = caixa.querySelector('input[name="dono"]:checked').value;
    elPgnResultado.hidden = false;
    elPgnResultado.className = 'importar-pgn-resultado campo-dica status-pensando';
    elPgnResultado.textContent = 'Lendo as partidas…';
    try {
      const r = await enviar('/api/pgn/importar', { texto, dono, nome: caixa.nome.value });
      if (!ativo) return;
      elPgnResultado.className = 'importar-pgn-resultado campo-dica';
      elPgnResultado.textContent = textoImportacaoPgn(r) + (r.novas
        ? ' Elas estão na lista (origem "Arquivo PGN"); abra uma e use "Analisar partida" para ver os erros e acertos.' : '');
      if (r.novas) {
        form.origem.value = 'pgn';
        carregar();
      }
    } catch (erro) {
      if (!ativo) return;
      elPgnResultado.className = 'importar-pgn-resultado campo-dica importar-erro';
      elPgnResultado.textContent = erro.message;
    }
  }

  elPgn.addEventListener('click', (e) => {
    if (e.target.closest('[data-acao="importar-pgn"]')) importarPgn();
  });

  form.addEventListener('change', carregar);
  carregar();
  acompanhar();
  return () => {
    ativo = false;
    clearTimeout(temporizador);
  };
}
