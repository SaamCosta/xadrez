// Tela "Aprender" (4.1): a trilha de lições, módulo por módulo. A primeira lição está sempre liberada;
// cada uma das seguintes abre quando a anterior é concluída. Cada lição mostra as estrelas (até 3).
// A lição é feita na tela #/licao?id=…
// 4.3: a tela tem duas abas, Lições e Aberturas (o treino de aberturas fica em telas/aberturas.js).
import { obter } from '../api.js';
import { ABAS_APRENDER } from './aberturas.js';
import { REGRA_ESTRELAS, acaoDaLicao, textoEstrelas } from '../licoes-comum.js';
import { escaparHtml } from '../revisao-comum.js';

function htmlLicao(licao) {
  const acao = acaoDaLicao(licao);
  const estrelas = licao.situacao === 'concluida'
    ? `<span class="licao-estrelas" title="${licao.estrelas} de 3 estrelas">${textoEstrelas(licao.estrelas)}</span>` : '';
  const icone = { bloqueada: '🔒', concluida: '✓' }[licao.situacao] || licao.numero;
  const conteudo = `
    <span class="licao-numero" aria-hidden="true">${icone}</span>
    <span class="licao-corpo">
      <span class="licao-titulo">${escaparHtml(licao.titulo)}</span>
      <span class="licao-resumo">${escaparHtml(licao.resumo)}</span>
    </span>
    <span class="licao-lado">${estrelas}<span class="licao-acao">${acao.texto}</span></span>`;
  const classe = `licao-item licao-${licao.situacao}`;
  if (!acao.pode) {
    return `<li><div class="${classe}" aria-disabled="true" title="Conclua a lição anterior para liberar esta.">${conteudo}</div></li>`;
  }
  return `<li><a class="${classe}" href="#/licao?id=${encodeURIComponent(licao.id)}">${conteudo}</a></li>`;
}

function htmlModulo(modulo) {
  const total = modulo.licoes.length;
  return `
    <section class="modulo">
      <header class="modulo-topo">
        <h3><small>Módulo ${modulo.numero}</small> ${escaparHtml(modulo.titulo)}</h3>
        <span class="modulo-contagem">${modulo.concluidas} de ${total}</span>
      </header>
      <p class="modulo-descricao">${escaparHtml(modulo.descricao)}</p>
      <ol class="licoes-lista">${modulo.licoes.map(htmlLicao).join('')}</ol>
    </section>`;
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="aprender">
      <h2>Aprender</h2>
      ${ABAS_APRENDER}
      <div class="aprender-corpo"><p class="painel-dica">Carregando as lições…</p></div>
    </section>`;
  raiz.querySelector('[data-aba="licoes"]').classList.add('aba-ativa');
  const corpo = raiz.querySelector('.aprender-corpo');
  let ativo = true;

  obter('/api/licoes').then((trilha) => {
    if (!ativo) return;
    const { total } = trilha;
    const proxima = trilha.modulos.flatMap((m) => m.licoes).find((l) => l.id === trilha.proxima);
    const destaque = proxima
      ? `<a class="botao botao-grande" href="#/licao?id=${encodeURIComponent(proxima.id)}">${proxima.situacao === 'iniciada' ? 'Continuar' : 'Começar'}: ${escaparHtml(proxima.titulo)}</a>`
      : '<p class="aprender-pronto">Você concluiu todas as lições disponíveis. Refaça qualquer uma para treinar ou ganhar mais estrelas.</p>';
    corpo.innerHTML = `
      <div class="aprender-topo">
        <p class="aprender-intro">Lições curtas, uma depois da outra: um pouco de explicação, exemplos no tabuleiro e exercícios para praticar. Conclua uma lição para liberar a próxima.</p>
        <div class="aprender-resumo">
          <span><strong>${total.concluidas}</strong> de ${total.licoes} lições</span>
          <span title="${REGRA_ESTRELAS}"><strong class="licao-estrelas">★</strong> ${total.estrelas} de ${total.estrelas_max}</span>
        </div>
        ${destaque}
      </div>
      ${trilha.modulos.map(htmlModulo).join('')}
      <p class="aprender-rodape">Depois das lições, continue praticando em Puzzles (por tema), no treino de Aberturas e jogando contra o computador. Estrelas: ${REGRA_ESTRELAS}</p>`;
  }).catch((erro) => {
    if (ativo) corpo.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
  });

  return () => { ativo = false; };
}
