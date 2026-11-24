"""Janela do app: pywebview (Edge WebView2) carregando a URL do servidor local.

Plano B: se o WebView2 faltar ou o pywebview falhar, abre o Edge em modo --app
(janela sem barra de endereço), com um perfil próprio dentro de dados/edge.
O tamanho e a posição da janela ficam guardados em dados/config.json.
"""

import ctypes
import ctypes.wintypes
import logging
import os
import subprocess
import threading
import time
import winreg
from pathlib import Path

from .caminhos import WEB
from .config import atualizar_config, carregar_config
from .instancia import encontrar_janela, inicio_do_processo

log = logging.getLogger(__name__)

TITULO = "Xadrez"
ICONE = WEB / "img" / "icone.ico"
TAMANHO_MINIMO = (900, 620)
WEBVIEW2_RUNTIME = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"


def webview2_instalado() -> bool:
    """Confere no registro se o Edge WebView2 Runtime está instalado (por máquina ou por usuário)."""
    chaves = [
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_RUNTIME}"),
        (winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_RUNTIME}"),
        (winreg.HKEY_CURRENT_USER, rf"SOFTWARE\Microsoft\EdgeUpdate\Clients\{WEBVIEW2_RUNTIME}"),
    ]
    for raiz, caminho in chaves:
        try:
            with winreg.OpenKey(raiz, caminho) as chave:
                versao, _ = winreg.QueryValueEx(chave, "pv")
                if versao and versao != "0.0.0.0":
                    return True
        except OSError:
            continue
    return False


def caminho_edge() -> str | None:
    for raiz in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
        try:
            with winreg.OpenKey(raiz, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\msedge.exe") as chave:
                caminho, _ = winreg.QueryValueEx(chave, "")
                if caminho and Path(caminho).is_file():
                    return caminho
        except OSError:
            continue
    for pasta in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles")):
        if pasta:
            caminho = Path(pasta) / "Microsoft" / "Edge" / "Application" / "msedge.exe"
            if caminho.is_file():
                return str(caminho)
    return None


class Geometria:
    """Tamanho e posição da janela, lidos e gravados em config.json."""

    def __init__(self, arquivo_config: Path):
        self.arquivo_config = arquivo_config
        janela = carregar_config(arquivo_config)["janela"]
        self.largura = janela.get("largura")
        self.altura = janela.get("altura")
        self.x = janela.get("x")
        self.y = janela.get("y")
        self.maximizada = bool(janela.get("maximizada"))
        self.minimizada = False
        self.minimo = TAMANHO_MINIMO

    def ajustar_a_tela(self, telas: list, area: tuple[int, int, int, int]) -> None:
        """Define um tamanho confortável na primeira vez, cabendo na área útil da tela
        (sem a barra de tarefas), e centraliza a janela se a posição salva não estiver visível.

        O tamanho mínimo também cabe na área útil: num notebook de 1366×768 com escala de 125% a área útil
        tem ~1093×582 pixels lógicos (com 150%, ~911×485), menos que os 620 de altura do mínimo; sem isso a
        parte de baixo da janela ficaria fora da tela (7.2)."""
        ax, ay, alargura, aaltura = area
        self.minimo = (min(TAMANHO_MINIMO[0], alargura), min(TAMANHO_MINIMO[1], aaltura))
        if not self.largura or not self.altura:
            self.largura, self.altura = 1240, 860
        self.largura = max(min(self.largura, alargura), self.minimo[0])
        self.altura = max(min(self.altura, aaltura), self.minimo[1])
        if self.x is not None and self.y is not None:
            visivel = any(
                t.x <= self.x + 100 <= t.x + t.width and t.y <= self.y + 20 <= t.y + t.height for t in telas
            )
            if visivel:
                return
        self.x = ax + max(0, (alargura - self.largura) // 2)
        self.y = ay + max(0, (aaltura - self.altura) // 2)

    def salvar(self) -> None:
        janela = {
            "largura": self.largura,
            "altura": self.altura,
            "x": self.x,
            "y": self.y,
            "maximizada": self.maximizada,
        }
        try:
            # Sob a trava do config.json: a lista dos perfis (8.3) também mora nele
            atualizar_config(self.arquivo_config, lambda config: config.__setitem__("janela", janela))
        except OSError:
            log.exception("Não foi possível salvar o tamanho da janela")

    # Eventos da janela do pywebview
    # Em tela cheia (modo apresentação, 8.1) o pywebview maximiza e restaura a janela por conta própria:
    # esses eventos não mudam o que é lembrado
    def ao_maximizar(self):
        if not _cheia:
            self.maximizada, self.minimizada = True, False

    def ao_minimizar(self):
        self.minimizada = True

    def ao_restaurar(self):
        if not _cheia:
            self.maximizada, self.minimizada = False, False

    def ao_redimensionar(self, largura, altura):
        # Em tela cheia (modo apresentação, 8.1) o tamanho não é o da janela: não é lembrado
        if not self.maximizada and not self.minimizada and not _cheia:
            self.largura, self.altura = largura, altura

    def ao_mover(self, x, y):
        # Minimizada, o Windows põe a janela em -32000
        if not self.maximizada and not self.minimizada and not _cheia and x > -10000 and y > -10000:
            self.x, self.y = x, y


def area_util() -> tuple[int, int, int, int]:
    """Área útil da tela principal (sem a barra de tarefas), em pixels lógicos: x, y, largura, altura."""
    SPI_GETWORKAREA = 0x30
    retangulo = ctypes.wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(retangulo), 0)
    try:
        escala = ctypes.windll.user32.GetDpiForSystem() / 96
    except AttributeError:
        escala = 1
    # Se o processo não for "DPI aware", o Windows já devolve valores lógicos e a escala é 1
    return tuple(int(v / escala) for v in (
        retangulo.left, retangulo.top, retangulo.right - retangulo.left, retangulo.bottom - retangulo.top,
    ))


def aplicar_icone(titulo: str = TITULO) -> None:
    """Põe o ícone do app na janela (o padrão seria o ícone do Python)."""
    if not ICONE.is_file():
        return
    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = ctypes.c_void_p
    user32.SendMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p]
    hwnd = encontrar_janela(os.getpid(), titulo)
    if hwnd is None:
        return
    IMAGE_ICON, LR_LOADFROMFILE, WM_SETICON = 1, 0x10, 0x80
    for tipo, tamanho in ((1, 32), (0, 16)):  # ICON_BIG, ICON_SMALL
        hicon = user32.LoadImageW(None, str(ICONE), IMAGE_ICON, tamanho, tamanho, LR_LOADFROMFILE)
        if hicon:
            user32.SendMessageW(hwnd, WM_SETICON, tipo, hicon)


def registrar_tempo_de_abertura(rotulo: str) -> None:
    """Grava no log quanto tempo passou desde que o processo abriu (o clique no atalho)."""
    inicio = inicio_do_processo()
    if inicio is not None:
        log.info("%s %.2f s depois de abrir o processo", rotulo, time.time() - inicio)


# A janela do pywebview aberta agora (para a tela cheia do modo apresentação, 8.1) e se ela está em tela cheia.
# O servidor roda no mesmo processo (iniciar.pyw), então a rota chama `tela_cheia` direto.
_janela = None
_cheia = False
_trava_cheia = threading.Lock()


def tela_cheia(ligar: bool) -> bool | None:
    """Põe (ou tira) a janela do pywebview em tela cheia. Devolve o estado novo, ou None se o app não está na
    janela do pywebview (no Edge do plano B ou no navegador, a página usa a tela cheia do próprio navegador)."""
    global _cheia
    with _trava_cheia:
        if _janela is None:
            return None
        if ligar and not _cheia:
            _cheia = True  # antes: o pywebview maximiza a janela ao entrar, e isso não é a escolha do usuário
            _janela.toggle_fullscreen()
        elif not ligar and _cheia:
            _janela.toggle_fullscreen()
            _cheia = False
        return _cheia


def _ao_fechar_janela() -> None:
    global _janela, _cheia
    _janela, _cheia = None, False


def abrir_pywebview(url: str, arquivos: dict) -> None:
    import webview  # importado só aqui: carregar o pythonnet é lento

    geometria = Geometria(arquivos["config"])
    try:
        geometria.ajustar_a_tela(webview.screens, area_util())
    except Exception:
        log.exception("Não foi possível ler o tamanho da tela")
        geometria.largura, geometria.altura = geometria.largura or 1200, geometria.altura or 760

    janela = webview.create_window(
        TITULO,
        url,
        width=geometria.largura,
        height=geometria.altura,
        x=geometria.x,
        y=geometria.y,
        min_size=geometria.minimo,
        maximized=geometria.maximizada,
        background_color="#F4F1EA",
        text_select=False,
    )
    janela.events.maximized += geometria.ao_maximizar
    janela.events.minimized += geometria.ao_minimizar
    janela.events.restored += geometria.ao_restaurar
    janela.events.resized += geometria.ao_redimensionar
    janela.events.moved += geometria.ao_mover
    janela.events.closing += geometria.salvar
    janela.events.closed += _ao_fechar_janela
    global _janela
    _janela = janela
    janela.events.shown += lambda: threading.Timer(0.3, aplicar_icone).start()
    janela.events.shown += lambda: registrar_tempo_de_abertura("Janela visível")
    # "loaded" = a página (index.html e os módulos) carregou: a partir daqui a tela inicial se desenha
    janela.events.loaded += lambda: registrar_tempo_de_abertura("Janela pronta (página carregada)")

    # private_mode=False só para a pasta do WebView2 ficar em dados/webview (e não no %TEMP%).
    # O app não guarda nada importante no navegador: tudo fica no banco e no config.json.
    webview.start(
        gui="edgechromium",
        private_mode=False,
        storage_path=str(arquivos["webview"]),
        debug=os.environ.get("XADREZ_DEBUG") == "1",
    )


def abrir_edge_app(url: str, arquivos: dict) -> bool:
    """Plano B: Edge em modo app. Espera a janela fechar. Devolve False se não achar o Edge."""
    edge = caminho_edge()
    if edge is None:
        return False
    geometria = Geometria(arquivos["config"])
    largura, altura = geometria.largura or 1200, geometria.altura or 820
    comando = [
        edge,
        f"--app={url}",
        f"--user-data-dir={arquivos['edge']}",  # perfil próprio: o processo vive até a janela fechar
        f"--window-size={largura},{altura}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-sync",
    ]
    log.info("Abrindo no Edge em modo app")
    subprocess.run(comando)
    return True


def abrir_janela(url: str, arquivos: dict) -> None:
    """Abre a janela e só retorna quando o usuário a fechar."""
    forcar_edge = os.environ.get("XADREZ_JANELA") == "edge"
    if not forcar_edge and webview2_instalado():
        try:
            abrir_pywebview(url, arquivos)
            return
        except Exception:
            log.exception("Falha ao abrir a janela com o WebView2; tentando o plano B (Edge)")
    elif not forcar_edge:
        log.warning("Edge WebView2 Runtime não encontrado; usando o plano B (Edge)")

    if not abrir_edge_app(url, arquivos):
        raise RuntimeError("Nem o WebView2 nem o Microsoft Edge foram encontrados.")
