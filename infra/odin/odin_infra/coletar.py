"""Executa um coletor existente do ODIN, sem alterar o algoritmo, e registra o que aconteceu.

  python -m odin_infra.coletar <diario|mercados|agro|previsao|oceano|chuva>

O coletor roda numa pasta temporária que recebe antes a última versão de cada arquivo. O
resultado só entra no banco depois do validador do próprio coletor. O esquema já precisa existir
(quem cria é a carga do histórico); aqui não há permissão para alterá-lo. Saída 0: tudo certo ou
sem mudança. Saída 2: falha parcial. Saída 1: falha.
"""
from __future__ import annotations

import os
import re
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


def _skip(m):
    return m[1], (classificar(m[2]), m[2])


def _cotacao(m):
    return f"quotes.{m[2]}", None if m[1] == "OK" else (classificar(m[3]), m[3].strip())


def _serie(m):
    return f"serie.{m[1]}", (classificar(m[2]), m[2])


PADROES = [(re.compile(r"SKIP (.+?): (.*)"), _skip), (re.compile(r"(OK|FAIL) +quotes (\w+)\b(.*)"), _cotacao),
           (re.compile(r"\[error\] ([\w-]+): falha na coleta \((.*)\)"), _serie)]


def falhas_no_log(log: str) -> dict[str, tuple[str, str]]:
    """Falhas que o coletor registrou e das quais não se recuperou na mesma execução.

    Os coletores isolam cada fonte e podem terminar com código 0 mesmo quando uma delas falha.
    """
    achados = [ler(m) for linha in log.splitlines() for padrao, ler in PADROES if (m := padrao.match(linha))]
    return {nome: falha for nome, falha in dict(achados).items() if falha}


def rodar(comando: list[str], pasta: Path) -> tuple[int, str]:
    ambiente = {k: v for k, v in os.environ.items() if not k.startswith("PG") and k not in ("DATABASE_URL", "GITHUB_ACTIONS", "GITHUB_STEP_SUMMARY")}
    ambiente["ODIN_DATA_DIR"] = PD
    r = subprocess.run(["timeout", "1500", *comando], cwd=pasta, env=ambiente, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
    return r.returncode, r.stdout + ("\ntimeout: o coletor passou de 25 minutos" if r.returncode == 124 else "")


def ultima_linha(log: str) -> str:
    linhas = [x.strip() for x in log.splitlines() if x.strip()]
    erros = [x for x in linhas if re.search(r"error|erro|bloque|falh|timeout", x, re.I)]
    return (erros or linhas or ["sem saída"])[-1][:500]


def semear(con: psycopg.Connection, pasta: Path) -> None:
    for arquivo, conteudo in con.execute("SELECT DISTINCT ON (arquivo) arquivo, conteudo FROM snapshot ORDER BY arquivo, coletado_em DESC, id DESC"):
        destino = pasta / arquivo
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(conteudo)


Itens = dict[str, tuple[str, "str | None"]]


def ler(caminho: Path) -> bytes | None:
    return caminho.read_bytes() if caminho.exists() else None


def registrar(con: psycopg.Connection, arquivo: str, conteudo: bytes, execucao: str) -> tuple[str, str | None]:
    try:
        with con.transaction():
            _, _, mudou = banco.gravar(con, arquivo, conteudo, execucao)
        return ("atualizado" if mudou else "inalterado"), None
    except (psycopg.Error, KeyError, TypeError, ValueError) as e:
        return "falhou", f"gravação recusada: {type(e).__name__}: {e}"[:500]


class Rodada(NamedTuple):
    """Uma execução de coletor: a pasta de trabalho e o log acumulado."""
    pasta: Path
    log: list[str]

    def rodar(self, comando: list[str]) -> tuple[int, str]:
        codigo, saida = rodar(comando, self.pasta)
        self.log.append(saida)
        return codigo, saida

    def conteudos(self, passo: Passo) -> dict[str, bytes | None]:
        return {nome: ler(self.pasta / arquivo) for nome, arquivo in passo.arquivos.items()}

    def reprovados(self, passo: Passo, escritos: set[str]) -> Itens:
        """Roda o validador do próprio coletor. O do diário cobre só as cotações, como no workflow atual."""
        alvo = escritos & ({"quotes"} if "quotes" in passo.arquivos else set(passo.arquivos))
        if not passo.validador or not alvo:
            return {}
        codigo, saida = self.rodar(passo.validador)
        return {nome: ("bloqueado_validacao", ultima_linha(saida)) for nome in alvo} if codigo else {}

    def executar(self, passo: Passo) -> tuple[Itens, dict[str, bytes]]:
        """Devolve o que não foi aproveitado, com o motivo, e os arquivos aprovados para gravar."""
        antes = self.conteudos(passo)
        if passo.usa_anterior:
            (self.pasta / "anterior.json").write_bytes(next(iter(antes.values())) or b"")
        codigo, saida = self.rodar(passo.comando)
        itens: Itens = dict(falhas_no_log(saida))
        if codigo:
            return itens | dict.fromkeys(passo.arquivos, (classificar(saida), ultima_linha(saida))), {}
        escritos = {nome: c for nome, c in self.conteudos(passo).items() if c != antes[nome]}
        itens |= self.reprovados(passo, set(escritos))
        sem_arquivo = dict.fromkeys(passo.arquivos.keys() - escritos.keys(), ("falhou", "o coletor terminou sem gravar o arquivo"))
        return sem_arquivo | itens, {nome: c for nome, c in escritos.items() if nome not in itens}


def resumir(itens: dict[str, tuple[str, str | None]]) -> str:
    estados = {s for s, _ in itens.values()}
    bons = estados & {"atualizado", "inalterado"}
    if not bons:
        return "falha"
    if estados - bons:
        return "falha_parcial"
    return "sucesso" if "atualizado" in estados else "inalterado"


def executar(con: psycopg.Connection, nome: str, execucao: str, log: list[str]) -> tuple[str, Itens]:
    itens: Itens = {}
    try:
        with tempfile.TemporaryDirectory(prefix="odin-", ignore_cleanup_errors=True) as pasta:
            semear(con, Path(pasta))
            con.commit()
            rodada = Rodada(Path(pasta), log)
            for passo in COLETORES[nome]:
                recusados, aprovados = rodada.executar(passo)
                itens.update(recusados)
                # Ordem fixa: duas execuções simultâneas pedem as travas na mesma sequência.
                for item in sorted(aprovados):
                    itens[item] = registrar(con, passo.arquivos[item], aprovados[item], execucao)
                con.commit()
        return resumir(itens), itens
    except Exception as e:  # a execução precisa terminar registrada, qualquer que seja a causa
        con.rollback()
        return "falha", itens | {"execucao": ("falhou", f"{type(e).__name__}: {e}"[:500])}


def horario_agendado(job: str) -> datetime | None:
    """O CronJob nomeia cada Job com o horário previsto, em minutos desde 1970: diario-29712345."""
    m = re.search(r"-(\d{8})$", job)
    return datetime.fromtimestamp(int(m[1]) * 60, timezone.utc) if m else None


def coletar(nome: str) -> int:
    execucao, log = str(uuid.uuid4()), []
    with banco.conectar() as con:
        con.execute("INSERT INTO execucao (id,coletor,ambiente,inicio,status,agendado_para) VALUES (%s,%s,%s,%s,'em_andamento',%s)",
                    (execucao, nome, os.environ.get("ODIN_AMBIENTE", "local"), datetime.now(timezone.utc), horario_agendado(os.environ.get("ODIN_JOB", ""))))
        con.commit()
        status, itens = executar(con, nome, execucao, log)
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
