// Tela de revisão de uma partida (subfase 2.2): navegação pelos lances, lista com as
// classificações da análise (?!, ?, ??), resumo por jogador, gráfico da avaliação, barra de
// avaliação, setas do lance jogado (azul) e do melhor lance (verde) com a linha do computador,
// "Próximo erro meu", "Tentar de novo" (mini-puzzle num erro) e "Jogar daqui".
// Funciona também sem análise: mostra o progresso e se atualiza quando a análise termina.
// Subfase 5.1: "Explicar com IA" no comentário de cada lance (junto da frase automática da 2.3, que
// continua sendo o padrão) e "Resumo da partida" (os 3 principais aprendizados), com a IA opcional.
// Subfase 5.2: a aba "Professor" (chat sobre a posição mostrada, também no "Tentar de novo", em que o
// professor só dá pistas). As perguntas e respostas ficam gravadas com a partida e voltam ao reabrir.
// Subfase 5.3: partidas importadas do Lichess e do Chess.com: o adversário é uma pessoa (nome e rating, "Ver no
// site"), as frases dizem "o adversário" e o "Jogar daqui" começa no nível da última Nova partida.
import { Chessground } from '../../vendor/chessground/chessground.min.js';
import { Chess } from '../../vendor/chess.js/chess.js';
import { avisar, enviar, obter } from '../api.js';
import { montarAnalise } from '../componentes/analise.js';
import { criarChat } from '../componentes/chat-professor.js';
import { criarGrafico } from '../componentes/grafico-avaliacao.js';
import { abrirModal, haModalAberto } from '../componentes/modal.js';
import { escolherPromocao } from '../componentes/promocao.js';
import { sanParaPt } from '../notacao.js';
import { avisoEstadoIa, rotuloOrigem, textoIaHtml } from '../ia-comum.js';
import { chaveDaRevisao, tituloDaRevisao } from '../chat-comum.js';
import { NOME_RITMO, NOME_SITE, formatarData, textoAdversario } from '../partidas-comum.js';
import {
  CLASSES, TENTAVEIS, descreverVantagem, escaparHtml, proximoErro, rotuloLance, temMotivo, textoAvaliacao, textoLinha,
  winsDaPartida,
} from '../revisao-comum.js';
import {
  COR_CG, calcularDestinos, desenharLances, marcarLanceAtual, novoVisto, teclaDeNavegacao,
} from '../tabuleiro-comum.js';

const COR_LETRA = { brancas: 'w', pretas: 'b' };
const NOME_VEZ = { w: 'as brancas', b: 'as pretas' };
const ARTIGO = { imprecisao: 'uma', erro: 'um', capivarada: 'uma' };
const VOLTA_MS = 700; // tempo que um lance errado fica no tabuleiro antes de voltar

function moverUci(jogo, uci) {
  return jogo.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
}

function seta(uci, brush) {
  return { orig: uci.slice(0, 2), dest: uci.slice(2, 4), brush };
}

function selo(classe) {
  const c = CLASSES[classe];
  return `<span class="selo-classe lance-${classe}" title="${c.dica}">${c.nome}${c.simbolo ? ` ${c.simbolo}` : ''}</span>`;
}

export function montar(raiz, parametros) {
  const id = Number(parametros.get('id'));
  raiz.innerHTML = `
    <section class="partida revisao">
      <div class="revisao-tabuleiro">
        <div class="barra-aval" hidden><div class="barra-brancas"></div><span class="barra-texto"></span></div>
        <div class="partida-tabuleiro"><div class="tabuleiro"></div></div>
      </div>
      <aside class="painel painel-revisao">
        <h2 class="painel-titulo">Revisar partida</h2>
        <div class="abas abas-painel" role="tablist">
          <button type="button" class="aba aba-ativa" data-aba="revisao" role="tab" aria-selected="true">Revisão</button>
          <button type="button" class="aba" data-aba="professor" role="tab" aria-selected="false"
            title="Converse com o professor (IA) sobre a posição do tabuleiro">💬 Professor</button>
        </div>
        <div class="aba-conteudo" data-conteudo="revisao">
          <p class="painel-dica painel-info">Carregando…</p>
          <div class="analise-bloco"></div>
          <div class="grafico-caixa" hidden><div class="grafico-svg"></div></div>
          <div class="comentario" aria-live="polite"></div>
          <ol class="lances" aria-label="Lances da partida"></ol>
        </div>
        <div class="aba-conteudo chat-caixa" data-conteudo="professor" hidden></div>
        <div class="navegacao">
          <button type="button" data-ir="inicio" title="Início (Home)" aria-label="Ir para o início">⏮</button>
          <button type="button" data-ir="anterior" title="Lance anterior (←)" aria-label="Lance anterior">◀</button>
          <button type="button" data-ir="proximo" title="Próximo lance (→)" aria-label="Próximo lance">▶</button>
          <button type="button" data-ir="fim" title="Último lance (End)" aria-label="Ir para o último lance">⏭</button>
          <button type="button" data-acao="girar" title="Girar o tabuleiro" aria-label="Girar o tabuleiro">⇅</button>
        </div>
        <div class="acoes acoes-revisao">
          <button type="button" class="botao botao-secundario" data-acao="proximo-erro">Próximo erro meu</button>
          <button type="button" class="botao botao-secundario" data-acao="tentar">Tentar de novo</button>
          <button type="button" class="botao botao-secundario" data-acao="jogar-daqui">Jogar daqui</button>
          <button type="button" class="botao botao-secundario" data-acao="resumo">Resumo da partida</button>
        </div>
      </aside>
    </section>`;

  const elTabuleiro = raiz.querySelector('.tabuleiro');
  const elInfo = raiz.querySelector('.painel-info');
  const elBarra = raiz.querySelector('.barra-aval');
  const elGraficoCaixa = raiz.querySelector('.grafico-caixa');
  const elComentario = raiz.querySelector('.comentario');
  const elLances = raiz.querySelector('.lances');
  const botoes = Object.fromEntries([...raiz.querySelectorAll('.acoes-revisao [data-acao]')]
    .map((b) => [b.dataset.acao, b]));

  let partida = null; // estado da partida vindo do servidor
  let movimentos = []; // lances da partida (chess.js, com before/after)
  let fens = []; // fens[k] = posição depois de k lances
  let analise = null;
  let porPly = new Map(); // ply -> lance analisado
  let visto = 0;
  let tentativa = null; // "Tentar de novo" em andamento
  let desmontado = false;
  let desmontarAnalise = () => {};
  let escolhendoPromocao = false;
  let aba = 'revisao'; // revisao | professor
  // IA (5.1): o estado (ligada, provedores com chave), as explicações prontas por lance, os pedidos em
  // andamento e a última mensagem de falha de cada lance
  let iaEstado = null;
  const iaLances = new Map();
  const iaPedindo = new Set();
  const iaFalhas = new Map();

  const cg = Chessground(elTabuleiro, {
    coordinates: true,
    highlight: { lastMove: true, check: true },
    animation: { enabled: true, duration: 200 },
    premovable: { enabled: false },
    drawable: { enabled: true },
    movable: { free: false, showDests: true, events: { after: aoMoverTentativa } },
  });
  const grafico = criarGrafico(raiz.querySelector('.grafico-svg'), { aoEscolher: (ply) => irPara(ply) });
  const elPainel = raiz.querySelector('.painel-revisao');
  const chat = criarChat(raiz.querySelector('.chat-caixa'), {
    contexto: contextoDoChat,
    perguntar: (pergunta, _historico, chave) => {
      const [ply, tentou] = chave.split(':').map(Number);
      return enviar(`/api/partidas/${id}/chat`, { ply, tentativa: Boolean(tentou), pergunta });
    },
    outras: outrasConversas,
    aoIr: irParaConversa,
  });

  // ---- Dados ----------------------------------------------------------------------------

  async function carregar() {
    try {
      partida = await obter(`/api/partidas/${id}`);
    } catch (erro) {
      if (!desmontado) elInfo.textContent = erro.message;
      return;
    }
    if (desmontado) return;
    const jogo = new Chess(partida.fen_inicial);
    for (const l of partida.lances) moverUci(jogo, l.uci);
    movimentos = jogo.history({ verbose: true });
    fens = [partida.fen_inicial, ...movimentos.map((m) => m.after)];
    visto = movimentos.length;
    cg.set({ orientation: partida.cor_jogador === 'brancas' ? 'white' : 'black' });
    const fim = partida.fim ? `${partida.fim.titulo} (${partida.fim.motivo})` : 'Partida em andamento';
    const daqui = partida.fen_inicial === new Chess().fen() ? '' : ' · começou de uma posição';
    const data = formatarData(partida.iniciada_em).slice(0, 10);
    const a = partida.adversario;
    // Exportar o PGN (8.1): copiar ou salvar o arquivo pelo servidor
    const pgn = ' · <button type="button" class="botao-texto botao-link-site" data-acao="pgn" '
      + 'title="Copiar o PGN ou salvar um arquivo .pgn">Exportar PGN</button>';
    if (a?.de_outros) {
      // Partida de outras pessoas, aberta de um arquivo PGN (8.1): os dois nomes, sem "você"
      elInfo.innerHTML = `${data} · Arquivo PGN · <strong>${escaparHtml(textoAdversario(partida))}</strong>${daqui}`
        + `<br><strong>${escaparHtml(fim)}</strong>${pgn}`;
      botoes['proximo-erro'].textContent = 'Próximo erro das brancas';
    } else if (a?.humano) {
      const ritmo = a.ritmo ? ` ${escaparHtml(NOME_RITMO[a.ritmo] || a.ritmo)}` : '';
      const rating = a.rating ? ` (${a.rating})` : '';
      const link = a.link ? ` <button type="button" class="botao-texto botao-link-site" data-acao="abrir-link"
        title="Abre a partida no navegador">Ver no ${escaparHtml(NOME_SITE[partida.origem])}</button>` : '';
      // Duas linhas, como nas partidas do app (a cor do jogador já aparece no tabuleiro e na lista)
      elInfo.innerHTML = `${data} · ${escaparHtml(NOME_SITE[partida.origem])}${ritmo} · contra `
        + `<strong>${escaparHtml(a.nome)}</strong>${rating}${daqui}`
        + `<br><strong>${escaparHtml(fim)}</strong>${link ? ` ·${link}` : ''}${pgn}`;
    } else {
      const n = partida.nivel;
      elInfo.innerHTML = `${data} · Nível ${n.numero} (${n.nome}) · você de `
        + `${partida.cor_jogador}${daqui}<br><strong>${fim}</strong>${partida.fim ? pgn : ''}`;
    }
    desenharLista();
    atualizar();
    carregarChat();
    desmontarAnalise = montarAnalise(raiz.querySelector('.analise-bloco'),
      { id, corJogador: partida.cor_jogador, terminada: Boolean(partida.fim) && partida.lances.length > 0,
        nomeAdversario: partida.adversario?.de_outros ? 'Pretas' : partida.adversario?.humano ? 'Adversário' : 'Computador',
        nomeJogador: partida.adversario?.de_outros ? 'Brancas' : 'Você' },
      aoMudarAnalise);
  }

  // Cada resposta da análise: só redesenha quando chega uma análise nova (não a cada progresso)
  function aoMudarAnalise(situacao) {
    const nova = situacao.analise;
    if (!nova || desmontado || nova.analisada_em === analise?.analisada_em) return;
    if (nova.lances.length !== movimentos.length) return;
    analise = nova;
    porPly = new Map(nova.lances.map((l) => [l.ply, l]));
    elGraficoCaixa.hidden = false;
    elBarra.hidden = false;
    desenharLista();
    grafico.desenhar(winsDaPartida(nova.lances), nova.lances, (l) => rotuloLance(l.ply, l.san, partida.fen_inicial));
    atualizar();
    carregarIa();
  }

  // As explicações da IA já guardadas (as que ainda valem para esta análise) e o estado da IA
  async function carregarIa() {
    let r;
    try {
      r = await obter(`/api/partidas/${id}/ia`);
    } catch {
      return; // sem IA a revisão continua igual
    }
    if (desmontado) return;
    iaEstado = r.ia;
    iaLances.clear();
    for (const [ply, explicacao] of Object.entries(r.lances)) iaLances.set(Number(ply), explicacao);
    if (!tentativa) desenharComentario();
  }

  // ---- Chat com o professor (5.2) ------------------------------------------------------------

  async function carregarChat() {
    let r;
    try {
      r = await obter(`/api/partidas/${id}/chat`);
    } catch {
      return; // sem o chat a revisão continua igual
    }
    if (desmontado) return;
    chat.definirEstado(r.ia);
    chat.carregar(r.mensagens, (m) => chaveDaRevisao(m.ply, m.tentativa));
  }

  // "5. Dg4??" (o lance que levou à posição depois de `ply` lances)
  function rotuloDaPosicao(ply) {
    if (ply === 0) return 'a posição inicial';
    const l = porPly.get(ply);
    return `${rotuloLance(ply, movimentos[ply - 1].san, partida.fen_inicial)}${l ? CLASSES[l.classificacao].simbolo : ''}`;
  }

  function contextoDoChat() {
    if (!partida) return null;
    if (!partida.fim) {
      return { chave: 'andamento', titulo: 'Partida em andamento.',
        bloqueio: 'O professor conversa sobre partidas terminadas. Termine a partida primeiro.' };
    }
    if (tentativa) {
      return { chave: chaveDaRevisao(tentativa.ply - 1, true), escondida: true,
        titulo: tituloDaRevisao(tentativa.ply - 1, rotuloDaPosicao(tentativa.ply), true) };
    }
    return { chave: chaveDaRevisao(visto, false), titulo: tituloDaRevisao(visto, rotuloDaPosicao(visto), false) };
  }

  function outrasConversas() {
    const atual = contextoDoChat()?.chave;
    return chat.chaves().filter((c) => c !== atual).map((c) => {
      const [ply, tentou] = c.split(':').map(Number);
      return { chave: c, rotulo: tentou ? `Tentar de novo em ${rotuloDaPosicao(ply + 1)}` : rotuloDaPosicao(ply) };
    }).slice(0, 8);
  }

  function irParaConversa(chave) {
    const [ply, tentou] = chave.split(':').map(Number);
    if (!tentou) return irPara(ply);
    irPara(ply + 1);
    iniciarTentativa();
  }

  function mostrarAba(nova) {
    aba = nova;
    for (const b of raiz.querySelectorAll('[data-aba]')) {
      b.classList.toggle('aba-ativa', b.dataset.aba === aba);
      b.setAttribute('aria-selected', String(b.dataset.aba === aba));
    }
    for (const c of raiz.querySelectorAll('[data-conteudo]')) c.hidden = c.dataset.conteudo !== aba;
    raiz.querySelector('.acoes-revisao').hidden = aba === 'professor';
    elPainel.classList.toggle('painel-com-chat', aba === 'professor');
    chat.atualizar();
    if (aba === 'professor') chat.focar();
  }

  function marcas() {
    return movimentos.map((_, i) => {
      const l = porPly.get(i + 1);
      if (!l) return null;
      const c = CLASSES[l.classificacao];
      return { simbolo: c.simbolo, classe: `lance-${l.classificacao}`, titulo: c.nome };
    });
  }

  function desenharLista() {
    desenharLances(elLances, movimentos.map((m) => m.san), visto, partida.fim?.resultado,
      { fenInicial: partida.fen_inicial, marcas: marcas() });
  }

  // ---- Posição mostrada -------------------------------------------------------------------

  function atualizar() {
    if (!partida) return;
    if (tentativa) return desenharTentativa();
    const fen = fens[visto];
    const posicao = new Chess(fen);
    const ultimo = movimentos[visto - 1];
    const lance = porPly.get(visto);
    cg.set({
      fen,
      turnColor: COR_CG[posicao.turn()],
      lastMove: ultimo ? [ultimo.from, ultimo.to] : undefined,
      check: posicao.inCheck() ? COR_CG[posicao.turn()] : false,
      movable: { color: undefined, dests: new Map() },
    });
    const formas = [];
    if (lance) {
      formas.push(seta(lance.uci, 'blue'));
      if (lance.melhor_uci && lance.melhor_uci !== lance.uci) formas.push(seta(lance.melhor_uci, 'green'));
    }
    cg.setAutoShapes(formas);
    marcarLanceAtual(elLances, visto, movimentos.length);
    grafico.marcar(visto);
    desenharBarra(visto);
    desenharComentario();
    desenharBotoes(posicao);
    chat.atualizar();
  }

  // Barra de avaliação: a parte clara é a chance de vitória das brancas (win%), não os centipeões
  // `ply`: a posição depois de quantos lances
  function desenharBarra(ply) {
    if (!analise || !analise.lances.length) return;
    const lance = porPly.get(ply);
    const win = ply === 0 ? analise.lances[0].win_antes : lance.win_depois;
    const aval = ply === 0 ? analise.lances[0].aval_antes : lance.aval_depois;
    const invertida = cg.state.orientation === 'black';
    elBarra.classList.toggle('barra-invertida', invertida);
    elBarra.querySelector('.barra-brancas').style.height = `${win}%`;
    const texto = elBarra.querySelector('.barra-texto');
    texto.textContent = textoAvaliacao(aval);
    // O número fica na ponta de quem está melhor
    const brancasMelhor = win >= 50;
    texto.classList.toggle('barra-texto-claro', !brancasMelhor);
    texto.classList.toggle('barra-texto-baixo', brancasMelhor !== invertida);
    elBarra.title = `Avaliação do computador: ${texto.textContent}. ${descreverVantagem(win)} `
      + `(Chance de vitória das brancas: ${Math.round(win)}%.)`;
  }

  function quem(lance) {
    if (partida.adversario?.de_outros) return lance.cor === 'brancas' ? 'As brancas' : 'As pretas';
    if (lance.cor === partida.cor_jogador) return 'Você';
    return partida.adversario?.humano ? 'O adversário' : 'O computador';
  }

  function desenharComentario() {
    const linhas = [];
    if (visto === 0) {
      linhas.push('<p><strong>Posição inicial.</strong> Use as setas ← → do teclado, clique num lance ou no gráfico.</p>');
      if (analise?.lances.length) linhas.push(`<p class="comentario-suave">${descreverVantagem(analise.lances[0].win_antes)}</p>`);
      elComentario.innerHTML = linhas.join('');
      return;
    }
    const m = movimentos[visto - 1];
    const lance = porPly.get(visto);
    if (!lance) {
      linhas.push(`<p><strong>${rotuloLance(visto, m.san, partida.fen_inicial)}</strong></p>`);
      linhas.push('<p class="comentario-suave">Depois da análise, aqui aparece se o lance foi bom e qual era o melhor.</p>');
      elComentario.innerHTML = linhas.join('');
      return;
    }
    const c = CLASSES[lance.classificacao];
    linhas.push(`<p><strong>${rotuloLance(visto, lance.san, partida.fen_inicial)}${c.simbolo}</strong> ${selo(lance.classificacao)}</p>`);
    const melhor = lance.melhor_san ? sanParaPt(lance.melhor_san) : null;
    if (lance.classificacao === 'melhor') {
      linhas.push(`<p>${quem(lance)} ${partida.adversario?.de_outros ? "jogaram" : "jogou"} o mesmo lance que o computador escolheria.</p>`);
    } else if (melhor) {
      const antes = lance.cor === 'brancas' ? lance.win_antes : 100 - lance.win_antes;
      const depois = lance.cor === 'brancas' ? lance.win_depois : 100 - lance.win_depois;
      const chance = lance.classificacao === 'bom' || Math.round(antes) === Math.round(depois) ? ''
        : ` A chance de vitória de quem jogou caiu de ${Math.round(antes)}% para ${Math.round(depois)}%.`;
      linhas.push(`<p>Melhor era <strong>${melhor}</strong> (seta verde; a azul é o lance jogado).${chance}</p>`);
    }
    // Subfase 2.3: o porquê, a partir dos motivos táticos (vazio quando não há um motivo seguro)
    if (lance.explicacao) linhas.push(`<p class="comentario-motivo">${escaparHtml(lance.explicacao)}</p>`);
    // Os avisos de mate só quando a frase ainda não fala do mate
    if (lance.mate_perdido && !temMotivo(lance, 'mate', 'melhor')) {
      linhas.push('<p class="comentario-alerta">Havia um xeque-mate forçado, e ele escapou.</p>');
    }
    if (lance.mate_permitido && !temMotivo(lance, 'mate', 'jogado')) {
      linhas.push('<p class="comentario-alerta">Este lance deixou o adversário com um xeque-mate forçado.</p>');
    }
    if (lance.pv_san) {
      linhas.push(`<p class="comentario-linha"><span>Linha do computador:</span> ${textoLinha(lance.pv_san, fens[visto - 1])}</p>`);
    }
    linhas.push(htmlIa(visto));
    elComentario.innerHTML = linhas.join('');
  }

  // ---- IA (5.1) ------------------------------------------------------------------------------

  const LINK_CONFIG = '<a href="#/configuracoes">Abrir Configurações</a>';

  function htmlFalha(texto) {
    const config = /desligada|chave/i.test(texto) ? ` ${LINK_CONFIG}` : '';
    return `<p class="comentario-alerta">${escaparHtml(texto)}${config}</p>`;
  }

  function htmlIa(ply) {
    const pronta = iaLances.get(ply);
    const falha = iaFalhas.has(ply) ? htmlFalha(iaFalhas.get(ply)) : '';
    if (iaPedindo.has(ply)) {
      return '<p class="comentario-suave status-pensando comentario-ia-pensando">O professor (IA) está escrevendo…</p>';
    }
    if (pronta) {
      const avisos = (pronta.avisos || []).map((a) => `<p class="comentario-ia-aviso">${escaparHtml(a)}</p>`).join('');
      return `<div class="comentario-ia">
        <p class="comentario-ia-rotulo">${escaparHtml(rotuloOrigem(pronta))}
          <button type="button" class="botao-texto" data-ia="refazer" title="Pede outra explicação à IA (gasta a cota do provedor)">explicar de novo</button></p>
        ${textoIaHtml(pronta.texto)}${avisos}</div>${falha}`;
    }
    const falta = avisoEstadoIa(iaEstado);
    const dica = falta ? `${falta} Ligue em Configurações.`
      : 'A IA explica este lance como um professor, a partir da análise do computador.';
    return `${falha}<div class="acoes acoes-ia"><button type="button" class="botao botao-secundario" data-ia="explicar"
      title="${escaparHtml(dica)}">✦ Explicar com IA</button></div>`;
  }

  async function explicarComIa(ply, refazer = false) {
    if (iaPedindo.has(ply)) return;
    iaPedindo.add(ply);
    iaFalhas.delete(ply);
    if (visto === ply && !tentativa) desenharComentario();
    let r = null;
    try {
      r = await enviar(`/api/partidas/${id}/ia/explicar`, { ply, refazer });
    } catch (erro) {
      iaFalhas.set(ply, erro.message);
    } finally {
      iaPedindo.delete(ply);
    }
    if (desmontado) return;
    if (r?.origem === 'ia') iaLances.set(ply, r);
    else if (r) iaFalhas.set(ply, r.mensagem || 'A IA não respondeu agora.');
    if (visto === ply && !tentativa) desenharComentario();
  }

  // "Resumo da partida": abre um modal e preenche quando a resposta chega
  async function mostrarResumo() {
    const caixa = document.createElement('div');
    caixa.className = 'resumo-ia';
    abrirModal({ titulo: 'Resumo da partida', conteudo: caixa, botoes: [{ texto: 'Fechar', valor: null }] });

    async function preencher(refazer) {
      caixa.innerHTML = '<p class="comentario-suave status-pensando">O professor está lendo a partida…</p>';
      let r;
      try {
        r = await enviar(`/api/partidas/${id}/ia/resumo`, { refazer });
      } catch (erro) {
        caixa.innerHTML = htmlFalha(erro.message);
        return;
      }
      const titulo = r.origem === 'ia' ? 'Os 3 principais aprendizados' : 'O que mais custou nesta partida';
      const avisos = (r.avisos || []).map((a) => `<p class="comentario-ia-aviso">${escaparHtml(a)}</p>`).join('');
      caixa.innerHTML = `
        <p class="comentario-ia-rotulo">${titulo} · ${escaparHtml(rotuloOrigem(r))}</p>
        <div class="resumo-ia-texto">${textoIaHtml(r.texto)}</div>
        ${avisos}${r.mensagem ? htmlFalha(r.mensagem) : ''}
        ${r.origem === 'ia' ? '<button type="button" class="botao-texto" data-resumo="refazer" title="Pede outro resumo à IA (gasta a cota do provedor)">Fazer de novo</button>' : ''}`;
    }
    caixa.addEventListener('click', (e) => {
      if (e.target.closest('[data-resumo="refazer"]')) preencher(true);
    });
    preencher(false);
  }

  function podeTentar() {
    const lance = porPly.get(visto);
    return Boolean(lance && lance.cor === partida.cor_jogador && TENTAVEIS.includes(lance.classificacao));
  }

  function desenharBotoes(posicao) {
    const erro = analise ? proximoErro(analise.lances, partida.cor_jogador, visto) : null;
    botoes['proximo-erro'].disabled = erro === null;
    botoes['proximo-erro'].title = !analise ? 'Precisa da análise da partida.'
      : erro === null ? 'Nenhum erro seu nesta partida. Muito bem!' : 'Pula para o seu próximo erro ou capivarada.';
    botoes.tentar.disabled = !podeTentar();
    botoes.tentar.title = !analise ? 'Precisa da análise da partida.'
      : podeTentar() ? 'Volte para antes deste lance e tente achar um lance melhor.'
      : 'Vá até uma imprecisão, erro ou capivarada sua (?!, ? ou ??) para tentar de novo.';
    const terminou = posicao.isCheckmate() || posicao.isStalemate() || posicao.isInsufficientMaterial();
    botoes['jogar-daqui'].disabled = terminou;
    botoes['jogar-daqui'].title = terminou ? 'Nesta posição a partida já acabou.'
      : 'Começa uma partida nova a partir da posição do tabuleiro.';
    botoes.resumo.disabled = !analise;
    botoes.resumo.title = !analise ? 'Precisa da análise da partida.'
      : 'Os 3 principais aprendizados da partida (com a IA, se estiver ligada).';
  }

  function irPara(alvo) {
    if (!partida) return;
    tentativa = null;
    visto = novoVisto(alvo, visto, movimentos.length);
    atualizar();
  }

  // ---- Tentar de novo ---------------------------------------------------------------------

  function iniciarTentativa() {
    if (!podeTentar()) return;
    const lance = porPly.get(visto);
    tentativa = { ply: visto, lance, fen: fens[visto - 1], jogo: new Chess(fens[visto - 1]), estado: 'pensando',
      retorno: null, mostrar: null, tentou: 0 };
    atualizar();
  }

  function desenharTentativa() {
    const t = tentativa;
    const anterior = movimentos[t.ply - 2];
    const vez = t.jogo.turn();
    const minha = COR_LETRA[partida.cor_jogador];
    const podeMover = t.estado === 'pensando' && vez === minha;
    cg.set({
      fen: t.jogo.fen(),
      turnColor: COR_CG[vez],
      lastMove: t.mostrar ? [t.mostrar.slice(0, 2), t.mostrar.slice(2, 4)] : anterior ? [anterior.from, anterior.to] : undefined,
      check: t.jogo.inCheck() ? COR_CG[vez] : false,
      movable: { color: podeMover ? COR_CG[vez] : undefined, dests: podeMover ? calcularDestinos(t.jogo) : new Map() },
    });
    const formas = [];
    if (t.estado === 'revelada') formas.push(seta(t.lance.uci, 'blue'));
    const melhor = t.lance.melhor_uci;
    if (melhor && (t.estado === 'revelada' || (t.estado === 'acertou' && t.mostrar !== melhor))) {
      formas.push(seta(melhor, 'green'));
    }
    cg.setAutoShapes(formas);
    marcarLanceAtual(elLances, t.ply, movimentos.length);
    grafico.marcar(t.ply - 1);
    desenharBarra(t.ply - 1);

    const jogado = `${rotuloLance(t.ply, t.lance.san, partida.fen_inicial)}${CLASSES[t.lance.classificacao].simbolo}`;
    const partes = [`<p><strong>Tente de novo.</strong> Na partida, você jogou <strong>${jogado}</strong>.</p>`];
    if (t.estado === 'pensando' || t.estado === 'conferindo') {
      partes.push(`<p>Ache um lance melhor para ${NOME_VEZ[COR_LETRA[t.lance.cor]]}: mova uma peça no tabuleiro.</p>`);
    }
    if (t.estado === 'conferindo') partes.push('<p class="comentario-suave status-pensando">Conferindo o seu lance…</p>');
    if (t.retorno) partes.push(`<p class="${t.retorno.classe}">${t.retorno.texto}</p>`);
    if ((t.estado === 'acertou' || t.estado === 'revelada') && t.lance.pv_san) {
      partes.push(`<p class="comentario-linha"><span>Linha do computador:</span> ${textoLinha(t.lance.pv_san, t.fen)}</p>`);
    }
    const acoes = [];
    if (t.estado === 'pensando' || t.estado === 'conferindo') {
      acoes.push(`<button type="button" class="botao botao-secundario" data-tentativa="revelar" ${t.estado === 'conferindo' ? 'disabled' : ''}>Ver a resposta</button>`);
    }
    acoes.push('<button type="button" class="botao" data-tentativa="sair">Voltar à revisão</button>');
    partes.push(`<div class="acoes">${acoes.join('')}</div>`);
    elComentario.innerHTML = partes.join('');
    // Durante a tentativa, "Jogar daqui" começa da posição de antes do erro
    botoes.tentar.disabled = true;
    botoes['jogar-daqui'].disabled = false;
    botoes['jogar-daqui'].title = 'Começa uma partida nova a partir da posição de antes do erro.';
    chat.atualizar();
  }

  async function aoMoverTentativa(origem, destino) {
    const t = tentativa;
    if (!t || t.estado !== 'pensando') return;
    const peca = t.jogo.get(origem);
    let promocao = '';
    if (peca?.type === 'p' && (destino[1] === '8' || destino[1] === '1')) {
      escolhendoPromocao = true;
      promocao = await escolherPromocao(elTabuleiro, peca.color);
      escolhendoPromocao = false;
      if (!promocao) return atualizar();
    }
    const uci = origem + destino + promocao;
    if (aba === 'professor') mostrarAba('revisao'); // o retorno do lance aparece na aba da revisão
    try {
      moverUci(t.jogo, uci);
    } catch {
      return atualizar();
    }
    t.estado = 'conferindo';
    t.retorno = null;
    t.mostrar = uci;
    t.tentou += 1;
    atualizar();
    let r;
    try {
      r = await enviar(`/api/partidas/${id}/analise/tentativa`, { ply: t.ply, uci });
    } catch (erro) {
      if (tentativa !== t) return;
      avisar(erro.message);
      voltarPeca(t);
      return;
    }
    if (tentativa !== t) return;
    const san = sanParaPt(r.san);
    const melhor = t.lance.melhor_san ? sanParaPt(t.lance.melhor_san) : '';
    if (r.acertou) {
      t.estado = 'acertou';
      const extra = r.melhor ? 'É exatamente o lance que o computador escolheu.'
        : `${CLASSES[r.classificacao].nome}! O computador preferia ${melhor}.`;
      t.retorno = { classe: 'comentario-ok', texto: `Muito bem: <strong>${san}</strong>. ${extra}${r.melhor ? '' : ' (seta verde)'}` };
      atualizar();
      return;
    }
    if (r.igual_ao_jogado) {
      t.retorno = { classe: 'comentario-alerta', texto: 'Esse foi o lance da partida. Procure outro!' };
    } else {
      const c = `${ARTIGO[r.classificacao]} ${CLASSES[r.classificacao].nome.toLowerCase()} (${CLASSES[r.classificacao].simbolo})`;
      // A explicação (2.3) diz o porquê, sem revelar o melhor lance; o aviso de mate só se ela não falar dele
      const mate = r.mate_permitido && !temMotivo(r, 'mate', 'jogado') ? ' Ele deixaria o adversário com um xeque-mate.'
        : r.mate_perdido ? ' Havia um xeque-mate, e ele escaparia.' : '';
      const porque = `${r.explicacao ? ` ${escaparHtml(r.explicacao)}` : ''}${mate}`;
      const comeco = r.melhorou ? `<strong>${san}</strong> é melhor que o lance da partida, mas ainda seria ${c}.`
        : `<strong>${san}</strong> também não é bom: seria ${c}.`;
      t.retorno = { classe: 'comentario-alerta', texto: `${comeco}${porque} Tente outro lance.` };
    }
    voltarPeca(t);
  }

  // Mostra o lance tentado por um instante e volta a peça para tentar de novo
  function voltarPeca(t) {
    atualizar();
    setTimeout(() => {
      if (tentativa !== t || desmontado) return;
      t.jogo = new Chess(t.fen);
      t.mostrar = null;
      t.estado = 'pensando';
      atualizar();
    }, VOLTA_MS);
  }

  function revelar() {
    const t = tentativa;
    if (!t || t.estado === 'conferindo') return;
    t.jogo = new Chess(t.fen);
    t.mostrar = null;
    t.estado = 'revelada';
    const melhor = t.lance.melhor_san ? sanParaPt(t.lance.melhor_san) : '?';
    t.retorno = { classe: 'comentario-suave', texto: `A resposta: <strong>${melhor}</strong> (seta verde). A seta azul é o lance da partida.` };
    atualizar();
  }

  // ---- Jogar daqui ---------------------------------------------------------------------------

  let niveis = null;
  // `ply`: a posição depois de quantos lances da partida
  async function jogarDaqui(ply) {
    const fen = fens[ply];
    try {
      niveis ??= await obter('/api/niveis');
    } catch (erro) {
      avisar(erro.message);
      return;
    }
    if (desmontado) return;
    const form = document.createElement('form');
    form.className = 'ajustes';
    const opcoes = (lista, atual) => lista.map(([valor, texto]) => `<option value="${valor}" ${valor === atual ? 'selected' : ''}>${texto}</option>`).join('');
    // Numa partida importada não há nível nem modo: valem os da última Nova partida
    const nivelInicial = partida.nivel?.numero ?? niveis.ultima_escolha?.nivel ?? 1;
    const modoInicial = ['treino', 'livre'].includes(partida.modo) ? partida.modo : (niveis.ultima_escolha?.modo || 'treino');
    form.innerHTML = `
      <label class="ajuste"><span>Contra qual nível?</span>
        <select name="nivel">${opcoes(niveis.niveis.map((n) => [n.numero, `${n.numero} · ${n.nome} (${n.elo})`]), nivelInicial)}</select></label>
      <label class="ajuste"><span>Suas peças</span>
        <select name="cor">${opcoes([['brancas', 'Brancas'], ['pretas', 'Pretas']], partida.cor_jogador)}</select></label>
      <label class="ajuste"><span>Modo</span>
        <select name="modo">${opcoes([['treino', 'Treino (com ajudas)'], ['livre', 'Livre (sem ajudas)']], modoInicial)}</select></label>
      <label class="ajuste"><span>Relógio</span>
        <select name="relogio">${opcoes([['', 'Sem relógio'], ...niveis.relogios.map((r) => [r, r])], '')}</select></label>`;
    const vez = new Chess(fen).turn();
    const onde = ply === 0 ? 'na posição inicial desta partida'
      : `na posição depois de ${rotuloLance(ply, movimentos[ply - 1].san, partida.fen_inicial)}`;
    const escolha = await abrirModal({
      titulo: 'Jogar daqui',
      texto: `Uma partida nova começa ${onde}, com ${NOME_VEZ[vez]} na vez. Esta partida continua salva como está.`,
      conteudo: form,
      botoes: [
        { texto: 'Começar', valor: true },
        { texto: 'Cancelar', valor: null, classe: 'botao-texto' },
      ],
    });
    if (!escolha || desmontado) return;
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
    } catch (erro) {
      avisar(erro.message);
    }
  }

  // ---- Exportar o PGN (8.1) ------------------------------------------------------------------

  async function exportarPgn() {
    const escolha = await abrirModal({
      titulo: 'Exportar o PGN',
      texto: 'O PGN é o formato de texto que todo programa de xadrez abre (Lichess, Chess.com, ChessBase…).',
      botoes: [
        { texto: 'Copiar o texto', valor: 'copiar', classe: 'botao-secundario' },
        { texto: 'Salvar um arquivo .pgn', valor: 'salvar' },
        { texto: 'Cancelar', valor: null, classe: 'botao-texto' },
      ],
    });
    if (!escolha || desmontado) return;
    try {
      if (escolha === 'copiar') {
        const { pgn } = await obter(`/api/partidas/${id}/pgn`);
        try {
          await navigator.clipboard.writeText(pgn);
          avisar('PGN copiado. Cole onde quiser (Ctrl+V).');
        } catch {
          const campo = document.createElement('textarea');
          campo.className = 'campo-copiar';
          campo.readOnly = true;
          campo.rows = 10;
          campo.value = pgn;
          setTimeout(() => campo.select(), 50);
          await abrirModal({ titulo: 'Copiar o PGN', texto: 'Selecione o texto e aperte Ctrl+C.', conteudo: campo,
            botoes: [{ texto: 'Fechar', valor: null }] });
        }
        return;
      }
      const r = await enviar(`/api/partidas/${id}/pgn/salvar`);
      const mostrar = await abrirModal({ titulo: 'PGN salvo', texto: `O arquivo "${r.nome}" foi gravado ${r.onde}.`,
        botoes: [{ texto: 'Mostrar o arquivo', valor: true, classe: 'botao-secundario' }, { texto: 'Fechar', valor: null }] });
      if (mostrar) await enviar('/api/pgn/abrir-pasta');
    } catch (erro) {
      avisar(erro.message);
    }
  }

  // ---- Eventos -----------------------------------------------------------------------------

  // "Ver no Lichess/Chess.com" (5.3): o servidor abre o link gravado no navegador do sistema
  elInfo.addEventListener('click', async (e) => {
    if (e.target.closest('[data-acao="pgn"]')) {
      exportarPgn();
      return;
    }
    if (!e.target.closest('[data-acao="abrir-link"]')) return;
    try {
      await enviar(`/api/partidas/${id}/abrir-link`);
      avisar('A partida foi aberta no navegador.');
    } catch (erro) {
      avisar(erro.message);
    }
  });

  raiz.querySelector('.abas-painel').addEventListener('click', (e) => {
    const b = e.target.closest('[data-aba]');
    if (b) mostrarAba(b.dataset.aba);
  });
  raiz.querySelector('.navegacao').addEventListener('click', (e) => {
    const b = e.target.closest('button[data-ir]');
    if (b) irPara(b.dataset.ir);
    if (e.target.closest('button[data-acao="girar"]') && partida) {
      cg.toggleOrientation();
      desenharBarra(tentativa ? tentativa.ply - 1 : visto);
    }
  });
  elLances.addEventListener('click', (e) => {
    const b = e.target.closest('button[data-ply]');
    if (b) irPara(b.dataset.ply);
  });
  elComentario.addEventListener('click', (e) => {
    const acao = e.target.closest('button[data-tentativa]')?.dataset.tentativa;
    if (acao === 'revelar') revelar();
    if (acao === 'sair') irPara(tentativa?.ply ?? visto);
    const ia = e.target.closest('button[data-ia]')?.dataset.ia;
    if (ia && !tentativa) explicarComIa(visto, ia === 'refazer');
  });
  raiz.querySelector('.acoes-revisao').addEventListener('click', (e) => {
    const acao = e.target.closest('button[data-acao]')?.dataset.acao;
    if (!acao || !partida) return;
    if (acao === 'proximo-erro') {
      const ply = analise ? proximoErro(analise.lances, partida.cor_jogador, tentativa ? tentativa.ply : visto) : null;
      if (ply === null) avisar('Nenhum erro seu nesta partida. Muito bem!');
      else irPara(ply);
    }
    if (acao === 'tentar') iniciarTentativa();
    if (acao === 'jogar-daqui') jogarDaqui(tentativa ? tentativa.ply - 1 : visto);
    if (acao === 'resumo' && analise) mostrarResumo();
  });

  function aoTeclar(evento) {
    if (escolhendoPromocao || haModalAberto()) return;
    const alvo = teclaDeNavegacao(evento);
    if (alvo) {
      evento.preventDefault();
      irPara(alvo);
    }
  }
  const aoRedimensionar = () => document.body.dispatchEvent(new Event('chessground.resize'));
  document.addEventListener('keydown', aoTeclar);
  window.addEventListener('resize', aoRedimensionar);
  carregar();

  return () => {
    desmontado = true;
    document.removeEventListener('keydown', aoTeclar);
    window.removeEventListener('resize', aoRedimensionar);
    desmontarAnalise();
    grafico.limpar();
    cg.destroy();
  };
}
