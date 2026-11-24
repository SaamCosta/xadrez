// Tela "Aberturas" (4.3), uma aba da tela Aprender: o repertório (duas aberturas de brancas e duas de
// pretas), o progresso de cada uma e a revisão do dia (repetição espaçada por posição).
// O treino é feito na tela #/abertura?id=…&modo=aprender|praticar (ou #/abertura?modo=revisao).
import { obter } from '../api.js';
import { REGRA_ESTRELAS_ABERTURA, textoAndamento, textoRevisao } from '../aberturas-comum.js';
import { textoEstrelas } from '../licoes-comum.js';
import { escaparHtml } from '../revisao-comum.js';

export const ABAS_APRENDER = `
  <nav class="abas" aria-label="Partes do Aprender">
    <a class="aba" data-aba="licoes" href="#/aprender">Lições</a>
    <a class="aba" data-aba="aberturas" href="#/aberturas">Aberturas</a>
    <a class="aba" data-aba="finais" href="#/finais">Finais</a>
    <a class="aba" data-aba="professores" href="#/licoes-professor">Dos professores</a>
  </nav>`;

function htmlAbertura(a) {
  const pendentes = a.pendentes ? `<span class="selo selo-alerta">${a.pendentes} para revisar</span>` : '';
  const id = encodeURIComponent(a.id);
  return `
    <li class="abertura-item">
      <div class="abertura-corpo">
        <span class="abertura-titulo">${escaparHtml(a.titulo)} ${pendentes}</span>
        <span class="abertura-lances">${escaparHtml(a.lances)}</span>
        <span class="abertura-resumo">${escaparHtml(a.resumo)}</span>
        <span class="abertura-andamento"><span class="licao-estrelas" title="${REGRA_ESTRELAS_ABERTURA}">${textoEstrelas(a.estrelas)}</span> ${textoAndamento(a)}</span>
      </div>
      <div class="abertura-botoes">
        <a class="botao botao-secundario" href="#/abertura?id=${id}&modo=aprender">Aprender</a>
        <a class="botao" href="#/abertura?id=${id}&modo=praticar">Praticar</a>
      </div>
    </li>`;
}

function htmlGrupo(titulo, texto, itens) {
  return `
    <section class="modulo">
      <header class="modulo-topo"><h3>${titulo}</h3></header>
      <p class="modulo-descricao">${texto}</p>
      <ul class="aberturas-lista">${itens.map(htmlAbertura).join('')}</ul>
    </section>`;
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="aprender">
      <h2>Aprender</h2>
      ${ABAS_APRENDER}
      <div class="aprender-corpo"><p class="painel-dica">Carregando o repertório…</p></div>
    </section>`;
  raiz.querySelector('[data-aba="aberturas"]').classList.add('aba-ativa');
  const corpo = raiz.querySelector('.aprender-corpo');
  let ativo = true;

  obter('/api/aberturas').then(({ aberturas, revisao }) => {
    if (!ativo) return;
    const brancas = aberturas.filter((a) => a.cor === 'brancas');
    const pretas = aberturas.filter((a) => a.cor === 'pretas');
    const botaoRevisao = revisao.pendentes
      ? '<a class="botao botao-grande" href="#/abertura?modo=revisao">Revisar agora</a>' : '';
    corpo.innerHTML = `
      <div class="aprender-topo">
        <p class="aprender-intro">Um repertório pequeno para você não ficar perdido nos primeiros lances: duas aberturas para jogar de brancas e uma resposta para cada primeiro lance das brancas. Em <strong>Aprender</strong> você vê cada linha com a ideia de cada lance; em <strong>Praticar</strong> você joga e o app responde com as variações. Os princípios por trás de tudo estão no módulo 4 das lições.</p>
        <p class="aberturas-revisao"><strong>Revisão:</strong> ${textoRevisao(revisao)}</p>
        ${botaoRevisao}
      </div>
      ${htmlGrupo('Jogando de brancas', 'Você começa: escolha uma das duas e use sempre a mesma.', brancas)}
      ${htmlGrupo('Jogando de pretas', 'Uma resposta para 1.e4 e outra para 1.d4.', pretas)}
      <p class="aprender-rodape">Estrelas: ${REGRA_ESTRELAS_ABERTURA} Depois de praticar, jogue uma partida a partir da posição final ("Jogar a partir daqui").</p>`;
  }).catch((erro) => {
    if (ativo) corpo.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
  });

  return () => { ativo = false; };
}
