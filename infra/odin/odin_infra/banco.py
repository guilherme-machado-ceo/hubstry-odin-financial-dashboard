"""Gravação idempotente no PostgreSQL."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path

import psycopg
import psycopg.sql

from . import extracao as ex

SQL = Path(__file__).resolve().parent.parent / "sql"


def conectar() -> psycopg.Connection:
    # Sem DATABASE_URL, a libpq usa as variáveis PG* (PGHOST, PGUSER, PGPASSWORD...).
    # O banco pode estar subindo ou sendo reiniciado: espera até um minuto antes de desistir.
    limite = time.monotonic() + 60
    while True:
        try:
            return psycopg.connect(os.environ.get("DATABASE_URL", ""), options="-c search_path=odin", connect_timeout=10)
        except psycopg.OperationalError:
            if time.monotonic() > limite:
                raise
            time.sleep(3)


def migrar(con: psycopg.Connection) -> None:
    con.execute("SELECT pg_advisory_xact_lock(20261223)")
    for arquivo in sorted(SQL.glob("*.sql")):
        con.execute(arquivo.read_text(encoding="utf-8"))
    with con.cursor() as cur:
        cur.executemany(
            "INSERT INTO odin.fonte VALUES (%s,%s,%s,%s) ON CONFLICT (id) DO UPDATE SET nome=EXCLUDED.nome, url=EXCLUDED.url, licenca=EXCLUDED.licenca",
            [(k, *v) for k, v in ex.FONTES.items()])
    con.commit()
    con.execute("SET search_path = odin")


# O coletor lê tudo e acrescenta; só altera o andamento da execução e a data da última coleta de um valor.
PERMISSOES = """
  GRANT USAGE ON SCHEMA odin TO odin_coletor;
  GRANT SELECT ON ALL TABLES IN SCHEMA odin TO odin_coletor;
  GRANT INSERT ON odin.execucao, odin.execucao_item, odin.snapshot, odin.observacao, odin.noticia TO odin_coletor;
  GRANT UPDATE (fim, status, codigo_saida, log) ON odin.execucao TO odin_coletor;
  GRANT UPDATE (visto_em) ON odin.observacao TO odin_coletor;"""


def criar_papel_coletor(con: psycopg.Connection, senha: str) -> None:
    """Cria o usuário dos coletores, que não é dono das tabelas e não altera o esquema."""
    if not con.execute("SELECT 1 FROM pg_roles WHERE rolname='odin_coletor'").fetchone():
        con.execute("CREATE ROLE odin_coletor NOSUPERUSER NOCREATEDB NOCREATEROLE")
    con.execute(psycopg.sql.SQL("ALTER ROLE odin_coletor LOGIN PASSWORD {}").format(psycopg.sql.Literal(senha)))
    con.execute(PERMISSOES)
    con.commit()


INSERIR_SNAPSHOT = """INSERT INTO snapshot (arquivo,sha256,sha256_dados,bytes,coletado_em,conteudo,execucao_id)
                      VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id"""


def _gravar_valores(con: psycopg.Connection, valores, sid: int, quando: str) -> None:
    linhas = {(v.serie, v.referencia, v.emitido_em, v.valor, v.preliminar): v for v in valores}
    con.execute("CREATE TEMP TABLE IF NOT EXISTS carga (LIKE odin.observacao) ON COMMIT DELETE ROWS")
    con.execute("TRUNCATE carga")
    with con.cursor().copy("COPY carga (serie,referencia,emitido_em,valor,unidade,natureza,preliminar,fonte_id,snapshot_id,visto_em) FROM STDIN") as copia:
        for v in linhas.values():
            copia.write_row((*v, sid, quando))
    con.execute("""INSERT INTO observacao SELECT * FROM carga
                   ORDER BY serie, referencia, emitido_em, valor, preliminar  -- ordem única: evita impasse entre arquivos
                   ON CONFLICT (serie,referencia,emitido_em,valor,preliminar)
                   DO UPDATE SET visto_em = greatest(observacao.visto_em, EXCLUDED.visto_em)""")


def _gravar_noticias(con: psycopg.Connection, noticias, sid: int) -> None:
    for n in noticias:
        con.execute("INSERT INTO noticia VALUES (%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING",
                    (ex.sha256(n.url.encode()), n.titulo, n.url, n.veiculo, n.publicado_em, n.tema, sid))


def gravar(con: psycopg.Connection, arquivo: str, conteudo: bytes, execucao: str | None = None) -> tuple[int, bool, bool]:
    """Grava o arquivo e seus valores numa transação do chamador.

    Devolve (id do snapshot, é novo, dados mudaram em relação à coleta anterior).
    """
    if arquivo not in ex.CATALOGO:
        raise ValueError(f"arquivo fora do catálogo: {arquivo}")
    payload = json.loads(conteudo)
    sha, dados, quando = ex.sha256(conteudo), ex.sha256_dados(payload), ex.coletado_em(payload)
    # Uma gravação por arquivo de cada vez, até o fim da transação. Quem espera encontra o
    # snapshot já gravado e o trata como repetido, em vez de falhar na restrição UNIQUE.
    con.execute("SELECT pg_advisory_xact_lock(hashtextextended(%s, 20261223))", (arquivo,))
    existente = con.execute("SELECT id FROM snapshot WHERE arquivo=%s AND sha256=%s", (arquivo, sha)).fetchone()
    if existente:
        return existente[0], False, False
    anterior = con.execute("SELECT sha256_dados FROM snapshot WHERE arquivo=%s AND coletado_em<=%s ORDER BY coletado_em DESC, id DESC LIMIT 1",
                           (arquivo, quando)).fetchone()
    sid = con.execute(INSERIR_SNAPSHOT, (arquivo, sha, dados, len(conteudo), quando, conteudo, execucao)).fetchone()[0]
    valores, noticias = ex.CATALOGO[arquivo]
    _gravar_valores(con, valores(payload), sid, quando)
    _gravar_noticias(con, noticias(payload), sid)
    return sid, True, anterior != (dados,)
