"""A página da ficha de exercícios (8.2): uma folha A4 em retrato com os diagramas e, em outra folha, o gabarito.

A página é montada aqui, no servidor, e é a mesma em todo lugar: na pré-visualização da tela (um iframe), na
impressão pela janela (o `print()` do iframe abre o diálogo de impressão do WebView2) e no PDF (o Edge sem janela).
Não depende de nada de fora: os diagramas são SVG próprio e as peças são os desenhos **cburnett** que o chessground já
traz embutidos no CSS (`chessground.cburnett.css`, de Colin M. L. Burnett, GPL-2+, os mesmos do tabuleiro do app),
lidos de lá e postos uma vez na página como `<symbol>`.

Medidas em milímetros: a folha tem 210 × 296 mm (1 mm a menos que a A4, para o Chromium não criar uma página em
branco por arredondamento), com `@page { margin: 0 }` (sem o cabeçalho e o rodapé do navegador) e 12 mm de margem
por dentro — mais que a área que as impressoras comuns não imprimem (de 3 a 6,35 mm).
"""

import base64
import html
import re
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import chess

from .caminhos import WEB

CSS_PECAS = WEB / "vendor" / "chessground" / "chessground.cburnett.css"
NOMES_CG = {"pawn": "p", "knight": "n", "bishop": "b", "rook": "r", "queen": "q", "king": "k"}

CASA = 45           # o tamanho de uma casa no SVG (o das peças cburnett)
MARGEM = 17         # espaço das coordenadas, à esquerda e embaixo
LADO = 8 * CASA + MARGEM
COR_ESCURA = "#b5b5b5"   # cinza que sai bem em impressora preto e branco (as peças brancas continuam visíveis)
COR_CLARA = "#ffffff"

# (colunas, linhas, diagrama em mm, linhas para a resposta, resposta ao lado) pela quantidade de exercícios
LAYOUTS = [
    (4, (2, 2, 76, 2, False)),
    (6, (2, 3, 60, 2, False)),
    (8, (2, 4, 52, 4, True)),
    (9, (3, 3, 56, 2, False)),
    (12, (3, 4, 45, 1, False)),
]


def layout(quantos: int) -> tuple[int, int, int, int, bool]:
    for ate, medidas in LAYOUTS:
        if quantos <= ate:
            return medidas
    return LAYOUTS[-1][1]


@lru_cache(maxsize=1)
def simbolos_das_pecas(arquivo: Path = CSS_PECAS) -> str:
    """As 12 peças como `<symbol id="p-wn">…</symbol>`, tiradas do CSS do chessground."""
    css = arquivo.read_text(encoding="utf-8")
    achadas = re.findall(r"piece\.(\w+)\.(white|black)\s*\{\s*background-image:\s*url\('data:image/svg\+xml;base64,"
                         r"([A-Za-z0-9+/=]+)'\)", css)
    simbolos = []
    for tipo, cor, b64 in achadas:
        svg = base64.b64decode(b64).decode("utf-8")
        miolo = re.sub(r"^<svg[^>]*>|</svg>\s*$", "", svg.strip())
        simbolos.append(f'<symbol id="p-{cor[0]}{NOMES_CG[tipo]}" viewBox="0 0 45 45">{miolo}</symbol>')
    if len(simbolos) != 12:
        raise RuntimeError("Não achei os desenhos das peças no CSS do chessground.")
    return "".join(simbolos)


def diagrama(fen: str, de_baixo: str = "brancas", rotulo: str = "") -> str:
    """O tabuleiro em SVG, com as coordenadas (a1 embaixo à esquerda quando as brancas estão embaixo)."""
    board = chess.Board(fen)
    pretas_embaixo = de_baixo == "pretas"
    partes = [f'<svg class="diagrama" viewBox="0 0 {LADO} {LADO}" xmlns="http://www.w3.org/2000/svg" role="img" '
              f'aria-label="{html.escape(rotulo)}">']
    for linha in range(8):
        for coluna in range(8):
            arquivo_ = 7 - coluna if pretas_embaixo else coluna
            fileira = linha if pretas_embaixo else 7 - linha
            x, y = MARGEM + coluna * CASA, linha * CASA
            escura = (arquivo_ + fileira) % 2 == 0
            partes.append(f'<rect x="{x}" y="{y}" width="{CASA}" height="{CASA}" '
                          f'fill="{COR_ESCURA if escura else COR_CLARA}"/>')
            peca = board.piece_at(chess.square(arquivo_, fileira))
            if peca:
                cor = "w" if peca.color == chess.WHITE else "b"
                partes.append(f'<use href="#p-{cor}{peca.symbol().lower()}" x="{x}" y="{y}" '
                              f'width="{CASA}" height="{CASA}"/>')
    partes.append(f'<rect x="{MARGEM}" y="0" width="{8 * CASA}" height="{8 * CASA}" fill="none" stroke="#000" '
                  'stroke-width="1.6"/>')
    for i in range(8):
        letra = "hgfedcba"[i] if pretas_embaixo else "abcdefgh"[i]
        numero = str(i + 1) if pretas_embaixo else str(8 - i)
        partes.append(f'<text x="{MARGEM + i * CASA + CASA / 2}" y="{8 * CASA + 15}" class="coord" '
                      f'text-anchor="middle">{letra}</text>')
        partes.append(f'<text x="{MARGEM / 2}" y="{i * CASA + CASA / 2 + 5}" class="coord" '
                      f'text-anchor="middle">{numero}</text>')
    partes.append("</svg>")
    return "".join(partes)


def _vez(vez: str) -> str:
    return "Brancas jogam" if vez == "brancas" else "Pretas jogam"


def _bolinha(vez: str) -> str:
    preenchimento = "#fff" if vez == "brancas" else "#000"
    return (f'<svg class="bolinha" viewBox="0 0 10 10" aria-hidden="true"><circle cx="5" cy="5" r="4.2" '
            f'fill="{preenchimento}" stroke="#000" stroke-width="1.2"/></svg>')


def _linha_html(linha: list[dict]) -> str:
    """Os lances de quem joga em negrito (são o que o aluno precisava achar)."""
    partes = []
    for item in linha:
        texto = html.escape(f"{item['numero']} {item['lance']}" if item["numero"] else item["lance"])
        partes.append(f"<strong>{texto}</strong>" if item["jogador"] else texto)
    return " ".join(partes)


def _data(texto: str | None) -> str:
    try:
        return datetime.fromisoformat(texto).strftime("%d/%m/%Y")
    except (TypeError, ValueError):
        return ""


def folha_exercicios(ficha: dict) -> str:
    itens = ficha["itens"]
    colunas, linhas, mm, linhas_resposta, ao_lado = layout(len(itens))
    params = ficha["parametros"]
    if params["origem"] == "puzzles":
        instrucao = "Em cada diagrama, encontre o melhor lance para o lado que joga e escreva a resposta."
    else:
        instrucao = "Em cada diagrama, encontre o melhor lance (ou o plano) para o lado que joga e escreva a resposta."
    turma = (f'<span class="cab-turma">{html.escape(ficha["turma"])}</span>' if ficha["turma"]
             else '<span>Turma: <i class="risco curto"></i></span>')
    celulas = []
    for numero, item in enumerate(itens, start=1):
        riscos = "".join('<i class="risco"></i>' for _ in range(linhas_resposta))
        celulas.append(
            f'<div class="ex{" ex-lado" if ao_lado else ""}">'
            f'<div class="ex-cab"><span class="ex-num">{numero}</span>{_bolinha(item["vez"])}'
            f'<span>{_vez(item["vez"])}</span></div>'
            f'{diagrama(item["fen"], item["de_baixo"], f"Diagrama {numero}: {_vez(item['vez'])}")}'
            f'<div class="resposta"><span class="resposta-rotulo">Resposta:</span>{riscos}</div></div>')
    return (
        f'<section class="folha exercicios">'
        f'<header class="cab"><div class="cab-linha"><h1>{html.escape(ficha["titulo"])}</h1>'
        f'<span class="cab-codigo">Ficha {ficha["codigo_bonito"]}</span></div>'
        f'<div class="cab-linha cab-campos"><span class="cab-nome">Nome: <i class="risco"></i></span>{turma}'
        f'<span>Data: ____/____/______</span></div>'
        f'<p class="instrucao">{instrucao}</p></header>'
        f'<div class="grade" style="--colunas:{colunas};--linhas:{linhas};--diagrama:{mm}mm">{"".join(celulas)}</div>'
        f'<footer class="rodape">Ficha {ficha["codigo_bonito"]} · {len(itens)} exercício{"s" if len(itens) != 1 else ""}'
        f' · o gabarito está numa folha separada</footer></section>')


def _origem_html(item: dict) -> str:
    origem = item["origem"]
    if origem["tipo"] == "puzzle":
        temas = ", ".join(origem["temas"][:4])
        return (f'Puzzle {html.escape(origem["id"])} do Lichess · rating {origem["rating"]}'
                + (f" · {html.escape(temas)}" if temas else ""))
    pasta = f' · pasta {html.escape(origem["pasta"])}' if origem.get("pasta") else ""
    return f'Minhas posições: {html.escape(origem["titulo"])}{pasta}'


def _resposta_html(item: dict) -> str:
    resposta = item["resposta"]
    if resposta["fonte"] == "anotacao":
        return f'<div class="gab-anotacao">{html.escape(resposta["texto"])}</div>'
    if resposta["fonte"] == "banco":
        return f'<div class="gab-lances">{_linha_html(resposta["linha"])}</div>'
    # computador
    if not resposta["linha"]:
        return f'<div class="gab-lances">{html.escape(resposta["texto"])}</div>'
    nota = "computador"
    if resposta.get("avaliacao"):
        nota += f": {resposta['avaliacao']}"
    if resposta.get("sem_anotacao"):
        nota = "a posição não tem anotação; resposta do " + nota
    return f'<div class="gab-lances">{_linha_html(resposta["linha"])} <span class="gab-nota">({html.escape(nota)})</span></div>'


def folha_gabarito(ficha: dict) -> str:
    entradas = []
    for numero, item in enumerate(ficha["itens"], start=1):
        entradas.append(
            f'<li class="gab-item"><span class="gab-num">{numero}</span><div class="gab-texto">'
            f'<div class="gab-vez">{_vez(item["vez"])}</div>{_resposta_html(item)}'
            f'<div class="gab-origem">{_origem_html(item)}</div></div></li>')
    turma = f' · {html.escape(ficha["turma"])}' if ficha["turma"] else ""
    return (
        f'<section class="folha gabarito"><header class="cab"><div class="cab-linha">'
        f'<h1>Gabarito — {html.escape(ficha["titulo"])}</h1><span class="cab-codigo">Ficha {ficha["codigo_bonito"]}'
        f'</span></div><p class="instrucao">Os lances de quem joga estão em negrito; os outros são as respostas '
        f'esperadas do adversário. Notação: R rei, D dama, T torre, B bispo, C cavalo.{turma}</p></header>'
        f'<ol class="gab-lista">{"".join(entradas)}</ol>'
        f'<footer class="rodape">Ficha {ficha["codigo_bonito"]} · gerada em {_data(ficha["criada_em"])} pelo app '
        f'Xadrez</footer></section>')


ESTILO = """
@page { size: A4 portrait; margin: 0; }
* { box-sizing: border-box; }
html, body { margin: 0; padding: 0; }
body { font-family: "Segoe UI", Arial, Helvetica, sans-serif; color: #000; background: #fff;
  -webkit-print-color-adjust: exact; print-color-adjust: exact; }
.folha { width: 210mm; height: 296mm; padding: 12mm 12mm 9mm; display: flex; flex-direction: column;
  overflow: hidden; break-after: page; page-break-after: always; background: #fff; }
.folha:last-of-type { break-after: auto; page-break-after: auto; }
.folha.gabarito { height: auto; min-height: 296mm; overflow: visible; }
.cab { flex: none; border-bottom: 0.4mm solid #000; padding-bottom: 2mm; margin-bottom: 3mm; }
.cab-linha { display: flex; align-items: baseline; justify-content: space-between; gap: 6mm; }
h1 { font-size: 15pt; margin: 0 0 2mm; line-height: 1.15; }
.cab-codigo { font-size: 9pt; white-space: nowrap; border: 0.3mm solid #000; padding: 0.6mm 2mm; border-radius: 1mm; }
.cab-campos { font-size: 10pt; justify-content: flex-start; gap: 7mm; margin: 1mm 0 1.5mm; align-items: flex-end; }
.cab-nome { flex: 1; display: flex; align-items: flex-end; gap: 1.5mm; }
.cab-turma { font-weight: 600; }
.risco { display: inline-block; flex: 1; min-width: 20mm; border-bottom: 0.25mm solid #000; height: 4mm; }
.risco.curto { width: 30mm; flex: none; vertical-align: bottom; }
.instrucao { font-size: 9.5pt; margin: 0; color: #222; }
.grade { flex: 1; display: grid; grid-template-columns: repeat(var(--colunas), 1fr);
  grid-template-rows: repeat(var(--linhas), 1fr); column-gap: 5mm; row-gap: 2mm; min-height: 0; }
.ex { display: flex; flex-direction: column; align-items: center; min-height: 0; }
.ex-cab { display: flex; align-items: center; gap: 1.6mm; font-size: 9.5pt; width: var(--diagrama); margin-bottom: 0.8mm; }
.ex-num { font-weight: 700; font-size: 11pt; min-width: 4mm; }
.bolinha { width: 3mm; height: 3mm; }
.diagrama { width: var(--diagrama); height: var(--diagrama); display: block; }
.coord { font-size: 15px; font-family: Arial, Helvetica, sans-serif; fill: #222; }
.resposta { width: var(--diagrama); display: flex; flex-direction: column; font-size: 8.5pt; margin-top: 1mm; }
.resposta .risco { flex: none; width: 100%; height: 6mm; }
.resposta-rotulo { color: #333; margin-bottom: -4mm; }
.ex-lado { display: grid; grid-template-columns: var(--diagrama) 1fr; grid-template-rows: auto 1fr; column-gap: 3mm;
  align-items: start; justify-items: start; }
.ex-lado .ex-cab { grid-column: 1 / 3; width: auto; }
.ex-lado .resposta { width: 100%; margin-top: 0; }
.ex-lado .resposta .risco { height: 9mm; }
.rodape { flex: none; font-size: 8pt; color: #444; text-align: center; margin-top: 2mm; }
.gab-lista { list-style: none; margin: 0; padding: 0; flex: 1; }
.gab-item { display: flex; gap: 3mm; padding: 2mm 0; border-bottom: 0.2mm solid #bbb; break-inside: avoid; }
.gab-num { font-weight: 700; font-size: 12pt; min-width: 7mm; }
.gab-texto { flex: 1; font-size: 10.5pt; line-height: 1.35; }
.gab-vez { font-size: 8.5pt; color: #333; }
.gab-anotacao { white-space: pre-line; }
.gab-nota, .gab-origem { font-size: 8pt; color: #444; }
@media screen {
  body { background: #7d7d7d; padding: 6mm 0; }
  .folha { margin: 0 auto 6mm; box-shadow: 0 1mm 4mm rgba(0, 0, 0, 0.45); }
}
@media print { body { background: #fff; } }
"""


def pagina(ficha: dict, parte: str = "tudo") -> str:
    """A página inteira: `parte` = "exercicios", "gabarito" ou "tudo" (as duas folhas)."""
    folhas = []
    if parte in ("tudo", "exercicios"):
        folhas.append(folha_exercicios(ficha))
    if parte in ("tudo", "gabarito"):
        folhas.append(folha_gabarito(ficha))
    titulo = f"Ficha {ficha['codigo_bonito']} — {ficha['titulo']}" + (" (gabarito)" if parte == "gabarito" else "")
    return (f'<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>{html.escape(titulo)}</title>'
            f'<style>{ESTILO}</style></head><body>'
            f'<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>{simbolos_das_pecas()}'
            f'</defs></svg>{"".join(folhas)}</body></html>')
