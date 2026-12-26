"""Leva a cópia do banco para fora do cluster.

  python -m odin_infra.copia <pasta com um .dump>

ODIN_COPIA_DESTINO define o lugar: gs://bucket/pasta, s3://bucket/pasta ou uma pasta local.
Nenhuma chave fica no cluster: a identidade vem do próprio pod (Workload Identity no Google,
EKS Pod Identity na AWS). O arquivo .sha256 é enviado por último e marca a cópia completa.
"""
from __future__ import annotations

import json
import os
import shutil
import sys
import urllib.parse
import urllib.request
from pathlib import Path

from .extracao import sha256

METADADOS = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/token"
MANTER_LOCAIS = 14


def enviar_gcs(balde: str, nome: str, dados: bytes) -> None:
    pedido = urllib.request.Request(METADADOS, headers={"Metadata-Flavor": "Google"})
    with urllib.request.urlopen(pedido, timeout=30) as r:
        token = json.load(r)["access_token"]
    url = f"https://storage.googleapis.com/upload/storage/v1/b/{balde}/o?uploadType=media&name={urllib.parse.quote(nome, safe='')}"
    pedido = urllib.request.Request(url, data=dados, method="POST",
                                    headers={"Authorization": f"Bearer {token}", "Content-Type": "application/octet-stream"})
    with urllib.request.urlopen(pedido, timeout=300) as r:
        if int(json.load(r)["size"]) != len(dados):
            raise RuntimeError("tamanho gravado diferente do enviado")


def enviar_s3(balde: str, nome: str, dados: bytes) -> None:
    import boto3
    boto3.client("s3").put_object(Bucket=balde, Key=nome, Body=dados)


def enviar_pasta(pasta: Path, nome: str, dados: bytes) -> None:
    (pasta / f".{nome}").write_bytes(dados)
    shutil.move(pasta / f".{nome}", pasta / nome)
    for velho in sorted(pasta.glob("odin-*.dump"), reverse=True)[MANTER_LOCAIS:]:
        velho.unlink()
        velho.with_name(velho.name + ".sha256").unlink(missing_ok=True)


def enviar(destino: str, nome: str, dados: bytes) -> None:
    u = urllib.parse.urlsplit(destino)
    if u.scheme in ("gs", "s3"):
        {"gs": enviar_gcs, "s3": enviar_s3}[u.scheme](u.netloc, f"{u.path.strip('/')}/{nome}".lstrip("/"), dados)
    else:
        enviar_pasta(Path(destino), nome, dados)


def main() -> None:
    destino = os.environ["ODIN_COPIA_DESTINO"]
    for arquivo in sorted(Path(sys.argv[1]).glob("odin-*.dump")):
        dados = arquivo.read_bytes()
        marca = f"{sha256(dados)}  {arquivo.name}\n"
        enviar(destino, arquivo.name, dados)
        enviar(destino, arquivo.name + ".sha256", marca.encode())
        print(marca, end="")


if __name__ == "__main__":
    main()
