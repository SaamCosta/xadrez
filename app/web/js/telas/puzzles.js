// Tela "Puzzles". Sem o banco (3.1): baixar e preparar os puzzles do Lichess, com o progresso.
// Com o banco (3.2): o placar (rating de puzzles, hoje, sequência de dias) e os modos: "Puzzles do meu
// nível", "Por tema" (com a taxa de acerto de cada tema) e "Revisar erros". O resumo do banco e o
// "Baixar de novo" ficam num canto discreto. Os puzzles são resolvidos na tela #/puzzle.
import { avisar, enviar, obter } from '../api.js';
import { abrirModal } from '../componentes/modal.js';
import {
  notaSequencia, resumoRevisao, textoHoje, textoRating, textoTaxa,
} from '../puzzles-comum.js';

const INTERVALO_MS = 500;
const ETAPAS = {
  conectando: { numero: 1, nome: 'Conectando ao site do Lichess…' },
  baixando: { numero: 1, nome: 'Baixando o arquivo de puzzles' },
  selecionando: { numero: 2, nome: 'Escolhendo os melhores puzzles' },
  gravando: { numero: 3, nome: 'Gravando o banco de puzzles' },
};
// Nome de cada faixa de rating, para quem não conhece os números
const NIVEIS = [
  [800, 'iniciante'], [1200, 'básico'], [1600, 'intermediário'], [2000, 'avançado'], [Infinity, 'forte'],
];
const GRUPOS_MOSTRADOS = ['mate', 'tatica', 'final'];

const numero = (n) => Number(n).toLocaleString('pt-BR');
const mb = (bytes) => (bytes / 2 ** 20).toLocaleString('pt-BR', { maximumFractionDigits: 0 });

function nivelDaFaixa(de) {
  return NIVEIS.find(([limite]) => de < limite)[1];
}

function dataCurta(iso) {
  if (!iso) return '';
  return new Date(iso).toLocaleDateString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

function textoDoProgresso(s) {
  const etapa = ETAPAS[s.etapa] || ETAPAS.conectando;
  let detalhe = '';
  if (s.etapa === 'baixando' && s.total) {
    detalhe = `${mb(s.feitos)} de ${mb(s.total)} MB`;
    if (s.velocidade) {
      const segundos = (s.total - s.feitos) / s.velocidade;
      const falta = segundos < 90 ? 'menos de 2 minutos' : `uns ${Math.round(segundos / 60)} minutos`;
      detalhe += ` · ${(s.velocidade / 2 ** 20).toLocaleString('pt-BR', { maximumFractionDigits: 1 })} MB/s · falta ${falta}`;
    }
  } else if (s.etapa === 'selecionando') {
    detalhe = `${numero(s.linhas || 0)} puzzles lidos`;
  } else if (s.etapa === 'gravando' && s.total) {
    detalhe = `${numero(s.feitos)} de ${numero(s.total)}`;
  }
  return { titulo: `Etapa ${etapa.numero} de 3: ${etapa.nome}`, detalhe };
}

function htmlFaixas(faixas) {
  const maior = Math.max(...faixas.map((f) => f.quantidade), 1);
  return faixas.map((f) => `
    <div class="faixa">
      <span class="faixa-nome">${f.de}–${f.ate} <small>${nivelDaFaixa(f.de)}</small></span>
      <span class="faixa-barra"><span style="width: ${(100 * f.quantidade) / maior}%"></span></span>
      <span class="faixa-numero">${numero(f.quantidade)}</span>
    </div>`).join('');
}

function htmlTemas(temas, grupos) {
  return GRUPOS_MOSTRADOS.map((grupo) => {
    const lista = temas.filter((t) => t.grupo === grupo && !t.descritivo);
    if (!lista.length) return '';
    const itens = lista.map((t) => `
      <li title="${t.descricao}"><span>${t.nome}</span><span class="tema-numero">${numero(t.quantidade)}</span></li>`).join('');
    return `<div class="temas-grupo"><h4>${grupos[grupo]}</h4><ul>${itens}</ul></div>`;
  }).join('');
}

export function montar(raiz, parametros) {
  const verTemas = parametros.get('ver') === 'temas';
  let ativo = true;
  let temporizador = null;
  let grupos = { mate: 'Xeque-mate', tatica: 'Táticas', final: 'Finais' };
  let estadoAnterior = null;

  raiz.innerHTML = `
    <section class="puzzles">
      <h2>${verTemas ? 'Puzzles por tema' : 'Puzzles'}</h2>
      <div class="puzzles-corpo"><p class="painel-dica">Carregando…</p></div>
    </section>`;
  const secao = raiz.querySelector('.puzzles');
  const corpo = raiz.querySelector('.puzzles-corpo');

  function desenharProgresso(s) {
    const pct = s.total ? Math.min(100, Math.round((100 * s.feitos) / s.total)) : 0;
    const { titulo, detalhe } = textoDoProgresso(s);
    const barra = corpo.querySelector('.analise-barra');
    if (barra) {
      // Só atualiza a barra e os textos: recriar o botão Cancelar faria um clique se perder
      barra.style.width = `${pct}%`;
      barra.parentElement.setAttribute('aria-valuenow', pct);
      corpo.querySelector('.importacao-titulo').textContent = titulo;
      corpo.querySelector('.importacao-detalhe').textContent = detalhe;
      return;
    }
    corpo.innerHTML = `
      <div class="painel importacao">
        <p class="importacao-titulo">${titulo}</p>
        <div class="analise-progresso" role="progressbar" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${pct}">
          <div class="analise-barra" style="width: ${pct}%"></div>
        </div>
        <p class="importacao-detalhe">${detalhe}</p>
        <p class="painel-dica">Pode usar o resto do app enquanto isso. Se cancelar ou a internet cair, o que já foi baixado fica guardado e a próxima vez continua de onde parou.</p>
        <div><button type="button" class="botao botao-secundario" data-acao="cancelar">Cancelar</button></div>
      </div>`;
  }

  function mensagemDaImportacao(s) {
    if (s.importacao.estado === 'erro') return `<p class="importacao-erro falha">${s.importacao.mensagem}</p>`;
    if (s.importacao.estado === 'cancelada') return `<p class="painel-dica">${s.importacao.mensagem}</p>`;
    return '';
  }

  function desenharSemBanco(s) {
    const tentar = s.importacao.estado === 'erro' || s.importacao.estado === 'cancelada';
    corpo.innerHTML = `
      <div class="painel puzzles-explicacao">
        <p>Puzzles são posições de partidas reais em que existe um lance forte: um mate, um garfo, uma peça para ganhar. Você acha o lance e treina o olho para as táticas.</p>
        <p>Os puzzles vêm do banco gratuito do <strong>Lichess</strong>, com milhões de exercícios. O app baixa o arquivo <strong>uma vez</strong> (cerca de ${s.download_mb} MB), escolhe ${numero(s.total_alvo)} puzzles bons, do iniciante ao avançado, e apaga o arquivo baixado.</p>
        <p class="painel-dica">Precisa de internet só agora. Leva alguns minutos, conforme a sua conexão.</p>
        ${mensagemDaImportacao(s)}
        <div><button type="button" class="botao botao-grande" data-acao="importar">${tentar ? 'Tentar de novo' : 'Baixar puzzles'}</button></div>
      </div>`;
  }

  function htmlPlacar(p) {
    const calibrando = p.rating.provisorio ? '<small>calibrando</small>' : '';
    return `
      <div class="placar">
        <div class="placar-item" title="Sobe quando você acerta um puzzle de primeira e desce quando erra. Começa em 800.">
          <span class="placar-rotulo">Rating de puzzles</span>
          <span class="placar-valor">${textoRating(p.rating)} ${calibrando}</span>
        </div>
        <div class="placar-item"><span class="placar-rotulo">Hoje</span><span class="placar-valor">${textoHoje(p.hoje)}</span></div>
        <div class="placar-item" title="Dias seguidos com pelo menos um puzzle.">
          <span class="placar-rotulo">Sequência</span>
          <span class="placar-valor">${p.sequencia.dias} ${p.sequencia.dias === 1 ? 'dia' : 'dias'}</span>
          <small class="placar-nota">${notaSequencia(p.sequencia)}</small>
        </div>
      </div>`;
  }

  function htmlModos(p) {
    const pendentes = p.revisao.pendentes;
    return `
      <div class="cartoes modos-puzzle">
        <a class="cartao" href="#/puzzle?modo=nivel">
          <span class="cartao-icone" aria-hidden="true">♟</span>
          <span class="cartao-titulo">Puzzles do meu nível</span>
          <span class="cartao-texto">Puzzles perto do seu rating (${p.rating.valor}). Acertou, o próximo fica um pouco mais difícil; errou, um pouco mais fácil.</span>
        </a>
        <a class="cartao" href="#/puzzles?ver=temas">
          <span class="cartao-icone" aria-hidden="true">♞</span>
          <span class="cartao-titulo">Por tema</span>
          <span class="cartao-texto">Escolha o que treinar: mate em 1, garfo, cravada… Mostra quanto você acerta em cada tema.</span>
        </a>
        <a class="cartao${pendentes ? '' : ' cartao-calmo'}" href="#/puzzle?modo=revisao">
          <span class="cartao-icone" aria-hidden="true">↻</span>
          <span class="cartao-titulo">Revisar erros ${pendentes ? `<span class="selo selo-alerta">${pendentes}</span>` : ''}</span>
          <span class="cartao-texto">${resumoRevisao(p.revisao, p.data)}</span>
        </a>
      </div>`;
  }

  function htmlResumoBanco(s) {
    const data = dataCurta(s.importado_em);
    return `
      <details class="puzzles-banco">
        <summary>${numero(s.total)} puzzles do Lichess${data ? `, baixados em ${data}` : ''}</summary>
        <div class="puzzles-colunas">
          <div class="painel">
            <h3>Por dificuldade (rating)</h3>
            <p class="painel-dica">Quanto maior o número, mais difícil. Há mais puzzles nas faixas de quem está começando.</p>
            <div class="faixas">${htmlFaixas(s.faixas)}</div>
          </div>
          <div class="painel">
            <h3>Por tema</h3>
            <p class="painel-dica">Passe o mouse sobre um tema para ver o que ele treina.</p>
            <div class="temas">${htmlTemas(s.temas, grupos)}</div>
          </div>
        </div>
        <p class="puzzles-rodape">
          Banco de ${s.tamanho_mb.toLocaleString('pt-BR')} MB em <code>dados/puzzles.db</code> · puzzles do Lichess (domínio público, CC0) ·
          <button type="button" class="botao botao-texto" data-acao="atualizar">Baixar de novo</button>
        </p>
      </details>`;
  }

  function htmlListaTemas(lista) {
    return GRUPOS_MOSTRADOS.map((grupo) => {
      // Os temas básicos (fundamentos) primeiro; os outros na ordem da tabela
      const temas = lista.filter((t) => t.grupo === grupo).sort((a, b) => b.basico - a.basico);
      if (!temas.length) return '';
      const itens = temas.map((t) => `
        <a class="tema-escolha${t.tentativas ? '' : ' tema-novo'}" href="#/puzzle?modo=tema&tema=${t.tema}" title="${t.descricao}">
          <span class="tema-nome">${t.nome}</span>
          <span class="tema-taxa">${textoTaxa(t)}</span>
          <span class="tema-descricao">${t.descricao}</span>
        </a>`).join('');
      return `<div class="temas-grupo"><h4>${grupos[grupo]}</h4><div class="temas-escolhas">${itens}</div></div>`;
    }).join('');
  }

  async function desenharBanco(s) {
    let painel;
    try {
      painel = await obter('/api/puzzles/painel');
    } catch (erro) {
      corpo.innerHTML = `<p class="erro">${erro.message}</p>`;
      return;
    }
    if (!ativo) return;
    if (verTemas) {
      corpo.innerHTML = `${htmlPlacar(painel)}
        <div class="painel">
          <h3>Escolha um tema</h3>
          <p class="painel-dica">Ao lado de cada tema, quantos você acertou de primeira. Os puzzles vêm perto do seu rating; se faltar puzzle do tema, vêm um pouco mais fáceis ou mais difíceis.</p>
          <div class="temas temas-lista"><p class="painel-dica">Carregando…</p></div>
          <div><a class="botao botao-secundario" href="#/puzzles">Voltar</a></div>
        </div>`;
      try {
        const temas = await obter('/api/puzzles/por-tema');
        if (ativo) corpo.querySelector('.temas-lista').innerHTML = htmlListaTemas(temas.temas);
      } catch (erro) {
        if (ativo) corpo.querySelector('.temas-lista').innerHTML = `<p class="falha">${erro.message}</p>`;
      }
      return;
    }
    corpo.innerHTML = `${htmlPlacar(painel)}${mensagemDaImportacao(s)}${htmlModos(painel)}${htmlResumoBanco(s)}`;
  }

  function desenhar(s) {
    const rodando = s.importacao.estado === 'rodando';
    if (rodando) desenharProgresso(s.importacao);
    else if (s.existe) desenharBanco(s);
    else desenharSemBanco(s);
    if (estadoAnterior === 'rodando' && !rodando && s.importacao.mensagem) avisar(s.importacao.mensagem, 6000);
    estadoAnterior = s.importacao.estado;
    clearTimeout(temporizador);
    if (rodando) temporizador = setTimeout(atualizar, INTERVALO_MS);
  }

  async function atualizar() {
    try {
      const s = await obter('/api/puzzles/banco');
      if (ativo) desenhar(s);
    } catch (erro) {
      if (!ativo) return;
      corpo.innerHTML = `<p class="erro">${erro.message}</p>`;
    }
  }

  async function agir(acao) {
    if (acao === 'atualizar') {
      const escolha = await abrirModal({
        titulo: 'Baixar os puzzles de novo?',
        texto: 'O app baixa o arquivo do Lichess outra vez (cerca de 300 MB) e refaz a seleção com os puzzles mais novos. Os puzzles atuais continuam disponíveis até o fim.',
        botoes: [
          { texto: 'Baixar de novo', valor: 'sim' },
          { texto: 'Agora não', valor: null, classe: 'botao-texto' },
        ],
      });
      if (escolha !== 'sim') return;
      acao = 'importar';
    }
    try {
      const s = await enviar(acao === 'cancelar' ? '/api/puzzles/importar/cancelar' : '/api/puzzles/importar');
      if (ativo) desenhar(s);
    } catch (erro) {
      avisar(erro.message);
    }
  }

  secao.addEventListener('click', (e) => {
    const botao = e.target.closest('button[data-acao]');
    if (!botao) return;
    if (botao.dataset.acao !== 'atualizar') botao.disabled = true;
    agir(botao.dataset.acao);
  });

  obter('/api/puzzles/temas').then((t) => { grupos = t.grupos; }).catch(() => {}).finally(atualizar);
  return () => { ativo = false; clearTimeout(temporizador); };
}
