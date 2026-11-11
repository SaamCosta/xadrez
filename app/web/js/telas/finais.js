// Tela "Finais" (4.4), a terceira aba da tela Aprender: os finais agrupados (mates básicos, rei e peão,
// torre e peão), com o objetivo e o progresso de cada um ("dominado" depois de 3 sucessos seguidos).
// O treino é feito na tela #/final?id=…
import { obter } from '../api.js';
import { REGRA_ESTRELAS_FINAL, textoObjetivoFinal, textoProgressoFinal } from '../finais-comum.js';
import { textoEstrelas } from '../licoes-comum.js';
import { escaparHtml } from '../revisao-comum.js';
import { ABAS_APRENDER } from './aberturas.js';

function htmlFinal(f) {
  const dominado = f.progresso.status === 'dominado';
  const selo = dominado ? '<span class="selo selo-ok">dominado</span>' : '';
  return `
    <li class="abertura-item final-item${dominado ? ' final-dominado' : ''}">
      <div class="abertura-corpo">
        <span class="abertura-titulo">${escaparHtml(f.titulo)} ${selo}</span>
        <span class="abertura-resumo">${escaparHtml(f.resumo)}</span>
        <span class="final-objetivo">${textoObjetivoFinal(f.objetivo)} · ${f.posicoes} posições sorteadas</span>
        <span class="abertura-andamento"><span class="licao-estrelas" title="${REGRA_ESTRELAS_FINAL}">${textoEstrelas(f.progresso.estrelas)}</span> ${textoProgressoFinal(f.progresso)}</span>
      </div>
      <div class="abertura-botoes">
        <a class="botao" href="#/final?id=${encodeURIComponent(f.id)}">Treinar</a>
      </div>
    </li>`;
}

function htmlGrupo(grupo) {
  return `
    <section class="modulo">
      <header class="modulo-topo"><h3>${escaparHtml(grupo.titulo)}</h3></header>
      <p class="modulo-descricao">${escaparHtml(grupo.descricao)}</p>
      <ul class="aberturas-lista">${grupo.finais.map(htmlFinal).join('')}</ul>
    </section>`;
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="aprender">
      <h2>Aprender</h2>
      ${ABAS_APRENDER}
      <div class="aprender-corpo"><p class="painel-dica">Carregando os finais…</p></div>
    </section>`;
  raiz.querySelector('[data-aba="finais"]').classList.add('aba-ativa');
  const corpo = raiz.querySelector('.aprender-corpo');
  let ativo = true;

  obter('/api/finais').then(({ grupos, total }) => {
    if (!ativo) return;
    corpo.innerHTML = `
      <div class="aprender-topo">
        <p class="aprender-intro">No fim da partida, sobram poucas peças e quem conhece a técnica ganha (ou salva o empate). Aqui você joga posições de final contra o computador com força máxima: ele defende do melhor jeito possível, e você tem um limite de lances para cumprir o objetivo. Cada final tem algumas posições, sorteadas a cada tentativa. As lições do módulo 5 (oposição, regra do quadrado, rei ativo) ajudam bastante.</p>
        <div class="aprender-resumo">
          <span><strong>${total.dominados}</strong> de ${total.finais} finais dominados</span>
          <span title="${REGRA_ESTRELAS_FINAL}"><strong class="licao-estrelas">★</strong> ${total.estrelas} de ${total.estrelas_max}</span>
        </div>
      </div>
      ${grupos.map(htmlGrupo).join('')}
      <p class="aprender-rodape">Um final fica <strong>dominado</strong> quando você cumpre o objetivo 3 vezes seguidas sem a seta do computador (a dica com a técnica pode). Estrelas: ${REGRA_ESTRELAS_FINAL}</p>`;
  }).catch((erro) => {
    if (ativo) corpo.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
  });

  return () => { ativo = false; };
}
