# Xadrez — guia de uso

Um app de xadrez para **voltar a jogar e aprender**, que roda só neste computador. Você joga contra o computador,
revisa as partidas com dicas, resolve puzzles, faz lições e treina aberturas e finais. Tudo fica salvo **nesta
pasta** (em `dados\`): nada vai para o navegador nem para a nuvem.

A internet só é usada para a IA (opcional) e para importar as suas partidas do Lichess e do Chess.com. Sem internet,
o resto funciona normalmente. O app não precisa de administrador nem de nada instalado no Windows: o Python, o
Stockfish e os 100 mil puzzles já vêm dentro da pasta.

---

## Como instalar (recebeu o arquivo Xadrez-<versão>.zip)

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
**ele não mexe nos seus dados** (a pasta `dados` fica como está).

**Fixar na barra de tarefas:** com o app aberto, clique com o botão direito no ícone dele na barra de tarefas →
**Fixar na barra de tarefas**.

## Como abrir

- Dê dois cliques no ícone **Xadrez** da área de trabalho. A janela abre sozinha, sem navegador e sem tela preta.
- Se o app já estiver aberto, o ícone só traz a janela para a frente (o app abre uma vez só).
- Para fechar, feche a janela. Uma partida no meio fica salva e o app pergunta se você quer continuar na próxima vez.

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
fim que nada pessoal entrou no .zip.

## Onde ficam os seus dados

Tudo fica na pasta **`dados`**, dentro da pasta do app:

| Arquivo ou pasta | O que tem |
|---|---|
| `xadrez.db` | Suas partidas, as análises, as conversas com o professor e todo o progresso (puzzles, lições, aberturas, finais) |
| `config.json` | Suas preferências (tamanho das letras, análise, nível da última partida, usuários do Lichess e do Chess.com) **e as chaves de IA** |
| `puzzles.db` | O banco com 100 mil puzzles do Lichess (vem pronto no pacote; dá para baixar de novo pela tela de Puzzles) |
| `backups\` | As cópias de segurança (veja abaixo) |
| `logs\app.log` | O registro do que o app fez, útil quando algo dá errado |

Não apague nem renomeie a pasta `dados`: sem ela o app começa do zero.

## Backups (cópias de segurança)

- **Sozinho, uma vez por dia**, ao abrir o app, ele guarda uma cópia em `dados\backups` (um arquivo `.zip` com a
  data no nome, como `diario-2026-11-22.zip`). Ficam as **7 últimas**.
- Em **Configurações → Backups**, o botão **"Fazer backup agora"** faz uma cópia na hora (`manual-…zip`; ficam as 7
  últimas feitas por você). O botão "Abrir a pasta dos backups" mostra a pasta no Windows.
- Cada backup leva o `xadrez.db` e o `config.json`. **Atenção: o `config.json` tem as chaves de IA.** Não envie os
  backups para ninguém. O `puzzles.db` não entra (é grande e dá para baixar de novo).
- Para guardar fora do computador, copie a pasta `dados\backups` (ou só o `.zip` mais novo) para um pendrive.

**Para restaurar um backup:**

1. Feche o app.
2. Dê dois cliques em **`restaurar_backup.bat`**, nesta pasta.
3. Ele mostra a lista dos backups (o mais novo primeiro). Digite o número do que você quer e confirme com **S**.
4. Antes de trocar qualquer coisa, ele guarda o estado atual num backup `antes-de-restaurar-…zip` (se mudar de ideia,
   é só restaurar esse).
5. Abra o app pelo ícone.

O app também guarda uma cópia sozinho (`antes-de-atualizar-…zip`) antes de mudar o formato do banco numa atualização.

---

## O que cada parte faz

### Tela inicial e "O que fazer hoje"

A tela inicial mostra **"O que fazer hoje"**: duas atividades escolhidas pelos seus pontos fracos (por exemplo, "Faça
10 puzzles de Garfo", "Próxima lição: Cravada") e sempre, por último, **uma partida** contra o nível indicado para
você. Cada botão leva direto à atividade. Abaixo ficam os cartões de cada parte do app.

### Jogar

Escolha o **nível** (de 1, Iniciante, a 8, Mestre), a cor e o modo:

- **Treino**: com ajudas, que diminuem conforme o nível sobe — o aviso "esse lance entrega peça", as peças suas que
  estão atacadas e sem defesa, a ameaça do último lance do computador, dicas e desfazer. A engrenagem ⚙ liga ou
  desliga cada ajuda só naquela partida.
- **Livre**: sem nenhuma ajuda.

Os níveis baixos **erram como gente** (às vezes não veem uma peça solta). O número ao lado de cada nível é o
**rating** aproximado dele. O relógio é opcional (de 1 a 30 minutos); com relógio, não dá para desfazer.
Cada lance é salvo na hora: fechar o app no meio não perde nada.

### Minhas partidas e a revisão

A lista de todas as partidas (filtros por resultado, nível, modo e origem). **Continuar** volta a uma partida em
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

### Puzzles

Exercícios de tática ("ache o melhor lance"). Na primeira vez, aperte **"Baixar puzzles"** (cerca de 300 MB, alguns
minutos; dá para cancelar e continuar depois). Depois:

- **Puzzles do meu nível**: perto do seu rating de puzzles, que começa em 800 e sobe quando você acerta de primeira.
- **Por tema**: garfo, cravada, mate em 1… com a sua taxa de acerto em cada um.
- **Revisar erros**: os puzzles que você errou voltam depois de 1, 3, 7 e 14 dias.

**Dica** destaca a peça a mover (conta como erro). **Ver solução** mostra os lances.

### Aprender

Três abas:

- **Lições**: 31 lições em 6 módulos (fundamentos, xeque-mates, táticas, abertura, finais, estratégia). Cada uma
  libera a seguinte e vale até 3 estrelas (menos erros e dicas = mais estrelas).
- **Aberturas**: Italiana e Sistema Londres (de brancas), 1...e5 e Gambito da Dama Recusado (de pretas). **Aprender**
  mostra a linha com a ideia de cada lance; **Praticar** pede que você jogue os lances; as posições voltam para
  revisão em dias crescentes.
- **Finais**: mates básicos, rei e peão, Lucena e Philidor, contra o computador defendendo com força máxima. Um final
  fica **dominado** depois de 3 sucessos seguidos.

### Progresso

Sua evolução: o **rating em partidas** (calculado pelos resultados contra os níveis do computador), o rating de
puzzles, a precisão por semana, o acerto por tema, os **erros que mais se repetem**, os resultados contra cada nível
e o seu rating nos sites (das partidas importadas). Cada gráfico tem "Ver os números".

### Configurações

O tamanho das letras, a IA, a análise automática (e a profundidade), seus usuários do Lichess e do Chess.com, os
backups, o **"Gerar relatório de problema"** (veja "Quando algo dá errado") e o **"Sobre o app"**: a versão, os
projetos que o app usa e o texto de cada licença.

---

## Como configurar a IA (opcional)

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

## Como importar suas partidas do Lichess e do Chess.com

1. **Configurações → Suas partidas no Lichess e no Chess.com**: escreva o seu nome de usuário de cada site (só o nome
   público; o app não pede senha) e aperte **"Salvar os usuários"**.
2. **Minhas partidas → "Importar novas partidas"**. Na primeira vez vêm as **50 mais recentes** de cada site; depois,
   só as novas (sem repetir). Se houver muitas, o app avisa para clicar de novo.
3. As **5 mais recentes** de cada importação são analisadas sozinhas; as outras, pelo botão "Analisar partida" na
   revisão. O filtro **Origem** mostra só as de um site; "Ver no Lichess/Chess.com" abre a partida no navegador.

As partidas importadas entram nos "erros mais comuns" e na precisão do Progresso, mas **não** no rating do app (o
rating dos sites é de outra escala e aparece à parte).

## Atalhos de teclado

| Onde | Tecla | Faz |
|---|---|---|
| Revisão, Partida, tabuleiro livre | ← → | Lance anterior / próximo |
| Revisão, Partida, tabuleiro livre | Home / End | Início / fim da partida |
| Aberturas (Aprender) | ← → Home End | Anda pela linha |
| Puzzles (no fim) | ← → Home End | Anda pela solução |
| Puzzles (no fim) | Enter | Próximo puzzle |
| Lições | Enter | Continuar |
| Lições (demonstração) | ← → | Lance anterior / próximo |
| Finais (no fim) | Enter | Tentar de novo / outra posição (o botão em destaque) |
| Gráficos do Progresso | ← → Home End | Anda pelos pontos (clique no gráfico antes) |
| Janelas de aviso e de promoção | Esc | Fecha |

## Tamanho das letras

**Configurações → Tamanho das letras**: Pequena, Normal, Grande ou Muito grande. Vale para todas as telas, muda na
hora e fica guardado no `config.json`.

---

## Pequeno glossário

- **Rating**: um número que mede a força no xadrez. Quanto maior, mais forte. No app, começa em 800 e sobe quando
  você vence (ou acerta um puzzle) e desce quando perde. Enquanto ele ainda está se ajustando aparece com "?".
- **Nível**: a força do computador, de 1 a 8.
- **Capivarada**: gíria do xadrez para um erro grave (`??`).
- **Precisão**: o quanto os lances ficaram perto dos do computador, de 0 a 100%.
- **Puzzle**: um exercício com uma posição em que existe um lance (ou uma sequência) que ganha.

## Quando algo dá errado

- **"Stockfish não encontrado"** no rodapé da tela inicial: rode o `instalar.bat` (se ele disser que o Stockfish
  não respondeu, veja "O antivírus prendeu o `stockfish.exe`" em "Como instalar").
- **A IA não responde**: confira a internet e a chave ("Testar conexão" em Configurações). A revisão continua com a
  explicação automática.
- **A importação falhou**: sem internet, nome de usuário errado ou o site fora do ar; tente mais tarde.
- **O app não abre**: rode o `instalar.bat`. Se continuar, os detalhes estão em `dados\logs\app.log`.
- **Perdi algo**: restaure um backup (veja "Backups" acima).
- **Lições, finais e aberturas pela metade**: fechar o app no meio não perde nada; ao abrir de novo o mesmo treino,
  ele continua de onde parou ("Recomeçar a lição" começa do zero). Se uma versão nova do app mudou aquela lição ou
  aquele final, ele recomeça do início e avisa (as estrelas e o progresso já ganhos continuam).

### Mandar um relatório de problema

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

## Limitações conhecidas

- Fechar o app no meio de um **puzzle** perde só aquele puzzle (as partidas ficam salvas lance a lance; as lições, os
  finais e as linhas de abertura continuam de onde pararam).
- Os níveis do computador têm um rating **aproximado**: se um nível parecer fácil ou difícil demais, é ajustável.
- Na primeira importação vêm só as 50 partidas mais recentes de cada site.
- Os primeiros puzzles mexem bastante no rating de puzzles; depois de uns 10 a 20 ele se acalma.

## Licença

O Xadrez é software livre, distribuído sob a **GNU General Public License, versão 3 (GPL-3.0)**: o texto está no
arquivo `LICENSE`, nesta pasta. Você pode usar, copiar, passar para os amigos e modificar o app; se distribuir uma
versão (modificada ou não), ela também tem de ser GPL-3.0 e ir com o código-fonte (que já está aqui: `app\servidor`
e `app\web`). O app usa o Stockfish, o chessground e o python-chess (GPL-3.0), o chess.js (BSD-2), os puzzles do
Lichess (CC0) e outras bibliotecas listadas, com as licenças, em **Configurações → Sobre o app**.
