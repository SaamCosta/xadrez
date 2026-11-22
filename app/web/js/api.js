// Chamadas ao servidor local. Erros viram mensagens amigáveis, sem travar a tela.

export class ErroApi extends Error {}

async function pedir(caminho, opcoes) {
  let resposta;
  try {
    resposta = await fetch(caminho, opcoes);
  } catch {
    throw new ErroApi('Não foi possível falar com o app. Feche a janela e abra de novo pelo atalho.');
  }
  const corpo = await resposta.json().catch(() => ({}));
  // Sem a mensagem do servidor, nada de código técnico na tela (o caminho e o código vão para o console)
  if (!resposta.ok) {
    if (!corpo.erro) console.error(`Erro ${resposta.status} em ${caminho}`);
    throw new ErroApi(corpo.erro || 'O app não conseguiu fazer isso agora. Tente de novo.');
  }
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
