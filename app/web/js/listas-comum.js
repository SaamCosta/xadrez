// Listas e lições do professor (8.4), sem DOM: o exercício montado a partir de uma posição de Minhas posições,
// as respostas e os erros comuns, e os textos das mensagens (importar, conferir, salvar).
// Testados por testes/js/listas.test.mjs.
import { sanParaPt } from './notacao.js';

export const MAX_EXERCICIOS = 30;
export const MAX_LANCES = 8;
export const EXTENSAO = '.xadrez-licao';

// A pergunta que o aluno vê quando o professor não escreve outra (a mesma do servidor: licoes_professor.py)
export const PERGUNTA_PADRAO = {
  brancas: 'Brancas jogam: encontre o melhor lance.',
  pretas: 'Pretas jogam: encontre o melhor lance.',
};
export const RETORNO_PADRAO = 'Não é esse. Olhe de novo para a posição e tente outro lance.';

// Quem joga na posição (pelo FEN)
export function corDaVez(fen) {
  return (fen || '').split(' ')[1] === 'b' ? 'pretas' : 'brancas';
}

// Um exercício novo a partir de uma posição salva. A anotação NÃO vira o texto do exercício (ela costuma ter a
// resposta): o editor só a mostra ao professor, como lembrete.
export function exercicioDaPosicao(posicao) {
  return {
    tipo: 'exercicio', posicao_id: posicao.id, fen: posicao.fen,
    orientacao: posicao.orientacao === 'pretas' ? 'pretas' : 'brancas',
    titulo: (posicao.titulo || '').slice(0, 80), texto: '', pergunta: '', dica: '', acerto: '', retorno_errado: '',
    respostas: [], erros_comuns: [], conceitual: false,
  };
}

// Põe um lance (SAN em inglês, como no arquivo) como resposta ou erro comum. Devolve { exercicio } ou { erro }.
export function adicionarLance(exercicio, san, tipo, retorno = '') {
  const respostas = exercicio.respostas || [];
  const erros = exercicio.erros_comuns || [];
  const pt = sanParaPt(san);
  if (respostas.includes(san)) return { erro: `${pt} já é uma resposta.` };
  if (erros.some((e) => e.lance === san)) return { erro: `${pt} já é um erro comum.` };
  if (tipo === 'resposta') {
    if (respostas.length >= MAX_LANCES) return { erro: `No máximo ${MAX_LANCES} respostas.` };
    return { exercicio: { ...exercicio, respostas: [...respostas, san] } };
  }
  if (erros.length >= MAX_LANCES) return { erro: `No máximo ${MAX_LANCES} erros comuns.` };
  if (!retorno.trim()) return { erro: 'Escreva o que o aluno vai ler quando jogar esse lance.' };
  return { exercicio: { ...exercicio, erros_comuns: [...erros, { lance: san, retorno: retorno.trim() }] } };
}

export function removerLance(exercicio, tipo, indice) {
  if (tipo === 'resposta') return { ...exercicio, respostas: exercicio.respostas.filter((_, i) => i !== indice) };
  return { ...exercicio, erros_comuns: exercicio.erros_comuns.filter((_, i) => i !== indice) };
}

// Troca a ordem de um exercício na lista (delta = -1 sobe, +1 desce). Fora dos limites, a lista fica igual.
export function moverExercicio(lista, indice, delta) {
  const alvo = indice + delta;
  if (alvo < 0 || alvo >= lista.length) return lista;
  const nova = [...lista];
  [nova[indice], nova[alvo]] = [nova[alvo], nova[indice]];
  return nova;
}

// "Respostas: Cxe5, Dd8#" (em português)
export function textoRespostas(exercicio) {
  const r = exercicio.respostas || [];
  if (!r.length) return 'Falta a resposta';
  return `${r.length === 1 ? 'Resposta' : 'Respostas'}: ${r.map(sanParaPt).join(', ')}`;
}

// Os exercícios que ainda não têm resposta (os números, a partir de 1)
export function semResposta(exercicios) {
  return exercicios.map((e, i) => ((e.respostas || []).length ? null : i + 1)).filter((n) => n !== null);
}

// O resultado de importar um arquivo
export function textoImportacao(licao) {
  const n = licao.exercicios === 1 ? '1 exercício' : `${licao.exercicios} exercícios`;
  if (licao.situacao === 'igual') return `"${licao.titulo}" já estava aqui, igual. Nada mudou.`;
  if (licao.situacao === 'atualizada') {
    return `"${licao.titulo}" foi atualizada com a versão nova do professor (${n}). As estrelas que você já tinha ficam.`;
  }
  return `Lição importada: "${licao.titulo}" (${n}).`;
}

// Os problemas da conferência, em frases ("Exercício 2: …"); o primeiro com maiúscula
export function linhasDosProblemas(problemas) {
  const linhas = [];
  for (const p of problemas || []) {
    for (const texto of p.textos) {
      linhas.push(p.exercicio ? `Exercício ${p.exercicio}: ${texto}` : texto);
    }
  }
  return linhas;
}

// O arquivo salvo: "Salvo na área de trabalho: Lição - Garfos.xadrez-licao"
export function textoSalvo(r) {
  return `Salvo ${r.onde}: ${r.nome}. Mande esse arquivo para os alunos (por e-mail, WhatsApp ou pendrive); eles abrem em `
    + 'Aprender → Dos professores → "Importar um arquivo de lição".';
}

// "3 exercícios · Prof. Silva"
export function infoDaLicao(licao) {
  const partes = [licao.exercicios === 1 ? '1 exercício' : `${licao.exercicios} exercícios`];
  if (licao.autor) partes.push(licao.autor);
  return partes.join(' · ');
}
