// Contas da tela de perfis (8.3), sem DOM (testadas no Node: testes/js/perfis.test.mjs).

export const TAMANHO_NOME = 30;

// O nome como o servidor vai guardar: sem espaços repetidos nem nas pontas. Devolve { nome, erro }.
export function limparNome(texto, lista = [], ignorar = null, maximo = TAMANHO_NOME) {
  const nome = String(texto ?? '').replace(/[\u0000-\u001f\u007f]/g, '').replace(/\s+/g, ' ').trim();
  if (!nome) return { nome, erro: 'Escreva o nome do perfil.' };
  if (nome.length > maximo) return { nome, erro: `O nome pode ter até ${maximo} letras.` };
  const chave = chaveDoNome(nome);
  if (lista.some((p) => p.id !== ignorar && chaveDoNome(p.nome) === chave)) {
    return { nome, erro: 'Já existe um perfil com esse nome.' };
  }
  return { nome, erro: null };
}

// Sem acento e sem diferença de maiúsculas (como o servidor compara)
export function chaveDoNome(nome) {
  return String(nome).normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/\s+/g, ' ').trim().toLowerCase();
}

// A letra do "avatar" de cada perfil
export function inicial(nome) {
  const letra = String(nome ?? '').trim().match(/\p{L}|\p{N}/u);
  return letra ? letra[0].toLocaleUpperCase('pt-BR') : '?';
}

// O app deve perguntar quem vai jogar antes da primeira tela?
export function devePerguntar(situacao) {
  return Boolean(situacao && situacao.perguntar && situacao.perfis && situacao.perfis.length > 1);
}

// O nome no topo da janela: só com dois perfis ou mais (com um só, não há o que escolher)
export function nomeNoTopo(situacao) {
  if (!situacao || !situacao.perfis || situacao.perfis.length < 2) return null;
  return situacao.nome_ativo || null;
}

export function textoApagar(nome) {
  return `Apagar o perfil "${nome}"? As partidas, o progresso, as posições e as fichas dele saem deste computador. `
    + 'Antes, o app guarda um backup com todos os perfis (dá para trazer de volta pelo restaurar_backup.bat).';
}
