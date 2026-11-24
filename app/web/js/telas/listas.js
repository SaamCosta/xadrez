// Listas de exercícios do professor (8.4): #/listas (as listas) e #/listas?id=N (o editor).
// Cada exercício parte de uma posição de Minhas posições: o professor joga no tabuleiro a resposta certa (uma ou
// mais) e os erros comuns (com o que o aluno vai ler), e escreve o texto, a dica e o acerto. "Salvar o arquivo"
// confere tudo com o computador (o mesmo critério das lições da trilha) e grava um .xadrez-licao na área de
// trabalho, para mandar aos alunos. O rascunho fica no banco do perfil (salvo sozinho a cada mudança).
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar, obter } from '../api.js';
import { abrirModal } from '../componentes/modal.js';
import { escolherPromocao } from '../componentes/promocao.js';
import { partesDoFen, resumoAnotacao, textoVez } from '../analise-comum.js';
import {
  MAX_EXERCICIOS, PERGUNTA_PADRAO, RETORNO_PADRAO, adicionarLance, corDaVez, exercicioDaPosicao, linhasDosProblemas,
  moverExercicio, removerLance, semResposta, textoRespostas, textoSalvo,
} from '../listas-comum.js';
import { sanParaPt } from '../notacao.js';
import { escaparHtml } from '../revisao-comum.js';
import { COR_CG, calcularDestinos } from '../tabuleiro-comum.js';

const ESPERA_SALVAR = 700; // ms sem mudanças antes de gravar o rascunho

function miniTabuleiro(el, fen, orientacao) {
  return Chessground(el, {
    fen: partesDoFen(fen).tabuleiro, orientation: orientacao === 'pretas' ? 'black' : 'white',
    viewOnly: true, coordinates: false, animation: { enabled: false }, drawable: { enabled: false },
  });
}

// ---- As listas -----------------------------------------------------------------------------------------------

function montarListas(raiz) {
  raiz.innerHTML = `
    <section class="listas">
      <div class="minhas-topo">
        <h2>Listas de exercícios</h2>
        <div class="acoes">
          <button type="button" class="botao" data-acao="nova">+ Nova lista</button>
          <a class="botao botao-secundario" href="#/posicoes">Minhas posições</a>
        </div>
      </div>
      <p class="campo-dica">Monte uma lista com as suas posições salvas, confira as respostas com o computador e salve um
        arquivo para mandar aos alunos. Eles importam em Aprender → Dos professores e fazem como uma lição, com estrelas.</p>
      <div class="listas-corpo"><p class="carregando">Carregando…</p></div>
    </section>`;
  const corpo = raiz.querySelector('.listas-corpo');
  let ativo = true;

  async function carregar() {
    let dados;
    try {
      dados = await obter('/api/listas');
    } catch (erro) {
      if (ativo) corpo.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
      return;
    }
    if (!ativo) return;
    if (!dados.listas.length) {
      corpo.innerHTML = '<p class="vazio">Nenhuma lista ainda. Use "+ Nova lista" para começar.</p>';
      return;
    }
    corpo.innerHTML = `<ul class="listas-lista">${dados.listas.map((l) => `
      <li><a class="lista-item" href="#/listas?id=${l.id}">
        <span class="lista-titulo">${escaparHtml(l.titulo)}</span>
        <span class="lista-info">${l.exercicios === 1 ? '1 exercício' : `${l.exercicios} exercícios`}${l.autor ? ` · ${escaparHtml(l.autor)}` : ''}
          · ${l.salva_em ? `arquivo salvo em ${l.salva_em.slice(8, 10)}/${l.salva_em.slice(5, 7)}` : 'arquivo ainda não salvo'}</span>
      </a></li>`).join('')}</ul>`;
  }

  raiz.querySelector('[data-acao="nova"]').addEventListener('click', async () => {
    const form = document.createElement('form');
    form.className = 'ajustes';
    form.innerHTML = `
      <label class="ajuste"><span>Título</span><input type="text" name="titulo" maxlength="80" required
        placeholder="Ex.: Garfos — aula 5"></label>
      <label class="ajuste"><span>Quem fez</span><input type="text" name="autor" maxlength="60" placeholder="Ex.: Prof. Silva (opcional)"></label>`;
    const ok = await abrirModal({ titulo: 'Nova lista de exercícios', conteudo: form,
      botoes: [{ texto: 'Criar', valor: true }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!ok || !ativo) return;
    try {
      const { lista } = await enviar('/api/listas', { titulo: form.titulo.value, autor: form.autor.value });
      location.hash = `#/listas?id=${lista.id}`;
    } catch (erro) {
      avisar(erro.message);
    }
  });

  carregar();
  return () => { ativo = false; };
}

// ---- O editor de uma lista --------------------------------------------------------------------------------------

function montarEditor(raiz, listaId) {
  raiz.innerHTML = `
    <section class="lista-editor">
      <div class="minhas-topo">
        <h2>Lista de exercícios</h2>
        <div class="acoes"><a class="botao botao-secundario" href="#/listas">← Todas as listas</a></div>
      </div>
      <div class="lista-corpo"><p class="carregando">Carregando…</p></div>
    </section>`;
  const corpo = raiz.querySelector('.lista-corpo');
  let lista = null;
  let editando = null;       // índice do exercício aberto no editor (null = a lista)
  let tabuleiros = [];
  let cg = null;
  let temporizador = null;
  let salvando = Promise.resolve();
  let ativo = true;
  let anotacoes = new Map(); // posicao_id → anotação (lembrete para o professor)

  const limparTabuleiros = () => {
    for (const t of tabuleiros) t.destroy();
    tabuleiros = [];
    if (cg) { cg.destroy(); cg = null; }
  };

  // ---- Gravar o rascunho -------------------------------------------------------------------------------

  function marcarEstado(texto) {
    const el = corpo.querySelector('.salvo-estado');
    if (el) el.textContent = texto;
  }

  function agendarSalvar() {
    marcarEstado('Salvando…');
    clearTimeout(temporizador);
    temporizador = setTimeout(salvarAgora, ESPERA_SALVAR);
  }

  function salvarAgora() {
    clearTimeout(temporizador);
    temporizador = null;
    const dados = { titulo: lista.titulo, resumo: lista.resumo, autor: lista.autor, exercicios: lista.exercicios };
    salvando = salvando.then(() => enviar(`/api/listas/${listaId}`, dados)).then(() => {
      if (ativo) marcarEstado('Rascunho salvo');
    }).catch((erro) => {
      if (ativo) { marcarEstado('Não foi salvo'); avisar(erro.message); }
    });
    return salvando;
  }

  // ---- A lista ------------------------------------------------------------------------------------------

  function desenharLista() {
    limparTabuleiros();
    editando = null;
    const faltam = semResposta(lista.exercicios);
    corpo.innerHTML = `
      <form class="ajustes lista-dados">
        <label class="ajuste"><span>Título</span><input type="text" name="titulo" maxlength="80" required></label>
        <label class="ajuste"><span>Quem fez</span><input type="text" name="autor" maxlength="60" placeholder="(opcional)"></label>
        <label class="ajuste ajuste-coluna"><span>Resumo para os alunos</span><textarea name="resumo" rows="2" maxlength="300"
          placeholder="Ex.: Oito garfos de cavalo, do mais fácil ao mais difícil."></textarea></label>
      </form>
      <div class="lista-topo-exercicios">
        <h3>Exercícios <small>(${lista.exercicios.length} de ${MAX_EXERCICIOS})</small></h3>
        <span class="salvo-estado comentario-suave" aria-live="polite">Rascunho salvo</span>
      </div>
      ${lista.exercicios.length ? `<ol class="exercicios-lista">${lista.exercicios.map((e, i) => `
        <li class="exercicio-cartao" data-indice="${i}">
          <div class="mini-tabuleiro"></div>
          <div class="exercicio-texto">
            <h4>${i + 1}. ${escaparHtml(e.titulo || 'Sem título')}</h4>
            <p class="posicao-info">${textoVez(e.fen)}${e.conceitual ? ' · aceita um tipo de lance' : ''}</p>
            <p class="${e.respostas.length ? '' : 'comentario-alerta'}">${escaparHtml(textoRespostas(e))}${e.erros_comuns.length
              ? ` · ${e.erros_comuns.length === 1 ? '1 erro comum' : `${e.erros_comuns.length} erros comuns`}` : ''}</p>
            <div class="posicao-acoes">
              <button type="button" class="botao botao-pequeno" data-acao="editar">Editar</button>
              <button type="button" class="botao botao-texto botao-pequeno" data-acao="subir" ${i === 0 ? 'disabled' : ''} title="Subir">▲</button>
              <button type="button" class="botao botao-texto botao-pequeno" data-acao="descer" ${i === lista.exercicios.length - 1 ? 'disabled' : ''} title="Descer">▼</button>
              <button type="button" class="botao botao-texto botao-pequeno botao-perigo" data-acao="tirar">Tirar da lista</button>
            </div>
          </div>
        </li>`).join('')}</ol>` : '<p class="vazio">Nenhum exercício ainda. Comece pelas suas posições salvas.</p>'}
      <div class="acoes">
        <button type="button" class="botao botao-secundario" data-acao="adicionar" ${lista.exercicios.length >= MAX_EXERCICIOS ? 'disabled' : ''}>
          + Exercícios de Minhas posições</button>
      </div>
      <div class="lista-salvar">
        <h3>Mandar para os alunos</h3>
        <p class="campo-dica">"Salvar o arquivo" confere cada resposta com o computador (pode levar alguns segundos por
          exercício): uma resposta errada, ou outro lance tão bom quanto ela, aparece aqui para você acertar antes.
          ${faltam.length ? `<br><strong>Falta a resposta ${faltam.length === 1 ? 'no exercício' : 'nos exercícios'} ${faltam.join(', ')}.</strong>` : ''}</p>
        <div class="acoes">
          <button type="button" class="botao" data-acao="arquivo" ${lista.exercicios.length ? '' : 'disabled'}>Salvar o arquivo</button>
          <button type="button" class="botao botao-secundario" data-acao="experimentar" ${lista.exercicios.length ? '' : 'disabled'}>Experimentar como aluno</button>
          <button type="button" class="botao botao-texto botao-perigo" data-acao="apagar">Apagar a lista</button>
        </div>
        <div class="lista-resultado" aria-live="polite"></div>
      </div>`;
    const form = corpo.querySelector('.lista-dados');
    form.titulo.value = lista.titulo;
    form.autor.value = lista.autor;
    form.resumo.value = lista.resumo;
    form.addEventListener('input', () => {
      lista.titulo = form.titulo.value;
      lista.autor = form.autor.value;
      lista.resumo = form.resumo.value;
      if (lista.titulo.trim()) agendarSalvar();
      else marcarEstado('Dê um título à lista');
    });
    lista.exercicios.forEach((e, i) => {
      const el = corpo.querySelector(`.exercicio-cartao[data-indice="${i}"] .mini-tabuleiro`);
      tabuleiros.push(miniTabuleiro(el, e.fen, e.orientacao));
    });
  }

  function mostrarResultado(html, classe) {
    const el = corpo.querySelector('.lista-resultado');
    if (el) el.innerHTML = html ? `<div class="${classe}">${html}</div>` : '';
  }

  async function conferirE(acao) {
    if (!lista.titulo.trim()) { avisar('Dê um título à lista.'); return; }
    const botoes = [...corpo.querySelectorAll('.lista-salvar button')];
    botoes.forEach((b) => { b.disabled = true; });
    mostrarResultado(`Conferindo ${lista.exercicios.length === 1 ? 'o exercício' : `os ${lista.exercicios.length} exercícios`} com o computador…`, 'comentario-suave');
    try {
      await salvarAgora();
      const r = await enviar(`/api/listas/${listaId}/${acao}`);
      if (!ativo) return;
      if (!r.ok) {
        mostrarResultado(`<p><strong>Ainda não dá para mandar esta lista:</strong></p><ul>${linhasDosProblemas(r.problemas)
          .map((l) => `<li>${escaparHtml(l)}</li>`).join('')}</ul>`, 'comentario-alerta');
      } else if (acao === 'arquivo') {
        mostrarResultado(`<p>${escaparHtml(textoSalvo(r))}</p><button type="button" class="botao botao-texto" data-acao="pasta">Mostrar o arquivo</button>`,
          'comentario-ok');
      } else {
        location.hash = `#/licao?id=${encodeURIComponent(r.licao.id)}`;
      }
    } catch (erro) {
      if (ativo) mostrarResultado(`<p>${escaparHtml(erro.message)}</p>`, 'comentario-alerta');
    } finally {
      if (ativo) botoes.forEach((b) => { b.disabled = false; });
    }
  }

  async function adicionarDePosicoes() {
    let dados;
    try {
      dados = await obter('/api/posicoes');
    } catch (erro) {
      avisar(erro.message);
      return;
    }
    if (!dados.posicoes.length) {
      await abrirModal({ titulo: 'Nenhuma posição salva', texto: 'Salve posições no Tabuleiro de análise (botão "Salvar posição") e volte aqui.',
        botoes: [{ texto: 'Entendi', valor: true }] });
      return;
    }
    const vaga = MAX_EXERCICIOS - lista.exercicios.length;
    const caixa = document.createElement('div');
    caixa.className = 'escolher-posicoes';
    caixa.innerHTML = `
      <p class="campo-dica">Marque as posições (na ordem em que devem aparecer). Cabem mais ${vaga}.</p>
      <ul>${dados.posicoes.map((p) => `
        <li><label><input type="checkbox" value="${p.id}">
          <span><strong>${escaparHtml(p.titulo)}</strong>${p.pasta ? ` <span class="selo-pasta">${escaparHtml(p.pasta)}</span>` : ''}
          <small>${textoVez(p.fen)}</small></span></label></li>`).join('')}</ul>`;
    const ordem = [];
    caixa.addEventListener('change', (e) => {
      const id = Number(e.target.value);
      if (e.target.checked) {
        if (ordem.length >= vaga) { e.target.checked = false; avisar(`Cabem só mais ${vaga} exercícios nesta lista.`); return; }
        ordem.push(id);
      } else {
        ordem.splice(ordem.indexOf(id), 1);
      }
    });
    const ok = await abrirModal({ titulo: 'Exercícios de Minhas posições', conteudo: caixa,
      botoes: [{ texto: 'Pôr na lista', valor: true }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!ok || !ativo || !ordem.length) return;
    for (const id of ordem) {
      const p = dados.posicoes.find((x) => x.id === id);
      if (p) {
        lista.exercicios.push(exercicioDaPosicao(p));
        if (p.anotacao) anotacoes.set(p.id, p.anotacao);
      }
    }
    await salvarAgora();
    desenharLista();
  }

  // ---- Um exercício ------------------------------------------------------------------------------------------

  function desenharExercicio(indice) {
    limparTabuleiros();
    editando = indice;
    const e = lista.exercicios[indice];
    const cor = corDaVez(e.fen);
    const anotacao = e.posicao_id ? anotacoes.get(e.posicao_id) : '';
    corpo.innerHTML = `
      <div class="exercicio-editor">
        <div class="exercicio-tabuleiro">
          <div class="tabuleiro"></div>
          <p class="campo-dica">Jogue um lance no tabuleiro para pôr como resposta ou como erro comum.</p>
          <div class="lance-escolha" hidden></div>
        </div>
        <div class="exercicio-campos">
          <div class="lista-topo-exercicios">
            <h3>Exercício ${indice + 1} de ${lista.exercicios.length}</h3>
            <span class="salvo-estado comentario-suave" aria-live="polite">Rascunho salvo</span>
          </div>
          <p class="posicao-info">${textoVez(e.fen)}</p>
          ${anotacao ? `<p class="lembrete-anotacao"><strong>Sua anotação desta posição</strong> (só você vê): ${escaparHtml(resumoAnotacao(anotacao, 300))}</p>` : ''}
          <div class="lances-do-exercicio"></div>
          <form class="ajustes exercicio-form">
            <label class="ajuste"><span>Título</span><input type="text" name="titulo" maxlength="80" placeholder="(opcional)"></label>
            <label class="ajuste ajuste-coluna"><span>Texto antes do exercício</span><textarea name="texto" rows="3" maxlength="1000"
              placeholder="Uma explicação curta (opcional). **assim** fica em negrito."></textarea></label>
            <label class="ajuste"><span>Pergunta</span><input type="text" name="pergunta" maxlength="200" placeholder="${escaparHtml(PERGUNTA_PADRAO[cor])}"></label>
            <label class="ajuste"><span>Dica</span><input type="text" name="dica" maxlength="300" placeholder="Ex.: Procure um lance de cavalo (opcional)"></label>
            <label class="ajuste ajuste-coluna"><span>Ao acertar</span><textarea name="acerto" rows="2" maxlength="400"
              placeholder="Ex.: Isso! O cavalo ataca o rei e a dama ao mesmo tempo (opcional)."></textarea></label>
            <label class="ajuste ajuste-coluna"><span>Outros lances errados</span><textarea name="retorno_errado" rows="2" maxlength="300"
              placeholder="${escaparHtml(RETORNO_PADRAO)}"></textarea></label>
            <label class="ajuste ajuste-marca"><input type="checkbox" name="conceitual">
              <span>A pergunta pede um <em>tipo</em> de lance ("defenda a torre", "bloqueie o xeque"): as respostas só não
                podem ser lances ruins, e outros lances podem ser tão bons quanto elas.</span></label>
          </form>
          <div class="acoes">
            <button type="button" class="botao" data-acao="pronto">Pronto</button>
            <button type="button" class="botao botao-secundario" data-acao="anterior" ${indice === 0 ? 'disabled' : ''}>◀ Anterior</button>
            <button type="button" class="botao botao-secundario" data-acao="proximo" ${indice === lista.exercicios.length - 1 ? 'disabled' : ''}>Próximo ▶</button>
          </div>
        </div>
      </div>`;
    const form = corpo.querySelector('.exercicio-form');
    for (const campo of ['titulo', 'texto', 'pergunta', 'dica', 'acerto', 'retorno_errado']) form[campo].value = e[campo] || '';
    form.conceitual.checked = Boolean(e.conceitual);
    form.addEventListener('input', () => {
      const atual = lista.exercicios[indice];
      for (const campo of ['titulo', 'texto', 'pergunta', 'dica', 'acerto', 'retorno_errado']) atual[campo] = form[campo].value;
      atual.conceitual = form.conceitual.checked;
      agendarSalvar();
    });
    desenharLances();
    montarTabuleiro();
    raiz.scrollTop = 0; // "Próximo ▶" fica embaixo: o exercício seguinte começa do topo, com o tabuleiro à vista
    if (e.posicao_id && !anotacoes.has(e.posicao_id)) {
      obter(`/api/posicoes/${e.posicao_id}`).then(({ posicao }) => {
        anotacoes.set(e.posicao_id, posicao.anotacao || '');
        if (ativo && editando === indice && posicao.anotacao) desenharExercicio(indice);
      }).catch(() => anotacoes.set(e.posicao_id, ''));
    }
  }

  function desenharLances() {
    const e = lista.exercicios[editando];
    const el = corpo.querySelector('.lances-do-exercicio');
    const respostas = e.respostas.length
      ? e.respostas.map((san, i) => `<li><strong>${escaparHtml(sanParaPt(san))}</strong>
          <button type="button" class="botao-texto" data-tirar="resposta" data-indice="${i}" aria-label="Tirar a resposta ${escaparHtml(sanParaPt(san))}">✕</button></li>`).join('')
      : '<li class="comentario-alerta">Falta a resposta: jogue o lance certo no tabuleiro.</li>';
    const erros = e.erros_comuns.map((erro, i) => `<li><strong>${escaparHtml(sanParaPt(erro.lance))}</strong> — ${escaparHtml(erro.retorno)}
      <button type="button" class="botao-texto" data-tirar="erro" data-indice="${i}" aria-label="Tirar o erro comum ${escaparHtml(sanParaPt(erro.lance))}">✕</button></li>`).join('');
    el.innerHTML = `
      <p><strong>${e.respostas.length > 1 ? 'Respostas certas' : 'Resposta certa'}</strong></p><ul class="lances-lista">${respostas}</ul>
      ${erros ? `<p><strong>Erros comuns</strong> (o aluno lê o retorno)</p><ul class="lances-lista">${erros}</ul>` : ''}`;
  }

  function montarTabuleiro() {
    const e = lista.exercicios[editando];
    const jogo = new Chess(e.fen);
    const elTabuleiro = corpo.querySelector('.tabuleiro');
    if (cg) cg.destroy();
    cg = Chessground(elTabuleiro, {
      fen: e.fen, orientation: e.orientacao === 'pretas' ? 'black' : 'white', coordinates: true,
      turnColor: COR_CG[jogo.turn()], animation: { enabled: true, duration: 200 }, drawable: { enabled: false },
      movable: { free: false, color: COR_CG[jogo.turn()], dests: calcularDestinos(jogo), showDests: true,
        events: { after: (origem, destino) => aoMover(origem, destino) } },
    });
  }

  async function aoMover(origem, destino) {
    const e = lista.exercicios[editando];
    const jogo = new Chess(e.fen);
    const peca = jogo.get(origem);
    let promocao;
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      promocao = await escolherPromocao(corpo.querySelector('.tabuleiro'), peca.color);
      if (!promocao) { montarTabuleiro(); return; }
    }
    let lance;
    try {
      lance = jogo.move({ from: origem, to: destino, promotion: promocao });
    } catch {
      montarTabuleiro();
      return;
    }
    perguntarTipo(lance.san);
  }

  function perguntarTipo(san) {
    const el = corpo.querySelector('.lance-escolha');
    const pt = sanParaPt(san);
    el.hidden = false;
    el.innerHTML = `
      <p>O lance <strong>${escaparHtml(pt)}</strong> é:</p>
      <div class="acoes">
        <button type="button" class="botao" data-tipo="resposta">Uma resposta certa</button>
        <button type="button" class="botao botao-secundario" data-tipo="erro">Um erro comum</button>
        <button type="button" class="botao botao-texto" data-tipo="nada">Nenhum dos dois</button>
      </div>
      <label class="ajuste ajuste-coluna retorno-erro" hidden><span>O que o aluno lê quando jogar ${escaparHtml(pt)}</span>
        <textarea rows="2" maxlength="300" placeholder="Ex.: Esse cavalo ataca a dama, mas o rei escapa e protege. Procure um xeque."></textarea>
        <button type="button" class="botao botao-pequeno" data-tipo="erro-ok">Pôr como erro comum</button></label>`;
    el.onclick = (ev) => {
      const tipo = ev.target.closest('[data-tipo]')?.dataset.tipo;
      if (!tipo) return;
      if (tipo === 'erro') {
        el.querySelector('.retorno-erro').hidden = false;
        el.querySelector('textarea').focus();
        return;
      }
      if (tipo === 'nada') { fecharEscolha(); return; }
      const retornoErro = el.querySelector('textarea').value;
      const r = adicionarLance(lista.exercicios[editando], san, tipo === 'resposta' ? 'resposta' : 'erro', retornoErro);
      if (r.erro) { avisar(r.erro); return; }
      lista.exercicios[editando] = r.exercicio;
      agendarSalvar();
      fecharEscolha();
      desenharLances();
    };
  }

  function fecharEscolha() {
    const el = corpo.querySelector('.lance-escolha');
    if (el) { el.hidden = true; el.innerHTML = ''; }
    montarTabuleiro();
  }

  // ---- Eventos --------------------------------------------------------------------------------------------

  corpo.addEventListener('click', async (ev) => {
    const tirar = ev.target.closest('[data-tirar]');
    if (tirar && editando !== null) {
      lista.exercicios[editando] = removerLance(lista.exercicios[editando], tirar.dataset.tirar, Number(tirar.dataset.indice));
      agendarSalvar();
      desenharLances();
      return;
    }
    const acao = ev.target.closest('button[data-acao]')?.dataset.acao;
    if (!acao) return;
    const cartao = ev.target.closest('.exercicio-cartao');
    const indice = cartao ? Number(cartao.dataset.indice) : null;
    if (acao === 'editar') desenharExercicio(indice);
    if (acao === 'subir' || acao === 'descer') {
      lista.exercicios = moverExercicio(lista.exercicios, indice, acao === 'subir' ? -1 : 1);
      agendarSalvar();
      desenharLista();
    }
    if (acao === 'tirar') {
      lista.exercicios.splice(indice, 1);
      agendarSalvar();
      desenharLista();
    }
    if (acao === 'adicionar') adicionarDePosicoes();
    if (acao === 'pronto') { salvarAgora(); desenharLista(); }
    if (acao === 'anterior' || acao === 'proximo') desenharExercicio(editando + (acao === 'proximo' ? 1 : -1));
    if (acao === 'arquivo' || acao === 'experimentar') conferirE(acao);
    if (acao === 'pasta') enviar('/api/listas/abrir-pasta').catch((erro) => avisar(erro.message));
    if (acao === 'apagar') {
      const ok = await abrirModal({ titulo: 'Apagar esta lista?', texto: `"${lista.titulo}" sai daqui. Os arquivos já salvos e as lições que os alunos importaram continuam.`,
        botoes: [{ texto: 'Apagar', valor: true, classe: 'botao-perigo' }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
      if (!ok || !ativo) return;
      clearTimeout(temporizador);
      try {
        await salvando;
        await enviar(`/api/listas/${listaId}/apagar`);
        location.hash = '#/listas';
      } catch (erro) {
        avisar(erro.message);
      }
    }
  });

  obter(`/api/listas/${listaId}`).then((dados) => {
    if (!ativo) return;
    lista = dados.lista;
    desenharLista();
  }).catch((erro) => {
    if (ativo) corpo.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
  });

  return () => {
    ativo = false;
    if (temporizador) salvarAgora();
    limparTabuleiros();
  };
}

export function montar(raiz, parametros) {
  const id = Number(parametros.get('id'));
  return id ? montarEditor(raiz, id) : montarListas(raiz);
}
