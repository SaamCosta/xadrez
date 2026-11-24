# Xadrez — guia de uso

Um app de xadrez para **voltar a jogar e aprender**, que roda só neste computador. Você joga contra o computador,
revisa as partidas com dicas, resolve puzzles, faz lições e treina aberturas e finais. Tudo fica salvo **nesta
pasta** (em `dados\`): nada vai para o navegador nem para a nuvem.

A internet só é usada para a IA (opcional) e para importar as suas partidas do Lichess e do Chess.com. Sem internet,
o resto funciona normalmente. O app não precisa de administrador nem de nada instalado no Windows: o Python, o
Stockfish e os 100 mil puzzles já vêm dentro da pasta.

Este guia tem três partes: **Parte 1 — Para todos** (instalar, a primeira abertura, versão nova, os seus dados, os
backups e o que fazer quando algo dá errado), **Parte 2 — Para quem joga** (cada parte do app, a IA, importar
partidas, atalhos) e **Parte 3 — Para professores** (o Tabuleiro de análise, o modo apresentação, Minhas posições,
as fichas de exercícios para imprimir, as listas de exercícios para os alunos e o PGN). Para o essencial numa página só (dá para imprimir), abra o
**`GUIA-RAPIDO.html`**, nesta pasta.

---

## Parte 1 — Para todos

### Como instalar (recebeu o arquivo Xadrez-<versão>.zip)

1. **Extraia o .zip** numa pasta sua, de preferência **Documentos**: clique com o botão direito no arquivo →
   **Extrair tudo…** → escolha `Documentos` → **Extrair**. Fica uma pasta `Documentos\Xadrez`.
   - **Não** extraia em `Arquivos de Programas` (`C:\Program Files`): lá o app não consegue gravar as suas partidas.
   - Não abra os arquivos de dentro do .zip sem extrair: o app não funciona de dentro do .zip.
2. Na pasta `Xadrez`, dê dois cliques em **`instalar.bat`**. Ele não usa a internet e não pede administrador:
   confere a pasta, prepara os arquivos, confere a janela do app (o *WebView2*, veja abaixo), testa o Stockfish,
   deixa os puzzles prontos e cria o ícone **Xadrez** na área de trabalho. No fim aparece "Pronto!"; aperte uma tecla
   para fechar.
3. Abra o app pelo ícone **Xadrez** da área de trabalho.

**"O Windows protegeu o computador"** (tela azul do SmartScreen) ao abrir o `instalar.bat`: o app não é "assinado"
por uma empresa, por isso o Windows desconfia. Clique em **Mais informações** → **Executar assim mesmo**. Se aparecer
"Aviso de segurança — Não foi possível verificar o fornecedor", clique em **Executar**. Isso só acontece na instalação.

**O antivírus prendeu o `stockfish.exe`** (o `instalar.bat` avisa "o Stockfish não respondeu"): é um engano comum com
programas de xadrez. Abra a **Segurança do Windows** → **Proteção contra vírus e ameaças** → **Histórico de proteção**,
escolha o item do `stockfish.exe` → **Ações** → **Restaurar** (ou "Permitir no dispositivo") e rode o `instalar.bat` de
novo. Em outro antivírus, procure a "quarentena" e restaure o arquivo.

**Falta o WebView2** (o `instalar.bat` avisa): o WebView2 é uma peça grátis da Microsoft que desenha a janela do app
(o Windows 10 e 11 quase sempre já têm). Sem ele o app abre assim mesmo, numa janela do Microsoft Edge. Para a janela
certa, baixe o **"Evergreen Bootstrapper"** em <https://developer.microsoft.com/microsoft-edge/webview2/>, instale
(não precisa de administrador) e abra o app de novo.

Se o ícone sumir, se mudar a pasta `Xadrez` de lugar ou se o app não abrir, rode o `instalar.bat` de novo:
**ele não mexe nos seus dados** (a pasta `dados` fica como está; antes, ele guarda um backup dela).

**Fixar na barra de tarefas:** com o app aberto, clique com o botão direito no ícone dele na barra de tarefas →
**Fixar na barra de tarefas**.

### A primeira abertura (boas-vindas)

Na primeira vez que o app abre, ele faz **três perguntas rápidas**: se você sabe as regras, se já jogou e qual
tamanho de letra fica melhor. Pelas respostas, ele sugere por onde começar:

| Você respondeu | O app sugere |
|---|---|
| Não sabe as regras direito, ou quase nunca jogou | A **trilha de lições**, desde a primeira ("O valor das peças"), e partidas contra o nível 1 |
| Sabe as regras e joga às vezes | Os **puzzles do seu nível**, e partidas contra o nível 2 |
| Joga bastante (em clube, em torneio ou na internet) | Uma **partida contra o nível 4**; depois, o rating de partidas ajusta o nível |

A última tela lembra que a IA e a importação de partidas são **opcionais**. "Pular as perguntas" deixa tudo no
padrão. Para responder de novo: **Configurações → Boas-vindas** (o seu progresso não muda). As respostas ficam no
`config.json`.

### Como abrir

- Dê dois cliques no ícone **Xadrez** da área de trabalho. A janela abre sozinha, sem navegador e sem tela preta.
- Se o app já estiver aberto, o ícone só traz a janela para a frente (o app abre uma vez só).
- Para fechar, feche a janela. Uma partida no meio fica salva e o app pergunta se você quer continuar na próxima vez.

### Versão nova (sem perder nada)

Quando receber um `Xadrez-<versão>.zip` mais novo:

1. **Feche o app.**
2. Extraia o .zip novo **em qualquer pasta** (a pasta Downloads serve): botão direito no arquivo → **Extrair
   tudo…** → **Extrair**.
3. Na pasta `Xadrez` que saiu do .zip novo, dê dois cliques em **`atualizar.bat`**. Ele acha o app instalado pelo
   ícone **Xadrez** da área de trabalho (sem o ícone, pede para você arrastar a pasta do app para a janela), mostra a
   versão instalada e pergunta se pode atualizar: digite **S** e aperte Enter. (Se aparecer a tela azul "O Windows
   protegeu o computador", é como na instalação: **Mais informações** → **Executar assim mesmo**.)
4. Ele guarda um **backup** dos seus dados (`dados\backups\antes-de-atualizar-…zip`), troca os arquivos do app,
   apaga os que saíram nesta versão, confere tudo, recria o ícone e diz **"Pronto!"**.
5. Abra o app pelo ícone: aparece uma vez a janela **"Novidades da versão X"**. As partidas, o progresso e as
   configurações continuam como estavam.
6. A pasta que você extraiu (a da versão nova) já pode ser apagada.

**Outro jeito:** extrair o .zip novo **por cima** da pasta instalada (Extrair tudo → escolha a pasta onde está a
`Xadrez`, por exemplo `Documentos` → **"Substituir os arquivos no destino"**) e depois dar dois cliques no
`instalar.bat`. Ele faz o mesmo backup, apaga os arquivos velhos e confere se o Windows não pulou nenhum arquivo (se
você clicou em "Ignorar" por engano, ele avisa).

Com o app aberto, os dois param sem mexer em nada. **A pasta `dados` nunca é trocada nem apagada.** As novidades de
cada versão também estão em **Configurações → Sobre o app → "Ver as novidades de cada versão"** e no arquivo
`NOVIDADES.md`.

### Perfis: vários jogadores no mesmo computador

Se mais de uma pessoa usa o app neste computador (a família, o computador da sala de aula), cada uma pode ter o
**seu perfil**, com as próprias partidas, o progresso, as posições, as fichas, o tamanho das letras e as contas do
Lichess e do Chess.com.

- **Criar:** na tela inicial, clique em **Perfis** (embaixo dos cartões) e em **"+ Novo perfil"**. Um perfil novo
  começa do zero, com as boas-vindas.
- **Trocar:** com dois perfis ou mais, o app pergunta **"Quem vai jogar?"** ao abrir (o último usado já vem aberto).
  O nome do perfil aberto fica no alto da janela: clique nele para trocar a qualquer hora.
- **Renomear e apagar:** na mesma tela. Só dá para apagar um perfil que não está aberto; antes, o app guarda um
  backup com todos os perfis (`antes-de-apagar-…zip`), e o `restaurar_backup.bat` traz o perfil de volta.
- **O que vale para todos:** as chaves e o modelo da IA (cole uma vez só), o tamanho e a posição da janela e o banco
  de puzzles.
- O nome do perfil fica só neste computador: não vai para a IA nem para o relatório de problema.

Com um perfil só, nada muda: o app abre direto. Quem usava uma versão antes da 1.6.0 ganhou o perfil "Jogador 1"
com tudo o que já tinha (antes de mudar, o app guardou um backup).

### Onde ficam os seus dados

Tudo fica na pasta **`dados`**, dentro da pasta do app:

| Arquivo ou pasta | O que tem |
|---|---|
| `perfis\p1\`, `perfis\p2\`… | Uma pasta por perfil, com o `xadrez.db` (as partidas, as análises, as conversas com o professor, as posições, as fichas e todo o progresso) e o `config.json` do perfil (tamanho das letras, análise, nível da última partida, usuários do Lichess e do Chess.com) |
| `config.json` | O que vale para todos: a lista dos perfis, o tamanho da janela **e as chaves de IA** |
| `puzzles.db` | O banco com 100 mil puzzles do Lichess (vem pronto no pacote; dá para baixar de novo pela tela de Puzzles) |
| `backups\` | As cópias de segurança (veja abaixo) |
| `logs\app.log` | O registro do que o app fez, útil quando algo dá errado |

Não apague nem renomeie a pasta `dados`: sem ela o app começa do zero.

### Backups (cópias de segurança)

- **Sozinho, uma vez por dia**, ao abrir o app, ele guarda uma cópia em `dados\backups` (um arquivo `.zip` com a
  data no nome, como `diario-2026-11-22.zip`). Ficam as **7 últimas**.
- Em **Configurações → Backups**, o botão **"Fazer backup agora"** faz uma cópia na hora (`manual-…zip`; ficam as 7
  últimas feitas por você). O botão "Abrir a pasta dos backups" mostra a pasta no Windows.
- Cada backup leva **todos os perfis** (o `xadrez.db` e o `config.json` de cada um) e o `config.json` de fora.
  **Atenção: ele tem as chaves de IA.** Não envie os backups para ninguém. O `puzzles.db` não entra (é grande e dá
  para baixar de novo).
- Para guardar fora do computador, copie a pasta `dados\backups` (ou só o `.zip` mais novo) para um pendrive.

**Para restaurar um backup:**

1. Feche o app.
2. Dê dois cliques em **`restaurar_backup.bat`**, nesta pasta.
3. Ele mostra a lista dos backups (o mais novo primeiro). Digite o número do que você quer. Com mais de um perfil,
   ele pergunta se é para restaurar **todos** (digite **T**) ou só **um** (o número do perfil; os outros e as chaves
   de IA ficam como estão). Confirme com **S**.
4. Antes de trocar qualquer coisa, ele guarda o estado atual num backup `antes-de-restaurar-…zip` (se mudar de ideia,
   é só restaurar esse).
5. Abra o app pelo ícone.

O app também guarda uma cópia sozinho (`antes-de-atualizar-…zip`) antes de instalar uma versão nova (pelo
`atualizar.bat` ou pelo `instalar.bat`), antes de mudar o formato do banco e antes de apagar um perfil
(`antes-de-apagar-…zip`).

### Quando algo dá errado

- **"Stockfish não encontrado"** no rodapé da tela inicial: rode o `instalar.bat` (se ele disser que o Stockfish
  não respondeu, veja "O antivírus prendeu o `stockfish.exe`" em "Como instalar").
- **A IA não responde**: confira a internet e a chave ("Testar conexão" em Configurações). A revisão continua com a
  explicação automática.
- **A importação falhou**: sem internet, nome de usuário errado ou o site fora do ar; tente mais tarde.
- **O `atualizar.bat` (ou o `instalar.bat`) diz que o app está aberto**: feche a janela do app, espere uns
  segundos e rode de novo. Nada foi mudado.
- **O `instalar.bat` diz que arquivos "faltam ou estão diferentes do pacote"**: o Windows pulou arquivos ao extrair por
  cima. Use o `atualizar.bat` da pasta da versão nova, ou extraia de novo escolhendo "Substituir os arquivos no
  destino".
- **O app não abre**: rode o `instalar.bat`. Se continuar, os detalhes estão em `dados\logs\app.log`.
- **Perdi algo**: restaure um backup (veja "Backups" acima).
- **Lições, finais e aberturas pela metade**: fechar o app no meio não perde nada; ao abrir de novo o mesmo treino,
  ele continua de onde parou ("Recomeçar a lição" começa do zero). Se uma versão nova do app mudou aquela lição ou
  aquele final, ele recomeça do início e avisa (as estrelas e o progresso já ganhos continuam).

#### Mandar um relatório de problema

Se algo deu errado e você quer avisar quem cuida do app:

1. Abra **Configurações** e desça até **"Algo deu errado?"**.
2. Clique em **"Gerar relatório de problema"**. Aparece um arquivo `Xadrez-relatorio-<data>.zip` na sua **área de
   trabalho** ("Mostrar o arquivo" abre a pasta).
3. Mande esse arquivo por e-mail ou mensagem, contando **o que você estava fazendo** e o que apareceu na tela.

O relatório leva os registros do app (`dados\logs`), a versão do app e do banco, a versão do Windows, o tamanho e a
escala da tela, se o Stockfish e a janela (WebView2) respondem e **só as contagens** do banco (quantas partidas, quantas
lições…). Ele **não leva** as suas partidas, o arquivo `config.json`, as chaves de IA nem os seus nomes de usuário do
Lichess e do Chess.com (a pasta do seu usuário do Windows aparece como `%USERPROFILE%`). Se o app nem abre, mande o
arquivo `dados\logs\app.log`.

---

## Parte 2 — Para quem joga

### O que cada parte faz

#### Tela inicial e "O que fazer hoje"

A tela inicial mostra **"O que fazer hoje"**: duas atividades escolhidas pelos seus pontos fracos (por exemplo, "Faça
10 puzzles de Garfo", "Próxima lição: Cravada") e sempre, por último, **uma partida** contra o nível indicado para
você. Cada botão leva direto à atividade. Abaixo ficam os cartões de cada parte do app, inclusive o **Tabuleiro de
análise** e **Minhas posições** (veja a Parte 3: servem para estudar sozinho também).

#### Jogar

Escolha o **nível** (de 1, Iniciante, a 8, Mestre), a cor e o modo:

- **Treino**: com ajudas, que diminuem conforme o nível sobe — o aviso "esse lance entrega peça", as peças suas que
  estão atacadas e sem defesa, a ameaça do último lance do computador, dicas e desfazer. A engrenagem ⚙ liga ou
  desliga cada ajuda só naquela partida.
- **Livre**: sem nenhuma ajuda.

Os níveis baixos **erram como gente** (às vezes não veem uma peça solta). O número ao lado de cada nível é o
**rating** aproximado dele. O relógio é opcional (de 1 a 30 minutos); com relógio, não dá para desfazer.
Cada lance é salvo na hora: fechar o app no meio não perde nada.

#### Minhas partidas e a revisão

A lista de todas as partidas (filtros por resultado, nível, modo e origem; "Importar um arquivo PGN" traz partidas
de um arquivo, veja a Parte 3). **Continuar** volta a uma partida em
andamento; **Revisar** abre a revisão. Quando uma partida termina, o app a **analisa sozinho** em segundo plano (dá
para jogar enquanto isso).

Na revisão, cada lance ganha uma marca:

| Marca | Quer dizer |
|---|---|
| Melhor | O lance que o computador escolheria |
| Bom | Quase tão bom quanto o melhor |
| Imprecisão `?!` | Perdeu um pouco da vantagem |
| Erro `?` | Perdeu bastante |
| Capivarada `??` | Um erro grave: entregou uma peça, permitiu um mate… |

- **Precisão**: de 0 a 100%, o quanto os seus lances ficaram perto dos do computador. Em partidas curtas, um só erro
  derruba bastante a precisão.
- O **gráfico** mostra quem estava melhor em cada momento; clique nele para ir ao lance.
- Setas: **azul** = o lance jogado; **verde** = o melhor lance.
- **Próximo erro meu** pula para os seus erros e capivaradas. **Tentar de novo** deixa você procurar um lance melhor
  antes de ver a resposta. **Jogar daqui** começa uma partida nova a partir da posição mostrada.
- A frase embaixo do lance explica o que aconteceu ("Você deixou o bispo de e3 sem defesa…").
- A aba **💬 Professor** e o botão **"Explicar com IA"** usam a IA (opcional, veja abaixo).

Os lances aparecem em português: **R** = rei, **D** = dama, **T** = torre, **B** = bispo, **C** = cavalo (o peão não
tem letra). Ex.: `Cf3`, `Dxd5` (o `x` é captura), `O-O` (roque).

#### Puzzles

Exercícios de tática ("ache o melhor lance"). Os 100 mil puzzles já vêm no pacote (se faltarem, o botão **"Baixar
puzzles"** baixa de novo, cerca de 300 MB; dá para cancelar e continuar depois). Há três modos:

- **Puzzles do meu nível**: perto do seu rating de puzzles, que começa em 800 e sobe quando você acerta de primeira.
- **Por tema**: garfo, cravada, mate em 1… com a sua taxa de acerto em cada um.
- **Revisar erros**: os puzzles que você errou voltam depois de 1, 3, 7 e 14 dias.

**Dica** destaca a peça a mover (conta como erro). **Ver solução** mostra os lances.

#### Aprender

Quatro abas:

- **Lições**: 31 lições em 6 módulos (fundamentos, xeque-mates, táticas, abertura, finais, estratégia). Cada uma
  libera a seguinte e vale até 3 estrelas (menos erros e dicas = mais estrelas).
- **Aberturas**: Italiana e Sistema Londres (de brancas), 1...e5 e Gambito da Dama Recusado (de pretas). **Aprender**
  mostra a linha com a ideia de cada lance; **Praticar** pede que você jogue os lances; as posições voltam para
  revisão em dias crescentes.
- **Finais**: mates básicos, rei e peão, Lucena e Philidor, contra o computador defendendo com força máxima. Um final
  fica **dominado** depois de 3 sucessos seguidos.
- **Dos professores**: as listas de exercícios que um professor mandou como arquivo **`.xadrez-licao`** (por e-mail,
  WhatsApp ou pendrive). Salve o arquivo no computador e use **"Importar um arquivo de lição"**: cada lista vira uma
  lição, com estrelas, dicas e o "continuar de onde parou". Pode haver várias ao mesmo tempo; **Remover** tira uma da
  lista (com as estrelas dela). Se o professor mandar uma versão nova do mesmo arquivo, importar de novo atualiza a
  lição e mantém as estrelas. O app confere o arquivo antes de importar e nunca executa nada dele.

#### Progresso

Sua evolução: o **rating em partidas** (calculado pelos resultados contra os níveis do computador), o rating de
puzzles, a precisão por semana, o acerto por tema, os **erros que mais se repetem**, os resultados contra cada nível
e o seu rating nos sites (das partidas importadas). Cada gráfico tem "Ver os números". Com lições de professores
importadas, aparece também a seção **Lições dos professores**, com as estrelas de cada uma (elas não entram no
"O que fazer hoje").

#### Configurações

O tamanho das letras, as **boas-vindas** (responder de novo às perguntas do começo), a IA, a análise automática (e a profundidade), seus usuários do Lichess e do Chess.com, os
backups, o **"Gerar relatório de problema"** (veja "Quando algo dá errado") e o **"Sobre o app"**: a versão, os
projetos que o app usa, o texto de cada licença e as novidades de cada versão.

### Como configurar a IA (opcional)

A IA escreve explicações "como um professor" na revisão, faz o resumo da partida e responde perguntas na aba
**💬 Professor** (e no quadro "Perguntar ao professor" dos treinos). Ela **não joga nem calcula**: só redige a partir
da análise do computador, e o app confere os lances que ela cita. Sem a IA, o app funciona igual, com a explicação
automática.

1. Crie uma chave **gratuita** em um (ou mais) destes sites, entrando com uma conta:
   - **Groq**: `console.groq.com/keys`
   - **OpenRouter**: `openrouter.ai/keys`
   - **NVIDIA**: `build.nvidia.com` (depois de entrar, peça uma "API key")
2. No app: **Configurações → IA**, cole a chave no campo do provedor e aperte **"Testar conexão"**.
3. Marque **"Usar a IA nas explicações"** e aperte **"Salvar a IA"**.

Os provedores são tentados na ordem da tela (mude com ▲▼): se um falhar ou demorar, o app tenta o próximo.

**Sobre as chaves:** elas ficam **só** no arquivo `dados\config.json` deste computador (a tela nunca mostra a chave
de volta, só os 4 últimos caracteres). Os **backups levam o `config.json`, com as chaves**: guarde-os com cuidado. Se
uma chave vazar, apague-a no site do provedor e crie outra.

### Como importar suas partidas do Lichess e do Chess.com

1. **Configurações → Suas partidas no Lichess e no Chess.com**: escreva o seu nome de usuário de cada site (só o nome
   público; o app não pede senha) e aperte **"Salvar os usuários"**.
2. **Minhas partidas → "Importar novas partidas"**. Na primeira vez vêm as **50 mais recentes** de cada site; depois,
   só as novas (sem repetir). Se houver muitas, o app avisa para clicar de novo.
3. As **5 mais recentes** de cada importação são analisadas sozinhas; as outras, pelo botão "Analisar partida" na
   revisão. O filtro **Origem** mostra só as de um site; "Ver no Lichess/Chess.com" abre a partida no navegador.

As partidas importadas entram nos "erros mais comuns" e na precisão do Progresso, mas **não** no rating do app (o
rating dos sites é de outra escala e aparece à parte).

### Atalhos de teclado

| Onde | Tecla | Faz |
|---|---|---|
| Revisão, Partida, Tabuleiro de análise | ← → | Lance anterior / próximo |
| Revisão, Partida, Tabuleiro de análise | Home / End | Início / fim da partida |
| Tabuleiro de análise | botão direito | Seta (arrastando) ou círculo (clicando); Shift/Alt mudam a cor |
| Modo apresentação | Esc | Sai da tela cheia |
| Aberturas (Aprender) | ← → Home End | Anda pela linha |
| Puzzles (no fim) | ← → Home End | Anda pela solução |
| Puzzles (no fim) | Enter | Próximo puzzle |
| Lições | Enter | Continuar |
| Lições (demonstração) | ← → | Lance anterior / próximo |
| Finais (no fim) | Enter | Tentar de novo / outra posição (o botão em destaque) |
| Gráficos do Progresso | ← → Home End | Anda pelos pontos (clique no gráfico antes) |
| Janelas de aviso e de promoção | Esc | Fecha |

### Tamanho das letras

**Configurações → Tamanho das letras**: Pequena, Normal, Grande ou Muito grande. Vale para todas as telas, muda na
hora e fica guardado no `config.json`.

### Pequeno glossário

- **Rating**: um número que mede a força no xadrez. Quanto maior, mais forte. No app, começa em 800 e sobe quando
  você vence (ou acerta um puzzle) e desce quando perde. Enquanto ele ainda está se ajustando aparece com "?".
- **Nível**: a força do computador, de 1 a 8.
- **Capivarada**: gíria do xadrez para um erro grave (`??`).
- **Precisão**: o quanto os lances ficaram perto dos do computador, de 0 a 100%.
- **Puzzle**: um exercício com uma posição em que existe um lance (ou uma sequência) que ganha.

### Limitações conhecidas

- Fechar o app no meio de um **puzzle** perde só aquele puzzle (as partidas ficam salvas lance a lance; as lições, os
  finais e as linhas de abertura continuam de onde pararam).
- Os níveis do computador têm um rating **aproximado**: se um nível parecer fácil ou difícil demais, é ajustável.
- Na primeira importação vêm só as 50 partidas mais recentes de cada site.
- Os primeiros puzzles mexem bastante no rating de puzzles; depois de uns 10 a 20 ele se acalma.

---

## Parte 3 — Para professores

O app foi pensado para quem joga, mas desde a versão 1.4.0 tem ferramentas para a aula: o **Tabuleiro de análise**,
**Minhas posições** e o **PGN** (abrir, importar e exportar); desde a 1.5.0, as **fichas de exercícios para imprimir**.

### Tabuleiro de análise (cartão na tela inicial)

- **Mover as peças dos dois lados** e andar pelos lances (← → Home End, ou clicando na lista). Mover no meio da lista
  começa uma linha nova. ⇅ gira o tabuleiro.
- **Setas e círculos**: com o **botão direito**, arraste de uma casa a outra para uma seta, ou clique numa casa para
  um círculo. Com **Shift** a cor é vermelha, com **Alt** azul, com os dois amarelo. Clicar de novo apaga; "Apagar
  setas" limpa a posição. Cada posição da lista guarda os seus desenhos (ao voltar um lance e avançar, eles voltam).
- **Montar posição**: escolha uma peça na paleta e clique nas casas (clicar de novo com a mesma peça tira); com a
  **mão** dá para arrastar as peças, e arrastar para fora do tabuleiro tira a peça. Marque **quem joga** e os
  **roques** que ainda valem (o app desliga os que o tabuleiro não permite). **Posição inicial**, **Limpar** e o campo
  **FEN** (cole um FEN e aperte "Usar este FEN"; "Copiar FEN" copia o da posição). **Pronto: analisar** confere se a
  posição vale pelas regras (um rei de cada cor, nenhum peão na primeira ou na última fileira, o rei de quem não
  joga fora de xeque…) e diz o que consertar.
- **Abrir PGN**: cole o texto ou escolha um arquivo `.pgn`. Se ele tiver várias partidas, escolha uma na lista. Abre a
  **linha principal** (as variantes entre parênteses ficam de fora, com um aviso).
- **O computador fica escondido** até você apertar **"Mostrar a avaliação do computador"**: aí aparecem a barra de
  avaliação, o número ("+1,2 · vantagem clara das brancas"), o melhor lance com a **seta verde**, a linha e mais dois
  bons lances. Ele acompanha a posição enquanto estiver ligado; "Esconder o computador" tira tudo da tela.
- **💬 Perguntar ao professor** (IA, opcional): perguntas sobre a posição do tabuleiro, com as mesmas regras de
  sempre — a IA só explica o que o computador calculou, e um lance inventado é tirado da resposta.
- **Salvar posição**, **Jogar daqui** (uma partida contra o computador a partir da posição) e, em "Copiar, salvar e
  recomeçar": **Copiar FEN**, **Copiar PGN**, **Salvar PGN** (um arquivo `.pgn` na área de trabalho) e **Posição
  inicial**.

### Modo apresentação (projetor)

**⛶ Apresentar**, no alto do painel: a janela do app ocupa a **tela inteira**, o topo some, o tabuleiro fica o maior
possível e as letras do painel ficam maiores. **◂ Painel** esconde o painel (o tabuleiro cresce ainda mais) e **✕ Sair**
— ou a tecla **Esc** — volta ao normal. As setas e os círculos funcionam igual. Dica: antes da aula, deixe as
posições prontas em Minhas posições.

### Minhas posições (cartão na tela inicial)

- No Tabuleiro de análise, **Salvar posição** guarda a posição mostrada, com **título**, **pasta ou tema** (por
  exemplo "Aula 3" ou "Táticas") e uma **anotação** (a pergunta para a turma, a resposta…). O lado em que o tabuleiro
  está virado e as **setas e círculos** vão junto.
- A tela **Minhas posições** mostra cada posição num tabuleiro pequeno, separadas por pasta. **Abrir** leva ao
  Tabuleiro de análise (com a anotação no painel); **Jogar daqui** começa uma partida dali; **Editar** muda o título,
  a pasta e a anotação; **Apagar** tira a posição (pergunta antes).
- Para mudar as peças ou as setas de uma posição salva, abra-a, mude e use **Salvar posição → Salvar alterações**
  (ou "Salvar como nova").

### Fichas de exercícios para imprimir (cartão na tela inicial)

Uma **folha A4** com diagramas numerados (as coordenadas em volta, "Brancas jogam" ou "Pretas jogam" e um espaço para
a resposta) e o **gabarito numa folha separada**, com os lances em português (R D T B C). Os lances de quem joga
aparecem em negrito; os outros são as respostas esperadas do adversário.

- **De onde vêm os exercícios:**
  - **Do banco de puzzles**: escolha o **tema** (Garfo, Cravada, Mate em 2…), a **faixa de rating** (por exemplo, de
    600 a 900), quantos exercícios (**6 a 12**), **quem joga** (tanto faz, só as brancas, só as pretas) e o
    **tamanho da resposta** (1 lance, até 2, até 3). O app diz antes quantos puzzles servem. Nunca repete um puzzle
    nem põe dois da mesma partida.
  - **De Minhas posições**: uma **pasta** inteira (com mais de 12 posições, ele sorteia 12) ou **marcadas uma a uma**
    (a ordem dos cliques é a ordem dos diagramas). A resposta do gabarito é a **anotação** de cada posição — escreva a
    solução ali, do seu jeito. Uma posição **sem anotação** recebe a resposta do **computador** (o melhor lance, a
    continuação e a avaliação em palavras, avisado no gabarito); ou escolha "Do computador, em todas".
- **Título** (sem preencher, é o tema ou a pasta), **Turma ou aluno** (opcional, sai no alto da folha) e o
  **Tabuleiro**: do lado de quem joga, brancas sempre embaixo ou (nas posições) como foi salva.
- **Montar a ficha** mostra a folha e o gabarito ao lado. **Sortear outros exercícios** troca por outra (a anterior
  sai da lista se não foi impressa).
- **Imprimir a ficha** e **Imprimir o gabarito** abrem a janela de impressão do app: escolha a impressora (em retrato,
  como vem) ou **"Microsoft Print to PDF"**. **Salvar em PDF** grava dois arquivos na **área de trabalho**: a ficha
  (para mandar aos alunos) e o gabarito ("Mostrar o arquivo" abre a pasta).
- **Cada ficha tem um código** (por exemplo, **K7Q-2MX**, no canto da folha e do gabarito). Em **Fichas feitas**, a
  lista guarda as fichas com o código; **Abrir** (ou "Abrir pelo código") mostra de novo a mesma ficha, com os mesmos
  exercícios e o mesmo gabarito, mesmo que você tenha mudado as posições depois. Útil para imprimir mais cópias ou
  achar o gabarito de uma folha antiga.
- As setas e os círculos das posições salvas **não** vão para a ficha (poderiam entregar a resposta).

### Listas de exercícios para os alunos (em Minhas posições)

O seu próprio material, passado aos alunos como arquivo: uma **lista de exercícios** ("encontre o lance") que o aluno
faz no app dele como uma lição, com estrelas e dicas.

- **Minhas posições → Listas de exercícios → + Nova lista**: título, quem fez (o seu nome aparece para o aluno) e um
  resumo. **+ Exercícios de Minhas posições** põe na lista as posições marcadas (até 30), na ordem dos cliques.
- Em cada exercício (**Editar**): **jogue no tabuleiro** a resposta certa e escolha "Uma resposta certa" (pode haver
  mais de uma); jogue um erro típico e escolha **"Um erro comum"**, com o que o aluno vai ler quando jogar esse lance.
  Escreva, se quiser, o **texto** antes do exercício (`**assim**` fica em negrito), a **pergunta** (sem preencher:
  "Brancas jogam: encontre o melhor lance."), a **dica**, o texto **ao acertar** e o retorno para os **outros lances
  errados**. A sua anotação da posição aparece ali só como lembrete: ela não vai para o aluno.
- Exercícios que pedem um **tipo** de lance ("defenda a torre", "bloqueie o xeque"): marque a última opção. Aí as
  respostas só não podem ser lances ruins.
- A lista é guardada sozinha a cada mudança (o rascunho fica no seu perfil, para mexer depois).
- **Salvar o arquivo** confere cada resposta com o computador (alguns segundos por exercício; o mesmo critério das
  lições do app): se a resposta não for o melhor lance, ou se outro lance for **tão bom quanto ela**, a lista não é
  salva e aparece o que acertar ("Exercício 3: Cf3 é quase tão bom quanto a resposta: acrescente às respostas ou
  escolha outra posição"). Assim não vai lance errado para os alunos. Passando, o arquivo
  **`Lição - <título>.xadrez-licao`** vai para a **área de trabalho** (nunca por cima de outro). Mande-o aos alunos:
  eles abrem em **Aprender → Dos professores → Importar um arquivo de lição**.
- **Experimentar como aluno** confere e abre a lista como lição no seu próprio perfil.
- Mudou a lista depois? Salve o arquivo de novo e mande: o aluno que importar a versão nova fica com as estrelas que já
  tinha (a lição recomeça do primeiro exercício, avisando que o professor mandou uma versão nova).

### PGN: importar e exportar partidas

- **Minhas partidas → Importar um arquivo PGN**: escolha o arquivo (ou cole o texto) e diga de quem são as partidas:
  - **De outras pessoas (para estudar)** — partidas de mestres, de um torneio, de um aluno. Elas aparecem como
    "Brancas × Pretas", com o resultado pela cor ("Brancas venceram"), e **não entram no seu Progresso**.
  - **Minhas** — escreva o seu nome como ele está no PGN (nas tags White e Black): a cor de cada partida sai do nome.
    Uma partida em que o nome não aparece fica como de outras pessoas.
  - Entram as partidas terminadas (com resultado 1-0, 0-1 ou ½-½). Ficam de fora (e o app diz quantas e por quê):
    sem resultado, com um lance ilegal, Chess960 e outras variantes, com menos de dois lances. Importar o **mesmo
    arquivo de novo não repete nada**.
  - Elas podem ser **analisadas e revisadas** como as outras (filtro "Origem: Arquivo PGN"). As 5 mais recentes de cada
    importação são analisadas sozinhas (se a análise automática estiver ligada).
  - Os **nomes dos jogadores ficam só no seu computador**: nunca vão para a IA.
- **Exportar**: na revisão de qualquer partida, **Exportar PGN** → "Copiar o texto" ou "Salvar um arquivo .pgn" (vai
  para a área de trabalho; "Mostrar o arquivo" abre a pasta). O PGN abre no Lichess, no Chess.com, no ChessBase…
- O PGN usa as letras em **inglês** (N = cavalo, B = bispo, R = torre, Q = dama, K = rei), como em todo programa de
  xadrez; na tela o app continua mostrando em português.

### Mais coisas que ajudam na aula

- **Cada aluno com a própria cópia:** passe o .zip e o `GUIA-RAPIDO.html`. Cada computador tem os próprios dados, o
  próprio progresso e as próprias chaves de IA, e as versões novas chegam pelo `atualizar.bat` sem perder o que o
  aluno fez.
- **Vários alunos no mesmo computador** (o da sala de aula): um **perfil** para cada aluno (veja "Perfis" na
  Parte 1). Cada um tem o próprio progresso e as próprias partidas; as chaves de IA valem para todos.
- **Revisar uma partida com o aluno:** a revisão marca os erros, mostra o melhor lance e explica com uma frase;
  **Tentar de novo** vira um exercício, e **Jogar daqui** continua a partir de qualquer posição, contra o nível
  escolhido.
- **As partidas do aluno na internet:** com o usuário do Lichess ou do Chess.com do aluno em Configurações,
  "Importar novas partidas" traz as partidas dele para revisar. Elas entram nos "erros mais comuns" do Progresso
  daquela cópia: faça isso no computador do aluno (ou numa cópia separada, só para isso). Partidas de um arquivo PGN
  marcadas como "de outras pessoas" não entram.
- **Lição de casa:** lições, puzzles por tema e finais; o **Progresso** do aluno mostra o que ele fez e onde mais
  erra, e o "O que fazer hoje" sugere o próximo passo.

### O que vem nas próximas versões

- Nada planejado por enquanto: o que os professores pedirem entra nas próximas versões.

---

## Para quem desenvolve o app (pasta do código, sem o Python embutido)

Na pasta de desenvolvimento (a do git, sem a pasta `python`), o **`instalar.bat`** faz a instalação de
desenvolvimento:

1. cria o ambiente do Python na pasta `.venv` (precisa do **Python 3.13** instalado no Windows);
2. instala as bibliotecas;
3. baixa o **Stockfish** (o "cérebro" de xadrez do app) para a pasta `engines`;
4. cria de novo o ícone **Xadrez** na área de trabalho.

Precisa de internet e não mexe nos dados. Para gerar o pacote dos amigos (`dist\Xadrez-<versão>.zip`, com o Python
embutido, o Stockfish e os puzzles): `.venv\Scripts\python.exe ferramentas\gerar_pacote.py` (na primeira vez,
com `--baixar`, que baixa o Python embutido de 11 MB do python.org). Ele usa o último commit do git e confere no
fim que nada pessoal entrou no .zip. O .zip leva um `manifesto.json` (cada arquivo com o tamanho e o SHA-256),
que o `atualizar.bat` e o `instalar.bat` usam para apagar o que saiu do app numa versão nova. Antes de mandar
uma versão nova, escreva o que mudou no `NOVIDADES.md` (um título `## X.Y.Z — data` e os itens) e aumente a
`VERSAO` em `app\servidor\__init__.py`.

## Licença

O Xadrez é software livre, distribuído sob a **GNU General Public License, versão 3 (GPL-3.0)**: o texto está no
arquivo `LICENSE`, nesta pasta. Você pode usar, copiar, passar para os amigos e modificar o app; se distribuir uma
versão (modificada ou não), ela também tem de ser GPL-3.0 e ir com o código-fonte (que já está aqui: `app\servidor`
e `app\web`). O app usa o Stockfish, o chessground e o python-chess (GPL-3.0), o chess.js (BSD-2), os puzzles do
Lichess (CC0) e outras bibliotecas listadas, com as licenças, em **Configurações → Sobre o app**.
