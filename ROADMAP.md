# Roadmap — App de Xadrez Local

App de xadrez para Windows, que roda localmente e serve para **voltar a jogar e aprender**. Ele combina partidas contra o computador, com dificuldade e ajudas que mudam conforme o nível, revisão de partidas com dicas, puzzles, lições guiadas, treino de aberturas e de finais. Tudo fica salvo **nesta pasta**: nada vai para o navegador nem para a nuvem.

---

## 0. Como trabalhar neste projeto (protocolo por chat)

> **Regra principal: cada chat executa UMA subfase** (ex.: 1.1, depois 1.2 em outro chat).

Ao **começar** um chat:
1. Ler este arquivo inteiro, principalmente a **tabela de status** (seção 3) e o **Registro de execução** (seção 7).
2. Conferir que a subfase pedida é a próxima pendente e que as anteriores estão ✅. Se não estiverem, avisar o usuário antes de seguir.
3. Marcar a subfase como 🔄 na tabela de status.

Durante o chat:
- Fazer **só** o que a subfase descreve. Se surgir algo de outra subfase, anotar em "Pendências e ideias" (seção 8) em vez de fazer agora.
- Seguir as **regras do projeto** (seção 2) e as **decisões técnicas** (seção 4). Se for preciso mudar uma decisão, registrar a mudança e o motivo na seção 4.
- **Testar de verdade**: rodar o app, abrir a interface (o servidor também pode ser aberto no navegador interno do Claude para testes) e rodar os testes automatizados em `testes/`.

Ao **terminar** um chat:
1. Marcar a subfase como ✅ na tabela de status.
2. Acrescentar uma entrada no **Registro de execução** (seção 7) com a data, o que foi feito, as decisões tomadas, os problemas conhecidos e como testar.
3. Atualizar "Pendências e ideias", se houver.
4. Fazer um commit local no git (sem remoto), com uma mensagem descrevendo a subfase.
5. Escrever na seção 6 o **prompt da próxima subfase** (substituindo o anterior) e **entregar esse mesmo prompt ao usuário no chat**, pronto para ele colar num chat novo.

Legenda de status: ⬜ pendente · 🔄 em andamento · ✅ concluída · ⏸️ adiada

---

## 1. Perfil do usuário e requisitos

- **Nível atual:** sabe as regras, só isso. Está há muito tempo sem jogar. Tudo deve ser explicado de forma simples, sem jargão sem explicação.
- **Idioma:** português do Brasil em toda a interface.
- **Notação:** algébrica em português: **R** (rei), **D** (dama), **T** (torre), **B** (bispo), **C** (cavalo). Ex.: `Cf3`, `Dxd5`, `O-O`. O PGN salvo internamente usa a notação padrão em inglês (para compatibilidade), e a conversão é feita na exibição.
- **Usuário único:** sem tela de perfis.
- **Abertura do app:** ícone na área de trabalho que abre uma **janela própria**, sem navegador e sem terminal visível.
- **Armazenamento:** tudo na pasta do projeto (`dados/`). Proibido usar `localStorage`, `IndexedDB` ou cookies para dados que importam.
- **Internet:** opcional. É necessária só para os downloads iniciais, a IA de explicações e a importação de partidas. Sem internet, o resto funciona normalmente.
- **Funcionalidades pedidas:**
  - Jogar contra o computador, com vários níveis e um **adversário que erra como gente** nos níveis baixos.
  - Relógio: sem relógio, rápido/clássico e blitz/bullet.
  - Ajudas que diminuem conforme a dificuldade sobe. **Modo livre** sem ajuda, com a partida sempre salva.
  - Revisão de partidas com dicas e explicações.
  - Puzzles táticos (banco do Lichess, seleção de cerca de 100 mil).
  - Lições guiadas, treino de aberturas e treino de finais.
  - IA opcional (OpenRouter, NVIDIA e Groq) para explicar lances como um professor e para conversar.
  - Importar partidas do Lichess e do Chess.com.
  - Painel de progresso.
- **Público novo (22/11/2026, depois da 6.1):** o usuário vai distribuir o app para amigos. Uns vão **jogar casualmente** (não são técnicos: não têm Python, não sabem o que é `.venv`); outros são **professores de xadrez**, como ele, e podem usar o app nas aulas (projetor, exercícios impressos, posições próprias). Por isso vieram as fases 7 (distribuir) e 8 (professores). Cada amigo usa a própria cópia, com os próprios dados e as próprias chaves de IA.
- **Não pedido (não fazer, salvo se o usuário pedir):** sons e temas visuais elaborados, exportação de PGN como funcionalidade de destaque, múltiplos perfis, modo de dois jogadores (existe só como ferramenta interna de teste).

---

## 2. Regras do projeto

1. **Tudo dentro da pasta:** o ambiente Python fica em `.venv/`, o Stockfish em `engines/` e os dados em `dados/`. Não instalar nada globalmente no sistema.
2. **Sem CDN:** bibliotecas de front-end ficam copiadas em `app/web/vendor/`, para o app funcionar offline.
3. **Chaves de API** ficam só em `dados/config.json`. Nunca aparecem em código, logs ou commits, e o usuário as cola pela tela de Configurações, nunca no chat.
4. **`dados/` não vai para o git.** `.venv/`, `engines/` e os downloads também não.
5. **Banco com migrações:** o esquema do SQLite é versionado com `PRAGMA user_version`. Cada mudança de esquema é uma migração numerada que nunca apaga dados do usuário.
6. **Textos da interface em PT-BR**, curtos e didáticos.
7. **Código simples:** front-end em JavaScript puro com módulos ES, sem etapa de build. Back-end em Python com funções pequenas e nomes em português quando forem conceitos do domínio (`partida`, `lance`, `nivel`).
8. **Testes:** a lógica do back-end (níveis, classificação de lances, rating, importação) tem testes em `testes/` com `pytest`.
9. **Erros não podem travar a janela:** uma falha da IA ou da internet mostra uma mensagem amigável e o app continua funcionando.

---

## 3. Status das fases

| Subfase | Descrição | Status |
|---|---|---|
| **1.1** | Fundação: estrutura, ambiente, Stockfish, janela, tabuleiro, atalho | ✅ |
| **1.2** | Adversário: Stockfish, 8 níveis, adversário humano, fim de jogo | ✅ |
| **1.3** | Relógio, ajudas por nível, modo livre, salvar e retomar partidas | ✅ |
| **2.1** | Motor de análise: avaliação lance a lance, classificação, precisão | ✅ |
| **2.2** | Tela de revisão: navegação, gráfico, setas, momentos decisivos, "jogar daqui" | ✅ |
| **2.3** | Explicações automáticas sem IA: detector de motivos táticos | ✅ |
| **3.1** | Puzzles: download e seleção do banco do Lichess | ✅ |
| **3.2** | Puzzles: tela de resolução, rating, temas, repetição de erros | ✅ |
| **4.1** | Lições: motor de lições, trilha com desbloqueio, módulos 1 e 2 | ✅ |
| **4.2** | Lições: conteúdo dos módulos 3 a 6 | ✅ |
| **4.3** | Treino de aberturas | ✅ |
| **4.4** | Treino de finais | ✅ |
| **5.1** | IA: configurações, chaves, provedores com fallback, explicações na revisão | ✅ |
| **5.2** | IA: chat com o professor | ✅ |
| **5.3** | Importar partidas do Lichess e do Chess.com | ✅ |
| **5.4** | Painel de progresso e plano de estudo | ✅ |
| **6.1** | Polimento: backup, desempenho, guia de uso, revisão geral | ✅ |
| **7.1** | Antes de distribuir: correções, conferências à mão, relatório de problema, "Sobre" e licenças | ⬜ |
| **7.2** | Pacote para distribuir: Python embutido, sem instalar nada, testado num Windows limpo | ⬜ |
| **7.3** | Primeiro uso e atualizações: boas-vindas, versão nova sem perder os dados, guia para os amigos | ⬜ |
| **8.1** | Professores: tabuleiro de análise e de aula, posições salvas, PGN (abrir e exportar) | ⬜ |
| **8.2** | Professores: fichas de exercícios para imprimir (com gabarito) | ⬜ |
| **8.3** | Perfis: vários jogadores na mesma instalação (opcional, confirmar com o usuário) | ⬜ |
| **8.4** | Professores: lições e listas de exercícios próprias, compartilhadas como arquivo (opcional) | ⬜ |

---

## 4. Decisões técnicas

| Tema | Decisão | Motivo |
|---|---|---|
| Linguagem do back-end | Python 3.13 (já instalado), em `.venv/` | Já existe na máquina e tem o `python-chess` |
| Regras, PGN e UCI | `python-chess` | É a referência em Python e conversa com o Stockfish |
| Servidor local | `FastAPI` + `uvicorn` em `127.0.0.1`, numa porta livre escolhida na inicialização | Permite testar pelo navegador durante o desenvolvimento e separa bem interface e lógica |
| Janela | `pywebview`, que usa o Edge WebView2 do Windows e carrega a URL do servidor local. A pasta do WebView2 fica em `dados/webview` (`private_mode=False` só para isso; nada importante é guardado no navegador) | Janela própria, leve, sem barra de endereço |
| Plano B da janela | Se o WebView2 faltar (ou o pywebview falhar), abrir o Edge em modo `--app=URL` com perfil próprio em `dados/edge`, para o processo durar até a janela fechar. Para testar: variável `XADREZ_JANELA=edge` | O Windows 10 normalmente já tem WebView2, mas isso garante que o app abra |
| Instância única | Arquivo de trava em `dados/`: se o app já estiver aberto, não abre outro | Evita dois processos disputando o banco |
| Tabuleiro | `chessground` (o tabuleiro do Lichess; pacote npm `@lichess-org/chessground` 10.5.0, arquivo `chessground.min.js`, que é um módulo ES), copiado em `app/web/vendor/` por `ferramentas/atualizar_vendor.py` | Arrastar e clicar, setas, destaques, animação e responsividade. As peças vêm embutidas no CSS (data URI), então funciona offline |
| Regras no front-end | `chess.js` 1.4.0 (`dist/esm/chess.js`), copiado em `app/web/vendor/` | Calcula os lances legais (`dests`) instantaneamente. O back-end continua sendo a autoridade |
| Motor de xadrez | Stockfish (versão estável mais recente, build oficial para Windows) em `engines/stockfish/`. Desde o Stockfish 19 a release traz uma build **universal** (escolhe sozinha as instruções da CPU); o script a prefere e só escolhe AVX2/compatível se ela não existir | Gratuito, offline e fortíssimo |
| Banco de dados | SQLite: `dados/xadrez.db` (partidas, análises, progresso) e `dados/puzzles.db` (puzzles) | Um arquivo, sem servidor, fácil de copiar e fazer backup |
| Configurações | `dados/config.json` | Preferências e chaves de IA |
| Logs | `dados/logs/app.log`, com rotação | Diagnóstico quando algo falhar sem terminal visível |
| Inicialização | `iniciar.pyw` executado por `.venv\Scripts\pythonw.exe` | Abre sem janela de terminal |
| Instalação | `instalar.bat`: cria a `.venv`, instala dependências, baixa o Stockfish e cria o atalho | Refazer o ambiente com um clique |
| Atalho | `Xadrez.lnk` na área de trabalho, com ícone próprio (`app/web/img/icone.ico`) | Pedido do usuário |
| IA | Cliente HTTP único no formato OpenAI (`/chat/completions`), com `base_url` por provedor | OpenRouter, NVIDIA e Groq usam o mesmo formato |
| Controle de versão | `git` local, sem remoto | Histórico e possibilidade de desfazer mudanças |
| Processos de console | Todo processo de console (Stockfish) é aberto com `creationflags=CREATE_NO_WINDOW` | Sem isso, abrir o Stockfish a partir do `pythonw.exe` mostra uma janela preta |
| Tamanho da janela | Na primeira vez, até 1240×860 limitado à área útil da tela (sem a barra de tarefas), centralizada. Depois, tamanho, posição e "maximizada" ficam em `config.json` | Telas de notebook (1366×768) são comuns |
| Cache da interface | O servidor responde `Cache-Control: no-cache` e força o tipo `text/javascript` para `.js` | O WebView2 guardaria arquivos antigos depois de uma atualização; e o registro do Windows às vezes diz que `.js` é `text/plain`, o que quebra os módulos ES |
| Processo do motor | `motor.py`: um único Stockfish para o app inteiro, aberto na primeira vez que for preciso, com uma fila (thread própria, um pedido por vez), teto de tempo em toda busca e reabertura automática se o processo cair. O parâmetro `jogo` (id da partida) faz o python-chess mandar `ucinewgame` quando a partida muda | O UCI não aceita duas buscas ao mesmo tempo; o `ucinewgame` limpa a memória (hash) entre partidas e deixa os testes repetíveis |
| Adversário humano (1.2) | Níveis 1 a 7 usam o algoritmo "erra como gente" (MultiPV + win% + softmax + cegueira). O softmax é **por faixas** de 2,5 pontos de win% (sorteia a faixa, depois um lance dentro dela). A cegueira de ameaça "perdoa" o valor inteiro da peça atacada | Com softmax lance a lance, 39 lances ruins "somavam" probabilidade e o nível 1 quase nunca capturava uma peça solta; por faixas, o tamanho do erro não depende de quantos lances ruins existem |
| Níveis 7 e 8 (mudança) | **Nível 7** = algoritmo humano forte (profundidade 12, temperatura 1). **Nível 8** = Stockfish com força total e 1 s por lance. O `UCI_LimitStrength`/`UCI_Elo` previsto na seção 5 não é usado (o campo `uci_elo` continua disponível) | Medido: com pouco tempo por lance, o Stockfish limitado em Elo 2000, 2400 e 2700 perdeu do nível 6 por 6–0, 6–0 e 5–1. Com a mudança, cada nível ganha do anterior nos duelos diretos |
| Partidas salvas (1.3, substitui "Partidas na 1.2") | Cada lance grava a linha da partida (`pgn` refeito a cada lance, `relogios` e `ajudas` em JSON, `lances` = meios-lances). As em andamento ficam também na memória; uma partida salva é carregada do banco ao ser aberta. Uma conexão SQLite compartilhada, protegida por trava. Partidas em andamento **sem nenhum lance** são apagadas quando outra começa | Fechar o app no meio não perde nada; partida sem lance não guarda nada do usuário e só poluiria a lista |
| Fim de jogo | Repetição tripla e regra dos 50 lances encerram sozinhas (sem reivindicar), como no tabuleiro de teste. O bot aceita empate depois do lance 20 se a avaliação, do lado dele, for no máximo +50 centipeões (perto de 0 ou pior para ele) | Mais simples para quem está voltando; uma pessoa perdendo também aceitaria o empate |
| Nova partida | A última escolha (nível, cor, modo e relógio) fica em `config.json` (`nova_partida`). A revanche troca as cores, mantém o relógio e não muda essa escolha | Nada de preferências no navegador |
| Relógio (1.3) | `relogio.py`: o servidor conta com `time.monotonic()`. O relógio começa depois do primeiro lance de cada lado (esses dois lances não gastam tempo nem ganham incremento, como no Lichess). Com o app fechado o relógio fica parado (o tempo é gravado ao fechar); com o app aberto ele não para, mesmo fora da tela de partida. O tempo das contas do Stockfish para as ajudas é devolvido ao jogador (`Relogio.sem_contar`). A tela só mostra e, quando o tempo dela chega a zero, pergunta ao servidor | O servidor é a fonte do tempo; sem trapaça nem desvio com a janela minimizada |
| Tempo do computador (1.3) | Com relógio: `(restante/45 + 0,6 × incremento) × fator` (fator sorteado entre 0,5 e 1,6), no máximo 12 s e 15% do que resta; lances de livro ×0,35 e lance único ×0,25. O nível 8 limita a busca a esse tempo. Sem relógio continua a pausa de 0,5 a 2,5 s | Gasta tempo proporcional ao controle e não perde por tempo de propósito |
| Aviso "esse lance entrega peça" (1.3) | Stockfish na profundidade 10 antes e depois do lance. Avisa se, seguindo a linha principal (até 10 meios-lances), o jogador perde material ≥ 2 (`sempre`: qualquer peça) ou ≥ 4 (`grandes`: torre ou dama), **e** a avaliação cai pelo menos 150 cp; um mate permitido sempre avisa | Na escala do Stockfish 19 os centipeões "achatam": perder um bispo deu −726 e perder a dama, −810. Só por centipeões não dava para separar "peça" de "perda grande" |
| Ameaça e dica (1.3) | Ameaça: técnica do lance nulo (passa a vez, profundidade 9); é ameaça se o adversário ganharia ≥ 200 cp ou teria mate. Dica: melhor lance na profundidade 12, com uma frase montada por regras simples (mate, promoção, captura que ganha material, peça em perigo, roque, xeque, desenvolvimento). Pedir de novo na mesma posição não gasta outra ajuda | Sem IA e rápido; as explicações mais ricas são da 2.3 |
| Engrenagem das ajudas (1.3) | Parte do padrão do nível; o jogador pode diminuir ou aumentar qualquer ajuda (ex.: ligar dicas no nível 8). Vale só para a partida e fica gravada com ela. No modo Livre não há engrenagem nem ajuda; com relógio, desfazer fica desligado mesmo que esteja ligado | "Partindo do padrão do nível", como pede a 1.3 |
| "Continuar partida em andamento?" (1.3) | O menu pergunta uma vez por abertura do app (variável do módulo JS, nada no navegador), sobre a partida em andamento mais recente: Continuar, Desistir dela ou Agora não. As outras ficam em "Minhas partidas" com o botão "Continuar" | Não insistir a cada volta ao menu |
| Fila do motor com prioridade (2.1) | `motor.py` usa uma fila com prioridade: pedidos das partidas (`PRIORIDADE_PARTIDA`) passam na frente dos da análise (`PRIORIDADE_ANALISE`). A análise pede **uma posição por vez** (teto de 4 s cada) | Uma análise longa não atrasa o lance do computador nem as ajudas: no máximo uma posição (~0,3 s) fica na frente. Medido: o nível 7 respondeu em ~1 s com uma análise rodando |
| Análise (2.1) | `analise.py`: cada posição é avaliada uma vez (a inicial e a de depois de cada lance), em profundidade 16 (ou tempo fixo por posição), configurável em `config.json` (`analise`: `automatica`, `profundidade`, `tempo_por_lance_s`). Posições finais (mate, empate) vêm das regras, sem motor. Cada análise começa com `ucinewgame`. Só partidas **terminadas** são analisadas | Resultado repetível (a mesma partida dá os mesmos números); analisar no meio da partida seria "colar" |
| Classificação e win% (2.1) | Win% do Lichess com centipeões limitados a ±1000 e mate = ±1000 (como o Lichess). Limites 5/10/20 em `LIMITES`. "Melhor" = o lance do motor nessa profundidade. Mate perdido (tinha mate forçado e deixou de ter) e mate permitido (passou a levar mate forçado) são marcas à parte e, no mínimo, imprecisão; o lance do motor nunca recebe essas marcas | Com o achatamento do Stockfish 19, a win% separa bem: entregar a dama em posição igual perde ~44 pontos (capivarada), e jogar "só" +8 em vez de +9 quase não perde nada |
| Precisão (2.1) | Fórmula do Lichess (`gameAccuracy`): precisão de cada lance por `103,1668·e^(−0,04354·perda) − 3,1669 + 1`; peso de cada lance = desvio-padrão da win% numa janela (2 a 8 lances, limitado a 0,5–12); precisão final = média entre a média ponderada e a média harmônica. A posição inicial usa a avaliação real (o Lichess usa 15 cp fixos) | É o que pede a seção 5; a média harmônica faz uma capivarada pesar bastante |
| Tela de revisão (2.2) | A posição mostrada é a de **depois** do lance escolhido, com a seta azul (lance jogado) e a verde (melhor lance da posição anterior, quando é outro). O gráfico (SVG próprio) e a barra usam a win% das brancas; a barra só escreve os centipeões em peões ("+1,2") ou o mate ("M3", "#"). A lista é redesenhada só quando chega uma análise nova; navegar só troca o destaque | Win% não distorce com o achatamento do Stockfish 19; atualizar só o que muda não faz cliques se perderem |
| "Jogar daqui" (2.2) | `POST /api/partidas` aceita `fen` (posição validada; partida já terminada é recusada). O número do lance continua, a contagem dos 50 lances recomeça do zero, o livro de aberturas não é usado e a posição não entra na "última escolha" da Nova partida. O PGN leva as tags `FEN`/`SetUp`. Na revisão, o modal pergunta nível, cor, modo e relógio; durante o "Tentar de novo", começa da posição de **antes** do erro | Uma partida nova a partir de uma posição; a regra dos 50 lances herdada encerraria a partida cedo demais sem motivo para quem treina |
| "Tentar de novo" (2.2) | `POST /api/partidas/{id}/analise/tentativa` (`ply`, `uci`): a avaliação de antes é a gravada; a de depois é calculada na profundidade da análise, com `PRIORIDADE_PARTIDA`. "Acertou" = o lance seria melhor ou bom, sem mate perdido/permitido; "melhorou" = perde pelo menos 2 pontos a menos que o lance da partida. Vale nas imprecisões, erros e capivaradas do jogador; "Próximo erro meu" pula só entre erros e capivaradas (como pede a 2.2) | O jogador está esperando a resposta; os mesmos limites da classificação valem para a tentativa |
| Banco da análise (2.1) | Migração 3: tabela `analises_partidas` (resumo, precisão de cada lado, contagens em JSON, profundidade) e colunas `precisao`, `mate_perdido`, `mate_permitido` em `analises_lances`. Avaliações gravadas do ponto de vista das brancas; `mate = 0` = a posição é xeque-mate (só em `aval_depois`: quem jogou deu o mate). "Analisar de novo" apaga e regrava as linhas da partida | Resumo pronto para listas (Minhas partidas, Progresso) sem recalcular |

| Motivos táticos (2.3) | `motivos.py` olha dois lados de cada lance com problema: o **jogado** (pela resposta do adversário, que é a linha gravada no lance seguinte) e o **melhor** (pela linha gravada no próprio lance). Um lance "melhor" mostra o que ele aproveitou; um lance "bom" não tem motivo. Toda tática só vale se a linha do computador confirma: quem a aplica ganha pelo menos 2 de material (peão = 1) **além** do que o primeiro lance captura, contado no fim da linha depois da resposta do outro lado, e captura uma das peças atacadas (uma peça-alvo que foge capturando deixa de contar). Uma captura "de graça" tem de valer já na resposta seguinte (2 meios-lances) e continuar valendo no fim. Na dúvida, nenhum motivo e nenhuma frase | Material, e não centipeões (escala do Stockfish 19). Medido numa amostra de 18 partidas entre os níveis 1–3: sem essas regras, uma troca (`cxd4 exf6`) virava "ganhou material" e uma recaptura seguida de troca virava "ataque descoberto" |
| Motivos no banco (2.3) | `analises_lances.motivos` = JSON `{"versao": N, "motivos": [...]}`; cada motivo tem `lance` (`jogado`/`melhor`), `tipo` (`pendurada`, `troca_ruim`, `garfo`, `cravada`, `espeto`, `xeque_descoberto`, `ataque_descoberto`, `peca_presa`, `mate`, `promocao`, `rei_exposto`), os lances em SAN inglês e as peças pelo nome com a casa. `explicacao` guarda a frase. Gravados junto com a análise ("Analisar de novo" refaz); se estiverem vazios ou de outra `VERSAO`, são calculados na leitura a partir do que está gravado, sem Stockfish. A frase mostrada é sempre refeita dos motivos | Partidas analisadas antes da 2.3 ganham motivos sem reanálise; mudar um detector só exige aumentar `motivos.VERSAO` |
| Banco de puzzles (3.1) | `dados/puzzles.db` é refeito inteiro a cada importação (gravado em `puzzles.db.tmp` e trocado no fim), sem migrações: `PRAGMA user_version` = versão do formato (`puzzles.VERSAO_FORMATO`); outro formato = "não importado". Tabelas `puzzles` (com `fen` **já depois do lance do adversário**, `solucao` em UCI a partir dela — o 1º lance é do jogador —, `fen_antes` + `lance_adversario` para animar, `cor` do jogador e `lances_jogador`), `puzzles_temas` (chave `(tema, rating, puzzle_id)`, que serve de índice por tema e faixa de rating) e `info`. Índice por rating. Sem WAL e só conexões curtas (abrir, ler, fechar), para a troca do arquivo funcionar no Windows | Um banco só de leitura, fácil de trocar por um mais novo; a 3.2 não precisa lembrar que o 1º lance do Lichess é do adversário |
| Seleção dos puzzles (3.1) | Uma passada pelo arquivo (~5,8 milhões de linhas), sem guardar tudo na memória. Qualidade: popularidade ≥ 80, jogado ≥ 300 vezes, desvio do rating ≤ 90. Faixas de 200 pontos de 400 a 2600 (abaixo de 400 entra na primeira; 2600+ fica fora), com pesos 11,12,12,12,11,10,9,8,6,5,4 (% de 100 mil). Em cada faixa, cada tema tem uma cota mínima (básicos: 5 a 10%; outros de tática/mate/final: 0,2%; descritivos como `short`, `middlegame`, `crushing`: nenhuma) e o resto é sorteio entre todos; o sorteio usa um hash fixo do id (repetível). Tudo em constantes no topo de `importacao_puzzles.py` | Mais material para iniciantes e nos fundamentos, sem perder variedade; mesma entrada = mesma seleção |
| Download dos puzzles (3.1) | `dados/downloads/lichess_db_puzzle.csv.zst.parcial` + um `.json` com ETag/Last-Modified; retomada com `Range` + `If-Range` (se o arquivo mudou no servidor, recomeça). Só ganha o nome final quando chega inteiro; o arquivo é apagado depois da importação. As colunas do CSV são lidas pelo nome (em nov/2026 o Lichess acrescentou `DailyDate`, ignorada) | Cancelar ou perder a conexão não perde o que já foi baixado e nunca deixa arquivo ou banco pela metade |
| Temas dos puzzles (3.1) | `temas.py`: tabela única `TEMAS` (nome em português, descrição curta, grupo, se é básico e os **motivos da 2.3** ligados a cada tema). `temas_do_motivo("garfo") → ["fork"]` é o caminho da 5.4 para recomendar puzzles pelos erros. Tema desconhecido aparece com o nome original (a importação registra no log) | Uma tabela para a importação, a tela de puzzles e o painel de progresso |
| Frase dos motivos (2.3) | No máximo duas frases: o que deu errado no lance jogado + o que o melhor lance fazia. "Você"/"o computador" conforme quem jogou; peças com artigo e casa ("o bispo de e3"), lances em português. No "Tentar de novo", só o lado jogado (não revela a resposta) | Curto e didático para quem está voltando |
| Rating de puzzles (3.2) | `glicko2.py` (Glickman 2013, conferido com o exemplo do artigo): começa em 800 / desvio 350 / volatilidade 0,06, τ = 0,5. Cada puzzle é um período de rating contra o rating e o desvio do próprio puzzle (os do Lichess). Vitória = resolver sem nenhum erro, dica ou solução vista. **Só a primeira vez** que o jogador vê um puzzle muda o rating (revisões não mudam). Piso do desvio 45 e do rating 100, teto do desvio 350; o desvio cresce com os dias sem puzzles (um período sem jogos por dia). Desvio > 110 = "provisório" (mostrado como "812?"). Gravado em `ratings` e em `historico_ratings` a cada puzzle | Como no Lichess. Com o desvio inicial alto, os primeiros puzzles mexem muito no rating (+158 / −111 medidos) e depois ele se acalma |
| Resolver puzzles (3.2) | `treino_puzzles.py`: o servidor confere cada lance (a tela só recebe a solução no fim). Cada puzzle aberto é uma `Tentativa` na memória (as 30 últimas). O resultado é gravado **uma vez**: no primeiro erro (lance errado, dica ou "ver solução") ou ao resolver sem erro; abrir e sair sem jogar não conta. Lance certo = o da solução ou **qualquer xeque-mate**; num puzzle de mate (tema `mate` ou solução que termina em mate), um lance diferente vale se o Stockfish (profundidade 18, até 1,5 s, `PRIORIDADE_PARTIDA`) achar mate forçado em no máximo os lances que faltavam; daí em diante a resposta e os lances seguintes vêm do Stockfish (a dica usa a linha dele). Puzzles sem mate só aceitam a solução. "Ver solução" fora da linha recomeça a solução do puzzle | Como no Lichess. Conferido em 450 puzzles de mate do banco: o Lichess já garante solução única, então o mate alternativo quase só aparece como "outro mate em 1" |
| Escolha dos puzzles (3.2) | Alvo = o rating atual; faixa de ±75, alargada para 150, 300, 600, 1200 e 3000 até achar um puzzle **nunca visto** (sorteio dentro da faixa). "Por tema" usa `puzzles_temas` com a mesma regra (resolve a falta de cravada/espeto/peça presa nas faixas baixas). Se o jogador viu todos, repete um. Revisão: os puzzles com `proxima_revisao` ≤ hoje, os mais atrasados primeiro; um puzzle que sumiu do banco (download novo) sai da revisão | Simples e sem guardar nada no puzzles.db (só leitura) |
| Revisão dos erros (3.2) | `puzzles_progresso.intervalo_dias`/`proxima_revisao`: errou (em qualquer modo) → volta em 1 dia; acertou na revisão → 3, depois 7, depois 14; acertou no de 14 → sai da revisão; errou na revisão → recomeça em 1 | Os intervalos 1, 3, 7, 14 da seção 5 |
| Progresso dos puzzles (3.2) | Migração 4: tabela `puzzles_tentativas` (puzzle, data local, modo, tema escolhido, `primeira`, `acertou`, erros, dica, solução vista, concluiu, rating do puzzle, temas copiados, rating antes/depois). "Hoje" = tentativas registradas hoje (e quantas certas); sequência = dias seguidos com pelo menos uma tentativa, contando até hoje ou até ontem (se hoje ainda não teve); taxa por tema = acertos de primeira ÷ puzzles vistos pela primeira vez com aquele tema. `ProgressoPuzzles(agora=...)` aceita uma data falsa (testes) | O puzzles.db é refeito a cada download; por isso os temas vão copiados. A 5.4 usa a mesma tabela para os gráficos |
| Formato das lições (4.1) | `app/conteudo/licoes/trilha.json` (módulos em ordem, com a lista de ids) + um `<id>.json` por lição (`titulo`, `resumo`, `passos`). Lances em **SAN inglês** (como no PGN) e textos em português com um "markdown" mínimo (`**negrito**`, parágrafos, listas `- ` e `1. `). Setas `[de, para, cor]` e destaques `casa` ou `[casa, cor]` (cores verde/vermelho/azul/amarelo). `exercicio`: `respostas` (uma ou mais), `erros_comuns` (`lance` ou `lances` + `retorno`), `retorno_errado`, `dica`, `acerto`, `continuacao` (cada etapa com o `adversario` e as respostas seguintes) e `conceitual` (a pergunta pede um tipo de lance: "defenda", "bloqueie"). Se uma resposta dá mate, qualquer mate vale. `jogar_ate`: `objetivo` (`mate` / `promover` / `nao_perder` + `lances`) e `adversario` (`"forte"` = Stockfish 0,3 s por lance, ou um nível 1–8 da 1.2). `licoes.py` confere tudo ao carregar (FEN válida, lances legais em todas as posições a que as respostas levam, respostas que existem, quiz com uma opção certa) e junta todos os problemas numa lista | JSON escrito à mão, mas sem lance inventado: um erro de digitação aparece na carga (e no teste), não no meio da lição |
| Condução das lições (4.1) | `treino_licoes.py`: o servidor é a autoridade (a tela recebe os passos sem respostas, como nos puzzles). Cada lição aberta é uma `Sessao` na memória (as 20 últimas); abrir de novo continua a sessão aberta ("Recomeçar" descarta). Dica do exercício em degraus: o texto (se houver) → a peça (círculo) → a resposta jogada; cada degrau conta uma dica. "Jogar até": falhar (afogar, estourar o limite, perder a peça promovida, perder material sem recaptura) conta um erro e a posição recomeça pelo botão; depois de 2 falhas aparece "Pular este passo" (sem Stockfish, logo). No "não perder material", uma troca (o adversário captura e dá para recapturar) não falha | Mesmo modelo dos puzzles; ninguém fica preso na trilha por um "jogar até" difícil |
| Estrelas e desbloqueio (4.1) | Falhas = erros + dicas. 0 = 3 estrelas; até 3 = 2; mais = 1. Fica o melhor resultado (refazer nunca tira estrelas). `licoes_progresso` (migração 1, sem mudança de esquema): `status` `iniciada`/`concluida`, `estrelas`, `iniciada_em`, `concluida_em` (a primeira) e `tentativas` (lições começadas). O desbloqueio não é gravado: a lição está liberada se a anterior **na ordem da trilha** (atravessando os módulos) estiver concluída | Simples; mudar a ordem da trilha não deixa nada "preso" no banco |
| Puzzles nas lições (4.2) | Passo novo `puzzle` (`texto`, `tema` de `temas.py` sem os descritivos, `rating` de 400 a 1600, `quantidade` de 1 a 5), validado em `licoes.py`. Os puzzles são sorteados quando o jogador **chega ao passo**: `puzzles.escolher` com o rating fixo do conteúdo como alvo, de preferência curtos (até 3 lances do jogador, até 6 sorteios), sem repetir os já vistos na tela de Puzzles nem os já usados em lições desde que o app abriu. Conferência própria e simples (lance da solução ou qualquer xeque-mate, sem Stockfish); dica em dois degraus (a peça, depois o lance feito pelo servidor); erros e dicas contam para as estrelas da lição; "Próximo puzzle" fica no mesmo passo. **Esses puzzles não mexem no rating de puzzles, não entram na revisão dos erros e não são gravados em `puzzles_tentativas`.** Sem o `puzzles.db` (ou sem puzzle novo do tema), o passo já vem resolvido, com um aviso para baixar o banco, e não conta falha | Na lição o jogador já sabe o tema e o rating é baixo de propósito: contar no rating inflaria o número. O app tem de funcionar sem o banco baixado. Sem migração nova (o esquema continua na 4) |
| Conteúdo dos módulos 3 a 6 (4.2) | 21 lições (6 de táticas, 5 de abertura, 5 de finais, 5 de estratégia), cada uma com 7 a 10 passos e terminando em texto. As posições de tática vêm do banco do Lichess (puzzles simples, conferidos com o mesmo critério do teste) ou foram montadas à mão; todas passam no `test_licoes_conteudo.py`. Nas aberturas, a maioria dos exercícios é `conceitual` (vários lances bons aceitos). Os "jogar até promover" (contra `"forte"`) têm o limite de lances medido jogando com o Stockfish contra o Stockfish (limite ≈ 2 a 3 vezes o necessário), e o teste exige a posição ganha (≥ +400) | Nada de lance inventado, e ninguém fica preso num final por um limite apertado demais |
| Formato do repertório (4.3) | `app/conteudo/aberturas/repertorio.json` (a ordem) + um `<id>.json` por abertura: `cor`, `titulo`, `lances` (para mostrar), `resumo`, `plano` (o "markdown" das lições), `linhas` (`nome`, `resumo`, `lances` em SAN inglês desde a posição inicial; juntas formam a árvore), `ideias` (a explicação de **cada** lance; a chave é a sequência até ele: `"e4 e5 Nf3"` explica Cf3), `duvidosos` (lances fracos do adversário, de propósito: iscas e erros típicos) e `em_vez_de` (retornos prontos para lances fora do repertório; a chave é a sequência antes do lance do jogador). `aberturas.py` confere ao carregar: lances legais e escritos como o python-chess escreve, toda linha termina num lance do jogador, nenhuma linha é o começo de outra, **numa posição com o jogador na vez há um só lance do repertório** (mesmo por transposição) e com a mesma explicação, toda ideia pertence a um lance e vice-versa | Escrito à mão como as lições, e a tela de Praticar nunca fica com dois "lances certos" na mesma posição |
| Treino de aberturas (4.3) | `treino_aberturas.py`: o servidor é a autoridade. **Aprender** recebe a abertura inteira (é o modo de mostrar). **Praticar**: o servidor sorteia uma das linhas **menos praticadas** e a tela só recebe os lances já jogados; o adversário responde com a linha sorteada; lance fora do repertório = a peça volta, o retorno pronto (se houver) + o lance esperado com a ideia e a seta, e o jogador joga de novo; "Não lembro" mostra o lance e conta como erro. Cada posição conta **uma vez por sessão** (a primeira tentativa ali). **Revisão**: as posições vencidas (de todas as aberturas ou de uma), uma por vez, chegando com os lances até ela. Sessões na memória (as 20 últimas) | Mesmo modelo dos puzzles e das lições; sortear pela menos praticada faz o jogador passar por todas as linhas sem escolher |
| Repetição espaçada por posição (4.3) | Migração 5: `aberturas_posicoes` (abertura, posição = EPD do python-chess com o jogador na vez, acertos, erros, `intervalo_dias`, `proxima_revisao`) e `aberturas_linhas` (vista, praticada, quantas vezes, quantas sem erro). Primeira resposta (certa ou errada) → volta em 1 dia; acertou **no dia ou depois** da data → 3, 7, 14 e, acertando a de 14, **dominada** (sai da revisão); errou em qualquer modo → recomeça em 1. Acertar **antes** da data não muda nada; praticar no dia da revisão conta como revisão. Posição que saiu do repertório sai da revisão. `aberturas_progresso` (migração 1) guarda o resumo: `status` `iniciada`/`aprendida`/`praticada`/`dominada`, `estrelas`, `ultimo_em`, a `proxima_revisao` mais próxima e os totais | Os intervalos 1, 3, 7, 14 da revisão de puzzles; praticar cinco vezes no mesmo dia não "domina" nada |
| Estrelas das aberturas (4.3) | 1 = viu (no Aprender) ou praticou todas as linhas; 2 = praticou todas; 3 = praticou todas pelo menos uma vez sem erro. Nunca diminuem | Simples e ligado ao que o jogador fez em cada linha |
| Entrada do treino de aberturas (4.3) | Fica **dentro de Aprender**, numa aba: a tela Aprender ganhou as abas "Lições" (`#/aprender`) e "Aberturas" (`#/aberturas`); o treino é `#/abertura?id=…&modo=aprender\|praticar` (`&linha=N` escolhe a linha) ou `#/abertura?modo=revisao`. O cartão do menu diz "Lições passo a passo e o treino de aberturas" | O menu não cresce a cada treino; o treino de finais (4.4) pode virar uma terceira aba |
| "Jogar a partir daqui" nas aberturas (4.3) | No fim de uma linha (Praticar ou Aprender): modal com nível, modo e relógio (o nível e o modo começam na última escolha da Nova partida); a cor é a do repertório; usa o `POST /api/partidas` com `fen` e `lembrar: false` (a contagem dos 50 lances recomeça, como no "Jogar daqui" da 2.2) | Reaproveita o que já existia |
| Conteúdo do repertório (4.3) | 31 linhas (Italiana 7, Londres 7, 1...e5 9, GDR 8), 294 lances, 148 posições com o jogador na vez. Conferido com o Stockfish (profundidade 14) em `test_aberturas_conteudo.py`: lance do repertório perde menos de 4 pontos de win% (nem imprecisão), lance do adversário menos de 8 (se não for `duvidoso`), um `duvidoso` perde pelo menos 4, e nenhuma linha termina com o jogador pior que −80 cp | Nada de lance inventado. Linhas candidatas que não passaram foram trocadas ao escrever (ex.: 3...h6 4.d4 Cxd4?! e 4...Bc5?? viraram 4...Cf6; o 5.Ce5?? contra 3...Cd4 ficou só como retorno pronto) |
| "Analisar a posição" (3.2) | Abre o **tabuleiro livre** (`#/teste?fen=…&lances=…&cor=…&ver=1`) com a posição de antes do lance do adversário, esse lance e a solução já carregados, girado para a cor do jogador e mostrando a posição do puzzle. O jogador anda pelos lances (← →) e move os dois lados; mover no meio da lista apaga os lances seguintes (vale também para o tabuleiro de teste) | Mais simples que "Jogar daqui": não pede nível nem cria uma partida salva, e deixa testar as respostas do adversário |
| Formato dos finais (4.4) | `app/conteudo/finais/lista.json` (grupos em ordem) + um `<id>.json` por final: `titulo`, `resumo`, `explicacao` (o "markdown" das lições), `objetivo` (`mate` / `promover` / `empatar` + `lances`, até 50), `dicas` (1 a 3 frases da técnica), `acerto`, `licoes` (pré-requisitos, ids da trilha) e `posicoes` (2 a 6 FEN; o jogador joga com a cor que tem a vez). `finais.py` confere ao carregar: FEN válida e não terminada, objetivo conhecido, limite, material que faz sentido (mate com material para dar mate, promover com peão, empatar contra quem pode vencer), posições repetidas e lições que existem | Mesmo modelo das lições e das aberturas: um erro no conteúdo vira uma lista de problemas, e não um defeito no meio do treino |
| Treino de finais (4.4) | `treino_finais.py`: o servidor é a autoridade. Cada tentativa é uma `Sessao` na memória (as 20 últimas) com UMA posição sorteada (nunca a mesma da tentativa anterior do final). O adversário é o Stockfish com força máxima, 0,3 s por lance (medido: o mesmo tempo do "forte" das lições basta; com finais de poucas peças ele chega a profundidades altas), pedido com `analisar` para vir também a avaliação. Os objetivos usam as contas do "jogar até" (`treino_licoes.depois_do_jogador`/`depois_do_adversario`), que ganharam o `empatar` e o parâmetro `avaliacao` (só os finais passam; nas lições é `None` e nada muda). Dica em degraus: as frases da técnica, uma por vez, e depois a seta do Stockfish (profundidade 14, cada pedido uma seta nova). Recomeçar no meio (depois de algum lance) conta como falha | Mesmo modelo das lições; com a avaliação, o jogador fica sabendo na hora quando a vitória escapou ou quando a defesa ficou perdida |
| Objetivos com a avaliação (4.4) | Do ponto de vista do jogador, em centipeões (Stockfish 19): `empatar` falha quando a avaliação cai a −200 ou menos (`LIMIAR_PERDIDO`) e cumpre com empate pelas regras (afogamento, material, repetição, 50 lances) ou ao chegar ao limite de lances; `promover` falha quando a avaliação fica em +30 ou menos (`LIMIAR_ESCAPOU`: "a vitória escapou") e cumpre, mesmo com a peça nova ou o peão capturados, se ficar em +300 ou mais (`LIMIAR_GANHO`: na Lucena a torre adversária se entrega pelo peão). No `mate` a avaliação **não** é usada: sem peões o Stockfish encolhe a nota conforme a regra dos 50 lances se aproxima (medido: rei e torre contra rei "virava empate" perto do 46º lance). Perder a peça e ficar sem material diz qual peça foi capturada | Medido: rei e peão contra rei e torre e peão contra torre empatados ficam entre −50 e +15; perdidos, de −375 para baixo; rei e torre contra rei, ganho, fica perto de +400 |
| Progresso dos finais (4.4) | `finais_progresso` (migração 1, **sem migração nova**; o esquema continua na 5): `tentativas` (posições começadas), `sucessos_seguidos` (cumprir sem a seta soma; falhar, desistir no meio ou cumprir com a seta zera), `estrelas` (1 = cumpriu, 2 = cumpriu sem a seta, 3 = dominado; nunca diminuem), `status` (`novo`, `tentado`, `vencido`, `dominado`; dominado não volta atrás) e `ultimo_em` | "Dominado depois de 3 sucessos seguidos" (seção 5), sem contar o que a seta do computador fez pelo jogador; a dica em texto só explica a técnica e pode |
| Entrada do treino de finais (4.4) | Terceira aba do Aprender ("Finais", `#/finais`, em `ABAS_APRENDER`); o treino é `#/final?id=…`. O cartão do menu diz "Lições passo a passo e o treino de aberturas e de finais" | Como decidido na 4.3 |
| Testes lentos (4.4) | Os testes de conteúdo com o Stockfish (lições, aberturas e finais) levam a marca `lento` (registrada em `testes/conftest.py`): `pytest -m "not lento"` pula todos eles no dia a dia; o `pytest` sem opções continua rodando tudo | A suíte inteira passou a levar ~10 min com os finais; sem os lentos, ~2,5 min |
| Provedores da IA (5.1) | `ia.py`: tabela `PROVEDORES` (nome, `base_url`, modelo sugerido, site da chave). Ordem padrão Groq → OpenRouter → NVIDIA. Sugestões gratuitas conferidas em 21/11/2026 nas listas de modelos dos provedores: Groq `openai/gpt-oss-120b`, OpenRouter `google/gemma-4-31b-it:free`, NVIDIA `google/gemma-4-31b-it` (o campo é editável e "Usar a sugestão" volta a ela). `config.json` → `ia`: `ligada` (padrão **desligada**), `ordem`, `tempo_limite_s` (10/15/25/40/60, padrão 25) e, por provedor, `chave` e `modelo`; `ia.normalizar` devolve sempre uma seção válida | Os modelos gratuitos mudam com o tempo; a sugestão é só o ponto de partida |
| Cliente da IA e fallback (5.1) | `ClienteIA.conversar`: um `POST {base_url}/chat/completions` (formato OpenAI, httpx) por provedor, na ordem; sem chave = pula; 401/403 (chave), 402/429 (limite), 404 (modelo), 5xx, demora acima do tempo limite (timeout de leitura do httpx), sem rede, resposta vazia ou ilegível, ou texto **recusado pelo conferidor** → o próximo. Todos falharam → `IAIndisponivel` com uma mensagem amigável por provedor, e quem chamou usa a frase da 2.3. O `<think>…</think>` de modelos que "pensam alto" é tirado. `transporte` troca a rede por uma falsa (`criar_app(transporte_ia=...)`) | Um cliente só para os três; sem internet o app segue com a explicação automática |
| Chaves de API (5.1) | Só em `dados/config.json`. A API devolve `chave_configurada` e `chave_final` (os 4 últimos, só se a chave tiver 16+ caracteres). Chave com espaço/caracteres estranhos é recusada sem ser repetida na mensagem. O log grava só provedor, modelo, código HTTP e tempo; `httpx`/`httpcore` ficam em WARNING (`logs.py`); o aviso de "pedido inválido" (`main.py`) passou a gravar só onde e o tipo do problema, nunca o valor recebido. "Testar conexão" usa a chave digitada sem gravá-la | Regra 3; um teste confere o log (com DEBUG ligado) e todas as respostas da API |
| Regra de ouro no prompt (5.1) | `explicacoes_ia.py`: mensagem de sistema (professor paciente, PT-BR, iniciante; não calcula; só cita lances dos DADOS, em notação portuguesa; sem centipeões; sem markdown) + DADOS: quem jogou (o aluno ou o computador) e a cor, o lance com número, a classificação explicada, o melhor lance, a linha do computador (numerada, em português), a resposta esperada do adversário (a linha gravada no lance seguinte), as avaliações **em palavras** (pela win%: equilibrada, pequena vantagem, vantagem clara, ganha; mate em N), mate perdido/permitido, a frase da 2.3, os motivos (JSON com os lances em português), as peças por casa e a FEN. Resumo: lances da partida, resultado, nível, precisão e os até 6 lances do jogador que mais custaram (com o melhor lance e a frase), pedindo 3 linhas "1." "2." "3." | A IA só redige; tudo o que ela pode afirmar já está nos dados |
| Conferidor (5.1) | `conferidor.py`: acha os lances no texto (português e inglês, com xeque, promoção e roque `O-O`/`0-0`) e compara com os lances dos dados (jogado, melhor, as duas linhas, os dos motivos; no resumo, também todos os lances da partida). "R" vale como rei (português) ou torre (inglês). Uma casa sozinha depois de "de", "em", "para", "casa"… é casa, não lance. A frase com lance fora dos dados sai do texto (o número de item "1." é preservado) e a tela recebe um aviso com o lance; se sobrar menos da metade do texto, a resposta é recusada e vai para o próximo provedor | "Lances citados que não estão nos dados são descartados ou sinalizados" (seção 5): os dois, conforme o tamanho do estrago |
| Cache da IA (5.1) | `analises_lances.explicacao_ia` (migração 1) e `analises_partidas.resumo_ia` (**migração 6**, só acrescenta a coluna) guardam um JSON com `versao`, `chave` (hash das mensagens enviadas + `VERSAO_PROMPT`), texto, provedor, modelo, avisos e data. "Analisar de novo" **preserva** os dois (o `gravar` regrava `explicacao_ia` depois do DELETE e usa UPSERT em `analises_partidas`); a explicação só é mostrada se a chave bater com os dados atuais (`ExplicacoesIA.guardadas`), senão é pedida de novo quando o jogador clicar. "explicar de novo"/"Fazer de novo" forçam um pedido novo | Não gasta cota repetindo o pedido; uma análise que muda os dados não deixa uma explicação velha na tela |
| Explicações na revisão (5.1) | API: `GET /api/partidas/{id}/ia` (estado da IA e as explicações que valem), `POST …/ia/explicar` (`ply`, `refazer`) e `POST …/ia/resumo` (`refazer`); a resposta tem `origem` `ia` ou `automatica` (com `mensagem` amigável e as `tentativas`). Na tela: "✦ Explicar com IA" no comentário de cada lance analisado (depois da frase da 2.3, que continua sendo o padrão), "O professor (IA) está escrevendo…", o texto num bloco azul "Professor (IA, Groq)" com os avisos; falha = bloco vermelho com o motivo e "Abrir Configurações" quando é chave/IA desligada. "Resumo da partida" (4º botão, grade 2×2) abre um modal: com IA, "Os 3 principais aprendizados"; sem IA, "O que mais custou nesta partida" (as frases da 2.3 dos 3 piores lances) | A IA é um extra: sem ela a revisão é a mesma da 2.3 |
| Configurações (5.1) | Tela `#/configuracoes` (`telas/configuracoes.js`; cartão do menu ativo): IA (liga/desliga, um cartão por provedor na ordem com ▲▼, chave em campo de senha que nunca recebe a chave de volta, modelo, "Testar conexão", "Apagar a chave", tempo de espera, "Salvar a IA") e Análise (automática, profundidade 10–20, "Salvar a análise"). `POST /api/config/ia`, `POST /api/config/ia/testar`, `POST /api/config/analise`, `GET /api/config`. `config.atualizar_config` lê, muda e grava sob uma trava | A pendência "Configurações (5.1)"; o `tempo_por_lance_s` continua só no arquivo (a tela avisa quando ele está em uso) |
| Contexto de cada pergunta (5.2) | `chat_professor.py`: a cada pergunta, o Stockfish calcula a posição mostrada com **MultiPV 3** (profundidade 14, teto de 2,5 s por busca, `PRIORIDADE_PARTIDA`: o aluno está esperando; a análise em segundo plano fica atrás) e os DADOS levam a avaliação em palavras, os 3 melhores lances descritos ("o cavalo de f3 vai para d4 e captura o cavalo") com a linha em português. Os resultados ficam num cache na memória (64 posições): perguntar de novo na mesma posição não refaz a busca. Na revisão também vai a análise gravada do último lance (as linhas de `explicacoes_ia.fatos_do_lance`, que saiu de `dados_do_lance` sem mudar o texto das explicações). Posição terminada (mate, empate): só as regras, sem motor | A regra de ouro: a IA só redige o que o computador calculou para aquela posição |
| Lances citados na pergunta (5.2) | Achados com o mesmo leitor do conferidor (`conferidor.achar_lances`; na pergunta, "e"/"ou" antes de uma casa não fazem dela só uma casa: "e5 ou d4?" cita dois lances), em português ou inglês ("R" = rei ou torre; "cf3" = "Cf3"); no máximo 3 (os das perguntas anteriores na mesma posição continuam nos DADOS). **Legal**: classificação pelos limites da análise (contra o melhor do MultiPV), avaliação depois, a melhor resposta do adversário e a linha, o material no fim da linha e a frase da 2.3 (`motivos_da_tentativa`). **Ilegal**: o motivo pelas regras, sem motor (`por_que_ilegal`: peça cravada, rei em xeque, casa atacada, vez do outro lado, roque sem direito/com peças no caminho, casa ocupada, peão que só captura na diagonal, peça que não chega). Na revisão, um lance que não vale agora mas valia **no lugar do último lance** é analisado na posição de antes, e o próprio último lance é reconhecido. A tela mostra "Conferido pelo computador: Cxe5?!, Dxf7 (não é permitido)" | "Se a pergunta citar um lance, o app analisa esse lance antes de enviar" (seção 5) |
| Conferidor e prompt do chat (5.2) | O `SISTEMA` da 5.1 + regras do chat (2 a 5 frases, só o perguntado, dizer quando os DADOS não bastam, só xadrez). As perguntas e respostas anteriores **da mesma posição** (até 4) vão como mensagens `user`/`assistant`; os DADOS só na última. A resposta passa pelo mesmo `_aceitar` da 5.1 (frase com lance fora dos dados sai com aviso; mais da metade tirada = recusada e o próximo provedor), com os lances do MultiPV, dos citados e da análise do último lance como permitidos. IA desligada ou sem chave: a mensagem amigável sai **sem** usar o Stockfish; Stockfish fora do ar: "não consegue olhar a posição" | Um cliente e um conferidor para as explicações e o chat |
| "Tentar de novo" e exercícios (5.2) | No "Tentar de novo" (`tentativa: true`) o chat é sobre a posição de antes do erro e fica no modo **sem a resposta**: os DADOS não levam os melhores lances nem a análise do lance (só a avaliação em palavras, o lance jogado na partida com a frase do lado jogado e os lances que o aluno citar), e o pedido manda não entregar a solução (as sugestões viram "Me dá uma pista?"). Nos **treinos** a pergunta só é aceita sem exercício em andamento, conferido no servidor pela sessão: puzzle terminado; passo da lição sem nada a resolver (texto, demonstração) ou já resolvido, ou entre dois puzzles; abertura no Aprender (sem sessão) ou no fim da linha do Praticar / com a posição da Revisão respondida; final com a tentativa terminada. Senão, 409 "Termine o exercício primeiro" | Citar um lance no "Tentar de novo" é como tentá-lo (lá nada é gravado); nos treinos com estrelas e rating, o chat seria uma dica de graça |
| Histórico do chat (5.2) | **Revisão:** migração 7, tabela `chat_professor` (partida, `ply` = a posição depois de quantos lances, `tentativa`, FEN, pergunta, resposta, provedor, nome, modelo, avisos e lances conferidos em JSON, data), ligada a `partidas` (ON DELETE CASCADE) e **não** a `analises_lances`: "Analisar de novo" não apaga o chat. Só a pergunta respondida pela IA é gravada (falha = nada gravado; a pergunta volta ao campo). O histórico do "Tentar de novo" é separado do da mesma posição na revisão (o normal tem a resposta). **Treinos: não grava** — a conversa vive na tela (por posição) e vai junto em cada pergunta; fechar a tela apaga | As partidas são o que o jogador revê; os treinos são curtos, as sessões deles já vivem na memória, e uma tabela para cada treino seria esquema demais para pouco uso |
| Painel do chat (5.2) | `componentes/chat-professor.js` (`criarChat` e `criarChatTreino`) + `js/chat-comum.js` (textos sem DOM). **Revisão:** abas "Revisão" / "💬 Professor" no painel (a navegação ⏮◀▶⏭⇅ fica visível nas duas; os 4 botões somem na aba do professor para o chat ganhar a altura; o painel ocupa a altura toda e a lista de mensagens rola). O chat acompanha a posição mostrada; "Você também perguntou em: 5. Dg4??" leva às outras posições com conversa. Mover uma peça no "Tentar de novo" volta para a aba da revisão (o retorno aparece lá). **Treinos:** um quadro "💬 Perguntar ao professor" que abre e fecha no fim do painel (puzzle, lição, abertura, final), com a mensagem de espera durante o exercício. Pergunta de até 300 letras | O painel da revisão já era apertado; numa aba ele não empurra nada |
| Chave colada na pergunta (5.2) | Uma pergunta com cara de chave de API (os começos `gsk_`, `sk-`, `nvapi-`, `xai-`, "Bearer ", um "token" de 32+ letras e números, ou uma das chaves configuradas) é recusada na tela e no servidor (400, sem repetir a pergunta), antes de ir para a IA, o banco ou o log. O log do chat grava só a partida, a posição e o provedor, nunca a pergunta | Regra 3: "o histórico do chat também não pode levar a chave" |
| Importar partidas (5.3) | `importacao_partidas.py`: um pedido por vez, numa thread (`ImportadorPartidas`), site por site. **Lichess:** `GET /api/games/user/{usuario}` em NDJSON com `pgnInJson`, `clocks`, `finished=true`, `ongoing=false`. **Chess.com:** `/pub/player/{usuario}/games/archives` e cada mês, em série (só URLs que começam por `https://api.chess.com/pub/player/`). `User-Agent` `Xadrez/<versão> (app local de estudo de xadrez; …)`, sem nada do usuário; httpx com tempo limite (10 s para conectar, 30 s de leitura). **Primeira vez:** as `PRIMEIRA_VEZ` (50) mais recentes de cada site. **Depois:** só as novas, das mais velhas para as mais novas, no máximo `MAXIMO_POR_VEZ` (200) por clique ("Ainda há partidas novas: clique de novo"). `config.json` → `importacao.<site>`: `usuario`, `desde` (o `createdAt` em ms do Lichess, usado no `since`; o `end_time` em s do Chess.com) e `ultima_em`. Na primeira importação o `desde` só é gravado se ela chegar ao fim; nas seguintes ele avança a cada partida lida (mesmo se parar no meio). Trocar o nome de usuário zera o `desde` daquele site | Respeita "um pedido por vez" (Lichess) e "pedidos em série" (Chess.com); cancelar ou cair a internet nunca pula partidas, e o índice único (origem, id_externo) garante que nada se repete |
| Erros da importação (5.3) | Sem internet, demora, 404 (usuário não existe), 410, 429 (limite: o app **não** insiste; "tente daqui a um minuto"), 401/403 e 5xx viram uma mensagem amigável por site; um site com erro não impede o outro. Conferido em 22/11/2026: o Chess.com às vezes responde **502 com uma página HTML** ("421 Misdirected Request" do Cloudflare) para um usuário que não existe, em vez do 404 da documentação; o app trata como "fora do ar, tente mais tarde" | Regra 9 |
| Partidas que ficam de fora (5.3) | Variantes (Lichess `variant` diferente de `standard`/`fromPosition`; Chess.com `rules` diferente de `chess`: Chess960, Crazyhouse…), partidas que não terminaram (Lichess `created`, `started`, `aborted`, `noStart`, `unknownFinish`; Chess.com sem `win` nem código de empate), menos de 2 meios-lances, posição inicial que não vale pelas regras, PGN ilegível ou com lance ilegal, e partidas em que o usuário não joga. Contadas por motivo e mostradas na tela. **Posição inicial diferente vale**: partida normal a partir de uma posição (Lichess `fromPosition`, Chess.com com `[SetUp]`/`[FEN]`) entra com `fen_inicial`, como o "Jogar daqui". O "abandono" do Chess.com (`abandoned`) e o `timeout` do Lichess (quem saiu da partida) são resultados de verdade e entram com o motivo "abandono" | A revisão já sabe lidar com partida que começa de uma posição; um abandono com lances ainda serve para revisar |
| Resultado e motivo das importadas (5.3) | Lichess: `winner` + `status` (`mate` → xeque-mate, `resign` → desistência, `outoftime` → tempo, `timeout` → abandono, `stalemate`, `insufficientMaterialClaim`, `cheat` → "trapaça detectada"; `draw` não diz o porquê: as regras na posição final dizem se foi repetição, 50 lances ou material, senão "empate combinado"). Chess.com: o lado com `win` e o código do outro (`checkmated`, `resigned`, `timeout`, `abandoned`, `lose`) ou o código de empate dos dois (`agreed`, `repetition`, `stalemate`, `insufficient`, `50move`, `timevsinsufficient`). Datas na hora local do computador (como o resto do app). Controle: `clock.initial/increment` (Lichess) e `time_control` "180+2" (Chess.com); partidas diárias/por correspondência ficam sem relógio e com o ritmo ("diária") | O vocabulário de motivos do app (o mesmo das partidas locais), mais "abandono" |
| Banco das importadas (5.3) | **Migração 8** (só acrescenta): colunas `adversario`, `adversario_rating`, `jogador_rating`, `conta`, `link`, `ritmo` em `partidas` e o índice `(origem, iniciada_em)`. A importada tem `modo = 'importada'`, `nivel` vazio, a origem, `id_externo` (id do Lichess; `uuid` do Chess.com), o PGN **como veio do site** (com os relógios) e `lances`. `Partidas.obter` carrega a importada como uma partida terminada (sem relógio nem ajudas; jogar nela dá 409); `listar` tem o filtro `origem` (`app`, `lichess`, `chesscom`); o nível e o modo só filtram as do app; o "Continuar partida em andamento?" só olha as do app | Um lugar só para todas as partidas: a análise, a revisão, a IA e o chat funcionam sem mudança |
| Análise automática das importadas (5.3) | Com "Analisar sozinho" ligado, só as `ANALISAR_AO_IMPORTAR` (5) **mais recentes de cada importação de cada site** entram na fila; as outras são analisadas pelo botão "Analisar partida" na revisão | Podem ser centenas (uma análise de 60 lances na profundidade 16 leva perto de um minuto); as mais recentes são as que o jogador quer rever |
| Adversário que é uma pessoa (5.3) | `partidas.lados_da_partida` diz quem é quem. As frases da 2.3 (`motivos.frase(..., adversario=)`) dizem "o adversário" ("O rei do adversário…"); a revisão mostra o site, o ritmo, o nome e o rating, "O adversário venceu", "Você × Adversário" e o "Jogar daqui" começa no nível e no modo da última Nova partida. A IA (explicação, resumo e chat) recebe "o adversário do aluno (uma pessoa)" e "contra outra pessoa, numa partida jogada no Lichess (ritmo blitz 3+2; rating do aluno 1500; rating do adversário 1520)"; **os nomes (o do adversário e a conta do aluno) nunca vão para a IA**. `VERSAO_PROMPT` = 2 | Seção 8 da 5.2; os nomes são de pessoas e não ajudam a explicar o lance |
| Telas da importação (5.3) | **Configurações:** bloco "Suas partidas no Lichess e no Chess.com" (`POST /api/config/importacao`; nome validado: letras, números, `_` e `-`, de 2 a 30). **Minhas partidas:** o bloco "Importar novas partidas" (contas, última importação, o progresso de cada site a cada 0,7 s, "Cancelar", o resumo "4 novas, 2 ficaram de fora (variante, não terminou)"), o filtro "Origem" e as colunas "Adversário" (nome e rating, "você: 1500") e "Onde" (Treino/Livre ou o site). API: `GET`/`POST /api/importacao`, `POST /api/importacao/cancelar`. **Revisão:** "Ver no Lichess/Chess.com" pede ao servidor (`POST /api/partidas/{id}/abrir-link`) que abra o link gravado no navegador do sistema (`webbrowser`; só `https://lichess.org/` e `https://www.chess.com/`). A tela de Partida manda uma importada para a revisão | A janela do pywebview não deve navegar para fora do app; o servidor só abre o link que ele mesmo gravou |
| Rating de partidas (5.4) | `rating_partidas.py`: Glicko-2 (`glicko2.py`, começa em 800 / 350 / 0,06, como os puzzles), cada partida um período de rating, contra o "Elo aprox." do nível (`adversario.NIVEIS`: 400, 700, 1000, 1200, 1400, 1600, 1900, 2300) com um desvio fixo de 150 (`RD_NIVEL`: o Elo dos níveis é uma estimativa). A incerteza cresce com os dias sem partidas. **Refeito a partir das partidas a cada pedido** (nada é gravado em `ratings`/`historico_ratings`): apagar uma partida ou recalibrar um nível muda o rating e o histórico na hora; medido: 300 partidas em poucos ms. Entram as do app, **Treino e Livre** (o mesmo adversário; as ajudas fazem parte do nível e somem nos níveis altos). **Ficam de fora:** as importadas, as que começaram **a partir de uma posição** (FEN inicial diferente nas quatro primeiras partes: "Jogar daqui" e "Jogar a partir daqui"; a posição pode já estar decidida) e as **muito curtas** (menos de 10 meios-lances, a não ser que tenham acabado em xeque-mate: desistir no 2º lance ou perder por tempo sem jogar é teste ou engano). O painel diz quantas ficaram de fora e por quê, e mostra os resultados contra cada nível (para recalibrar os níveis) | As partidas são a fonte da verdade; uma tabela a mais só teria de ser mantida em dia. Partidas curtas e de posição distorceriam o número que escolhe o nível do plano |
| Partidas importadas no rating (5.4) | **Não entram** no rating do app. O rating do Lichess (Glicko-2, começa em 1500) e o do Chess.com (Glicko) são de outras escalas, de outros grupos de jogadores e de ritmos diferentes (bullet, blitz…); converter seria um chute. O painel mostra, à parte, o último rating do jogador em cada site e ritmo ("Lichess blitz: 1520, 12 partidas"), o número do próprio site. Os erros e a precisão das importadas **entram** nos "erros mais comuns" e no gráfico de precisão (série separada) | O rating do app serve para escolher o nível do computador; os erros do jogador são dele em qualquer site |
| Precisão por semana (5.4) | Média simples da precisão do jogador nas partidas analisadas de cada semana (segunda a domingo, pela data de início, hora local), nas últimas 16 semanas, em duas séries: as do app (azul) e as importadas (laranja; paleta conferida para daltonismo com o validador da skill de gráficos). Partidas com **menos de 15 lances do jogador** (a soma das contagens da cor dele, o mesmo limite do aviso de "partida curta" da revisão) ficam fora da média, e o painel diz quantas. Semanas sem partida quebram a linha | A fórmula do Lichess é dura com poucos lances (seção 8); misturar as do app (contra níveis fracos) com as importadas esconderia as duas tendências |
| Erros mais comuns (5.4) | `progresso.agregar_erros`: os erros e capivaradas **do jogador** (o lado pela vez na `fen_antes`), nas partidas do app e nas importadas, com os motivos da 2.3 (os que faltam ou são de outra versão são refeitos uma vez pelo `analise.motivos_gravados`). Chave = lado + tipo ("jogado:pendurada" = "deixou peça pendurada"; "melhor:garfo" = "não viu um garfo"; o "pendurada" do melhor lance com `como` recaptura/recupera vira "esqueceu de recapturar"); cada lance conta uma vez por chave. Porcentagem sobre todos os erros e capivaradas (os sem motivo tático entram no total, e o painel diz quantos são). **Amostras pequenas:** com menos de 5 erros não há porcentagem nem frase ("Ainda há poucos erros…"); um tipo só é "comum" com 2 ou mais. A frase de destaque usa as capivaradas quando há 5 ou mais ("Em 40% das suas capivaradas você deixou peça pendurada."), senão todos os erros. Migração 9 acrescenta o índice `(classificacao, partida_id)` em `analises_lances` | O pedido da seção 5, sem tirar conclusão de dois ou três lances |
| "O que fazer hoje" (5.4) | `Progresso.plano`, sem IA: candidatas com prioridade e grupo (no máximo uma por grupo), as 2 primeiras e, **sempre por último, uma partida** contra o nível indicado (o mais perto do rating estimado; sem partidas, o nível 1) — `#/nova-partida?nivel=N` já vem com o nível marcado. Prioridades: ponto fraco 90 (o tipo de erro que mais aparece nas partidas, somando "permitiu" e "não viu", com 5+ erros e 2+ repetições; senão o tema de puzzle com 5+ puzzles e menos de 50% de acerto) → `#/puzzle?modo=tema&tema=…` (`temas.temas_do_motivo`) ou, **sem o puzzles.db**, a lição que ensina o tipo (`LICAO_DO_TIPO`, se já liberada); primeira lição 88 (nada concluído); revisão de puzzles 80 e de aberturas 75 (vencidas hoje); próxima lição 60; final em andamento 45 (o que tem mais sucessos seguidos); puzzles do nível 30; baixar os puzzles 28 (sem o banco); final novo 25 (só com as lições de pré-requisito concluídas); conhecer uma abertura 22 (nenhuma começada e a lição "Controle o centro" concluída). Usuário novo: primeira lição, puzzles (ou baixá-los) e nível 1. A frase de incentivo com a IA **não** foi feita (a IA é opcional e o plano já explica cada atividade) | Determinístico e testável; jogar é o objetivo ("é o guia para voltar a jogar"), por isso a partida nunca sai do plano |
| Dias de estudo (5.4) | **Migração 9**: tabela `dias_de_estudo (data, tipo, vezes)` para lições, aberturas e finais (as tabelas deles só guardam a última data: refazer uma lição apagaria o dia anterior), preenchida com as datas já gravadas e atualizada por `banco.marcar_dia` dentro das gravações de `progresso_licoes`, `progresso_aberturas` e `progresso_finais`. A sequência junta esses dias, os puzzles (`puzzles_tentativas.data`) e as partidas do app (`iniciada_em`); as importadas não contam (foram jogadas fora do app). Mesma regra da sequência dos puzzles (até hoje ou até ontem) | Uma sequência que "perde" dias de verdade desanima; as partidas e os puzzles já tinham o histórico inteiro |
| Painel de progresso (5.4) | Tela `#/progresso` (`telas/progresso.js`; cartão "Progresso" do menu ativo): o plano, 6 placares (rating em partidas e de puzzles, dias de estudo, lições, aberturas com ★★★, finais dominados), os gráficos em SVG próprio (`componentes/grafico-linhas.js`: linha de 2 px, marcadores, eixo Y com marcas redondas, linha-guia e caixinha ao passar o mouse ou com as setas do teclado; o rating começa no ponto "início" = 800), a tabela de cada nível, o rating nos sites, barras do acerto por tema (os de menos de 5 puzzles mais claros) e os erros mais comuns; cada gráfico tem "Ver os números" (tabela). A tela inicial mostra o "O que fazer hoje" (`componentes/plano-estudo.js`) acima dos cartões; se falhar, ficam só os cartões. API: `GET /api/progresso` (tudo) e `GET /api/progresso/plano` (o plano e os dias). Medido no banco de teste (143 partidas, 3.693 lances analisados): ~12 ms por pedido (~300 ms no primeiro, que carrega o conteúdo das lições, aberturas e finais) | Mesmo estilo dos outros gráficos (sem biblioteca); os textos do servidor vão para a tela como texto |
| Backups (6.1) | `backup.py`: um **.zip por backup** em `dados/backups/` com `xadrez.db` (copiado pela API de backup do SQLite, `sqlite3.Connection.backup`, para um arquivo temporário sem WAL — `journal_mode = DELETE` — e conferido com `PRAGMA integrity_check`), `config.json` (**com as chaves de IA**), `backup.json` (versão do app e do banco, data, tipo) e um `LEIA-ME.txt`. Ficam de fora o `puzzles.db` (refeito pelo download), os logs e as pastas do navegador (`webview`, `edge`). Nomes: `diario-AAAA-MM-DD.zip` (no máximo um por dia: `ServicoBackup`, numa thread aberta no ciclo de vida do servidor, faz o do dia ao abrir e confere de hora em hora se o dia mudou, sem atrasar a janela), `manual-AAAA-MM-DD-HHMMSS.zip` ("Fazer backup agora" em Configurações), `antes-de-restaurar-…` e `antes-de-atualizar-…` (feito antes de aplicar uma migração nova ao abrir). Ficam os **7 diários** mais recentes e os **7 outros** mais recentes (os três tipos juntos); arquivos com outro nome na pasta não são tocados. O zip é gravado num `.tmp` e trocado no fim | A API de backup lê uma fotografia consistente com o app aberto e o banco em WAL (copiar o arquivo perderia o que está no `-wal`; testado). Separar os diários dos manuais: vários cliques em "Fazer backup agora" não apagam a semana de diários. Um .zip por data é um arquivo só para copiar num pendrive |
| Restaurar (6.1) | **Sem botão no app**: `restaurar_backup.bat` (raiz) → `ferramentas/restaurar_backup.py` (`--arquivo`, `--dados`, `--sim`). Exige o app fechado (pega a trava `dados/app.lock`; com o app aberto, avisa e sai) e segura a trava até o fim; mostra a lista numerada, pede o número e a confirmação "S". `backup.restaurar` confere o zip inteiro antes de mexer em qualquer coisa (tem o `xadrez.db`, `integrity_check`, banco de versão igual ou mais velha que o app, `config.json` legível), guarda o estado atual em `antes-de-restaurar-…`, grava o banco **pela API de backup do SQLite sobre o arquivo atual** (respeita um `-wal` que estiver ao lado; trocar só o arquivo `.db` deixaria um WAL velho capaz de estragar o banco restaurado) e troca o `config.json` de forma atômica. Um backup de versão mais velha é migrado ao abrir o app | Restaurar com o servidor aberto exigiria fechar e reabrir todas as conexões e esvaziar as sessões em memória; com o app fechado não há nada aberto. Testado de verdade numa pasta separada (ver o Registro da 6.1) |
| Tamanho das letras (6.1) | `config.json` → `interface.fonte` = `pequena` (14 px) / `normal` (16) / `grande` (18) / `muito_grande` (20) (`config.TAMANHOS_FONTE`; valor desconhecido = normal). `GET`/`POST /api/config/interface` (e `interface` no `GET /api/config`). `app.js` pede a preferência **antes** de desenhar a primeira tela e põe o tamanho na fonte da raiz (`<html style="font-size">`, `data-fonte`); o CSS usa `rem` nos textos, então todas as telas acompanham. Configurações → "Tamanho das letras" aplica na hora e grava | Nada no navegador (regra 2 da seção 1); as medidas de caixas em px ficam iguais, só o texto cresce |
| Contraste (6.1) | Conferido com a fórmula do WCAG: textos com pelo menos 4,5:1 sobre o fundo. Mudaram o laranja dos erros (`#c9601a` → `#b04f12`, de 4,1 para 5,3:1), o âmbar das imprecisões (`#a26a10` → `#98630e`, 4,0 → 4,5:1 sobre o fundo bege) e o dourado das estrelas (`#d4a017` → `#b07d0a`, de 2,4 para 3,6:1; símbolo, mínimo 3:1). O ponto amarelo do gráfico de avaliação (só preenchimento) ficou | Era o que estava abaixo do recomendado; as outras cores (texto suave 5,3:1, destaque 5,2:1, verde 5,1:1, vermelho 5,0:1) já passavam |
| Desempenho (6.1) | **Nada foi mudado por desempenho e não houve migração 10**: nenhuma medida mostrou lentidão. Abertura (do processo criado até a página carregada, pelo log: `janela.registrar_tempo_de_abertura` com a hora de criação do processo pelo `GetProcessTimes`, nos eventos "Servidor pronto", "Janela visível" e "Janela pronta"): servidor pronto em ~1,3 s, janela visível em ~2,3–2,6 s, página carregada em **3,2–3,5 s** (3,9 s com a suíte de testes ocupando a CPU). Consultas no app real (143–145 partidas, 3.900 lances analisados): Minhas partidas 4–7 ms, Progresso 9–14 ms, "O que fazer hoje" 7–10 ms, a revisão de uma partida de 127 lances 11 ms (a partida) + 24 ms (a análise), Puzzles "Por tema" ~50 ms (o mais lento: conta os temas no puzzles.db a cada pedido). Com a análise de uma importada de 217 lances rodando, o nível 8 respondeu em 1,2–2,3 s (a pausa normal de "pensar" é 0,8–2,5 s) e as telas continuaram nos mesmos milissegundos; a análise levou ~68 s | "Só mude o que a medida mostrar que é lento"; a fila com prioridade da 2.1 continua dando conta das importadas |
| Mensagens de erro na tela (6.1) | `api.js`: sem a mensagem do servidor, "O app não conseguiu fazer isso agora. Tente de novo." (o código e o caminho vão para o console, não para a tela); sem conexão com o servidor, "Não foi possível falar com o app. Feche a janela e abra de novo pelo atalho." | Antes aparecia "Erro 404 ao acessar /api/…" |

### Estrutura de pastas planejada

```
xadrez/
├─ ROADMAP.md
├─ LEIA-ME.md              # guia de uso para o usuário (6.1)
├─ instalar.bat            # prepara tudo (venv, deps, Stockfish, atalho)
├─ restaurar_backup.bat    # restaura um backup de dados/backups, com o app fechado (6.1)
├─ iniciar.pyw             # abre o app sem terminal
├─ requirements.txt
├─ .gitignore
├─ app/
│  ├─ servidor/            # Python: main.py, rotas, banco.py, motor.py, adversario.py, analise.py…
│  ├─ web/                 # index.html, css/, js/, img/, vendor/
│  └─ conteudo/            # licoes/, aberturas/, finais/ (JSON escrito à mão)
├─ ferramentas/            # baixar_stockfish.py, atualizar_vendor.py, criar_atalho.ps1, importar_puzzles.py, medir_finais.py, restaurar_backup.py
├─ engines/stockfish/      # (fora do git)
├─ dados/                  # (fora do git) xadrez.db, puzzles.db, config.json, logs/, backups/, downloads/
└─ testes/
```

### Esquema inicial do banco (evolui com migrações)

- `partidas`: id, iniciada_em, terminada_em, modo (`treino` | `livre` | `importada` | `teste`), nivel, cor_jogador, tempo_base_s, incremento_s, resultado (`1-0` | `0-1` | `1/2-1/2` | `*`), motivo_fim, fen_inicial, pgn, relogios (JSON), origem (`app` | `lichess` | `chesscom`), id_externo, analisada.
- `analises_lances`: partida_id, ply, fen_antes, lance_uci, lance_san, aval_antes_cp/mate, aval_depois_cp/mate, melhor_uci, pv_san, perda_win_pct, classificacao, motivos (JSON), explicacao, explicacao_ia.
- `ratings`: tipo (`partidas` | `puzzles`), valor, rd, volatilidade, atualizado_em. Mais `historico_ratings`.
- `puzzles_progresso`: puzzle_id, tentativas, acertos, ultimo_em, proxima_revisao, intervalo_dias.
- `licoes_progresso`, `aberturas_progresso`, `finais_progresso`: id, status, estrelas, datas, contadores.

---

## 5. Fases e subfases detalhadas

### FASE 1 — Jogar

#### 1.1 Fundação
**Objetivo:** a janela abre pelo ícone da área de trabalho e mostra um tabuleiro funcional com as regras completas.

- Criar a estrutura de pastas, `.gitignore`, `requirements.txt` e `git init` local.
- `instalar.bat` e os scripts em `ferramentas/`:
  - Criar a `.venv` e instalar as dependências (`python-chess`, `fastapi`, `uvicorn`, `pywebview`, `httpx`, `zstandard`, `pytest`).
  - `baixar_stockfish.py`: buscar a release estável mais recente no GitHub oficial (`official-stockfish/Stockfish`), detectar se a CPU suporta AVX2 e escolher a build certa, extrair em `engines/stockfish/stockfish.exe` e verificar se responde ao comando `uci`.
  - `criar_atalho.ps1`: criar `Xadrez.lnk` na área de trabalho, apontando para `pythonw.exe iniciar.pyw`, com o ícone do app.
- Copiar `chessground` e `chess.js` (via `npm pack` ou download do pacote) para `app/web/vendor/`, junto com o CSS do tabuleiro e as peças.
- Servidor FastAPI:
  - Servir `app/web/`.
  - Rota `/api/saude`, que mostra a versão do app e se o Stockfish foi encontrado.
  - Criar o banco com a migração 1.
  - Gravar logs em arquivo.
- `iniciar.pyw`: subir o servidor numa porta livre, abrir a janela pywebview (título "Xadrez", tamanho confortável e lembrado em `config.json`), aplicar o plano B do Edge `--app` e a trava de instância única. Ao fechar a janela, encerrar o servidor e o Stockfish.
- Front-end:
  - **Tela inicial (menu)** com cartões: Jogar, Minhas partidas, Puzzles, Aprender, Progresso, Configurações. Os que ainda não existem aparecem como "em breve".
  - Tela de tabuleiro em modo de teste (os dois lados jogados à mão), com regras completas: roque, en passant, promoção com escolha de peça, xeque, mate, afogamento.
  - Lista de lances em **notação portuguesa**, botão de girar o tabuleiro e navegação ← → pelos lances.
- Módulo `notacao` (front-end e back-end) que converte SAN inglês em português, com testes.
- **Pronto quando:** o ícone na área de trabalho abre a janela sem terminal visível, uma partida inteira de teste pode ser jogada até o mate, os lances aparecem em português e o `pytest` passa.

#### 1.2 Adversário
**Objetivo:** jogar contra o computador em 8 níveis, com os níveis baixos parecendo um humano.

- `motor.py`: processo persistente do Stockfish (via `python-chess` UCI), com fila de pedidos, tempo limite, reinício automático se o processo cair e encerramento limpo.
- **Tela "Nova partida":** escolher nível, cor (brancas, pretas ou sorteio) e modo (Treino ou Livre). O relógio entra na 1.3, mas o campo já pode existir.
- `adversario.py`, com os níveis:

| Nível | Nome | Elo aprox. | Como joga |
|---|---|---|---|
| 1 | Iniciante | ~400 | MultiPV amplo e raso, escolha bem aleatória, erra muito e muitas vezes não vê capturas de peças soltas |
| 2 | Novato | ~700 | Ainda erra bastante, mas já captura peças soltas óbvias na maioria das vezes |
| 3 | Aprendiz | ~1000 | Erros médios frequentes, raramente entrega peça grande sem motivo |
| 4 | Casual | ~1200 | Joga com lógica, mas cai em táticas de 2 lances |
| 5 | Clube | ~1400 | Poucos erros grandes, ainda erra em táticas mais longas |
| 6 | Forte | ~1600 | Sólido, erra raramente |
| 7 | Expert | ~1900 | Stockfish com `UCI_LimitStrength` + `UCI_Elo` (**mudou na execução:** algoritmo humano forte; ver seção 4) |
| 8 | Mestre | ~2300+ | Stockfish com Elo alto ou sem limite e tempo moderado (feito: sem limite, 1 s por lance) |

- **Algoritmo do "erra como gente"** (níveis 1 a 6):
  - Pedir ao Stockfish os N melhores lances (MultiPV) com profundidade ou nós limitados pelo nível.
  - Converter cada lance em perda de chance de vitória (win%) em relação ao melhor.
  - Escolher por softmax com uma temperatura que depende do nível: quanto mais baixo o nível, maior a temperatura.
  - **Cegueira tática** nos níveis 1 a 3: com uma probabilidade P(nível), ignorar ameaças do adversário (não defender peça atacada) ou não enxergar uma captura vantajosa. Isso imita erros reais de iniciante, em vez de lances absurdos aleatórios.
  - Evitar o "comportamento robótico": numa posição totalmente ganha, o bot não entrega tudo sem motivo. Os lances de abertura dos níveis baixos saem de um pequeno livro de aberturas comuns.
  - Pequeno tempo de "pensamento" variável (0,5 a 2,5 s) para parecer natural.
  - Todos os parâmetros ficam numa tabela única e fácil de ajustar (`NIVEIS`).
- **Fim de jogo:** xeque-mate, afogamento, repetição tripla, regra dos 50 lances, material insuficiente, desistência e oferta de empate (o bot aceita se a avaliação estiver perto de 0 e já tiver passado do lance 20). Um modal mostra o resultado, com os botões "Nova partida", "Revanche" e "Revisar" (este último fica desabilitado até a fase 2).
- Testes: cada nível sempre devolve um lance legal; os níveis baixos erram mais que os altos numa amostra de posições (teste estatístico simples).
- **Pronto quando:** é possível jogar uma partida completa contra cada nível, com as duas cores, e o nível 1 se comporta claramente como um iniciante.

#### 1.3 Relógio, ajudas e salvamento
**Objetivo:** partidas com tempo, ajudas que mudam conforme o nível, e tudo salvo.

- **Relógio:**
  - Predefinições "Sem relógio", 30+0, 15+10, 10+5, 10+0, 5+3, 3+2 e 1+0.
  - O back-end é a fonte do tempo. O front-end só exibe, para não haver trapaça nem desvio quando a janela fica minimizada.
  - Derrota por tempo (ou empate, se o adversário não tiver material para dar mate).
  - Aviso visual quando restam menos de 10 s.
  - O bot também gasta tempo de forma proporcional.
- **Ajudas por nível** (modo Treino):

| Ajuda | Níveis 1–2 | Níveis 3–4 | Níveis 5–6 | Níveis 7–8 |
|---|---|---|---|---|
| Aviso "esse lance entrega peça", com opção de confirmar ou voltar | sempre | só para perdas grandes | — | — |
| Mostrar peças suas atacadas e sem defesa | sim | ao pedir | — | — |
| Mostrar a ameaça do último lance do adversário | sim | ao pedir | — | — |
| Dica (seta com um bom lance e uma frase curta) | ilimitada | 3 por partida | 1 por partida | — |
| Desfazer lance | ilimitado | 3 por partida | — | — |

  - Com relógio ativo, **desfazer fica desabilitado** em todos os níveis.
  - **Modo Livre:** nenhuma ajuda, em qualquer nível.
  - O jogador pode ajustar cada ajuda numa engrenagem da tela de partida, partindo do padrão do nível.
- **Salvamento automático:** cada lance é gravado em `partidas`, então fechar o app no meio não perde nada. Ao reabrir, o app oferece "Continuar partida em andamento?".
- **Minhas partidas:** lista com data, adversário (nível), cor, tempo, resultado e número de lances, com filtros simples. O botão "Revisar" leva à tela da fase 2 (que até lá é só um visualizador de lances).
- Registrar no PGN as informações da partida (evento, data, nível, controle de tempo) e as ajudas usadas.
- **Pronto quando:** uma partida 3+2 termina corretamente por tempo; as ajudas aparecem e somem conforme o nível e o modo; fechar o app no meio e reabrir permite continuar; a partida aparece em "Minhas partidas".

---

### FASE 2 — Revisão de partidas

#### 2.1 Motor de análise
- `analise.py`: analisar cada posição da partida com o Stockfish em profundidade fixa (configurável, padrão ~16) ou por tempo por lance. Roda em segundo plano, com o progresso visível na interface e possibilidade de cancelar.
- Para cada lance, salvar: a avaliação antes e depois, o melhor lance, a linha principal (PV) e a perda em win%. A fórmula de win% é a do Lichess: `win% = 50 + 50 * (2 / (1 + exp(-0.00368208 * cp)) - 1)`.
- **Classificação** pela perda de win%, com limites ajustáveis numa constante:
  - Melhor: é o lance do motor.
  - Bom: perda menor que 5.
  - Imprecisão (`?!`): de 5 a 10.
  - Erro (`?`): de 10 a 20.
  - Capivarada (`??`): 20 ou mais.
  - Também marcar mate perdido e mate permitido.
- **Precisão por jogador**, na fórmula do Lichess: `103.1668 * exp(-0.04354 * perda_media) - 3.1669`, com a média ponderada adequada.
- Analisar automaticamente ao fim de cada partida (configurável) ou sob demanda. As análises ficam em cache no banco.
- Testes com partidas conhecidas: uma capivarada óbvia tem de ser classificada como capivarada.

#### 2.2 Tela de revisão
- Tabuleiro com navegação (setas do teclado, clique na lista de lances, botões de início e fim).
- Lista de lances com os símbolos e cores das classificações, além do resumo por jogador (precisão e contagem de cada classificação).
- **Gráfico de avaliação** da partida inteira (SVG próprio, sem biblioteca pesada), clicável para pular para o lance.
- Barra de avaliação ao lado do tabuleiro.
- Setas: o lance jogado e o melhor lance (de cores diferentes), com a linha principal em texto.
- **Momentos decisivos:** botão "próximo erro meu", que pula entre os erros e capivaradas do jogador.
- **"Jogar daqui":** abre uma partida nova a partir da posição atual, contra o nível escolhido.
- **"Tentar de novo":** num erro, o jogador tenta achar o lance melhor antes de ver a resposta (mini-puzzle).

#### 2.3 Explicações automáticas (sem IA)
- `motivos.py`: detectores de padrões, aplicados ao lance jogado e ao melhor lance:
  - Peça que ficou sem defesa (pendurada).
  - Garfo, cravada, espeto, ataque descoberto e xeque descoberto.
  - Mate perdido e mate permitido.
  - Troca ruim (dar material maior por menor).
  - Peça presa.
  - Promoção perdida.
  - Rei exposto, no caso simples de não ter feito o roque e o centro estar aberto.
- Gerar uma **frase em português** a partir dos motivos. Ex.: "Você moveu o cavalo e deixou o bispo de e3 sem defesa. O adversário podia capturá-lo de graça com Dxe3." Ou: "Havia um garfo: Cc7+ atacava o rei e a torre ao mesmo tempo."
- Salvar os motivos (JSON) em `analises_lances`. Eles alimentam o painel de progresso (5.4) e servem de base para a IA (5.1).
- Testes para cada detector com posições construídas.

---

### FASE 3 — Puzzles

#### 3.1 Banco de puzzles
- `ferramentas/importar_puzzles.py`:
  - Baixar `lichess_db_puzzle.csv.zst` de `database.lichess.org` (licença CC0) e mostrar o progresso.
  - Ler o arquivo em streaming com `zstandard`, sem descompactar tudo em disco.
  - Selecionar cerca de **100 mil** puzzles com boa qualidade (popularidade e número de jogadas mínimos), estratificados por faixa de rating (400 a 2600) e por tema, garantindo bastante material nas faixas iniciantes e nos temas básicos (`mateIn1`, `mateIn2`, `hangingPiece`, `fork`, `pin`, `skewer`, `discoveredAttack`, `backRankMate`, `endgame`…).
  - Gravar em `dados/puzzles.db`, com índices por rating e por tema, e apagar o arquivo baixado.
- Tabela de **tradução dos temas** para português.
- Lembrete: no formato do Lichess, o primeiro lance da solução é do **adversário**. O puzzle começa depois dele.
- O app pode rodar a importação pelo menu, com progresso visível, além do script.

#### 3.2 Tela de puzzles
- Modos:
  - **Puzzles do meu nível:** escolhe pelo rating de puzzle do jogador.
  - **Por tema:** com uma lista de temas que mostra a taxa de acerto de cada um.
  - **Revisar erros:** os puzzles que o jogador errou voltam em intervalos crescentes (1, 3, 7, 14 dias).
- Fluxo:
  - Anima o lance do adversário e o jogador acha a sequência.
  - Um lance errado mostra "não é esse" e o puzzle conta como erro, mas o jogador pode continuar tentando.
  - Botão "Dica", que destaca a peça a mover (a dica também conta como erro).
  - Botão "Ver solução".
  - Ao terminar, mostra o tema traduzido e o link para analisar a posição.
  - Lances alternativos que dão mate também são aceitos (conferidos com o Stockfish).
- **Rating de puzzle** em Glicko-2 (implementação própria e simples, com testes), começando em 800 para um iniciante. Histórico salvo.
- Sequência do dia (streak) e contador de puzzles resolvidos hoje.

---

### FASE 4 — Trilha de aprendizado

#### 4.1 Motor de lições e módulos 1 e 2
- **Formato de lição em JSON** (`app/conteudo/licoes/*.json`), com tipos de passo:
  - `texto`: explicação curta, com o tabuleiro mostrando uma posição.
  - `demonstracao`: lances animados com setas e comentários.
  - `exercicio`: "encontre o lance". Aceita uma ou mais respostas e dá um retorno específico para respostas erradas comuns.
  - `jogar_ate`: jogar contra o Stockfish a partir de uma posição até cumprir um objetivo (dar mate, promover, não perder a peça).
  - `quiz`: múltipla escolha sobre a posição.
- **Trilha visual** com os módulos em sequência. A lição seguinte é liberada ao concluir a anterior, com até 3 estrelas (por erros e dicas usadas).
- **Módulo 1 — Fundamentos:** valor das peças, ataque e defesa, peça pendurada, trocas boas e ruins, xeque e as 3 formas de sair dele.
- **Módulo 2 — Xeque-mates essenciais:** mate do corredor, mate com dama e rei, mate com torre e rei, mate pastor (e como se defender), padrões simples de mate em 1 e em 2.

#### 4.2 Módulos 3 a 6
- **Módulo 3 — Táticas:** garfo, cravada (absoluta e relativa), espeto, ataque descoberto e xeque duplo, desvio e atração, remover o defensor.
- **Módulo 4 — Princípios de abertura:** controlar o centro, desenvolver as peças, fazer o roque cedo, não mover a mesma peça duas vezes sem motivo, não sair cedo com a dama, armadilhas comuns.
- **Módulo 5 — Finais básicos:** oposição, regra do quadrado, rei ativo no final, peão passado, torre atrás do peão passado.
- **Módulo 6 — Estratégia simples:** peças boas e ruins, colunas abertas, casas fracas, plano no meio-jogo, como converter vantagem material.
- Cada lição termina com exercícios. Alguns são puzzles do banco filtrados pelo tema, com rating baixo.

#### 4.3 Treino de aberturas
- **Repertório inicial**, em JSON (`app/conteudo/aberturas/`), com explicação da ideia de cada lance:
  - Brancas: **Italiana** (1.e4 e5 2.Cf3 Cc6 3.Bc4) e **Sistema Londres** (1.d4 + 2.Bf4).
  - Pretas: **1...e5** contra 1.e4 e **Gambito da Dama Recusado** contra 1.d4.
- Modos:
  - **Aprender:** o app mostra a linha com explicações.
  - **Praticar:** o jogador joga e o app responde com variações aleatórias da árvore. Se o jogador sair da linha, o app explica o que esperava e por quê.
  - **Repetição espaçada** por posição.
- Depois de praticar: "Jogar a partir daqui", contra o nível escolhido.

#### 4.4 Treino de finais
- Lista de finais com a posição inicial e o objetivo:
  - Rei e dama contra rei, rei e torre contra rei, duas torres (a "escada").
  - Rei e peão contra rei (vencer e empatar).
  - Oposição.
  - Lucena e Philidor (introdução, mais tarde).
- O Stockfish defende com força máxima. Há um limite de lances para cumprir o objetivo (ex.: dar mate antes da regra dos 50 lances), e uma dica explica a técnica ("empurre o rei para a borda").
- Progresso marcado: dominado depois de 3 sucessos seguidos.

---

### FASE 5 — IA, importação e progresso

#### 5.1 IA de explicações
- **Tela de Configurações**, com uma seção de IA:
  - Provedores **OpenRouter**, **NVIDIA** e **Groq**, cada um com chave, modelo (campo editável com uma sugestão gratuita) e um botão "Testar conexão".
  - Ordem de prioridade dos provedores.
  - Opção de ligar e desligar a IA.
- URLs base:
  - OpenRouter: `https://openrouter.ai/api/v1`
  - NVIDIA: `https://integrate.api.nvidia.com/v1`
  - Groq: `https://api.groq.com/openai/v1`
- **Fallback:** se um provedor der erro, limite de uso ou demorar mais que X segundos, o app tenta o próximo. Se todos falharem, usa a explicação automática da 2.3.
- **Regra de ouro:** a IA **não calcula xadrez**. O prompt recebe o FEN, o lance jogado, o melhor lance, a linha principal em SAN português, as avaliações e os motivos detectados. A IA só redige a explicação, de forma didática, em PT-BR e para iniciante, sem inventar lances. Lances citados na resposta que não estejam nos dados são descartados ou sinalizados.
- Explicações em cache no banco (`explicacao_ia`), para não gastar cota repetindo o mesmo pedido.
- Botões "Explicar com IA" na revisão (por lance) e "Resumo da partida" (os 3 principais aprendizados).

#### 5.2 Chat com o professor
- Painel de chat na revisão e nos treinos: perguntas sobre a posição atual ("por que não posso capturar o peão?").
- A cada pergunta, o back-end envia ao modelo o contexto calculado pelo Stockfish para a posição: os melhores lances, a avaliação e as respostas a lances que o usuário mencionar. Se a pergunta citar um lance, o app analisa esse lance antes de enviar.
- O histórico do chat fica salvo junto com a partida.

#### 5.3 Importar partidas online
- **Lichess:** `GET https://lichess.org/api/games/user/{usuario}` (PGN ou NDJSON, com filtros de quantidade e data).
- **Chess.com:** `GET https://api.chess.com/pub/player/{usuario}/games/archives`, depois cada arquivo mensal. Enviar um `User-Agent` identificando o app.
- O usuário salva o nome de usuário de cada site nas Configurações. Botão "Importar novas partidas", que não duplica partidas já importadas (usa o `id_externo`).
- As partidas importadas aparecem em "Minhas partidas" (filtro por origem) e podem ser analisadas e revisadas como as locais.

#### 5.4 Painel de progresso e plano de estudo
- **Rating estimado em partidas:** Elo/Glicko atualizado pelos resultados contra os níveis do bot (usando o Elo aproximado de cada nível) e, opcionalmente, pelas partidas importadas.
- Gráficos com a evolução do rating de partidas e de puzzles, a precisão média por semana e a taxa de acerto por tema de puzzle.
- **Erros mais comuns:** agregação dos motivos (2.3) dos erros do jogador. Ex.: "Em 40% das suas capivaradas você deixou peça pendurada."
- Lições concluídas, aberturas e finais dominados, e sequência de dias.
- **Plano de estudo ("O que fazer hoje")**, na tela inicial: recomenda de 2 a 3 atividades com base nos pontos fracos. Ex.: "Você tem errado garfos: faça 10 puzzles de garfo", "Próxima lição: Cravada", "Jogue uma partida contra o nível 3". É o "guia" para voltar a jogar.

---

### FASE 6 — Polimento

#### 6.1 Acabamento geral
- **Backup automático** de `dados/` em `dados/backups/` (diário, mantendo os últimos 7) e botão "Fazer backup agora".
- Revisão de desempenho: tempo de abertura do app, análise rodando sem travar a interface, consultas rápidas com índices.
- Revisão de textos e de acessibilidade básica: contraste, tamanho de fonte ajustável, atalhos de teclado.
- `LEIA-ME.md` para o usuário: como abrir, como reinstalar (`instalar.bat`), onde ficam os dados e como configurar a IA.
- Lista final de bugs conhecidos e uma última rodada de testes de ponta a ponta.

---

### FASE 7 — Distribuir para os amigos

> Ordem: corrigir antes de empacotar (7.1), empacotar (7.2) e só então cuidar da primeira abertura e das versões novas (7.3), que precisam do pacote para serem testadas. A fase 8 vem depois: os amigos casuais já podem usar o app, e os recursos de professor chegam a eles pela atualização da 7.3.

#### 7.1 Antes de distribuir
**Objetivo:** o que outras pessoas vão encontrar primeiro está corrigido e conferido, e um amigo consegue mandar um relatório quando algo der errado.

- **Sessões dos treinos no banco** (migração 10, só acrescenta): o passo atual da lição (e os erros e dicas até ali), a tentativa do final e a linha do Praticar das aberturas. Fechar o app no meio continua de onde parou. É o problema conhecido que mais vai aparecer para quem não sabe que ele existe.
- **Conferências à mão que nunca foram feitas** (Registro da 6.1): promoção com escolha da peça contra o computador, num puzzle, numa lição e no "Tentar de novo"; empate aceito pelo computador; afogamento, repetição tripla e regra dos 50 lances pela interface. Corrigir o que aparecer.
- **Pequenos bugs de aparência** da seção 8: a contagem "Lance N de M" do "jogar até" depois de uma falha; o tabuleiro do passo de puzzle sem o banco.
- **"Gerar relatório de problema"** (Configurações): um .zip na área de trabalho com os logs, a versão do app e do banco, o Windows, a tela e se o Stockfish e o WebView2 respondem — **sem o `config.json`, sem as chaves, sem o banco** (conferido por teste). O LEIA-ME explica como mandar.
- **"Sobre"** (Configurações): versão, créditos e licenças: Stockfish (GPL-3), chessground (GPL-3), python-chess (GPL-3), chess.js (BSD-2), puzzles do Lichess (CC0), pywebview, FastAPI. Como o app junta código GPL-3, ele mesmo deve ser distribuído como **GPL-3** com o código-fonte junto (o pacote já leva os fontes Python e JS); **confirmar com o usuário** e criar o `LICENSE`.
- **IA com uma chave de verdade:** o usuário cola uma chave pela tela (nunca no chat); conferir explicação, resumo e chat com cada modelo sugerido e ajustar o conferidor ou o prompt (pendência "IA (primeiro uso de verdade)").
- **Pronto quando:** fechar no meio de uma lição/final/linha e reabrir continua do mesmo ponto; as conferências à mão estão feitas e registradas; o relatório é gerado sem nada pessoal; a tela "Sobre" existe; o `pytest` passa.

#### 7.2 Pacote para distribuir
**Objetivo:** um amigo baixa um .zip, extrai, dá dois cliques e joga — sem instalar Python e sem saber o que é terminal.

- **Python embutido** dentro da pasta (`python/`, a distribuição *embeddable* oficial do python.org, 3.13 x64), com as dependências instaladas nele; o `.venv` deixa de ser necessário para o usuário final (continua para o desenvolvimento). Conferir que o pywebview/pythonnet carrega no Python embutido; se não carregar, decidir entre corrigir, PyInstaller "uma pasta" (mais alarmes de antivírus) ou exigir o Python, e registrar na seção 4.
- **`ferramentas/gerar_pacote.py`**: monta `dist/Xadrez-<versão>.zip` a partir do `git archive` (só o que está no git: nada de `dados/`, `.git`, `.claude`, `.venv`, chaves) + o Python embutido com as dependências + o Stockfish (com o `Copying.txt` e o link do código) + **o `puzzles.db` já pronto** (49 MB, CC0: o amigo não precisa do download de 300 MB, que já levou 22 min). Um teste confere que o pacote não tem `config.json`, `xadrez.db`, nome de usuário, e-mail nem nada parecido com chave.
- **`instalar.bat` para o amigo**: sem internet e sem Python; confere o WebView2 (e explica o que fazer se faltar), testa o Stockfish e cria o atalho. O app continua sem precisar de administrador.
- **Onde extrair:** recomendar `Documentos\Xadrez` (em `Arquivos de Programas` o app não consegue gravar `dados/`); o instalar.bat avisa se a pasta não for gravável.
- **SmartScreen e antivírus:** o .bat e o Python não são assinados; o guia mostra o "Mais informações → Executar assim mesmo" e o que fazer se o antivírus prender o `stockfish.exe`.
- **Teste num Windows limpo:** Windows Sandbox (o Windows 10 Pro tem; ativar exige o usuário) ou outra conta de usuário; caminho com espaço e acento (`C:\Users\João Silva\Documents\Xadrez`), área de trabalho no OneDrive, tela 1366×768, escala 125%/150%, sem internet.
- **Pronto quando:** o .zip gerado, extraído num Windows sem Python, abre o app pelo atalho com os puzzles prontos, e nada pessoal está dentro dele.

#### 7.3 Primeiro uso e atualizações
**Objetivo:** o amigo entende o app na primeira abertura e recebe as versões novas sem perder nada.

- **Boas-vindas** na primeira abertura (sem partidas e sem progresso): 2 ou 3 perguntas simples (sabe as regras? já jogou em clube/online?) que escolhem o ponto de partida (trilha do começo, puzzles ou uma partida no nível indicado), o tamanho das letras e um aviso de que a IA e a importação são opcionais. Tudo gravado no `config.json`; dá para pular e para rever em Configurações.
- **Versão nova sem perder os dados:** o pacote nunca leva `dados/`. `atualizar.bat` (ou "extraia o .zip novo por cima"): backup antes, troca os arquivos do app, mantém `dados/`, recria o atalho; o banco migra sozinho ao abrir (o backup `antes-de-atualizar` já existe). Na primeira abertura depois de atualizar, uma janela "Novidades da versão X" (de um `NOVIDADES.md`).
- **Guia para os amigos:** um "Guia rápido" de uma página (instalar, primeiros passos, versão nova, mandar um relatório) além do LEIA-ME completo; o LEIA-ME separa o que é do jogador do que é do professor.
- **Pronto quando:** num Windows limpo, instalar a versão N, jogar, instalar a N+1 por cima e conferir que partidas, progresso e configurações continuaram, com as Novidades na tela.

---

### FASE 8 — Para professores

#### 8.1 Tabuleiro de análise e de aula
**Objetivo:** o professor monta, mostra e discute posições na aula (no projetor ou na tela do aluno).

- O "Tabuleiro livre (teste)" vira o **Tabuleiro de análise** (cartão próprio no menu): **montar posição** (paleta de peças, vez, roque, colar/copiar FEN, posição inicial, limpar), **abrir ou colar PGN** (linha principal; as variantes podem ficar para depois), andar pelos lances, **desenhar setas e círculos** com o botão direito (o chessground já tem), **avaliação e melhor lance do computador só quando pedir** (escondidos por padrão, para não entregar a resposta na aula) e o chat do professor (IA) sobre a posição.
- **Modo apresentação:** tela cheia, tabuleiro o maior possível, painel recolhível, letras grandes, sem distrações (para o projetor).
- **Minhas posições:** salvar a posição com título e anotação, em pastas/temas simples (migração), para reabrir na aula; abrir no Tabuleiro de análise ou "Jogar daqui".
- **PGN:** exportar qualquer partida (copiar ou salvar arquivo, pelo servidor) e importar um arquivo PGN para Minhas partidas (origem nova `pgn`), com análise e revisão como as outras. A seção 1 dizia "exportação de PGN não é destaque": para professores passa a ser útil.
- **Pronto quando:** dá para montar uma posição do zero, desenhar setas, mostrar em tela cheia, salvar, reabrir, importar e exportar um PGN.

#### 8.2 Fichas de exercícios para imprimir
**Objetivo:** o professor leva exercícios em papel (ou PDF) para a aula.

- Escolher a origem (puzzles do banco por tema, faixa de rating e quantidade; ou "Minhas posições"), quem joga e o título → uma página A4 com 6 a 12 diagramas numerados (SVG próprio, coordenadas, "Brancas jogam"), espaço para a resposta e o **gabarito** em página separada (lances em português).
- Imprimir ou salvar em PDF (conferir se o WebView2 imprime pela janela; senão, abrir a página no navegador do sistema). Cada ficha tem um código: gerar de novo dá a mesma ficha.
- **Pronto quando:** uma ficha de 8 garfos de rating 600–900 sai impressa (ou em PDF) com o gabarito certo, conferido com o banco.

#### 8.3 Perfis (opcional — confirmar com o usuário)
**Objetivo:** vários jogadores na mesma instalação (a família, ou o computador da sala), cada um com o próprio progresso.

- **Muda uma decisão da seção 1** ("usuário único: sem tela de perfis"): só fazer se o usuário confirmar no início da subfase.
- Cada perfil numa pasta (`dados/perfis/<id>/` com o seu `xadrez.db` e as suas preferências); o `puzzles.db`, a janela e as chaves de IA ficam compartilhados (decidir com o usuário). O servidor já recebe a pasta de dados como parâmetro (`criar_app(dados=...)`), o que deixa a mudança contida. Escolher o perfil ao abrir (lembrando o último) e trocar pelo menu; o backup leva todos os perfis; migração do usuário atual para o primeiro perfil sem perder nada.

#### 8.4 Lições e listas do professor (opcional)
**Objetivo:** o professor cria o próprio material e passa para os alunos.

- Um editor simples: a partir de "Minhas posições", montar uma lista de exercícios (posição, resposta(s), texto, dica, retorno de erro comum) e salvar como arquivo (`.json` validado pelo mesmo `licoes.py`). O aluno importa o arquivo e faz como uma lição da trilha (estrelas, dicas), numa seção "Lições dos professores". Cada resposta é conferida com o Stockfish ao salvar (o mesmo critério do `test_licoes_conteudo.py`), para não ir lance errado para os alunos.

---

## 6. Prompt da próxima subfase

> As fases 1 a 6 terminaram (o app completo para um usuário). Em 22/11/2026 o usuário decidiu distribuí-lo para amigos (jogadores casuais e professores): vieram as fases 7 e 8 (seção 5). Copie o texto abaixo e cole num chat novo, aberto na pasta `C:\Users\User\Desktop\xadrez`.

```
Estamos construindo um app de xadrez local para Windows nesta pasta. Leia o arquivo ROADMAP.md inteiro antes de qualquer coisa: ele tem o protocolo de trabalho (seção 0), o perfil do usuário (seção 1, que agora inclui o público novo: amigos que jogam casualmente e professores de xadrez), as regras do projeto, as decisões técnicas (seção 4, até a 6.1), o detalhamento de todas as fases (seção 5, com as fases novas 7 e 8) e o Registro de execução das subfases 1.1 a 6.1 (seção 7), que explica o que já existe — inclusive a "Lista final de bugs e limitações conhecidas" no Registro da 6.1.

Sua tarefa neste chat é executar SOMENTE a subfase 7.1 (Antes de distribuir: correções, conferências à mão, relatório de problema, "Sobre" e licenças), seguindo o que está descrito no ROADMAP.md.

Lembretes importantes:
- Confira que a 1.1 a 6.1 estão ✅. Marque a 7.1 como 🔄 na tabela de status ao começar e como ✅ ao terminar.
- Tudo dentro desta pasta: .venv local, Stockfish em engines/, dados em dados/. Nada instalado globalmente e nada salvo no navegador (nem localStorage). Front-end em JS puro com módulos ES, sem build e sem CDN.
- O dados/xadrez.db foi zerado na 6.1 (o usuário começou do zero; o backup com os dados de teste é dados/backups/manual-2026-11-22-115113.zip). Agora ele tem os dados do próprio usuário: não apague nada. Para testes que geram dados, use uma pasta de dados separada (criar_app(dados=...) ou um servidor de ensaio) sempre que possível; se precisar testar pelo app aberto pelo atalho, diga ao usuário o que vai ficar gravado e apague só o que você criou (com backup antes).
- Sessões dos treinos no banco: migração 10, só acrescenta (nunca apaga dados). Lição: o passo atual, os erros e as dicas até ali (e os puzzles sorteados no passo, se houver); final: a posição, os lances e o estado da dica; abertura (Praticar e Revisão): a linha e as posições já respondidas. Fechar o app no meio e reabrir continua do mesmo ponto; "Recomeçar" continua descartando. Decida o que fazer com uma sessão salva cujo conteúdo mudou numa versão nova (lição/final/linha alterada ou removida) e registre na seção 4. Testes com a data e o processo "reiniciados" (um app novo sobre a mesma pasta de dados).
- Conferências à mão pela interface (o app aberto pelo atalho ou um servidor de ensaio no painel do navegador interno): promoção com escolha da peça contra o computador, num puzzle, numa lição e no "Tentar de novo"; empate aceito pelo computador (depois do lance 20, posição equilibrada); afogamento, repetição tripla e regra dos 50 lances. Para chegar a essas posições sem jogar uma partida inteira, use o "Jogar daqui" / POST /api/partidas com fen numa pasta de dados de ensaio. Registre cada conferência e corrija o que aparecer. Também os bugs de aparência da seção 8 ("Lance N de M" depois de uma falha; tabuleiro do passo de puzzle sem o banco).
- "Gerar relatório de problema" em Configurações: um .zip na área de trabalho (GetFolderPath, que respeita o OneDrive) com os logs, a versão do app e do banco, a versão do Windows, a tela/escala, se o Stockfish e o WebView2 respondem e as contagens das tabelas — SEM o config.json, SEM as chaves, SEM o banco e SEM os nomes de usuário do Lichess/Chess.com (um teste confere procurando as chaves e os nomes num config falso). O LEIA-ME explica como gerar e mandar.
- "Sobre" em Configurações: versão, créditos e licenças (Stockfish GPL-3, chessground GPL-3, python-chess GPL-3, chess.js BSD-2, puzzles do Lichess CC0, pywebview, FastAPI/uvicorn, httpx, zstandard), com os textos das licenças acessíveis (os arquivos já estão em app/web/vendor e engines/stockfish). Como o app junta código GPL-3, PERGUNTE ao usuário antes de criar o LICENSE do app (o natural é GPL-3, com o código-fonte junto no pacote) e registre a decisão na seção 4.
- IA com uma chave de verdade: peça ao usuário que cole uma chave pela tela de Configurações (nunca no chat) e confira as explicações, o resumo e o chat com cada modelo sugerido (perguntas com e sem lance citado, e uma pedindo a resposta no "Tentar de novo"). Se ele preferir não colar agora, deixe registrado na seção 8 e siga. Nunca grave a chave em código, log, teste ou commit.
- Testes (pytest, sem internet): as sessões salvas e retomadas (lição, final, abertura), a migração 10 em test_banco.py, o relatório sem nada pessoal, a tela "Sobre" e o que mais mudar. A suíte leva ~6 min; `pytest -m "not lento"` pula os testes de conteúdo com o Stockfish no dia a dia, mas rode a suíte inteira no fim.
- Ao terminar: preencha o Registro de execução (seção 7), atualize a lista de bugs conhecidos e as Pendências (seção 8), faça o commit local e escreva na seção 6 o prompt da próxima subfase (7.2), entregando esse mesmo prompt aqui no chat.
```

---

## 7. Registro de execução

> Uma entrada por subfase concluída, da mais antiga para a mais nova.

### 2026-11-07 — Planejamento
- Requisitos levantados com o usuário (seção 1).
- Ambiente encontrado: Windows 10 Pro (19043), Python 3.13.3, Node 24.18, npm 11.16, Git 2.45. Stockfish ainda não instalado. A pasta do projeto estava vazia.
- Roadmap criado. A próxima é a subfase 1.1.

### 2026-11-07 — Subfase 1.1: Fundação
**Feito:**
- Estrutura de pastas, `.gitignore`, `.gitattributes` (`.bat`/`.ps1` com CRLF), `requirements.txt` e `git init` local (branch `main`).
- `instalar.bat`: cria a `.venv` (usa `py -3.13` ou `python`), instala as dependências, roda `ferramentas/baixar_stockfish.py` e `ferramentas/criar_atalho.ps1`. Aceita `/silencioso` (sem `pause`). Testado do zero (sem `.venv`, `engines/` e `dados/`).
- `baixar_stockfish.py`: consulta a última release no GitHub, detecta AVX2 (`IsProcessorFeaturePresent`), prefere a build universal, extrai `engines/stockfish/stockfish.exe` e confere o `uci`. Se a build não rodar, tenta uma mais compatível. Instalado: **Stockfish 19**.
- `atualizar_vendor.py`: baixa os pacotes do registro do npm e copia `chessground` 10.5.0 (JS + 3 CSS) e `chess.js` 1.4.0 para `app/web/vendor/` (com licença e `VERSAO.txt`). Os arquivos ficam no git.
- `criar_atalho.ps1`: `Xadrez.lnk` na área de trabalho → `.venv\Scripts\pythonw.exe iniciar.pyw`, com o ícone `app/web/img/icone.ico` (cavalo sobre casas do tabuleiro, gerado uma vez com Pillow fora do projeto).
- Servidor (`app/servidor/`): `main.py` (FastAPI, serve `app/web/`, `/api/saude` com versão, esquema do banco e Stockfish, erro 500 amigável), `banco.py` (migração 1 com todas as tabelas do esquema inicial, `PRAGMA user_version`, WAL, cada migração numa transação), `config.py` (`config.json` com padrão mesclado e gravação atômica), `logs.py` (`dados/logs/app.log`, 1 MB × 5), `stockfish.py` (localiza e testa o `uci`), `notacao.py`, `instancia.py` (trava `dados/app.lock` com `msvcrt.locking` + `dados/app.pid`), `janela.py` (pywebview, plano B do Edge, tamanho/posição lembrados, ícone da janela).
- `iniciar.pyw`: porta livre em 127.0.0.1, uvicorn numa thread, abre a janela, e ao fechar encerra o servidor (e os ganchos `app.state.ao_encerrar`). Uma segunda abertura traz a janela existente para a frente. Erros vão para o log e para uma caixa de mensagem.
- Front-end (JS puro, módulos ES): roteador por hash (`js/app.js`), menu com 6 cartões "em breve" + botão "Tabuleiro livre (teste)" + status do Stockfish, tela de tabuleiro de teste (regras completas via chess.js; promoção com escolha de peça; xeque, mate, afogamento, repetição, 50 lances, material insuficiente; lista de lances em português clicável; ← → Home End; girar; recomeçar), `js/notacao.js`.
- Testes: 46 testes em `testes/` (notação em Python e em JS via Node, banco/migrações, config, servidor, Stockfish, trava, geometria da janela).

**Decisões:** registradas na seção 4 (build universal do Stockfish, pasta do WebView2 em `dados/webview`, perfil do Edge em `dados/edge`, `CREATE_NO_WINDOW`, tamanho da janela pela área útil, `no-cache` e tipo `.js`). O cartão "Jogar" fica "em breve" até a 1.2; o tabuleiro de dois jogadores é acessado pelo botão "Tabuleiro livre (teste)", por ser só ferramenta interna. A migração 1 já cria todas as tabelas do esquema inicial da seção 4.

**Problemas conhecidos:**
- O painel do navegador interno do Claude, quando oculto, pausa o `requestAnimationFrame` e os cliques no chessground ficam instáveis. Na janela real (e no painel visível) funciona normalmente.
- Afogamento, repetição tripla, 50 lances e material insuficiente foram conferidos só pela lógica do chess.js, não jogados à mão na interface.
- O `starlette` avisa que usar `httpx` no `TestClient` está obsoleto (só nos testes; não afeta o app).

**Como testar:**
1. Rodar `instalar.bat` (ou `instalar.bat /silencioso`).
2. Abrir pelo ícone "Xadrez" na área de trabalho → menu → "Tabuleiro livre (teste)".
3. Partida usada no teste (roque, en passant, promoção e mate): `1.e4 h6 2.e5 d5 3.exd6 h5 4.dxc7 h4 5.cxb8=D Th6 6.Dxa8 Tg6 7.Cf3 Tg4 8.Bb5+ Dd7 9.O-O Tg6 10.Dxc8#`.
4. `.venv\Scripts\python.exe -m pytest` → 46 passam.
5. Plano B: `set XADREZ_JANELA=edge` e rodar `.venv\Scripts\pythonw.exe iniciar.pyw`. Logs em `dados\logs\app.log`; `XADREZ_DEBUG=1` abre as ferramentas de desenvolvedor do WebView2.
6. Desenvolvimento no navegador: `.venv\Scripts\python.exe -m uvicorn --factory app.servidor.main:criar_app --port 8765`.

### 2026-11-07 — Subfase 1.2: Adversário
**Feito:**
- `motor.py`: Stockfish persistente via python-chess, aberto com `CREATE_NO_WINDOW` só quando for preciso. Fila de pedidos numa thread própria, teto de tempo em toda busca, reabertura automática se o processo cair (testado matando o processo) e `encerrar()` registrado em `app.state.ao_encerrar` (fecha junto com a janela).
- `adversario.py`: tabela única `NIVEIS` (nome, Elo aproximado, descrição e parâmetros). Níveis 1–7: livro de aberturas (`livro.py`, 33 linhas comuns), MultiPV com profundidade limitada, perda em win% (fórmula do Lichess), softmax por faixas, cegueira tática nos níveis 1–3 (não ver a peça atacada / não ver a captura que ganha material, com a maior peça alcançada por nível), proteção de posição ganha (não cai abaixo de 65% de chance num lance só) e tempo de "pensamento" de 0,5 a 2,5 s. Nível 8: Stockfish com força total, 1 s por lance. Oferta de empate (`responder_empate`).
- `partidas.py` + `rotas_partidas.py`: o servidor confere cada lance (python-chess) e detecta o fim (mate, afogamento, material insuficiente, repetição tripla, 50 lances, desistência, empate combinado), com título e texto em português. API: `GET /api/niveis`, `POST /api/partidas`, `GET /api/partidas/{id}`, `POST …/lance`, `…/computador`, `…/desistir`, `…/empate`. Erros viram `{"erro": "mensagem amigável"}` (400/404/409/422; 503 se o Stockfish faltar).
- Front-end: cartão "Jogar" ativo → tela **Nova partida** (8 níveis com descrição, cor brancas/pretas/sorteio, modo Treino/Livre, campo de relógio com as opções da 1.3 desabilitadas, última escolha lembrada). Tela **Partida**: tabuleiro na cor do jogador, "O computador está pensando…", "O computador jogou Cf6. Sua vez.", xeque destacado, lista de lances em português, navegação ← → Home End, girar, oferecer empate, desistir (com confirmação) e **modal de fim** (Nova partida, Revanche com cores trocadas, Revisar desabilitado com explicação, Ver o tabuleiro). Componentes novos: `componentes/modal.js` e `tabuleiro-comum.js` (também usado pelo tabuleiro de teste). O roteador aceita parâmetros (`#/partida?id=3`).
- Testes: 91 no total (45 novos): motor (fila simultânea, reabertura, encerramento), livro, adversário (lance legal em todos os níveis e cores, livro, posição ganha, **testes estatísticos**), regras de fim, partidas e API (partidas completas até o fim nos níveis 1, 4 e 8 com as duas cores, desistência, empate, erros, sem Stockfish).

**Calibração (medida):**
- Perda média de win% por lance em 10 posições de meio-jogo (referência: profundidade 10): nível 1 ≈ 11,5 (14,7% de capivaradas), 2 ≈ 7,4, 3 ≈ 4,2, 4 ≈ 3,6, 5 ≈ 3,3, 6 ≈ 2,2.
- Peça solta de graça (cavalo em g4): o nível 1 captura ~32% das vezes, o 2 ~86%, o 3 ~87% e do 4 em diante 100%. Peça atacada por peão: o nível 1 a deixa lá ~60% das vezes, o 2 ~31%, o 3 ~12%, do 4 em diante ~0%.
- Duelos diretos (6 partidas, cores alternadas): 2×1 = 4–2, 3×2 = 5,5–0,5, 4×3 = 6–0, 5×4 = 6–0, 6×5 = 5–1, 7×6 = 6–0, 8×7 = 6–0.
- Na interface, o nível 1 ignorou uma ameaça de mate em f7, não capturou um cavalo deixado de graça e jogou lances sem plano (h4, f4, Tb1): típico de iniciante.

**Decisões:** registradas na seção 4 (processo do motor, softmax por faixas, níveis 7 e 8, partidas em memória, regras de fim e de empate, última escolha em `config.json`). Também: regra CSS `[hidden] { display: none !important; }`, porque `.botao`/`.acoes` venciam o atributo `hidden`.

**Problemas conhecidos:**
- Os "Elo aproximados" dos níveis são estimativas: a ordem entre os níveis foi medida, mas a força absoluta contra pessoas não. Dá para recalibrar quando houver rating de partidas (5.4).
- O teste estatístico mede a perda em posições "calmas"; nelas os níveis 3 a 6 ficam próximos (a diferença aparece nos duelos e nas posições táticas).
- Na interface foram testados: lance, resposta, roque, xeque, histórico, oferta de empate recusada, desistência, revanche, mate do computador e os modais. Pela API (e não à mão) foram testados: empate aceito, promoção contra o computador e partidas até afogamento/repetição/50 lances.
- O teste com o painel do navegador interno usa a porta do app aberto pelo atalho (`dados/app.pid`). Quando a janela do Claude fica atrás da janela do app, o painel para de desenhar (cliques e capturas falham); `get_page_text` e `javascript_tool` continuam funcionando.
- A suíte completa leva cerca de 1,5 min (testes estatísticos e partidas inteiras com o Stockfish).

**Como testar:**
1. Abrir pelo ícone "Xadrez" → **Jogar** → escolher nível, cor e modo → **Começar partida**.
2. Nível 1: deixar uma peça de graça e ver que ele muitas vezes não captura; atacar uma peça dele e ver que ele frequentemente não a salva.
3. **Oferecer empate** antes do lance 20 → recusa com explicação. **Desistir** → confirmação → modal "O computador venceu" → **Revanche** (cores trocadas).
4. `.venv\Scripts\python.exe -m pytest` → 91 passam (os estatísticos mostram os números com `-s -k estatistico`).

### 2026-11-08 — Subfase 1.3: Relógio, ajudas e salvamento
**Feito:**
- `relogio.py`: predefinições 30+0, 15+10, 10+5, 10+0, 5+3, 3+2 e 1+0. O servidor conta o tempo, aperta o relógio a cada lance (com incremento), detecta o fim do tempo (derrota, ou empate se o outro lado não tiver material para dar mate) e grava/retoma o tempo restante. O computador gasta tempo proporcional (`tempo_do_computador`); o nível 8 limita a busca a esse tempo.
- `ajudas.py`: tabela `AJUDAS_PADRAO` (níveis 1–2, 3–4, 5–6 e 7–8, como na seção 5), validação dos ajustes, aviso "esse lance entrega peça" (por material na linha do Stockfish), peças em perigo, ameaça do adversário (lance nulo) e dica com frase curta. Desfazer volta o lance do jogador e a resposta, no servidor.
- `partidas.py` reescrito: cada lance é gravado no banco (migração 2: colunas `ajudas`, `lances`, `atualizada_em` e índice por resultado; `banco.conectar` aceita conexão compartilhada e `:memory:`). PGN com Event, Date, White/Black, Result, TimeControl, Termination (`time forfeit`), Nivel, Modo, Ajudas (as usadas), MotivoFim e `[%clk]` em cada lance. Ao fechar a janela, `salvar_abertas` grava o tempo das partidas em andamento.
- API nova: `GET /api/partidas` (filtros `resultado`, `nivel`, `modo`), `GET /api/partidas/em-andamento`, `GET …/{id}/pgn`, `POST …/conferir-lance`, `POST …/ajuda/{dica|penduradas|ameaca}`, `POST …/desfazer` e `POST …/ajudas` (engrenagem). `POST /api/partidas` aceita `relogio`. O estado traz `relogio` e `ajudas` (config, padrão, usadas, restantes e automáticas).
- Front-end: Nova partida com o relógio ativo e um resumo das ajudas do nível escolhido. Tela de Partida com dois relógios (vermelho piscando abaixo de 10 s, com décimos), painel de Ajudas (botões conforme o nível, setas e círculos no tabuleiro, textos curtos), modal "Tem certeza desse lance?" (Voltar e pensar de novo / Jogar mesmo assim), engrenagem ⚙, Revisar e Revanche (mantém o relógio). Telas novas: **Minhas partidas** (`#/partidas`, filtros por resultado, nível e modo; Continuar ou Revisar) e **Revisar** (`#/revisar?id=`, só o visualizador de lances até a fase 2). Menu: cartão "Minhas partidas" ativo e "Continuar partida em andamento?" ao abrir o app. `abrirModal` aceita `conteudo` (um formulário, por exemplo). Versão 0.3.0.
- Testes: 130 no total (39 novos): 4 arquivos novos (`test_relogio`, `test_ajudas`, `test_salvamento`, `test_api_partidas_salvas`) e atualizações nos de banco, servidor e partidas. Um "tempo falso" (`agora`) testa o relógio sem esperar. O teste da 1.2 que joga partidas inteiras às vezes falhava: o nível 1, num final ganho, "passeava" além dos 400 meios-lances do teste (a partida acabaria pela regra dos 50 lances); o limite subiu para 1500.

**Decisões:** registradas na seção 4 (partidas salvas, relógio, tempo do computador, aviso por material, ameaça e dica, engrenagem e "Continuar?").

**Teste de verdade (pelo atalho):**
- Partida 3+2 no nível 1 (Treino): o aviso apareceu em Ba6?? ("o computador pode capturar seu bispo em a6 (Cxa6)") e "Voltar" desfez o lance; a dica mostrou a seta verde (d4); o peão de e4 atacado por d5 ganhou o círculo vermelho; o relógio ficou vermelho abaixo de 10 s e a partida terminou em "O computador venceu (tempo)". Revisar e Minhas partidas mostraram a partida.
- Nível 3: só os botões (Dica (3), Peças em perigo, Ameaça, Desfazer (3)); Ameaça e Desfazer funcionaram; a engrenagem mudou as ajudas. Modo Livre: nenhuma ajuda.
- Partida 10+0: fechei a janela no meio, reabri pelo atalho, o menu ofereceu "Continuar partida em andamento?" e a partida voltou com os lances e o tempo certos.
- Dois bugs achados e corrigidos: o status ficava "Conferindo o seu lance…" com o aviso aberto; e ao "Voltar" o relógio da tela era reiniciado (agora só a posição é refeita).

**Problemas conhecidos:**
- O aviso olha só a linha principal do Stockfish: um sacrifício que o motor aprova (ex.: Bxf7+) não gera aviso, e uma perda que só aparece depois de 10 meios-lances também não.
- As frases da dica são simples ("Um bom lance aqui é Cf3."); as explicações de verdade são da 2.3.
- Com o app aberto, o relógio continua correndo fora da tela de partida (a tela avisa). Não há botão de pausa.
- O visualizador de "Revisar" é provisório (a tela de revisão é da 2.2).
- O teste deixou duas partidas em `dados/xadrez.db` (a nº 1, perdida por tempo, e a nº 3, 10+0 em andamento).

**Como testar:**
1. Abrir pelo atalho → Jogar → nível 1, Treino, 3+2. Depois de 1.e4 e6, jogar Ba6??: aparece o aviso. Pedir uma Dica. Deixar o tempo acabar → "O computador venceu (tempo)".
2. Nível 3 (Treino): ajudas só nos botões, com 3 dicas e 3 desfazer; a ⚙ muda as ajudas. Modo Livre: nenhuma ajuda.
3. Começar uma partida com relógio, fazer alguns lances, fechar a janela e abrir de novo → "Continuar partida em andamento?" → Continuar.
4. Menu → Minhas partidas → filtros e Revisar.
5. `.venv\Scripts\python.exe -m pytest` → 130 passam (cerca de 1,5 min).

### 2026-11-08 — Subfase 2.1: Motor de análise
**Feito:**
- `motor.py`: fila com prioridade (`PRIORIDADE_PARTIDA` antes de `PRIORIDADE_ANALISE`; dentro da mesma prioridade, ordem de chegada). `Motor.analisar` e `executar` aceitam `prioridade`.
- `analise.py`: contas sem motor (`win_do_score` com teto de ±1000 cp, `classe_pela_perda` com os limites de `LIMITES`, `precisao_do_lance`, `classificar` com mate perdido/permitido, `precisao_da_partida` com a média ponderada e a harmônica do Lichess); `analisar_lances` (uma posição por pedido, prioridade baixa, PV de até 10 meios-lances); `gravar`/`ler` no banco; e o `Analisador`: fila de partidas numa thread própria, com progresso (`feitos`/`total`), cancelamento entre posições, cache no banco ("Analisar de novo" refaz) e erros amigáveis (sem Stockfish, partida em andamento, sem lances).
- Banco: migração 3 (`analises_partidas` + colunas `precisao`, `mate_perdido`, `mate_permitido` em `analises_lances`); a partida analisada fica com `partidas.analisada = 1`. `Partidas` ganhou `transacao()`, `para_analise()` e a precisão do jogador em `listar()`; `_executar`/`_consultar` viraram `executar`/`consultar`.
- `config.json`: seção `analise` (`automatica: true`, `profundidade: 16`, `tempo_por_lance_s: null`). Com `automatica`, a partida entra na fila de análise assim que termina (`criar_rotas(..., ao_terminar=...)`). Ao fechar o app, a análise é parada antes do Stockfish.
- API (`rotas_analise.py`): `GET /api/partidas/{id}/analise` (estado `nenhuma` | `na_fila` | `analisando` | `concluida` | `cancelada` | `erro`, `feitos`, `total`, `mensagem` e, se houver, `analise` com precisão, contagens e os lances: classificação, perda, precisão, marcas de mate, melhor lance em SAN, PV, avaliações e win% das brancas antes/depois), `POST …/analise` (`{"refazer": true}` para refazer) e `POST …/analise/cancelar`.
- Interface: componente `componentes/analise.js` na tela provisória **Revisar**: botão "Analisar partida", barra de progresso "Analisando: lance X de N" com **Cancelar**, e o resumo Você × Computador (precisão, melhor, bom, imprecisão ?!, erro ?, capivarada ??, e mate perdido/permitido quando houver), com a explicação de cada linha ao passar o mouse, e "Analisar de novo". **Minhas partidas** ganhou a coluna "Precisão". Versão 0.4.0.
- Testes: 150 no total (20 novos): `test_analise.py` (limites, win% com mate, precisão do lance e da partida, mate perdido/permitido, partidas conhecidas com o Stockfish, Analisador com cache, refazer repetível, cancelar, recusas e sem Stockfish), `test_api_analise.py` (análise automática ao terminar, sob demanda, refazer, cancelar, partida em andamento), prioridade da fila em `test_motor.py` e migração 3 em `test_banco.py`.

**Partidas conhecidas (profundidade 16):**
- 1.e4 e5 2.Cf3 Dh4?? 3.Cxh4: Dh4?? capivarada (perda de 43,7 pontos de win%); Cxh4 melhor.
- Mate pastor 1.e4 e5 2.Bc4 Cc6 3.Dh5 Cf6?? 4.Dxf7#: Cf6?? capivarada + mate permitido; Dxf7# melhor.
- Posição `6k1/5ppp/8/7n/8/8/5PPP/R5K1 w`: Ta8# dava mate; h3 = erro + mate perdido.
- Partida da Ópera (Morphy, 1858): brancas 98% sem nenhum erro; pretas 80%, com Bxf3 (imprecisão), 6...Cf6 (erro), 9...b5 (erro) e 10...cxb5 (imprecisão), como nos livros. A vantagem chegou a +10 sem distorcer a classificação (o achatamento do Stockfish 19 não atrapalha a win%).

**Teste de verdade (pelo atalho):** joguei pela interface uma partida no nível 1 (Livre) com 5.Dg4?? de propósito e desisti: a análise começou sozinha e terminou em ~5 s; Revisar mostrou Dg4?? como capivarada (perda de 84), 5...Da5+ do computador (não capturou a dama) também, e 7.Bxa5 como melhor. "Analisar de novo" mostrou a barra de progresso e **Cancelar** parou a análise ("A nova análise foi cancelada; esta é a anterior"). Uma partida antiga (da 1.3) foi analisada pelo botão "Analisar partida"; a partida em andamento mostrou "A análise fica disponível quando a partida terminar". Com uma análise rodando, o nível 7 respondeu em ~1 s (o tempo normal de "pensar") e a análise seguiu entre os lances. Fechar o app parou a análise antes do Stockfish (log).
- Dois problemas achados e corrigidos: o botão Cancelar era recriado a cada atualização do progresso (o clique podia se perder; agora só a barra e o texto mudam); e duas análises da mesma partida davam números um pouco diferentes (13% × 15%), porque a memória do Stockfish sobrava da anterior (agora cada análise começa com `ucinewgame`).

**Decisões:** registradas na seção 4 (fila com prioridade, análise, classificação e win%, precisão, banco da análise).

**Problemas conhecidos:**
- A precisão do Lichess é dura em partidas curtas: uma capivarada em 7 lances deixa a precisão perto de 15%, mesmo com 5 lances "melhor". É a fórmula pedida; a tela da 2.2 pode explicar isso.
- "Mate permitido" numa posição já perdida (ex.: Ópera, 15...Cxd7, quando o mate já vinha) conta como imprecisão, como no Lichess.
- Se a análise rodar enquanto se joga outra partida, o motor alterna entre as duas e limpa a memória a cada troca: o resultado pode variar um pouco em relação a uma análise sem interrupção.
- O teste deixou no `dados/xadrez.db` as partidas 4, 5 e 6 (analisadas), além das 1 (agora analisada) e 3 (em andamento) da 1.3.

**Como testar:**
1. Abrir pelo atalho → Jogar → qualquer nível, jogar alguns lances (de preferência um erro feio) e desistir → **Revisar**: a análise aparece sozinha (ou com a barra de progresso, se ainda estiver rodando).
2. Em Revisar, "Analisar de novo" → barra de progresso → **Cancelar**.
3. Minhas partidas → coluna "Precisão".
4. Para desligar a análise automática: `"analise": {"automatica": false}` em `dados/config.json` (aí é pelo botão "Analisar partida").
5. `.venv\Scripts\python.exe -m pytest` → 150 passam (cerca de 2 min).

### 2026-11-08 — Subfase 2.2: Tela de revisão
**Feito:**
- Back-end: `POST /api/partidas` aceita `fen` ("Jogar daqui"): `posicao_inicial()` em `partidas.py` valida a posição, recusa posição já terminada e zera a contagem dos 50 lances; `Partidas.criar(..., fen=)`. Em `analise.py`: `avaliar_posicao` aceita `prioridade` e `conferir_tentativa()` (+ `Analisador.tentar`) confere o lance do "Tentar de novo"; rota nova `POST /api/partidas/{id}/analise/tentativa`.
- Tela **Revisar** (`telas/revisar.js`) refeita: barra de avaliação ao lado do tabuleiro (win% das brancas, com o número na ponta de quem está melhor; acompanha o "girar"), resumo compacto Você × Computador (precisão, melhor, bom, ?!, ?, ??, mate perdido/permitido e o aviso de partida curta), gráfico de avaliação em SVG próprio (`componentes/grafico-avaliacao.js`: área clara = win% das brancas, pontos nas imprecisões/erros/capivaradas, linha no lance mostrado, clique pula para o lance), comentário do lance (classificação, "Melhor era Cf3", a queda da chance de vitória, mate perdido/permitido e a linha do computador em português e numerada), setas azul (jogado) e verde (melhor), lista com ?!, ?, ?? coloridos, navegação (← → Home End, clique na lista e no gráfico, ⏮ ◀ ▶ ⏭ e ⇅), **Próximo erro meu** (erros e capivaradas do jogador, volta ao primeiro no fim), **Tentar de novo** (mini-puzzle na posição de antes do lance: o lance tentado é conferido pelo servidor; errado mostra o porquê e a peça volta; "Ver a resposta" mostra as duas setas e a linha) e **Jogar daqui** (modal com nível, cor, modo e relógio; durante a tentativa usa a posição de antes do erro). Sem análise: progresso, botões desabilitados com explicação, e a tela se completa sozinha quando a análise termina.
- Módulos novos: `js/revisao-comum.js` (contas e textos sem DOM: numeração, linha em português, avaliação em texto, próximo erro, pontos do gráfico) e o gráfico. `componentes/analise.js` ganhou a tabela compacta, o "Analisar de novo" no topo do bloco e o retorno `aoMudar`. `tabuleiro-comum.js`: `desenharLances` aceita `fenInicial` (numeração certa, "3. … h6" quando as pretas começam) e `marcas`; `marcarLanceAtual` troca só o destaque. A tela de Partida mostra "a partir de uma posição". Versão 0.5.0.
- Testes: 157 no total (7 novos): `test_revisao.py` (posição inicial válida/ inválida/terminada, partida a partir de uma posição salva e reaberta, API do "Jogar daqui", análise de partida que começou numa posição, "Tentar de novo" com o melhor lance, um lance bom, um ruim, o próprio lance da partida, lance ilegal e lance sem análise, e a rota da API) e `testes/js/revisao.test.mjs` (funções de `revisao-comum.js`, rodado pelo `test_notacao_js.py`). O teste "a interface não usa CDN" passou a ignorar o namespace do SVG (`http://www.w3.org/2000/svg`), que é só um identificador.

**Teste de verdade (pelo atalho, painel em 1224×821, o tamanho da janela):** partida nº 5 (analisada): navegação, gráfico, barra com "#" no mate, Jogar daqui desabilitado na posição de mate, ⇅ inverte a barra, "Analisar de novo" + Cancelar mantêm a análise anterior. Partida nº 4: Próximo erro meu → 5.Dg4?? (setas azul d1→g4 e verde e4→e5, "a chance de vitória caiu de 90% para 5%"); Tentar de novo: h4 e Bc4 recusados ("é melhor que o lance da partida, mas ainda seria uma capivarada"), e5 aceito ("É exatamente o lance que o computador escolheu"); Ver a resposta; Jogar daqui (nível 3, Treino) abriu a partida nº 7 na posição de antes do erro, com a numeração "5. e5 cxd4 6. exf6 Da5+"; desisti e Revisar mostrou a barra de progresso e depois a análise sozinha. Partida nº 3 (sem análise): botões desabilitados, "Analisar partida" → fila → a tela se completou. Partida nº 8 (criada pela API a partir de uma posição com as pretas na vez): lista "3. … h6".
- Problemas achados e corrigidos: o painel não cabia na altura da janela (resumo e ações compactados, ⇅ foi para a linha de navegação); "Ache um lance melhor para as pretas" aparecia enquanto conferia (a vez já tinha mudado); Home não rolava a lista para o topo.

**Decisões:** registradas na seção 4 (tela de revisão, "Jogar daqui", "Tentar de novo").

**Problemas conhecidos:**
- Não testei à mão uma promoção dentro do "Tentar de novo" (usa o mesmo componente da tela de Partida).
- As setas são desenhadas na posição de depois do lance (como no Chess.com): a seta verde pode partir de uma casa que já ficou vazia. O "Tentar de novo" mostra a posição de antes.
- O painel do navegador interno às vezes captura o tabuleiro no meio da animação (a imagem fica "atrasada"); na janela real não acontece.
- O teste deixou no `dados/xadrez.db` as partidas 7 e 8 (começaram de uma posição, analisadas).

**Como testar:**
1. Abrir pelo atalho → Minhas partidas → Revisar uma partida analisada: ← → Home End, clique na lista e no gráfico, ⇅.
2. "Próximo erro meu" → "Tentar de novo" → mover uma peça (errado: explica e volta; certo: "Muito bem") → "Ver a resposta" / "Voltar à revisão".
3. "Jogar daqui" → escolher nível/cor/modo/relógio → Começar: a partida nova começa naquela posição.
4. Revisar uma partida sem análise: "Analisar partida" → progresso → a tela se completa sozinha.
5. `.venv\Scripts\python.exe -m pytest` → 157 passam (cerca de 2 min).

### 2026-11-08 — Subfase 2.3: Explicações automáticas sem IA
**Feito:**
- `app/servidor/motivos.py`: contas de material e de ataque (atacantes que podem capturar e defensores que podem recapturar, sem as peças cravadas no rei; o rei só captura em casa sem defesa) e os detectores, aplicados ao **lance jogado** (pela linha do lance seguinte: a resposta do adversário) e ao **melhor lance** (pela linha do próprio lance):
  - **Peça pendurada**: a peça foi para uma casa sem defesa (ou atacada por peça menor), estava atacada e continuou assim, perdeu o defensor que se moveu, ou o lance abriu a linha de uma peça adversária; do lado do melhor lance, "podia capturar de graça", "podia ganhar material" (peça menor captura maior), "faltou recapturar" (mesma casa) e "faltou responder à captura" (outra casa).
  - **Troca ruim** (deu material maior por menor e o adversário recaptura), **garfo**, **cravada** (absoluta, relativa e "peça cravada" atacada), **espeto**, **xeque descoberto**/**xeque duplo**, **ataque descoberto**, **peça presa** (atacada e sem casa segura), **mate** perdido/permitido (com o número de lances), **promoção** perdida/permitida e **rei exposto** (caso simples: rei no centro sem roque, coluna d/e sem peão próprio, adversário com dama ou torre; só quando o melhor era o roque ou quando a resposta começa com xeque e custa material ou mate).
  - Confirmação pela linha do computador (seção 4); a frase em português (`frase`), com "Você"/"o computador" e as peças pelo nome.
- `analise.py`: `gravar` calcula e grava `motivos` (JSON com versão) e `explicacao`; `ler` devolve `motivos` e `explicacao` de cada lance e, se faltarem (ou forem de outra versão), calcula a partir do banco e grava (`motivos_gravados`); `conferir_tentativa` devolve `motivos` e `explicacao` do lance tentado (só o lado jogado).
- Interface: a frase aparece no comentário do lance da revisão (bloco destacado, `comentario-motivo`), e os avisos genéricos de mate só aparecem quando a frase não fala do mate; no "Tentar de novo", o retorno de um lance ruim explica o porquê. `revisao-comum.js` ganhou `escaparHtml` e `temMotivo`. Versão 0.6.0.
- Testes: 195 no total (38 novos): `test_motivos.py` (cada detector com posições construídas, casos negativos — troca que não é ganho, captura que a linha desmente, garfo que não ganha, peça com fuga —, frases, JSON com versão, motivos da partida pela linha do lance seguinte, gravação com o Stockfish, leitura que preenche análises antigas e a cor do jogador nas frases), a explicação no "Tentar de novo" (`test_revisao.py`) e as funções novas do JS.

**Calibração (medida):** 18 partidas geradas entre os níveis 1–3, analisadas na profundidade 12, com todas as frases lidas uma a uma. Três problemas achados e corrigidos: a troca `cxd4 exf6` aparecia como "ganhou material" (agora a captura tem de valer já na resposta seguinte); `Cxf6+ Dxf6` seguido de troca de bispos aparecia como "ataque descoberto" (agora a tática tem de ganhar além da primeira captura, e a peça-alvo que foge capturando deixa de contar); "rei exposto" aparecia em erros que não tinham a ver com o rei (agora exige o roque como melhor lance, ou xeque logo na resposta com perda de material ou mate). Depois disso, as táticas da amostra (garfos, cravada com `Bxb4`, bispo preso pelos próprios peões em a4/c4, ataque descoberto com o rei) estavam todas certas.

**Teste de verdade (pelo atalho):** fechei o app aberto (código antigo) e abri de novo pelo atalho. As 7 partidas analisadas ganharam motivos na primeira leitura (log "Motivos calculados para a partida N"; 61 lances com motivos no banco). Partida nº 4: 4...Cf6 "Faltou recapturar: cxd4 tomava de volta o cavalo de d4."; 5.Dg4?? "Você levou a dama para g4, onde ela ficava sem defesa: o computador podia capturá-la de graça com Cxg4."; 5...Da5+ "O computador podia capturar a dama de g4 de graça com Cxg4."; 6...Cxe4 "A dama de a5 estava atacada e continuou sem defesa: você podia capturá-la de graça com Bxa5." Partida nº 5: 7...Bh3 (bispo entregue), 13...Ch6 "Este lance permitia xeque-mate em um lance: Cc7#." (no lugar do aviso genérico) e 14.Cc7# "Xeque-mate!". "Tentar de novo" em 5.Dg4??: tentei Dh5 e a tela respondeu "Dh5 também não é bom: seria uma capivarada (??). Você levou a dama para h5, onde ela ficava sem defesa: o computador podia capturá-la de graça com Cxh5. Tente outro lance." "Analisar de novo" na nº 4 regravou os motivos (mesmas frases).

**Decisões:** registradas na seção 4 (motivos táticos, motivos no banco, frase dos motivos). A frase não é usada no aviso "esse lance entrega peça" nem na dica da partida (1.3): ficou como pendência.

**Problemas conhecidos:**
- O último lance da partida não tem a resposta do adversário gravada (não há lance seguinte): só recebe motivos do lado do melhor lance e, se for o caso, "Depois deste lance, você tinha um xeque-mate forçado" (sem o lance).
- Erros "posicionais" (sem captura nem tática na linha) ficam sem frase, como antes. Também não há detectores para desvio, atração, sobrecarga e xeque perpétuo.
- Contas simples de atacantes/defensores: raios-X e baterias não entram (na dúvida, o motivo não aparece).
- Numa linha com várias coisas acontecendo, a frase escolhe um motivo por lado (o mais importante pela ordem fixa); os outros ficam só no JSON.
- O teste deixou a partida nº 4 reanalisada (mesmos números).

**Como testar:**
1. Abrir pelo atalho → Minhas partidas → Revisar a nº 4 → "Próximo erro meu": 5.Dg4?? mostra a frase no bloco destacado; ← → pelos outros erros.
2. Em 5.Dg4??, "Tentar de novo" → jogar Dh5: o retorno explica por que não serve, sem mostrar a resposta.
3. Revisar a nº 5 → 13...Ch6?! (mate permitido) e 14.Cc7# ("Xeque-mate!").
4. `.venv\Scripts\python.exe -m pytest` → 195 passam (cerca de 1,5 min).

### 2026-11-09 — Subfase 3.1: Banco de puzzles
**Feito:**
- Formato conferido antes de baixar: o CSV do Lichess tem as 10 colunas previstas **mais `DailyDate`** (nova); as colunas são lidas pelo nome. Arquivo de 309.751.173 bytes (295 MB), servidor aceita `Range`.
- `app/servidor/temas.py`: tabela única `TEMAS` com 73 temas (nome em português, descrição curta, grupo `mate`/`tatica`/`final`/`objetivo`/`tamanho`/`fase`/`origem`, `basico` e os **motivos da 2.3** de cada tema), `temas_do_motivo` (ex.: `garfo` → `fork`; `mate` → `mateIn1`, `mateIn2`, `mateIn3`…), `nome_do_tema`, `e_descritivo`, `lista_de_temas`. Inclui temas novos do Lichess (`discoveredCheck`, `collinearMove`, mates com nome como `killBoxMate`, `vukovicMate`…).
- `app/servidor/puzzles.py`: esquema do `puzzles.db` (ver seção 4), faixas de rating, `banco_valido`, `ler_puzzle` e `resumo` (total, data, distribuição por faixa e por tema).
- `app/servidor/importacao_puzzles.py`: `baixar` (streaming para `.parcial`, retomada com `Range`/`If-Range`, confere o espaço em disco, mensagens amigáveis sem internet/erro HTTP), `ler_linhas` (zstd em streaming, progresso pelos bytes lidos), `Selecao` (uma passada, heaps limitados por faixa e por tema, hash fixo do id), `preparar_puzzle` (aplica o lance do adversário e confere todos os lances com o python-chess), `gravar_banco` (arquivo temporário + troca no fim), `importar` e `ImportadorPuzzles` (thread, progresso, cancelamento; parado ao fechar o app).
- `ferramentas/importar_puzzles.py`: o mesmo pela linha de comando, com progresso numa linha e o resumo no fim (`--arquivo`, `--total`, `--manter-download`, `--dados`).
- API (`rotas_puzzles.py`): `GET /api/puzzles/banco`, `POST /api/puzzles/importar`, `POST /api/puzzles/importar/cancelar`, `GET /api/puzzles/temas`.
- Interface: cartão **Puzzles** ativo → tela `#/puzzles`: explicação + "Baixar puzzles (cerca de 300 MB)"; progresso em 3 etapas (baixando com MB, velocidade e tempo que falta; escolhendo com o número de puzzles lidos; gravando) com **Cancelar**; erro/cancelamento com "Tentar de novo"; com o banco pronto, o total, as faixas de rating (com nomes: iniciante, básico…) e os temas em português por grupo (descrição ao passar o mouse), e "Baixar de novo" (com confirmação). Versão 0.7.0.
- Testes: 224 no total (29 novos em `test_puzzles.py`): puzzles conhecidos do Lichess (FEN depois do lance do adversário, mate em 1, jogador de brancas com 3 lances), puzzles inválidos, faixas, seleção (qualidade, alvo de cada faixa, repetível, cotas de tema básico e raro), temas ↔ motivos, importação de um `.zst` e de um `.csv` com colunas em outra ordem, formato mudado, arquivo corrompido, cancelar ao gravar mantém o banco antigo, e download por um transporte HTTP falso (conexão que cai e retomada com `Range`, cancelar e retomar, sem internet, erro 503) e a API. Nada é baixado nos testes.

**Teste de verdade:**
- Pelo app aberto pelo atalho: "Baixar puzzles" a ~7 MB/s; **Cancelar** aos 100 MB (o `.parcial` ficou guardado); "Tentar de novo" → log "Continuando o download dos puzzles a partir de 100.2 MB" (resposta 206). O resto veio a ~0,15 MB/s (o Lichess estava lento; conferido com o curl), ~22 min. Seleção em 112 s, gravação em 48 s; o arquivo baixado foi apagado.
- Resultado: **6.193.530 puzzles lidos, 2.893.582 passaram na qualidade, 100.000 gravados, 0 inválidos**; `puzzles.db` com 49,4 MB. Faixas: 11.000 / 12.000 / 12.000 / 12.000 / 11.000 / 10.000 / 9.000 / 8.000 / 6.000 / 5.000 / 4.000 (400–599 … 2400–2599; 88 puzzles abaixo de 400 entraram na primeira). Temas (não descritivos): final 47.622, mate 43.542, mate em 1 21.298, mate em 2 15.774, garfo 12.059, peça pendurada 8.519, cravada 6.870, mate do corredor 6.122, ataque descoberto 6.119, espeto 4.601… e os raros com 150–300 cada (en passant 152, roque 110). Brancas 52%, pretas 48%; 1 lance: 21%, 2: 48%, 3: 24%, 4+: 7%.
- O script, rodado sobre uma cópia do mesmo arquivo numa pasta de dados separada, deu **exatamente os mesmos 100.000 ids** (seleção repetível), em 160 s.
- Conferido no banco: 3.000 puzzles `mateIn1` (posição de `fen_antes` + `lance_adversario` = `fen`, e a solução dá mate). Consultas: tema + faixa 0,4 ms; faixa de rating 1 ms.
- Bugs achados e corrigidos: a barra de progresso não andava (a tela lia o progresso da resposta errada); o clique era ouvido no `#tela` (sobraria depois de sair da tela); o `iter_bytes(1 MB)` do httpx retinha até 1 MB se a conexão caísse (agora grava o que chega). O tema `collinearMove` (novo no Lichess) apareceu sem tradução no log e foi traduzido ("Lance colinear", texto conferido no site do Lichess).

**Decisões:** registradas na seção 4 (banco de puzzles, seleção, download, temas). Os parâmetros da seleção ficam no topo de `importacao_puzzles.py`.

**Problemas conhecidos:**
- Nas faixas mais baixas faltam puzzles de alguns temas **no próprio Lichess**: abaixo de 600 existem só 285 de cravada, 301 de espeto, 402 de ataque descoberto e 12 de peça presa (com a qualidade: 25, 64, 50 e 0). A 3.2 precisa alargar a faixa de rating no modo "Por tema" quando faltar puzzle.
- "Sem internet" foi testado só nos testes automáticos (transporte falso); no app real, só cancelamento e retomada.
- O download é de ~300 MB toda vez que se clica "Baixar de novo" (não há atualização incremental; o Lichess não oferece).

**Como testar:**
1. Abrir pelo atalho → **Puzzles**: com o banco pronto, aparecem o total, as faixas e os temas. Para ver o download: renomear `dados/puzzles.db`, abrir a tela → "Baixar puzzles" → Cancelar no meio → "Tentar de novo" (continua de onde parou).
2. Pela linha de comando: `.venv\Scripts\python.exe ferramentas\importar_puzzles.py` (ou `--arquivo caminho.csv.zst` para um arquivo já baixado).
3. `.venv\Scripts\python.exe -m pytest` → 224 passam (cerca de 2 min).

### 2026-11-09 — Subfase 3.2: Tela de puzzles
**Feito:**
- `app/servidor/glicko2.py`: Glicko-2 próprio (passos do artigo do Glickman, volatilidade pelo método de Illinois), `Rating` (800 / 350 / 0,06, `provisorio` com desvio > 110), `atualizar` (pisos e teto do app; `limitar=False` para conferir com o artigo) e `envelhecer` (o desvio cresce com os dias parados).
- Banco: migração 4 (`puzzles_tentativas` e índices; ver seção 4). `app/servidor/progresso_puzzles.py`: rating (só a primeira vez), `historico_ratings`, revisão 1/3/7/14 dias (`proximo_intervalo`), "hoje", sequência de dias (`sequencia_de_dias`), taxa de acerto por tema e o painel; `agora` trocável (data adiantada nos testes).
- `puzzles.py`: `escolher` (perto do rating, sem repetir, alargando a faixa, por tema via `puzzles_temas`) e `contar_temas`. `app/servidor/treino_puzzles.py`: `Tentativa` na memória e `TreinoPuzzles` (`proximo` por modo, `lance` com qualquer mate e o mate alternativo conferido com o Stockfish, `dica`, `solucao`, o fim com o rating, a revisão, os temas ordenados por importância e a solução em SAN, e a lista `por_tema`).
- API: `GET /api/puzzles/painel`, `GET /api/puzzles/por-tema`, `GET /api/puzzles/historico`, `POST /api/puzzles/proximo` (`modo` = `nivel` | `tema` | `revisao`, `tema`), `POST /api/puzzles/tentativas/{id}/lance` | `/dica` | `/solucao`. `criar_app(agora=...)`.
- Interface: `#/puzzles` virou a tela de puzzles: placar (rating de puzzles com "?" enquanto calibra, hoje, sequência de dias) e os modos **Puzzles do meu nível**, **Por tema** (`#/puzzles?ver=temas`: temas por grupo, básicos primeiro, com "3 de 5 (60%)" ou "ainda não fez") e **Revisar erros** (com o número de pendentes ou quando volta o próximo); sem banco, continua o "Baixar puzzles"; o resumo do banco e o "Baixar de novo" ficaram num `<details>` discreto. Tela nova `#/puzzle` (`telas/puzzle.js`): anima o lance do adversário, confere cada lance no servidor ("Não é esse. Tente de novo.", a peça volta), Dica (círculo verde na peça e "Mova a dama destacada"), Ver solução (lances animados), placar compacto e, no fim, o resultado, a mudança do rating, a revisão, os temas em português com a descrição, a solução numerada, navegação pelos lances e "Próximo puzzle" / "Analisar a posição" / "Voltar aos puzzles". `js/puzzles-comum.js` (textos e contas sem DOM). O tabuleiro livre aceita `fen`, `lances`, `cor` e `ver` e começa uma linha nova ao mover no meio da lista. Versão 0.8.0.
- Testes: 258 no total (34 novos): `test_glicko2.py` (exemplo do artigo, vitória/derrota, puzzle difícil vale mais, estabiliza, pisos, dias parados), `test_treino_puzzles.py` (intervalos, sequência, ordem dos temas, escolha perto do rating/sem repetir/alargando/por tema, modos, acertar, sequência de três lances, errar e continuar, puzzle sem mate só aceita a solução, lance ilegal, qualquer mate vale, dica, ver solução, mate alternativo com o Stockfish de verdade e sem ele, revisão 1→3→7→14→sai com a data adiantada, errar na revisão, puzzle que sumiu do banco, hoje e sequência, taxa por tema e a API), migração 4 em `test_banco.py` e `testes/js/puzzles.test.mjs`.

**Teste de verdade (app aberto pelo atalho, migração 4 aplicada ao abrir):** "Puzzles do meu nível" → LPtAx (mate em 1, rating 764): o lance do adversário animado, De6# → "Muito bem, resolvido!", rating 800 → 958 (+158), tema "Mate em 1", sequência 1 dia. DsSUH (pretas, tabuleiro virado): Dc6 → "Não é esse…" e a peça voltou; Dica → círculo na dama de c7; Dc4# → "Resolvido, depois de errar", 958 → 847 (−111), "Ele volta para você revisar amanhã". "Analisar a posição" abriu o tabuleiro livre na posição do puzzle, com os lances, e mover no meio da lista começou uma linha nova. "Por tema: Garfo" → Ver solução: lances animados (27… Ce4+ 28. Rf3 Cxg3), 847 → 754. Data adiantada (as datas do progresso no `xadrez.db` recuadas um dia): a tela mostrou "2 puzzles para revisar hoje", a sequência "1 dia · Faça um hoje para não perder" e a lista por tema "Mate em 1: 1 de 2 (50%)"; na revisão, DsSUH avisou "não muda o rating" e Dc4# deu "Acertou na revisão! Ele volta em 3 dias (12/11) para fixar", com o rating igual e a sequência em 2 dias. Mate alternativo pela interface (o banco real não tem: conferi 450 puzzles de mate e o Lichess já garante solução única), num servidor separado com o puzzle de teste de rei e dama: De7 e Db4+ (fora da solução Rb6) foram aceitos pelo Stockfish, ele respondeu Ra8/Ra7 e Db7# terminou com "Você achou outro caminho para o mate, e ele também vale!".
- Ajustes feitos no teste: o tema explicado no fim era "Final" num puzzle de garfo (agora os temas vêm ordenados: o escolhido, táticas e mates com nome, mate em N, finais, "xeque-mate", descritivos); a sequência ocupava muito espaço no placar (agora número + nota curta); temas básicos primeiro na lista; a mensagem do caminho alternativo sumia com a resposta do adversário.

**Decisões:** registradas na seção 4 (rating de puzzles, resolver puzzles, escolha, revisão dos erros, progresso dos puzzles, "Analisar a posição").

**Problemas conhecidos:**
- Os primeiros puzzles mexem muito no rating (desvio inicial 350: +158 e −111 medidos), como no Lichess; depois de uns 10 a 20 puzzles ele se acalma.
- A tentativa aberta vive na memória do servidor: fechar o app no meio de um puzzle sem ter errado não registra nada (com erro, o erro já ficou gravado).
- Promoção dentro de um puzzle não foi testada à mão (usa o mesmo componente da partida).
- Com o painel do navegador interno oculto, o chessground ignora os cliques (só aceita eventos reais); a janela do app (WebView2) sai em branco numa captura de tela do Windows.
- O teste deixou progresso no `dados/xadrez.db`: 3 puzzles (LPtAx; DsSUH na revisão para 12/11; MGZlA na revisão, já vencida), rating 754, com as datas das tentativas recuadas um dia.

**Como testar:**
1. Abrir pelo atalho → **Puzzles** → placar e os três modos. **Puzzles do meu nível**: acertar (o rating sobe), errar e continuar, Dica, Ver solução (o rating desce, "volta amanhã"). "Analisar a posição" no fim.
2. **Por tema** → escolher um tema → a taxa aparece depois na lista.
3. **Revisar erros**: para não esperar um dia, recuar as datas no banco: `UPDATE puzzles_progresso SET proxima_revisao = date(proxima_revisao, '-1 day')` (e o mesmo em `puzzles_tentativas.data` para ver a sequência de dias).
4. `.venv\Scripts\python.exe -m pytest` → 258 passam (cerca de 2 min).

### 2026-11-10 — Subfase 4.1: Motor de lições e módulos 1 e 2
**Feito:**
- `app/servidor/licoes.py`: leitura e validação do conteúdo (`carregar` → `Trilha` com os módulos, as lições normalizadas — lances em UCI, FEN de cada lance da demonstração, etapas dos exercícios com a resposta do adversário — e a ordem; `ErroConteudo` com a lista de todos os problemas, cada um com "lição x, passo n (tipo)"); `publico` tira as respostas do que vai para a tela.
- `app/servidor/progresso_licoes.py`: `licoes_progresso` (iniciar conta uma tentativa; concluir fica com o melhor número de estrelas). Sem migração nova (a tabela já existia desde a migração 1).
- `app/servidor/treino_licoes.py`: trilha com desbloqueio, `Sessao` por lição aberta, `abrir` (continua ou recomeça), `avancar` (só com o passo resolvido; no último, grava e devolve as estrelas, a próxima lição e se o módulo terminou), `lance` (exercício: certo/erro comum/erro geral, continuação com a resposta do adversário, qualquer mate; jogar até: objetivo conferido antes e depois da resposta do Stockfish ou do nível da 1.2), `dica` (degraus no exercício; texto e depois a seta do Stockfish no jogar até), `quiz`, `reiniciar` e `pular`. As contas dos objetivos (`depois_do_jogador`, `depois_do_adversario`) não usam motor.
- API (`rotas_licoes.py`): `GET /api/licoes`, `POST /api/licoes/{id}/abrir` (`{"recomecar": true}`), `POST /api/licoes/sessoes/{n}/avancar` | `/lance` | `/quiz` | `/dica` | `/reiniciar` | `/pular`. `criar_app(pasta_licoes=...)` para os testes.
- Conteúdo (`app/conteudo/licoes/`): **módulo 1 — Fundamentos** (O valor das peças; Ataque e defesa; Peça pendurada, com um "jogar até" de 6 lances sem perder material contra o nível 4; Trocas boas e ruins; Xeque e as três saídas) e **módulo 2 — Xeque-mates essenciais** (Mate do corredor; Mate com dama e rei, com "jogar até" de mate em 15 lances; Mate com torre e rei, com o lance de espera e "jogar até" em 12; Mate pastor e a defesa; Mates em 1 e em 2: apoiado, abafado, escada e o sacrifício). 10 lições, 87 passos, todos os cinco tipos.
- Interface: cartão **Aprender** ativo → `#/aprender` (resumo "X de 10 lições · ★ N de 30", botão para a próxima lição, módulos com as lições numeradas, ✓ e estrelas nas concluídas, 🔒 nas bloqueadas). Tela `#/licao?id=…` (`telas/licao.js`): barra de progresso e "Passo n de N", texto formatado, setas e destaques no tabuleiro, demonstração com ⏮ ◀ "Começar/Próximo lance ▶" (e ← →), quiz com as opções marcando certa/errada, exercício (lance errado: retorno e a peça volta; certo: o acerto e, se houver, a resposta do adversário animada), dica em degraus, jogar até com o objetivo e a contagem de lances, "Tentar de novo"/"Recomeçar a posição"/"Pular este passo", Continuar (também com Enter), e o fim com as estrelas, a próxima lição liberada, "Voltar à trilha" e "Refazer a lição". `js/licoes-comum.js` (textos sem DOM). Versão 0.9.0.
- Testes: 297 no total (39 novos): `test_licoes.py` (validação com cada tipo de problema, trilha e desbloqueio, estrelas, refazer sem perder estrelas, continuar/recomeçar a sessão, exercício com erro comum e continuação, qualquer mate, dica em degraus, quiz, jogar até cumprindo/falhando por afogamento/pulando, objetivos de promover e de não perder material com troca, um jogar até com o Stockfish de verdade e a API com conteúdo pequeno, com o conteúdo real e com conteúdo quebrado), `test_licoes_conteudo.py` (todo o conteúdo carrega; as respostas de cada exercício conferidas com o Stockfish: são as melhores e nenhum lance fora da lista é tão bom quanto elas; nos `conceitual`, só não podem ser ruins; os erros comuns são piores que a resposta; os "jogar até" de mate cabem com folga no limite e o de "não perder" começa equilibrado) e `testes/js/licoes.test.mjs`.

**Conteúdo conferido com o Stockfish:** ao escrever, cada posição foi analisada (MultiPV com todos os lances). Ajustes que isso trouxe: um exercício de "capture a mais valiosa" tinha um mate em 1 escondido (Dd8#) e outro tinha mate pelo corredor; a posição de "bloquear com uma peça" tinha 3 respostas boas (todas aceitas); no de "trocas" a segunda captura (Txd5) quase não mudava a avaliação, então o exercício ficou com um lance e a sequência foi para o texto de acerto.

**Teste de verdade (app aberto pelo atalho, 0.9.0):** trilha com a 1ª lição liberada e as outras 9 bloqueadas. Lição 1: os dois quizzes (errar mostra o porquê e trava o Continuar), o exercício pela dica em 3 degraus (texto → dama destacada → "A resposta era Dxa7"), o garfo com o erro comum Cxh6+ ("A torre vale 5, mas a dama vale 9…") e a peça voltando, depois Cxe7+; recarreguei a página no meio e a lição continuou do passo 6; fim com ★☆☆ (2 erros e 3 dicas) e "Lição liberada: Ataque e defesa". Lição 2: Txe5 (erro comum), Cxe5 → "O adversário respondeu Cxe5" → Txe5, ★★☆. Lição 3 (jogar até, nível 4): Ba6?? → bxa6 → falhou na hora; Tentar de novo → O-O, h3, a3 (deixei Cxc4 de propósito: troca, continuou), dxc4, De2, b3 → "6 lances sem perder material", ★★☆. Lição 4: demonstração (4. Bxc6 / 4… dxc6, ←). Lições 4, 5 e 6 concluídas pela API. Lição 7 (dama e rei): De6?? → Rxe6 → "Empate: não sobrou material…"; Tentar de novo → Re5, Re6, Dg3+, Rf7, Dh4# (o computador defendendo) → objetivo cumprido, ★★☆, "Mate com torre e rei" liberada. Fechei o app e abri pelo atalho: a trilha voltou igual (7 de 10, ★ 16 de 30, torre e rei liberada, as duas últimas bloqueadas). Lição 8: o lance de espera com o erro comum Rg6, depois Tb7 Rh8 Rg6 Rg8 Tb8#. Abrir uma lição bloqueada pela URL mostra "Conclua antes a lição…".
- Problemas achados e corrigidos no teste: os retornos mostravam `**garfo**` em vez do negrito; ao continuar num passo já resolvido a tela dizia "Sua vez"; o texto da falha dizia "a posição recomeça" (é pelo botão); a demonstração mandava apertar "Próximo lance", mas o botão dizia "Começar"; o "não perder material" só acusava a perda no lance seguinte do jogador (agora falha logo, a não ser que haja recaptura).

**Decisões:** registradas na seção 4 (formato das lições, condução, estrelas e desbloqueio).

**Problemas conhecidos:**
- A sessão da lição vive na memória: fechar o app no meio de uma lição recomeça a lição do início (a tentativa já contou). O progresso só é gravado ao concluir.
- O objetivo `promover` está pronto e testado (contas), mas nenhuma lição dos módulos 1 e 2 o usa (fica para os finais, 4.2/4.4).
- O teste do conteúdo com o Stockfish leva ~80 s (profundidade 12, MultiPV com todos os lances); a suíte completa passou a levar ~6 min (medido: 297 testes em 363 s).
- "Pular este passo" depois de 2 falhas conta as falhas como erros (a lição fica com 1 ou 2 estrelas), mas não obriga a refazer.
- Não testei à mão uma promoção dentro de uma lição (usa o mesmo componente da partida).
- O teste deixou progresso no `dados/xadrez.db`: lições 1 a 7 concluídas (★1, ★2, ★2, ★3, ★3, ★3, ★2) e a 8 iniciada.

**Como testar:**
1. Abrir pelo atalho → **Aprender** → "Começar: O valor das peças". Errar um quiz e um exercício, pedir as três dicas, terminar e ver as estrelas e a próxima lição liberada.
2. Lição 3 (Peça pendurada), passo 8: deixar uma peça sem defesa (falha) e depois jogar 6 lances com cuidado.
3. Lição 7 (Mate com dama e rei), passo 7: afogar ou entregar a dama (falha) e depois dar o mate.
4. Fechar e reabrir: a trilha mantém as estrelas e o desbloqueio. "Refazer" uma lição com mais erros não tira estrelas.
5. `.venv\Scripts\python.exe -m pytest` → 297 passam (cerca de 6 min).

### 2026-11-11 — Subfase 4.2: Lições, conteúdo dos módulos 3 a 6
**Feito:**
- Passo novo `puzzle` (puzzles do banco dentro das lições): validação em `licoes.py` (tema conhecido e não descritivo, rating de 400 a 1600, quantidade de 1 a 5, texto) e `publico` (tema e quantidade, sem o rating); condução em `treino_licoes.py` (`_sortear_puzzles`, `_sortear_um`, `_lance_do_puzzle`, `_dica_do_puzzle`; o estado traz `puzzle` com a posição de antes, o lance do adversário, o índice e se já foi feito; `avancar` passa para o próximo puzzle do mesmo passo). `TreinoLicoes` recebe `arquivo_puzzles` e `puzzles_vistos` (de `ProgressoPuzzles.vistos`), ligados em `main.py`. Decisão sobre o rating na seção 4.
- Tela da lição (`telas/licao.js`): o passo de puzzle mostra a posição de antes, anima o lance do adversário ("O adversário jogou Ta1. Sua vez."), gira o tabuleiro para a cor do jogador, usa o mesmo fluxo do exercício (lance errado volta, dica em dois degraus) e troca o botão por "Próximo puzzle" entre um puzzle e outro; sem o banco, mostra "Os puzzles do banco ainda não foram baixados…" e libera o Continuar. Rodapé da trilha (`telas/aprender.js`) sem o "Em breve…".
- Conteúdo (`app/conteudo/licoes/`, 21 lições novas, 173 passos: 65 exercícios com 86 lances conferidos, 28 deles conceituais, 30 quizzes, 8 demonstrações, 7 "jogar até" e 10 passos de puzzle do banco):
  - **Módulo 3 — Táticas:** Garfo; Cravada (absoluta e relativa); Espeto; Ataque descoberto e xeque duplo; Desvio e atração; Remover o defensor.
  - **Módulo 4 — Princípios de abertura:** Controle o centro; Desenvolva as peças (com a Italiana em demonstração); Faça o roque cedo (regras do roque e a dama cravada na coluna aberta); Não perca tempo (mesma peça duas vezes, dama cedo, defender desenvolvendo); Armadilhas comuns (mate de Légal, a imitação que perde a dama, a isca de 3...Cd4 e a cravada falsa do Gambito da Dama).
  - **Módulo 5 — Finais básicos:** Oposição; A regra do quadrado; Rei ativo no final; Peão passado (com a ruptura b6/a6/c6); Torre atrás do peão passado (com o truque do espeto Th8/Th7+). Os cinco têm "jogar até promover" contra o Stockfish.
  - **Módulo 6 — Estratégia simples:** Peças boas e ruins; Colunas abertas; Casas fracas; Um plano para o meio-jogo (com "jogar até não perder material" contra o nível 3); Como ganhar uma partida ganha (com "jogar até" de mate com duas torres). A última lição fecha a trilha.
  - `trilha.json` com os 6 módulos; o fim do módulo 2 agora anuncia as táticas.
- Correção achada no teste: no "promover", quando o rei adversário capturava o último peão, a mensagem era "Empate: não sobrou material…"; agora é "Seu peão foi capturado." (`depois_do_adversario` olha a perda do peão antes do empate).
- Testes: 311 no total (14 novos). Em `test_licoes.py`: validação do passo de puzzle (7 casos), normalização, puzzles do banco na lição com erro/dica/próximo puzzle/final de dois lances sem mexer no rating, qualquer mate vale, não repetir os vistos, sem o banco e a API com o banco baixado depois; a mensagem do peão capturado entrou no teste dos objetivos. `test_licoes_conteudo.py` atualizado (6 módulos e 31 lições, "jogar até promover" exige posição ganha) e com um teste novo (passos de puzzle só nos módulos 3 a 6). Versão 0.10.0.

**Conteúdo conferido com o Stockfish:** cada posição foi analisada ao escrever (todos os lances, profundidade 12, o mesmo critério do teste). As de tática saíram em boa parte do `puzzles.db` (puzzles de rating baixo, com poucas peças, cujos lances passam no critério). Ajustes que isso trouxe: dois exercícios tinham uma continuação com lance tão bom quanto a resposta (Qf5+ junto de Qxa6; b6 junto de Bxc3+) e viraram exercícios de um lance; o "ataque a peça cravada com um peão" tinha Txe5+ tão bom quanto f4 (o cavalo ganhou a defesa do peão d6); o "troque o bispo ruim" entregava o bispo (Bb4 sem defesa; a posição ganhou um peão branco em a3 e o preto foi para b6). Os "jogar até promover" foram jogados duas vezes cada um (Stockfish de profundidade 10 contra o Stockfish de 0,3 s): oposição em 8 a 13 lances (limite 20), quadrado em 4 a 5 (limite 6), rei ativo em 8 a 9 (20), peões unidos em 8 a 9 (18), torre atrás do peão em 4 (12).

**Teste de verdade (app aberto pelo atalho, 0.10.0):** a trilha mostrou os 6 módulos com o módulo 3 bloqueado. Lições 8 e 9 concluídas pela API; a 10 (Mates em 1 e em 2) concluída pela tela, com o texto novo do fim do módulo, "Você concluiu o módulo 2" e "Lição liberada: Garfo". **Garfo** pela tela: Cb5 (erro comum, com o retorno), Ce6+ → "O adversário respondeu Re7" → Cxc7; quiz com a opção errada e depois a certa; passo de puzzle do banco: H9PTh (rating 591, pretas, tabuleiro girado, lance do adversário Ta1 animado), Cg4 → "Não é esse", Cc2+ → Rc3 → Cxa1 "Puzzle resolvido! Aperte Próximo puzzle"; o segundo puzzle pela dica ("Mova o peão destacado (casa f4)" e depois a resposta); fim com ★☆☆ (3 erros e 4 dicas). O rating de puzzles ficou em 754 e `puzzles_progresso`/`puzzles_tentativas` não mudaram. **Sem o puzzles.db** (renomeado com o app aberto): o passo da Cravada mostrou o aviso e a lição terminou com ★★★. **Faça o roque cedo** pela tela: h3 ("Não é esse"), roque arrastando o rei de e1 a g1 (O-O certo), Cc3 (erro comum: "lembre-se da cravada") e Te1. **Oposição**: "jogar até promover" falhando de propósito (o rei branco foi para a8, Rxe4). **A regra do quadrado**: a5, a6, a7, a8 com a janela de promoção (Dama) → "Promoveu!" e objetivo cumprido. **Peças boas e ruins**: quiz, Ba5 (erro comum) e Bb4. Fechei a janela e abri de novo pelo atalho: 27 de 31 lições, ★ 56 de 93, a próxima "Colunas abertas"; a falha da oposição, refeita pela API com o código novo, deu "Seu peão foi capturado."

**Decisões:** registradas na seção 4 (puzzles nas lições, conteúdo dos módulos 3 a 6).

**Problemas conhecidos:**
- Sem o banco de puzzles, o passo de puzzle mostra o tabuleiro na posição inicial (só enfeite) ao lado do aviso.
- Os puzzles da lição são sorteados de novo a cada vez que a lição é aberta ou recomeçada; como a lista de "usados" vive na memória, depois de fechar o app os mesmos puzzles podem voltar numa lição refeita (os vistos na tela de Puzzles nunca voltam).
- Os passos de puzzle e de "jogar até" fazem o ajudante de testes pela API usar dicas, por isso várias lições ficaram com 1 estrela no banco de teste.
- A contagem "Lance N de M" do "jogar até" mostra um lance a mais depois de uma falha (veio da 4.1; só aparência).
- O teste do conteúdo das lições passou a levar ~130 s (era ~80 s); a suíte inteira levou 264 s (311 testes) na última rodada.
- O teste deixou progresso no `dados/xadrez.db`: lições 1 a 27 concluídas (a 28, Colunas abertas, liberada) e a sessão da Oposição na memória (some ao fechar).

**Como testar:**
1. Abrir pelo atalho → **Aprender**: 6 módulos, 31 lições. Concluir a lição 10 libera o Garfo.
2. Garfo, passo 3: Cb5 (retorno do erro comum) e depois Ce6+ / Cxc7. Passo 8: dois puzzles do banco (errar, pedir dica, "Próximo puzzle").
3. Renomear `dados/puzzles.db` e abrir uma lição com passo de puzzle: aparece o aviso e a lição segue. Desfazer o nome depois.
4. Finais: Oposição, passo 7 (afastar o rei e perder o peão = falha; tomar a oposição e promover = cumpre). A regra do quadrado, passo 6 (quatro avanços e a janela de promoção).
5. `.venv\Scripts\python.exe -m pytest` → 311 passam (cerca de 4,5 min).

### 2026-11-11 — Subfase 4.3: Treino de aberturas
**Feito:**
- Repertório (`app/conteudo/aberturas/`): `repertorio.json` + 4 aberturas, 31 linhas, 294 lances, cada um com a ideia em português:
  - **Abertura Italiana** (brancas, 7 linhas): Giuoco Piano com c3/d3/roque/Te1/Bb3/h3, o 4...d6 castigado com d4, Dois Cavalos com ...Be7 e com ...Bc5 (esquema calmo com d3), 3...h6 e a Húngara (3...Be7) castigadas com d4, e a isca 3...Cd4 (marcada como lance fraco; Cxe5?? só como retorno pronto).
  - **Sistema Londres** (brancas, 7 linhas): a "casinha" contra ...d5/...e6/...c5, a troca em g3 (hxg3), o ...Bf5 espelhado (Bd3), ...c5 e ...Db6 com Db3 (as duas respostas: ...c4 Dc2 e a troca das damas axb3), o fianqueto (Be2, h3) e ...e6/...b6.
  - **1...e5** (pretas, 9 linhas): Italiana calma (...Bc5, ...a6, ...Ba7), Italiana com c3 e d4 (...Bb4+ e ...d5), Cc3/Bg5 (...h6), Ruy López fechada, Ruy López das trocas com 5.Cxe5 Dd4, Escocesa (...Bb4, ...d5), Quatro Cavalos, Abertura do Bispo e a tentativa de mate pastor (2.Dh5, marcado como lance fraco).
  - **Gambito da Dama Recusado** (pretas, 8 linhas): linha principal com Bg5 (manobra ...dxc4 e ...Cd5), Variante das Trocas, Bf4 com ...c5, Cf3 antes de Bg5, Catalã, esquema com e3, contra o Londres e 2.Cf3 com c4 depois.
  - `em_vez_de`: 27 retornos prontos para lances fora do repertório (Bb5 na Italiana = "é a Espanhola"; ...g6?? contra Dh5 = "perde a torre"; ...Cf6?? com Bc4 e Dh5 = "mate pastor"; Nxd5 na Variante das Trocas; hxg3 e não fxg3…).
- `app/servidor/aberturas.py`: lê e valida o repertório (ver seção 4) e junta todos os problemas numa lista, como as lições.
- `app/servidor/progresso_aberturas.py` + **migração 5** (`aberturas_posicoes`, `aberturas_linhas`): repetição espaçada por posição (1, 3, 7, 14 dias, dominada), linhas vistas/praticadas e o resumo em `aberturas_progresso`.
- `app/servidor/treino_aberturas.py`: lista e detalhe, Aprender (linha vista), Praticar (sorteio da linha menos praticada, resposta do adversário pela linha, lance fora do repertório com o esperado e a ideia, "Não lembro"), Revisão (posições vencidas, uma por vez) e as estrelas. API (`rotas_aberturas.py`): `GET /api/aberturas`, `GET /api/aberturas/{id}`, `POST /api/aberturas/{id}/linhas/{n}/vista`, `POST /api/aberturas/{id}/praticar` (`{"linha": n}` opcional), `POST /api/aberturas/revisao` (`{"abertura": id}` opcional), `POST /api/aberturas/sessoes/{n}/lance` | `/revelar` | `/avancar`. `criar_app(pasta_aberturas=...)` para os testes.
- Interface: a tela **Aprender** ganhou as abas "Lições" e "Aberturas". `telas/aberturas.js` (`#/aberturas`): a revisão do dia com "Revisar agora", as aberturas de brancas e de pretas com os lances, as estrelas, o andamento ("1 de 7 linhas vistas · 1 praticada · 2 posições dominadas"), o selo "N para revisar" e os botões Aprender/Praticar. `telas/abertura.js` (`#/abertura`): **Aprender** (seletor de linha com ✓ nas vistas, o plano da abertura no começo, ◀ ▶ e ← → Home End, cada lance com "Seu lance"/"O adversário" e a ideia, "lance fraco" nos duvidosos, "Praticar esta linha" e, no fim, "Jogar a partir daqui"), **Praticar** (tabuleiro na cor do repertório; certo: a ideia do seu lance, a situação na revisão e a resposta animada com a ideia dela; errado: a peça volta, o retorno pronto ou "não é o lance do repertório", o lance esperado com a seta verde e a ideia; "Não lembro"; no fim: o resumo, os lances, as estrelas, "Praticar outra linha" e "Jogar a partir daqui") e **Revisão** ("Qual é o lance do repertório nesta posição?", "Lembrou! Ela volta em 3 dias (14/11)", "Próxima posição", o fim com a próxima revisão). `js/aberturas-comum.js` (textos sem DOM). Cartão "Aprender" do menu: "Lições passo a passo e o treino de aberturas". Versão 0.11.0.
- Testes: 345 no total (34 novos): `test_aberturas.py` (carga e normalização, cada tipo de problema do conteúdo — lance ilegal, ideia faltando ou sobrando, linha que termina no adversário, linha curta, linha que é começo de outra, duvidoso no lance do jogador, dois lances na mesma posição, a mesma posição por transposição com explicações diferentes, `em_vez_de` inválido —, intervalos, estrelas, Aprender, Praticar sem errar, saindo da linha e com "Não lembro", pretas, sorteio pela menos praticada, três estrelas, revisão 1→3→7→14→dominada com a data adiantada, errar na revisão, acertar antes da data, posição que saiu do repertório, progresso no banco e a API, inclusive praticar todas as 31 linhas do conteúdo real e o "Jogar a partir daqui"), `test_aberturas_conteudo.py` (as quatro aberturas do roadmap, explicações curtas, retornos prontos conferidos, e cada lance conferido com o Stockfish), a migração 5 em `test_banco.py` e `testes/js/aberturas.test.mjs`.

**Conteúdo conferido com o Stockfish:** cada linha candidata foi analisada antes de entrar (perda de win% de cada lance, profundidade 14). Saíram ou mudaram: 3...h6 4.d4 Cxd4?! e 4...Bc5?? (o adversário perdia material; ficou 4...Cf6), 4...d6 5.d4 exd4 6.cxd4 Bb4+ e Bb6 com h3 (perdas de 4 a 5 pontos), 3.Bc4 Cd4 4.Cxe5?? (vira só retorno pronto), 2.Bc4 Cf6 3.d3 Cc6 (a linha ficou, as pretas perdem pouco), Bg5 Bh4 g5 (Bh4 perdia 4 pontos para as brancas; ficou Bxf6). Nenhuma linha termina com o jogador pior que −80 cp (o limite do teste); as de pretas terminam perto da igualdade.

**Teste de verdade (app aberto pelo atalho, 0.11.0, migração 5 aplicada ao abrir):** aba Aberturas com as 4 aberturas. **Italiana / Aprender**: a linha principal lance a lance com ← → e End (o plano no começo, "3. Bc4 — A Italiana. O bispo vai…"), a linha ficou com ✓ ("1 de 7 vistas"). **Italiana / Praticar** (linha principal): e4, Cf3 certos (as respostas animadas com a ideia), Bb5 fora do repertório → o bispo voltou, "Bb5 é a Ruy López (Espanhola)…" e a seta verde em Bc4; Bc4, c3, d3 e o roque arrastando o rei; "Não lembro" no lance 7 (seta para Te1); Te1, Bb3, h3 → "Linha completa, com 2 erros", "9 posições voltam amanhã". **Jogar a partir daqui** (nível 3, Treino) abriu a partida nº 42 na posição do fim da linha e o computador respondeu 9...Be6 (desisti dela pela API). **GDR / Aprender** com o tabuleiro girado ("2… e6 — O Gambito da Dama Recusado…"). **1...e5 / Praticar** (tentativa de mate pastor): ...Cf6 fora do repertório → "Cf6 ataca a dama, mas entrega o peão de e5 com xeque…" e a seta em ...Cc6; terminou com 1 erro. **Repetição**: recuei as datas um dia no banco; a lista mostrou "13 posições para revisar hoje" e "9 para revisar" na Italiana; Revisar agora: e4 → "Lembrou! Ela volta em 3 dias (14/11)"; Bc4 no lugar de Cf3 → o esperado com a seta, depois Cf3 ("Agora sim"); o resto pela API (todas para 14/11) e a última (…Cf6) pela tela → "Revisão terminada, sem nenhum erro! A próxima revisão é amanhã". Fechei a janela e abri de novo pelo atalho: a lista voltou igual ("1 de 7 linhas vistas · 1 praticada", "1 de 9 linhas vistas · 1 praticada", revisão amanhã). A aba Lições continua igual, e o Praticar do Londres sem escolher a linha sorteou uma.
- Ajustes feitos no teste: a lista de linhas no Aprender empurrava os botões ◀ ▶ para fora da tela (virou um seletor, com a navegação logo abaixo); a barra de status aparecia vazia; o retorno pronto repetia o lance ("Bb5: Bb5 é…"); "1 praticadas".

**Decisões:** registradas na seção 4 (formato do repertório, treino, repetição espaçada por posição, estrelas, entrada como aba do Aprender, "Jogar a partir daqui", conteúdo).

**Problemas conhecidos:**
- As sessões de Praticar e Revisão vivem na memória: fechar o app no meio de uma linha perde a linha (as posições já respondidas ficam gravadas).
- O computador da tela de Partida continua usando o seu próprio livro (`livro.py`), que não é o repertório: numa partida normal ele pode sair das linhas treinadas.
- O tabuleiro não aceita promoção com escolha de peça no treino de aberturas (promove a dama); numa abertura isso não acontece.
- Com o painel do navegador interno oculto, as capturas às vezes mostram o tabuleiro numa posição antiga (a tela estava certa; conferido com uma segunda captura).
- O teste deixou progresso no `dados/xadrez.db`: Italiana (linha principal vista e praticada; 9 posições, uma para 12/11 e as outras para 14/11), 1...e5 (linha do mate pastor praticada; 4 posições para 14/11), uma posição do Londres (d4) para 12/11, e a partida nº 42 (desistida, a partir de uma posição).

**Como testar:**
1. Abrir pelo atalho → **Aprender** → aba **Aberturas**. Abertura Italiana → **Aprender**: ← → pela linha, End até o fim (a linha ganha ✓), trocar de linha no seletor.
2. **Praticar** (ou "Praticar esta linha"): jogar um lance fora do repertório (ex.: Bb5 no 3º lance) e ver a explicação e a seta; "Não lembro"; terminar a linha → "Jogar a partir daqui".
3. Uma abertura de pretas (1...e5 ou GDR): o tabuleiro gira e o computador começa.
4. Revisão sem esperar: `UPDATE aberturas_posicoes SET proxima_revisao = date(proxima_revisao, '-1 day')` no `dados/xadrez.db` → a lista mostra as posições para revisar → **Revisar agora**.
5. `.venv\Scripts\python.exe -m pytest` → 345 passam (cerca de 5 min).

### 2026-11-11 — Subfase 4.4: Treino de finais
**Feito:**
- Conteúdo (`app/conteudo/finais/`): `lista.json` + 8 finais em 3 grupos, 33 posições, cada final com a técnica explicada, 2 ou 3 frases de dica, o objetivo, o limite e as lições de pré-requisito:
  - **Mates básicos:** Rei e dama contra rei (mate em até 30, 5 posições, uma de pretas); Rei e torre contra rei (até 50, a regra dos 50 lances; 4 posições, uma de pretas); Duas torres, a escada (até 20, 3 posições).
  - **Rei e peão:** vencer (promover em até 30; 4 posições, uma de pretas); Oposição (promover em até 30; 4 posições em que **só um lance vence**); empatar (segurar 15 lances; 5 posições em que só 1 ou 2 lances seguram, uma de brancas).
  - **Torre e peão (introdução):** Lucena, a ponte (promover em até 20; 4 posições); Philidor, a terceira fileira (segurar 12 lances; 4 posições).
- `app/servidor/finais.py` (lê e valida), `progresso_finais.py` (tabela `finais_progresso` da migração 1, sem migração nova), `treino_finais.py` (sorteio, sessão, lance com a resposta e a avaliação do Stockfish, dica em degraus, gravação do resultado) e `rotas_finais.py`. API: `GET /api/finais`, `POST /api/finais/{id}/abrir` (`{"mesma_de": sessão}` = tentar de novo a mesma posição; `{"anterior": sessão}` = outra posição), `POST /api/finais/sessoes/{n}/lance` | `/dica`. `criar_app(pasta_finais=...)` para os testes.
- `treino_licoes.py`: `depois_do_jogador`/`depois_do_adversario` ganharam o objetivo `empatar` e o parâmetro `avaliacao` (ver seção 4). Nas lições nada muda, a não ser duas mensagens melhores: ficar sem material depois de uma captura diz qual peça foi capturada ("O computador capturou a dama: …"), e no "promover" o peão capturado com material de sobra para vencer também vale (só com a avaliação, ou seja, nos finais).
- Interface: terceira aba **Finais** no Aprender (`telas/finais.js`): os grupos, cada final com o objetivo, quantas posições, as estrelas e o andamento ("1 de 3 sucessos seguidos para dominar", "Dominado ✓"), e o total de dominados. Tela de treino `#/final?id=…` (`telas/final.js`): o objetivo com a contagem de lances, a posição sorteada e a cor, "A técnica" (aberta nas primeiras vezes) com os links das lições de pré-requisito, os lances em português, a resposta do computador animada, a promoção com escolha da peça, "Dica: a técnica" que vira "Dica: seta do computador", e no fim o resultado (estrelas, a sequência, "dominado!", ou o que deu errado) com "Tentar de novo" e "Outra posição" (Enter repete o mais indicado). `js/finais-comum.js` (textos sem DOM). Cartão do menu: "Lições passo a passo e o treino de aberturas e de finais". Versão 0.12.0.
- `ferramentas/medir_finais.py`: joga as posições com o Stockfish no lugar do jogador, pelo juiz de verdade, para medir os limites.
- Testes: 388 no total (43 novos): `test_finais.py` (carga e cada tipo de problema do conteúdo; os objetivos `empatar`/`promover`/`mate` com e sem a avaliação; estrelas e "dominado", com a seta zerando a sequência; sorteio sem repetir; mate, afogamento, limite, recomeçar no meio, dica em degraus, empatar, sem o Stockfish, conteúdo quebrado; a API com conteúdo pequeno e com o real; e um teste com o Stockfish de verdade: dama pendurada e rei que sai da frente do peão), `test_finais_conteudo.py` (os 8 finais do roadmap, a técnica na explicação, sem asterisco solto, as duas cores, cada posição conferida com o Stockfish e a primeira de cada final jogada até o fim pelo `TreinoFinais`) e `testes/js/finais.test.mjs`. Os testes de conteúdo com o Stockfish ganharam a marca `lento`. Na primeira rodada da suíte inteira, o teste que joga até o fim pediu folga também no mate de torre (o Stockfish com 0,2 s levou 40 dos 50 lances, sem enxergar o mate); a folga de 70% ficou só no "promover", e a distância do mate continua conferida no outro teste.

**Conteúdo conferido com o Stockfish:** as posições de rei e peão saíram de uma busca em todas as posições de peão em d2 com os reis por perto (as que têm 1 ou 2 lances que vencem ou que seguram). Mate mais rápido (profundidade 24): dama 8 a 10 lances; duas torres 4 a 7; a de torre com as pretas, 17 (nas outras de torre o Stockfish só vê "ganha", +700). Jogando até o fim (o Stockfish com 0,3 s no lugar do jogador): dama 7 a 10 lances (limite 30), torre 12 a 20, e 37 na de pretas (50), duas torres 4 a 10 (20), rei e peão 8 a 15 (30), oposição 11 a 19 (30), Lucena 2 a 13 (20), e os empates seguraram os 15 e os 12 lances em todas as posições. Ajustes que isso trouxe: o limite de rei e peão e da oposição passou de 20 para 30 (uma posição levou 19); a avaliação deixou de valer no `mate` (rei e torre contra rei "escapava" no 46º lance, pela regra dos 50); na Lucena, a torre adversária se entregando pelo peão passou a valer (o juiz marcava "Seu peão foi capturado"). Com um jogador mais fraco (profundidade 10), o mate de dama não saía em 30 lances em 3 de 5 posições: o Stockfish raso não enxerga o mate e fica rodando; o limite é para uma pessoa com a técnica, e o teste confere a distância do mate.

**Teste de verdade (app aberto pelo atalho; o código novo carregou ao reabrir):** aba Finais com os 8 finais. **Rei e dama** (posição 2): a dica da técnica e o mate em 7 lances (Dh5+ … De8#) → ★★☆ "1 de 3 sucessos seguidos". **Outra posição** (a de pretas): De4+?? de propósito → "O computador jogou Rxe4. Empate…" e "Não foi desta vez" (depois de reabrir, a mesma falha pela API já diz "O computador capturou a dama: …"). **Rei e torre** (a de pretas, mate em 17): mate em 14 lances, com o lance de espera (Ta7) e Ta8# → ★★☆. **Rei e peão** (só Rc5 vence): d4?? de propósito → "A vitória escapou: … virou empate". Fechei a janela e abri de novo pelo atalho: a lista voltou igual (dama ★★, torre ★★ "1 de 3", rei e peão "1 tentativa"). Na mesma posição: as três frases da técnica e a seta (Rc5), depois Rd5, Re6, d4, d5, Rd6, Rc7, d6, d7 e d8 com a janela de promoção (Dama) → "Promoveu!" ★☆☆, "com a seta: não conta para o dominado". **Duas torres** pela API: 3 sucessos seguidos → "Final dominado!", e a lista mostrou o selo "dominado", ★★★ e "1 de 8 finais dominados". **Rei contra rei e peão:** Rd5 (oposição) e depois Re6?? → "Com esse lance a posição ficou perdida".
- Ajustes feitos no teste: com "A técnica" aberta, o resultado ficava abaixo da dobra (agora ela fecha no fim da tentativa e o resultado rola para a vista); um `*não*` aparecia com os asteriscos (corrigido e coberto por teste); a lista de lances mostrava "1. …" vazio antes do primeiro lance; o tabuleiro mostrava a posição inicial enquanto carregava; a primeira falha dizia "a sequência voltou a zero" sem haver sequência.

**Decisões:** registradas na seção 4 (formato dos finais, treino, objetivos com a avaliação, progresso, entrada como terceira aba, testes lentos).

**Problemas conhecidos:**
- A tentativa vive na memória: fechar o app no meio perde a tentativa (não conta como falha). Abrir a tela (ou recarregar) já conta uma tentativa.
- Os limiares da avaliação (−200, +30, +300) foram medidos com o Stockfish 19; outra versão pode pedir outros números (os testes de conteúdo acusam).
- Na Philidor, o "segurar 12 lances" não obriga a ver a segunda parte da técnica (os xeques por trás) se o computador não avançar o peão.
- A promoção dentro do treino foi testada à mão só com a dama (o mesmo componente da partida).
- O teste deixou progresso no `dados/xadrez.db`: dama ★★ (vencido), torre ★★ (1 de 3), duas torres dominado, rei e peão ★ (vencido com a seta), rei contra rei e peão tentado.

**Como testar:**
1. Abrir pelo atalho → **Aprender** → aba **Finais**: 3 grupos, 8 finais.
2. **Rei e dama contra rei** → dar o mate (a dica primeiro mostra a técnica). **Outra posição** → entregar a dama de propósito: o computador captura e a tela explica.
3. **Rei e peão contra rei: vencer** → empurrar o peão cedo ("a vitória escapou") → **Tentar de novo** → as dicas até a seta → promover.
4. **Rei contra rei e peão: empatar** → sair da frente do peão ("a posição ficou perdida"); ficar na frente e usar a oposição até o fim dos 15 lances.
5. Fazer 3 vezes seguidas qualquer final sem a seta: ele fica **dominado** (★★★). Fechar e reabrir: o progresso continua.
6. `.venv\Scripts\python.exe -m pytest` → 388 passam (cerca de 10 min); `-m "not lento"` pula os 9 testes de conteúdo com o Stockfish (379 em ~2,5 min).
7. `.venv\Scripts\python.exe ferramentas\medir_finais.py` para medir os limites de um final novo.

### 2026-11-21 — Subfase 5.1: IA de explicações
**Feito:**
- `app/servidor/ia.py`: provedores (Groq, OpenRouter, NVIDIA), configuração (`normalizar`, `publico` sem a chave, `aplicar_mudancas`, `validar_chave`), `ClienteIA` (um cliente no formato OpenAI com fallback e mensagens amigáveis por motivo, com o artigo certo: "A NVIDIA recusou a chave…") e `testar` ("Testar conexão").
- `app/servidor/conferidor.py`: lances citados (português/inglês) × lances dos dados e lances legais; divisão em frases que não corta em "5. Cf3"; `limpar` tira as frases com lance inventado.
- `app/servidor/explicacoes_ia.py`: os DADOS de um lance e do resumo da partida, o prompt de sistema, a chave do cache, `ExplicacoesIA` (`guardadas`, `explicar`, `resumir`) e o `resumo_automatico` (sem IA).
- Banco: **migração 6** (`analises_partidas.resumo_ia`). `analise.gravar` preserva `explicacao_ia` e `resumo_ia` no "Analisar de novo" (pendência 5.1 resolvida).
- `config.py`: seção `ia` no padrão, `TRAVA` e `atualizar_config`. `logs.py`: `httpx`/`httpcore` só em WARNING. `main.py`: rotas novas (`rotas_config.py`, `rotas_ia.py`), `criar_app(transporte_ia=...)` e o aviso de pedido inválido sem o valor recebido.
- Interface: tela **Configurações** (`telas/configuracoes.js`, cartão do menu ativo), "✦ Explicar com IA" e "Resumo da partida" na revisão (`telas/revisar.js`), `js/ia-comum.js` (textos sem DOM) e o CSS. Versão 0.13.0.
- Testes: 424 no total (36 novos): `test_ia.py` (configuração e chave mascarada; o formato do pedido; fallback com 500, 429, demora, sem rede, 401, resposta vazia/ilegível; ordem e provedor sem chave; todos falham; sem nenhuma chave; `<think>`; resposta recusada; "Testar conexão"; conferidor em português/inglês, "R" rei/torre, casas, roque, promoção, frases e listas; os DADOS do prompt; explicar e guardar; lance inventado tirado com aviso; resposta cheia de lances inventados indo ao próximo; todos falham → frase automática; IA desligada não pede nada; "Analisar de novo" preservando e invalidando; resumo com IA e automático; a API inteira com a chave conferida no log com DEBUG e em todas as respostas), a migração 6 em `test_banco.py` e `testes/js/ia.test.mjs`. Tudo sem internet (`httpx.MockTransport` e um motor falso para a análise).

**Teste de verdade (app aberto pelo atalho, migração 6 aplicada ao abrir):** Configurações → "Testar conexão" no Groq com uma chave inventada → "O Groq recusou a chave. Confira se ela foi copiada inteira." (pedido de verdade, HTTP 401); pela API da página, OpenRouter (401) e NVIDIA (403) deram a mesma mensagem, e uma chave com espaço deu "Essa chave não parece certa…". Liguei a IA, salvei a chave inventada do Groq, desci o Groq na ordem (a chave digitada ficou no campo) e mudei a análise (automática desligada, profundidade 14): o selo mostrou "Chave configurada (termina em …0000)" e o `config.json` ficou certo. Fechei a janela e abri pelo atalho: tudo mantido, e o HTML da tela não tinha a chave. Revisão da partida nº 4 → 5.Dg4?? → "Explicar com IA" → "O professor (IA) está escrevendo…" → "A IA não respondeu agora. O Groq recusou a chave… Fica valendo a explicação automática do app. Abrir Configurações", com a frase da 2.3 acima. "Resumo da partida" → modal "O que mais custou nesta partida · Explicação automática do app" com 5.Dg4?? e a mesma mensagem. Com a IA desligada: "A IA está desligada. Você pode ligá-la em Configurações." Uma explicação de exemplo gravada à mão no banco (com a chave dos dados) apareceu no bloco "Professor (IA, Groq)" com o aviso de frase tirada; "Analisar de novo" (Stockfish, profundidade 16) a manteve. Depois apaguei a explicação de exemplo e a chave inventada e voltei a configuração ao que era (IA desligada, análise automática, profundidade 16). O log não tem nenhuma chave nem "Bearer".

**Decisões:** registradas na seção 4 (provedores, cliente e fallback, chaves, regra de ouro no prompt, conferidor, cache, explicações na revisão, Configurações). A IA começa **desligada**; "Explicar com IA" também vale para lances bons (explica a ideia).

**Problemas conhecidos:**
- **Nenhuma explicação de verdade foi gerada por um modelo**: o usuário ainda não colou uma chave (e as chaves nunca passam pelo chat). A qualidade do texto, o tempo de resposta e o quanto o conferidor corta precisam ser vistos com o uso. Ao colar a primeira chave: "Testar conexão", depois "Explicar com IA" em alguns lances e o "Resumo da partida".
- O conferidor não confere casas sozinhas depois de preposições ("para e5"): uma casa inventada nesse formato passa. Também não confere afirmações sem lance ("o cavalo está preso").
- O tempo limite é por provedor (timeout de leitura): com os três demorando, a espera pode chegar a 3 × o tempo escolhido.
- Dois cliques seguidos em lances diferentes fazem dois pedidos ao mesmo tempo (cada um no seu lance); não há fila.
- O `resumo_ia` e `explicacao_ia` que deixaram de valer ficam no banco até o jogador pedir de novo (não aparecem).

**Como testar:**
1. Abrir pelo atalho → **Configurações**: colar a chave de um provedor (ex.: console.groq.com/keys), "Testar conexão" → "Conexão com o Groq funcionando". Com uma chave errada: "O Groq recusou a chave…". Ligar "Usar a IA" e "Salvar a IA".
2. Minhas partidas → Revisar uma partida analisada → um lance → "✦ Explicar com IA" (a explicação fica guardada; reabrir a tela não pede de novo). "Resumo da partida".
3. Desligar a internet (ou a IA): a revisão continua com a frase automática e uma mensagem amigável.
4. Análise: desligar "Analisar sozinho…" e trocar a profundidade; fechar e reabrir o app: as escolhas continuam.
5. `.venv\Scripts\python.exe -m pytest` → 424 passam (~6 min na última rodada); `-m "not lento"` → 415 em ~2,5 min.

### 2026-11-21 — Subfase 5.2: IA, chat com o professor
**Feito:**
- `app/servidor/chat_professor.py`: lances citados na pergunta (`citados_na`, `interpretar`, `descrever`, `por_que_ilegal`), a `Calculadora` (MultiPV 3 com o Stockfish do app, teto de tempo, cache), os DADOS (`montar_contexto`, `analisar_citado`), as mensagens (`montar_mensagens`), `parece_chave` e o `ChatProfessor` (revisão com o histórico no banco; treinos sem gravar, recusando exercício em andamento). `rotas_chat.py`: `GET`/`POST /api/partidas/{id}/chat` (`ply`, `pergunta`, `tentativa`) e `POST /api/professor/perguntar` (`tipo`, `fen`, `pergunta`, `sessao` ou `abertura`, `historico`). A resposta é `{ok: true, conversa}` ou `{ok: false, erro, configurar, tentativas}`.
- Banco: **migração 7** (`chat_professor`). `conferidor.achar_lances` (com as palavras que marcam uma casa como parâmetro) e `explicacoes_ia.fatos_do_lance` (os DADOS de um lance, separados de `dados_do_lance` sem mudar o texto: as explicações guardadas continuam valendo).
- Interface: `componentes/chat-professor.js` e `js/chat-comum.js`; aba "💬 Professor" na revisão (`telas/revisar.js`); quadro "💬 Perguntar ao professor" em `telas/puzzle.js`, `licao.js`, `abertura.js` e `final.js`; CSS do chat. Versão 0.14.0.
- Testes: 454 no total (30 novos): `test_chat.py` (lances citados em português e inglês, 10 motivos de lance ilegal, chave na pergunta, os DADOS com os melhores lances e o lance citado legal e ilegal, o modo sem a resposta, posição terminada, pergunta e histórico gravado e relido com a conversa anterior nos pedidos, lance inventado tirado com aviso e resposta ruim indo ao próximo, fallback até a mensagem amigável sem gravar nada, IA desligada/sem chave sem usar nem o motor, "Tentar de novo" com histórico separado, o último lance e o lance "no lugar dele", perguntas recusadas, "Analisar de novo" sem apagar o chat, partida sem análise, sem Stockfish, treinos com exercício em andamento e terminado, a API inteira conferindo a chave no log com DEBUG, nas respostas e no banco, e um teste com o Stockfish de verdade em profundidade 10: Cxe5 na isca 3...Cd4 e Dxf7 ilegal), a migração 7 em `test_banco.py` e `testes/js/chat.test.mjs`. Tudo sem internet.

**Teste de verdade (app aberto pelo atalho, migração 7 aplicada ao abrir, painel em 1224×821):** revisão da partida nº 4 → aba Professor: com a IA desligada, "A IA está desligada. Ligue em Configurações…" com o link, e a aba Revisão, a navegação e os botões continuaram normais; o painel coube na altura (a lista de mensagens rola). Liguei a IA com uma chave inventada do Groq e perguntei "Por que não posso jogar Cxe5? E Dh5?": "O professor está olhando a posição com o computador…", o Stockfish calculou em ~1,5 s, o Groq recusou de verdade (HTTP 401) e a tela mostrou "A IA não respondeu agora. O Groq recusou a chave…" com a pergunta de volta no campo. No Aprender da Italiana, a mesma coisa pelo quadro do treino. Num puzzle em andamento, o quadro disse "Termine o puzzle primeiro…" e o servidor respondeu 409 para a sessão aberta. Duas conversas de exemplo gravadas à mão no banco (revisão e "Tentar de novo" em 5.Dg4??) apareceram nas posições certas, com "Você também perguntou em:", o rótulo "Professor (IA, Groq)", o "Conferido pelo computador: Dg4 (o lance jogado)" e o aviso de frase tirada; no "Tentar de novo" o campo virou "Peça uma pista (sem a resposta)…". Fechei a janela e abri de novo pelo atalho: as conversas voltaram; "Analisar de novo" (Stockfish, profundidade 16) as manteve. Depois apaguei as conversas de exemplo e a chave inventada e desliguei a IA de novo (como estava). O log não tem chave, "Bearer" nem o texto das perguntas.

**Decisões:** registradas na seção 4 (contexto de cada pergunta, lances citados, conferidor e prompt do chat, "Tentar de novo" e exercícios, histórico do chat — os treinos **não** gravam —, painel do chat, chave colada na pergunta).

**Problemas conhecidos:**
- **Nenhuma resposta de verdade foi gerada por um modelo** (o usuário ainda não colou uma chave, e as chaves nunca passam pelo chat): a qualidade das respostas, o tempo e o quanto o conferidor corta precisam ser vistos com o uso.
- No modo sem a resposta, o professor não recebe a solução, mas pode adivinhá-la; só uma solução escrita como lance é cortada.
- Nos treinos a conversa some ao sair da tela; numa lição, o chat fica fechado durante os passos interativos ainda não resolvidos (quiz, exercício, jogar até, puzzle).
- Perguntas longas que citam mais de 3 lances: só os 3 primeiros são conferidos.
- O teste deixou a partida nº 4 reanalisada (mesmos números); a tabela `chat_professor` está vazia.

**Como testar:**
1. Abrir pelo atalho → Configurações: colar uma chave, "Testar conexão", ligar a IA e salvar.
2. Minhas partidas → Revisar uma partida terminada → aba **💬 Professor** → uma sugestão, depois "Por que não posso jogar Cxe5?" (ou outro lance, legal ou não): a resposta vem com "Conferido pelo computador: …". Navegar com ← → (o chat acompanha a posição). "Próximo erro meu" → "Tentar de novo" → aba Professor → "Me dá uma pista?" (sem a resposta).
3. Fechar e reabrir: o histórico volta, com "Você também perguntou em: …".
4. Treinos: num puzzle, o quadro só libera depois de terminar; numa lição, nos passos de texto e nos já resolvidos; na abertura, no Aprender e no fim da linha; no final, depois da tentativa.
5. Com a IA desligada (ou sem internet): mensagem amigável e o resto da tela igual.
6. `.venv\Scripts\python.exe -m pytest` → 454 passam (6 min 19 s na última rodada); `-m "not lento"` pula os 9 testes de conteúdo com o Stockfish.

### 2026-11-22 — Subfase 5.3: Importar partidas do Lichess e do Chess.com
**Feito:**
- Formato real conferido antes do código (22/11/2026), com contas públicas: o NDJSON do Lichess (`id`, `variant`, `speed`, `createdAt`, `lastMoveAt`, `status`, `players.white/black` com `user.name/id` e `rating` ou `aiLevel`, `winner`, `clock`, `initialFen`, `pgn`; 404 `{"error":"Not found"}` para usuário que não existe) e o Chess.com (lista `archives`; cada mês com `games`: `url`, `pgn`, `time_control`, `end_time`, `uuid`, `initial_setup`, `time_class`, `rules`, `white/black` com `username`, `rating` e `result`; 404 `{"code":0,"message":"User … not found."}`, às vezes 502 com HTML).
- `app/servidor/importacao_partidas.py`: leitura de cada partida (`ler_partida_lichess`, `ler_partida_chesscom`, com os motivos de ficar de fora), os pedidos (`Buscador`: NDJSON em streaming, arquivos mensais em série, cancelamento entre partes, mensagens amigáveis), `importar_site` (primeira vez e só as novas, o `desde`, o máximo por clique) e o `ImportadorPartidas` (thread, progresso por site, cancelar, gravar o progresso no `config.json`, avisar as partidas novas para a análise). `rotas_importacao.py` (importar, cancelar, situação, contas, abrir o link).
- Banco: **migração 8**. `partidas.py`: `gravar_importada`, `ids_externos`, `lados`/`lados_da_partida`, `adversario_publico`, `texto_ritmo`, filtro `origem` no `listar`, `obter` das importadas (títulos e textos de fim próprios: "O adversário venceu", "O adversário desistiu."), o PGN original no `/pgn`. `config.py`: seção `importacao`. `main.py`: o importador, a análise das 5 mais recentes e o encerramento.
- Ajustes pendentes da seção 8: `motivos.frase(..., adversario=)` (e a correção "O rei do adversário"), `analise.py` (`_lados`, a frase da tentativa), `explicacoes_ia.py` (`descricao_adversario`, `fatos_do_lance`/`dados_do_lance`/`dados_do_resumo`/`resumo_automatico` com `lados`, `VERSAO_PROMPT` = 2) e `chat_professor.py` (`_descricao_partida`, os lances citados).
- Interface: Configurações (os dois usuários), Minhas partidas (o bloco de importação, filtro por origem, adversário pelo nome e rating, a coluna "Onde"), revisão (cabeçalho com o site, o ritmo, o adversário, "Ver no Lichess", "Você × Adversário", "O adversário…", "Jogar daqui" com o nível da última Nova partida), o cartão do menu e a tela de Partida (manda a importada para a revisão). `js/partidas-comum.js` ganhou os textos sem DOM. Versão 0.15.0.
- Testes: 474 no total (20 novos): `test_importacao.py` (com um transporte HTTP falso no formato real das duas APIs: leitura das partidas do Lichess e do Chess.com, abortada, Chess960, Crazyhouse, sem lances, PGN estragado, posição inválida, PGN com FEN inicial, contra o computador do Lichess, empate por repetição, abandono, diária; importar os dois sites; não duplicar mesmo se o site mandar de novo; importar só as novas (o `since` e os meses do Chess.com); o máximo por clique; 404, 429, 503, sem rede e demora sem insistir; um site fora do ar não para o outro; sem usuário; cancelar no meio da primeira importação; a API de contas, importação, lista, partida, PGN, "Ver no site" e as partidas do app intactas; as frases e os DADOS da IA com "o adversário"; e, com o Stockfish, a análise automática, a revisão, o "Tentar de novo", os DADOS do resumo sem os nomes, o chat e o resumo automático de uma importada), a migração 8 em `test_banco.py` e `testes/js/partidas.test.mjs`. Tudo sem internet.

**Teste de verdade (app aberto pelo atalho, migração 8 aplicada ao abrir, as 43 partidas antigas intactas):** Configurações → "DrNykterstein" (Lichess) e "hikaru" (Chess.com), contas públicas escolhidas pelo usuário → "Salvar os usuários". Minhas partidas → "Importar novas partidas": o progresso apareceu ("Lichess: 10 partidas lidas, 10 novas", "Chess.com: na fila…") e terminou em ~12 s com "Lichess: 50 novas. Chess.com: 50 novas." (143 partidas). Filtro Origem = Chess.com: as 50, com o adversário e o rating ("yosephtaher (3248)", "você: 3394"), "1+0" e o selo do site; Nível e Modo desligados. Só as 5 mais recentes de cada site entraram na fila de análise (a 6ª ficou "nenhuma"). "Importar novas partidas" de novo: "nenhuma nova" nos dois sites, e o total continuou 143. Revisão da partida contra oasenegre (Lichess): "14/10/2026 · Lichess blitz · contra oasenegre (2230) / Você venceu! (desistência) · Ver no Lichess", a tabela "Você 93% × Adversário 67%". Na partida contra ChessArtHouse: "Próximo erro meu" → 13...cxd4?? com "A torre de h5 estava atacada pelo cavalo de g3, que vale menos, e ficou lá: o adversário ganhava material com Cxh5.", "Mate perdido: você 1 · adversário 0"; "Tentar de novo" e Th8 (o pedido da tela) → "melhor"; a aba Professor (IA desligada) com a mensagem de sempre; o "Resumo da partida" automático com "o adversário". "Jogar daqui" numa importada abriu com o nível 1 e o modo Treino (a última Nova partida). Antes, num servidor de ensaio com uma pasta de dados separada, as mesmas telas e a análise de uma partida inteira do Lichess.
- Ajustes feitos no teste: o cabeçalho da revisão das importadas ocupava três linhas (o link foi para a linha do resultado e ficou do tamanho do texto).

**Decisões:** registradas na seção 4 (importar partidas, erros, partidas que ficam de fora, resultado e motivo, banco, análise automática das 5 mais recentes, adversário que é uma pessoa, telas).

**Problemas conhecidos:**
- A primeira importação traz só as 50 mais recentes de cada site; as mais antigas não vêm depois (o `desde` só anda para a frente). Se o usuário pedir, dá para um botão "Trazer partidas mais antigas" (com o `until` do Lichess e os meses anteriores do Chess.com).
- Uma partida por correspondência do Lichess que **começou** antes da última importada e terminou depois não vem (o `since` do Lichess olha a data de criação). Partidas em andamento nunca vêm.
- "Ver no Lichess/Chess.com" foi testado só no teste automático (uma função falsa no lugar do navegador), para não abrir o navegador do usuário no teste.
- O 502 com HTML do Chess.com para usuário inexistente aparece como "fora do ar" (não como "usuário não encontrado").
- O teste deixou no `dados/xadrez.db` 100 partidas importadas de contas públicas (50 de DrNykterstein no Lichess e 50 de hikaru no Chess.com, ids 45 a 144), algumas analisadas, e os dois usuários gravados no `config.json`. Para tirar: apagar os usuários em Configurações e rodar `DELETE FROM partidas WHERE modo = 'importada'` no `dados/xadrez.db` (as análises e o chat saem juntos).

**Como testar:**
1. Abrir pelo atalho → **Configurações** → "Suas partidas no Lichess e no Chess.com": gravar o seu usuário de um dos sites (um nome com espaço é recusado).
2. **Minhas partidas** → "Importar novas partidas": o progresso de cada site e o resumo; "Cancelar" no meio. Filtro "Origem". Importar de novo: "nenhuma nova".
3. Revisar uma importada: o cabeçalho com o site e o adversário, "Analisar partida" (se não foi uma das 5 analisadas sozinhas), "Próximo erro meu", "Tentar de novo", "Ver no Lichess", "Resumo da partida".
4. Sem internet (ou com um usuário que não existe): mensagem amigável e o resto do app igual.
5. `.venv\Scripts\python.exe -m pytest` → 474 passam (5 min 30 s na última rodada); `-m "not lento"` pula os 9 testes de conteúdo com o Stockfish.

### 2026-11-22 — Subfase 5.4: Painel de progresso e plano de estudo
**Feito:**
- `app/servidor/rating_partidas.py`: rating estimado em partidas (Glicko-2 do `glicko2.py`) contra o "Elo aprox." de cada nível (400 a 2300, lido de `adversario.NIVEIS`, desvio fixo 150), refeito das partidas a cada pedido; ficam de fora as importadas, as que começaram de uma posição e as muito curtas (menos de 10 meios-lances sem mate); histórico, resultados contra cada nível e o nível indicado (o mais perto do rating; sem partidas, o 1).
- `app/servidor/progresso.py` (`Progresso`): ratings dos sites (o último de cada site e ritmo), precisão média por semana (do app × importadas, sem as partidas com menos de 15 lances do jogador), erros mais comuns (`agregar_erros`, com as regras de amostra pequena e a frase de destaque), taxa de acerto por tema de puzzle (sem os temas descritivos), lições/aberturas/finais, dias de estudo e o **"O que fazer hoje"** (`plano`: prioridades, uma atividade por grupo, a partida sempre por último). `rotas_progresso.py`: `GET /api/progresso` e `GET /api/progresso/plano`.
- Banco: **migração 9** (`dias_de_estudo` com as datas antigas como ponto de partida, e o índice `(classificacao, partida_id)` em `analises_lances`); `banco.marcar_dia`, chamado por `progresso_licoes` (iniciar, concluir), `progresso_aberturas` (posição, linha vista, linha praticada) e `progresso_finais` (começar, registrar).
- Interface: tela **Progresso** (`telas/progresso.js`, cartão do menu ativo, rota `#/progresso`), `componentes/grafico-linhas.js` (SVG próprio: eixo Y com marcas redondas, linha-guia e caixinha com o mouse ou as setas, séries quebradas nas semanas vazias, rótulos do X conforme a largura), `componentes/plano-estudo.js` (o "O que fazer hoje", também na tela inicial, acima dos cartões), `js/progresso-comum.js` (contas e textos sem DOM) e o CSS (cores das séries conferidas com o validador de paleta: azul e laranja passam nos testes de daltonismo). A Nova partida aceita `#/nova-partida?nivel=N`. Versão 0.16.0.
- Testes: 501 no total (27 novos): `test_progresso.py` (Elo dos níveis, pontos, partidas de fora, subir/descer, o cálculo conferido passo a passo com o `glicko2.py` e os dias parados, nível indicado; agregação dos motivos com "Em 40% das suas capivaradas…", amostra pequena, nada repetido, lance com dois lados do mesmo tipo; lições dos tipos existem; uma atividade por grupo; semana de segunda a domingo; com o app: usuário novo sem e com o puzzles.db, muitos erros de garfo (com e sem o puzzles.db, lição bloqueada e liberada), revisões pendentes de puzzles e de aberturas, posição que saiu do repertório, final em andamento e partida no nível do rating, abertura só depois da lição "Controle o centro", precisão por semana separando app/importadas/curtas/teste/antigas, importadas fora do rating, motivos refeitos na leitura, dias de estudo juntando tudo, temas de puzzle e o desempenho com 300 partidas e 18.000 lances), a migração 9 em `test_banco.py` e `testes/js/progresso.test.mjs`. Tudo sem internet e sem Stockfish.

**Teste de verdade (app aberto pelo atalho, migração 9 aplicada ao abrir):** antes, num servidor de ensaio com uma cópia dos dados, a tela no tamanho da janela (1224×821) e no celular (375 px, sem rolagem horizontal); ajustes feitos: rótulos repetidos no eixo X (vários pontos no mesmo dia), colunas das barras desalinhadas, o ponto "início" (800) no começo do rating, a quantidade de rótulos conforme a largura, um final novo sugerido a um usuário que ainda não fez as lições dele e a abertura sugerida antes das lições de abertura. No app real, um script comparou **cada número do painel com consultas diretas ao `dados/xadrez.db`**: 37 partidas no rating (3 de uma posição e 3 curtas fora), rating 873 (desvio 83, nível indicado 3; contra o nível 1: 3V 1D; nível 2: 15V 1E 4D; nível 3: 3V 2E 8D), puzzles 754 (3), lições 27 de 31 (★ 56), finais 1 dominado (★ 8), aberturas 0 com ★★★ e 14 posições treinadas, todas vencidas, 50 partidas analisadas (10 importadas), 203 erros e capivaradas do jogador (23 "deixou peça pendurada", conferido lance a lance), os ratings dos sites (Chess.com bullet 3394 em 50; Lichess bullet 3254 em 45 e blitz 3177 em 5) e a taxa de cada tema: tudo igual. O "O que fazer hoje" (na tela inicial e no painel): "Faça 10 puzzles de Peça pendurada" (31 dos 203 erros) abriu `#/puzzle?modo=tema&tema=hangingPiece` com um puzzle do tema; "Revise 14 posições de abertura" abriu a revisão ("Posição 1 de 14"); "Jogue uma partida contra o nível 3 (Aprendiz)" abriu a Nova partida com o nível 3 marcado. Depois de um puzzle novo feito pela API (ver solução), o painel mostrou "1 dia, contando hoje", o rating de puzzles 669?, 4 puzzles novos, "Peça pendurada 0 de 1" e 6 dias de estudo no total. Tempo do painel no app real: ~12 ms por pedido (31 ms no primeiro depois de aberto); sem erros no console.

**Decisões:** registradas na seção 4 (rating de partidas, importadas no rating, precisão por semana, erros mais comuns, "O que fazer hoje", dias de estudo, painel de progresso). Resumo: o rating é refeito das partidas (sem tabela nova); as importadas não entram nele (o rating de cada site aparece à parte), mas entram nos erros e na precisão; Treino e Livre contam; partidas de uma posição e muito curtas, não. Sem IA no plano.

**Problemas conhecidos:**
- No banco de teste, as partidas do app foram em boa parte geradas pelos testes das subfases anteriores (e as importadas são de contas públicas): os números mostram que o painel funciona, não a força do usuário.
- Uma atividade por grupo: com um ponto fraco de puzzles, a revisão de puzzles errados fica de fora do plano (seção 8).
- A maioria dos erros não tem motivo tático (148 de 203), então as porcentagens dos "erros mais comuns" são pequenas.
- O gráfico de rating usa um ponto por partida/puzzle (não uma escala de tempo): dias com muitas partidas ocupam mais espaço.
- O teste deixou no `dados/xadrez.db` a migração 9 e um puzzle novo (SeRUK): rating de puzzles 669, sequência de 1 dia (22/11).

**Como testar:**
1. Abrir pelo atalho: a tela inicial mostra o "O que fazer hoje" acima dos cartões; cada botão leva ao treino (puzzles do tema, revisão, lição, final, Nova partida com o nível marcado).
2. Menu → **Progresso**: os placares, os gráficos (passar o mouse ou focar e usar ← →), "Ver os números", os resultados contra cada nível, o rating nos sites, o acerto por tema e os erros mais comuns.
3. Fazer um puzzle, uma lição ou uma partida e voltar ao Progresso: os números e a sequência de dias mudam.
4. Usuário novo: com uma pasta de dados vazia, o plano é "Comece pela lição O valor das peças", "Baixe os puzzles" (ou puzzles do nível) e "nível 1".
5. `.venv\Scripts\python.exe -m pytest` → 501 passam (5 min 55 s na última rodada); `-m "not lento"` pula os 9 testes de conteúdo com o Stockfish.

### 2026-11-22 — Subfase 6.1: Polimento (backup, desempenho, guia de uso, revisão geral)
**Feito:**
- **Backup** (`app/servidor/backup.py`, `rotas_backup.py`): .zip por backup em `dados/backups/` com o `xadrez.db` copiado pela API de backup do SQLite (sem WAL, conferido com `integrity_check`), o `config.json` (com as chaves de IA), `backup.json` e um `LEIA-ME.txt`. Diário (um por dia, numa thread ao abrir e de hora em hora), "Fazer backup agora", "antes de restaurar" e "antes de atualizar o banco"; 7 diários + 7 outros. **Restaurar** com o app fechado: `restaurar_backup.bat` → `ferramentas/restaurar_backup.py` (lista numerada, confirmação "S", backup do estado atual antes, trava do app). Configurações ganhou o bloco **Backups** (o último, a lista, "Fazer backup agora", "Abrir a pasta dos backups" e como restaurar). API: `GET`/`POST /api/backups`, `POST /api/backups/abrir-pasta`. Decisões na seção 4.
- **Tamanho das letras**: `config.json` → `interface.fonte` (pequena 14 / normal 16 / grande 18 / muito grande 20 px), `GET`/`POST /api/config/interface`; `app.js` aplica antes da primeira tela; bloco "Tamanho das letras" no topo de Configurações (muda na hora). Com "Muito grande", o painel da revisão sobrepunha a navegação: a aba "Revisão" passou a rolar sozinha (`overflow-y: auto`). Conferido com um detector de sobreposição em 18 telas no tamanho da janela (1224×821): nenhuma sobreposição nem rolagem horizontal.
- **Desempenho**: medido (seção 4); nada mudado, sem migração 10. Log novo do tempo de abertura (`instancia.inicio_do_processo`, `janela.registrar_tempo_de_abertura`).
- **Textos e acessibilidade**: um script leu todos os textos das telas (JS e mensagens do servidor) procurando palavras sem acento (só achou identificadores e imperativos como "Pratique"/"Analise"), termos e mensagens técnicas. Mudou: "rating" explicado na Nova partida e no Progresso ("a pontuação de força…"), "Elo aprox."/"(Elo ~700)" viraram "rating aproximado"/"(rating ~700)" (as telas usavam os dois), as mensagens genéricas do `api.js` sem código HTTP nem caminho, "automático (diário)" virou "diário automático", e o cartão de Configurações do menu cita o tamanho das letras e os backups. Contraste conferido pelo WCAG: o laranja dos erros, o âmbar das imprecisões e o dourado das estrelas ficaram mais escuros (seção 4). Atalho novo: **Enter no fim do puzzle = Próximo puzzle** (as lições e os finais já tinham o Enter). Os atalhos estão no guia.
- **`LEIA-ME.md`** (raiz, para o usuário): abrir, reinstalar, onde ficam os dados, backups e como restaurar, cada parte do app (com a tabela das marcas `?!` `?` `??` e a notação R D T B C), IA (os sites das chaves gratuitas; as chaves ficam só no `config.json` e **o backup leva as chaves**), importar partidas, atalhos de teclado, tamanho das letras, glossário (rating, nível, capivarada, precisão, puzzle), quando algo dá errado e limitações.
- Versão **1.0.0**. Testes: 518 no total (17 novos): `test_backup.py` (cria com o conteúdo certo e sem WAL, sem banco, **cópia consistente com WAL e uma thread gravando em pares** — copiar o arquivo perdia as gravações que estavam só no `-wal` —, um diário por dia, mantém 7 de cada grupo sem tocar em outros arquivos, restaurar e voltar atrás, restaurar com um `-wal` velho ao lado, recusar zip estragado/sem banco/de versão mais nova sem mexer em nada, backup antigo migrado ao abrir, backup antes de atualizar, a ferramenta com a trava ocupada e com as respostas digitadas, a API com o diário feito pela thread), a fonte em `test_config.py` (padrão, valor desconhecido, API e gravação no `config.json`) e `testes/js/config.test.mjs`.

**Teste de verdade (app aberto pelo atalho da área de trabalho, 1.0.0):** a primeira abertura fez o `diario-2026-11-22.zip` (399 KB) 130 ms depois do servidor subir, antes da janela aparecer. Configurações: "Muito grande" aplicou na hora e ficou no `config.json`; "Fazer backup agora" criou o `manual-…zip` e a lista mostrou os três. Rodada pela interface (painel do navegador em 1224×821): **partida** nº 146 no nível 1 (Treino) com e4, Bc4, Dh5, exd5 e Dxf7+ (sem aviso de "entrega peça": o Stockfish confirmou que Dxf7+ era o melhor lance, +4,8, por causa de d6+ descoberto), Dxf8 e desistência pelo modal → "O computador venceu" → **Revisar** com a análise automática pronta (Dc7?? capivarada, "Partida curta…", Próximo erro meu → 3.Dh5? com a linha do computador, ← no teclado); **puzzle** do nível (garfo ...Cxf3+ e ...Cxe5, 669 → 719) e **Enter** abriu o seguinte; **lição** Colunas abertas, passo 1 → 2 com Enter; **abertura** Sistema Londres no Aprender até o fim com End (linha ✓); **final** Rei e dama: as duas frases da técnica pela Dica e Dh6 → o computador respondeu Re7; **importar** pelo botão de Minhas partidas: pedidos de verdade aos dois sites, "nenhuma nova" e 145 partidas (sem duplicar); **Progresso** e **"O que fazer hoje"** (na tela inicial e no painel) coerentes com os dados. **Fechar e abrir** pelo atalho: tudo continuou (partida 146, rating de puzzles 719, letra normal) e nenhum segundo diário no mesmo dia. **Restauração de verdade** numa pasta separada com um backup dos dados reais: restaurar numa pasta vazia deu as mesmas contagens de todas as tabelas; depois de apagar 100 partidas e as lições, "n" na confirmação não mudou nada e "S" voltou tudo, guardando o `antes-de-restaurar`; o servidor abriu a pasta restaurada com as 144 partidas.
- **Dados de teste apagados (pedido do usuário):** com o app fechado, backup `dados/backups/manual-2026-11-22-115113.zip` (com tudo) e depois apagadas todas as linhas de `partidas` (145, com as análises e o chat), `analises_partidas`, `ratings`, `historico_ratings`, `puzzles_progresso`, `puzzles_tentativas`, `licoes_progresso`, `aberturas_progresso`, `aberturas_posicoes`, `aberturas_linhas`, `finais_progresso` e `dias_de_estudo` (as partidas voltam a começar no nº 1; `VACUUM`; `integrity_check` ok; o esquema continua na versão 9). No `config.json`: os usuários DrNykterstein/hikaru e o andamento da importação foram zerados e a "última escolha" da Nova partida voltou ao padrão (nível 1, brancas, Treino); ficaram o tamanho das letras (normal), a análise, a IA (desligada, sem chaves) e o tamanho da janela. O `puzzles.db` ficou. Ao abrir de novo, a tela inicial mostrou o plano de usuário novo ("Comece pela lição O valor das peças", puzzles com 800?, nível 1).

**Decisões:** registradas na seção 4 (backups, restaurar, tamanho das letras, contraste, mensagens de erro, desempenho). Restaurar fica **fora do app** (com o app fechado nada está aberto); o backup separa os diários dos manuais.

**Lista final de bugs e limitações conhecidas** (juntando o que ainda vale dos Registros anteriores):
- Sessões na memória: fechar o app no meio de uma lição recomeça a lição; no meio de um puzzle sem erro, de uma linha de abertura (Praticar/Revisão) ou de um final, perde só aquela tentativa. Abrir (ou recarregar) a tela do final já conta uma tentativa.
- Nos treinos, a conversa com o professor some ao sair da tela; numa lição, o chat fica fechado nos passos ainda não resolvidos.
- A IA nunca gerou um texto de verdade nos testes (o usuário ainda não colou uma chave): qualidade, tempo e o quanto o conferidor corta precisam ser vistos com o uso. O conferidor não confere casas depois de preposição ("ir para e5") nem frases sem lance; no "sem a resposta" uma pista em palavras passa. Com os três provedores demorando, a espera pode chegar a 3 × o tempo escolhido; dois cliques seguidos fazem dois pedidos.
- Importação: a primeira vez traz só as 50 mais recentes de cada site (as antigas não vêm depois); uma partida por correspondência que começou antes da última importada não vem; o 502 do Chess.com para usuário inexistente aparece como "fora do ar".
- Aviso "esse lance entrega peça": olha só a linha principal do Stockfish (um sacrifício que ele aprova não avisa; uma perda depois de 10 meios-lances também não). Dicas da partida com frases simples.
- Explicações automáticas: o último lance da partida só tem o lado do melhor lance; erros posicionais ficam sem frase; sem detectores de desvio, atração, sobrecarga, xeque perpétuo e raio-X; a maioria dos erros do painel "erros mais comuns" não tem motivo tático (as porcentagens ficam baixas).
- Precisão do Lichess dura em partidas curtas (a revisão avisa; o painel tira da média); "mate permitido" numa posição já perdida conta como imprecisão.
- Rating: os "Elo aproximados" dos níveis são estimativas (a ordem foi medida em duelos, a força contra pessoas não); os primeiros puzzles mexem muito no rating; o gráfico usa um ponto por partida/puzzle, não uma escala de tempo.
- Lições: os puzzles usados nas lições podem voltar numa lição refeita depois de fechar o app; sem o `puzzles.db`, o passo de puzzle mostra a posição inicial (enfeite); a contagem "Lance N de M" do "jogar até" mostra um lance a mais depois de uma falha.
- Aberturas: o computador da tela de Partida usa o próprio livro (`livro.py`), não o repertório; o treino de aberturas promove sempre a dama (não acontece numa abertura).
- Finais: os limiares da avaliação (−200, +30, +300) foram medidos com o Stockfish 19; na Philidor o "segurar 12 lances" pode não mostrar os xeques por trás.
- Relógio: com o app aberto ele corre fora da tela de partida; não há pausa.
- Testes de interface que nunca foram feitos à mão: promoção dentro de um puzzle, de uma lição e do "Tentar de novo"; empate aceito e promoção contra o computador; afogamento, repetição tripla e 50 lances na interface (só a lógica do chess.js e a API); "Ver no Lichess/Chess.com" e "Abrir a pasta dos backups" (só com uma função falsa no teste automático, para não abrir janelas no computador do usuário).
- Fixar o app na barra de tarefas pode fixar o `pythonw.exe` (o atalho não tem o AppUserModelID).
- O painel do navegador interno do Claude (usado só nos testes) às vezes captura a tela atrasada ou ignora cliques quando está oculto; a janela real não tem isso.

**Como testar:**
1. Abrir pelo atalho: em `dados/backups` aparece o `diario-<hoje>.zip` (um por dia). No log (`dados/logs/app.log`), as linhas "Servidor pronto / Janela visível / Janela pronta … s depois de abrir o processo".
2. Configurações → **Tamanho das letras**: "Muito grande" muda todas as telas na hora; fechar e abrir mantém. **Backups**: "Fazer backup agora" e a lista.
3. Fechar o app → `restaurar_backup.bat` → escolher um backup → "S": o estado volta e um `antes-de-restaurar-…zip` fica guardado. Com o app aberto, o script avisa e não faz nada.
4. Ler o `LEIA-ME.md`.
5. Num puzzle terminado, Enter abre o próximo.
6. `.venv\Scripts\python.exe -m pytest` → 518 passam (6 min 16 s na última rodada); `-m "not lento"` pula os 9 testes de conteúdo com o Stockfish.

<!-- Modelo de entrada:
### AAAA-MM-DD — Subfase X.Y: Nome
**Feito:** …
**Decisões:** …
**Problemas conhecidos:** …
**Como testar:** …
-->

---

## 8. Pendências e ideias

- (anotar aqui o que surgir fora do escopo de cada subfase)
- **Fases 7 e 8 (22/11/2026):** várias pendências abaixo viraram itens da seção 5 — sessões dos treinos, conferências à mão, IA com chave de verdade e "Lance N de M" (7.1); AppUserModelID do atalho e o download de 300 MB dos puzzles (7.2, o pacote leva o puzzles.db); botão de restaurar no app e versão nova sem perder dados (7.3); exportar PGN e importar arquivos PGN (8.1). As outras continuam valendo como ideias para pedir depois.
- **Decisões a confirmar com o usuário nas fases novas:** a licença do app (GPL-3 natural, por causa do Stockfish, do chessground e do python-chess — 7.1); Python embutido × PyInstaller × exigir o Python (7.2, depois de medir); perfis (8.3, muda a decisão "usuário único"); o que os perfis compartilham (chaves de IA, preferências).
- **IA (primeiro uso de verdade):** nenhuma explicação nem resposta do chat foi gerada por um modelo de verdade na 5.1 e na 5.2 (sem chave). Quando o usuário colar uma chave pela tela, conferir a qualidade e o tempo das explicações, do resumo e do chat (perguntas com e sem lance citado, e uma no "Tentar de novo" pedindo a resposta) com cada modelo sugerido; se um modelo sugerido sair do ar, o "Testar conexão" diz "não encontrou o modelo" e basta trocar a sugestão em `ia.PROVEDORES`. Se o conferidor cortar demais (ou de menos), ajustar `CASA_DEPOIS_DE` e `PROPORCAO_MINIMA`; se o chat demorar, baixar `PROFUNDIDADE`/`MULTIPV` em `chat_professor.py`.
- **Chat (5.2):** o conferidor só olha lances; uma frase sem lance ("a torre está presa") não é conferida, nem uma casa depois de preposição ("ir para e5"). No modo sem a resposta, o modelo pode adivinhar a solução por conta própria; se ela vier escrita como lance, a frase sai (o lance não está nos DADOS), mas uma dica em palavras ("pense no cavalo") passa. Nos treinos a conversa some ao sair da tela (decisão na seção 4); se o usuário pedir, dá para gravar numa tabela própria (migração 8).
- **Importação (5.3):** a primeira importação traz só as 50 mais recentes de cada site (`PRIMEIRA_VEZ`) e o `desde` só anda para a frente: se o usuário quiser as antigas, um botão "Trazer partidas mais antigas" (o `until` do Lichess e os meses anteriores do Chess.com). Uma partida por correspondência que começou antes da última importada e terminou depois não vem (o `since` do Lichess é pela data de criação). O Chess.com às vezes responde 502 com HTML (Cloudflare) para usuário inexistente: aparece como "fora do ar".
- Ideia (só se o usuário pedir): importar também as partidas em andamento por correspondência quando terminarem; importar automaticamente ao abrir o app; mostrar a abertura (ECO) das importadas; "Ver no site" também na lista.
- Ideia (só se o usuário pedir): botão "Explicar com IA" também no "Tentar de novo", nas lições e nos puzzles; mostrar quanto tempo cada provedor levou.
- **Finais (sessões):** a tentativa vive na memória; fechar o app no meio de uma posição perde só aquela tentativa (não conta nem como falha). Abrir a tela do final já conta uma tentativa (recarregar a página também).
- **Finais (conteúdo):** toda posição nova precisa passar no `test_finais_conteudo.py` (mate que cabe com folga, promoção ganha, empate que se segura e tem um lance que perde; na "Oposição", um só lance que vence) e, de preferência, ser jogada até o fim com `ferramentas/medir_finais.py` (o Stockfish no lugar do jogador, pelo `TreinoFinais`). Nos mates sem peões não use a avaliação do Stockfish para nada além de escolher o lance: ela encolhe com a regra dos 50 lances.
- Ideia (só se o usuário pedir): mais finais (dama contra peão na sétima, torre contra peão, bispo e cavalo — difícil demais para agora —, finais de peões com mais peões, a regra do quadrado como treino); Lucena e Philidor "de verdade" (mais posições, com o rei defensor cortado em outras colunas); mostrar o melhor número de lances de cada final (exigiria a migração 6); "Jogar a partir daqui" contra um nível da 1.2 a partir da posição do final.
- **Aberturas (sessões):** a sessão de Praticar/Revisão vive na memória; fechar o app no meio de uma linha perde só aquela linha (as posições já respondidas ficaram gravadas).
- **Aberturas (conteúdo):** toda linha nova precisa passar no `test_aberturas_conteudo.py` (Stockfish, profundidade 14). Uma posição com o jogador na vez só pode ter **um** lance do repertório: para ensinar uma alternativa, use `em_vez_de` (retorno pronto) em vez de outra linha. O livro do adversário (`livro.py`) não foi mudado; se o usuário quiser que o computador jogue as linhas do repertório nas partidas, dá para alimentar o livro com elas.
- Ideia (só se o usuário pedir): o computador da tela de Partida sair do repertório para o jogador treinar contra lances fora do livro; mais aberturas (Siciliana, Caro-Kann); mostrar na revisão quantas posições faltam por abertura.
- **Lições (passo de puzzle):** a lista de puzzles já usados em lições vive na memória (some ao fechar o app). Se o usuário reclamar de puzzle repetido numa lição refeita, gravar os ids numa tabela (migração). Sem o banco, o tabuleiro do passo mostra a posição inicial: dá para esconder o tabuleiro ou mostrar uma posição do tema.
- **Lições ("jogar até"):** a contagem "Lance N de M" mostra um lance a mais depois de uma falha (aparência; `textoContagem` em `licoes-comum.js`).
- **Lições:** a sessão vive na memória (fechar o app no meio recomeça a lição). Se incomodar, gravar o passo atual em `licoes_progresso` (exigiria a migração 5).
- **Conteúdo das lições:** toda lição nova precisa passar no `test_licoes_conteudo.py` (respostas conferidas com o Stockfish). Exercício que pede um *tipo* de lance ("defenda", "bloqueie", "passe a vez") leva `"conceitual": true`; os outros têm de ter como resposta o melhor lance, sem outro tão bom fora da lista.
- **Testes:** a suíte leva cerca de 10 min, em boa parte por causa dos testes de conteúdo com o Stockfish (`test_licoes_conteudo.py` ~130 s, `test_aberturas_conteudo.py` ~40 s, `test_finais_conteudo.py` ~80 s). Desde a 4.4 eles têm a marca `lento`: `pytest -m "not lento"` pula todos (379 testes em ~2,5 min). Se crescer mais, guardar as avaliações num arquivo de cache por FEN.
- **Rating de puzzles:** se o usuário achar que os primeiros puzzles mexem demais no rating, baixar `RD_INICIAL` (ex.: 250) em `glicko2.py`. Não mudar sem pedir.
- Ideia (só se o usuário pedir): botões "Pular" e "Repetir este puzzle"; gráfico do rating também na tela de puzzles (hoje está no painel de Progresso); dizer quantos lances o puzzle tem.
- **Testes de interface:** promoção dentro de um puzzle (hoje só a conferência no servidor).
- Ideia (só se o usuário pedir): mais detectores (desvio, atração, sobrecarga, xeque perpétuo, raio-X); usar a frase dos motivos também no aviso "esse lance entrega peça" e na dica da tela de Partida (1.3).
- Ideia (só se o usuário pedir): o "Tentar de novo" não guarda nada (acertos e tentativas); o painel de progresso (5.4) não usa. Se um dia for preciso, gravar numa tabela própria (migração).
- Ideia (só se o usuário pedir): botões "Erro anterior" e "Próximo erro do computador" na revisão; promoção no "Tentar de novo" conferida à mão.
- **Precisão em partidas curtas:** a fórmula do Lichess é dura com poucos lances (uma capivarada em 7 lances ≈ 15%). A revisão (2.2) já avisa "Partida curta: um só erro grave derruba bastante a precisão" (menos de 15 lances do jogador); o painel de progresso (5.4) deixa essas partidas fora da média por semana e diz quantas. Não mudar a fórmula sem pedir ao usuário.
- **Aviso de lance (1.3):** calibrar com o uso (limites em `ajudas.py`: `LIMIAR_AVISO`, `QUEDA_MINIMA_CP`, `PLIES_MATERIAL`).
- Ideia (só se o usuário pedir): desfazer também depois de levar mate no modo Treino; botão de pausa nas partidas com relógio.
- **Calibração dos níveis:** os "Elo aproximados" são estimativas (a ordem entre os níveis foi medida por duelos). O painel de progresso (5.4) mostra os resultados contra cada nível e o rating estimado: com partidas de verdade do usuário (as do banco de teste foram geradas nos testes), dá para conferir se o "Elo aprox." de cada nível faz sentido (ex.: alguém de rating ~1000 deveria fazer perto de 50% contra o nível 3). Recalibrar só se o usuário pedir ou achar um nível fácil ou difícil demais; mudar o Elo em `NIVEIS` refaz o rating de partidas na hora (ele não é gravado). Os parâmetros ficam todos em `NIVEIS` (`app/servidor/adversario.py`).
- **Testes de interface:** conferir à mão, contra o computador, a promoção e o empate aceito (hoje cobertos pela API).
- **Testes:** quando o `starlette` exigir, trocar o `httpx` do `TestClient` pelo pacote indicado no aviso (`httpx2`). O `httpx` continua necessário para downloads e IA.
- **Plano de estudo (5.4):** no máximo uma atividade por grupo; quando há um ponto fraco de puzzles, a revisão dos puzzles errados não aparece no "O que fazer hoje" (continua em Puzzles → Revisar erros, com o selo). Se o usuário sentir falta, juntar as duas numa atividade ("Faça 10 puzzles de Garfo; antes, revise os 2 que você errou") ou dar à revisão um grupo próprio. A frase de incentivo com a IA não foi feita (a IA é opcional); se o usuário pedir, só com a IA ligada, a regra de ouro e o conferidor da 5.1.
- **Erros mais comuns (5.4):** no banco de teste, 148 dos 203 erros e capivaradas não têm motivo tático (erros de posição, planos, avaliação): as porcentagens são sobre todos, por isso ficam baixas ("Em 12% das suas capivaradas…"). Se o usuário achar estranho, mostrar também a porcentagem só entre os erros com motivo. Mais detectores na 2.3 (desvio, sobrecarga, raio-X) aumentariam a cobertura (exigiria `motivos.VERSAO` + 1; o painel refaz os motivos sozinho).
- **Dias de estudo (5.4):** a tabela `dias_de_estudo` (migração 9) só conta lições, aberturas e finais a partir de agora; as datas antigas que as tabelas de progresso já tinham perdido (uma lição refeita noutro dia) não voltam. A sequência é a mesma regra da dos puzzles.
- **Desempenho (medido na 6.1):** nada é lento (seção 4). O mais lento é Puzzles "Por tema" (~50 ms: conta os temas no `puzzles.db` a cada pedido); se crescer, guardar a contagem na memória até o próximo download. A abertura leva ~3,2–3,5 s até a página carregar (~1,3 s até o servidor, ~1 s do pywebview/pythonnet); se incomodar, mostrar uma tela de "abrindo…" mais cedo ou importar menos coisas antes de subir o servidor.
- **Atalho:** se o usuário fixar o app na barra de tarefas, o Windows pode fixar o `pythonw.exe`. Dá para resolver gravando o AppUserModelID `Xadrez.App` no atalho (o processo já usa esse ID; o PowerShell precisa do `IPropertyStore` via COM). Não foi feito na 6.1 (ninguém reclamou); fazer se incomodar.
- **Backups (6.1):** restaurar só pelo `restaurar_backup.bat`, com o app fechado. Se o usuário quiser um botão no app, o caminho mais seguro é marcar o backup escolhido e restaurar na próxima abertura (antes de `criar_app`, no `iniciar.pyw`), com a confirmação e o `antes-de-restaurar` que já existem. "Abrir a pasta dos backups" (`os.startfile`) só foi testado com uma função falsa. Os backups ficam no mesmo disco: o LEIA-ME sugere copiar a pasta para um pendrive; uma pasta de destino configurável seria o próximo passo, se o usuário pedir.
- **Tamanho das letras (6.1):** só o texto cresce (as caixas medidas em px ficam iguais). Com "Muito grande" na janela de 1224×821, os painéis rolam em vez de sobrepor; numa tela menor que 1224×821 com "Muito grande", conferir de novo se surgir reclamação.
- **Dados de teste (6.1):** apagados a pedido do usuário; o backup com eles é o `dados/backups/manual-2026-11-22-115113.zip` (sai da pasta depois de 7 backups manuais novos). O `diario-2026-11-22.zip` e o `manual-2026-11-22-113533.zip`/`-114820.zip` também têm os dados de teste e saem sozinhos com o tempo.
- **Testes de interface:** conferir à mão, numa fase futura, afogamento, repetição tripla e regra dos 50 lances na interface (hoje só a lógica do chess.js garante).
- Ideia futura, que só deve ser feita se o usuário pedir: adversário baseado no **Maia** (rede treinada para imitar humanos de cada faixa de rating, usando o lc0). Seria ainda mais humano que o algoritmo da 1.2, mas é mais pesado de instalar.
