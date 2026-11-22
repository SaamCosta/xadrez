// Partida contra o computador. O servidor confere cada lance, escolhe o lance do computador,
// conta o tempo e calcula as ajudas; a tela só mostra o estado que ele devolve
// (o chess.js aqui serve para os destinos e o histórico).
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar, obter } from '../api.js';
import { abrirModal, fecharModais, haModalAberto } from '../componentes/modal.js';
import { escolherPromocao } from '../componentes/promocao.js';
import { sanParaPt } from '../notacao.js';
import { formatarTempo } from '../partidas-comum.js';
import {
  COR_CG, calcularDestinos, desenharLances, novoVisto, teclaDeNavegacao,
} from '../tabuleiro-comum.js';

const COR_LETRA = { brancas: 'w', pretas: 'b' };
const OUTRA_COR = { brancas: 'pretas', pretas: 'brancas' };
const POUCO_TEMPO_MS = 10_000;

// Opções da engrenagem (os valores são os do servidor, em ajudas.py)
const AJUSTES = [
  { chave: 'aviso', rotulo: 'Avisar antes de um lance que entrega peça', opcoes: [
    ['sempre', 'Sempre que entregar uma peça'], ['grandes', 'Só em perdas grandes (torre, dama)'], ['nao', 'Não avisar']] },
  { chave: 'penduradas', rotulo: 'Mostrar suas peças em perigo', opcoes: [
    ['sempre', 'Sempre'], ['pedir', 'Só quando eu pedir'], ['nao', 'Não mostrar']] },
  { chave: 'ameaca', rotulo: 'Mostrar a ameaça do computador', opcoes: [
    ['sempre', 'Sempre'], ['pedir', 'Só quando eu pedir'], ['nao', 'Não mostrar']] },
  { chave: 'dicas', rotulo: 'Dicas por partida', opcoes: [
    [-1, 'À vontade'], [5, '5'], [3, '3'], [1, '1'], [0, 'Nenhuma']] },
  { chave: 'desfazer', rotulo: 'Desfazer lances por partida', opcoes: [
    [-1, 'À vontade'], [5, '5'], [3, '3'], [1, '1'], [0, 'Nenhum']] },
];

function moverUci(jogo, uci) {
  return jogo.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
}

function quantas(restantes) {
  return restantes === null ? '' : ` (${restantes})`;
}

export function montar(raiz, parametros) {
  const id = Number(parametros.get('id'));
  raiz.innerHTML = `
    <section class="partida">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel">
        <h2 class="painel-titulo">Partida</h2>
        <p class="painel-dica painel-info"></p>
        <div class="relogios" hidden>
          <div class="relogio" data-lado="computador"><span class="relogio-nome">Computador</span><span class="relogio-tempo"></span></div>
          <div class="relogio" data-lado="jogador"><span class="relogio-nome">Você</span><span class="relogio-tempo"></span></div>
          <p class="relogio-nota"></p>
        </div>
        <p class="status" aria-live="polite">Carregando…</p>
        <button type="button" class="botao botao-secundario tentar-de-novo" hidden>Tentar de novo</button>
        <div class="ajudas" hidden>
          <div class="ajudas-topo">
            <span class="ajudas-titulo">Ajudas</span>
            <button type="button" class="engrenagem" data-acao="engrenagem" title="Ajustar as ajudas" aria-label="Ajustar as ajudas">⚙</button>
          </div>
          <div class="ajudas-botoes">
            <button type="button" class="botao-ajuda" data-ajuda="dica">Dica</button>
            <button type="button" class="botao-ajuda" data-ajuda="penduradas">Peças em perigo</button>
            <button type="button" class="botao-ajuda" data-ajuda="ameaca">Ameaça</button>
            <button type="button" class="botao-ajuda" data-ajuda="desfazer">Desfazer</button>
          </div>
          <ul class="ajuda-textos" aria-live="polite"></ul>
        </div>
        <ol class="lances" aria-label="Lances da partida"></ol>
        <div class="navegacao">
          <button type="button" data-ir="inicio" title="Início (Home)" aria-label="Ir para o início">⏮</button>
          <button type="button" data-ir="anterior" title="Lance anterior (←)" aria-label="Lance anterior">◀</button>
          <button type="button" data-ir="proximo" title="Próximo lance (→)" aria-label="Próximo lance">▶</button>
          <button type="button" data-ir="fim" title="Último lance (End)" aria-label="Ir para o último lance">⏭</button>
        </div>
        <div class="acoes acoes-jogo">
          <button type="button" class="botao botao-secundario" data-acao="girar">Girar tabuleiro</button>
          <button type="button" class="botao botao-secundario" data-acao="empate">Oferecer empate</button>
          <button type="button" class="botao botao-secundario botao-perigo" data-acao="desistir">Desistir</button>
        </div>
        <div class="acoes acoes-fim" hidden>
          <a class="botao" href="#/nova-partida">Nova partida</a>
          <button type="button" class="botao botao-secundario" data-acao="revanche">Revanche</button>
          <button type="button" class="botao botao-secundario" data-acao="revisar">Revisar</button>
          <button type="button" class="botao botao-secundario" data-acao="ver-resultado">Ver resultado</button>
        </div>
      </aside>
    </section>`;

  const elTabuleiro = raiz.querySelector('.tabuleiro');
  const elTitulo = raiz.querySelector('.painel-titulo');
  const elInfo = raiz.querySelector('.painel-info');
  const elRelogios = raiz.querySelector('.relogios');
  const elNotaRelogio = raiz.querySelector('.relogio-nota');
  const elStatus = raiz.querySelector('.status');
  const elLances = raiz.querySelector('.lances');
  const elTentar = raiz.querySelector('.tentar-de-novo');
  const elAjudas = raiz.querySelector('.ajudas');
  const elTextosAjuda = raiz.querySelector('.ajuda-textos');
  const elAcoesJogo = raiz.querySelector('.acoes-jogo');
  const elAcoesFim = raiz.querySelector('.acoes-fim');

  let estado = null; // como o servidor vê a partida
  let jogo = new Chess();
  let visto = 0; // quantos lances estão aplicados na posição mostrada
  // O que a tela espera do servidor: 'jogador' (conferindo o lance), 'computador' (pensando),
  // 'empate', 'aviso' (conferindo se o lance entrega peça) ou 'ajuda'
  let esperando = null;
  let falhouComputador = false;
  let escolhendoPromocao = false;
  let desmontado = false;
  let ultimoDoComputador = null;
  let recebidoEm = 0; // quando o estado (e o tempo do relógio) chegou, em performance.now()
  let conferindoTempo = false;
  // Ajudas pedidas na posição atual (somem quando a posição muda)
  let pedidas = { fen: null };

  const cg = Chessground(elTabuleiro, {
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 250 },
    premovable: { enabled: false },
    draggable: { showGhost: true },
    drawable: { enabled: true },
    movable: { free: false, showDests: true, events: { after: aoMover } },
  });

  // ---- Estado vindo do servidor ----------------------------------------------------

  // Refaz a posição a partir do estado (sem mexer no tempo do relógio)
  function montarPosicao() {
    jogo = new Chess(estado.fen_inicial);
    for (const lance of estado.lances) moverUci(jogo, lance.uci);
    visto = jogo.history().length;
  }

  function aplicarEstado(novo) {
    if (novo.modo === 'importada') {
      // Uma partida importada (5.3) não se joga aqui: ela é só para revisar
      location.replace(`#/revisar?id=${novo.id}`);
      return;
    }
    const primeiraVez = estado === null;
    estado = novo;
    recebidoEm = performance.now();
    montarPosicao();
    if (pedidas.fen !== estado.fen) pedidas = { fen: estado.fen };
    if (primeiraVez) {
      cg.set({ orientation: estado.cor_jogador === 'brancas' ? 'white' : 'black' });
      const n = estado.nivel;
      elTitulo.innerHTML = `Nível ${n.numero} · ${n.nome} <small>${n.elo}</small>`;
      const modo = estado.modo === 'treino' ? 'Treino' : 'Livre (sem ajudas)';
      const relogio = estado.relogio ? ` · ${estado.relogio.texto}` : '';
      const daqui = estado.fen_inicial === new Chess().fen() ? '' : ' · a partir de uma posição';
      elInfo.textContent = `Você joga com as ${estado.cor_jogador} · ${modo}${relogio}${daqui}`;
    }
    atualizar();
  }

  async function carregar() {
    try {
      aplicarEstado(await obter(`/api/partidas/${id}`));
    } catch (erro) {
      if (desmontado) return;
      elStatus.textContent = erro.message;
      elStatus.className = 'status status-xeque';
      elAcoesJogo.hidden = true;
      elAcoesFim.hidden = false;
      for (const acao of ['revanche', 'revisar', 'ver-resultado']) {
        elAcoesFim.querySelector(`[data-acao="${acao}"]`).hidden = true;
      }
      return;
    }
    await seguir();
  }

  // Depois de cada mudança: mostra o fim ou chama o computador se for a vez dele
  async function seguir() {
    if (desmontado || !estado) return;
    if (estado.fim) return mostrarFim();
    if (!estado.vez_do_jogador) await vezDoComputador();
  }

  async function recarregar() {
    try {
      aplicarEstado(await obter(`/api/partidas/${id}`));
    } catch { /* o aviso do erro original já foi mostrado */ }
  }

  async function vezDoComputador() {
    esperando = 'computador';
    falhouComputador = false;
    atualizar();
    try {
      const novo = await enviar(`/api/partidas/${id}/computador`);
      if (desmontado) return;
      ultimoDoComputador = novo.lance_computador || null;
      esperando = null;
      aplicarEstado(novo);
    } catch (erro) {
      if (desmontado) return;
      esperando = null;
      falhouComputador = true;
      avisar(erro.message, 6000);
      atualizar();
      return;
    }
    if (estado.fim) mostrarFim();
  }

  // ---- Lance do jogador --------------------------------------------------------------

  function deveConferir() {
    const { ajudas } = estado;
    return ajudas.ativas && ajudas.config.aviso !== 'nao';
  }

  // "Esse lance entrega peça": pergunta ao servidor e, se for o caso, deixa o jogador voltar
  async function confirmarLance(uci) {
    esperando = 'aviso';
    atualizar();
    let aviso = null;
    try {
      ({ aviso } = await enviar(`/api/partidas/${id}/conferir-lance`, { uci }));
    } catch { /* sem o aviso, o lance segue normalmente */ }
    esperando = null;
    if (desmontado || !aviso) return !desmontado;
    atualizar();
    estado.ajudas.usadas.avisos += 1;
    const jogar = await abrirModal({
      titulo: 'Tem certeza desse lance?',
      texto: aviso.texto,
      botoes: [
        { texto: 'Voltar e pensar de novo', valor: false },
        { texto: 'Jogar mesmo assim', valor: true, classe: 'botao-secundario' },
      ],
    });
    if (!jogar) pedidas.aviso = aviso.texto;
    return Boolean(jogar) && !estado.fim;
  }

  async function aoMover(origem, destino) {
    const peca = jogo.get(origem);
    let promocao = '';
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return atualizar(); // cancelou: o peão volta para a casa de origem
    }
    const uci = origem + destino + promocao;
    try {
      moverUci(jogo, uci); // mostra o lance na hora; o servidor confirma em seguida
    } catch {
      return atualizar();
    }
    visto = jogo.history().length;
    if (deveConferir() && !(await confirmarLance(uci))) {
      if (desmontado) return;
      montarPosicao(); // volta a peça para onde estava
      atualizar();
      if (estado.fim) mostrarFim();
      return;
    }
    ultimoDoComputador = null;
    esperando = 'jogador';
    atualizar();
    try {
      const novo = await enviar(`/api/partidas/${id}/lance`, { uci });
      if (desmontado) return;
      esperando = null;
      aplicarEstado(novo);
    } catch (erro) {
      if (desmontado) return;
      esperando = null;
      avisar(erro.message);
      await recarregar(); // volta ao que o servidor tem (ex.: o tempo tinha acabado)
      if (estado?.fim) mostrarFim();
      return;
    }
    await seguir();
  }

  // ---- Relógio ---------------------------------------------------------------------------

  // Tempo de uma cor agora: o que o servidor disse, menos o que passou desde a resposta
  function tempoDe(cor) {
    const r = estado.relogio;
    const ms = r[`${cor}_ms`];
    if (r.correndo !== cor || estado.fim) return ms;
    return ms - (performance.now() - recebidoEm);
  }

  function desenharRelogios() {
    const r = estado?.relogio;
    elRelogios.hidden = !r;
    if (!r) return;
    const cores = { jogador: estado.cor_jogador, computador: OUTRA_COR[estado.cor_jogador] };
    for (const [lado, cor] of Object.entries(cores)) {
      const el = elRelogios.querySelector(`[data-lado="${lado}"]`);
      const ms = tempoDe(cor);
      el.querySelector('.relogio-tempo').textContent = formatarTempo(ms);
      el.classList.toggle('relogio-ativo', r.correndo === cor && !estado.fim);
      el.classList.toggle('relogio-pouco', ms < POUCO_TEMPO_MS);
      el.querySelector('.relogio-nome').textContent = `${lado === 'jogador' ? 'Você' : 'Computador'} (${cor})`;
    }
    if (estado.fim) elNotaRelogio.textContent = '';
    else if (!r.correndo) elNotaRelogio.textContent = 'O relógio começa depois do primeiro lance de cada lado.';
    else elNotaRelogio.textContent = 'O relógio não para se você sair desta tela.';
  }

  // Quando o tempo do jogador chega a zero na tela, o servidor confirma (ele é quem decide)
  async function conferirTempo() {
    conferindoTempo = true;
    try {
      const novo = await obter(`/api/partidas/${id}`);
      if (desmontado) return;
      aplicarEstado(novo);
      if (novo.fim) {
        fecharModais();
        mostrarFim();
      }
    } catch { /* tenta de novo no próximo tique */ } finally {
      setTimeout(() => { conferindoTempo = false; }, 300);
    }
  }

  function tique() {
    if (!estado?.relogio || estado.fim) return;
    desenharRelogios();
    const minha = estado.cor_jogador;
    if (estado.relogio.correndo === minha && tempoDe(minha) <= 0 && !conferindoTempo && esperando !== 'jogador') {
      conferirTempo();
    }
  }

  // ---- Ajudas ------------------------------------------------------------------------------

  function ajudasDaPosicao() {
    const auto = estado.ajudas.automaticas || {};
    return {
      penduradas: pedidas.penduradas ?? auto.penduradas ?? null,
      ameaca: pedidas.ameaca ?? auto.ameaca ?? null,
      dica: pedidas.dica ?? null,
      aviso: pedidas.aviso ?? null,
    };
  }

  function formasDasAjudas(noFim) {
    if (!noFim || estado.fim || !estado.vez_do_jogador) return [];
    const { penduradas, ameaca, dica } = ajudasDaPosicao();
    const formas = [];
    for (const casa of penduradas || []) formas.push({ orig: casa, brush: 'red' });
    if (ameaca?.uci) formas.push({ orig: ameaca.uci.slice(0, 2), dest: ameaca.uci.slice(2, 4), brush: 'red' });
    if (dica?.uci) formas.push({ orig: dica.uci.slice(0, 2), dest: dica.uci.slice(2, 4), brush: 'green' });
    return formas;
  }

  function desenharAjudas(noFim) {
    const { ajudas } = estado;
    elAjudas.hidden = !ajudas.ativas || Boolean(estado.fim);
    if (elAjudas.hidden) return;
    const { config, restantes } = ajudas;
    const botoes = {
      dica: { mostrar: config.dicas !== 0, texto: `Dica${quantas(restantes.dicas)}`, esgotou: restantes.dicas === 0 },
      penduradas: { mostrar: config.penduradas === 'pedir', texto: 'Peças em perigo' },
      ameaca: { mostrar: config.ameaca === 'pedir', texto: 'Ameaça' },
      desfazer: { mostrar: config.desfazer !== 0 && !ajudas.desfazer_bloqueado, texto: `Desfazer${quantas(restantes.desfazer)}`,
        esgotou: !ajudas.pode_desfazer },
    };
    const ocupado = Boolean(esperando) || !estado.vez_do_jogador || !noFim;
    for (const [tipo, b] of Object.entries(botoes)) {
      const botao = elAjudas.querySelector(`[data-ajuda="${tipo}"]`);
      botao.hidden = !b.mostrar;
      botao.textContent = b.texto;
      botao.disabled = ocupado || Boolean(b.esgotou) || (tipo === 'desfazer' && ajudas.desfazer_bloqueado);
      botao.title = tipo === 'desfazer' && ajudas.desfazer_bloqueado ? 'Com relógio, não dá para desfazer lances.' : '';
    }

    const textos = [];
    if (noFim && estado.vez_do_jogador) {
      const { penduradas, ameaca, dica, aviso } = ajudasDaPosicao();
      if (aviso) textos.push({ classe: 'ajuda-perigo', texto: aviso });
      if (ameaca) textos.push({ classe: ameaca.uci ? 'ajuda-perigo' : 'ajuda-neutra', texto: ameaca.texto });
      if (penduradas?.length) {
        textos.push({ classe: 'ajuda-perigo', texto: `Peças suas em perigo (círculo vermelho): ${penduradas.join(', ')}.` });
      } else if (pedidas.penduradas) {
        textos.push({ classe: 'ajuda-neutra', texto: 'Nenhuma peça sua está em perigo agora.' });
      }
      if (dica) textos.push({ classe: 'ajuda-dica', texto: `Dica (seta verde): ${dica.texto}` });
    }
    if (ajudas.desfazer_bloqueado && config.desfazer !== 0) {
      textos.push({ classe: 'ajuda-neutra', texto: 'Com relógio, desfazer fica desligado.' });
    }
    elTextosAjuda.replaceChildren(...textos.map(({ classe, texto }) => {
      const li = document.createElement('li');
      li.className = classe;
      li.textContent = texto;
      return li;
    }));
  }

  async function pedirAjuda(tipo) {
    if (tipo === 'desfazer') return desfazer();
    esperando = 'ajuda';
    atualizar();
    try {
      const resposta = await enviar(`/api/partidas/${id}/ajuda/${tipo}`);
      if (desmontado) return;
      esperando = null;
      aplicarEstado(resposta.estado);
      if (tipo === 'penduradas') pedidas.penduradas = resposta.ajuda.casas;
      else pedidas[tipo] = resposta.ajuda;
    } catch (erro) {
      if (desmontado) return;
      esperando = null;
      avisar(erro.message);
    }
    atualizar();
  }

  async function desfazer() {
    esperando = 'ajuda';
    atualizar();
    try {
      const novo = await enviar(`/api/partidas/${id}/desfazer`);
      if (desmontado) return;
      esperando = null;
      ultimoDoComputador = null;
      aplicarEstado(novo);
      avisar('Lance desfeito. Pense de novo com calma.');
    } catch (erro) {
      if (desmontado) return;
      esperando = null;
      atualizar();
      avisar(erro.message);
    }
  }

  async function abrirEngrenagem() {
    const { config, padrao } = estado.ajudas;
    const form = document.createElement('form');
    form.className = 'ajustes';
    form.innerHTML = AJUSTES.map(({ chave, rotulo, opcoes }) => `
      <label class="ajuste">
        <span>${rotulo}</span>
        <select name="${chave}">
          ${opcoes.map(([valor, texto]) => `<option value="${valor}" ${valor === config[chave] ? 'selected' : ''}>${texto}${valor === padrao[chave] ? ' · padrão do nível' : ''}</option>`).join('')}
        </select>
      </label>`).join('') + (estado.relogio ? '<p class="campo-dica">Com relógio, desfazer fica desligado mesmo que esteja ligado aqui.</p>' : '');
    const escolha = await abrirModal({
      titulo: 'Ajustar as ajudas',
      texto: 'Comece pelo padrão do nível e mude o que quiser. Vale só para esta partida.',
      conteudo: form,
      botoes: [
        { texto: 'Salvar', valor: 'salvar' },
        { texto: 'Voltar ao padrão do nível', valor: 'padrao', classe: 'botao-secundario' },
        { texto: 'Cancelar', valor: null, classe: 'botao-texto' },
      ],
    });
    if (!escolha || desmontado) return;
    let novo = { ...padrao };
    if (escolha === 'salvar') {
      const dados = new FormData(form);
      novo = Object.fromEntries(AJUSTES.map(({ chave }) => {
        const valor = dados.get(chave);
        return [chave, ['dicas', 'desfazer'].includes(chave) ? Number(valor) : valor];
      }));
    }
    try {
      aplicarEstado(await enviar(`/api/partidas/${id}/ajudas`, novo));
      avisar('Ajudas ajustadas.');
    } catch (erro) {
      avisar(erro.message);
    }
  }

  // ---- Tela -----------------------------------------------------------------------------

  function textoStatus() {
    if (estado.fim) return { texto: `${estado.fim.titulo} (${estado.fim.motivo})`, classe: 'status-fim' };
    if (esperando === 'computador' || esperando === 'jogador') {
      return { texto: 'O computador está pensando…', classe: 'status-pensando' };
    }
    if (esperando === 'empate') return { texto: 'O computador está pensando na sua oferta de empate…', classe: 'status-pensando' };
    if (esperando === 'aviso') return { texto: 'Conferindo o seu lance…', classe: 'status-pensando' };
    if (esperando === 'ajuda') return { texto: 'Preparando a ajuda…', classe: 'status-pensando' };
    if (falhouComputador) return { texto: 'O computador não conseguiu jogar. Tente de novo.', classe: 'status-xeque' };
    if (!estado.vez_do_jogador) return { texto: 'Vez do computador.', classe: '' };
    const antes = ultimoDoComputador ? `O computador jogou ${sanParaPt(ultimoDoComputador.san)}. ` : '';
    if (jogo.inCheck()) return { texto: `${antes}Xeque! Proteja o seu rei.`, classe: 'status-xeque' };
    return { texto: `${antes}Sua vez.`, classe: '' };
  }

  function atualizar() {
    if (!estado) return;
    const lances = jogo.history({ verbose: true });
    visto = Math.min(visto, lances.length);
    const noFim = visto === lances.length;
    const fen = visto === 0 ? estado.fen_inicial : lances[visto - 1].after;
    const posicao = noFim ? jogo : new Chess(fen);
    const vez = posicao.turn();
    const minhaCor = COR_LETRA[estado.cor_jogador];
    const podeMover = noFim && !estado.fim && !esperando && !falhouComputador && jogo.turn() === minhaCor;

    cg.set({
      fen,
      turnColor: COR_CG[vez],
      lastMove: visto > 0 ? [lances[visto - 1].from, lances[visto - 1].to] : undefined,
      check: posicao.inCheck() ? COR_CG[vez] : false,
      movable: {
        color: podeMover ? COR_CG[minhaCor] : undefined,
        dests: podeMover ? calcularDestinos(jogo) : new Map(),
      },
    });
    cg.setAutoShapes(formasDasAjudas(noFim && !esperando));

    if (noFim || esperando === 'computador') {
      const { texto, classe } = textoStatus();
      elStatus.textContent = texto;
      elStatus.className = 'status' + (classe ? ` ${classe}` : '');
    } else {
      elStatus.textContent = `Vendo o lance ${visto} de ${lances.length}. Vá até o último lance (→ ou ⏭) para continuar jogando.`;
      elStatus.className = 'status status-historico';
    }
    elTentar.hidden = !falhouComputador;
    elAcoesJogo.hidden = Boolean(estado.fim);
    elAcoesFim.hidden = !estado.fim;
    for (const botao of elAcoesJogo.querySelectorAll('[data-acao="empate"], [data-acao="desistir"]')) {
      botao.disabled = Boolean(esperando);
    }
    desenharRelogios();
    desenharAjudas(noFim);
    desenharLances(elLances, lances.map((l) => l.san), visto, estado.fim?.resultado, { fenInicial: estado.fen_inicial });
  }

  function irPara(alvo) {
    visto = novoVisto(alvo, visto, jogo.history().length);
    atualizar();
  }

  // ---- Fim de jogo, empate e desistência -----------------------------------------------

  async function mostrarFim() {
    if (desmontado || haModalAberto()) return;
    const { fim, nivel } = estado;
    const total = Math.ceil(estado.lances.length / 2);
    const escolha = await abrirModal({
      titulo: fim.titulo,
      texto: fim.texto,
      detalhe: `Nível ${nivel.numero} · ${nivel.nome} · ${total} ${total === 1 ? 'lance' : 'lances'} · ${fim.resultado.replace('1/2-1/2', '½-½')}`
        + (estado.relogio ? ` · ${estado.relogio.texto}` : ''),
      botoes: [
        { texto: 'Nova partida', valor: 'nova' },
        { texto: 'Revanche', valor: 'revanche', classe: 'botao-secundario' },
        { texto: 'Revisar', valor: 'revisar', classe: 'botao-secundario' },
        { texto: 'Ver o tabuleiro', valor: null, classe: 'botao-texto' },
      ],
    });
    if (escolha === 'nova') location.hash = '#/nova-partida';
    if (escolha === 'revanche') revanche();
    if (escolha === 'revisar') location.hash = `#/revisar?id=${id}`;
  }

  async function revanche() {
    try {
      const nova = await enviar('/api/partidas', {
        nivel: estado.nivel.numero,
        cor: OUTRA_COR[estado.cor_jogador],
        modo: estado.modo,
        relogio: estado.relogio?.texto ?? null,
        lembrar: false,
      });
      location.hash = `#/partida?id=${nova.id}`;
    } catch (erro) {
      avisar(erro.message);
    }
  }

  async function oferecerEmpate() {
    esperando = 'empate';
    atualizar();
    try {
      const resposta = await enviar(`/api/partidas/${id}/empate`);
      if (desmontado) return;
      esperando = null;
      aplicarEstado(resposta.estado);
      if (resposta.aceito || resposta.estado.fim) mostrarFim();
      else avisar(resposta.mensagem, 5000);
    } catch (erro) {
      if (desmontado) return;
      esperando = null;
      atualizar();
      avisar(erro.message);
    }
  }

  async function desistir() {
    const certeza = await abrirModal({
      titulo: 'Desistir da partida?',
      texto: 'A partida termina agora e conta como derrota.',
      botoes: [
        { texto: 'Continuar jogando', valor: false },
        { texto: 'Desistir', valor: true, classe: 'botao-secundario botao-perigo' },
      ],
    });
    if (!certeza || desmontado) return;
    try {
      aplicarEstado(await enviar(`/api/partidas/${id}/desistir`));
      mostrarFim();
    } catch (erro) {
      avisar(erro.message);
      await recarregar();
      if (estado?.fim) mostrarFim();
    }
  }

  // ---- Eventos -------------------------------------------------------------------------

  raiz.querySelector('.navegacao').addEventListener('click', (evento) => {
    const botao = evento.target.closest('button[data-ir]');
    if (botao) irPara(botao.dataset.ir);
  });
  elLances.addEventListener('click', (evento) => {
    const botao = evento.target.closest('button[data-ply]');
    if (botao) irPara(botao.dataset.ply);
  });
  elTentar.addEventListener('click', () => vezDoComputador());
  elAjudas.addEventListener('click', (evento) => {
    const tipo = evento.target.closest('button[data-ajuda]')?.dataset.ajuda;
    if (tipo && estado) pedirAjuda(tipo);
  });
  raiz.querySelector('.painel').addEventListener('click', (evento) => {
    const acao = evento.target.closest('button[data-acao]')?.dataset.acao;
    if (!acao || !estado) return;
    if (acao === 'girar') cg.toggleOrientation();
    if (acao === 'empate') oferecerEmpate();
    if (acao === 'desistir') desistir();
    if (acao === 'revanche') revanche();
    if (acao === 'revisar') location.hash = `#/revisar?id=${id}`;
    if (acao === 'ver-resultado') mostrarFim();
    if (acao === 'engrenagem') abrirEngrenagem();
  });

  function aoTeclar(evento) {
    const alvo = escolhendoPromocao || haModalAberto() ? null : teclaDeNavegacao(evento);
    if (alvo) {
      evento.preventDefault();
      irPara(alvo);
    }
  }
  const aoRedimensionar = () => document.body.dispatchEvent(new Event('chessground.resize'));

  document.addEventListener('keydown', aoTeclar);
  window.addEventListener('resize', aoRedimensionar);
  const relogio = setInterval(tique, 100);
  carregar();

  return () => {
    desmontado = true;
    clearInterval(relogio);
    document.removeEventListener('keydown', aoTeclar);
    window.removeEventListener('resize', aoRedimensionar);
    cg.destroy();
  };
}
