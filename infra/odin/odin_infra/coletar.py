"""Executa um coletor existente do ODIN, sem alterar o algoritmo, e registra o que aconteceu.

  python -m odin_infra.coletar <diario|mercados|agro|previsao|oceano|chuva>

O coletor roda numa pasta temporária que recebe antes a última versão de cada arquivo. O
resultado só entra no banco depois do validador do próprio coletor. Saída 0: tudo certo ou
sem mudança. Saída 2: falha parcial. Saída 1: falha.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import NamedTuple

import psycopg

from . import banco

APP = Path(os.environ.get("ODIN_APP", "/app"))
PD = "public/data/"
OM = "src/data/generated/open-markets.json"
NODE = ["node", "--experimental-strip-types", "--no-warnings"]
VALIDA_COTACOES = ('const {validateQuotesFile}=await import(process.argv[1]+"/scripts/fetch-quotes.mjs");'
                   'if(!(await validateQuotesFile("public/data/quotes.json")))process.exit(1);')


class Passo(NamedTuple):
    comando: list[str]
    arquivos: dict[str, str]                    # nome no log do coletor -> arquivo
    validador: list[str] | None = None
    usa_anterior: bool = False


def py(script: str, *args: str) -> list[str]:
    return [sys.executable, str(APP / "scripts" / script), *args]


def js(script: str, *args: str) -> list[str]:
    return [*NODE, str(APP / "scripts" / script), *args]


COLETORES: dict[str, list[Passo]] = {
    "diario": [
        Passo(js("fetch-data.mjs"), {n: f"{PD}{n}.json" for n in ("crypto-market", "stablecoins", "rwa-protocols", "owid-co2", "quotes")},
              [*NODE, "--input-type=module", "-e", VALIDA_COTACOES, str(APP)]),
        Passo(js("fetch-news.mjs"), {"news": f"{PD}news.json"}),
    ],
    "mercados": [Passo(js("fetch-open-markets.mjs"), {"open-markets": OM}, js("validate-open-markets.mjs", OM, "--previous", "anterior.json"), True)],
    "agro": [Passo(py("agro/fetch_agro.py"), {"agro": f"{PD}agro.json"}, py("agro/validate_agro.py", f"{PD}agro.json"))],
    "previsao": [Passo(py("forecast/fetch_aifs.py"), {"aifs-forecast": f"{PD}aifs-forecast.json"}, py("forecast/validate_forecast.py", f"{PD}aifs-forecast.json"))],
    "oceano": [Passo(py("oisst/fetch_oisst.py"), {"enso-oisst": f"{PD}enso-oisst.json"}, py("oisst/validate_enso.py", f"{PD}enso-oisst.json"))],
    "chuva": [Passo(py("rainfall/fetch_rain.py"), {"rainfall-rj": f"{PD}rainfall-rj.json"}, py("rainfall/validate_rain.py", f"{PD}rainfall-rj.json"))],
}
REDE = re.compile(r"HTTP (?:Error )?[345]\d\d|timed? ?out|timeout|URLError|ConnectionError|fetch failed|ENOTFOUND|ECONNRE|getaddrinfo|Max retries|name resolution|urlopen error", re.I)


def classificar(texto: str) -> str:
    return "fonte_indisponivel" if REDE.search(texto) else "falhou"


def falhas_no_log(log: str) -> dict[str, tuple[str, str]]:
    """Falhas que o coletor registrou e das quais não se recuperou na mesma execução.

    Os coletores isolam cada fonte e podem terminar com código 0 mesmo quando uma delas falha.
    """
    itens: dict[str, tuple[str, str]] = {}
    for linha in log.splitlines():
        if m := re.match(r"SKIP (.+?): (.*)", linha):
            itens[m[1]] = (classificar(m[2]), m[2])
        elif m := re.match(r"(OK|FAIL) +quotes (\w+)\b(.*)", linha):
            nome = f"quotes.{m[2]}"
            if m[1] == "OK":
                itens.pop(nome, None)
            else:
                itens[nome] = (classificar(m[3]), m[3].strip())
        elif m := re.match(r"\[error\] ([\w-]+): falha na coleta \((.*)\)", linha):
            itens[f"serie.{m[1]}"] = (classificar(m[2]), m[2])
    return itens


def rodar(comando: list[str], pasta: Path) -> tuple[int, str]:
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("PG") and k not in ("DATABASE_URL", "GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY")}
    ambiente["ODIN_DATA_DIR"] = PD
    try:
        r = subprocess.run(comando, cwd=pasta, env=ambiente, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", timeout=1500)
        return r.returncode, r.stdout
    except subprocess.TimeoutExpired as e:
        return 124, f"{(e.stdout or b'').decode(errors='replace') if isinstance(e.stdout, bytes) else e.stdout or ''}\ntimeout: o coletor passou de 25 minutos"


def ultima_linha(log: str) -> str:
    linhas = [x.strip() for x in log.splitlines() if x.strip()]
    erros = [x for x in linhas if re.search(r"error|erro|bloque|falh|timeout", x, re.I)]
    return (erros or linhas or ["sem saída"])[-1][:500]


def semear(con: psycopg.Connection, pasta: Path) -> None:
    for arquivo, conteudo in con.execute("SELECT DISTINCT ON (arquivo) arquivo, conteudo FROM snapshot ORDER BY arquivo, coletado_em DESC, id DESC"):
        destino = pasta / arquivo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)


def executar_passo(con: psycopg.Connection, passo: Passo, pasta: Path, execucao: str, log: list[str]) -> dict[str, tuple[str, str | None]]:
    antes = {a: (pasta / a).read_bytes() if (pasta / a).exists() else None for a in passo.arquivos.values()}
    if passo.usa_anterior:
        principal = next(iter(passo.arquivos.values()))
        if antes[principal] is not None:
            (pasta / "anterior.json").write_bytes(antes[principal])
    codigo, saida = rodar(passo.comando, pasta)
    log.append(saida)
    if codigo:
        motivo = ultima_linha(saida)
        return {**falhas_no_log(saida), **{nome: (classificar(saida), motivo) for nome in passo.arquivos}}

    itens: dict[str, tuple[str, str | None]] = dict(falhas_no_log(saida))
    escritos = {n: a for n, a in passo.arquivos.items() if (pasta / a).exists() and (pasta / a).read_bytes() != antes[a]}
    # O validador diário cobre só as cotações, como no workflow atual.
    alvo_validador = {"quotes"} if "quotes" in passo.arquivos else set(passo.arquivos)
    if passo.validador and alvo_validador & set(escritos):
        codigo, saida_validador = rodar(passo.validador, pasta)
        log.append(saida_validador)
        if codigo:
            for nome in alvo_validador & set(escritos):
                itens[nome] = ("bloqueado_validacao", ultima_linha(saida_validador))
                del escritos[nome]
    for nome, arquivo in passo.arquivos.items():
        if nome in escritos:
            try:
                with con.transaction():
                    _, _, mudou = banco.gravar(con, arquivo, (pasta / arquivo).read_bytes(), execucao)
                itens[nome] = ("atualizado" if mudou else "inalterado", None)
            except (psycopg.Error, KeyError, TypeError, ValueError) as e:
                itens[nome] = ("falhou", f"gravação recusada: {type(e).__name__}: {e}"[:500])
        elif nome not in itens:
            itens[nome] = ("falhou", "o coletor terminou sem gravar o arquivo")
    return itens


def resumir(itens: dict[str, tuple[str, str | None]]) -> str:
    estados = {s for s, _ in itens.values()}
    bons = estados & {"atualizado", "inalterado"}
    if not bons:
        return "falha"
    if estados - bons:
        return "falha_parcial"
    return "sucesso" if "atualizado" in estados else "inalterado"


def coletar(nome: str) -> int:
    execucao, log, itens = str(uuid.uuid4()), [], {}
    with banco.conectar() as con:
        banco.migrar(con)
        con.execute("INSERT INTO execucao (id,coletor,ambiente,inicio,status) VALUES (%s,%s,%s,%s,'em_andamento')",
                    (execucao, nome, os.environ.get("ODIN_AMBIENTE", "local"), datetime.now(timezone.utc)))
        con.commit()
        pasta = Path(tempfile.mkdtemp(prefix="odin-"))
        try:
            semear(con, pasta)
            con.commit()
            for passo in COLETORES[nome]:
                itens.update(executar_passo(con, passo, pasta, execucao, log))
                con.commit()
            status = resumir(itens)
        except Exception as e:  # a execução precisa terminar registrada, qualquer que seja a causa
            con.rollback()
            status = "falha"
            itens["execucao"] = ("falhou", f"{type(e).__name__}: {e}"[:500])
        finally:
            shutil.rmtree(pasta, ignore_errors=True)
        codigo = {"sucesso": 0, "inalterado": 0, "falha_parcial": 2}.get(status, 1)
        with con.cursor() as cur:
            cur.executemany("INSERT INTO execucao_item VALUES (%s,%s,%s,%s)", [(execucao, k, s, d) for k, (s, d) in itens.items()])
        con.execute("UPDATE execucao SET fim=%s, status=%s, codigo_saida=%s, log=%s WHERE id=%s",
                    (datetime.now(timezone.utc), status, codigo, "\n".join(log)[-20000:].replace("\x00", ""), execucao))
        con.commit()
    print(f"{nome}: {status}")
    for item, (estado, detalhe) in sorted(itens.items()):
        print(f"  {item}: {estado}{' | ' + detalhe if detalhe else ''}")
    return codigo


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in COLETORES:
        raise SystemExit(__doc__)
    raise SystemExit(coletar(sys.argv[1]))
