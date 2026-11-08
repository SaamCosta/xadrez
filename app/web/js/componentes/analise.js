// Bloco "Análise da partida": pede a análise, mostra o progresso (com Cancelar) e o resumo
// de cada lado (precisão e contagem de cada classificação). A tela de revisão completa é da 2.2.
import { avisar, enviar, obter } from '../api.js';

const LINHAS = [
  { chave: 'melhor', nome: 'Melhor', dica: 'O mesmo lance que o computador jogaria.' },
  { chave: 'bom', nome: 'Bom', dica: 'Quase tão bom quanto o melhor.' },
  { chave: 'imprecisao', nome: 'Imprecisão', simbolo: '?!', dica: 'Piorou um pouco a sua posição.' },
  { chave: 'erro', nome: 'Erro', simbolo: '?', dica: 'Piorou bastante a sua posição.' },
  { chave: 'capivarada', nome: 'Capivarada', simbolo: '??', dica: 'Um erro grave, que muda o rumo da partida.' },
  { chave: 'mate_perdido', nome: 'Mate perdido', dica: 'Havia um xeque-mate forçado e ele escapou.', opcional: true },
  { chave: 'mate_permitido', nome: 'Mate permitido', dica: 'O lance deixou o adversário com um xeque-mate forçado.', opcional: true },
];

const INTERVALO_MS = 600;

function porcentagem(valor) {
  return valor === null || valor === undefined ? '—' : `${Math.round(valor)}%`;
}

function tabela(analise, corJogador) {
  const cores = corJogador === 'pretas' ? ['pretas', 'brancas'] : ['brancas', 'pretas'];
  const c = analise.contagens;
  const linhas = LINHAS
    .filter((l) => !l.opcional || c.brancas[l.chave] || c.pretas[l.chave])
    .map((l) => `
      <tr class="analise-${l.chave}" title="${l.dica}">
        <th scope="row">${l.nome}${l.simbolo ? ` <span class="analise-simbolo">${l.simbolo}</span>` : ''}</th>
        <td>${c[cores[0]][l.chave]}</td><td>${c[cores[1]][l.chave]}</td>
      </tr>`).join('');
  return `
    <table class="analise-tabela">
      <thead><tr><th></th><th scope="col">Você</th><th scope="col">Computador</th></tr></thead>
      <tbody>
        <tr class="analise-precisao" title="Quanto mais perto de 100%, mais perto dos lances do computador.">
          <th scope="row">Precisão</th>
          <td>${porcentagem(analise.precisao[cores[0]])}</td><td>${porcentagem(analise.precisao[cores[1]])}</td>
        </tr>
        ${linhas}
      </tbody>
    </table>`;
}

// `el`: onde desenhar; `partida`: { id, corJogador, terminada }. Devolve a função de limpeza.
export function montarAnalise(el, partida) {
  let ativo = true;
  let temporizador = null;

  el.classList.add('analise');
  el.innerHTML = '<h3 class="analise-titulo">Análise da partida</h3><div class="analise-corpo"></div>';
  const corpo = el.querySelector('.analise-corpo');

  function desenhar(s) {
    const andando = s.estado === 'na_fila' || s.estado === 'analisando';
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
      corpo.innerHTML = `
        ${tabela(s.analise, partida.corJogador)}
        ${aviso}
        <p class="analise-texto">Passe o mouse numa linha para ver o que ela quer dizer.</p>
        <button type="button" class="botao botao-texto" data-acao="refazer">Analisar de novo</button>`;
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
