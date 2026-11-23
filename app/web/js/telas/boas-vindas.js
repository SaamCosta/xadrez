// Boas-vindas (subfase 7.3): na primeira abertura, duas perguntas escolhem o ponto de partida (trilha, puzzles ou
// uma partida no nível indicado) e uma terceira o tamanho das letras; a última tela avisa o que é opcional
// (a IA e a importação). As respostas vão para o config.json pelo servidor. "Pular" também fica gravado.
// Com ?rever=1 (Configurações), "Pular" vira "Cancelar" e não muda nada.
import { enviar, obter } from '../api.js';
import { avisosFinais, comNegrito, outrosPontos, PERGUNTAS, textoPontoDePartida } from '../boas-vindas-comum.js';
import { aplicarFonte, opcoesFonte } from '../config-comum.js';
import { escaparHtml } from '../revisao-comum.js';

const TOTAL = PERGUNTAS.length + 1; // as duas perguntas e o tamanho das letras

export function montar(raiz, parametros) {
  const rever = parametros.get('rever') === '1';
  const respostas = { regras: null, experiencia: null, fonte: null };
  let tamanhos = null;
  let fonteOriginal = null;
  let etapa = 0;
  let ativo = true;

  raiz.innerHTML = `
    <section class="boas-vindas" aria-live="polite">
      <p class="painel-dica">Carregando…</p>
    </section>`;
  const caixa = raiz.querySelector('.boas-vindas');

  function htmlTopo() {
    const passo = `<p class="boas-vindas-passo">Pergunta ${etapa + 1} de ${TOTAL}</p>`;
    if (etapa > 0) return passo;
    return `
      <h2>${rever ? 'As perguntas do começo' : 'Bem-vindo ao Xadrez!'}</h2>
      <p class="boas-vindas-intro">${rever
        ? 'Responda de novo para o app sugerir outro ponto de partida. Nada do seu progresso muda.'
        : 'Três perguntas rápidas para o app sugerir por onde começar. Dá para mudar tudo depois, em Configurações.'}</p>
      ${passo}`;
  }

  function htmlRodape(podeSeguir) {
    return `
      <div class="boas-vindas-acoes">
        ${etapa > 0 ? '<button type="button" class="botao botao-secundario" data-acao="voltar">Voltar</button>' : ''}
        <button type="button" class="botao" data-acao="seguir" ${podeSeguir ? '' : 'disabled'}>
          ${etapa === TOTAL - 1 ? 'Concluir' : 'Continuar'}</button>
        <button type="button" class="botao botao-texto" data-acao="pular">${rever ? 'Cancelar' : 'Pular as perguntas'}</button>
      </div>`;
  }

  function desenharPergunta() {
    const pergunta = PERGUNTAS[etapa];
    const escolhida = respostas[pergunta.id];
    caixa.innerHTML = `
      ${htmlTopo()}
      <fieldset class="boas-vindas-pergunta">
        <legend>${escaparHtml(pergunta.titulo)}</legend>
        <div class="opcoes-linha">
          ${pergunta.opcoes.map((o) => `
            <label class="opcao">
              <input type="radio" name="${pergunta.id}" value="${o.valor}" ${o.valor === escolhida ? 'checked' : ''}>
              <span class="opcao-corpo"><strong>${escaparHtml(o.texto)}</strong><small>${escaparHtml(o.detalhe)}</small></span>
            </label>`).join('')}
        </div>
      </fieldset>
      ${htmlRodape(Boolean(escolhida))}`;
    caixa.querySelectorAll('input[type=radio]').forEach((input) => {
      input.addEventListener('change', () => {
        respostas[pergunta.id] = input.value;
        caixa.querySelector('[data-acao=seguir]').disabled = false;
      });
      // Dois cliques numa opção (ou Enter) já seguem para a próxima pergunta
      input.closest('.opcao').addEventListener('dblclick', () => seguir());
    });
    (caixa.querySelector('input:checked') || caixa.querySelector('input'))?.focus();
  }

  function desenharFonte() {
    const atual = respostas.fonte;
    caixa.innerHTML = `
      ${htmlTopo()}
      <fieldset class="boas-vindas-pergunta">
        <legend>Que tamanho de letra fica melhor para você?</legend>
        <p class="campo-dica">Muda na hora, em todas as telas. Escolha o que dá para ler sem esforço.</p>
        <div class="config-fontes" role="radiogroup">
          ${opcoesFonte(tamanhos).map((o) => `
            <label class="config-fonte ${o.id === atual ? 'config-fonte-atual' : ''}">
              <input type="radio" name="fonte" value="${o.id}" ${o.id === atual ? 'checked' : ''}>
              <span style="font-size: ${o.px}px">${escaparHtml(o.nome)}</span>
            </label>`).join('')}
        </div>
      </fieldset>
      ${htmlRodape(true)}`;
    caixa.querySelectorAll('input[name=fonte]').forEach((input) => {
      input.addEventListener('change', () => {
        respostas.fonte = input.value;
        aplicarFonte(document, input.value, tamanhos);
        caixa.querySelectorAll('.config-fonte').forEach((el) =>
          el.classList.toggle('config-fonte-atual', el.contains(input)));
      });
    });
    (caixa.querySelector('input:checked') || caixa.querySelector('input'))?.focus();
  }

  function desenharFim(escolha) {
    const ponto = textoPontoDePartida(escolha.ponto_de_partida, escolha.nivel);
    caixa.innerHTML = `
      <h2>Tudo pronto!</h2>
      <article class="boas-vindas-sugestao">
        <h3>${escaparHtml(ponto.titulo)}</h3>
        <p>${escaparHtml(ponto.texto)}</p>
        <a class="botao botao-grande" href="${ponto.link}">${escaparHtml(ponto.botao)}</a>
      </article>
      <p class="boas-vindas-outros">Ou, se preferir: ${outrosPontos(escolha.ponto_de_partida, escolha.nivel)
        .map((o) => `<a href="${o.link}">${escaparHtml(o.curto)}</a>`).join(' · ')}.</p>
      <ul class="boas-vindas-avisos">${avisosFinais(respostas.regras).map((a) => `<li>${comNegrito(a)}</li>`).join('')}</ul>
      <p class="campo-dica">Na tela inicial, o quadro "O que fazer hoje" sugere as próximas atividades. Para rever
        estas perguntas: Configurações → Boas-vindas.</p>
      <div class="boas-vindas-acoes">
        <a class="botao botao-secundario" href="#/">Ir para a tela inicial</a>
      </div>`;
    caixa.querySelector('.boas-vindas-sugestao .botao')?.focus();
  }

  function desenhar() {
    if (etapa < PERGUNTAS.length) desenharPergunta();
    else desenharFonte();
  }

  async function concluir() {
    const botao = caixa.querySelector('[data-acao=seguir]');
    if (botao) botao.disabled = true;
    try {
      const escolha = await enviar('/api/boas-vindas', respostas);
      if (ativo) desenharFim(escolha);
    } catch (erro) {
      if (botao) botao.disabled = false;
      caixa.querySelector('.boas-vindas-erro')?.remove();
      caixa.insertAdjacentHTML('beforeend', `<p class="erro boas-vindas-erro">${escaparHtml(erro.message)}</p>`);
    }
  }

  function seguir() {
    if (etapa < PERGUNTAS.length && !respostas[PERGUNTAS[etapa].id]) return;
    if (etapa === TOTAL - 1) {
      concluir();
      return;
    }
    etapa += 1;
    desenhar();
  }

  async function pular() {
    if (rever) {
      if (respostas.fonte && respostas.fonte !== fonteOriginal) aplicarFonte(document, fonteOriginal, tamanhos);
      location.hash = '#/configuracoes';
      return;
    }
    // A letra escolhida até aqui fica (já está na tela)
    if (respostas.fonte && respostas.fonte !== fonteOriginal) {
      await enviar('/api/config/interface', { fonte: respostas.fonte }).catch(() => {});
    }
    await enviar('/api/boas-vindas/pular').catch(() => {});
    location.hash = '#/';
  }

  caixa.addEventListener('click', (evento) => {
    const acao = evento.target.closest('[data-acao]')?.dataset.acao;
    if (acao === 'seguir') seguir();
    if (acao === 'voltar' && etapa > 0) {
      etapa -= 1;
      desenhar();
    }
    if (acao === 'pular') pular();
  });
  caixa.addEventListener('keydown', (evento) => {
    if (evento.key === 'Enter' && evento.target.matches('input[type=radio]')) {
      evento.preventDefault();
      seguir();
    }
  });

  (async () => {
    try {
      const dados = await obter('/api/boas-vindas');
      const config = await obter('/api/config/interface');
      if (!ativo) return;
      tamanhos = dados.tamanhos;
      fonteOriginal = config.fonte;
      respostas.fonte = config.fonte;
      if (rever && dados.respostas?.regras) {
        respostas.regras = dados.respostas.regras;
        respostas.experiencia = dados.respostas.experiencia;
      }
      desenhar();
    } catch (erro) {
      caixa.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>
        <p><a class="botao" href="#/">Ir para a tela inicial</a></p>`;
    }
  })();

  return () => { ativo = false; };
}
