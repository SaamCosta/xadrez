// Janela de diálogo simples (modal). Devolve uma Promise com o valor do botão clicado,
// ou null se o jogador fechar (Esc ou clique fora). `conteudo` (opcional) é um elemento
// mostrado entre o texto e os botões (ex.: um formulário, lido depois que o modal fecha).

const abertos = new Set();

export function abrirModal({ titulo, texto = '', detalhe = '', conteudo = null, botoes, fecharFora = true }) {
  return new Promise((resolver) => {
    const fundo = document.createElement('div');
    fundo.className = 'modal-fundo';
    const caixa = document.createElement('div');
    caixa.className = 'modal';
    caixa.setAttribute('role', 'dialog');
    caixa.setAttribute('aria-modal', 'true');
    caixa.setAttribute('aria-labelledby', 'modal-titulo');

    const h = document.createElement('h2');
    h.id = 'modal-titulo';
    h.textContent = titulo;
    caixa.append(h);
    if (texto) {
      const p = document.createElement('p');
      p.className = 'modal-texto';
      p.textContent = texto;
      caixa.append(p);
    }
    if (detalhe) {
      const p = document.createElement('p');
      p.className = 'modal-detalhe';
      p.textContent = detalhe;
      caixa.append(p);
    }
    if (conteudo) caixa.append(conteudo);

    const acoes = document.createElement('div');
    acoes.className = 'modal-acoes';
    for (const b of botoes) {
      const botao = document.createElement('button');
      botao.type = 'button';
      botao.className = 'botao' + (b.classe ? ` ${b.classe}` : '');
      botao.textContent = b.texto;
      botao.disabled = Boolean(b.desabilitado);
      if (b.dica) botao.title = b.dica;
      botao.addEventListener('click', () => fechar(b.valor ?? null));
      acoes.append(botao);
    }
    caixa.append(acoes);
    if (botoes.some((b) => b.desabilitado && b.dica)) {
      const nota = document.createElement('p');
      nota.className = 'modal-nota';
      nota.textContent = botoes.filter((b) => b.desabilitado && b.dica).map((b) => b.dica).join(' ');
      caixa.append(nota);
    }
    fundo.append(caixa);

    function aoTeclar(evento) {
      if (evento.key === 'Escape') fechar(null);
      // O modal "segura" o teclado: as setas não navegam pelos lances por trás dele
      evento.stopPropagation();
    }
    function fechar(valor) {
      if (!abertos.has(fechar)) return;
      abertos.delete(fechar);
      document.removeEventListener('keydown', aoTeclar, true);
      fundo.remove();
      resolver(valor);
    }

    fundo.addEventListener('click', (evento) => {
      if (fecharFora && evento.target === fundo) fechar(null);
    });
    document.addEventListener('keydown', aoTeclar, true);
    abertos.add(fechar);
    document.body.append(fundo);
    acoes.querySelector('button:not(:disabled)')?.focus();
  });
}

export function haModalAberto() {
  return abertos.size > 0;
}

// Fecha tudo (usado ao trocar de tela)
export function fecharModais() {
  for (const fechar of [...abertos]) fechar(null);
}
