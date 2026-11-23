// Tela de Configurações (subfase 5.1): a IA opcional (OpenRouter, NVIDIA e Groq: chave, modelo,
// "Testar conexão", ordem de prioridade, liga/desliga, tempo de espera) e a análise das partidas
// (automática e profundidade). Tudo é gravado em dados/config.json pelo servidor.
// Subfase 5.3: os nomes de usuário do Lichess e do Chess.com, para "Importar novas partidas" (Minhas partidas).
// A chave digitada vai só para o servidor local; a tela nunca recebe a chave de volta.
// Subfase 6.1: o tamanho das letras (vale para todas as telas, na hora) e os backups ("Fazer backup agora").
// Subfase 7.1: "Gerar relatório de problema" (um .zip na área de trabalho, sem nada pessoal) e "Sobre o app"
// (versão, créditos e licenças, com o texto de cada licença num modal).
// Subfase 7.3: "Boas-vindas" (o resumo das respostas e "Responder de novo") e, no Sobre, as novidades de cada versão.
import { avisar, enviar, obter } from '../api.js';
import { resumoRespostas } from '../boas-vindas-comum.js';
import { abrirModal } from '../componentes/modal.js';
import { mostrarNovidades } from '../componentes/novidades.js';
import { aplicarFonte, opcoesFonte, resumoBackups, textoDataBackup, textoTamanho } from '../config-comum.js';
import { moverNaOrdem, textoChave, textoProfundidade } from '../ia-comum.js';
import { textoConta } from '../partidas-comum.js';
import { escaparHtml } from '../revisao-comum.js';

function htmlProvedor(p, posicao, total) {
  return `
    <article class="provedor" data-id="${p.id}">
      <header class="provedor-topo">
        <span class="provedor-ordem" title="Ordem de prioridade">${posicao + 1}º</span>
        <h4>${escaparHtml(p.nome)}</h4>
        <span class="selo ${p.chave_configurada ? 'selo-ok' : 'selo-neutro'}">${escaparHtml(textoChave(p))}</span>
        <span class="provedor-mover">
          <button type="button" class="botao-ajuda" data-mover="-1" ${posicao === 0 ? 'disabled' : ''} title="Tentar antes" aria-label="Subir ${escaparHtml(p.nome)} na ordem">▲</button>
          <button type="button" class="botao-ajuda" data-mover="1" ${posicao === total - 1 ? 'disabled' : ''} title="Tentar depois" aria-label="Descer ${escaparHtml(p.nome)} na ordem">▼</button>
        </span>
      </header>
      <label class="campo"><span>Chave de API</span>
        <input type="password" name="chave" autocomplete="off" spellcheck="false"
          placeholder="${p.chave_configurada ? 'Deixe vazio para manter a chave atual' : 'Cole aqui a chave'}"></label>
      <p class="campo-dica">Crie uma chave gratuita em <strong>${escaparHtml(p.site)}</strong> e cole aqui.
        ${p.chave_configurada ? '<button type="button" class="botao-texto" data-acao="apagar">Apagar a chave</button>' : ''}</p>
      <label class="campo"><span>Modelo</span>
        <input type="text" name="modelo" value="${escaparHtml(p.modelo)}" spellcheck="false" autocomplete="off"></label>
      <p class="campo-dica">Sugestão gratuita: <code>${escaparHtml(p.modelo_sugerido)}</code>
        ${p.modelo !== p.modelo_sugerido ? '<button type="button" class="botao-texto" data-acao="sugestao">Usar a sugestão</button>' : ''}</p>
      <div class="provedor-acoes">
        <button type="button" class="botao botao-secundario" data-acao="testar">Testar conexão</button>
        <span class="provedor-teste" aria-live="polite"></span>
      </div>
    </article>`;
}

export function montar(raiz) {
  raiz.innerHTML = `
    <section class="configuracoes">
      <h2>Configurações</h2>
      <p class="painel-dica config-carregando">Carregando…</p>
      <div class="config-corpo" hidden>
        <section class="config-bloco" aria-labelledby="titulo-fonte">
          <h3 id="titulo-fonte">Tamanho das letras</h3>
          <p class="campo-dica">Vale para todas as telas do app e muda na hora.</p>
          <div class="config-fontes" role="radiogroup" aria-labelledby="titulo-fonte"></div>
          <span class="config-salvo" aria-live="polite"></span>
        </section>
        <section class="config-bloco" aria-labelledby="titulo-boas-vindas">
          <h3 id="titulo-boas-vindas">Boas-vindas</h3>
          <p class="campo-dica">As perguntas da primeira abertura sugerem por onde começar (a trilha de lições, os
            puzzles ou uma partida) e o nível da primeira partida. Responder de novo não muda o seu progresso.</p>
          <p class="config-boas-vindas-resumo">Carregando…</p>
          <div class="formulario-acoes">
            <a class="botao botao-secundario" href="#/boas-vindas?rever=1">Responder de novo</a>
          </div>
        </section>
        <section class="config-bloco" aria-labelledby="titulo-ia">
          <h3 id="titulo-ia">IA para explicar os lances (opcional)</h3>
          <p class="campo-dica">Na revisão das partidas, a IA escreve a explicação de um lance como um professor e faz o
            resumo da partida. Ela <strong>não joga nem calcula</strong>: só redige a partir da análise do computador, e o
            app confere os lances que ela cita. Precisa de internet e de uma chave gratuita de pelo menos um provedor.
            As chaves ficam só neste computador, no arquivo <code>dados/config.json</code>. Sem IA, a revisão continua
            com a explicação automática do app.</p>
          <label class="config-liga"><input type="checkbox" name="ligada"> <span>Usar a IA nas explicações</span></label>
          <p class="campo-dica">Os provedores são tentados nesta ordem. Se um der erro, chegar ao limite de uso ou demorar
            demais, o app passa para o próximo.</p>
          <div class="config-provedores"></div>
          <label class="campo campo-curto"><span>Esperar cada provedor por até</span>
            <select name="tempo"></select></label>
          <div class="formulario-acoes">
            <span class="config-salvo" aria-live="polite"></span>
            <button type="button" class="botao" data-salvar="ia">Salvar a IA</button>
          </div>
        </section>
        <section class="config-bloco" aria-labelledby="titulo-analise">
          <h3 id="titulo-analise">Análise das partidas</h3>
          <label class="config-liga"><input type="checkbox" name="automatica">
            <span>Analisar sozinho quando a partida termina</span></label>
          <p class="campo-dica">Desligado, a análise é feita pelo botão "Analisar partida" na revisão.</p>
          <label class="campo campo-curto"><span>Profundidade do computador</span>
            <select name="profundidade"></select></label>
          <p class="campo-dica config-tempo-fixo" hidden></p>
          <p class="campo-dica">Mais profundo = avaliações mais confiáveis, mas a análise demora mais. Vale para as
            próximas análises (e para "Analisar de novo").</p>
          <div class="formulario-acoes">
            <span class="config-salvo" aria-live="polite"></span>
            <button type="button" class="botao" data-salvar="analise">Salvar a análise</button>
          </div>
        </section>
        <section class="config-bloco" aria-labelledby="titulo-contas">
          <h3 id="titulo-contas">Suas partidas no Lichess e no Chess.com</h3>
          <p class="campo-dica">Com o seu nome de usuário, o botão "Importar novas partidas" (em Minhas partidas) traz as
            partidas que você jogou nesses sites, para revisar e analisar aqui. Basta o nome público do perfil: o app não
            pede senha. Precisa de internet só na hora de importar.</p>
          <label class="campo campo-curto"><span>Usuário no Lichess</span>
            <input type="text" name="lichess" spellcheck="false" autocomplete="off" maxlength="30" placeholder="ex.: seu_nome"></label>
          <p class="campo-dica config-conta" data-conta="lichess"></p>
          <label class="campo campo-curto"><span>Usuário no Chess.com</span>
            <input type="text" name="chesscom" spellcheck="false" autocomplete="off" maxlength="30" placeholder="ex.: seu_nome"></label>
          <p class="campo-dica config-conta" data-conta="chesscom"></p>
          <p class="campo-dica">Deixe vazio o site em que você não joga. Trocar o nome faz a próxima importação começar do
            zero para aquele site (as partidas já importadas continuam).</p>
          <div class="formulario-acoes">
            <span class="config-salvo" aria-live="polite"></span>
            <button type="button" class="botao" data-salvar="contas">Salvar os usuários</button>
          </div>
        </section>
        <section class="config-bloco" aria-labelledby="titulo-backup">
          <h3 id="titulo-backup">Backups</h3>
          <p class="campo-dica">Uma vez por dia, ao abrir, o app guarda sozinho uma cópia das suas partidas, do progresso
            e das configurações na pasta <code>dados\\backups</code> (ficam as 7 últimas, e também as 7 últimas feitas
            por você). A cópia leva o <code>config.json</code> <strong>com as chaves de IA</strong>: não envie os
            backups para ninguém. O banco de puzzles não entra (é baixado de novo pela tela de Puzzles).</p>
          <p class="config-backup-resumo"></p>
          <ul class="config-backups"></ul>
          <p class="campo-dica">Para <strong>restaurar</strong> um backup, feche o app e abra o arquivo
            <code>restaurar_backup.bat</code> na pasta do app: ele mostra a lista, pergunta qual e guarda antes uma cópia
            do estado atual.</p>
          <div class="formulario-acoes">
            <span class="config-salvo" aria-live="polite"></span>
            <button type="button" class="botao botao-secundario" data-backup="pasta">Abrir a pasta dos backups</button>
            <button type="button" class="botao" data-backup="agora">Fazer backup agora</button>
          </div>
        </section>
        <section class="config-bloco" aria-labelledby="titulo-relatorio">
          <h3 id="titulo-relatorio">Algo deu errado?</h3>
          <p class="campo-dica">O botão abaixo cria um arquivo <code>Xadrez-relatorio-….zip</code> na sua
            <strong>área de trabalho</strong>, para você mandar a quem cuida do app (por e-mail ou mensagem). Ele leva
            os registros do app (os <em>logs</em>), as versões, o Windows, o tamanho da tela e se o Stockfish e a
            janela respondem. <strong>Não leva</strong> as suas partidas, as chaves de IA, os nomes de usuário do
            Lichess e do Chess.com nem o arquivo de configurações.</p>
          <div class="formulario-acoes">
            <span class="config-salvo" aria-live="polite"></span>
            <button type="button" class="botao botao-secundario" data-relatorio="pasta" hidden>Mostrar o arquivo</button>
            <button type="button" class="botao" data-relatorio="gerar">Gerar relatório de problema</button>
          </div>
        </section>
        <section class="config-bloco" aria-labelledby="titulo-sobre">
          <h3 id="titulo-sobre">Sobre o app</h3>
          <p class="config-sobre-versao">Carregando…</p>
          <p class="campo-dica">Este app é software livre, distribuído sob a licença <strong>GPL-3.0</strong> (o arquivo
            <code>LICENSE</code> na pasta do app): você pode usar, copiar e passar adiante, e o código-fonte vai junto.
            Ele só existe graças a estes projetos:</p>
          <div class="tabela-rolagem">
            <table class="tabela config-creditos">
              <thead><tr><th>Projeto</th><th>Para que serve</th><th>Versão</th><th>Licença</th></tr></thead>
              <tbody></tbody>
            </table>
          </div>
          <details class="config-bibliotecas">
            <summary>Todas as bibliotecas Python que o app usa</summary>
            <ul></ul>
          </details>
          <div class="formulario-acoes">
            <button type="button" class="botao botao-secundario" data-novidades>Ver as novidades de cada versão</button>
          </div>
        </section>
      </div>
    </section>`;

  const elCarregando = raiz.querySelector('.config-carregando');
  const elCorpo = raiz.querySelector('.config-corpo');
  const elProvedores = raiz.querySelector('.config-provedores');
  const blocoIa = raiz.querySelector('[aria-labelledby="titulo-ia"]');
  const blocoAnalise = raiz.querySelector('[aria-labelledby="titulo-analise"]');
  const blocoContas = raiz.querySelector('[aria-labelledby="titulo-contas"]');
  const blocoFonte = raiz.querySelector('[aria-labelledby="titulo-fonte"]');
  const blocoBackup = raiz.querySelector('[aria-labelledby="titulo-backup"]');
  const blocoRelatorio = raiz.querySelector('[aria-labelledby="titulo-relatorio"]');
  const blocoSobre = raiz.querySelector('[aria-labelledby="titulo-sobre"]');
  const blocoBoasVindas = raiz.querySelector('[aria-labelledby="titulo-boas-vindas"]');
  let config = null;
  let ordem = [];
  let desmontado = false;
  const apagar = new Set(); // provedores com "Apagar a chave" pedido (vale ao salvar)

  function porId(id) {
    return config.ia.provedores.find((p) => p.id === id);
  }

  // Guarda o que já foi digitado antes de redesenhar (trocar a ordem não pode perder a chave colada)
  function digitados() {
    return Object.fromEntries([...elProvedores.querySelectorAll('.provedor')].map((el) => [el.dataset.id, {
      chave: el.querySelector('[name=chave]').value,
      modelo: el.querySelector('[name=modelo]').value,
    }]));
  }

  function desenharProvedores(manter = {}) {
    elProvedores.innerHTML = ordem.map((id, i) => htmlProvedor(porId(id), i, ordem.length)).join('');
    for (const [id, valores] of Object.entries(manter)) {
      const el = elProvedores.querySelector(`.provedor[data-id="${id}"]`);
      if (!el) continue;
      el.querySelector('[name=chave]').value = valores.chave;
      el.querySelector('[name=modelo]').value = valores.modelo;
    }
    for (const id of apagar) marcarApagar(id);
  }

  function marcarApagar(id) {
    const el = elProvedores.querySelector(`.provedor[data-id="${id}"]`);
    const selo = el?.querySelector('.selo');
    if (selo) {
      selo.textContent = 'A chave será apagada ao salvar';
      selo.className = 'selo selo-neutro';
    }
  }

  function desenhar() {
    elCarregando.hidden = true;
    elCorpo.hidden = false;
    const { ia, analise } = config;
    ordem = [...ia.ordem];
    blocoIa.querySelector('[name=ligada]').checked = ia.ligada;
    blocoIa.querySelector('[name=tempo]').innerHTML = ia.tempos_limite
      .map((t) => `<option value="${t}" ${t === ia.tempo_limite_s ? 'selected' : ''}>${t} segundos</option>`).join('');
    apagar.clear();
    desenharProvedores();
    blocoAnalise.querySelector('[name=automatica]').checked = analise.automatica;
    blocoAnalise.querySelector('[name=profundidade]').innerHTML = analise.profundidades
      .map((p) => `<option value="${p}" ${p === analise.profundidade ? 'selected' : ''}>${textoProfundidade(p)}</option>`).join('');
    const fixo = blocoAnalise.querySelector('.config-tempo-fixo');
    fixo.hidden = !analise.tempo_por_lance_s;
    fixo.textContent = analise.tempo_por_lance_s
      ? `Hoje o config.json pede tempo fixo de ${analise.tempo_por_lance_s} s por posição; enquanto isso, a profundidade não é usada.` : '';
  }

  // Os nomes de usuário (5.3): desenhados só ao carregar e ao salvar, para não perder o que foi digitado
  function desenharContas(contas) {
    for (const [site, conta] of Object.entries(contas)) {
      blocoContas.querySelector(`[name=${site}]`).value = conta.usuario;
      blocoContas.querySelector(`[data-conta=${site}]`).textContent = textoConta(conta);
    }
  }

  // Tamanho das letras (6.1): um botão por tamanho; a escolha vale na hora e é gravada no config.json
  function desenharFonte() {
    const { fonte, tamanhos } = config.interface;
    blocoFonte.querySelector('.config-fontes').innerHTML = opcoesFonte(tamanhos).map((o) => `
      <label class="config-fonte ${o.id === fonte ? 'config-fonte-atual' : ''}">
        <input type="radio" name="fonte" value="${o.id}" ${o.id === fonte ? 'checked' : ''}>
        <span style="font-size: ${o.px}px">${o.nome}</span></label>`).join('');
  }

  async function mudarFonte(nome) {
    const anterior = config.interface.fonte;
    aplicarFonte(document, nome, config.interface.tamanhos);
    try {
      const r = await enviar('/api/config/interface', { fonte: nome });
      if (desmontado) return;
      config.interface = r.interface;
      desenharFonte();
      mostrarSalvo(blocoFonte, 'Salvo.');
    } catch (erro) {
      aplicarFonte(document, anterior, config.interface.tamanhos);
      if (!desmontado) {
        desenharFonte();
        mostrarSalvo(blocoFonte, erro.message, false);
      }
    }
  }

  function desenharBackups(situacao) {
    blocoBackup.querySelector('.config-backup-resumo').textContent = resumoBackups(situacao);
    blocoBackup.querySelector('.config-backups').innerHTML = situacao.backups.slice(0, 5).map((b) => `
      <li>${escaparHtml(textoDataBackup(b.data))} · ${escaparHtml(b.nome_tipo)} · ${escaparHtml(textoTamanho(b.tamanho))}</li>`).join('')
      + (situacao.backups.length > 5 ? `<li>… e mais ${situacao.backups.length - 5} na pasta.</li>` : '');
    if (situacao.erro_diario) mostrarSalvo(blocoBackup, `O backup de hoje falhou: ${situacao.erro_diario}`, false);
  }

  async function carregarBackups() {
    try {
      const situacao = await obter('/api/backups');
      if (!desmontado) desenharBackups(situacao);
    } catch (erro) {
      if (!desmontado) mostrarSalvo(blocoBackup, erro.message, false);
    }
  }

  async function acaoBackup(botao) {
    botao.disabled = true;
    try {
      if (botao.dataset.backup === 'pasta') {
        await enviar('/api/backups/abrir-pasta');
        return;
      }
      mostrarSalvo(blocoBackup, 'Fazendo o backup…');
      const situacao = await enviar('/api/backups');
      if (desmontado) return;
      desenharBackups(situacao);
      mostrarSalvo(blocoBackup, `Backup feito: ${situacao.criado.nome} (${textoTamanho(situacao.criado.tamanho)}).`);
    } catch (erro) {
      if (!desmontado) mostrarSalvo(blocoBackup, erro.message, false);
    } finally {
      botao.disabled = false;
    }
  }

  // ---- Relatório de problema e Sobre (7.1) ------------------------------------------------------------

  async function acaoRelatorio(botao) {
    botao.disabled = true;
    try {
      if (botao.dataset.relatorio === 'pasta') {
        await enviar('/api/relatorio/abrir-pasta');
        return;
      }
      mostrarSalvo(blocoRelatorio, 'Gerando o relatório…');
      const r = await enviar('/api/relatorio');
      if (desmontado) return;
      mostrarSalvo(blocoRelatorio, `Pronto: o arquivo ${r.nome} (${r.tamanho_kb} KB) está ${r.onde}. Mande esse arquivo junto com o que aconteceu.`);
      blocoRelatorio.querySelector('[data-relatorio=pasta]').hidden = false;
    } catch (erro) {
      if (!desmontado) mostrarSalvo(blocoRelatorio, erro.message, false);
    } finally {
      botao.disabled = false;
    }
  }

  function desenharSobre(s) {
    blocoSobre.querySelector('.config-sobre-versao').innerHTML = `<strong>Xadrez ${escaparHtml(s.versao)}</strong> · banco de dados na versão ${escaparHtml(String(s.versao_banco ?? '?'))}`;
    blocoSobre.querySelector('.config-creditos tbody').innerHTML = s.creditos.map((c) => `
      <tr>
        <td>${c.site ? `<span title="${escaparHtml(c.site)}">${escaparHtml(c.nome)}</span>` : escaparHtml(c.nome)}</td>
        <td>${escaparHtml(c.papel)}</td>
        <td>${escaparHtml(c.versao || '—')}</td>
        <td>${escaparHtml(c.licenca)}${c.tem_texto ? ` <button type="button" class="botao-texto" data-licenca="${escaparHtml(c.id)}" data-nome="${escaparHtml(c.nome)}">ler</button>` : ''}</td>
      </tr>`).join('');
    blocoSobre.querySelector('.config-bibliotecas ul').innerHTML = s.bibliotecas.map((b) => `
      <li>${escaparHtml(b.nome)} ${escaparHtml(b.versao)} · ${escaparHtml(b.licenca)}${b.tem_texto ? ` <button type="button" class="botao-texto" data-licenca="${escaparHtml(b.nome)}" data-nome="${escaparHtml(b.nome)}">ler</button>` : ''}</li>`).join('');
    const resumo = blocoSobre.querySelector('.config-bibliotecas summary');
    resumo.textContent = `Todas as bibliotecas Python que o app usa (${s.bibliotecas.length})`;
  }

  async function carregarSobre() {
    try {
      const s = await obter('/api/sobre');
      if (!desmontado) desenharSobre(s);
    } catch (erro) {
      if (!desmontado) blocoSobre.querySelector('.config-sobre-versao').textContent = erro.message;
    }
  }

  async function lerLicenca(botao) {
    let r;
    try {
      r = await obter(`/api/sobre/licencas/${encodeURIComponent(botao.dataset.licenca)}`);
    } catch (erro) {
      avisar(erro.message);
      return;
    }
    const texto = document.createElement('pre');
    texto.className = 'config-licenca-texto';
    texto.textContent = r.texto;
    abrirModal({ titulo: `Licença: ${botao.dataset.nome}`, conteudo: texto, botoes: [{ texto: 'Fechar', valor: null }] });
  }

  async function carregarBoasVindas() {
    const el = blocoBoasVindas.querySelector('.config-boas-vindas-resumo');
    try {
      const r = await obter('/api/boas-vindas');
      if (!desmontado) el.textContent = resumoRespostas(r.respostas);
    } catch (erro) {
      if (!desmontado) el.textContent = erro.message;
    }
  }

  async function verNovidades() {
    try {
      mostrarNovidades(await obter('/api/novidades'), { todas: true });
    } catch (erro) {
      avisar(erro.message);
    }
  }

  async function carregar() {
    try {
      config = await obter('/api/config');
    } catch (erro) {
      if (!desmontado) elCarregando.textContent = erro.message;
      return;
    }
    if (desmontado) return;
    desenhar();
    desenharFonte();
    desenharContas(config.importacao);
    carregarBackups();
    carregarSobre();
    carregarBoasVindas();
  }

  async function salvarContas(botao) {
    botao.disabled = true;
    mostrarSalvo(blocoContas, 'Salvando…');
    try {
      const r = await enviar('/api/config/importacao', {
        lichess: blocoContas.querySelector('[name=lichess]').value.trim(),
        chesscom: blocoContas.querySelector('[name=chesscom]').value.trim(),
      });
      if (desmontado) return;
      config.importacao = r.contas;
      desenharContas(r.contas);
      const algum = Object.values(r.contas).some((c) => c.usuario);
      mostrarSalvo(blocoContas, algum ? 'Salvo. Importe as partidas em Minhas partidas.' : 'Salvo (nenhum usuário).');
    } catch (erro) {
      mostrarSalvo(blocoContas, erro.message, false);
    } finally {
      botao.disabled = false;
    }
  }

  function mostrarSalvo(bloco, texto, ok = true) {
    const el = bloco.querySelector('.config-salvo');
    el.textContent = texto;
    el.classList.toggle('config-salvo-erro', !ok);
  }

  async function salvarIa(botao) {
    const valores = digitados();
    const provedores = {};
    for (const id of ordem) {
      provedores[id] = { modelo: valores[id].modelo.trim() };
      if (apagar.has(id)) provedores[id].apagar_chave = true;
      else if (valores[id].chave.trim()) provedores[id].chave = valores[id].chave.trim();
    }
    const corpo = {
      ligada: blocoIa.querySelector('[name=ligada]').checked,
      ordem,
      tempo_limite_s: Number(blocoIa.querySelector('[name=tempo]').value),
      provedores,
    };
    botao.disabled = true;
    mostrarSalvo(blocoIa, 'Salvando…');
    try {
      config = await enviar('/api/config/ia', corpo);
      if (desmontado) return;
      desenhar();
      const n = config.ia.com_chave;
      mostrarSalvo(blocoIa, !config.ia.ligada ? 'Salvo. A IA está desligada.'
        : n ? `Salvo. A IA está ligada (${n} provedor${n > 1 ? 'es' : ''} com chave).`
          : 'Salvo, mas nenhum provedor tem chave: a revisão continua com a explicação automática.');
    } catch (erro) {
      mostrarSalvo(blocoIa, erro.message, false);
    } finally {
      botao.disabled = false;
    }
  }

  async function salvarAnalise(botao) {
    botao.disabled = true;
    try {
      config = await enviar('/api/config/analise', {
        automatica: blocoAnalise.querySelector('[name=automatica]').checked,
        profundidade: Number(blocoAnalise.querySelector('[name=profundidade]').value),
      });
      if (desmontado) return;
      const manter = digitados();
      const ordemAtual = ordem;
      desenhar();
      ordem = ordemAtual; // a ordem da IA ainda não salva continua como estava na tela
      desenharProvedores(manter);
      mostrarSalvo(blocoAnalise, 'Salvo.');
    } catch (erro) {
      mostrarSalvo(blocoAnalise, erro.message, false);
    } finally {
      botao.disabled = false;
    }
  }

  async function testar(el) {
    const id = el.dataset.id;
    const saida = el.querySelector('.provedor-teste');
    const botao = el.querySelector('[data-acao=testar]');
    const chave = el.querySelector('[name=chave]').value.trim();
    const modelo = el.querySelector('[name=modelo]').value.trim();
    if (!chave && !porId(id).chave_configurada) {
      saida.className = 'provedor-teste provedor-teste-erro';
      saida.textContent = 'Cole uma chave primeiro.';
      return;
    }
    botao.disabled = true;
    saida.className = 'provedor-teste status-pensando';
    saida.textContent = 'Testando…';
    try {
      const r = await enviar('/api/config/ia/testar', { provedor: id, chave: chave || null, modelo: modelo || null });
      if (desmontado) return;
      saida.className = `provedor-teste ${r.ok ? 'provedor-teste-ok' : 'provedor-teste-erro'}`;
      saida.textContent = r.ok && chave ? `${r.mensagem} Aperte "Salvar a IA" para guardar a chave.` : r.mensagem;
    } catch (erro) {
      saida.className = 'provedor-teste provedor-teste-erro';
      saida.textContent = erro.message;
    } finally {
      botao.disabled = false;
    }
  }

  raiz.addEventListener('change', (e) => {
    if (config && e.target.name === 'fonte') mudarFonte(e.target.value);
  });

  raiz.addEventListener('click', (e) => {
    if (!config) return;
    const botaoBackup = e.target.closest('[data-backup]');
    if (botaoBackup) {
      acaoBackup(botaoBackup);
      return;
    }
    const botaoRelatorio = e.target.closest('[data-relatorio]');
    if (botaoRelatorio) {
      acaoRelatorio(botaoRelatorio);
      return;
    }
    if (e.target.closest('[data-novidades]')) {
      verNovidades();
      return;
    }
    const botaoLicenca = e.target.closest('[data-licenca]');
    if (botaoLicenca) {
      lerLicenca(botaoLicenca);
      return;
    }
    const salvar = e.target.closest('[data-salvar]');
    if (salvar) {
      if (salvar.dataset.salvar === 'ia') salvarIa(salvar);
      else if (salvar.dataset.salvar === 'contas') salvarContas(salvar);
      else salvarAnalise(salvar);
      return;
    }
    const el = e.target.closest('.provedor');
    if (!el) return;
    const mover = e.target.closest('[data-mover]');
    if (mover) {
      const manter = digitados();
      ordem = moverNaOrdem(ordem, el.dataset.id, Number(mover.dataset.mover));
      desenharProvedores(manter);
      mostrarSalvo(blocoIa, 'Ordem mudada: falta salvar.');
      return;
    }
    const acao = e.target.closest('[data-acao]')?.dataset.acao;
    if (acao === 'testar') testar(el);
    if (acao === 'sugestao') el.querySelector('[name=modelo]').value = porId(el.dataset.id).modelo_sugerido;
    if (acao === 'apagar') {
      apagar.add(el.dataset.id);
      marcarApagar(el.dataset.id);
      avisar('A chave será apagada quando você apertar "Salvar a IA".');
    }
  });

  carregar();
  return () => { desmontado = true; };
}
