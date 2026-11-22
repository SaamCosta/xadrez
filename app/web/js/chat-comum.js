// Textos e contas do chat com o professor (subfase 5.2), sem DOM (testados pelo Node).
export const MAX_PERGUNTA = 300;

// A tela recusa antes de enviar uma pergunta que parece ter uma chave de API (o servidor confere de novo)
const PARECE_CHAVE = /(gsk_|sk-|nvapi-|xai-|Bearer\s)[A-Za-z0-9_-]{6,}|(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{32,}/i;
export function pareceChave(texto) {
  return PARECE_CHAVE.test(String(texto ?? ''));
}

// O que falta para mandar a pergunta ('' = pode mandar)
export function problemaDaPergunta(texto) {
  const t = String(texto ?? '').trim();
  if (!t) return 'Escreva uma pergunta.';
  if (t.length > MAX_PERGUNTA) return `Faça uma pergunta curta (até ${MAX_PERGUNTA} letras).`;
  if (pareceChave(t)) return 'Parece que a pergunta tem uma chave de API. As chaves ficam só em Configurações.';
  return '';
}

// Sugestões de pergunta para começar a conversa (no "Tentar de novo", nada que peça a resposta)
export function sugestoes(escondida) {
  if (escondida) return ['Me dá uma pista?', 'O que devo observar nesta posição?', 'O que o adversário quer fazer?'];
  return ['Quem está melhor aqui, e por quê?', 'Qual é o melhor lance aqui?', 'O que o adversário está ameaçando?'];
}

const SIMBOLO = { imprecisao: '?!', erro: '?', capivarada: '??' };

// "Conferido pelo computador: Cxe5?!, Dxf7 (não é permitido)"
export function textoCitados(citados) {
  if (!citados?.length) return '';
  const itens = citados.map((c) => {
    if (!c.legal) return `${c.texto} (não é permitido)`;
    if (c.jogado) return `${c.texto} (o lance jogado)`;
    const sufixo = c.classe === 'melhor' ? ' (o melhor)' : SIMBOLO[c.classe] ?? '';
    return `${c.texto}${sufixo}${c.no_lugar ? ' no lugar do último lance' : ''}`;
  });
  return `Conferido pelo computador: ${itens.join(', ')}`;
}

// A chave de uma posição na revisão: a posição depois de `ply` lances, no "Tentar de novo" ou não
export function chaveDaRevisao(ply, tentativa) {
  return `${ply}:${tentativa ? 1 : 0}`;
}

// O título da posição na revisão: "Sobre a posição depois de 5. Dg4" / "no Tentar de novo"
export function tituloDaRevisao(ply, rotulo, tentativa) {
  if (tentativa) return `Tentar de novo: a posição de antes de ${rotulo}. O professor dá pistas, sem contar a resposta.`;
  if (ply === 0) return 'Sobre a posição inicial da partida.';
  return `Sobre a posição depois de ${rotulo}.`;
}

// Mensagens amigáveis do estado da IA (null = pronta)
export function avisoDaIa(estado) {
  if (!estado) return null;
  if (!estado.ligada) return 'A IA está desligada. Ligue em Configurações para conversar com o professor.';
  if (!estado.com_chave) return 'Nenhum provedor de IA tem chave. Cole uma chave em Configurações para conversar com o professor.';
  return null;
}
