"""Confere as respostas gravadas e relata a prova com fontes reais. Só biblioteca padrão.

  fontes.py conferir-gravacoes <pasta>        origem, data e SHA-256 de cada resposta
  fontes.py relatar <execucoes.json> <saída>  escreve o relatório; em GITHUB_OUTPUT, falhou=true|false
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

CAMPOS = {"url", "coletado_em", "http", "tipo", "arquivo", "sha256", "recorte", "sha256_original"}
LINHA_DE_FALHA = re.compile(r"falh|fail|skip|erro|error|HTTP [45]\d\d|time[d ]*out|bloque", re.I)
ENDERECO = re.compile(r"https?://[^\s'\"<>)\]]+")
SERVIDOR = re.compile(r"host='([\w.-]+)'")
# Coletores que registram o nome da fonte, e não o endereço, quando ela falha.
NOMES = {"crypto-market": "coins.llama.fi", "stablecoins": "stablecoins.llama.fi", "rwa-protocols": "api.llama.fi", "owid-co2": "ourworldindata.org",
         "quotes.brent": "fred.stlouisfed.org", "quotes.wti": "fred.stlouisfed.org", "quotes.ptax": "bcb.gov.br"}


def _instante(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def _registro_completo(r: dict) -> bool:
    return set(r) == CAMPOS and r["url"].startswith("https://") and r["http"] == 200 and bool(_instante(r["coletado_em"]))


def _problema(pasta: Path, r: dict) -> str | None:
    if not _registro_completo(r):
        return f"registro incompleto: {r.get('url')}"
    corpo = pasta / r["arquivo"]
    if not corpo.exists() or hashlib.sha256(corpo.read_bytes()).hexdigest() != r["sha256"]:
        return f"conteúdo não confere: {r['url']}"
    if r["recorte"] is None and r["sha256"] != r["sha256_original"]:
        return f"alterado sem declarar recorte: {r['url']}"
    return None


def conferir_gravacoes(pasta: Path) -> list[str]:
    manifesto = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))
    _instante(manifesto["relogio"])
    respostas = manifesto["respostas"]
    if not respostas:
        return ["nenhuma resposta gravada"]
    citados = {r["arquivo"] for r in respostas}
    erros = [e for r in respostas if (e := _problema(pasta, r))]
    return erros + [f"arquivo fora do manifesto: {p.name}" for p in pasta.glob("*.txt") if p.name not in citados]


def fontes_da_falha(execucao: dict) -> list[str]:
    """Servidores citados nas linhas de falha do log e nos itens que falharam."""
    achados = {NOMES[i["item"]] for i in execucao["itens"] if i["item"] in NOMES}
    for linha in filter(LINHA_DE_FALHA.search, (execucao.get("log") or "").splitlines()):
        achados |= {urlsplit(u).hostname or "" for u in ENDERECO.findall(linha)} | set(SERVIDOR.findall(linha))
    return sorted(achados - {""}) or ["não identificada no log"]


def _celula(texto: str) -> str:
    return re.sub(r"[|\r\n`<>@]", " ", texto or "").strip()[:160]


def relatar(execucoes: list[dict]) -> tuple[str, bool]:
    """Vale a última execução de cada coletor: tentativa recuperada não é falha."""
    ultimas = {e["coletor"]: e for e in sorted(execucoes, key=lambda e: e["inicio"])}
    ruins = [e for e in ultimas.values() if e["status"] in ("falha", "falha_parcial")]
    linhas = ["| Coletor | Resultado | Segundos |", "|---|---|---:|", *(f"| {n} | {e['status']} | {e['segundos']} |" for n, e in sorted(ultimas.items()))]
    if ruins:
        linhas += ["", "### Falhas", "| Coletor | Fonte responsável | Item | Situação | Detalhe |", "|---|---|---|---|---|"]
        linhas += [f"| {e['coletor']} | {', '.join(fontes_da_falha(e))} | {_celula(i['item'])} | {i['status']} | {_celula(i['detalhe'])} |" for e in ruins for i in e["itens"]]
    return "\n".join(linhas) + "\n", bool(ruins)


def main(args: list[str]) -> int:
    if args[:1] == ["conferir-gravacoes"]:
        erros = conferir_gravacoes(Path(args[1]))
        print("\n".join(f"::error::{e}" for e in erros) or "Gravações conferidas: origem, data e SHA-256.")
        return bool(erros)
    texto, falhou = relatar(json.loads(Path(args[1]).read_text(encoding="utf-8")) or [])
    Path(args[2]).write_text(texto, encoding="utf-8")
    print(texto)
    if saida := os.environ.get("GITHUB_OUTPUT"):
        with open(saida, "a", encoding="utf-8") as f:
            f.write(f"falhou={str(falhou).lower()}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
