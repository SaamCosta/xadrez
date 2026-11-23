// Fichas de exercícios para imprimir (8.2): o professor escolhe a origem (puzzles do banco ou Minhas posições),
// o título e a turma; o servidor sorteia e grava a ficha com um código e monta a página A4 (/ficha/CÓDIGO).
// Aqui: o formulário, a pré-visualização (um iframe com a página), Imprimir (o print() do iframe abre o diálogo de
// impressão do WebView2), Salvar em PDF (o servidor, pelo Edge sem janela) e a lista das fichas feitas.
// Endereços: #/fichas, #/fichas?origem=posicoes&pasta=Aula%201, #/fichas?codigo=K7Q2MX.
import { avisar, enviar, obter } from '../api.js';
import { abrirModal } from '../componentes/modal.js';
import { alternarEscolha, dataCurta, normalizarCodigo, parametrosDaTela, textoDisponiveis, textoPdf, zoomDaPrevia }
  from '../fichas-comum.js';
import { textoVez } from '../analise-comum.js';
import { escaparHtml } from '../revisao-comum.js';

export function montar(raiz, parametros) {
  raiz.innerHTML = `
    <section class="tela-fichas">
      <div class="minhas-topo"><h2>Fichas de exercícios</h2></div>
      <p class="campo-dica">Uma folha A4 com diagramas numerados para imprimir ou salvar em PDF. O gabarito sai numa folha
        separada, com os lances em português. Cada ficha tem um código: pelo código, ela volta igual.</p>
      <div class="fichas-corpo">
        <form class="ficha-form ajustes" novalidate>
          <fieldset class="ajuste ficha-origem"><legend>De onde vêm os exercícios</legend>
            <label class="ajuste-caixa"><input type="radio" name="origem" value="puzzles" checked> Do banco de puzzles</label>
            <label class="ajuste-caixa"><input type="radio" name="origem" value="posicoes"> De Minhas posições</label>
          </fieldset>
          <div class="ficha-puzzles">
            <p class="aviso-banco campo-dica" hidden>O banco de puzzles ainda não foi baixado: vá em
              <a href="#/puzzles">Puzzles</a> e aperte "Baixar puzzles", ou use Minhas posições.</p>
            <label class="ajuste"><span>Tema</span><select name="tema"><option value="">Todos os temas</option></select></label>
            <div class="ficha-linha">
              <label class="ajuste"><span>Rating de</span><input type="number" name="rating_min" min="400" max="2600" step="50" value="600"></label>
              <label class="ajuste"><span>até</span><input type="number" name="rating_max" min="400" max="2600" step="50" value="900"></label>
              <label class="ajuste"><span>Exercícios</span><select name="quantidade">
                ${[6, 7, 8, 9, 10, 11, 12].map((n) => `<option value="${n}"${n === 8 ? ' selected' : ''}>${n}</option>`).join('')}</select></label>
            </div>
            <div class="ficha-linha">
              <label class="ajuste"><span>Quem joga</span><select name="quem_joga">
                <option value="tanto_faz">Tanto faz</option><option value="brancas">Só as brancas</option>
                <option value="pretas">Só as pretas</option></select></label>
              <label class="ajuste"><span>Tamanho da resposta</span><select name="max_lances">
                <option value="0">Tanto faz</option><option value="1">1 lance</option>
                <option value="2">Até 2 lances</option><option value="3">Até 3 lances</option></select></label>
            </div>
            <p class="ficha-disponiveis campo-dica" aria-live="polite"></p>
          </div>
          <div class="ficha-posicoes" hidden>
            <label class="ajuste"><span>Posições</span><select name="pasta"></select></label>
            <div class="ficha-escolha" hidden></div>
            <label class="ajuste"><span>Resposta no gabarito</span><select name="resposta">
              <option value="anotacao">Da anotação (sem anotação, do computador)</option>
              <option value="computador">Do computador, em todas</option></select></label>
          </div>
          <label class="ajuste"><span>Título</span><input type="text" name="titulo" maxlength="80"
            placeholder="(automático: o tema ou a pasta)"></label>
          <label class="ajuste"><span>Turma ou aluno (opcional)</span><input type="text" name="turma" maxlength="60"
            placeholder="Ex.: Turma de sábado"></label>
          <label class="ajuste"><span>Tabuleiro</span><select name="orientacao">
            <option value="quem_joga">Do lado de quem joga</option><option value="brancas">Brancas sempre embaixo</option>
            <option value="como_salva" hidden>Como a posição foi salva</option></select></label>
          <button type="submit" class="botao botao-grande">Montar a ficha</button>
        </form>
        <div class="ficha-previa">
          <div class="ficha-acoes" hidden>
            <span class="ficha-codigo"></span>
            <button type="button" class="botao" data-acao="imprimir">Imprimir a ficha</button>
            <button type="button" class="botao botao-secundario" data-acao="imprimir-gabarito">Imprimir o gabarito</button>
            <button type="button" class="botao botao-secundario" data-acao="pdf">Salvar em PDF</button>
            <button type="button" class="botao botao-texto" data-acao="sortear">Sortear outros exercícios</button>
          </div>
          <p class="ficha-pdf campo-dica" hidden></p>
          <div class="ficha-quadro"><p class="vazio">A ficha aparece aqui depois de "Montar a ficha".</p></div>
        </div>
      </div>
      <div class="fichas-feitas">
        <div class="minhas-topo"><h3>Fichas feitas</h3>
          <form class="ficha-pelo-codigo"><label>Abrir pelo código <input type="text" name="codigo" maxlength="9"
            placeholder="K7Q-2MX"></label> <button type="submit" class="botao botao-secundario botao-pequeno">Abrir</button></form>
        </div>
        <div class="lista-fichas"><p class="carregando">Carregando…</p></div>
      </div>
    </section>`;

  const form = raiz.querySelector('.ficha-form');
  const elPuzzles = raiz.querySelector('.ficha-puzzles');
  const elPosicoes = raiz.querySelector('.ficha-posicoes');
  const elEscolha = raiz.querySelector('.ficha-escolha');
  const elDisponiveis = raiz.querySelector('.ficha-disponiveis');
  const elAcoes = raiz.querySelector('.ficha-acoes');
  const elQuadro = raiz.querySelector('.ficha-quadro');
  const elPdf = raiz.querySelector('.ficha-pdf');
  const elLista = raiz.querySelector('.lista-fichas');
  const botaoMontar = form.querySelector('button[type="submit"]');
  let ativo = true;
  let ficha = null;          // a ficha mostrada
  let posicoes = [];         // Minhas posições
  let escolhidas = [];       // ids marcados um a um, na ordem dos cliques
  let espera = null;         // o pedido de contagem (atrasado enquanto o professor digita)
  let ocupado = false;
  const impressoras = [];    // iframes escondidos usados para imprimir

  const origem = () => form.origem.value;

  function valores() {
    return {
      origem: origem(), titulo: form.titulo.value, turma: form.turma.value, orientacao: form.orientacao.value,
      tema: form.tema.value, rating_min: form.rating_min.value, rating_max: form.rating_max.value,
      quantidade: form.quantidade.value, quem_joga: form.quem_joga.value, max_lances: form.max_lances.value,
      pasta: form.pasta.value, resposta: form.resposta.value,
    };
  }

  function mostrarOrigem() {
    const dePosicoes = origem() === 'posicoes';
    elPuzzles.hidden = dePosicoes;
    elPosicoes.hidden = !dePosicoes;
    const comoSalva = form.orientacao.querySelector('option[value="como_salva"]');
    comoSalva.hidden = !dePosicoes;
    if (!dePosicoes && form.orientacao.value === 'como_salva') form.orientacao.value = 'quem_joga';
    if (dePosicoes) desenharEscolha(); else contar();
  }

  // ---- Puzzles: os temas e quantos servem ----

  async function carregarTemas() {
    let dados;
    try {
      dados = await obter('/api/puzzles/por-tema');
    } catch {
      return;
    }
    if (!ativo) return;
    if (!dados.temas.length) {
      raiz.querySelector('.aviso-banco').hidden = false;
      elDisponiveis.textContent = '';
      if (!parametros.get('origem')) {
        form.origem.value = 'posicoes';
        mostrarOrigem();
      }
      return;
    }
    const porGrupo = {};
    for (const t of dados.temas) (porGrupo[t.grupo] ||= []).push(t);
    const grupos = Object.entries(dados.grupos).filter(([g]) => porGrupo[g]);
    form.tema.insertAdjacentHTML('beforeend', grupos.map(([g, nome]) => `<optgroup label="${escaparHtml(nome)}">${
      porGrupo[g].map((t) => `<option value="${t.tema}">${escaparHtml(t.nome)}</option>`).join('')}</optgroup>`).join(''));
    const tema = parametros.get('tema') || 'fork';
    if (dados.temas.some((t) => t.tema === tema)) form.tema.value = tema;
    contar();
  }

  function contar() {
    clearTimeout(espera);
    if (origem() !== 'puzzles') return;
    espera = setTimeout(async () => {
      const p = parametrosDaTela(valores(), escolhidas);
      try {
        const r = await enviar('/api/fichas/contar', p);
        if (ativo && origem() === 'puzzles') elDisponiveis.textContent = textoDisponiveis(r.quantos, p.quantidade);
      } catch {
        if (ativo) elDisponiveis.textContent = '';
      }
    }, 250);
  }

  // ---- Minhas posições ----

  async function carregarPosicoes() {
    let dados;
    try {
      dados = await obter('/api/posicoes');
    } catch (erro) {
      if (ativo) elEscolha.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
      return;
    }
    if (!ativo) return;
    posicoes = dados.posicoes.slice().sort((a, b) => a.id - b.id);
    const opcoes = ['<option value="__escolher__">Marcar uma a uma</option>',
      ...dados.pastas.map((p) => `<option value="${escaparHtml(p.nome)}">${escaparHtml(p.nome || 'Sem pasta')} (${p.quantas} posiç${p.quantas === 1 ? 'ão' : 'ões'})</option>`)];
    form.pasta.innerHTML = opcoes.join('');
    const pedida = parametros.get('pasta');
    if (pedida !== null && dados.pastas.some((p) => p.nome === pedida)) form.pasta.value = pedida;
    else if (dados.pastas.length) form.pasta.value = dados.pastas[0].nome;
    desenharEscolha();
  }

  function desenharEscolha() {
    if (!posicoes.length) {
      elEscolha.hidden = false;
      elEscolha.innerHTML = `<p class="campo-dica">Você ainda não salvou nenhuma posição. Salve no <a href="#/analise">Tabuleiro
        de análise</a> (botão "Salvar posição"), com a resposta na anotação.</p>`;
      return;
    }
    const umaAUma = form.pasta.value === '__escolher__';
    if (!umaAUma) {
      const daPasta = posicoes.filter((p) => p.pasta === form.pasta.value);
      const semAnotacao = daPasta.filter((p) => !p.anotacao.trim()).length;
      elEscolha.hidden = false;
      elEscolha.innerHTML = `<p class="campo-dica">${daPasta.length > 12
        ? `A pasta tem ${daPasta.length} posições: a ficha sorteia 12 (pelo código).`
        : `${daPasta.length} diagrama${daPasta.length === 1 ? '' : 's'}, na ordem em que foram salvos.`}${semAnotacao
        ? ` ${semAnotacao} sem anotação: a resposta delas vem do computador.` : ''}</p>`;
      return;
    }
    elEscolha.hidden = false;
    elEscolha.innerHTML = `<p class="campo-dica">Marque até 12; a ordem dos cliques é a ordem dos diagramas
      (${escolhidas.length} marcada${escolhidas.length === 1 ? '' : 's'}).</p>
      <ul class="lista-escolha">${posicoes.map((p) => {
        const ordem = escolhidas.indexOf(p.id);
        return `<li><label class="ajuste-caixa"><input type="checkbox" data-id="${p.id}"${ordem >= 0 ? ' checked' : ''}>
          <span class="escolha-ordem">${ordem >= 0 ? ordem + 1 : ''}</span>
          <span>${escaparHtml(p.titulo)}<small> · ${textoVez(p.fen)}${p.pasta ? ` · ${escaparHtml(p.pasta)}` : ''}${
            p.anotacao.trim() ? '' : ' · sem anotação'}</small></span></label></li>`;
      }).join('')}</ul>`;
  }

  // ---- A ficha ----

  function mostrarFicha(nova) {
    ficha = nova;
    elAcoes.hidden = false;
    elPdf.hidden = true;
    raiz.querySelector('.ficha-codigo').innerHTML = `Ficha <strong>${nova.codigo_bonito}</strong> · ${nova.itens.length}
      exercício${nova.itens.length === 1 ? '' : 's'}`;
    const quadro = document.createElement('iframe');
    quadro.className = 'ficha-iframe';
    quadro.title = `Pré-visualização da ficha ${nova.codigo_bonito}`;
    quadro.src = `/ficha/${nova.codigo}`;
    quadro.addEventListener('load', () => ajustarZoom(quadro));
    elQuadro.replaceChildren(quadro);
  }

  function ajustarZoom(quadro) {
    try {
      quadro.contentDocument.documentElement.style.zoom = zoomDaPrevia(quadro.clientWidth - 18);
    } catch {
      // sem acesso ao documento: fica no tamanho real (com rolagem)
    }
  }

  async function gerar(substituir = null) {
    if (ocupado) return;
    const p = parametrosDaTela(valores(), escolhidas);
    if (p.origem === 'posicoes' && p.ids && !p.ids.length) {
      avisar('Marque as posições da ficha.');
      return;
    }
    ocupado = true;
    botaoMontar.disabled = true;
    const precisaComputador = p.origem === 'posicoes';
    elQuadro.innerHTML = `<p class="carregando">${precisaComputador
      ? 'Montando a ficha… (as posições sem anotação esperam o computador: alguns segundos cada)' : 'Montando a ficha…'}</p>`;
    try {
      const r = await enviar('/api/fichas', { parametros: p, substituir });
      if (!ativo) return;
      mostrarFicha(r.ficha);
      carregarLista();
    } catch (erro) {
      if (!ativo) return;
      elQuadro.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
      if (ficha) mostrarFicha(ficha);
    } finally {
      ocupado = false;
      botaoMontar.disabled = false;
    }
  }

  async function abrir(codigo) {
    try {
      const r = await obter(`/api/fichas/${encodeURIComponent(codigo)}`);
      if (ativo) mostrarFicha(r.ficha);
    } catch (erro) {
      avisar(erro.message);
    }
  }

  function imprimir(parte) {
    if (!ficha) return;
    const quadro = document.createElement('iframe');
    quadro.className = 'ficha-impressora';
    quadro.setAttribute('aria-hidden', 'true');
    quadro.tabIndex = -1;
    quadro.src = `/ficha/${ficha.codigo}?parte=${parte}`;
    quadro.addEventListener('load', () => {
      try {
        quadro.contentWindow.focus();
        quadro.contentWindow.print();
      } catch {
        avisar('Não foi possível abrir a impressão. Use "Salvar em PDF" e imprima o arquivo.');
      }
    });
    document.body.append(quadro);
    impressoras.push(quadro);
    enviar(`/api/fichas/${ficha.codigo}/impressa`).catch(() => {});
  }

  async function salvarPdf(botao) {
    if (!ficha) return;
    botao.disabled = true;
    const texto = botao.textContent;
    botao.textContent = 'Criando o PDF…';
    try {
      const r = await enviar(`/api/fichas/${ficha.codigo}/pdf`);
      if (!ativo) return;
      elPdf.hidden = false;
      elPdf.innerHTML = `${escaparHtml(textoPdf(r))} <button type="button" class="botao botao-texto botao-pequeno"
        data-acao="mostrar-pdf">Mostrar o arquivo</button>`;
      carregarLista();
    } catch (erro) {
      avisar(erro.message, 7000);
    } finally {
      botao.disabled = false;
      botao.textContent = texto;
    }
  }

  // ---- Fichas feitas ----

  async function carregarLista() {
    let dados;
    try {
      dados = await obter('/api/fichas');
    } catch (erro) {
      if (ativo) elLista.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
      return;
    }
    if (!ativo) return;
    if (!dados.fichas.length) {
      elLista.innerHTML = '<p class="vazio">Nenhuma ficha ainda.</p>';
      return;
    }
    elLista.innerHTML = `<table class="tabela tabela-fichas"><thead><tr><th>Código</th><th>Título</th><th>De onde</th>
      <th>Feita em</th><th></th></tr></thead><tbody>${dados.fichas.map((f) => `
        <tr data-codigo="${f.codigo}"><td><strong>${f.codigo_bonito}</strong></td>
          <td>${escaparHtml(f.titulo)}${f.turma ? `<small> · ${escaparHtml(f.turma)}</small>` : ''}</td>
          <td>${escaparHtml(f.descricao)} · ${f.quantos} exercício${f.quantos === 1 ? '' : 's'}</td>
          <td>${dataCurta(f.criada_em)}${f.impressa_em ? '' : ' <small>(não impressa)</small>'}</td>
          <td class="acoes-linha"><button type="button" class="botao botao-pequeno" data-acao="abrir">Abrir</button>
            <button type="button" class="botao botao-texto botao-pequeno botao-perigo" data-acao="apagar">Apagar</button></td>
        </tr>`).join('')}</tbody></table>${dados.total > dados.fichas.length
        ? `<p class="campo-dica">Mostrando as ${dados.fichas.length} mais novas de ${dados.total}.</p>` : ''}`;
  }

  async function apagar(codigo) {
    const ok = await abrirModal({ titulo: 'Apagar esta ficha?', texto: 'Ela sai da lista e o código deixa de abri-la. Os papéis já impressos não mudam.',
      botoes: [{ texto: 'Apagar', valor: true, classe: 'botao-perigo' }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!ok || !ativo) return;
    try {
      await enviar(`/api/fichas/${codigo}/apagar`);
      if (ficha?.codigo === codigo) {
        ficha = null;
        elAcoes.hidden = true;
        elPdf.hidden = true;
        elQuadro.innerHTML = '<p class="vazio">A ficha aparece aqui depois de "Montar a ficha".</p>';
      }
      carregarLista();
    } catch (erro) {
      avisar(erro.message);
    }
  }

  // ---- Eventos ----

  form.addEventListener('change', (e) => {
    if (e.target.name === 'origem') mostrarOrigem();
    else if (e.target.name === 'pasta') desenharEscolha();
    else if (['tema', 'quantidade', 'quem_joga', 'max_lances'].includes(e.target.name)) contar();
  });
  form.addEventListener('input', (e) => {
    if (e.target.name === 'rating_min' || e.target.name === 'rating_max') contar();
  });
  form.addEventListener('submit', (e) => {
    e.preventDefault();
    gerar();
  });
  elEscolha.addEventListener('change', (e) => {
    const caixa = e.target.closest('input[type="checkbox"][data-id]');
    if (!caixa) return;
    const r = alternarEscolha(escolhidas, Number(caixa.dataset.id));
    if (r.recusada) avisar('Uma ficha tem no máximo 12 posições.');
    escolhidas = r.lista;
    desenharEscolha();
  });
  elAcoes.addEventListener('click', (e) => {
    const botao = e.target.closest('button[data-acao]');
    if (!botao) return;
    if (botao.dataset.acao === 'imprimir') imprimir('exercicios');
    else if (botao.dataset.acao === 'imprimir-gabarito') imprimir('gabarito');
    else if (botao.dataset.acao === 'pdf') salvarPdf(botao);
    else if (botao.dataset.acao === 'sortear') gerar(ficha?.codigo);
  });
  elPdf.addEventListener('click', (e) => {
    if (e.target.closest('[data-acao="mostrar-pdf"]')) enviar('/api/fichas/abrir-pasta').catch((erro) => avisar(erro.message));
  });
  elLista.addEventListener('click', (e) => {
    const botao = e.target.closest('button[data-acao]');
    if (!botao) return;
    const codigo = botao.closest('tr').dataset.codigo;
    if (botao.dataset.acao === 'abrir') abrir(codigo);
    else apagar(codigo);
  });
  raiz.querySelector('.ficha-pelo-codigo').addEventListener('submit', (e) => {
    e.preventDefault();
    const codigo = normalizarCodigo(e.target.codigo.value);
    if (!codigo) {
      avisar('O código tem 6 letras e números (por exemplo, K7Q-2MX).');
      return;
    }
    abrir(codigo);
  });
  const aoRedimensionar = () => {
    const quadro = elQuadro.querySelector('.ficha-iframe');
    if (quadro) ajustarZoom(quadro);
  };
  window.addEventListener('resize', aoRedimensionar);

  if (parametros.get('origem') === 'posicoes') form.origem.value = 'posicoes';
  mostrarOrigem();
  carregarTemas();
  carregarPosicoes();
  carregarLista();
  const codigoPedido = normalizarCodigo(parametros.get('codigo'));
  if (codigoPedido) abrir(codigoPedido);

  return () => {
    ativo = false;
    clearTimeout(espera);
    window.removeEventListener('resize', aoRedimensionar);
    // Um iframe de impressão não pode sair antes do diálogo fechar: o print() segura a página até lá
    for (const quadro of impressoras) quadro.remove();
  };
}
