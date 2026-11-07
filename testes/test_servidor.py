from fastapi.testclient import TestClient

from app.servidor import VERSAO
from app.servidor.caminhos import WEB
from app.servidor.main import criar_app


def test_saude_sem_stockfish(tmp_path):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe")
    with TestClient(app) as cliente:
        resposta = cliente.get("/api/saude")
    assert resposta.status_code == 200
    corpo = resposta.json()
    assert corpo["versao"] == VERSAO
    assert corpo["stockfish"]["encontrado"] is False
    assert corpo["banco"]["versao_esquema"] == 1
    assert (tmp_path / "dados" / "xadrez.db").exists()
    assert (tmp_path / "dados" / "logs" / "app.log").exists()


def test_serve_a_interface_com_tipos_certos(tmp_path):
    app = criar_app(dados=tmp_path / "dados", exe_stockfish=tmp_path / "nao_existe.exe")
    with TestClient(app) as cliente:
        index = cliente.get("/")
        modulo = cliente.get("/js/app.js")
        vendor = cliente.get("/vendor/chessground/chessground.min.js")
    assert index.status_code == 200 and "<title>Xadrez</title>" in index.text
    assert modulo.headers["content-type"].startswith("text/javascript")
    assert vendor.status_code == 200
    assert index.headers["cache-control"] == "no-cache"


def test_interface_nao_usa_cdn():
    arquivos = list(WEB.glob("*.html")) + list(WEB.glob("js/**/*.js")) + list(WEB.glob("css/*.css"))
    assert arquivos
    for arquivo in arquivos:
        texto = arquivo.read_text(encoding="utf-8")
        assert "http://" not in texto and "https://" not in texto, arquivo
