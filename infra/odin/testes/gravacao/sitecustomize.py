"""Camada de rede dos testes (Python). Carregada pelo PYTHONPATH; o coletor não muda.

Mesmas variáveis de rede.mjs. Na reprodução, qualquer acesso fora das gravações falha na hora:
só o banco continua acessível.
"""
import hashlib
import io
import json
import os
import socket
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

MODO = os.environ.get("ODIN_REDE")
PASTA = Path(os.environ.get("ODIN_REDE_PASTA", "."))


def _sha(dados: bytes) -> str:
    return hashlib.sha256(dados).hexdigest()


def _url(pedido) -> str:
    return pedido if isinstance(pedido, str) else pedido.full_url


def _recusar_se_fora(url: str) -> None:
    if any(t == "*" or t in url for t in filter(None, os.environ.get("ODIN_REDE_FORA", "").split(","))):
        raise urllib.error.HTTPError(url, 503, "Service Unavailable", None, None)


def _gravar(real):
    def abrir(pedido, *a, **k):
        url = _url(pedido)
        _recusar_se_fora(url)
        with real(pedido, *a, **k) as r:
            corpo, tipo = r.read(), r.headers.get("content-type")
        arquivo = _sha(url.encode())[:16] + ".txt"
        (PASTA / arquivo).write_bytes(corpo)
        (PASTA / f"{arquivo}.json").write_text(json.dumps({
            "url": url, "coletado_em": datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z"),
            "http": 200, "tipo": tipo, "arquivo": arquivo, "sha256": _sha(corpo), "recorte": None, "sha256_original": _sha(corpo)}))
        return io.BytesIO(corpo)
    return abrir


def _reproduzir(pedido, *_a, **_k):
    url = _url(pedido)
    _recusar_se_fora(url)
    r = next((x for x in json.loads((PASTA / "manifesto.json").read_text(encoding="utf-8"))["respostas"] if x["url"] == url), None)
    if r is None:
        raise urllib.error.URLError(f"sem resposta gravada para {url}")
    corpo = (PASTA / r["arquivo"]).read_bytes()
    if _sha(corpo) != r["sha256"]:
        raise RuntimeError(f"gravação alterada: {r['arquivo']}")
    return io.BytesIO(corpo)


def _so_o_banco(real):
    def resolver(host, *a, **k):
        if host in (os.environ.get("PGHOST"), "localhost", "127.0.0.1"):
            return real(host, *a, **k)
        raise socket.gaierror(socket.EAI_NONAME, f"Temporary failure in name resolution (teste sem rede): {host}")
    return resolver


if MODO == "gravar":
    urllib.request.urlopen = _gravar(urllib.request.urlopen)
elif MODO == "reproduzir":
    urllib.request.urlopen = _reproduzir
    socket.getaddrinfo = _so_o_banco(socket.getaddrinfo)
    _dormir = time.sleep
    time.sleep = lambda s: _dormir(min(s, 0.01))  # as pausas entre tentativas não precisam correr de verdade
