// Perfis (8.3): quem vai jogar. Cada perfil tem as próprias partidas, o progresso, as posições, as fichas,
// o tamanho das letras e as contas dos sites; as chaves da IA e a janela valem para todos.
// Entrar num perfil troca o app no servidor e recarrega a página (a fonte e as telas são as do perfil novo).
// #/perfis?abrir=1: a pergunta da abertura do app (com dois perfis ou mais), sem o "← Menu".
import { avisar, enviar, obter } from '../api.js';
import { abrirModal } from '../componentes/modal.js';
import { inicial, limparNome, textoApagar } from '../perfis-comum.js';
import { escaparHtml } from '../revisao-comum.js';

function cartao(p) {
  return `
    <article class="perfil-cartao${p.ativo ? ' perfil-ativo' : ''}" data-id="${p.id}">
      <button type="button" class="perfil-entrar" data-acao="entrar" aria-label="Entrar no perfil ${escaparHtml(p.nome)}">
        <span class="perfil-letra" aria-hidden="true">${escaparHtml(inicial(p.nome))}</span>
        <span class="perfil-nome">${escaparHtml(p.nome)}</span>
        ${p.ativo ? '<span class="selo">aberto agora</span>' : ''}
      </button>
      <div class="perfil-acoes">
        <button type="button" class="botao botao-texto botao-pequeno" data-acao="renomear">Renomear</button>
        ${p.ativo ? '' : '<button type="button" class="botao botao-texto botao-pequeno botao-perigo" data-acao="apagar">Apagar</button>'}
      </div>
    </article>`;
}

// Recarrega a página na tela inicial do perfil (a fonte, as boas-vindas e as novidades são as dele)
function recarregar() {
  location.hash = '#/';
  location.reload();
}

export function montar(raiz, parametros) {
  const abertura = parametros.get('abrir') === '1';
  raiz.innerHTML = `
    <section class="tela-perfis">
      <h2>${abertura ? 'Quem vai jogar?' : 'Perfis'}</h2>
      <p class="campo-dica">Cada perfil tem as próprias partidas, o progresso, as posições, as fichas, o tamanho das letras
        e as contas do Lichess e do Chess.com. As chaves da IA valem para todos os perfis. O nome fica só neste computador.</p>
      <div class="perfis-lista"><p class="carregando">Carregando…</p></div>
      <div class="acoes perfis-rodape">
        <button type="button" class="botao botao-secundario" data-acao="novo">+ Novo perfil</button>
      </div>
    </section>`;
  const elLista = raiz.querySelector('.perfis-lista');
  let situacao = null;
  let ativo = true;
  let ocupado = false;

  function desenhar(dados) {
    situacao = dados;
    elLista.innerHTML = dados.perfis.map(cartao).join('');
    raiz.querySelector('[data-acao="novo"]').disabled = dados.perfis.length >= dados.maximo;
  }

  async function carregar() {
    try {
      const dados = await obter('/api/perfis');
      if (ativo) desenhar(dados);
    } catch (erro) {
      if (ativo) elLista.innerHTML = `<p class="erro">${escaparHtml(erro.message)}</p>`;
    }
  }

  async function entrar(id) {
    if (ocupado) return;
    if (situacao && id === situacao.ativo && !abertura) {
      location.hash = '#/';
      return;
    }
    ocupado = true;
    elLista.classList.add('perfis-trocando');
    try {
      await enviar(`/api/perfis/${encodeURIComponent(id)}/entrar`);
      recarregar();
    } catch (erro) {
      ocupado = false;
      elLista.classList.remove('perfis-trocando');
      avisar(erro.message);
    }
  }

  async function pedirNome({ titulo, texto, inicialNome = '', ignorar = null, botao }) {
    const form = document.createElement('form');
    form.className = 'ajustes form-perfil';
    form.innerHTML = `<label class="ajuste ajuste-coluna"><span>Nome</span>
      <input type="text" name="nome" maxlength="${situacao?.tamanho_nome || 30}" autocomplete="off" required></label>
      <p class="erro form-perfil-erro" hidden></p>`;
    const campo = form.querySelector('input');
    campo.value = inicialNome;
    form.addEventListener('submit', (evento) => {
      evento.preventDefault();
      form.closest('.modal')?.querySelector('.modal-acoes .botao')?.click();
    });
    setTimeout(() => campo.focus(), 0);
    const ok = await abrirModal({ titulo, texto, conteudo: form,
      botoes: [{ texto: botao, valor: true }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!ok) return null;
    const { nome, erro } = limparNome(campo.value, situacao?.perfis || [], ignorar, situacao?.tamanho_nome);
    if (erro) {
      avisar(erro);
      return null;
    }
    return nome;
  }

  async function novo() {
    const nome = await pedirNome({ titulo: 'Novo perfil', botao: 'Criar',
      texto: 'Um perfil novo começa do zero: as boas-vindas, o nível 1 e nenhuma partida.' });
    if (!nome || !ativo) return;
    try {
      const dados = await enviar('/api/perfis', { nome });
      if (!ativo) return;
      desenhar(dados);
      const escolha = await abrirModal({ titulo: `Perfil "${dados.criado.nome}" criado`,
        texto: 'Quer entrar nele agora?',
        botoes: [{ texto: 'Entrar agora', valor: true }, { texto: 'Depois', valor: null, classe: 'botao-texto' }] });
      if (escolha && ativo) entrar(dados.criado.id);
    } catch (erro) {
      avisar(erro.message);
    }
  }

  async function renomear(p) {
    const nome = await pedirNome({ titulo: 'Renomear o perfil', inicialNome: p.nome, ignorar: p.id, botao: 'Salvar' });
    if (!nome || !ativo || nome === p.nome) return;
    try {
      desenhar(await enviar(`/api/perfis/${encodeURIComponent(p.id)}/renomear`, { nome }));
      if (p.ativo) document.dispatchEvent(new CustomEvent('perfis-mudaram'));
    } catch (erro) {
      avisar(erro.message);
    }
  }

  async function apagar(p) {
    const ok = await abrirModal({ titulo: 'Apagar o perfil?', texto: textoApagar(p.nome),
      botoes: [{ texto: 'Apagar o perfil', valor: true, classe: 'botao-secundario botao-perigo' },
        { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!ok || !ativo) return;
    try {
      const dados = await enviar(`/api/perfis/${encodeURIComponent(p.id)}/apagar`);
      if (!ativo) return;
      desenhar(dados);
      avisar(`Perfil apagado. O backup ficou em dados\\backups\\${dados.backup}.`, 7000);
      document.dispatchEvent(new CustomEvent('perfis-mudaram'));
    } catch (erro) {
      avisar(erro.message);
    }
  }

  raiz.addEventListener('click', (evento) => {
    const botao = evento.target.closest('[data-acao]');
    if (!botao) return;
    const acao = botao.dataset.acao;
    if (acao === 'novo') {
      novo();
      return;
    }
    const id = botao.closest('[data-id]')?.dataset.id;
    const p = situacao?.perfis.find((item) => item.id === id);
    if (!p) return;
    if (acao === 'entrar') entrar(p.id);
    if (acao === 'renomear') renomear(p);
    if (acao === 'apagar') apagar(p);
  });

  carregar();
  return () => { ativo = false; };
}
