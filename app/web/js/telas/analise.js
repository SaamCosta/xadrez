// Tabuleiro de análise (8.1): o antigo "Tabuleiro livre (teste)" virou a ferramenta do professor.
// - Mover os dois lados, andar pelos lances (← → Home End), girar; mover no meio da lista começa uma linha nova.
// - Setas e círculos com o botão direito (o chessground desenha); cada posição guarda os seus desenhos.
// - "Montar posição": paleta de peças, vez, roque, FEN (colar/copiar), posição inicial, limpar; o servidor confere
//   que a posição é legal antes de analisar.
// - "Abrir PGN" (colar ou escolher o arquivo; a linha principal), "Copiar PGN/FEN" e "Salvar PGN" (pelo servidor).
// - A avaliação e o melhor lance do computador ficam escondidos até o professor pedir.
// - O professor (IA) sobre a posição; "Salvar posição" (Minhas posições) e "Jogar daqui".
// - Modo apresentação: tela cheia, tabuleiro o maior possível, painel recolhível e letras grandes (Esc sai).
// Endereços: #/analise (posição inicial), #/analise?posicao=ID (uma posição salva) e
// #/analise?fen=…&lances=e2e4,e7e5&cor=pretas&ver=1 (o "Analisar a posição" dos puzzles; #/teste também abre aqui).
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar, obter } from '../api.js';
import { criarChatTreino } from '../componentes/chat-professor.js';
import { jogarDaqui } from '../componentes/jogar-daqui.js';
import { abrirModal, haModalAberto } from '../componentes/modal.js';
import { escolherPromocao } from '../componentes/promocao.js';
import {
  FEN_INICIAL, PAPEIS, TABULEIRO_VAZIO, desenhosParaSalvar, fenDoEditor, lerArquivoPgn, linhaEmPortugues, nomeDaPeca,
  nomeDoArquivo, partesDoFen, roquesPossiveis, rotuloPartidaPgn, textoDaAvaliacao,
} from '../analise-comum.js';
import { sanParaPt } from '../notacao.js';
import { escaparHtml, textoAvaliacao } from '../revisao-comum.js';
import {
  COR_CG, NOME_COR, calcularDestinos, desenharLances, novoVisto, teclaDeNavegacao,
} from '../tabuleiro-comum.js';

// Situação da posição: texto para o professor e resultado ('1-0', '0-1', '½-½' ou null)
function situacao(jogo) {
  const vez = jogo.turn();
  if (jogo.isCheckmate()) {
    const vencedor = vez === 'w' ? 'pretas' : 'brancas';
    return { texto: `Xeque-mate! As ${vencedor} venceram.`, resultado: vez === 'w' ? '0-1' : '1-0' };
  }
  if (jogo.isStalemate()) {
    return { texto: `Afogamento: empate. As ${NOME_COR[vez]} não estão em xeque, mas não têm nenhum lance legal.`, resultado: '½-½' };
  }
  if (jogo.isInsufficientMaterial()) return { texto: 'Empate: não sobrou material suficiente para dar xeque-mate.', resultado: '½-½' };
  if (jogo.isThreefoldRepetition()) return { texto: 'Empate por repetição: a mesma posição apareceu três vezes.', resultado: '½-½' };
  if (jogo.isDrawByFiftyMoves()) return { texto: 'Empate pela regra dos 50 lances.', resultado: '½-½' };
  if (jogo.inCheck()) return { texto: `Xeque! Vez das ${NOME_COR[vez]}.`, resultado: null, xeque: true };
  return { texto: `Vez das ${NOME_COR[vez]}.`, resultado: null };
}

function dataPgn() {
  const d = new Date();
  return `${d.getFullYear()}.${String(d.getMonth() + 1).padStart(2, '0')}.${String(d.getDate()).padStart(2, '0')}`;
}

async function copiar(texto, rotulo) {
  try {
    await navigator.clipboard.writeText(texto);
    avisar(`${rotulo} copiado. Cole onde quiser (Ctrl+V).`);
  } catch {
    // Sem a área de transferência: o texto num campo para copiar à mão
    const campo = document.createElement('textarea');
    campo.className = 'campo-copiar';
    campo.readOnly = true;
    campo.value = texto;
    campo.rows = Math.min(10, texto.split('\n').length + 1);
    setTimeout(() => campo.select(), 50);
    await abrirModal({ titulo: `Copiar ${rotulo}`, texto: 'Selecione o texto e aperte Ctrl+C.', conteudo: campo,
      botoes: [{ texto: 'Fechar', valor: null }] });
  }
}

const ROQUES = [['K', 'Brancas O-O'], ['Q', 'Brancas O-O-O'], ['k', 'Pretas O-O'], ['q', 'Pretas O-O-O']];

export function montar(raiz, parametros = new URLSearchParams()) {
  const paleta = ['white', 'black'].map((cor) => PAPEIS.map((papel) => `
    <button type="button" class="paleta-peca" data-cor="${cor}" data-papel="${papel}"
      title="${nomeDaPeca({ color: cor, role: papel })}" aria-label="${nomeDaPeca({ color: cor, role: papel })}">
      <piece class="${cor} ${papel}"></piece></button>`).join('')).join('');
  raiz.innerHTML = `
    <section class="partida tela-analise">
      <div class="revisao-tabuleiro">
        <div class="barra-aval" hidden aria-hidden="true"><div class="barra-brancas"></div><span class="barra-texto"></span></div>
        <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      </div>
      <aside class="painel painel-analise">
        <div class="analise-cabeca">
          <h2>Tabuleiro de análise</h2>
          <button type="button" class="botao botao-secundario botao-pequeno" data-acao="apresentar"
            title="Tela cheia para o projetor: tabuleiro grande e letras grandes (Esc sai)">⛶ Apresentar</button>
        </div>
        <div class="analise-origem" hidden></div>
        <div class="tab-analise-corpo">
          <p class="status" aria-live="polite"></p>
          <ol class="lances" aria-label="Lances"></ol>
          <div class="navegacao">
            <button type="button" data-ir="inicio" title="Início (Home)" aria-label="Ir para o início">⏮</button>
            <button type="button" data-ir="anterior" title="Lance anterior (←)" aria-label="Lance anterior">◀</button>
            <button type="button" data-ir="proximo" title="Próximo lance (→)" aria-label="Próximo lance">▶</button>
            <button type="button" data-ir="fim" title="Último lance (End)" aria-label="Ir para o último lance">⏭</button>
            <button type="button" data-acao="girar" title="Girar o tabuleiro" aria-label="Girar o tabuleiro">⇅</button>
          </div>
          <div class="analise-computador">
            <button type="button" class="botao botao-secundario" data-acao="computador">Mostrar a avaliação do computador</button>
            <div class="analise-computador-texto" aria-live="polite" hidden></div>
          </div>
          <div class="acoes-analise">
            <button type="button" class="botao botao-secundario" data-acao="montar">Montar posição</button>
            <button type="button" class="botao botao-secundario" data-acao="abrir-pgn">Abrir PGN</button>
            <button type="button" class="botao botao-secundario" data-acao="salvar-posicao">Salvar posição</button>
            <a class="botao botao-secundario" href="#/posicoes">Minhas posições</a>
            <button type="button" class="botao botao-secundario" data-acao="jogar">Jogar daqui</button>
            <button type="button" class="botao botao-secundario" data-acao="apagar-desenhos"
              title="Apaga as setas e os círculos desta posição">Apagar setas</button>
          </div>
          <details class="analise-mais">
            <summary>Copiar, salvar e recomeçar</summary>
            <div class="acoes-analise">
              <button type="button" class="botao botao-secundario" data-acao="copiar-fen">Copiar FEN</button>
              <button type="button" class="botao botao-secundario" data-acao="copiar-pgn">Copiar PGN</button>
              <button type="button" class="botao botao-secundario" data-acao="salvar-pgn"
                title="Grava um arquivo .pgn na área de trabalho">Salvar PGN</button>
              <button type="button" class="botao botao-secundario" data-acao="reiniciar">Posição inicial</button>
            </div>
          </details>
          <p class="painel-dica analise-dica">Botão direito: arraste para fazer uma seta, clique para um círculo
            (com Shift ou Alt, outras cores). Clique de novo para apagar.</p>
          <div class="analise-chat"></div>
        </div>
        <div class="analise-editor" hidden>
          <p class="painel-dica">Escolha uma peça e clique nas casas (clicar de novo tira). Com a mão, arraste as
            peças; arraste para fora do tabuleiro para tirar.</p>
          <div class="paleta cg-wrap" role="toolbar" aria-label="Peças">
            ${paleta}
            <button type="button" class="paleta-ferramenta" data-ferramenta="mover" title="Mover as peças (arrastar)">✋ Mover</button>
            <button type="button" class="paleta-ferramenta" data-ferramenta="apagar" title="Tirar peças (clicar)">✕ Tirar</button>
          </div>
          <fieldset class="editor-grupo"><legend>Quem joga?</legend>
            <label><input type="radio" name="vez" value="w" checked> Brancas</label>
            <label><input type="radio" name="vez" value="b"> Pretas</label>
          </fieldset>
          <fieldset class="editor-grupo editor-roques"><legend>Roque ainda possível</legend>
            ${ROQUES.map(([r, rotulo]) => `<label><input type="checkbox" name="roque" value="${r}"> ${rotulo}</label>`).join('')}
          </fieldset>
          <div class="acoes acoes-editor">
            <button type="button" class="botao botao-secundario" data-editor="inicial">Posição inicial</button>
            <button type="button" class="botao botao-secundario" data-editor="limpar">Limpar</button>
            <button type="button" class="botao botao-secundario" data-editor="girar">Girar</button>
          </div>
          <label class="editor-fen"><span>FEN</span>
            <input type="text" class="campo-fen" spellcheck="false" autocomplete="off" aria-label="FEN da posição"></label>
          <div class="acoes acoes-editor">
            <button type="button" class="botao botao-secundario" data-editor="usar-fen"
              title="Cole um FEN no campo e aperte aqui">Usar este FEN</button>
            <button type="button" class="botao botao-secundario" data-editor="copiar-fen">Copiar FEN</button>
          </div>
          <div class="editor-problemas" aria-live="polite"></div>
          <div class="acoes acoes-editor">
            <button type="button" class="botao" data-editor="pronto">Pronto: analisar</button>
            <button type="button" class="botao botao-texto" data-editor="cancelar">Cancelar</button>
          </div>
        </div>
      </aside>
      <div class="apresentacao-barra" hidden>
        <button type="button" class="botao botao-secundario botao-pequeno" data-acao="painel" title="Esconder ou mostrar o painel">◂ Painel</button>
        <button type="button" class="botao botao-secundario botao-pequeno" data-acao="sair-apresentacao" title="Sair da apresentação (Esc)">✕ Sair</button>
      </div>
    </section>`;

  const secao = raiz.querySelector('.tela-analise');
  const elTabuleiro = raiz.querySelector('.tabuleiro');
  const elStatus = raiz.querySelector('.status');
  const elLances = raiz.querySelector('.lances');
  const elOrigem = raiz.querySelector('.analise-origem');
  const elCorpo = raiz.querySelector('.tab-analise-corpo');
  const elEditor = raiz.querySelector('.analise-editor');
  const elComputador = raiz.querySelector('.analise-computador-texto');
  const botaoComputador = raiz.querySelector('[data-acao="computador"]');
  const elBarra = raiz.querySelector('.barra-aval');
  const elBarraBrancas = raiz.querySelector('.barra-brancas');
  const elBarraTexto = raiz.querySelector('.barra-texto');
  const elProblemas = raiz.querySelector('.editor-problemas');
  const campoFen = raiz.querySelector('.campo-fen');
  const barraApresentacao = raiz.querySelector('.apresentacao-barra');

  // ---- Estado --------------------------------------------------------------------------------------
  let fenInicial = FEN_INICIAL;
  let jogo = new Chess();
  let visto = 0;
  let cabecalho = null;       // as tags do PGN aberto (para exportar igual)
  let posicaoSalva = null;    // a posição de Minhas posições que está aberta ({ id, titulo, pasta, anotacao })
  const desenhos = new Map(); // `${visto}|${fen}` → as setas e círculos daquela posição
  let modo = 'analise';
  let escolhendoPromocao = false;
  let ativo = true;
  // Computador (escondido até pedir)
  let computadorLigado = false;
  const avaliacoes = new Map(); // fen → resposta do servidor
  let pedidoAval = 0;
  // Editor
  let ferramenta = 'mover';
  // Apresentação
  let apresentando = false;
  let telaCheiaNativa = false;

  const cg = Chessground(elTabuleiro, {
    orientation: parametros.get('cor') === 'pretas' ? 'black' : 'white',
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 200 },
    premovable: { enabled: false },
    draggable: { showGhost: true },
    movable: { free: false, showDests: true, events: { after: aoMover } },
    drawable: { enabled: true, eraseOnMovablePieceClick: false, defaultSnapToValidMove: false, onChange: aoDesenhar },
    events: { select: aoSelecionar, change: aoMudarPecas },
  });

  // ---- Linha de lances -------------------------------------------------------------------------------

  function historico() {
    return jogo.history({ verbose: true });
  }

  function fenVisto() {
    const lances = historico();
    return visto === 0 ? fenInicial : lances[visto - 1].after;
  }

  function chaveDesenho() {
    return `${visto}|${fenVisto()}`;
  }

  function iniciar(fen, lances = [], { ver = null } = {}) {
    fenInicial = fen;
    jogo = new Chess(fen);
    for (const uci of lances) {
      try {
        jogo.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
      } catch {
        break;
      }
    }
    visto = ver === null ? 0 : Math.max(0, Math.min(Number(ver) || 0, historico().length));
    desenhos.clear();
    atualizar();
  }

  function mostrarOrigem() {
    const partes = [];
    if (posicaoSalva) {
      partes.push(`<p class="analise-origem-titulo">📌 ${escaparHtml(posicaoSalva.titulo)}${posicaoSalva.pasta
        ? ` <small>· ${escaparHtml(posicaoSalva.pasta)}</small>` : ''}</p>`);
      if (posicaoSalva.anotacao) partes.push(`<p class="analise-anotacao">${escaparHtml(posicaoSalva.anotacao)}</p>`);
    } else if (cabecalho) {
      const nomes = [cabecalho.White, cabecalho.Black].filter((n) => n && n !== '?');
      const extra = [cabecalho.Event, (cabecalho.Date || '').slice(0, 4)].filter((t) => t && !t.includes('?'));
      partes.push(`<p class="analise-origem-titulo">📄 ${escaparHtml(nomes.length === 2 ? `${nomes[0]} × ${nomes[1]}` : 'Partida do PGN')}${extra.length
        ? ` <small>· ${escaparHtml(extra.join(', '))}</small>` : ''}</p>`);
    }
    elOrigem.innerHTML = partes.join('');
    elOrigem.hidden = !partes.length;
  }

  function atualizar() {
    if (modo !== 'analise') return;
    const lances = historico();
    visto = Math.min(visto, lances.length);
    const noFim = visto === lances.length;
    const fen = fenVisto();
    const posicao = noFim ? jogo : new Chess(fen);
    const sitFinal = situacao(jogo);
    const sit = noFim ? sitFinal : situacao(posicao);
    const vez = posicao.turn();
    const podeMover = !sit.resultado;
    cg.set({
      fen,
      turnColor: COR_CG[vez],
      lastMove: visto > 0 ? [lances[visto - 1].from, lances[visto - 1].to] : undefined,
      check: posicao.inCheck() ? COR_CG[vez] : false,
      movable: { free: false, color: podeMover ? COR_CG[vez] : undefined, dests: podeMover ? calcularDestinos(posicao) : new Map() },
      draggable: { deleteOnDropOff: false },
      drawable: { enabled: true },
    });
    cg.setShapes(desenhos.get(chaveDesenho()) || []);
    if (noFim) {
      elStatus.textContent = sit.texto;
      elStatus.className = 'status' + (sit.resultado ? ' status-fim' : sit.xeque ? ' status-xeque' : '');
    } else {
      elStatus.textContent = `Lance ${visto} de ${lances.length}. ${sit.texto} Mover uma peça aqui começa uma linha nova.`;
      elStatus.className = 'status status-historico';
    }
    const resultadoPgn = cabecalho?.Result && cabecalho.Result !== '*' && !sitFinal.resultado ? cabecalho.Result : null;
    desenharLances(elLances, lances.map((l) => l.san), visto, sitFinal.resultado || resultadoPgn, { fenInicial });
    mostrarOrigem();
    mostrarComputador();
    chat.atualizar();
  }

  async function aoMover(origem, destino) {
    if (modo !== 'analise') return;
    const atual = new Chess(fenVisto());
    const peca = atual.get(origem);
    let promocao;
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return atualizar();
    }
    try {
      atual.move({ from: origem, to: destino, promotion: promocao });
      while (jogo.history().length > visto) jogo.undo();
      jogo.move({ from: origem, to: destino, promotion: promocao });
      visto = jogo.history().length;
    } catch {
      // Lance recusado pelas regras: a tela volta como estava
    }
    atualizar();
  }

  function irPara(alvo) {
    visto = novoVisto(alvo, visto, historico().length);
    atualizar();
  }

  function aoDesenhar(formas) {
    if (modo === 'analise') desenhos.set(chaveDesenho(), formas.slice());
  }

  // ---- Computador (só quando pedir) ---------------------------------------------------------------------

  function desenharBarra(win) {
    elBarra.hidden = win === null;
    if (win === null) return;
    const embaixoBrancas = cg.state.orientation === 'white';
    elBarra.classList.toggle('barra-invertida', !embaixoBrancas);
    elBarraBrancas.style.height = `${win}%`;
  }

  function mostrarComputador() {
    botaoComputador.textContent = computadorLigado ? 'Esconder o computador' : 'Mostrar a avaliação do computador';
    botaoComputador.setAttribute('aria-pressed', String(computadorLigado));
    elComputador.hidden = !computadorLigado;
    if (!computadorLigado) {
      cg.setAutoShapes([]);
      desenharBarra(null);
      return;
    }
    const fen = fenVisto();
    const r = avaliacoes.get(fen);
    if (!r) {
      elComputador.innerHTML = '<p class="comentario-suave status-pensando">O computador está calculando…</p>';
      cg.setAutoShapes([]);
      pedirAvaliacao(fen);
      return;
    }
    if (r.erro) {
      elComputador.innerHTML = `<p class="comentario-alerta">${escaparHtml(r.erro)}</p>`;
      desenharBarra(null);
      return;
    }
    const av = r.avaliacao;
    desenharBarra(av ? av.win_brancas : null);
    elBarraTexto.textContent = av ? textoAvaliacao(av) : '';
    const partes = [`<p class="analise-aval"><strong>${escaparHtml(textoDaAvaliacao(av))}</strong></p>`];
    if (r.fim) partes.push(`<p class="comentario-suave">${escaparHtml(r.fim)}</p>`);
    const [melhor, ...outras] = r.linhas || [];
    if (melhor?.san.length) {
      partes.push(`<p>Melhor lance: <strong>${escaparHtml(sanParaPt(melhor.san[0]))}</strong> <span class="comentario-suave">(seta verde)</span></p>`);
      partes.push(`<p class="comentario-linha"><span>Linha:</span> ${escaparHtml(linhaEmPortugues(melhor.san, fen))}</p>`);
      if (outras.length) {
        const textos = outras.filter((o) => o.san.length).map((o) => `${sanParaPt(o.san[0])} (${textoAvaliacao(o)})`);
        if (textos.length) partes.push(`<p class="comentario-suave">Outros bons: ${escaparHtml(textos.join(', '))}</p>`);
      }
      cg.setAutoShapes([{ orig: melhor.uci[0].slice(0, 2), dest: melhor.uci[0].slice(2, 4), brush: 'green' }]);
    } else {
      cg.setAutoShapes([]);
    }
    elComputador.innerHTML = partes.join('');
  }

  async function pedirAvaliacao(fen) {
    const numero = ++pedidoAval;
    let r;
    try {
      r = await enviar('/api/analise/avaliar', { fen });
      if (!r.ok) r = { erro: (r.problemas || []).join(' ') || 'O computador não conseguiu olhar esta posição.' };
    } catch (erro) {
      r = { erro: erro.message };
    }
    if (!ativo) return;
    if (!r.erro) avaliacoes.set(fen, r);
    if (numero !== pedidoAval || fen !== fenVisto() || !computadorLigado) return;
    if (r.erro) avaliacoes.set(fen, r);
    mostrarComputador();
    if (r.erro) avaliacoes.delete(fen); // um erro (Stockfish fora do ar) é tentado de novo na próxima vez
  }

  // ---- Professor (IA) -------------------------------------------------------------------------------

  const chat = criarChatTreino(raiz.querySelector('.analise-chat'), {
    tipo: 'analise',
    contexto: () => {
      if (modo !== 'analise') return null;
      const fen = fenVisto();
      const lances = historico();
      const titulo = visto === 0 ? 'Sobre a posição do tabuleiro'
        : `Sobre a posição depois de ${sanParaPt(lances[visto - 1].san)}`;
      return { fen, titulo };
    },
  });

  // ---- Montar posição ---------------------------------------------------------------------------------

  function marcarFerramenta() {
    for (const b of raiz.querySelectorAll('.paleta-peca')) {
      b.classList.toggle('paleta-escolhida', typeof ferramenta === 'object' && ferramenta.color === b.dataset.cor && ferramenta.role === b.dataset.papel);
    }
    for (const b of raiz.querySelectorAll('.paleta-ferramenta')) b.classList.toggle('paleta-escolhida', ferramenta === b.dataset.ferramenta);
    // Com uma peça ou "tirar", clicar põe/tira; com a mão, as peças são arrastadas
    cg.set({ movable: { free: true, color: ferramenta === 'mover' ? 'both' : undefined, dests: new Map() },
      draggable: { deleteOnDropOff: true } });
  }

  function vezDoEditor() {
    return raiz.querySelector('input[name="vez"]:checked').value;
  }

  function roquesDoEditor() {
    const roques = {};
    for (const caixa of raiz.querySelectorAll('input[name="roque"]')) roques[caixa.value] = caixa.checked;
    return roques;
  }

  function fenDoTabuleiro() {
    return fenDoEditor({ tabuleiro: cg.getFen(), vez: vezDoEditor(), roques: roquesDoEditor() });
  }

  function atualizarEditor() {
    const possiveis = roquesPossiveis(cg.getFen());
    for (const caixa of raiz.querySelectorAll('input[name="roque"]')) {
      caixa.disabled = !possiveis[caixa.value];
      if (caixa.disabled) caixa.checked = false;
      caixa.closest('label').classList.toggle('desligado', caixa.disabled);
    }
    if (document.activeElement !== campoFen) campoFen.value = fenDoTabuleiro();
    elProblemas.replaceChildren();
  }

  function carregarNoEditor(fen) {
    const partes = partesDoFen(fen);
    cg.set({ fen: partes.tabuleiro, lastMove: undefined, check: false });
    raiz.querySelector(`input[name="vez"][value="${partes.vez}"]`).checked = true;
    for (const caixa of raiz.querySelectorAll('input[name="roque"]')) caixa.checked = partes.roques[caixa.value];
    campoFen.value = '';
    atualizarEditor();
  }

  function entrarNoEditor() {
    modo = 'montar';
    elCorpo.hidden = true;
    elEditor.hidden = false;
    cg.setAutoShapes([]);
    cg.setShapes([]);
    desenharBarra(null);
    cg.set({ drawable: { enabled: false }, turnColor: 'white' });
    ferramenta = 'mover';
    marcarFerramenta();
    carregarNoEditor(fenVisto());
  }

  function sairDoEditor() {
    modo = 'analise';
    elEditor.hidden = true;
    elCorpo.hidden = false;
    cg.set({ movable: { free: false } });
    atualizar();
  }

  function aoSelecionar(casa) {
    if (modo !== 'montar' || ferramenta === 'mover') return;
    const atual = cg.state.pieces.get(casa);
    let nova;
    if (ferramenta === 'apagar') nova = undefined;
    else if (atual && atual.color === ferramenta.color && atual.role === ferramenta.role) nova = undefined;
    else nova = { color: ferramenta.color, role: ferramenta.role };
    cg.setPieces(new Map([[casa, nova]]));
    cg.selectSquare(null);
    atualizarEditor();
  }

  function aoMudarPecas() {
    if (modo === 'montar') atualizarEditor();
  }

  async function terminarEditor() {
    const fen = fenDoTabuleiro();
    let r;
    try {
      r = await enviar('/api/analise/conferir', { fen });
    } catch (erro) {
      avisar(erro.message);
      return;
    }
    if (!r.ok) {
      elProblemas.innerHTML = `<div class="comentario-alerta"><strong>A posição ainda não vale:</strong><ul>${
        r.problemas.map((p) => `<li>${escaparHtml(p)}</li>`).join('')}</ul></div>`;
      return;
    }
    cabecalho = null;
    posicaoSalva = null;
    sairDoEditor();
    iniciar(r.fen);
    if (r.fim) avisar(r.fim);
  }

  raiz.querySelector('.paleta').addEventListener('pointerdown', (e) => {
    const peca = e.target.closest('.paleta-peca');
    const outra = e.target.closest('.paleta-ferramenta');
    if (outra) {
      ferramenta = outra.dataset.ferramenta;
      marcarFerramenta();
      return;
    }
    if (!peca) return;
    ferramenta = { color: peca.dataset.cor, role: peca.dataset.papel };
    marcarFerramenta();
    // Também dá para arrastar a peça da paleta para a casa
    cg.dragNewPiece({ color: ferramenta.color, role: ferramenta.role }, e, true);
  });
  raiz.querySelector('.paleta').addEventListener('keydown', (e) => {
    // Teclado: Enter/Espaço escolhe a peça (o pointerdown não acontece)
    if (e.key !== 'Enter' && e.key !== ' ') return;
    const peca = e.target.closest('.paleta-peca');
    const outra = e.target.closest('.paleta-ferramenta');
    if (!peca && !outra) return;
    e.preventDefault();
    ferramenta = outra ? outra.dataset.ferramenta : { color: peca.dataset.cor, role: peca.dataset.papel };
    marcarFerramenta();
  });
  elEditor.addEventListener('change', (e) => {
    if (e.target.name === 'vez' || e.target.name === 'roque') atualizarEditor();
  });
  campoFen.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      e.preventDefault();
      raiz.querySelector('[data-editor="usar-fen"]').click();
    }
  });
  elEditor.addEventListener('click', async (e) => {
    const acao = e.target.closest('[data-editor]')?.dataset.editor;
    if (!acao) return;
    if (acao === 'inicial') carregarNoEditor(FEN_INICIAL);
    if (acao === 'limpar') carregarNoEditor(`${TABULEIRO_VAZIO} w - - 0 1`);
    if (acao === 'girar') cg.toggleOrientation();
    if (acao === 'copiar-fen') copiar(fenDoTabuleiro(), 'FEN');
    if (acao === 'usar-fen') {
      const texto = campoFen.value.trim();
      if (!/^[1-8pnbrqkPNBRQK/]+(\s|$)/.test(texto) || texto.split(' ')[0].split('/').length !== 8) {
        elProblemas.innerHTML = '<p class="comentario-alerta">Esse texto não parece um FEN. Exemplo: '
          + '<code>8/8/8/4k3/8/8/4P3/4K3 w - - 0 1</code></p>';
        return;
      }
      campoFen.blur();
      carregarNoEditor(texto);
    }
    if (acao === 'pronto') terminarEditor();
    if (acao === 'cancelar') sairDoEditor();
  });

  // ---- PGN ---------------------------------------------------------------------------------------

  async function abrirPgn() {
    const form = document.createElement('form');
    form.className = 'form-pgn';
    form.innerHTML = `
      <label class="ajuste"><span>Cole o PGN aqui</span>
        <textarea name="texto" rows="7" spellcheck="false" placeholder='[White "…"] [Black "…"]&#10;1. e4 e5 2. Nf3 Nc6 3. Bb5 …'></textarea></label>
      <p class="campo-dica">Ou escolha um arquivo <code>.pgn</code>: <input type="file" name="arquivo" accept=".pgn,.txt,text/plain"></p>
      <p class="campo-dica">Só a linha principal é aberta (as variantes entre parênteses ficam de fora).</p>`;
    let textoArquivo = null;
    form.arquivo.addEventListener('change', async () => {
      const arquivo = form.arquivo.files[0];
      if (!arquivo) return;
      if (arquivo.size > 5_000_000) {
        avisar('O arquivo é grande demais (mais de 5 MB).');
        form.arquivo.value = '';
        return;
      }
      try {
        textoArquivo = await lerArquivoPgn(arquivo);
        form.texto.value = textoArquivo.length > 20000 ? `${textoArquivo.slice(0, 20000)}\n…` : textoArquivo;
        form.texto.readOnly = true;
      } catch {
        avisar('Não foi possível ler esse arquivo.');
      }
    });
    const escolha = await abrirModal({ titulo: 'Abrir PGN', conteudo: form, botoes: [
      { texto: 'Abrir', valor: true }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
    if (!escolha || !ativo) return;
    const texto = textoArquivo ?? form.texto.value;
    if (!texto.trim()) {
      avisar('Cole um PGN ou escolha um arquivo.');
      return;
    }
    let r;
    try {
      r = await enviar('/api/pgn/ler', { texto });
    } catch (erro) {
      avisar(erro.message);
      return;
    }
    if (!ativo) return;
    let partida = r.partidas[0];
    if (r.partidas.length > 1) {
      const lista = document.createElement('select');
      lista.className = 'lista-pgn';
      lista.size = Math.min(10, r.partidas.length);
      lista.innerHTML = r.partidas.map((p) => `<option value="${p.indice}" ${p.indice === 0 ? 'selected' : ''}>${
        escaparHtml(`${p.indice + 1}. ${rotuloPartidaPgn(p)}`)}</option>`).join('');
      lista.addEventListener('dblclick', () => lista.closest('.modal')?.querySelector('.modal-acoes .botao')?.click());
      const qual = await abrirModal({ titulo: `Este PGN tem ${r.partidas.length} partidas${r.mais ? ` (as ${r.maximo} primeiras)` : ''}`,
        texto: 'Qual delas abrir?', conteudo: lista,
        botoes: [{ texto: 'Abrir', valor: true }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }] });
      if (!qual || !ativo) return;
      partida = r.partidas[Number(lista.value)] || partida;
    }
    if (partida.problema) {
      avisar(`Esta partida não pode ser aberta: ${partida.problema}.`);
      return;
    }
    cabecalho = { White: partida.brancas, Black: partida.pretas, Event: partida.evento, Date: partida.data,
      Result: partida.resultado };
    posicaoSalva = null;
    iniciar(partida.fen_inicial, partida.lances.map((l) => l.uci));
    const avisos = [partida.aviso, partida.variantes ? 'As variantes ficaram de fora: só a linha principal foi aberta.' : '']
      .filter(Boolean);
    if (avisos.length) avisar(avisos.join(' '), 6000);
  }

  function textoPgn() {
    const j = new Chess(fenInicial);
    for (const l of historico()) j.move(l.san);
    const tags = cabecalho ? { ...cabecalho } : { Event: 'Tabuleiro de análise', Site: 'Xadrez (app local)', Date: dataPgn() };
    for (const [chave, valor] of Object.entries(tags)) if (valor) j.setHeader(chave, valor);
    const sit = situacao(jogo);
    if (!cabecalho?.Result || cabecalho.Result === '*') j.setHeader('Result', sit.resultado ? sit.resultado.replace('½-½', '1/2-1/2') : '*');
    return j.pgn();
  }

  async function salvarPgn() {
    let r;
    try {
      r = await enviar('/api/pgn/salvar', { texto: textoPgn(), nome: nomeDoArquivo(cabecalho || {}) });
    } catch (erro) {
      avisar(erro.message);
      return;
    }
    const escolha = await abrirModal({ titulo: 'PGN salvo', texto: `O arquivo "${r.nome}" foi gravado ${r.onde}.`,
      botoes: [{ texto: 'Mostrar o arquivo', valor: 'mostrar', classe: 'botao-secundario' }, { texto: 'Fechar', valor: null }] });
    if (escolha === 'mostrar') enviar('/api/pgn/abrir-pasta').catch((erro) => avisar(erro.message));
  }

  // ---- Salvar a posição (Minhas posições) -------------------------------------------------------------

  async function salvarPosicao() {
    let pastas = [];
    try {
      pastas = (await obter('/api/posicoes')).pastas.map((p) => p.nome).filter(Boolean);
    } catch {
      // sem a lista, o campo da pasta continua livre
    }
    if (!ativo) return;
    const formas = desenhosParaSalvar(desenhos.get(chaveDesenho()));
    const base = posicaoSalva && visto === 0 ? posicaoSalva : null;
    const form = document.createElement('form');
    form.className = 'ajustes form-posicao';
    form.innerHTML = `
      <label class="ajuste"><span>Título</span>
        <input type="text" name="titulo" maxlength="80" required placeholder="Ex.: Garfo de cavalo — aula 3"></label>
      <label class="ajuste"><span>Pasta ou tema</span>
        <input type="text" name="pasta" maxlength="40" list="pastas-posicoes" placeholder="Ex.: Táticas (opcional)">
        <datalist id="pastas-posicoes">${pastas.map((p) => `<option value="${escaparHtml(p)}"></option>`).join('')}</datalist></label>
      <label class="ajuste ajuste-coluna"><span>Anotação</span>
        <textarea name="anotacao" rows="4" maxlength="2000" placeholder="O que mostrar nesta posição, a resposta, perguntas para a turma…"></textarea></label>
      ${formas.length ? `<label class="ajuste-caixa"><input type="checkbox" name="desenhos" checked>
        Guardar as setas e os círculos (${formas.length})</label>` : ''}`;
    form.titulo.value = base?.titulo || '';
    form.pasta.value = base?.pasta || '';
    form.anotacao.value = base?.anotacao || '';
    const botoes = base
      ? [{ texto: 'Salvar alterações', valor: 'atualizar' }, { texto: 'Salvar como nova', valor: 'nova', classe: 'botao-secundario' },
        { texto: 'Cancelar', valor: null, classe: 'botao-texto' }]
      : [{ texto: 'Salvar', valor: 'nova' }, { texto: 'Cancelar', valor: null, classe: 'botao-texto' }];
    const escolha = await abrirModal({ titulo: base ? 'Salvar a posição' : 'Salvar em Minhas posições',
      texto: 'A posição mostrada agora no tabuleiro, do lado em que ele está virado.', conteudo: form, botoes });
    if (!escolha || !ativo) return;
    const dados = {
      titulo: form.titulo.value, pasta: form.pasta.value, anotacao: form.anotacao.value, fen: fenVisto(),
      orientacao: cg.state.orientation === 'black' ? 'pretas' : 'brancas',
      desenhos: form.desenhos?.checked ? formas : [],
    };
    try {
      const r = escolha === 'atualizar'
        ? await enviar(`/api/posicoes/${base.id}`, dados)
        : await enviar('/api/posicoes', dados);
      // Os lances do tabuleiro continuam; a posição salva só vira "a posição aberta" (com a anotação no painel)
      // quando ela é o começo do tabuleiro
      if (visto === 0) {
        posicaoSalva = r.posicao;
        cabecalho = null;
        atualizar();
      }
      avisar(`Posição salva em Minhas posições${r.posicao.pasta ? ` (${r.posicao.pasta})` : ''}.`);
    } catch (erro) {
      avisar(erro.message);
    }
  }

  async function abrirPosicaoSalva(id) {
    try {
      const { posicao } = await obter(`/api/posicoes/${id}`);
      if (!ativo) return;
      posicaoSalva = posicao;
      cg.set({ orientation: posicao.orientacao === 'pretas' ? 'black' : 'white' });
      iniciar(posicao.fen);
      if (posicao.desenhos.length) {
        desenhos.set(chaveDesenho(), posicao.desenhos);
        cg.setShapes(posicao.desenhos);
      }
    } catch (erro) {
      avisar(erro.message);
    }
  }

  // ---- Modo apresentação -------------------------------------------------------------------------------

  function redimensionar() {
    document.body.dispatchEvent(new Event('chessground.resize'));
  }

  async function entrarNaApresentacao() {
    if (apresentando) return;
    apresentando = true;
    document.body.classList.add('modo-apresentacao');
    barraApresentacao.hidden = false;
    try {
      const r = await enviar('/api/janela/tela-cheia', { ligar: true });
      telaCheiaNativa = r.nativa;
    } catch {
      telaCheiaNativa = false;
    }
    if (!telaCheiaNativa && document.documentElement.requestFullscreen) {
      await document.documentElement.requestFullscreen().catch(() => {});
    }
    setTimeout(redimensionar, 60);
    setTimeout(redimensionar, 400);
  }

  async function sairDaApresentacao() {
    if (!apresentando) return;
    apresentando = false;
    document.body.classList.remove('modo-apresentacao');
    secao.classList.remove('painel-recolhido');
    barraApresentacao.hidden = true;
    raiz.querySelector('[data-acao="painel"]').textContent = '◂ Painel';
    if (telaCheiaNativa) await enviar('/api/janela/tela-cheia', { ligar: false }).catch(() => {});
    else if (document.fullscreenElement) await document.exitFullscreen().catch(() => {});
    telaCheiaNativa = false;
    setTimeout(redimensionar, 60);
    setTimeout(redimensionar, 400);
  }

  function alternarPainel() {
    const recolhido = secao.classList.toggle('painel-recolhido');
    raiz.querySelector('[data-acao="painel"]').textContent = recolhido ? '▸ Painel' : '◂ Painel';
    setTimeout(redimensionar, 30);
  }

  function aoSairDaTelaCheia() {
    // Esc do navegador (fora da janela do pywebview): a apresentação acaba junto
    if (!document.fullscreenElement && apresentando && !telaCheiaNativa) sairDaApresentacao();
  }

  // ---- Eventos -----------------------------------------------------------------------------------------

  raiz.querySelector('.navegacao').addEventListener('click', (e) => {
    const botao = e.target.closest('button');
    if (!botao) return;
    if (botao.dataset.ir) irPara(botao.dataset.ir);
    if (botao.dataset.acao === 'girar') {
      cg.toggleOrientation();
      mostrarComputador();
    }
  });
  elLances.addEventListener('click', (e) => {
    const botao = e.target.closest('button[data-ply]');
    if (botao) irPara(botao.dataset.ply);
  });
  secao.addEventListener('click', (e) => {
    const acao = e.target.closest('button[data-acao]')?.dataset.acao;
    if (!acao || modo !== 'analise' && !['apresentar', 'sair-apresentacao', 'painel'].includes(acao)) return;
    if (acao === 'computador') {
      computadorLigado = !computadorLigado;
      mostrarComputador();
    }
    if (acao === 'montar') entrarNoEditor();
    if (acao === 'abrir-pgn') abrirPgn();
    if (acao === 'salvar-posicao') salvarPosicao();
    if (acao === 'jogar') {
      const fen = fenVisto();
      if (situacao(new Chess(fen)).resultado) avisar('Nesta posição a partida já terminou.');
      else jogarDaqui({ fen });
    }
    if (acao === 'apagar-desenhos') {
      desenhos.delete(chaveDesenho());
      cg.setShapes([]);
    }
    if (acao === 'copiar-fen') copiar(fenVisto(), 'FEN');
    if (acao === 'copiar-pgn') copiar(textoPgn(), 'PGN');
    if (acao === 'salvar-pgn') salvarPgn();
    if (acao === 'reiniciar' && (historico().length === 0 || confirm('Voltar para a posição inicial? Os lances deste tabuleiro serão apagados.'))) {
      cabecalho = null;
      posicaoSalva = null;
      iniciar(FEN_INICIAL);
    }
    if (acao === 'apresentar') entrarNaApresentacao();
    if (acao === 'sair-apresentacao') sairDaApresentacao();
    if (acao === 'painel') alternarPainel();
  });

  function aoTeclar(e) {
    if (haModalAberto()) return;
    if (e.key === 'Escape' && apresentando) {
      e.preventDefault();
      sairDaApresentacao();
      return;
    }
    if (modo !== 'analise' || escolhendoPromocao) return;
    const alvo = teclaDeNavegacao(e);
    if (alvo) {
      e.preventDefault();
      irPara(alvo);
    }
  }

  document.addEventListener('keydown', aoTeclar);
  document.addEventListener('fullscreenchange', aoSairDaTelaCheia);
  window.addEventListener('resize', redimensionar);

  // A posição pedida no endereço
  if (parametros.has('posicao')) {
    iniciar(FEN_INICIAL);
    abrirPosicaoSalva(parametros.get('posicao'));
  } else if (parametros.has('fen')) {
    let fen = parametros.get('fen');
    try {
      new Chess(fen);
    } catch {
      fen = FEN_INICIAL;
    }
    iniciar(fen, (parametros.get('lances') || '').split(',').filter(Boolean),
      { ver: parametros.has('ver') ? parametros.get('ver') : null });
    if (!parametros.has('ver')) irPara('fim');
  } else {
    iniciar(FEN_INICIAL);
  }
  if (parametros.get('montar') === '1') entrarNoEditor();

  return () => {
    ativo = false;
    if (apresentando) sairDaApresentacao();
    document.removeEventListener('keydown', aoTeclar);
    document.removeEventListener('fullscreenchange', aoSairDaTelaCheia);
    window.removeEventListener('resize', redimensionar);
    cg.destroy();
  };
}
