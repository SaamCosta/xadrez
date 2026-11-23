// A janela "Novidades da versão X" (subfase 7.3): os itens do NOVIDADES.md que o servidor mandou.
// `todas`: a lista inteira (Configurações → Sobre), com o título de cada versão.
import { htmlNovidades, tituloNovidades } from '../boas-vindas-comum.js';
import { abrirModal } from './modal.js';

export function mostrarNovidades(novidades, { todas = false } = {}) {
  const corpo = document.createElement('div');
  corpo.className = 'novidades';
  corpo.innerHTML = htmlNovidades(novidades, { titulos: todas ? true : null }) ||
    '<p>Nenhuma novidade registrada.</p>';
  return abrirModal({
    titulo: todas ? 'Novidades de cada versão' : tituloNovidades(novidades),
    texto: todas ? '' : 'O app foi atualizado. As suas partidas, o progresso e as configurações continuam como estavam.',
    conteudo: corpo,
    botoes: [{ texto: 'Entendi', valor: true }],
  });
}
