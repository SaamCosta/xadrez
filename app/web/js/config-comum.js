// Textos da tela de Configurações (subfase 6.1), sem DOM: o tamanho das letras e os backups.
// A preferência de letra fica em dados/config.json (nunca no navegador); app.js aplica ao abrir.

export const NOMES_FONTE = {
  pequena: 'Pequena',
  normal: 'Normal',
  grande: 'Grande',
  muito_grande: 'Muito grande',
};

// Ordem dos botões: do menor para o maior (o servidor manda os tamanhos em px)
export function opcoesFonte(tamanhos) {
  return Object.entries(tamanhos || {})
    .sort((a, b) => a[1] - b[1])
    .map(([id, px]) => ({ id, px, nome: NOMES_FONTE[id] || id }));
}

// O tamanho em px de um nome ("normal" = 16 se o nome for desconhecido)
export function pxDaFonte(nome, tamanhos) {
  return (tamanhos && tamanhos[nome]) || 16;
}

// Aplica o tamanho das letras a todas as telas: as medidas do CSS em rem acompanham a fonte da raiz.
// Recebe o `document` (nos testes, um objeto falso)
export function aplicarFonte(documento, nome, tamanhos) {
  const raiz = documento.documentElement;
  raiz.dataset.fonte = nome;
  raiz.style.fontSize = `${pxDaFonte(nome, tamanhos)}px`;
}

// "512 KB" / "1,4 MB"
export function textoTamanho(bytes) {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1).replace('.', ',')} MB`;
}

// "22/11/2026 às 08:15" a partir de "2026-11-22T08:15:30"
export function textoDataBackup(iso) {
  const [data, hora = ''] = String(iso).split('T');
  const [a, m, d] = data.split('-');
  if (!a || !m || !d) return String(iso);
  return hora ? `${d}/${m}/${a} às ${hora.slice(0, 5)}` : `${d}/${m}/${a}`;
}

// A frase de cima do bloco de backups
export function resumoBackups(situacao) {
  const lista = situacao?.backups || [];
  if (!lista.length) return 'Ainda não há nenhum backup. O primeiro é feito sozinho ao abrir o app.';
  const ultimo = lista[0];
  const n = lista.length;
  return `Último backup: ${textoDataBackup(ultimo.data)} (${ultimo.nome_tipo}). ` +
    `${n} backup${n > 1 ? 's' : ''} guardado${n > 1 ? 's' : ''}.`;
}
