// Bloco "Análise da partida": pede a análise, mostra o progresso (com Cancelar) e o resumo
// de cada lado (precisão e contagem de cada classificação), numa tabela compacta.
// A tela de revisão (2.2) recebe cada situação nova por `aoMudar` (para o gráfico e a lista).
import { avisar, enviar, obter } from '../api.js';
import { CLASSES } from '../revisao-comum.js';

const COLUNAS = ['melhor', 'bom', 'imprecisao', 'erro', 'capivarada'];
const MATES = [
  { chave: 'mate_perdido', nome: 'Mate perdido', dica: 'Havia um xeque-mate forçado e ele escapou.' },
  { chave: 'mate_permitido', nome: 'Mate permitido', dica: 'O lance deixou o adversário com um xeque-mate forçado.' },
];
// Com poucos lances, um erro grave pesa muito na precisão (fórmula do Lichess)
const POUCOS_LANCES = 15;

const INTERVALO_MS = 600;

function porcentagem(valor) {
  return valor === null || valor === undefined ? '—' : `${Math.round(valor)}%`;
}

function tabela(analise, corJogador, nomeAdversario = 'Computador', nomeJogador = 'Você') {
  const cores = corJogador === 'pretas' ? ['pretas', 'brancas'] : ['brancas', 'pretas'];
  const c = analise.contagens;
  const cabecalho = COLUNAS.map((k) => {
    const { nome, simbolo, dica } = CLASSES[k];
    return `<th scope="col" class="analise-${k}" title="${nome}: ${dica}">${simbolo || nome}</th>`;
  }).join('');
  const linha = (cor, nome) => `
    <tr>
      <th scope="row">${nome}</th>
      <td class="analise-precisao">${porcentagem(analise.precisao[cor])}</td>
      ${COLUNAS.map((k) => `<td class="analise-${k}">${c[cor][k]}</td>`).join('')}
    </tr>`;
  const mates = MATES.filter((m) => c.brancas[m.chave] || c.pretas[m.chave])
    .map((m) => `<p class="analise-texto analise-${m.chave}" title="${m.dica}">${m.nome}: ${nomeJogador.toLowerCase()} ${c[cores[0]][m.chave]} · ${nomeAdversario.toLowerCase()} ${c[cores[1]][m.chave]}</p>`)
    .join('');
  const meus = COLUNAS.reduce((soma, k) => soma + c[cores[0]][k], 0);
  const curta = meus < POUCOS_LANCES
    ? '<p class="analise-texto">Partida curta: um só erro grave derruba bastante a precisão.</p>' : '';
  return `
    <table class="analise-tabela">
      <thead><tr><th></th><th scope="col" title="Quanto mais perto de 100%, mais perto dos lances do computador.">Precisão</th>${cabecalho}</tr></thead>
      <tbody>${linha(cores[0], nomeJogador)}${linha(cores[1], nomeAdversario)}</tbody>
    </table>
    ${mates}${curta}`;
}

// `el`: onde desenhar; `partida`: { id, corJogador, terminada, nomeAdversario, nomeJogador? (8.1: "Brancas" numa
// partida de outras pessoas) }; `aoMudar(situacao)` (opcional) recebe
// cada resposta do servidor. Devolve a função de limpeza.
export function montarAnalise(el, partida, aoMudar = () => {}) {
  let ativo = true;
  let temporizador = null;

  el.classList.add('analise');
  el.innerHTML = `
    <div class="analise-topo"><h3 class="analise-titulo">Análise da partida</h3><span class="analise-extra"></span></div>
    <div class="analise-corpo"></div>`;
  const corpo = el.querySelector('.analise-corpo');
  const extra = el.querySelector('.analise-extra');

  function desenhar(s) {
    const andando = s.estado === 'na_fila' || s.estado === 'analisando';
    if (!s.analise || andando) extra.replaceChildren();
    if (andando) {
      const pct = s.total ? Math.round((100 * s.feitos) / s.total) : 0;
      const texto = s.estado === 'na_fila' ? 'Na fila para análise…'
        : `Analisando: lance ${Math.min(s.feitos + 1, s.total)} de ${s.total}`;
      const barra = corpo.querySelector('.analise-barra');
      if (barra) {
        // Só atualiza a barra e o texto: recriar o botão Cancelar faria um clique se perder
        barra.style.width = `${pct}%`;
        barra.parentElement.setAttribute('aria-valuenow', pct);
        corpo.querySelector('.analise-texto').textContent = texto;
        return;
      }
      corpo.innerHTML = `
        <div class="analise-progresso" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}">
          <div class="analise-barra" style="width: ${pct}%"></div>
        </div>
        <p class="analise-texto">${texto}</p>
        <button type="button" class="botao botao-secundario" data-acao="cancelar">Cancelar</button>`;
      return;
    }
    if (s.analise) {
      const aviso = s.estado === 'cancelada' ? '<p class="analise-texto">A nova análise foi cancelada; esta é a anterior.</p>' : '';
      corpo.innerHTML = `${tabela(s.analise, partida.corJogador, partida.nomeAdversario, partida.nomeJogador)}${aviso}`;
      extra.innerHTML = '<button type="button" class="botao botao-texto" data-acao="refazer">Analisar de novo</button>';
      return;
    }
    if (!partida.terminada) {
      corpo.innerHTML = '<p class="analise-texto">A análise fica disponível quando a partida terminar.</p>';
      return;
    }
    const mensagem = {
      cancelada: 'Análise cancelada.',
      erro: s.mensagem || 'Não foi possível analisar a partida.',
    }[s.estado] || 'O computador confere cada lance e mostra onde você acertou e errou.';
    corpo.innerHTML = `
      <p class="analise-texto${s.estado === 'erro' ? ' falha' : ''}">${mensagem}</p>
      <button type="button" class="botao" data-acao="analisar">${s.estado === 'erro' ? 'Tentar de novo' : 'Analisar partida'}</button>`;
  }

  function seguir(s) {
    if (!ativo) return;
    desenhar(s);
    aoMudar(s);
    clearTimeout(temporizador);
    if (s.estado === 'na_fila' || s.estado === 'analisando') temporizador = setTimeout(atualizar, INTERVALO_MS);
  }

  async function atualizar() {
    try {
      seguir(await obter(`/api/partidas/${partida.id}/analise`));
    } catch (erro) {
      if (!ativo) return;
      corpo.innerHTML = `<p class="analise-texto falha">${erro.message}</p>`;
    }
  }

  async function agir(acao) {
    const caminho = `/api/partidas/${partida.id}/analise${acao === 'cancelar' ? '/cancelar' : ''}`;
    try {
      seguir(await enviar(caminho, acao === 'refazer' ? { refazer: true } : {}));
    } catch (erro) {
      avisar(erro.message);
    }
  }

  el.addEventListener('click', (e) => {
    const botao = e.target.closest('button[data-acao]');
    if (!botao) return;
    botao.disabled = true;
    agir(botao.dataset.acao);
  });

  atualizar();
  return () => { ativo = false; clearTimeout(temporizador); };
}
