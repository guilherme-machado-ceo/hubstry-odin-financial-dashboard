"""Confere o banco contra o manifesto do histórico e imprime um retrato comparável.

  python -m odin_infra.conferir <pasta do histórico>   compara cada versão com o banco
  python -m odin_infra.conferir --retrato              contagens e hashes das tabelas, em JSON
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import banco, extracao as ex
from .historico import conferir

TABELAS = {
    "snapshot": "arquivo||sha256||sha256_dados||coletado_em",
    "snapshot_commit": "commit_sha||arquivo||commit_em",
    "observacao": "serie||referencia||emitido_em||valor||unidade||natureza||preliminar||fonte_id||visto_em",
    "noticia": "url_sha256||titulo", "execucao": "id::text||status", "execucao_item": "execucao_id::text||item||status",
}


def retrato(con) -> dict:
    con.execute("SET TIME ZONE 'UTC'")
    return {t: dict(zip(("linhas", "hash"), con.execute(
        f"SELECT count(*), md5(coalesce(string_agg(h, '' ORDER BY h), '')) FROM (SELECT md5({c}) h FROM {t}) x").fetchone())) for t, c in TABELAS.items()}


def versoes_no_banco(con) -> dict:
    return {(c, a): bytes(b) for c, a, b in con.execute(
        "SELECT commit_sha, c.arquivo, conteudo FROM snapshot_commit c JOIN snapshot s ON s.id=c.snapshot_id")}


def valores_no_banco(con) -> set:
    return {(s, r.isoformat(), e, v, p) for s, r, e, v, p in con.execute(
        """SELECT serie, referencia AT TIME ZONE 'UTC', CASE WHEN emitido_em='-infinity' THEN '-infinity'
           ELSE to_char(emitido_em AT TIME ZONE 'UTC','YYYY-MM-DD"T"HH24:MI:SS') END, valor, preliminar FROM observacao""")}


def chave_do_valor(o: ex.Valor) -> tuple:
    return o.serie, o.referencia[:-6], o.emitido_em[:19], o.valor, o.preliminar


def contra_manifesto(con, pasta: Path) -> dict:
    manifesto, versoes, tudo = conferir(pasta), versoes_no_banco(con), valores_no_banco(con)
    erros, valores = [], 0
    for v in manifesto["versoes"]:
        conteudo = versoes.get((v["commit"], v["arquivo"]), b"")
        if ex.sha256(conteudo) != v["sha256"]:
            erros.append(f"{v['arquivo']}@{v['commit'][:8]}")
            continue
        chaves = [chave_do_valor(o) for o in ex.CATALOGO[v["arquivo"]][0](json.loads(conteudo))]
        valores += len(chaves)
        erros += [f"valor ausente: {c[0]} {c[1]}" for c in chaves if c not in tudo]
    return {"versoes_conferidas": len(manifesto["versoes"]), "valores_conferidos": valores, "erros": len(erros), "exemplos": erros[:5]}


def main() -> None:
    with banco.conectar() as con:
        if sys.argv[1] == "--retrato":
            print(json.dumps(retrato(con), indent=1))
            return
        r = contra_manifesto(con, Path(sys.argv[1]))
        print(json.dumps(r, ensure_ascii=False, indent=1))
        raise SystemExit(1 if r["erros"] else 0)


if __name__ == "__main__":
    main()
