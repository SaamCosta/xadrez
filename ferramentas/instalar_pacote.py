"""Instalação do pacote dos amigos (7.2), chamada pelo instalar.bat quando a pasta tem o Python embutido.

Sem internet, sem Python instalado e sem administrador:
1. confere se a pasta aceita gravação (em "Arquivos de Programas" não aceita);
2. confere se o app está fechado (a trava dados/app.lock, presa até o fim) e, se já houver dados, guarda um
   backup "antes-de-atualizar" (7.3: este é também o caminho da versão nova extraída por cima);
3. tira a "marca da internet" dos arquivos extraídos do .zip (sem isso a janela do app não abre);
4. apaga os arquivos de uma versão anterior que saíram do app e confere os outros com o manifesto.json (7.3);
5. confere o Edge WebView2 (a janela do app) e o Edge (o plano B);
6. testa o Stockfish (um antivírus pode tê-lo prendido);
7. leva o banco de puzzles que vem no pacote para dados/ (ou apaga o do pacote, se dados/ já tem um);
8. pré-compila os fontes Python (o __pycache__), para o app abrir mais rápido;
9. cria o atalho "Xadrez" na área de trabalho (com o AppUserModelID, para fixar na barra de tarefas).

Uso: python\\python.exe ferramentas\\instalar_pacote.py [--sem-atalho] [--destino-atalho <pasta>]
(o instalar.bat repassa o que receber; o /silencioso é dele e é ignorado aqui). O atualizar_pacote.py usa a
função `instalar` na pasta instalada, depois de copiar para lá os arquivos da versão nova.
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

from app.servidor import VERSAO, backup, perfis  # noqa: E402
from app.servidor.instancia import Trava  # noqa: E402
from app.servidor.pacote import (conferir_arquivos, desbloquear, ler_manifesto, limpar_velhos,  # noqa: E402
                                 preparar_puzzles)
from app.servidor.stockfish import SEM_JANELA, identificar  # noqa: E402

LINK_WEBVIEW2 = "https://developer.microsoft.com/microsoft-edge/webview2/"
OK, AVISO, ERRO = "ok", "aviso", "erro"
TOTAL_DE_PASSOS = 9
APP_ABERTO = ("O app de Xadrez está aberto. Feche a janela dele (e espere uns segundos) e rode este arquivo\n"
              "de novo. Nada foi mudado.")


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


def guardar_backup(dados: Path) -> tuple[str, str]:
    """Antes de trocar os arquivos (ou de reinstalar), uma cópia dos dados como estão: o backup de sempre (6.1)."""
    # Antes da 8.3 o banco ficava em dados/xadrez.db; com perfis, um em cada dados/perfis/<id>
    if not perfis.tem_dados(dados):
        return OK, "Primeira instalação: ainda não há dados para guardar."
    try:
        criado = backup.fazer_backup(dados, "antes-de-atualizar")
    except backup.ErroBackup as erro:
        return ERRO, (f"{erro}\nPara não arriscar as suas partidas, nada foi mudado. Feche o app e rode de novo;\n"
                      "se continuar, mande uma foto desta janela.")
    return OK, f"Guardado em dados\\backups\\{criado['nome']}."


def conferir_arquivos_do_app(raiz: Path, manifesto_antigo: dict | None = None) -> tuple[str, str]:
    """Apaga o que saiu do app numa versão nova e confere o resto com o manifesto do pacote."""
    manifesto = ler_manifesto(raiz)
    if manifesto is None:
        return AVISO, "O pacote veio sem a lista de arquivos (manifesto.json); não deu para conferir os arquivos."
    apagados = limpar_velhos(raiz, manifesto, manifesto_antigo)
    diferentes = conferir_arquivos(raiz, manifesto)
    if diferentes:
        exemplos = "\n".join(f"  {d}" for d in diferentes[:5]) + ("\n  …" if len(diferentes) > 5 else "")
        return ERRO, (f"{len(diferentes)} arquivo(s) do app faltam ou estão diferentes do pacote:\n{exemplos}\n"
                      "Se você extraiu o .zip por cima, o Windows pode ter pulado arquivos (\"Ignorar\").\n"
                      "Extraia de novo escolhendo \"Substituir os arquivos no destino\", ou use o atualizar.bat\n"
                      "que vem na pasta da versão nova.")
    texto = f"{len(manifesto['arquivos'])} arquivos conferidos."
    if apagados:
        texto += f" {len(apagados)} arquivo(s) de uma versão anterior apagado(s)."
    return OK, texto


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
        # Uma versão nova extraída por cima traz o puzzles.db de novo: o de dados/ fica e o do pacote sai (50 MB)
        try:
            do_pacote.unlink(missing_ok=True)
        except OSError:
            pass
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
             saida=print, janela: tuple | None = None, trava_presa: bool = False, ja_tem_backup: bool = False,
             manifesto_antigo: dict | None = None, titulo: str | None = None, final: str | None = None) -> int:
    """Faz os passos e escreve o que aconteceu. Devolve 0 (tudo certo ou só avisos) ou 1 (não terminou).

    O atualizar_pacote.py chama com `trava_presa` (ele já segura a trava do app), `ja_tem_backup`, o manifesto da
    versão que estava instalada (para apagar da raiz o que saiu) e os textos do começo e do fim."""
    dados = dados or raiz / "dados"
    saida((titulo or f"Xadrez {VERSAO}") + "\n")
    resultados = []

    def passo(numero: int, titulo_passo: str, funcao) -> str:
        saida(f"[{numero}/{TOTAL_DE_PASSOS}] {titulo_passo} ...")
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
    # O app aberto prende os arquivos e o banco: nada muda até ele fechar (a trava fica presa até o fim)
    trava = None
    if not trava_presa:
        trava = Trava(dados / "app.lock")
        if not trava.adquirir():
            passo(2, "Conferindo se o app está fechado", lambda: (ERRO, APP_ABERTO))
            return 1
    try:
        if ja_tem_backup:
            passo(2, "Guardando um backup dos seus dados", lambda: (OK, "Feito antes de trocar os arquivos."))
        elif passo(2, "Guardando um backup dos seus dados", lambda: guardar_backup(dados)) == ERRO:
            return 1
        passo(3, "Desbloqueando os arquivos baixados",
              lambda: (OK, f"{desbloquear(raiz)} arquivo(s) desbloqueado(s)."))
        if passo(4, "Conferindo os arquivos do app", lambda: conferir_arquivos_do_app(raiz, manifesto_antigo)) == ERRO:
            return 1
        passo(5, "Conferindo a janela (Edge WebView2)", lambda: conferir_janela(*(janela or (None, None))))
        passo(6, "Testando o Stockfish", lambda: conferir_stockfish(raiz / "engines" / "stockfish" / "stockfish.exe"))
        passo(7, "Preparando os puzzles", lambda: conferir_puzzles(dados, raiz / "inicial" / "puzzles.db"))
        passo(8, "Preparando o Python (para o app abrir mais rápido)", lambda: compilar(raiz))
        if atalho:
            if passo(9, "Criando o atalho na área de trabalho", lambda: criar_atalho(raiz, destino_atalho)) == ERRO:
                return 1
    finally:
        if trava is not None:
            trava.liberar()
    saida("")
    fim = final or "Abra o app pelo ícone \"Xadrez\" na área de trabalho."
    if ERRO in resultados:
        saida("O app foi preparado, mas ainda falta resolver o ERRO acima.")
        return 1
    if AVISO in resultados:
        saida(f"Pronto, com avisos (veja ATENÇÃO acima). {fim}")
    else:
        saida(f"Pronto! {fim}")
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
