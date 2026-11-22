// Contas e textos do painel de progresso (5.4), sem DOM: números, escalas dos gráficos e frases curtas.
// Testados por testes/js/progresso.test.mjs.

export function plural(n, um, varios) {
  return `${n} ${n === 1 ? um : varios}`;
}

// "873?" enquanto o rating ainda está calibrando; "—" sem partidas
export function textoRatingPartidas(rating) {
  if (!rating.jogos) return '—';
  return `${rating.valor}${rating.provisorio ? '?' : ''}`;
}

export function notaRatingPartidas(rating) {
  if (!rating.jogos) return 'Jogue uma partida contra o computador para começar.';
  const fora = Object.values(rating.fora || {}).reduce((a, b) => a + b, 0);
  const base = `${plural(rating.jogos, 'partida', 'partidas')} contra o computador`;
  return fora ? `${base} (${fora} fora da conta)` : base;
}

// "16/11" a partir de "2026-11-16"
export function diaMes(iso) {
  const [, mes, dia] = iso.slice(0, 10).split('-');
  return `${dia}/${mes}`;
}

// "16/11/2026"
export function dataCompleta(iso) {
  const [ano, mes, dia] = iso.slice(0, 10).split('-');
  return `${dia}/${mes}/${ano}`;
}

export function textoResultado(pontos) {
  if (pontos === 1) return 'vitória';
  if (pontos === 0.5) return 'empate';
  return 'derrota';
}

export function textoDias(dias) {
  if (!dias.dias) return dias.total_dias ? 'Estude hoje para começar uma nova sequência.' : 'Estude hoje para começar.';
  const total = dias.dias === 1 ? '1 dia' : `${dias.dias} dias seguidos`;
  return dias.hoje_feito ? `${total}, contando hoje` : `${total} · estude hoje para não perder`;
}

export function porcentagem(taxa) {
  return `${Math.round(100 * taxa)}%`;
}

// Escala "bonita" para o eixo Y: de `min` a `max` com passos de 1, 2, 2,5 ou 5 × 10^n (no máximo ~5 marcas)
export function escalaY(valores, { piso = null, teto = null, folga = 0.08 } = {}) {
  const numeros = valores.filter((v) => v !== null && v !== undefined);
  let min = numeros.length ? Math.min(...numeros) : 0;
  let max = numeros.length ? Math.max(...numeros) : 1;
  if (min === max) { min -= 50; max += 50; }
  const margem = (max - min) * folga;
  min -= margem;
  max += margem;
  if (piso !== null) min = Math.max(min, piso);
  if (teto !== null) max = Math.min(max, teto);
  const bruto = (max - min) / 4;
  const potencia = 10 ** Math.floor(Math.log10(bruto));
  const passo = [1, 2, 2.5, 5, 10].map((m) => m * potencia).find((p) => p >= bruto);
  const inicio = Math.floor(min / passo) * passo;
  const fim = Math.ceil(max / passo) * passo;
  const marcas = [];
  for (let v = inicio; v <= fim + passo / 1000; v += passo) marcas.push(Math.round(v * 1000) / 1000);
  return { min: inicio, max: fim, marcas };
}

// Índice do ponto mais perto de x (em pixels), num gráfico de `n` pontos espalhados de `esquerda` a `direita`
export function indiceMaisPerto(x, n, esquerda, direita) {
  if (n <= 1) return 0;
  const passo = (direita - esquerda) / (n - 1);
  return Math.max(0, Math.min(n - 1, Math.round((x - esquerda) / passo)));
}

// Pedaços contínuos de uma série (os valores vazios quebram a linha): [[[i, v], ...], ...]
export function trechos(valores) {
  const saida = [];
  let atual = [];
  valores.forEach((v, i) => {
    if (v === null || v === undefined) {
      if (atual.length) saida.push(atual);
      atual = [];
    } else {
      atual.push([i, v]);
    }
  });
  if (atual.length) saida.push(atual);
  return saida;
}

// Precisão por semana → séries do gráfico (do app e importadas) e se há alguma importada
export function seriesDaPrecisao(precisao) {
  const semanas = precisao.semanas;
  const app = semanas.map((s) => s.app.media);
  const importadas = semanas.map((s) => s.importadas.media);
  return {
    rotulos: semanas.map((s) => diaMes(s.semana)),
    app,
    importadas,
    temApp: app.some((v) => v !== null),
    temImportadas: importadas.some((v) => v !== null),
  };
}

export function notaPrecisao(precisao) {
  const partes = [`Média da sua precisão nas partidas analisadas, semana a semana (de segunda a domingo).`];
  if (precisao.curtas_fora) {
    partes.push(`${plural(precisao.curtas_fora, 'partida curta ficou', 'partidas curtas ficaram')} de fora `
      + `(menos de ${precisao.lances_minimos} lances seus: um só erro derruba demais a precisão).`);
  }
  if (precisao.antes_do_grafico) {
    partes.push(`${plural(precisao.antes_do_grafico, 'partida mais antiga não aparece', 'partidas mais antigas não aparecem')}.`);
  }
  return partes.join(' ');
}

export function notaErros(erros) {
  if (!erros.total) return '';
  const partes = [`${plural(erros.total, 'erro ou capivarada', 'erros e capivaradas')} seus em `
    + `${plural(erros.analisadas, 'partida analisada', 'partidas analisadas')}`];
  if (erros.analisadas_importadas) {
    partes[0] += ` (${erros.analisadas_importadas === erros.analisadas ? 'todas' : erros.analisadas_importadas} importadas)`;
  }
  partes[0] += '.';
  if (erros.sem_motivo) {
    partes.push(`${plural(erros.sem_motivo, 'não tem', 'não têm')} um motivo tático claro (erros de posição, `
      + 'planos, avaliação).');
  }
  return partes.join(' ');
}

export function textoPlacarNivel(item) {
  const partes = [];
  if (item.vitorias) partes.push(plural(item.vitorias, 'vitória', 'vitórias'));
  if (item.empates) partes.push(plural(item.empates, 'empate', 'empates'));
  if (item.derrotas) partes.push(plural(item.derrotas, 'derrota', 'derrotas'));
  return partes.join(' · ');
}

export function textoEstrelas(n, maximo = 3) {
  return '★'.repeat(n) + '☆'.repeat(Math.max(0, maximo - n));
}
