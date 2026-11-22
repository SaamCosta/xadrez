"""Logs em arquivo (dados/logs/app.log), com rotação. O app roda sem terminal."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

FORMATO = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def configurar_logs(pasta: Path, nivel: int = logging.INFO) -> Path:
    pasta.mkdir(parents=True, exist_ok=True)
    arquivo = pasta / "app.log"
    raiz = logging.getLogger()
    # Evita duplicar o handler se for chamado mais de uma vez
    for handler in raiz.handlers:
        if isinstance(handler, RotatingFileHandler) and Path(handler.baseFilename) == arquivo.resolve():
            return arquivo
    handler = RotatingFileHandler(arquivo, maxBytes=1_000_000, backupCount=5, encoding="utf-8")
    handler.setFormatter(logging.Formatter(FORMATO))
    raiz.addHandler(handler)
    raiz.setLevel(nivel)
    # O log de cada requisição HTTP é ruído; só avisos e erros
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    # O httpx registra cada pedido (e o httpcore, em DEBUG, os detalhes da conexão). Os pedidos à IA
    # levam a chave no cabeçalho: nada disso vai para o log, só avisos e erros (sem cabeçalhos nem corpo)
    for nome in ("httpx", "httpcore"):
        logging.getLogger(nome).setLevel(logging.WARNING)
    return arquivo
