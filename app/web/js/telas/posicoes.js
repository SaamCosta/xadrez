// Minhas posições (8.1): as posições salvas pelo professor, por pasta, para reabrir na aula.
// Cada uma: o tabuleiro pequeno (com as setas e círculos), título, pasta, quem joga e a anotação;
// "Abrir" leva ao Tabuleiro de análise, "Jogar daqui" começa uma partida contra o computador.
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { avisar, enviar, obter } from '../api.js';
import { jogarDaqui } from '../componentes/jogar-daqui.js';
import { abrirModal } from '../componentes/modal.js';
import { partesDoFen, resumoAnotacao, textoVez } from '../analise-comum.js';
import { escaparHtml } from '../revisao-comum.js';

function cartao(p) {
  return `
    <article class="posicao-cartao" data-id="${p.id}">
      <a class="posicao-tabuleiro" href="#/analise?posicao=${p.id}" aria-label="Abrir ${escaparHtml(p.titulo)} no tabuleiro de análise">
        <div class="mini-tabuleiro"></div></a>
      <div class="posicao-texto">
        <h3>${escaparHtml(p.titulo)}</h3>
        <p class="posicao-info">${p.pasta ? `<span class="selo-pasta">${escaparHtml(p.pasta)}</span> ` : ''}${textoVez(p.fen)}</p>
        ${p.anotacao ? `<p class="posicao-anotacao" title="${escaparHtml(p.anotacao)}">${escaparHtml(resumoAnotacao(p.anotacao))}</p>` : ''}
        <div class="posicao-acoes">
          <a class="botao botao-pequeno" href="#/analise?posicao=${p.id}">Abrir</a>
          <button type="button" class="botao botao-secundario botao-pequeno" data-acao="jogar">Jogar daqui</button>
          <button type="button" class="botao botao-texto botao-pequeno" data-acao="editar">Editar</button>
          <button type="button" class="botao botao-texto botao-pequeno botao-perigo" data-acao="apagar">Apagar</button>
        </div>
      </div>
    </article>`;
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="minhas-posicoes">
      <div class="minhas-topo">
        <h2>Minhas posições</h2>
        <div class="acoes">
          <a class="botao" href="#/analise?montar=1">Montar uma posição</a>
          <a class="botao botao-secundario" href="#/analise">Tabuleiro de análise</a>
          <a class="botao botao-secundario botao-ficha" href="#/fichas?origem=posicoes">Fazer uma ficha</a>
          <a class="botao botao-secundario" href="#/listas">Listas de exercícios</a>
        </div>
      </div>
      <p class="campo-dica">Salve posições no Tabuleiro de análise (botão "Salvar posição") para mostrar na aula. As setas
        e os círculos vão junto.</p>
      <div class="pastas" role="group" aria-label="Pastas"></div>
      <div class="lista-posicoes"><p class="carregando">Carregando…</p></div>
    </section>`;
  const elPastas = raiz.querySelector('.pastas');
  const elLista = raiz.querySelector('.lista-posicoes');
  let pasta = null; // null = todas as pastas
  let ativo = true;
  let tabuleiros = [];
  let posicoes = [];

  function limparTabuleiros() {
    for (const cg of tabuleiros) cg.destroy();
    tabuleiros = [];
  }

  function desenharPastas(dados) {
    // "Fazer uma ficha" (8.2) já leva a pasta escolhida
    raiz.querySelector('.botao-ficha').href = pasta === null ? '#/fichas?origem=posicoes'
      : `#/fichas?origem=posicoes&pasta=${encodeURIComponent(pasta)}`;
    if (!dados.total) {
      elPastas.hidden = true;
      return;
    }
    elPastas.hidden = false;
    const botao = (atributo, escolhida, rotulo) => `<button type="button" class="pasta${escolhida ? ' pasta-escolhida' : ''}"
      ${atributo} aria-pressed="${escolhida}">${escaparHtml(rotulo)}</button>`;
    elPastas.innerHTML = [botao('data-todas="1"', pasta === null, `Todas (${dados.total})`),
      ...dados.pastas.map((p) => botao(`data-pasta="${escaparHtml(p.nome)}"`, p.nome === pasta,
        `${p.nome || 'Sem pasta'} (${p.quantas})`))].join('');
  }

  async function carregar() {
    let dados;
    try {
      dados = await obter(pasta === null ? '/api/posicoes' : `/api/posicoes?pasta=${encodeURIComponent(pasta)}`);
    } catch (erro) {
      if (ativo) elLista.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
      return;
    }
    if (!ativo) return;
    if (pasta !== null && !dados.posicoes.length && dados.total) {
      pasta = null; // a pasta ficou vazia (a última posição dela foi apagada ou mudou de pasta)
      carregar();
      return;
    }
    posicoes = dados.posicoes;
    desenharPastas(dados);
    limparTabuleiros();
    if (!posicoes.length) {
      elLista.innerHTML = `<p class="vazio">Você ainda não salvou nenhuma posição. No <a href="#/analise">Tabuleiro de
        análise</a>, monte uma posição ou abra uma partida e use "Salvar posição".</p>`;
      return;
    }
    elLista.innerHTML = `<div class="posicoes-grade">${posicoes.map(cartao).join('')}</div>`;
    for (const p of posicoes) {
      const el = elLista.querySelector(`.posicao-cartao[data-id="${p.id}"] .mini-tabuleiro`);
      const cg = Chessground(el, {
        fen: partesDoFen(p.fen).tabuleiro, orientation: p.orientacao === 'pretas' ? 'black' : 'white',
        viewOnly: true, coordinates: false, animation: { enabled: false },
        drawable: { enabled: false, visible: true, shapes: p.desenhos },
      });
      tabuleiros.push(cg);
    }
  }

  async function editar(p) {
    const form = document.createElement('form');
    form.className = 'ajustes form-posicao';
    form.innerHTML = `
      <label class="ajuste"><span>Título</span><input type="text" name="titulo" maxlength="80" required></label>
      <label class="ajuste"><span>Pasta ou tema</span><input type="text" name="pasta" maxlength="40" placeholder="(sem pasta)"></label>
      <label class="ajuste ajuste-coluna"><span>Anotação</span><textarea name="anotacao" rows="5" maxlength="2000"></textarea></label>`;
    form.titulo.value = p.titulo;
    form.pasta.value = p.pasta;
    form.anotacao.value = p.anotacao;
    const ok = await abrirModal({ titulo: 'Editar a posição', conteudo: form,
      texto: 'Para mudar as peças ou as setas, abra a posição no tabuleiro e use "Salvar posição".',
      botoes: [{ texto: 'Salvar', valor: true }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!ok || !ativo) return;
    try {
      await enviar(`/api/posicoes/${p.id}`, { titulo: form.titulo.value, pasta: form.pasta.value, anotacao: form.anotacao.value });
      carregar();
    } catch (erro) {
      avisar(erro.message);
    }
  }

  async function apagar(p) {
    const ok = await abrirModal({ titulo: 'Apagar esta posição?', texto: `"${p.titulo}" sai de Minhas posições. Isso não dá para desfazer.`,
      botoes: [{ texto: 'Apagar', valor: true, classe: 'botao-perigo' }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!ok || !ativo) return;
    try {
      await enviar(`/api/posicoes/${p.id}/apagar`);
      carregar();
    } catch (erro) {
      avisar(erro.message);
    }
  }

  elPastas.addEventListener('click', (e) => {
    const botao = e.target.closest('.pasta');
    if (!botao) return;
    pasta = botao.dataset.todas ? null : botao.dataset.pasta;
    carregar();
  });
  elLista.addEventListener('click', (e) => {
    const acao = e.target.closest('button[data-acao]')?.dataset.acao;
    if (!acao) return;
    const id = Number(e.target.closest('.posicao-cartao').dataset.id);
    const p = posicoes.find((x) => x.id === id);
    if (!p) return;
    if (acao === 'jogar') jogarDaqui({ fen: p.fen, texto: `Uma partida nova contra o computador começa na posição "${p.titulo}".` });
    if (acao === 'editar') editar(p);
    if (acao === 'apagar') apagar(p);
  });

  carregar();
  return () => {
    ativo = false;
    limparTabuleiros();
  };
}
