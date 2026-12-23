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


def contra_manifesto(con, pasta: Path) -> dict:
    manifesto, erros, valores = conferir(pasta), [], 0
    no_banco = {(c, a): (s, bytes(b)) for c, a, s, b in con.execute(
        "SELECT commit_sha, c.arquivo, sha256, conteudo FROM snapshot_commit c JOIN snapshot s ON s.id=c.snapshot_id")}
    tudo = {(s, r.isoformat(), str(e), v, p) for s, r, e, v, p in con.execute(
        "SELECT serie, referencia AT TIME ZONE 'UTC', CASE WHEN emitido_em='-infinity' THEN '-infinity' ELSE to_char(emitido_em AT TIME ZONE 'UTC','YYYY-MM-DD\"T\"HH24:MI:SS') END, valor, preliminar FROM observacao")}
    for v in manifesto["versoes"]:
        achado = no_banco.get((v["commit"], v["arquivo"]))
        if not achado or achado[0] != v["sha256"] or ex.sha256(achado[1]) != v["sha256"]:
            erros.append(f"{v['arquivo']}@{v['commit'][:8]}")
            continue
        for o in ex.CATALOGO[v["arquivo"]][0](json.loads(achado[1])):
            valores += 1
            if (o.serie, o.referencia[:-6], o.emitido_em[:19] if o.emitido_em != "-infinity" else o.emitido_em, o.valor, o.preliminar) not in tudo:
                erros.append(f"valor ausente: {o.serie} {o.referencia}")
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
