// Chamadas ao servidor local. Erros viram mensagens amigáveis, sem travar a tela.

export class ErroApi extends Error {}

async function pedir(caminho, opcoes) {
  let resposta;
  try {
    resposta = await fetch(caminho, opcoes);
  } catch {
    throw new ErroApi('Não foi possível falar com o servidor do app.');
  }
  const corpo = await resposta.json().catch(() => ({}));
  if (!resposta.ok) throw new ErroApi(corpo.erro || `Erro ${resposta.status} ao acessar ${caminho}.`);
  return corpo;
}

export function obter(caminho) {
  return pedir(caminho);
}

export function enviar(caminho, corpo = {}) {
  return pedir(caminho, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(corpo),
  });
}

let temporizador;
export function avisar(texto, ms = 4000) {
  const caixa = document.getElementById('aviso');
  caixa.textContent = texto;
  caixa.hidden = false;
  clearTimeout(temporizador);
  temporizador = setTimeout(() => { caixa.hidden = true; }, ms);
}
