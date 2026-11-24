// Lições dos professores (8.4): a quarta aba do Aprender. O aluno importa o arquivo .xadrez-licao que o professor
// mandou (lido aqui pelo FileReader, só na memória da página, e conferido pelo servidor) e faz cada lista como uma
// lição da trilha (#/licao?id=prof:<id>), com estrelas, dicas e "continuar de onde parou". Várias ao mesmo tempo.
// Os textos vêm de arquivos de outras pessoas: tudo vai para a tela escapado.
import { avisar, enviar, obter } from '../api.js';
import { abrirModal } from '../componentes/modal.js';
import { ABAS_APRENDER } from './aberturas.js';
import { REGRA_ESTRELAS, acaoDaLicao, textoEstrelas } from '../licoes-comum.js';
import { EXTENSAO, infoDaLicao, textoImportacao } from '../listas-comum.js';
import { escaparHtml } from '../revisao-comum.js';

function htmlLicao(l) {
  const acao = acaoDaLicao(l);
  const estrelas = l.situacao === 'concluida'
    ? `<span class="licao-estrelas" title="${l.estrelas} de 3 estrelas">${textoEstrelas(l.estrelas)}</span>` : '';
  return `
    <li class="licao-prof" data-id="${escaparHtml(l.id)}">
      <a class="licao-item licao-${l.situacao}" href="#/licao?id=${encodeURIComponent(l.id)}">
        <span class="licao-numero" aria-hidden="true">${l.situacao === 'concluida' ? '✓' : '♟'}</span>
        <span class="licao-corpo">
          <span class="licao-titulo">${escaparHtml(l.titulo)}</span>
          <span class="licao-resumo">${escaparHtml(l.resumo || '')}</span>
          <span class="licao-info">${escaparHtml(infoDaLicao(l))}</span>
        </span>
        <span class="licao-lado">${estrelas}<span class="licao-acao">${acao.texto}</span></span>
      </a>
      <button type="button" class="botao botao-texto botao-pequeno botao-perigo" data-acao="remover"
        aria-label="Remover a lição ${escaparHtml(l.titulo)}">Remover</button>
    </li>`;
}

function lerArquivo(arquivo) {
  return new Promise((resolver, rejeitar) => {
    const leitor = new FileReader();
    leitor.onload = () => resolver(String(leitor.result || ''));
    leitor.onerror = () => rejeitar(new Error('Não foi possível ler o arquivo.'));
    leitor.readAsText(arquivo, 'utf-8');
  });
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="aprender">
      <h2>Aprender</h2>
      ${ABAS_APRENDER}
      <div class="aprender-corpo licoes-professor">
        <div class="aprender-topo">
          <p class="aprender-intro">Listas de exercícios feitas por um professor. Ele manda um arquivo
            <strong>${EXTENSAO}</strong> (por e-mail, WhatsApp ou pendrive); salve no computador e importe aqui. Cada lista
            vira uma lição, com estrelas e dicas, como as da trilha.</p>
          <div class="acoes">
            <label class="botao botao-arquivo">Importar um arquivo de lição
              <input type="file" accept="${EXTENSAO},.json" hidden></label>
          </div>
          <p class="importar-resultado" aria-live="polite"></p>
        </div>
        <div class="lista-licoes-prof"><p class="painel-dica">Carregando…</p></div>
        <p class="aprender-rodape">Você é professor? <a href="#/listas">Monte uma lista de exercícios</a> a partir das
          suas posições salvas e mande o arquivo para os alunos. Estrelas: ${REGRA_ESTRELAS}</p>
      </div>
    </section>`;
  raiz.querySelector('[data-aba="professores"]').classList.add('aba-ativa');
  const elLista = raiz.querySelector('.lista-licoes-prof');
  const elResultado = raiz.querySelector('.importar-resultado');
  const entrada = raiz.querySelector('input[type="file"]');
  let licoes = [];
  let ativo = true;

  async function carregar() {
    let dados;
    try {
      dados = await obter('/api/licoes-professor');
    } catch (erro) {
      if (ativo) elLista.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
      return;
    }
    if (!ativo) return;
    licoes = dados.licoes;
    if (!licoes.length) {
      elLista.innerHTML = '<p class="vazio">Nenhuma lição de professor ainda. Quando receber um arquivo, use "Importar um arquivo de lição".</p>';
      return;
    }
    const { total } = dados;
    elLista.innerHTML = `
      <div class="aprender-resumo">
        <span><strong>${total.concluidas}</strong> de ${total.licoes} ${total.licoes === 1 ? 'lição' : 'lições'}</span>
        <span title="${REGRA_ESTRELAS}"><strong class="licao-estrelas">★</strong> ${total.estrelas} de ${total.estrelas_max}</span>
      </div>
      <ol class="licoes-lista">${licoes.map(htmlLicao).join('')}</ol>`;
  }

  entrada.addEventListener('change', async () => {
    const arquivo = entrada.files?.[0];
    entrada.value = '';
    if (!arquivo) return;
    elResultado.className = 'importar-resultado';
    elResultado.textContent = 'Conferindo o arquivo…';
    try {
      if (arquivo.size > 300 * 1024) throw new Error('Este arquivo é grande demais para ser uma lição.');
      const texto = await lerArquivo(arquivo);
      const r = await enviar('/api/licoes-professor/importar', { texto });
      if (!ativo) return;
      elResultado.classList.add('comentario-ok');
      elResultado.textContent = textoImportacao(r.licao);
      carregar();
    } catch (erro) {
      if (!ativo) return;
      elResultado.classList.add('comentario-alerta');
      elResultado.textContent = erro.message;
    }
  });

  elLista.addEventListener('click', async (e) => {
    if (!e.target.closest('[data-acao="remover"]')) return;
    const id = e.target.closest('.licao-prof').dataset.id;
    const licao = licoes.find((l) => l.id === id);
    if (!licao) return;
    const ok = await abrirModal({
      titulo: 'Remover esta lição?',
      texto: `"${licao.titulo}" sai da lista, com as estrelas dela. Para fazer de novo, importe o arquivo outra vez.`,
      botoes: [{ texto: 'Remover', valor: true, classe: 'botao-perigo' }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }],
    });
    if (!ok || !ativo) return;
    try {
      await enviar(`/api/licoes-professor/${encodeURIComponent(id)}/remover`);
      carregar();
    } catch (erro) {
      avisar(erro.message);
    }
  });

  carregar();
  return () => { ativo = false; };
}
