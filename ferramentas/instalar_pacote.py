"""Instalação do pacote dos amigos (7.2), chamada pelo instalar.bat quando a pasta tem o Python embutido.

Sem internet, sem Python instalado e sem administrador:
1. confere se a pasta aceita gravação (em "Arquivos de Programas" não aceita);
2. tira a "marca da internet" dos arquivos extraídos do .zip (sem isso a janela do app não abre);
3. confere o Edge WebView2 (a janela do app) e o Edge (o plano B);
4. testa o Stockfish (um antivírus pode tê-lo prendido);
5. leva o banco de puzzles que vem no pacote para dados/;
6. pré-compila os fontes Python (o __pycache__), para o app abrir mais rápido;
7. cria o atalho "Xadrez" na área de trabalho (com o AppUserModelID, para fixar na barra de tarefas).

Uso: python\\python.exe ferramentas\\instalar_pacote.py [--sem-atalho] [--destino-atalho <pasta>]
(o instalar.bat repassa o que receber; o /silencioso é dele e é ignorado aqui)
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from app.servidor import VERSAO  # noqa: E402
from app.servidor.pacote import desbloquear, preparar_puzzles  # noqa: E402
from app.servidor.stockfish import SEM_JANELA, identificar  # noqa: E402

LINK_WEBVIEW2 = "https://developer.microsoft.com/microsoft-edge/webview2/"
OK, AVISO, ERRO = "ok", "aviso", "erro"


def pasta_gravavel(pasta: Path) -> bool:
    try:
        pasta.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=pasta, prefix=".teste-", delete=True):
            pass
        return True
    except OSError:
        return False


def _dentro_de(pasta: Path, variaveis: tuple[str, ...]) -> bool:
    texto = str(pasta).lower().rstrip("\\") + "\\"
    for variavel in variaveis:
        base = os.environ.get(variavel)
        if base and texto.startswith(base.lower().rstrip("\\") + "\\"):
            return True
    return False


def em_arquivos_de_programas(pasta: Path) -> bool:
    return _dentro_de(pasta, ("ProgramFiles", "ProgramFiles(x86)", "ProgramW6432"))


def no_onedrive(pasta: Path) -> bool:
    return _dentro_de(pasta, ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"))


def conferir_pasta(raiz: Path, dados: Path) -> tuple[str, str]:
    if not (pasta_gravavel(raiz) and pasta_gravavel(dados)):
        onde = " (fica em Arquivos de Programas)" if em_arquivos_de_programas(raiz) else ""
        return ERRO, (f"Esta pasta não aceita gravação{onde}:\n  {raiz}\n"
                      "O app precisa gravar as suas partidas e o seu progresso na pasta dados.\n"
                      "Mova a pasta Xadrez inteira para Documentos (por exemplo, Documentos\\Xadrez)\n"
                      "e rode o instalar.bat de novo, de lá.")
    if no_onedrive(raiz):
        return AVISO, ("A pasta está dentro do OneDrive. O app funciona, mas o OneDrive fica copiando o banco\n"
                       "a cada lance. Se aparecer algum problema, mova a pasta Xadrez para fora do OneDrive\n"
                       "(por exemplo, C:\\Xadrez) e rode o instalar.bat de novo.")
    return OK, "A pasta aceita gravação."


def conferir_janela(webview2=None, edge=None) -> tuple[str, str]:
    if webview2 is None or edge is None:
        from app.servidor.janela import caminho_edge, webview2_instalado

        webview2 = webview2_instalado() if webview2 is None else webview2
        edge = (caminho_edge() is not None) if edge is None else edge
    if webview2:
        return OK, "O Edge WebView2 (a janela do app) está instalado."
    falta = ("Falta o \"Microsoft Edge WebView2 Runtime\", que o Windows usa para desenhar a janela do app.\n"
             f"Ele é grátis, da Microsoft: em {LINK_WEBVIEW2}\n"
             "baixe o \"Evergreen Bootstrapper\" (não precisa de administrador) e depois abra o app de novo.")
    if edge:
        return AVISO, falta + "\nEnquanto isso o app abre assim mesmo, numa janela do Microsoft Edge."
    return ERRO, falta + "\nSem ele (e sem o Microsoft Edge) o app não consegue abrir a janela."


def conferir_stockfish(exe: Path) -> tuple[str, str]:
    nome = identificar(exe, tempo_limite=15) if exe.is_file() else None
    if nome:
        return OK, f"O {nome} respondeu."
    return AVISO, ("O Stockfish (o \"cérebro\" do computador) não respondeu" +
                   ("" if exe.is_file() else " (o arquivo engines\\stockfish\\stockfish.exe sumiu)") + ".\n"
                   "Quase sempre é o antivírus, que o prendeu por engano. Abra a Segurança do Windows →\n"
                   "Proteção contra vírus e ameaças → Histórico de proteção, restaure o stockfish.exe e\n"
                   "permita-o no dispositivo; depois rode o instalar.bat de novo.\n"
                   "Sem ele o app abre, mas não dá para jogar contra o computador nem analisar partidas.")


def conferir_puzzles(dados: Path, do_pacote: Path) -> tuple[str, str]:
    resultado = preparar_puzzles(dados, do_pacote)
    if resultado == "movido":
        return OK, "Os puzzles estão prontos."
    if resultado == "ja_tinha":
        return OK, "Os puzzles já estavam prontos."
    return AVISO, ("O banco de puzzles não veio no pacote. Dá para baixá-lo pelo app, em Puzzles\n"
                   "(precisa de internet; são uns 300 MB).")


def compilar(raiz: Path) -> tuple[str, str]:
    """Grava o __pycache__ do app e das bibliotecas (o Python embutido não grava sozinho; ver iniciar.pyw).
    Medido na 7.2: ~2,4 s aqui e ~0,6 s a menos em cada abertura. Uma falha só deixa a abertura mais lenta."""
    import compileall

    try:
        certo = all([compileall.compile_dir(str(raiz / "app"), quiet=1, workers=0),
                     compileall.compile_dir(str(raiz / "python" / "Lib" / "site-packages"), quiet=1, workers=0)])
    except OSError:
        certo = False
    if certo:
        return OK, "Pronto."
    return AVISO, "Alguns arquivos não foram pré-compilados; o app abre assim mesmo (um pouco mais devagar)."


def criar_atalho(raiz: Path, destino: Path | None = None) -> tuple[str, str]:
    script = raiz / "ferramentas" / "criar_atalho.ps1"
    comando = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script),
               "-Python", str(raiz / "python" / "pythonw.exe")]
    if destino is not None:
        comando += ["-Destino", str(destino)]
    try:
        saida = subprocess.run(comando, capture_output=True, timeout=120, creationflags=SEM_JANELA)
    except (OSError, subprocess.TimeoutExpired) as erro:
        return ERRO, f"Não foi possível criar o atalho ({type(erro).__name__})."
    texto = (saida.stdout + saida.stderr).decode("utf-8", errors="replace").strip()
    if saida.returncode != 0:
        return ERRO, "Não foi possível criar o atalho na área de trabalho:\n" + texto
    linhas = [l for l in texto.splitlines() if l.strip()]
    avisos = [l for l in linhas if "AVISO" in l.upper()]
    criado = next((l for l in linhas if l.startswith("Atalho criado")), "Atalho criado.")
    return (AVISO if avisos else OK), "\n".join([criado] + avisos)


def instalar(raiz: Path = RAIZ, dados: Path | None = None, atalho: bool = True, destino_atalho: Path | None = None,
             saida=print, janela: tuple | None = None) -> int:
    """Faz os passos e escreve o que aconteceu. Devolve 0 (tudo certo ou só avisos) ou 1 (não terminou)."""
    dados = dados or raiz / "dados"
    saida(f"Xadrez {VERSAO}\n")
    resultados = []

    def passo(numero: int, titulo: str, funcao) -> str:
        saida(f"[{numero}/7] {titulo} ...")
        estado, texto = funcao()
        marca = {OK: "   ", AVISO: "   ATENÇÃO: ", ERRO: "   ERRO: "}[estado]
        primeira, *resto = texto.splitlines()
        saida(marca + primeira)
        for linha in resto:
            saida("   " + linha)
        resultados.append(estado)
        return estado

    if passo(1, "Conferindo a pasta", lambda: conferir_pasta(raiz, dados)) == ERRO:
        return 1
    passo(2, "Desbloqueando os arquivos baixados", lambda: (OK, f"{desbloquear(raiz)} arquivo(s) desbloqueado(s)."))
    passo(3, "Conferindo a janela (Edge WebView2)", lambda: conferir_janela(*(janela or (None, None))))
    passo(4, "Testando o Stockfish", lambda: conferir_stockfish(raiz / "engines" / "stockfish" / "stockfish.exe"))
    passo(5, "Preparando os puzzles", lambda: conferir_puzzles(dados, raiz / "inicial" / "puzzles.db"))
    passo(6, "Preparando o Python (para o app abrir mais rápido)", lambda: compilar(raiz))
    if atalho:
        if passo(7, "Criando o atalho na área de trabalho", lambda: criar_atalho(raiz, destino_atalho)) == ERRO:
            return 1
    saida("")
    if ERRO in resultados:
        saida("O app foi preparado, mas ainda falta resolver o ERRO acima.")
        return 1
    if AVISO in resultados:
        saida("Pronto, com avisos (veja ATENÇÃO acima). Abra o app pelo ícone \"Xadrez\" na área de trabalho.")
    else:
        saida("Pronto! Abra o app pelo ícone \"Xadrez\" na área de trabalho.")
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepara o app do pacote (sem internet).")
    parser.add_argument("--sem-atalho", action="store_true")
    parser.add_argument("--destino-atalho", type=Path, help="outra pasta para o atalho (para os testes)")
    args, _ = parser.parse_known_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    raise SystemExit(instalar(atalho=not args.sem_atalho, destino_atalho=args.destino_atalho))


if __name__ == "__main__":
    main()
