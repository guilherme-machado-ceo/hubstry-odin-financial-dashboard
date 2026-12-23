"""Confere o banco contra o manifesto do histórico e imprime um retrato comparável.

O retrato cobre todas as colunas de todas as tabelas, inclusive o conteúdo original dos
arquivos, e também a estrutura: colunas, restrições, índices e visões. Tudo em SHA-256.

  python -m odin_infra.conferir <pasta do histórico>   compara cada versão com o banco
  python -m odin_infra.conferir --retrato              SHA-256 de todas as tabelas e da estrutura, em JSON
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from . import banco, extracao as ex
from .historico import conferir

RESUMO = "SELECT count(*), encode(sha256(convert_to(coalesce(string_agg(h, '' ORDER BY h), ''), 'UTF8')), 'hex') FROM ({}) x(h)"
ESTRUTURA = """
  SELECT concat_ws('|', 'coluna', table_name, column_name, ordinal_position, data_type, is_nullable, column_default, is_identity)
    FROM information_schema.columns WHERE table_schema = 'odin'
  UNION ALL SELECT concat_ws('|', 'restricao', conrelid::regclass, conname, pg_get_constraintdef(oid)) FROM pg_constraint WHERE connamespace = 'odin'::regnamespace
  UNION ALL SELECT concat_ws('|', 'indice', indexdef) FROM pg_indexes WHERE schemaname = 'odin'
  UNION ALL SELECT concat_ws('|', 'visao', viewname, definition) FROM pg_views WHERE schemaname = 'odin'"""


def retrato(con) -> dict:
    con.execute("SET TIME ZONE 'UTC'")
    con.execute("SET extra_float_digits = 3")
    tabelas = [t for (t,) in con.execute("SELECT tablename FROM pg_tables WHERE schemaname='odin' ORDER BY 1")]
    # linha::text inclui todas as colunas, na ordem da tabela.
    consultas = {t: f"SELECT encode(sha256(convert_to(t::text, 'UTF8')), 'hex') FROM odin.{t} t" for t in tabelas}
    return {nome: dict(zip(("linhas", "sha256"), con.execute(RESUMO.format(sql)).fetchone()))
            for nome, sql in {**consultas, "(estrutura)": ESTRUTURA}.items()}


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
