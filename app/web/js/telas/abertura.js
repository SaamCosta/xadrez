// Tela de treino de uma abertura (4.3): #/abertura?id=italiana&modo=aprender|praticar, ou #/abertura?modo=revisao
// (todas as aberturas) / #/abertura?id=italiana&modo=revisao.
// - Aprender: escolha uma linha e ande lance a lance (◀ ▶, ← →); cada lance mostra a ideia.
// - Praticar: o servidor sorteia a linha e responde aos seus lances; a tela só conhece os lances já
//   jogados. Lance fora do repertório: a peça volta, o app mostra o lance esperado e por quê, e você
//   joga de novo. "Não lembro" mostra o lance (conta como erro). No fim, "Jogar a partir daqui".
// - Revisão: as posições cuja data chegou, uma por vez.
// Subfase 5.2: "Perguntar ao professor" sobre a posição do tabuleiro: no Aprender a qualquer momento; no
// Praticar, só no fim da linha; na Revisão, depois de responder a posição (sem entregar o lance esperado).
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar, obter } from '../api.js';
import {
  rotuloLance, textoDaLinha, textoFimPratica, textoRevisao, textoSituacao, ucidoLance,
} from '../aberturas-comum.js';
import { criarChatTreino } from '../componentes/chat-professor.js';
import { abrirModal } from '../componentes/modal.js';
import { textoEstrelas, textoParaHtml } from '../licoes-comum.js';
import { sanParaPt } from '../notacao.js';
import { escaparHtml } from '../revisao-comum.js';
import { COR_CG, calcularDestinos, desenharLances, marcarLanceAtual, teclaDeNavegacao } from '../tabuleiro-comum.js';

const COR_LETRA = { brancas: 'w', pretas: 'b' };
const FEN_INICIAL = 'rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1';
const VOLTA_MS = 800;     // tempo que um lance errado fica no tabuleiro antes de voltar
const RESPOSTA_MS = 550;  // pausa antes da resposta do adversário
const esperar = (ms) => new Promise((resolver) => { setTimeout(resolver, ms); });

function deUci(uci) {
  return [uci.slice(0, 2), uci.slice(2, 4)];
}

export function montar(raiz, parametros) {
  const aberturaId = parametros.get('id');
  const modo = ['aprender', 'praticar', 'revisao'].includes(parametros.get('modo')) ? parametros.get('modo') : 'aprender';
  raiz.innerHTML = `
    <section class="partida tela-licao tela-abertura">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel painel-licao">
        <div class="licao-cabecalho">
          <p class="licao-modulo"></p>
          <h2 class="painel-titulo">Carregando…</h2>
          <p class="licao-passo-numero"></p>
        </div>
        <div class="linhas-escolha" hidden></div>
        <div class="navegacao" hidden>
          <button type="button" data-ir="inicio" title="Início (Home)" aria-label="Ir para o início">⏮</button>
          <button type="button" data-ir="anterior" title="Lance anterior (←)" aria-label="Lance anterior">◀</button>
          <button type="button" data-ir="proximo" title="Próximo lance (→)" aria-label="Próximo lance">▶</button>
          <button type="button" data-ir="fim" title="Último lance (End)" aria-label="Ir para o último lance">⏭</button>
        </div>
        <p class="status" aria-live="polite"></p>
        <div class="retorno" aria-live="polite"></div>
        <ol class="lances lances-abertura" aria-label="Lances"></ol>
        <div class="acoes acoes-licao"></div>
        <div class="chat-lugar"></div>
        <p class="licao-rodape"><a class="botao-texto" href="#/aberturas">Voltar às aberturas</a></p>
      </aside>
    </section>`;

  const $ = (s) => raiz.querySelector(s);
  const elTabuleiro = $('.tabuleiro');
  const el = {
    sub: $('.licao-modulo'), titulo: $('.painel-titulo'), numero: $('.licao-passo-numero'),
    escolha: $('.linhas-escolha'), status: $('.status'), retorno: $('.retorno'), lances: $('.lances'),
    navegacao: $('.navegacao'), acoes: $('.acoes-licao'),
  };

  let desmontado = false;
  let ocupado = false;
  let detalhe = null;    // Aprender: a abertura inteira
  let linha = null;      // Aprender: a linha escolhida
  let visto = 0;         // Aprender: quantos lances da linha estão no tabuleiro
  let estado = null;     // Praticar/Revisão: o estado da sessão no servidor
  let lances = [];       // Praticar/Revisão: os lances já no tabuleiro ({san, uci, fen, de, ideia})
  let corJogador = 'brancas';
  let fenMostrada = null; // a posição do tabuleiro (para o chat)
  const chat = criarChatTreino(raiz.querySelector('.chat-lugar'), {
    tipo: 'abertura',
    contexto: () => {
      if (!fenMostrada) return null;
      if (modo === 'aprender') {
        return detalhe ? { fen: fenMostrada, abertura: aberturaId, titulo: 'Sobre a posição do tabuleiro (use ← → para andar pela linha).' } : null;
      }
      if (!estado) return null;
      const livre = estado.terminou || (estado.modo === 'revisao' && estado.revisao.resolvido);
      return { fen: fenMostrada, sessao: estado.sessao, titulo: 'Sobre a posição do tabuleiro.',
        bloqueio: livre ? null : (estado.modo === 'revisao' ? 'Responda esta posição primeiro: depois, o professor explica.'
          : 'Termine a linha primeiro: durante o treino, o professor não ajuda (seria entregar o lance).') };
    },
  });

  const cg = Chessground(elTabuleiro, {
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 250 },
    premovable: { enabled: false },
    drawable: { enabled: true },
    movable: { free: false, showDests: true, events: { after: aoMover } },
  });

  // ---- Desenho comum ------------------------------------------------------------------------------

  function tabuleiro(fen, { ultimo, mover = false, setas = [] } = {}) {
    const posicao = new Chess(fen);
    fenMostrada = fen;
    cg.set({
      fen,
      turnColor: COR_CG[posicao.turn()],
      lastMove: ultimo,
      check: posicao.inCheck() ? COR_CG[posicao.turn()] : false,
      movable: { color: mover ? COR_CG[COR_LETRA[corJogador]] : undefined, dests: mover ? calcularDestinos(posicao) : new Map() },
    });
    cg.setAutoShapes(setas);
    chat.atualizar();
  }

  function status(texto, classe = '') {
    el.status.textContent = texto;
    el.status.className = `status ${classe}`.trim();
  }

  function retorno(partes) {
    el.retorno.innerHTML = partes.filter(Boolean).join('');
  }

  // Um lance com a explicação: "3. Bc4 — Mira f7." (`dono`: "Seu lance", "Resposta"…)
  function blocoLance(ply, lance, dono, classe = 'comentario-motivo') {
    const fraco = lance.duvidoso ? ' <span class="selo-classe lance-erro" title="Um lance fraco que aparece muito: saiba como castigar.">lance fraco</span>' : '';
    return `<p class="${classe}"><small>${dono}</small> <strong>${rotuloLance(ply, lance.san)}</strong>${fraco}<br>${escaparHtml(lance.ideia)}</p>`;
  }

  function acoes(html) {
    el.acoes.innerHTML = html;
    chat.atualizar();
  }

  function orientar(cor) {
    corJogador = cor;
    cg.set({ orientation: COR_CG[COR_LETRA[cor]] });
  }

  // ---- Aprender -------------------------------------------------------------------------------------

  // A escolha da linha: uma lista compacta (✓ nas já vistas) e o resumo da escolhida
  function htmlEscolha() {
    const opcoes = detalhe.linhas_detalhe.map((l) => `<option value="${l.indice}" ${linha && l.indice === linha.indice ? 'selected' : ''}>${l.vista ? '✓ ' : ''}${escaparHtml(l.nome)}</option>`).join('');
    const vistas = detalhe.linhas_detalhe.filter((l) => l.vista).length;
    return `<label class="linha-rotulo"><span>Linha (${vistas} de ${detalhe.linhas_detalhe.length} vistas)</span><select data-escolha>${opcoes}</select></label>
      <p class="linha-resumo">${escaparHtml(linha?.resumo || '')}</p>`;
  }

  function desenharAprender() {
    const total = linha.lances.length;
    const atual = visto ? linha.lances[visto - 1] : null;
    tabuleiro(atual ? atual.fen : FEN_INICIAL, { ultimo: atual ? deUci(atual.uci) : undefined });
    marcarLanceAtual(el.lances, visto, total);
    el.numero.textContent = `${linha.nome} · lance ${visto} de ${total}`;
    if (!atual) {
      status('Aperte ▶ (ou a seta →) para ver o primeiro lance.');
      retorno([`<div class="passo-texto">${textoParaHtml(detalhe.plano)}</div>`]);
    } else {
      status(visto === total ? 'Fim da linha.' : '');
      retorno([
        blocoLance(visto - 1, atual, atual.de === 'jogador' ? 'Seu lance' : 'O adversário'),
        visto === total ? `<p class="comentario-ok">Você viu a linha toda. Agora pratique: jogue os lances sem olhar.</p>` : '',
      ]);
    }
    if (visto === total && !linha.vista) {
      linha.vista = true;
      enviar(`/api/aberturas/${encodeURIComponent(aberturaId)}/linhas/${linha.indice}/vista`).then(() => {
        if (!desmontado) el.escolha.innerHTML = htmlEscolha();
      }).catch((erro) => avisar(erro.message));
    }
    acoes(`
      <a class="botao" href="#/abertura?id=${encodeURIComponent(aberturaId)}&modo=praticar&linha=${linha.indice}">Praticar esta linha</a>
      ${visto === total ? '<button type="button" class="botao botao-secundario" data-acao="jogar">Jogar a partir daqui</button>' : ''}`);
  }

  function escolherLinha(indice) {
    linha = detalhe.linhas_detalhe[indice];
    visto = 0;
    el.escolha.innerHTML = htmlEscolha();
    desenharLances(el.lances, linha.lances.map((l) => l.san), 0, null, { fenInicial: FEN_INICIAL });
    desenharAprender();
  }

  function irPara(alvo) {
    if (modo !== 'aprender' || !linha) return;
    const total = linha.lances.length;
    const novo = { inicio: 0, anterior: visto - 1, proximo: visto + 1, fim: total }[alvo] ?? Number(alvo);
    visto = Math.max(0, Math.min(total, novo));
    desenharAprender();
  }

  async function iniciarAprender() {
    detalhe = await obter(`/api/aberturas/${encodeURIComponent(aberturaId)}`);
    if (desmontado) return;
    orientar(detalhe.cor);
    el.sub.textContent = `Aprender · você joga com as ${detalhe.cor}`;
    el.titulo.textContent = detalhe.titulo;
    el.escolha.hidden = false;
    el.navegacao.hidden = false;
    const primeira = detalhe.linhas_detalhe.find((l) => !l.vista) || detalhe.linhas_detalhe[0];
    escolherLinha(primeira.indice);
  }

  // ---- Praticar e Revisão --------------------------------------------------------------------------

  const vezDoJogador = () => estado && !estado.terminou && new Chess(estado.fen).turn() === COR_LETRA[corJogador]
    && !(estado.modo === 'revisao' && estado.revisao.resolvido);

  function desenharSessao({ setas = [] } = {}) {
    const ultimo = lances.at(-1);
    tabuleiro(estado.fen, { ultimo: ultimo ? deUci(ultimo.uci) : undefined, mover: vezDoJogador() && !ocupado, setas });
    desenharLances(el.lances, lances.map((l) => l.san), lances.length, null, { fenInicial: FEN_INICIAL });
    if (estado.modo === 'praticar') {
      el.numero.textContent = `Lance ${Math.min(estado.progresso.feitos + 1, estado.progresso.total)} de ${estado.progresso.total} desta linha · erros: ${estado.erros}`;
    } else {
      el.numero.textContent = `Posição ${estado.revisao.indice + 1} de ${estado.revisao.total} · erros: ${estado.erros}`;
    }
  }

  function textoDaVez() {
    return estado.modo === 'revisao' ? 'Qual é o lance do repertório nesta posição?' : `Sua vez: jogue o lance do repertório com as ${corJogador}.`;
  }

  function botoesDaVez() {
    acoes('<button type="button" class="botao botao-secundario" data-acao="revelar" title="Mostra o lance do repertório. Conta como erro.">Não lembro</button>');
  }

  function aplicarEstado(novo) {
    estado = novo;
    lances = novo.lances.slice();
    orientar(novo.abertura.cor);
    el.titulo.textContent = novo.abertura.titulo;
  }

  async function iniciarSessao() {
    let novo;
    try {
      if (modo === 'praticar') {
        const corpo = parametros.has('linha') ? { linha: Number(parametros.get('linha')) } : {};
        novo = await enviar(`/api/aberturas/${encodeURIComponent(aberturaId)}/praticar`, corpo);
      } else {
        novo = await enviar('/api/aberturas/revisao', aberturaId ? { abertura: aberturaId } : {});
      }
    } catch (erro) {
      if (desmontado) return;
      el.titulo.textContent = 'Não foi possível começar';
      status(erro.message, 'status-xeque');
      return;
    }
    if (desmontado) return;
    if (novo.vazia) {
      el.titulo.textContent = 'Revisão';
      status(textoRevisao(novo.revisao));
      acoes('<a class="botao" href="#/aberturas">Voltar às aberturas</a>');
      return;
    }
    aplicarEstado(novo);
    el.sub.textContent = modo === 'praticar' ? `Praticar · você joga com as ${novo.abertura.cor}` : 'Revisão das posições';
    const ultimo = lances.at(-1);
    retorno([novo.aviso ? `<p class="comentario-alerta">${escaparHtml(novo.aviso)}</p>` : '',
      novo.continuando ? '<p class="comentario-suave">Continuando de onde você parou.</p>' : '',
      ultimo && modo === 'praticar' ? blocoLance(lances.length - 1, ultimo, 'O adversário') : '',
      modo === 'praticar' && !novo.continuando ? '<p class="comentario-suave">O computador escolhe uma das variações do repertório. Jogue os seus lances sem olhar as explicações.</p>' : '']);
    status(textoDaVez());
    botoesDaVez();
    desenharSessao();
  }

  async function aoMover(origem, destino) {
    if (!vezDoJogador() || ocupado) return;
    const posicao = new Chess(estado.fen);
    const uci = ucidoLance(origem, destino, posicao.get(origem));
    ocupado = true;
    status('Conferindo…', 'status-pensando');
    let r;
    try {
      r = await enviar(`/api/aberturas/sessoes/${estado.sessao}/lance`, { uci });
    } catch (erro) {
      ocupado = false;
      if (desmontado) return;
      avisar(erro.message);
      status(textoDaVez());
      return desenharSessao();
    }
    if (desmontado) return;
    if (!r.certo) return foraDoRepertorio(r);
    estado = r.estado;
    lances.push(r.lance);
    const plyJogador = lances.length - 1;
    const partes = [blocoLance(plyJogador, r.lance, r.de_primeira ? 'Certo!' : 'Agora sim', r.de_primeira ? 'comentario-ok' : 'comentario-motivo')];
    const situacao = textoSituacao(r.situacao, hojeIso());
    if (situacao) partes.push(`<p class="comentario-suave">${situacao}</p>`);
    retorno(partes);
    tabuleiro(r.lance.fen, { ultimo: deUci(r.lance.uci) });
    desenharLances(el.lances, lances.map((l) => l.san), lances.length, null, { fenInicial: FEN_INICIAL });
    for (const resposta of r.respostas) {
      status('O adversário está respondendo…');
      await esperar(RESPOSTA_MS);
      if (desmontado) return;
      lances.push(resposta);
      partes.push(blocoLance(lances.length - 1, resposta, 'O adversário respondeu'));
      retorno(partes);
      tabuleiro(resposta.fen, { ultimo: deUci(resposta.uci) });
    }
    ocupado = false;
    if (r.fim) return fimDaPratica(r.fim, partes);
    if (estado.modo === 'revisao') {
      status(r.de_primeira ? 'Lembrou!' : 'Esse é o lance.', 'status-fim');
      acoes(`<button type="button" class="botao" data-acao="avancar">${estado.revisao.indice + 1 < estado.revisao.total ? 'Próxima posição' : 'Terminar a revisão'}</button>`);
    } else {
      status(textoDaVez());
      botoesDaVez();
    }
    desenharSessao();
  }

  function hojeIso() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }

  async function foraDoRepertorio(r) {
    estado = r.estado;
    const ply = lances.length;
    const esperado = r.esperado;
    // Mostra o lance tentado, depois a peça volta e a seta mostra o do repertório
    const tentativa = new Chess(estado.fen);
    try {
      tentativa.move({ from: r.uci.slice(0, 2), to: r.uci.slice(2, 4), promotion: r.uci[4] });
      tabuleiro(tentativa.fen(), { ultimo: deUci(r.uci) });
    } catch { /* lance já conferido pelo servidor */ }
    status('Esse não é o lance do repertório.', 'status-xeque');
    const explicacao = r.retorno ? `<p class="comentario-alerta">${escaparHtml(r.retorno)}</p>`
      : `<p class="comentario-alerta"><strong>${sanParaPt(r.san)}</strong> não é o lance do repertório.</p>`;
    retorno([explicacao,
      `<p class="comentario-motivo"><small>O repertório joga</small> <strong>${rotuloLance(ply, esperado.san)}</strong> (seta verde)<br>${escaparHtml(esperado.ideia)}</p>`,
      `<p class="comentario-suave">${r.primeira ? 'Conta como um erro nesta posição: ela volta amanhã na revisão. ' : ''}Jogue o lance do repertório para continuar.</p>`]);
    await esperar(VOLTA_MS);
    if (desmontado) return;
    ocupado = false;
    status(textoDaVez());
    desenharSessao({ setas: [{ orig: esperado.uci.slice(0, 2), dest: esperado.uci.slice(2, 4), brush: 'green' }] });
  }

  async function revelar() {
    if (!vezDoJogador() || ocupado) return;
    try {
      const r = await enviar(`/api/aberturas/sessoes/${estado.sessao}/revelar`);
      if (desmontado) return;
      estado = r.estado;
      const e = r.esperado;
      retorno([`<p class="comentario-motivo"><small>O repertório joga</small> <strong>${rotuloLance(lances.length, e.san)}</strong> (seta verde)<br>${escaparHtml(e.ideia)}</p>`,
        '<p class="comentario-suave">Conta como erro nesta posição. Jogue o lance para continuar.</p>']);
      desenharSessao({ setas: [{ orig: e.uci.slice(0, 2), dest: e.uci.slice(2, 4), brush: 'green' }] });
    } catch (erro) {
      avisar(erro.message);
    }
  }

  let fimPratica = null;
  function fimDaPratica(fim, partes) {
    fimPratica = fim;
    status(textoFimPratica(fim), fim.erros ? 'status-historico' : 'status-fim');
    const a = fim.abertura;
    el.numero.textContent = `Linha: ${fim.linha.nome}`;
    retorno([
      ...partes.slice(-2),
      `<div class="licao-fim">
        <h3>${escaparHtml(fim.linha.nome)}</h3>
        <p>${escaparHtml(fim.linha.resumo)}</p>
        <p class="comentario-linha">${escaparHtml(fim.lances_pt)}</p>
        <p><span class="licao-estrelas">${textoEstrelas(a.estrelas)}</span> ${a.praticadas} de ${a.linhas} linhas praticadas${a.sem_erro ? ` (${a.sem_erro} sem erro)` : ''}</p>
        ${fim.para_amanha ? `<p class="comentario-suave">${fim.para_amanha === 1 ? '1 posição volta' : `${fim.para_amanha} posições voltam`} amanhã na revisão.</p>` : ''}
      </div>`]);
    acoes(`
      <button type="button" class="botao" data-acao="outra">Praticar outra linha</button>
      <button type="button" class="botao botao-secundario" data-acao="jogar">Jogar a partir daqui</button>`);
    desenharSessao();
  }

  async function avancarRevisao() {
    try {
      const r = await enviar(`/api/aberturas/sessoes/${estado.sessao}/avancar`);
      if (desmontado) return;
      if (r.fim) {
        estado = r.estado;
        status(r.fim.erros ? `Revisão terminada: ${r.fim.acertos} de ${r.fim.posicoes} de primeira.` : 'Revisão terminada, sem nenhum erro!', 'status-fim');
        retorno([`<p class="comentario-suave">${textoRevisao(r.fim.revisao)}</p>`]);
        acoes('<a class="botao" href="#/aberturas">Voltar às aberturas</a>');
        return desenharSessao();
      }
      aplicarEstado(r.estado);
      retorno([]);
      status(textoDaVez());
      botoesDaVez();
      desenharSessao();
    } catch (erro) {
      avisar(erro.message);
    }
  }

  // ---- Jogar a partir daqui ------------------------------------------------------------------------

  let niveis = null;
  async function jogarDaqui() {
    const fen = modo === 'aprender' ? linha.lances.at(-1).fen : fimPratica.fen;
    const cor = modo === 'aprender' ? detalhe.cor : estado.abertura.cor;
    try {
      niveis ??= await obter('/api/niveis');
    } catch (erro) {
      avisar(erro.message);
      return;
    }
    if (desmontado) return;
    const ultima = niveis.ultima_escolha || {};
    const form = document.createElement('form');
    form.className = 'ajustes';
    const opcoes = (lista, atual) => lista.map(([valor, texto]) => `<option value="${valor}" ${String(valor) === String(atual) ? 'selected' : ''}>${texto}</option>`).join('');
    form.innerHTML = `
      <label class="ajuste"><span>Contra qual nível?</span>
        <select name="nivel">${opcoes(niveis.niveis.map((n) => [n.numero, `${n.numero} · ${n.nome} (${n.elo})`]), ultima.nivel || 3)}</select></label>
      <label class="ajuste"><span>Modo</span>
        <select name="modo">${opcoes([['treino', 'Treino (com ajudas)'], ['livre', 'Livre (sem ajudas)']], ultima.modo || 'treino')}</select></label>
      <label class="ajuste"><span>Relógio</span>
        <select name="relogio">${opcoes([['', 'Sem relógio'], ...niveis.relogios.map((r) => [r, r])], '')}</select></label>`;
    const escolha = await abrirModal({
      titulo: 'Jogar a partir daqui',
      texto: `Uma partida nova começa no fim desta linha (${textoDaLinha((modo === 'aprender' ? linha.lances : lances).map((l) => l.san))}), com você de ${cor}.`,
      conteudo: form,
      botoes: [{ texto: 'Começar', valor: true }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }],
    });
    if (!escolha || desmontado) return;
    const dados = new FormData(form);
    try {
      const nova = await enviar('/api/partidas', {
        nivel: Number(dados.get('nivel')), cor, modo: dados.get('modo'), relogio: dados.get('relogio') || null,
        fen, lembrar: false,
      });
      location.hash = `#/partida?id=${nova.id}`;
    } catch (erro) {
      avisar(erro.message);
    }
  }

  // ---- Eventos ---------------------------------------------------------------------------------------

  raiz.querySelector('.painel-licao').addEventListener('click', (e) => {
    const ir = e.target.closest('button[data-ir]');
    if (ir) return irPara(ir.dataset.ir);
    const lance = e.target.closest('button[data-ply]');
    if (lance && modo === 'aprender') return irPara(lance.dataset.ply);
    const acao = e.target.closest('[data-acao]')?.dataset.acao;
    if (acao === 'revelar') revelar();
    if (acao === 'avancar') avancarRevisao();
    if (acao === 'jogar') jogarDaqui();
    if (acao === 'outra') {
      // Mesma rota com outro "sorteio": recarrega a tela sem o parâmetro da linha
      const destino = `#/abertura?id=${encodeURIComponent(aberturaId)}&modo=praticar`;
      if (location.hash === destino) {
        retorno([]);
        iniciarSessao();
      } else {
        location.hash = destino;
      }
    }
  });

  raiz.querySelector('.painel-licao').addEventListener('change', (e) => {
    if (e.target.matches('select[data-escolha]')) {
      escolherLinha(Number(e.target.value));
      e.target.blur(); // as setas do teclado voltam a andar pelos lances
    }
  });

  function aoTeclar(evento) {
    if (modo !== 'aprender') return;
    const alvo = teclaDeNavegacao(evento);
    if (alvo) {
      evento.preventDefault();
      irPara(alvo);
    }
  }
  const aoRedimensionar = () => document.body.dispatchEvent(new Event('chessground.resize'));
  document.addEventListener('keydown', aoTeclar);
  window.addEventListener('resize', aoRedimensionar);

  if (modo === 'aprender') {
    iniciarAprender().catch((erro) => {
      if (desmontado) return;
      el.titulo.textContent = 'Não foi possível abrir';
      status(erro.message, 'status-xeque');
    });
  } else {
    iniciarSessao();
  }

  return () => {
    desmontado = true;
    document.removeEventListener('keydown', aoTeclar);
    window.removeEventListener('resize', aoRedimensionar);
    cg.destroy();
  };
}
