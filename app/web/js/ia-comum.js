// Textos e contas da IA (subfase 5.1), sem DOM: usados pela tela de Configurações e pela revisão.
// A tela nunca recebe a chave de API: só "configurada" e os 4 últimos caracteres.
import { escaparHtml } from './revisao-comum.js';

// "Chave configurada (termina em …abcd)" / "Sem chave"
export function textoChave(provedor) {
  if (!provedor.chave_configurada) return 'Sem chave';
  return provedor.chave_final ? `Chave configurada (termina em …${provedor.chave_final})` : 'Chave configurada';
}

// A ordem de prioridade com o provedor `id` uma posição acima (delta −1) ou abaixo (+1)
export function moverNaOrdem(ordem, id, delta) {
  const nova = [...ordem];
  const i = nova.indexOf(id);
  const j = i + delta;
  if (i < 0 || j < 0 || j >= nova.length) return nova;
  [nova[i], nova[j]] = [nova[j], nova[i]];
  return nova;
}

// O que falta para a IA funcionar ('' = pronta)
export function avisoEstadoIa(estado) {
  if (!estado) return '';
  if (!estado.ligada) return 'A IA está desligada.';
  if (!estado.com_chave) return 'Nenhum provedor de IA tem chave.';
  return '';
}

// O texto da IA em parágrafos (cada linha um parágrafo), sempre escapado
export function textoIaHtml(texto) {
  return String(texto ?? '').split(/\n+/).map((l) => l.trim()).filter(Boolean)
    .map((l) => `<p>${escaparHtml(l)}</p>`).join('');
}

// Rótulo de quem escreveu: "Professor (IA, Groq)" ou "Explicação automática do app"
export function rotuloOrigem(resposta) {
  if (resposta?.origem === 'ia') return `Professor (IA${resposta.nome ? `, ${resposta.nome}` : ''})`;
  return 'Explicação automática do app';
}

// Profundidade da análise com o efeito em palavras
export function textoProfundidade(p) {
  if (p <= 10) return `${p} (rápida, menos precisa)`;
  if (p <= 14) return `${p} (mais rápida)`;
  if (p === 16) return `${p} (padrão)`;
  return `${p} (mais lenta e mais precisa)`;
}
