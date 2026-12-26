"""Recupera do Git todas as versões dos 11 arquivos e carrega no banco.

  python -m odin_infra.historico exportar <pasta>   (precisa do repositório completo)
  python -m odin_infra.historico carregar <pasta>   (precisa do banco)

A pasta contém manifest.json, com commit, data, SHA-256 e tamanho de cada versão, e
COMPLETED.json, gravado por último com o hash do manifesto. É o padrão do Lexiograph Monitor:
sem o marcador, ou com qualquer divergência, nada é carregado.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from collections import Counter
from pathlib import Path

from . import extracao as ex


def git(*args: str) -> bytes:
    return subprocess.run(["git", *args], check=True, capture_output=True).stdout


def canonico(valor) -> bytes:
    return json.dumps(valor, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()


def exportar(pasta: Path) -> dict:
    if git("rev-parse", "--is-shallow-repository").strip() == b"true":
        raise SystemExit("Repositório parcial: o histórico ficaria incompleto. Use fetch-depth: 0.")
    (pasta / "blobs").mkdir(parents=True, exist_ok=True)
    versoes = []
    for arquivo in ex.CATALOGO:
        for linha in git("log", "--format=%H %cI", "--diff-filter=AMR", "--", arquivo).decode().splitlines():
            commit, quando = linha.split()
            conteudo = git("cat-file", "blob", f"{commit}:{arquivo}")
            sha = ex.sha256(conteudo)
            (pasta / "blobs" / sha).write_bytes(conteudo)
            versoes.append({"arquivo": arquivo, "commit": commit, "commit_em": quando, "sha256": sha, "bytes": len(conteudo)})
    manifesto = {"schema_version": 1, "head": git("rev-parse", "HEAD").decode().strip(), "arquivos": list(ex.CATALOGO), "versoes": versoes}
    (pasta / "manifest.json").write_text(json.dumps(manifesto, ensure_ascii=False, indent=1), encoding="utf-8")
    (pasta / "COMPLETED.json").write_text(json.dumps({"manifest_sha256": ex.sha256(canonico(manifesto))}), encoding="utf-8")
    return manifesto


def conferir(pasta: Path) -> dict:
    manifesto = json.loads((pasta / "manifest.json").read_text(encoding="utf-8"))
    marcador = json.loads((pasta / "COMPLETED.json").read_text(encoding="utf-8"))
    if marcador.get("manifest_sha256") != ex.sha256(canonico(manifesto)):
        raise SystemExit("O marcador não confirma o manifesto.")
    for sha, tamanho in {(v["sha256"], v["bytes"]) for v in manifesto["versoes"]}:
        conteudo = (pasta / "blobs" / sha).read_bytes()
        if len(conteudo) != tamanho or ex.sha256(conteudo) != sha:
            raise SystemExit(f"Conteúdo divergente do manifesto: {sha}")
    return manifesto


def carregar(pasta: Path) -> None:
    from . import banco
    manifesto = conferir(pasta)
    with banco.conectar() as con:
        banco.migrar(con)
        if senha := os.environ.get("ODIN_COLETOR_SENHA"):
            banco.criar_papel_coletor(con, senha)
        novos = 0
        for v in sorted(manifesto["versoes"], key=lambda v: (v["commit_em"], v["arquivo"])):
            sid, novo, _ = banco.gravar(con, v["arquivo"], (pasta / "blobs" / v["sha256"]).read_bytes())
            con.execute("INSERT INTO snapshot_commit VALUES (%s,%s,%s,%s) ON CONFLICT DO NOTHING", (v["commit"], v["arquivo"], v["commit_em"], sid))
            con.commit()
            novos += novo
    print(json.dumps({"versoes_no_manifesto": len(manifesto["versoes"]), "snapshots_novos": novos}))


def main() -> None:
    acao, pasta = sys.argv[1], Path(sys.argv[2])
    if acao == "exportar":
        m = exportar(pasta)
        print(json.dumps({"head": m["head"], "versoes": len(m["versoes"]), "por_arquivo": Counter(v["arquivo"] for v in m["versoes"])}, ensure_ascii=False, indent=1))
    elif acao == "carregar":
        carregar(pasta)
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
