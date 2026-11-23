// Fichas de exercícios (8.2): textos e contas da tela, sem DOM (testados com o node em testes/js/fichas.test.mjs).

// Sem I, L, O e U. Em duas partes: 32 letras e números seguidos têm cara de chave para a conferência do pacote
export const ALFABETO_CODIGO = '0123456789' + 'ABCDEFGHJKMNPQRSTVWXYZ';
export const MAX_DIAGRAMAS = 12;
export const LARGURA_FOLHA_PX = 840; // a folha A4 (210 mm ≈ 794 px) e a margem cinza em volta, na página da ficha

// "k7q-2mx", "K7Q 2MX" e "K7Q2MX" são o mesmo código; O vira 0, I e L viram 1 (como no servidor). null = não é código.
export function normalizarCodigo(texto) {
  const limpo = String(texto ?? '').replace(/[\s\-_.]+/g, '').toUpperCase()
    .replace(/O/g, '0').replace(/[IL]/g, '1');
  if (limpo.length !== 6 || [...limpo].some((letra) => !ALFABETO_CODIGO.includes(letra))) return null;
  return limpo;
}

export function numeroBonito(n) {
  return Number(n).toLocaleString('pt-BR');
}

// Quantos puzzles passam nos filtros, dito antes de gerar a ficha
export function textoDisponiveis(quantos, pedidos) {
  if (quantos == null) return '';
  if (quantos === 0) return 'Nenhum puzzle serve com esses filtros. Alargue a faixa de rating ou escolha outro tema.';
  if (quantos < pedidos) {
    return `Só ${numeroBonito(quantos)} puzzle${quantos === 1 ? '' : 's'} serve${quantos === 1 ? '' : 'm'} com esses filtros, `
      + `e a ficha pede ${pedidos}. Alargue a faixa de rating ou peça menos exercícios.`;
  }
  return `${numeroBonito(quantos)} puzzles servem; a ficha sorteia ${pedidos}.`;
}

// Marcar/desmarcar uma posição: a ordem dos cliques é a ordem dos diagramas. Devolve {lista, recusada}.
export function alternarEscolha(lista, id, maximo = MAX_DIAGRAMAS) {
  if (lista.includes(id)) return { lista: lista.filter((x) => x !== id), recusada: false };
  if (lista.length >= maximo) return { lista, recusada: true };
  return { lista: [...lista, id], recusada: false };
}

// O zoom da pré-visualização: a folha inteira na largura do quadro (nunca maior que o tamanho real)
export function zoomDaPrevia(largura) {
  if (!largura || largura <= 0) return 1;
  return Math.min(1, Math.max(0.3, largura / LARGURA_FOLHA_PX));
}

export function dataCurta(texto) {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(texto || '');
  return m ? `${m[3]}/${m[2]}/${m[1]}` : '';
}

// Os parâmetros que vão para o servidor, a partir dos valores do formulário
export function parametrosDaTela(valores, escolhidas) {
  const base = {
    origem: valores.origem,
    titulo: (valores.titulo || '').trim(),
    turma: (valores.turma || '').trim(),
    orientacao: valores.orientacao || 'quem_joga',
  };
  if (valores.origem === 'puzzles') {
    return {
      ...base,
      tema: valores.tema || null,
      rating_min: Number(valores.rating_min) || 600,
      rating_max: Number(valores.rating_max) || 900,
      quantidade: Number(valores.quantidade) || 8,
      quem_joga: valores.quem_joga || 'tanto_faz',
      max_lances: Number(valores.max_lances) || 0,
    };
  }
  const umaAUma = valores.pasta === '__escolher__';
  return {
    ...base,
    pasta: umaAUma ? null : valores.pasta,
    ids: umaAUma ? escolhidas : null,
    resposta: valores.resposta || 'anotacao',
  };
}

export function textoPdf(resposta) {
  const [ficha, gabarito] = resposta.nomes;
  return `Salvos ${resposta.onde}: "${ficha}" (para os alunos) e "${gabarito}" (o gabarito).`;
}
