// Contas e textos das lições (4.1), sem DOM: o texto das lições (um "markdown" bem pequeno), as estrelas,
// o objetivo do "jogar até" e as marcas do tabuleiro. Testados por testes/js/licoes.test.mjs.
import { escaparHtml } from './revisao-comum.js';

const PECAS_ARTIGO = { 'peão': 'o', cavalo: 'o', bispo: 'o', torre: 'a', dama: 'a', rei: 'o' };

// "a torre", "o cavalo" (os nomes já vêm em português do servidor)
export function comArtigo(peca) {
  return `${PECAS_ARTIGO[peca] || 'a'} ${peca}`;
}

// Negrito (**assim**) num trecho já escapado
function negrito(texto) {
  return texto.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>');
}

// Um texto curto (retorno, dica, acerto) numa linha só: escapado e com **negrito**
export function textoCurto(texto) {
  return negrito(escaparHtml(texto || '')).replace(/\n+/g, ' ');
}

// O texto das lições vira HTML: parágrafos separados por linha em branco, listas com "- " ou "1. ",
// **negrito** e quebras de linha simples. Todo o resto é escapado (nada de HTML vindo do conteúdo).
export function textoParaHtml(texto) {
  if (!texto) return '';
  return texto.trim().split(/\n\s*\n/).map((bloco) => {
    const linhas = bloco.split('\n').map((linha) => linha.trim()).filter(Boolean);
    if (linhas.every((linha) => linha.startsWith('- '))) {
      return `<ul>${linhas.map((linha) => `<li>${negrito(escaparHtml(linha.slice(2)))}</li>`).join('')}</ul>`;
    }
    if (linhas.every((linha) => /^\d+\.\s/.test(linha))) {
      return `<ol>${linhas.map((linha) => `<li>${negrito(escaparHtml(linha.replace(/^\d+\.\s+/, '')))}</li>`).join('')}</ol>`;
    }
    return `<p>${linhas.map((linha) => negrito(escaparHtml(linha))).join('<br>')}</p>`;
  }).join('');
}

// "★★☆" (preenchidas e vazias)
export function textoEstrelas(estrelas, total = 3) {
  const n = Math.max(0, Math.min(total, estrelas || 0));
  return '★'.repeat(n) + '☆'.repeat(total - n);
}

// Como as estrelas são contadas (o mesmo que o servidor: treino_licoes.estrelas_por)
export const REGRA_ESTRELAS = '3 estrelas sem nenhum erro nem dica; 2 com até 3; 1 com mais.';

export function frasePorEstrelas(estrelas) {
  return { 3: 'Perfeito! Sem nenhum erro nem dica.', 2: 'Muito bem! Só alguns tropeços.', 1: 'Concluída! Refaça quando quiser para ganhar mais estrelas.' }[estrelas] || '';
}

// "Erros e dicas: 2" / "Sem erros nem dicas"
export function textoFalhas(erros, dicas) {
  if (!erros && !dicas) return 'Sem erros nem dicas';
  const partes = [];
  if (erros) partes.push(erros === 1 ? '1 erro' : `${erros} erros`);
  if (dicas) partes.push(dicas === 1 ? '1 dica' : `${dicas} dicas`);
  return partes.join(' e ');
}

// O objetivo do "jogar até", para mostrar acima do tabuleiro
export function textoObjetivo(objetivo) {
  const lances = objetivo.lances === 1 ? '1 lance' : `${objetivo.lances} lances`;
  return {
    mate: `Dê xeque-mate em até ${lances}.`,
    promover: `Promova um peão em até ${lances}.`,
    nao_perder: `Jogue ${lances} sem perder material.`,
  }[objetivo.tipo] || '';
}

// "Lance 3 de 15": o lance da vez; depois de uma falha, o lance em que ela aconteceu (não há lance da vez)
export function textoContagem(jogo) {
  const numero = jogo.falhou ? jogo.lances : jogo.lances + 1;
  return `Lance ${Math.max(1, Math.min(numero, jogo.limite))} de ${jogo.limite}`;
}

// Setas e destaques do conteúdo no formato do chessground (setAutoShapes)
export function marcas(setas = [], destaques = []) {
  return [
    ...setas.map((s) => ({ orig: s.de, dest: s.para, brush: s.cor })),
    ...destaques.map((d) => ({ orig: d.casa, brush: d.cor })),
  ];
}

// Situação de uma lição na trilha: rótulo do botão e se dá para abrir
export function acaoDaLicao(licao) {
  return {
    bloqueada: { texto: 'Bloqueada', pode: false },
    disponivel: { texto: 'Começar', pode: true },
    iniciada: { texto: 'Continuar', pode: true },
    concluida: { texto: 'Refazer', pode: true },
  }[licao.situacao] || { texto: '', pode: false };
}

// Fração da lição já feita, para a barra de progresso (0 a 100)
export function porcentagemDoPasso(passo, total, resolvido) {
  if (!total) return 0;
  return Math.round((100 * (passo + (resolvido ? 1 : 0))) / total);
}

// O que aparece acima do título da lição: o módulo da trilha ou, numa lição do professor (8.4), quem fez
export function cabecalhoDaLicao(licao) {
  if (licao.modulo) return `Módulo ${licao.modulo.numero}: ${licao.modulo.titulo} · Lição ${licao.numero}`;
  const autor = licao.professor?.autor;
  return autor ? `Lição do professor · ${autor}` : 'Lição do professor';
}

// Para onde volta o "Voltar": a trilha ou as lições dos professores (8.4)
export function voltarDaLicao(licao) {
  return licao?.modulo || !licao?.professor
    ? { href: '#/aprender', texto: 'Voltar à trilha' }
    : { href: '#/licoes-professor', texto: 'Voltar às lições dos professores' };
}
