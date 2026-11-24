# Novidades do Xadrez

O app mostra a seção da versão nova uma vez, na primeira abertura depois de atualizar. Cada versão é um
título `## X.Y.Z — data`, seguido de itens começando com `- ` (o **negrito** aparece na tela).

## 1.7.0 — 24/11/2026
- **Lições dos professores:** em Aprender, a aba nova **Dos professores**. Quando um professor mandar um arquivo **.xadrez-licao**, salve no computador e use "Importar um arquivo de lição": a lista vira uma lição, com **estrelas, dicas** e o "continuar de onde parou", como as da trilha. Dá para ter várias ao mesmo tempo.
- **Para professores — Listas de exercícios:** em Minhas posições, o botão **Listas de exercícios** monta uma lista com as suas posições salvas. Em cada uma, jogue no tabuleiro a resposta certa (e, se quiser, os erros comuns, com o que o aluno vai ler) e escreva o texto, a dica e o acerto.
- **Salvar o arquivo** confere cada resposta com o computador antes (uma resposta errada, ou outro lance tão bom quanto ela, aparece para você acertar) e grava o .xadrez-licao na área de trabalho, para mandar aos alunos. **Experimentar como aluno** abre a lista como lição, no seu perfil.
- As estrelas dessas lições aparecem no **Progresso**, numa seção "Lições dos professores". Cada perfil tem as suas.

## 1.6.0 — 24/11/2026
- **Perfis:** vários jogadores no mesmo computador (a família, o computador da sala), cada um com as **próprias partidas, o progresso, as posições, as fichas, o tamanho das letras e as contas do Lichess e do Chess.com**. As chaves da IA valem para todos.
- Para criar um perfil: na tela inicial, clique em **Perfis** (embaixo dos cartões) e em "+ Novo perfil". Um perfil novo começa do zero, com as boas-vindas.
- Com dois perfis ou mais, o app pergunta **"Quem vai jogar?"** ao abrir, e o nome do perfil aberto fica no alto da janela (clique nele para trocar). Com um perfil só, nada muda: o app abre direto.
- Tudo o que você já tinha continua igual: foi para o primeiro perfil, chamado "Jogador 1" (dá para renomear). Antes, o app guardou um backup.
- Os backups levam todos os perfis; o `restaurar_backup.bat` pergunta se é para restaurar todos ou um só.

## 1.5.0 — 23/11/2026
- **Fichas de exercícios** (um cartão novo na tela inicial): uma folha A4 com 6 a 12 diagramas numerados para imprimir ou salvar em PDF, com o **gabarito numa folha separada** e os lances em português.
- Os exercícios vêm dos **puzzles** (escolha o tema, a faixa de rating, quem joga e quantos) ou de **Minhas posições** (uma pasta inteira ou marcadas uma a uma; a resposta sai da anotação de cada posição ou do computador).
- Cada ficha tem um **código** (por exemplo, K7Q-2MX): pela lista "Fichas feitas" ou pelo código, ela volta igual para imprimir de novo.
- **Imprimir** abre a janela de impressão (escolha a impressora ou "Microsoft Print to PDF"); **Salvar em PDF** grava dois arquivos na área de trabalho: a ficha, para os alunos, e o gabarito.

## 1.4.0 — 23/11/2026
- **Tabuleiro de análise** (um cartão novo na tela inicial, no lugar do "Tabuleiro livre"): monte qualquer posição com a paleta de peças, cole um FEN ou abra uma partida em PGN, ande pelos lances e desenhe **setas e círculos com o botão direito**. A avaliação e o melhor lance do computador só aparecem quando você pedir.
- **Modo apresentação** para o projetor: o botão ⛶ Apresentar deixa o tabuleiro em tela cheia, bem grande; o painel pode ser escondido, e a tecla Esc volta ao normal.
- **Minhas posições**: salve posições com título, anotação e pasta (com as setas), para reabrir na aula ou jogar a partir delas.
- **PGN**: em Minhas partidas, "Importar um arquivo PGN" traz partidas de um arquivo (suas ou de outras pessoas, para estudar) para analisar e revisar como as outras; na revisão, "Exportar PGN" copia a partida ou salva um arquivo .pgn na área de trabalho.
- As partidas de outras pessoas não entram no seu Progresso, e os nomes dos jogadores nunca vão para a IA.

## 1.3.0 — 22/11/2026
- **Boas-vindas:** na primeira abertura, três perguntas rápidas sugerem por onde começar (lições, puzzles ou uma partida no nível certo) e o tamanho das letras. Dá para responder de novo em Configurações → Boas-vindas.
- **Versões novas sem perder nada:** para atualizar, extraia o .zip novo em qualquer pasta e dê dois cliques no **atualizar.bat** de lá. Ele guarda um backup, troca os arquivos do app e mantém as suas partidas, o progresso e as configurações.
- Esta janela de **Novidades** aparece uma vez a cada versão nova. Para ver de novo: Configurações → Sobre o app.
- O **Guia rápido** (GUIA-RAPIDO.html, na pasta do app) explica em uma página como instalar, começar, atualizar e pedir ajuda.

## 1.2.0 — 22/11/2026
- O primeiro pacote para os amigos: o app vem com tudo dentro (Python, Stockfish e 100 mil puzzles) e o instalar.bat não precisa de internet.
- O atalho da área de trabalho pode ser fixado na barra de tarefas.

## 1.1.0 — 22/11/2026
- Lições, finais e o treino de aberturas continuam de onde você parou, mesmo depois de fechar o app.
- Configurações → "Gerar relatório de problema" e "Sobre o app" (versão, créditos e licenças).

## 1.0.0 — 22/11/2026
- Backups diários das suas partidas e do progresso, e o tamanho das letras ajustável.
