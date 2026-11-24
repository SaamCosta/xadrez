// Tela de uma lição (4.1): #/licao?id=m1-valor-das-pecas. Os passos vêm do servidor sem as respostas;
// cada lance e cada escolha vai para o servidor conferir (lance errado: o retorno aparece e a peça volta).
// Tipos de passo: texto, demonstracao (lances com comentários, ◀ ▶), exercicio (achar o lance, com dica
// em degraus), jogar_ate (contra o computador até cumprir o objetivo), quiz (múltipla escolha) e
// puzzle (4.2: alguns puzzles do banco, pelo tema da lição; sem o banco baixado, só um aviso).
// No fim: as estrelas, a próxima lição e "Refazer".
// Subfase 5.2: "Perguntar ao professor" sobre a posição do tabuleiro, nos passos sem nada a resolver
// (texto, demonstração) e nos já resolvidos; durante um exercício o chat fica fechado (não entrega a resposta).
// Subfase 8.4: as lições dos professores (#/licao?id=prof:<id>) usam a mesma tela, sem módulo nem próxima lição.
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar } from '../api.js';
import { criarChatTreino } from '../componentes/chat-professor.js';
import { escolherPromocao } from '../componentes/promocao.js';
import {
  REGRA_ESTRELAS, cabecalhoDaLicao, comArtigo, frasePorEstrelas, marcas, porcentagemDoPasso, textoContagem, textoEstrelas,
  textoCurto, textoFalhas, textoObjetivo, textoParaHtml, voltarDaLicao,
} from '../licoes-comum.js';
import { sanParaPt } from '../notacao.js';
import { escaparHtml } from '../revisao-comum.js';
import { COR_CG, calcularDestinos } from '../tabuleiro-comum.js';

const COR_LETRA = { brancas: 'w', pretas: 'b' };
const VOLTA_MS = 900;      // tempo que um lance errado fica no tabuleiro antes de voltar
const RESPOSTA_MS = 450;   // pausa antes de mostrar a resposta do adversário
const TITULOS = {
  texto: '', demonstracao: 'Veja', exercicio: 'Sua vez', jogar_ate: 'Jogue contra o computador', quiz: 'Pergunta',
  puzzle: 'Puzzles do banco',
};
const TABULEIRO_VAZIO = '8/8/8/8/8/8/8/8';
const ADVERSARIO_MS = 600; // pausa antes de animar o lance do adversário que abre um puzzle

const esperar = (ms) => new Promise((resolver) => { setTimeout(resolver, ms); });

function moverUci(jogo, uci) {
  return jogo.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
}

export function montar(raiz, parametros) {
  const licaoId = parametros.get('id') || '';
  raiz.innerHTML = `
    <section class="partida tela-licao">
      <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      <aside class="painel painel-licao">
        <div class="licao-cabecalho">
          <p class="licao-modulo"></p>
          <h2 class="painel-titulo">Carregando a lição…</h2>
          <div class="licao-progresso" role="progressbar" aria-valuemin="0" aria-valuemax="100"><span></span></div>
          <p class="licao-passo-numero"></p>
        </div>
        <div class="passo">
          <h3 class="passo-titulo" hidden></h3>
          <div class="passo-texto"></div>
          <p class="jogo-objetivo" hidden></p>
          <p class="passo-pergunta" hidden></p>
          <div class="quiz-opcoes" hidden></div>
          <div class="demo" hidden>
            <p class="demo-comentario"></p>
            <div class="demo-controles">
              <button type="button" class="botao botao-secundario" data-demo="inicio" title="Voltar ao começo">⏮</button>
              <button type="button" class="botao botao-secundario" data-demo="anterior" title="Lance anterior (←)">◀</button>
              <button type="button" class="botao" data-demo="proximo" title="Próximo lance (→)">Próximo lance ▶</button>
            </div>
          </div>
          <div class="retorno" aria-live="polite"></div>
        </div>
        <div class="licao-fim" hidden></div>
        <div class="acoes acoes-licao">
          <button type="button" class="botao botao-secundario" data-acao="dica" hidden>Dica</button>
          <button type="button" class="botao botao-secundario" data-acao="reiniciar" hidden>Tentar de novo</button>
          <button type="button" class="botao botao-secundario" data-acao="pular" hidden title="As falhas já contaram. Você pode refazer a lição depois.">Pular este passo</button>
          <button type="button" class="botao" data-acao="continuar" disabled>Continuar</button>
        </div>
        <div class="chat-lugar"></div>
        <p class="licao-rodape"><a class="botao-texto licao-voltar" href="#/aprender">Voltar à trilha</a> · <button type="button" class="botao-texto" data-acao="recomecar">Recomeçar a lição</button></p>
      </aside>
    </section>`;

  const $ = (seletor) => raiz.querySelector(seletor);
  const elTabuleiro = $('.tabuleiro');
  const el = {
    modulo: $('.licao-modulo'), titulo: $('.painel-titulo'), barra: $('.licao-progresso span'),
    barraCaixa: $('.licao-progresso'), numero: $('.licao-passo-numero'), passo: $('.passo'),
    passoTitulo: $('.passo-titulo'), texto: $('.passo-texto'), objetivo: $('.jogo-objetivo'),
    pergunta: $('.passo-pergunta'), opcoes: $('.quiz-opcoes'), demo: $('.demo'),
    demoComentario: $('.demo-comentario'), retorno: $('.retorno'), fim: $('.licao-fim'),
    acoes: $('.acoes-licao'), rodape: $('.licao-rodape'),
  };
  const botoes = Object.fromEntries([...raiz.querySelectorAll('[data-acao]')].map((b) => [b.dataset.acao, b]));

  let dados = null;     // resposta de /abrir (a lição com os passos públicos)
  let estado = null;    // o estado da sessão no servidor
  let jogo = null;      // a posição aceita (exercício e "jogar até")
  let ocupado = false;  // esperando o servidor ou uma animação
  let demoVisto = 0;    // demonstração: quantos lances estão no tabuleiro
  let dicaMarcas = [];  // círculos e setas da dica
  let desmontado = false;
  let escolhendoPromocao = false;
  let fenMostrada = null; // a posição do tabuleiro (para o chat)

  const cg = Chessground(elTabuleiro, {
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 250 },
    premovable: { enabled: false },
    drawable: { enabled: true },
    movable: { free: false, showDests: true, events: { after: aoMover } },
  });

  const passo = () => dados.licao.passos[estado.passo];
  const chat = criarChatTreino(raiz.querySelector('.chat-lugar'), {
    tipo: 'licao',
    contexto: () => {
      if (!estado || !fenMostrada) return null;
      const livre = estado.terminou || estado.resolvido || Boolean(estado.puzzle?.feito);
      return { fen: fenMostrada, sessao: estado.sessao, titulo: `Sobre a posição do tabuleiro (passo ${estado.passo + 1}).`,
        bloqueio: livre ? null : 'Resolva este passo primeiro: durante o exercício, o professor não ajuda (seria entregar a resposta).' };
    },
  });
  const minhaCor = () => COR_LETRA[passo().tipo === 'puzzle' ? estado.puzzle.cor : passo().cor];
  // Passo de puzzles: há um puzzle resolvido e ainda falta outro (o botão vira "Próximo puzzle")
  const entrePuzzles = () => passo().tipo === 'puzzle' && !estado.resolvido && !!estado.puzzle?.feito;

  // ---- Desenho -----------------------------------------------------------------------------------

  function retorno(html, classe = '') {
    el.retorno.innerHTML = html ? `<p class="${classe}">${html}</p>` : '';
  }

  function desenharCabecalho() {
    const total = estado.total;
    const pct = porcentagemDoPasso(estado.passo, total, estado.resolvido && estado.terminou);
    el.barra.style.width = `${pct}%`;
    el.barraCaixa.setAttribute('aria-valuenow', pct);
    el.numero.textContent = `Passo ${estado.passo + 1} de ${total}`;
  }

  // Mostra uma posição. `ultimo` = [de, para] do último lance; `mover` = o jogador pode mexer.
  function desenharTabuleiro(fen, { ultimo, mover = false, base = [] } = {}) {
    const posicao = new Chess(fen);
    fenMostrada = fen;
    cg.set({
      fen,
      turnColor: COR_CG[posicao.turn()],
      lastMove: ultimo,
      check: posicao.inCheck() ? COR_CG[posicao.turn()] : false,
      movable: { color: mover ? COR_CG[minhaCor()] : undefined, dests: mover ? calcularDestinos(posicao) : new Map() },
    });
    cg.setAutoShapes([...base, ...dicaMarcas]);
    chat.atualizar();
  }

  function marcasDoPasso() {
    const p = passo();
    return marcas(p.setas, p.destaques);
  }

  // A posição do exercício ou do jogo, com ou sem permissão para mexer
  function desenharJogo() {
    const historico = jogo.history({ verbose: true });
    const ultimo = historico.at(-1);
    const podeMover = !estado.resolvido && !ocupado && !estado.jogo?.falhou && !estado.puzzle?.feito && jogo.turn() === minhaCor() && !jogo.isGameOver();
    desenharTabuleiro(jogo.fen(), {
      ultimo: ultimo ? [ultimo.from, ultimo.to] : undefined,
      mover: podeMover,
      base: historico.length ? [] : marcasDoPasso(),
    });
  }

  function atualizarBotoes() {
    const p = passo();
    const tipo = p.tipo;
    const interativo = tipo === 'exercicio' || tipo === 'jogar_ate' || tipo === 'puzzle';
    const falhou = tipo === 'jogar_ate' && estado.jogo?.falhou;
    botoes.dica.hidden = !interativo || estado.resolvido || falhou || !!estado.puzzle?.feito;
    botoes.dica.disabled = ocupado;
    botoes.reiniciar.hidden = tipo !== 'jogar_ate' || estado.resolvido;
    botoes.reiniciar.disabled = ocupado;
    botoes.reiniciar.textContent = falhou ? 'Tentar de novo' : 'Recomeçar a posição';
    botoes.pular.hidden = !(tipo === 'jogar_ate' && estado.jogo?.pode_pular && !estado.resolvido);
    botoes.continuar.disabled = !(estado.resolvido || entrePuzzles()) || ocupado;
    chat.atualizar();
    botoes.continuar.textContent = entrePuzzles() ? 'Próximo puzzle'
      : estado.passo + 1 === estado.total ? 'Concluir a lição' : 'Continuar';
    if (tipo === 'jogar_ate') el.objetivo.innerHTML = htmlObjetivo();
  }

  function htmlObjetivo() {
    const p = passo();
    const contagem = estado.resolvido ? 'Objetivo cumprido ✓' : textoContagem(estado.jogo);
    return `<strong>Objetivo:</strong> ${textoObjetivo(p.objetivo)} <span class="jogo-contagem">${contagem}</span>`;
  }

  // ---- Passos ------------------------------------------------------------------------------------

  function montarPasso() {
    const p = passo();
    ocupado = false;
    dicaMarcas = [];
    jogo = null;
    retorno('');
    desenharCabecalho();
    el.passoTitulo.textContent = p.titulo || TITULOS[p.tipo];
    el.passoTitulo.hidden = !el.passoTitulo.textContent;
    el.texto.innerHTML = textoParaHtml(p.texto);
    el.pergunta.hidden = true;
    el.opcoes.hidden = true;
    el.demo.hidden = true;
    el.objetivo.hidden = p.tipo !== 'jogar_ate';
    cg.set({ orientation: COR_CG[COR_LETRA[p.orientacao]] });

    if (p.tipo === 'puzzle') {
      montarPuzzle();
    } else if (p.tipo === 'texto') {
      desenharTabuleiro(p.fen, { base: marcasDoPasso() });
    } else if (p.tipo === 'demonstracao') {
      el.demo.hidden = false;
      mostrarDemo(0);
    } else if (p.tipo === 'quiz') {
      el.pergunta.hidden = false;
      el.pergunta.textContent = p.pergunta;
      el.opcoes.hidden = false;
      el.opcoes.innerHTML = p.opcoes.map((texto, i) => `
        <button type="button" class="quiz-opcao" data-opcao="${i}"><span class="quiz-letra">${'ABCDE'[i]}</span> ${escaparHtml(texto)}</button>`).join('');
      desenharTabuleiro(p.fen, { base: marcasDoPasso() });
    } else {
      jogo = new Chess(estado.fen);
      if (p.tipo === 'exercicio') {
        el.pergunta.hidden = false;
        el.pergunta.textContent = estado.pergunta;
      }
      desenharJogo();
      if (p.tipo === 'jogar_ate' && !estado.resolvido) {
        retorno(`Você joga com as ${p.cor}. O computador responde a cada lance.`, 'comentario-suave');
      }
    }
    // Ao continuar uma lição aberta, o passo atual pode já estar resolvido
    const semBanco = p.tipo === 'puzzle' && !estado.puzzle.disponivel;
    if (estado.resolvido && ['exercicio', 'jogar_ate', 'quiz', 'puzzle'].includes(p.tipo) && !semBanco) {
      retorno('Você já resolveu este passo. Aperte Continuar.', 'comentario-ok');
      for (const botao of el.opcoes.querySelectorAll('button')) botao.disabled = true;
    }
    atualizarBotoes();
  }

  // ---- Puzzles do banco ---------------------------------------------------------------------------------

  // O puzzle da vez: mostra a posição de antes, anima o lance do adversário e libera o tabuleiro.
  // Sem o banco de puzzles, só um aviso (o passo já vem resolvido do servidor).
  function montarPuzzle() {
    const pz = estado.puzzle;
    if (!pz.disponivel) {
      // Sem o banco não há posição para mostrar: o tabuleiro fica vazio (a posição inicial confundia)
      fenMostrada = null;
      cg.set({ fen: TABULEIRO_VAZIO, lastMove: undefined, check: false, movable: { color: undefined, dests: new Map() } });
      cg.setAutoShapes([]);
      chat.atualizar();
      retorno(pz.banco
        ? 'Você já viu todos os puzzles deste tema que o banco tem para este passo, então ele fica para depois. Aperte Continuar.'
        : 'Os puzzles do banco ainda não foram baixados, então este passo fica para depois. '
          + 'Para praticar aqui, volte ao menu, abra <strong>Puzzles</strong> e baixe o banco. Aperte Continuar.', 'comentario-suave');
      return;
    }
    cg.set({ orientation: COR_CG[COR_LETRA[pz.cor]] });
    el.pergunta.hidden = false;
    el.pergunta.textContent = estado.pergunta;
    jogo = new Chess(estado.fen);
    const adversario = [pz.lance_adversario.slice(0, 2), pz.lance_adversario.slice(2, 4)];
    if (pz.lances_feitos > 0 || estado.resolvido || pz.feito) {
      desenharJogo();
      return;
    }
    // Começo do puzzle: o lance do adversário aparece animado
    const esteSessao = estado.sessao;
    const estePuzzle = pz.id;
    ocupado = true;
    desenharTabuleiro(pz.fen_antes);
    retorno('Veja o lance do adversário…', 'comentario-suave');
    esperar(ADVERSARIO_MS).then(() => {
      if (desmontado || estado.sessao !== esteSessao || estado.puzzle?.id !== estePuzzle) return;
      ocupado = false;
      desenharTabuleiro(estado.fen, { ultimo: adversario, mover: true });
      retorno(`O adversário jogou <strong>${sanParaPt(pz.lance_adversario_san)}</strong>. Sua vez.`, 'comentario-suave');
      atualizarBotoes();
    });
  }

  // ---- Demonstração ----------------------------------------------------------------------------------

  function mostrarDemo(visto) {
    const p = passo();
    demoVisto = Math.max(0, Math.min(p.lances.length, visto));
    const lance = p.lances[demoVisto - 1];
    if (!lance) {
      desenharTabuleiro(p.fen, { base: marcasDoPasso() });
      el.demoComentario.innerHTML = `<span class="comentario-suave">Aperte “Começar” para ver os lances, um de cada vez.</span>`;
    } else {
      desenharTabuleiro(lance.fen, { ultimo: [lance.uci.slice(0, 2), lance.uci.slice(2, 4)], base: marcas(lance.setas, lance.destaques) });
      const numero = numeroDoLance(p.fen, demoVisto);
      el.demoComentario.innerHTML = `<strong class="demo-lance">${numero} ${sanParaPt(lance.san)}</strong> ${textoParaHtml(lance.comentario).replace(/^<p>|<\/p>$/g, '')}`;
    }
    const botoesDemo = raiz.querySelectorAll('[data-demo]');
    botoesDemo[0].disabled = demoVisto === 0;
    botoesDemo[1].disabled = demoVisto === 0;
    botoesDemo[2].disabled = demoVisto === p.lances.length;
    botoesDemo[2].textContent = demoVisto === 0 ? 'Começar ▶' : 'Próximo lance ▶';
  }

  // "3." ou "3…" para o lance número `n` (1 = o primeiro) a partir de `fen`
  function numeroDoLance(fen, n) {
    const [, vez, , , , cheio] = fen.split(' ');
    const v = n - 1 + (vez === 'b' ? 1 : 0);
    const numero = Number(cheio) + Math.floor(v / 2);
    return v % 2 === 1 ? `${numero}…` : `${numero}.`;
  }

  // ---- Exercício e "jogar até": lances ----------------------------------------------------------------

  async function aoMover(origem, destino) {
    if (ocupado || estado.resolvido) return;
    const peca = jogo.get(origem);
    let promocao = '';
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return desenharJogo();
    }
    const uci = origem + destino + promocao;
    const tentativa = new Chess(jogo.fen());
    try {
      moverUci(tentativa, uci);
    } catch {
      return desenharJogo();
    }
    ocupado = true;
    dicaMarcas = [];
    cg.set({ fen: tentativa.fen(), lastMove: [origem, destino], movable: { color: undefined, dests: new Map() } });
    cg.setAutoShapes([]);
    atualizarBotoes();
    retorno(passo().tipo === 'jogar_ate' ? 'O computador está pensando…' : 'Conferindo…', 'comentario-suave status-pensando');
    let r;
    try {
      r = await enviar(`/api/licoes/sessoes/${estado.sessao}/lance`, { uci });
    } catch (erro) {
      if (desmontado) return;
      avisar(erro.message);
      ocupado = false;
      retorno('');
      desenharJogo();
      return atualizarBotoes();
    }
    if (desmontado) return;
    if (passo().tipo === 'jogar_ate') await respostaDoJogo(r);
    else await respostaDoExercicio(r);
  }

  async function respostaDoExercicio(r) {
    if (!r.certo) {
      estado = r.estado;
      retorno(`<strong>${sanParaPt(r.san)}</strong>: ${textoCurto(r.retorno)}`, 'comentario-alerta');
      await esperar(VOLTA_MS);
      if (desmontado) return;
      ocupado = false;
      desenharJogo();
      return atualizarBotoes();
    }
    moverUci(jogo, r.uci);
    const inicio = r.mostrado ? `A resposta era <strong>${sanParaPt(r.san)}</strong>.` : `<strong>${sanParaPt(r.san)}</strong>: certo!`;
    if (r.resposta) {
      retorno(`${inicio} ${r.retorno ? textoCurto(r.retorno) : ''}`, 'comentario-ok');
      desenharJogo();
      await esperar(RESPOSTA_MS);
      if (desmontado) return;
      moverUci(jogo, r.resposta.uci);
      estado = r.estado;
      ocupado = false;
      el.pergunta.textContent = estado.pergunta;
      retorno(`O adversário respondeu <strong>${sanParaPt(r.resposta.san)}</strong>.`, 'comentario-suave');
    } else {
      estado = r.estado;
      ocupado = false;
      retorno(`${inicio} ${r.retorno ? textoCurto(r.retorno) : ''}`, 'comentario-ok');
    }
    desenharJogo();
    atualizarBotoes();
    if (estado.resolvido || entrePuzzles()) botoes.continuar.focus();
  }

  async function respostaDoJogo(r) {
    moverUci(jogo, r.uci);
    if (r.resposta) {
      desenharJogo();
      await esperar(RESPOSTA_MS);
      if (desmontado) return;
      moverUci(jogo, r.resposta.uci);
    }
    estado = r.estado;
    ocupado = false;
    const resposta = r.resposta ? `O computador jogou <strong>${sanParaPt(r.resposta.san)}</strong>. ` : '';
    if (r.situacao === 'cumpriu') {
      retorno(`${resposta}${textoCurto(r.mensagem)}`, 'comentario-ok');
    } else if (r.situacao === 'falhou') {
      const pular = estado.jogo.pode_pular ? ' Se preferir, pule este passo.' : '';
      retorno(`${resposta}${textoCurto(r.mensagem)} Aperte “Tentar de novo” para recomeçar a posição.${pular}`, 'comentario-alerta');
    } else {
      retorno(`${resposta}Sua vez.`, '');
    }
    desenharJogo();
    atualizarBotoes();
    if (estado.resolvido) botoes.continuar.focus();
  }

  // ---- Dica, recomeçar, pular ------------------------------------------------------------------------

  async function pedirDica() {
    if (ocupado || estado.resolvido) return;
    ocupado = true;
    atualizarBotoes();
    let r;
    try {
      r = await enviar(`/api/licoes/sessoes/${estado.sessao}/dica`);
    } catch (erro) {
      if (desmontado) return;
      avisar(erro.message);
      ocupado = false;
      return atualizarBotoes();
    }
    if (desmontado) return;
    ocupado = false;
    if (r.tipo === 'resposta') {
      // O último degrau mostra a resposta: o servidor já fez o lance
      ocupado = true;
      cg.setAutoShapes([]);
      return respostaDoExercicio(r);
    }
    estado = r.estado;
    if (r.tipo === 'texto') {
      dicaMarcas = [];
      retorno(`💡 ${textoCurto(r.texto)}`, 'comentario-motivo');
    } else if (r.tipo === 'casa') {
      dicaMarcas = [{ orig: r.casa, brush: 'green' }];
      retorno(`💡 Mova ${comArtigo(r.peca)} destacad${r.peca === 'torre' || r.peca === 'dama' ? 'a' : 'o'} (casa ${r.casa}). Se pedir outra dica, a resposta aparece.`, 'comentario-motivo');
    } else if (r.tipo === 'lance') {
      dicaMarcas = [{ orig: r.de, dest: r.para, brush: 'green' }];
      retorno(`💡 Um bom lance aqui: ${comArtigo(r.peca)} de ${r.de} para ${r.para} (seta verde).`, 'comentario-motivo');
    }
    desenharJogo();
    atualizarBotoes();
  }

  async function chamar(acao) {
    if (ocupado) return;
    ocupado = true;
    atualizarBotoes();
    try {
      const r = await enviar(`/api/licoes/sessoes/${estado.sessao}/${acao}`);
      if (desmontado) return;
      estado = r.estado;
      ocupado = false;
      if (acao === 'reiniciar') {
        dicaMarcas = [];
        jogo = new Chess(estado.fen);
        retorno('A posição recomeçou. Sua vez.', 'comentario-suave');
        desenharJogo();
      } else {
        retorno('Passo pulado. Refaça a lição depois para tentar de novo.', 'comentario-suave');
        desenharJogo();
      }
    } catch (erro) {
      if (desmontado) return;
      ocupado = false;
      avisar(erro.message);
    }
    atualizarBotoes();
  }

  // ---- Quiz --------------------------------------------------------------------------------------------

  async function responderQuiz(botao) {
    if (ocupado || estado.resolvido || botao.disabled) return;
    ocupado = true;
    try {
      const r = await enviar(`/api/licoes/sessoes/${estado.sessao}/quiz`, { opcao: Number(botao.dataset.opcao) });
      if (desmontado) return;
      estado = r.estado;
      botao.classList.add(r.certa ? 'quiz-certa' : 'quiz-errada');
      botao.disabled = true;
      if (r.certa) {
        for (const outro of el.opcoes.querySelectorAll('button')) outro.disabled = true;
        retorno(`✓ ${textoCurto(r.retorno)}`, 'comentario-ok');
      } else {
        retorno(`✗ ${textoCurto(r.retorno)} Escolha outra.`, 'comentario-alerta');
      }
    } catch (erro) {
      if (!desmontado) avisar(erro.message);
    }
    ocupado = false;
    if (!desmontado) {
      atualizarBotoes();
      if (estado.resolvido) botoes.continuar.focus();
    }
  }

  // ---- Avançar e fim -------------------------------------------------------------------------------------

  async function continuar() {
    if (ocupado || !(estado.resolvido || entrePuzzles())) return;
    ocupado = true;
    botoes.continuar.disabled = true;
    try {
      const r = await enviar(`/api/licoes/sessoes/${estado.sessao}/avancar`);
      if (desmontado) return;
      estado = r.estado;
      if (r.fim) return mostrarFim(r.fim);
      montarPasso();
      el.passo.scrollIntoView?.({ block: 'nearest' });
    } catch (erro) {
      if (desmontado) return;
      ocupado = false;
      avisar(erro.message);
      atualizarBotoes();
    }
  }

  function mostrarFim(fim) {
    ocupado = false;
    el.passo.hidden = true;
    el.acoes.hidden = true;
    el.rodape.hidden = true;
    el.fim.hidden = false;
    el.barra.style.width = '100%';
    el.numero.textContent = 'Lição concluída';
    const voltar = voltarDaLicao(dados.licao);
    const recorde = fim.melhor > fim.estrelas
      ? `<p class="comentario-suave">Seu recorde nesta lição continua: ${textoEstrelas(fim.melhor)}</p>` : '';
    const modulo = fim.modulo?.concluido
      ? `<p class="comentario-ok">Você concluiu o módulo ${fim.modulo.numero}: ${escaparHtml(fim.modulo.titulo)}!</p>` : '';
    const liberada = fim.proxima && fim.primeira_vez
      ? `<p class="comentario-motivo">Lição liberada: <strong>${escaparHtml(fim.proxima.titulo)}</strong></p>` : '';
    const proxima = fim.proxima
      ? `<a class="botao botao-grande" href="#/licao?id=${encodeURIComponent(fim.proxima.id)}">Próxima lição: ${escaparHtml(fim.proxima.titulo)}</a>` : '';
    el.fim.innerHTML = `
      <h3>Lição concluída!</h3>
      <p class="fim-estrelas" title="${REGRA_ESTRELAS}">${textoEstrelas(fim.estrelas)}</p>
      <p><strong>${frasePorEstrelas(fim.estrelas)}</strong></p>
      <p class="comentario-suave">${textoFalhas(fim.erros, fim.dicas)}.</p>
      ${recorde}${modulo}${liberada}
      <div class="acoes acoes-fim-licao">
        ${proxima}
        <a class="botao botao-secundario" href="${voltar.href}">${voltar.texto}</a>
        <button type="button" class="botao botao-texto" data-fim="refazer">Refazer a lição</button>
      </div>`;
    el.fim.querySelector('.botao')?.focus();
  }

  // ---- Abrir ---------------------------------------------------------------------------------------------

  async function abrir(recomecar = false) {
    el.passo.hidden = false;
    el.acoes.hidden = false;
    el.rodape.hidden = false;
    el.fim.hidden = true;
    ocupado = true;
    try {
      dados = await enviar(`/api/licoes/${encodeURIComponent(licaoId)}/abrir`, { recomecar });
    } catch (erro) {
      if (desmontado) return;
      el.titulo.textContent = 'Não foi possível abrir a lição';
      el.passo.innerHTML = `<p class="comentario-alerta">${escaparHtml(erro.message)}</p>`;
      el.acoes.hidden = true;
      botoes.recomecar.hidden = true;
      return;
    }
    if (desmontado) return;
    const { licao } = dados;
    el.modulo.textContent = cabecalhoDaLicao(licao);
    const voltar = voltarDaLicao(licao);
    const linkVoltar = raiz.querySelector('.licao-voltar');
    linkVoltar.href = voltar.href;
    linkVoltar.textContent = voltar.texto;
    el.titulo.textContent = licao.titulo;
    estado = dados.estado;
    montarPasso();
    if (dados.aviso) retorno(escaparHtml(dados.aviso), 'comentario-alerta');
    else if (dados.continuando && !el.retorno.innerHTML) retorno('Continuando de onde você parou.', 'comentario-suave');
  }

  // ---- Eventos ---------------------------------------------------------------------------------------------

  raiz.querySelector('.painel-licao').addEventListener('click', (e) => {
    const demo = e.target.closest('[data-demo]');
    if (demo) {
      const alvo = { inicio: 0, anterior: demoVisto - 1, proximo: demoVisto + 1 }[demo.dataset.demo];
      return mostrarDemo(alvo);
    }
    const opcao = e.target.closest('[data-opcao]');
    if (opcao) return responderQuiz(opcao);
    if (e.target.closest('[data-fim="refazer"]')) return abrir(true);
    const acao = e.target.closest('[data-acao]')?.dataset.acao;
    if (acao === 'continuar') continuar();
    if (acao === 'dica') pedirDica();
    if (acao === 'reiniciar' || acao === 'pular') chamar(acao);
    if (acao === 'recomecar') abrir(true);
  });

  function aoTeclar(evento) {
    if (escolhendoPromocao || !estado || evento.target.closest?.('input, textarea, select, summary')) return;
    if (passo().tipo === 'demonstracao' && !el.passo.hidden) {
      if (evento.key === 'ArrowRight') { evento.preventDefault(); mostrarDemo(demoVisto + 1); }
      if (evento.key === 'ArrowLeft') { evento.preventDefault(); mostrarDemo(demoVisto - 1); }
    }
    if (evento.key === 'Enter' && !el.passo.hidden && !botoes.continuar.disabled && evento.target.tagName !== 'BUTTON'
        && evento.target.tagName !== 'A') {
      evento.preventDefault();
      continuar();
    }
  }
  const aoRedimensionar = () => document.body.dispatchEvent(new Event('chessground.resize'));
  document.addEventListener('keydown', aoTeclar);
  window.addEventListener('resize', aoRedimensionar);

  abrir();

  return () => {
    desmontado = true;
    document.removeEventListener('keydown', aoTeclar);
    window.removeEventListener('resize', aoRedimensionar);
    cg.destroy();
  };
}
