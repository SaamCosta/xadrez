// Tela "Progresso" (5.4): o plano de hoje, os números do estudo, os gráficos (rating de partidas e de puzzles,
// precisão por semana, acerto por tema) e os erros mais comuns. Tudo vem de GET /api/progresso, sem IA.
import { avisar, obter } from '../api.js';
import { criarGraficoLinhas } from '../componentes/grafico-linhas.js';
import { desenharPlano } from '../componentes/plano-estudo.js';
import {
  dataCompleta, notaErros, notaPrecisao, notaRatingPartidas, plural, porcentagem, seriesDaPrecisao,
  textoEstrelas, textoPlacarNivel, textoRatingPartidas, textoResultado,
} from '../progresso-comum.js';

const ESCAPES = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const escapar = (texto) => String(texto ?? '').replace(/[&<>"']/g, (c) => ESCAPES[c]);

function placar(rotulo, valor, nota, link) {
  const conteudo = `
    <span class="placar-rotulo">${rotulo}</span>
    <span class="placar-valor">${valor}</span>
    <span class="placar-nota">${nota}</span>`;
  return link ? `<a class="placar-item placar-link" href="${link}">${conteudo}</a>`
    : `<div class="placar-item">${conteudo}</div>`;
}

function htmlPlacares(d) {
  const rp = d.rating_partidas;
  const rz = d.rating_puzzles;
  const { licoes, aberturas, finais } = d.estudo;
  return `
    <div class="placar progresso-placar">
      ${placar('Rating em partidas', textoRatingPartidas(rp), escapar(notaRatingPartidas(rp)), '#/partidas')}
      ${placar('Rating de puzzles', rz.jogos ? `${rz.valor}${rz.provisorio ? '?' : ''}` : '—',
    rz.jogos ? plural(rz.jogos, 'puzzle novo', 'puzzles novos') : 'Ainda nenhum puzzle', '#/puzzles')}
      ${placar('Dias de estudo', d.dias.dias ? plural(d.dias.dias, 'dia seguido', 'dias seguidos') : '0',
    d.dias.total_dias ? `${plural(d.dias.total_dias, 'dia', 'dias')} no total${d.dias.hoje_feito ? ' · hoje ✓' : ''}`
      : 'Nenhum ainda')}
      ${placar('Lições', `${licoes.concluidas} de ${licoes.licoes}`, `★ ${licoes.estrelas} de ${licoes.estrelas_max}`,
    '#/aprender')}
      ${placar('Aberturas', `${aberturas.dominadas} de ${aberturas.total} <small>dominadas</small>`,
    `${aberturas.posicoes_dominadas} de ${aberturas.posicoes} posições dominadas · ${aberturas.posicoes_treinadas} treinadas`,
    '#/aberturas')}
      ${placar('Finais', `${finais.dominados} de ${finais.finais} <small>dominados</small>`,
    `★ ${finais.estrelas} de ${finais.estrelas_max}`, '#/finais')}
    </div>`;
}

function tabelaNiveis(porNivel) {
  if (!porNivel.length) return '';
  const linhas = porNivel.map((n) => `
    <tr><th scope="row">${n.nivel} · ${escapar(n.nome)} <small>${escapar(n.elo)}</small></th>
      <td>${n.vitorias}</td><td>${n.empates}</td><td>${n.derrotas}</td></tr>`).join('');
  return `
    <table class="tabela tabela-niveis">
      <caption>Seus resultados contra cada nível (as partidas que contam no rating)</caption>
      <thead><tr><th scope="col">Nível</th><th scope="col">Vitórias</th><th scope="col">Empates</th><th scope="col">Derrotas</th></tr></thead>
      <tbody>${linhas}</tbody>
    </table>`;
}

function notaForaDoRating(rp) {
  const partes = [];
  if (rp.fora.posicao) partes.push(`${plural(rp.fora.posicao, 'começou', 'começaram')} a partir de uma posição`);
  if (rp.fora.curta) partes.push(`${plural(rp.fora.curta, 'foi curta demais', 'foram curtas demais')}`);
  const base = 'O rating é a pontuação de força (começa em 800; sobe quando você vence e desce quando perde). Ele é '
    + 'calculado pelos seus resultados contra os níveis do computador (pelo rating aproximado de cada nível, o mesmo '
    + 'da tela Nova partida), como o rating dos puzzles. As partidas importadas ficam de fora: o rating dos sites é de outra escala.';
  return partes.length ? `${base} Não contam: ${partes.join('; ')} (menos de 5 lances de cada lado, sem mate).` : base;
}

function htmlSites(sites) {
  if (!sites.length) return '';
  const itens = sites.map((s) => `<li><strong>${escapar(s.site)}</strong> ${escapar(s.ritmo)}: `
    + `<b>${s.rating}</b> <small>(${plural(s.partidas, 'partida importada', 'partidas importadas')}, a última em `
    + `${dataCompleta(s.em)})</small></li>`).join('');
  return `<div class="progresso-sites"><h4>Seu rating nos sites</h4><ul>${itens}</ul>
    <p class="campo-dica">O número do próprio site, na última partida importada. Não se mistura com o rating daqui.</p></div>`;
}

function htmlTemas(temas, baixados) {
  if (!temas.length) {
    return `<p class="vazio">${baixados ? 'Resolva alguns puzzles para ver aqui a sua taxa de acerto em cada tema.'
      : 'Baixe os puzzles na tela de Puzzles para treinar e ver a taxa de acerto em cada tema.'}</p>`;
  }
  const linhas = temas.slice(0, 14).map((t) => `
    <li class="tema-taxa${t.poucos ? ' tema-poucos' : ''}" title="${t.acertos} de ${t.tentativas} acertados de primeira">
      <span class="tema-taxa-nome">${escapar(t.nome)}</span>
      <span class="barra-fundo"><span class="barra" style="width: ${Math.max(2, 100 * t.taxa)}%"></span></span>
      <span class="tema-taxa-numero"><b>${porcentagem(t.taxa)}</b> <small>${t.acertos} de ${t.tentativas}</small></span>
      ${baixados ? `<a class="botao-texto tema-taxa-link" href="#/puzzle?modo=tema&amp;tema=${encodeURIComponent(t.tema)}">Treinar</a>` : ''}
    </li>`).join('');
  const poucos = temas.some((t) => t.poucos)
    ? '<p class="campo-dica">Temas com menos de 5 puzzles aparecem mais claros: ainda é cedo para tirar conclusões.</p>' : '';
  return `<ul class="temas-taxas">${linhas}</ul>${poucos}`;
}

function htmlErros(erros, baixados) {
  if (!erros.analisadas) {
    return '<p class="vazio">Analise algumas partidas (a análise é automática ao terminar uma partida) para ver aqui os erros que mais se repetem.</p>';
  }
  const comuns = erros.itens.filter((i) => erros.suficiente ? i.comum : true).slice(0, 8);
  const maior = Math.max(1, ...comuns.map((i) => i.vezes));
  const itens = comuns.map((i) => `
    <li class="erro-item">
      <span class="erro-texto">Você ${escapar(i.texto)}</span>
      <span class="barra-fundo"><span class="barra barra-erro" style="width: ${(100 * i.vezes) / maior}%"></span></span>
      <span class="erro-numero"><b>${i.pct !== null ? `${i.pct}%` : plural(i.vezes, 'vez', 'vezes')}</b>
        <small>${i.pct !== null ? `${plural(i.vezes, 'vez', 'vezes')}${i.capivaradas ? ` · ${i.capivaradas} em capivaradas` : ''}` : ''}</small></span>
    </li>`).join('');
  return `
    <p class="erros-frase">${escapar(erros.frase)}</p>
    ${itens ? `<ul class="erros-lista">${itens}</ul>` : ''}
    <p class="campo-dica">${escapar(notaErros(erros))}${erros.suficiente ? '' : ' Com tão poucos erros, os números abaixo são só contagens.'}
      ${baixados ? '' : ' Baixe os puzzles para treinar os temas dos seus erros.'}</p>`;
}

// As lições dos professores (8.4): só aparece com alguma importada; as estrelas de cada uma
function htmlLicoesProfessor(lp) {
  if (!lp || !lp.licoes) return '';
  const itens = lp.lista.map((l) => `
    <li><a href="#/licao?id=${encodeURIComponent(l.id)}">${escapar(l.titulo)}</a>${l.autor ? ` <small>· ${escapar(l.autor)}</small>` : ''}
      <span class="licao-estrelas" title="${l.estrelas} de 3 estrelas">${l.situacao === 'concluida' ? textoEstrelas(l.estrelas) : ''}</span>
      ${l.situacao === 'concluida' ? '' : `<small>${l.situacao === 'iniciada' ? 'começada' : 'ainda não feita'}</small>`}</li>`).join('');
  return `
    <section class="progresso-bloco progresso-largo progresso-licoes-prof">
      <h3>Lições dos professores <small>${lp.concluidas} de ${lp.licoes} · ★ ${lp.estrelas} de ${lp.estrelas_max}</small></h3>
      <ul>${itens}</ul>
      <p class="campo-dica">As listas que você importou em Aprender → Dos professores. Elas não entram no "O que fazer hoje".</p>
    </section>`;
}

function tabelaDados(titulo, cabecalho, linhas) {
  if (!linhas.length) return '';
  return `
    <details class="progresso-tabela">
      <summary>Ver os números</summary>
      <table class="tabela">
        <caption>${titulo}</caption>
        <thead><tr>${cabecalho.map((c) => `<th scope="col">${c}</th>`).join('')}</tr></thead>
        <tbody>${linhas.map((l) => `<tr>${l.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody>
      </table>
    </details>`;
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="progresso">
      <h2>Seu progresso</h2>
      <p class="carregando">Carregando…</p>
    </section>`;
  const secao = raiz.querySelector('.progresso');
  let ativo = true;
  const graficos = [];

  obter('/api/progresso')
    .then((dados) => { if (ativo) desenhar(dados); })
    .catch((erro) => {
      if (!ativo) return;
      secao.querySelector('.carregando').textContent = erro.message;
      avisar(erro.message);
    });

  function desenhar(d) {
    const rp = d.rating_partidas;
    const rz = d.rating_puzzles;
    const precisao = seriesDaPrecisao(d.precisao);
    secao.innerHTML = `
      <h2>Seu progresso</h2>
      <div class="plano-caixa"></div>
      ${htmlPlacares(d)}
      <div class="progresso-grade">
        <section class="progresso-bloco">
          <h3>Rating em partidas <small>contra o computador</small></h3>
          ${rp.jogos >= 2 ? '<div class="grafico-rating-partidas"></div>'
    : `<p class="vazio">${rp.jogos ? 'Jogue mais uma partida para ver a evolução.' : 'Jogue partidas contra o computador para ver o seu rating aqui.'}</p>`}
          <p class="campo-dica">${escapar(notaForaDoRating(rp))}</p>
          ${tabelaNiveis(rp.por_nivel)}
          ${htmlSites(d.sites)}
          ${tabelaDados('Rating depois de cada partida', ['Data', 'Nível', 'Resultado', 'Rating'],
    rp.historico.map((h) => [dataCompleta(h.em), h.nivel, textoResultado(h.pontos), `${h.antes} → ${h.valor}`]).reverse())}
        </section>
        <section class="progresso-bloco">
          <h3>Rating de puzzles</h3>
          ${rz.historico.length >= 2 ? '<div class="grafico-rating-puzzles"></div>'
    : `<p class="vazio">${rz.historico.length ? 'Resolva mais um puzzle novo para ver a evolução.' : 'Resolva puzzles para ver o seu rating de puzzles aqui.'}</p>`}
          <p class="campo-dica">Só a primeira vez que você vê um puzzle muda o rating (as revisões não mudam).</p>
          ${tabelaDados('Rating depois de cada puzzle novo', ['Data', 'Rating'],
    rz.historico.map((h) => [dataCompleta(h.em), h.valor]).reverse())}
        </section>
        <section class="progresso-bloco">
          <h3>Precisão média por semana</h3>
          ${precisao.temApp || precisao.temImportadas ? `
            <div class="legenda">
              ${precisao.temApp ? '<span><i class="gl-marca serie-1"></i>Partidas do app</span>' : ''}
              ${precisao.temImportadas ? '<span><i class="gl-marca serie-2"></i>Importadas (Lichess e Chess.com)</span>' : ''}
            </div>
            <div class="grafico-precisao"></div>`
    : '<p class="vazio">Ainda não há partidas analisadas nas últimas semanas.</p>'}
          <p class="campo-dica">${escapar(notaPrecisao(d.precisao))}</p>
          ${tabelaDados('Precisão média de cada semana', ['Semana de', 'Partidas do app', 'Importadas'],
    d.precisao.semanas.filter((s) => s.app.partidas || s.importadas.partidas).map((s) => [dataCompleta(s.semana),
      s.app.media !== null ? `${s.app.media.toLocaleString('pt-BR')}% (${s.app.partidas})` : '—',
      s.importadas.media !== null ? `${s.importadas.media.toLocaleString('pt-BR')}% (${s.importadas.partidas})` : '—']).reverse())}
        </section>
        <section class="progresso-bloco">
          <h3>Acerto por tema de puzzle <small>de primeira</small></h3>
          ${htmlTemas(d.temas_puzzles, d.puzzles_baixados)}
        </section>
        <section class="progresso-bloco progresso-largo">
          <h3>Erros mais comuns nas suas partidas</h3>
          ${htmlErros(d.erros, d.puzzles_baixados)}
        </section>
        ${htmlLicoesProfessor(d.estudo.licoes_professor)}
      </div>`;
    desenharPlano(secao.querySelector('.plano-caixa'), { plano: d.plano, dias: d.dias }, { comLink: false });

    const elPartidas = secao.querySelector('.grafico-rating-partidas');
    if (elPartidas) {
      graficos.push(criarGraficoLinhas(elPartidas, {
        // O primeiro ponto é o rating de partida (antes da primeira partida)
        series: [{ nome: 'rating', classe: 'serie-1', valores: [rp.historico[0].antes, ...rp.historico.map((h) => h.valor)] }],
        rotulos: ['início', ...rp.historico.map((h) => dataCompleta(h.em).slice(0, 5))],
        detalhe: (i) => {
          if (i === 0) return 'Antes da primeira partida';
          const h = rp.historico[i - 1];
          return `${dataCompleta(h.em)} · nível ${h.nivel} · ${textoResultado(h.pontos)}`;
        },
        descricao: `Evolução do rating em partidas, de ${rp.historico[0].valor} a ${rp.historico.at(-1).valor}.`,
      }));
    }
    const elPuzzles = secao.querySelector('.grafico-rating-puzzles');
    const inicioPuzzles = rz.historico.length === rz.jogos ? [rz.inicial] : [];
    if (elPuzzles) {
      graficos.push(criarGraficoLinhas(elPuzzles, {
        // Com o histórico inteiro, o primeiro ponto é o rating de partida (antes do primeiro puzzle)
        series: [{ nome: 'rating', classe: 'serie-1', valores: [...inicioPuzzles, ...rz.historico.map((h) => h.valor)] }],
        rotulos: [...inicioPuzzles.map(() => 'início'), ...rz.historico.map((h) => dataCompleta(h.em).slice(0, 5))],
        detalhe: (i) => {
          const j = i - inicioPuzzles.length;
          return j < 0 ? 'Antes do primeiro puzzle' : `${dataCompleta(rz.historico[j].em)} · puzzle novo nº ${rz.jogos - rz.historico.length + j + 1}`;
        },
        descricao: `Evolução do rating de puzzles, de ${rz.historico[0].valor} a ${rz.historico.at(-1).valor}.`,
      }));
    }
    const elPrecisao = secao.querySelector('.grafico-precisao');
    if (elPrecisao) {
      const series = [];
      if (precisao.temApp) series.push({ nome: 'do app', classe: 'serie-1', valores: precisao.app });
      if (precisao.temImportadas) series.push({ nome: 'importadas', classe: 'serie-2', valores: precisao.importadas });
      const semanas = d.precisao.semanas;
      graficos.push(criarGraficoLinhas(elPrecisao, {
        series,
        rotulos: precisao.rotulos,
        detalhe: (i) => {
          const s = semanas[i];
          const n = s.app.partidas + s.importadas.partidas;
          return `Semana de ${dataCompleta(s.semana)} · ${n ? plural(n, 'partida', 'partidas') : 'nenhuma partida'}`;
        },
        formato: (v) => `${Math.round(v)}%`,
        escala: { piso: 0, teto: 100 },
        descricao: 'Precisão média por semana, das partidas do app e das importadas.',
      }));
    }
  }

  return () => {
    ativo = false;
    graficos.forEach((g) => g.limpar());
  };
}
