// Escolha da peça na promoção do peão. Devolve 'q', 'r', 'b', 'n' ou null (cancelado).

const OPCOES = [
  { letra: 'q', classe: 'queen', nome: 'Dama' },
  { letra: 'r', classe: 'rook', nome: 'Torre' },
  { letra: 'b', classe: 'bishop', nome: 'Bispo' },
  { letra: 'n', classe: 'knight', nome: 'Cavalo' },
];

export function escolherPromocao(elementoTabuleiro, cor) {
  // Fica dentro do .cg-wrap para usar as mesmas imagens de peças do tabuleiro
  const wrap = elementoTabuleiro.querySelector('.cg-wrap') || elementoTabuleiro;
  const corCg = cor === 'w' ? 'white' : 'black';

  return new Promise((resolver) => {
    const fundo = document.createElement('div');
    fundo.className = 'promocao';
    fundo.innerHTML = `
      <div class="promocao-caixa" role="dialog" aria-label="Escolha a peça da promoção">
        <p>Promover o peão para:</p>
        <div class="promocao-opcoes">
          ${OPCOES.map((o) => `
            <button type="button" data-letra="${o.letra}" title="${o.nome}">
              <piece class="${o.classe} ${corCg}"></piece>
              <span>${o.nome}</span>
            </button>`).join('')}
        </div>
        <button type="button" class="promocao-cancelar">Cancelar</button>
      </div>`;

    function fechar(escolha) {
      document.removeEventListener('keydown', aoTeclar, true);
      fundo.remove();
      resolver(escolha);
    }
    function aoTeclar(evento) {
      if (evento.key === 'Escape') {
        evento.stopPropagation();
        fechar(null);
      }
    }

    fundo.addEventListener('click', (evento) => {
      const botao = evento.target.closest('button');
      if (botao?.dataset.letra) fechar(botao.dataset.letra);
      else if (botao || evento.target === fundo) fechar(null);
    });
    document.addEventListener('keydown', aoTeclar, true);
    wrap.append(fundo);
    fundo.querySelector('button').focus();
  });
}
