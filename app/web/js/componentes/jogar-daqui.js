// "Jogar daqui" a partir de uma posição qualquer (Tabuleiro de análise e Minhas posições, 8.1): o modal com o
// nível, a cor, o modo e o relógio, e a partida nova pelo POST /api/partidas com o FEN (como na revisão, 2.2).
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar, obter } from '../api.js';
import { abrirModal } from './modal.js';

let niveis = null;

// `fen`: a posição; `cor` (opcional): a cor que já vem marcada ('brancas' | 'pretas'; padrão: quem tem a vez).
// Devolve true se a partida começou (a tela vai para ela).
export async function jogarDaqui({ fen, cor, texto = '' }) {
  try {
    niveis ??= await obter('/api/niveis');
  } catch (erro) {
    avisar(erro.message);
    return false;
  }
  const vez = new Chess(fen).turn() === 'w' ? 'brancas' : 'pretas';
  const ultima = niveis.ultima_escolha || {};
  const form = document.createElement('form');
  form.className = 'ajustes';
  const opcoes = (lista, atual) => lista.map(([valor, rotulo]) => `<option value="${valor}" ${String(valor) === String(atual) ? 'selected' : ''}>${rotulo}</option>`).join('');
  form.innerHTML = `
    <label class="ajuste"><span>Contra qual nível?</span>
      <select name="nivel">${opcoes(niveis.niveis.map((n) => [n.numero, `${n.numero} · ${n.nome} (${n.elo})`]), ultima.nivel ?? 1)}</select></label>
    <label class="ajuste"><span>Suas peças</span>
      <select name="cor">${opcoes([['brancas', 'Brancas'], ['pretas', 'Pretas']], cor || vez)}</select></label>
    <label class="ajuste"><span>Modo</span>
      <select name="modo">${opcoes([['treino', 'Treino (com ajudas)'], ['livre', 'Livre (sem ajudas)']], ultima.modo || 'treino')}</select></label>
    <label class="ajuste"><span>Relógio</span>
      <select name="relogio">${opcoes([['', 'Sem relógio'], ...niveis.relogios.map((r) => [r, r])], '')}</select></label>`;
  const escolha = await abrirModal({
    titulo: 'Jogar daqui',
    texto: texto || `Uma partida nova contra o computador começa nesta posição, com as ${vez} na vez.`,
    conteudo: form,
    botoes: [
      { texto: 'Começar', valor: true },
      { texto: 'Cancelar', valor: null, classe: 'botao-texto' },
    ],
  });
  if (!escolha) return false;
  const dados = new FormData(form);
  try {
    const nova = await enviar('/api/partidas', {
      nivel: Number(dados.get('nivel')),
      cor: dados.get('cor'),
      modo: dados.get('modo'),
      relogio: dados.get('relogio') || null,
      fen,
      lembrar: false,
    });
    location.hash = `#/partida?id=${nova.id}`;
    return true;
  } catch (erro) {
    avisar(erro.message);
    return false;
  }
}
