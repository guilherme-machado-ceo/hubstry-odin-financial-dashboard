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
COLETORES = ("agro", "chuva", "diario", "mercados", "oceano", "previsao")
APROVADOS = {"sucesso", "inalterado"}
# Os quatro temas de scripts/fetch-news.mjs e as séries de scripts/fetch-open-markets.mjs. Testes conferem as listas.
TEMAS = ("BRICS / Panda Bond / LC finance", "Gold reserves / central banks", "Oil / Brent / petroyuan", "Brazil-China yuan trade")
SERIES_FRED = ("IRLTLT01USM156N", "IRLTLT01MXM156N", "INDIRLTLT01STM", "IRLTLT01ZAM156N", "IRLTLT01CLM156N",
               "DEXBZUS", "DEXMXUS", "DEXINUS", "DEXCHUS", "DEXSFUS", "DCOILBRENTEU", "DCOILWTICO")
# Coletores que registram o nome da fonte, e não o endereço, quando ela falha.
NOMES = {"crypto-market": "coins.llama.fi", "stablecoins": "stablecoins.llama.fi", "rwa-protocols": "api.llama.fi", "owid-co2": "ourworldindata.org",
         "quotes.brent": "fred.stlouisfed.org", "quotes.wti": "fred.stlouisfed.org", "quotes.ptax": "bcb.gov.br",
         **dict.fromkeys(TEMAS, "news.google.com"), "serie.TRM-COP": "www.datos.gov.co",
         **{f"serie.{s}": "fred.stlouisfed.org" for s in SERIES_FRED}}
DESCONHECIDA = "não identificada no log"


def _instante(texto: str) -> datetime:
    return datetime.fromisoformat(texto.replace("Z", "+00:00"))


def _registro_completo(pasta: Path, r: dict) -> bool:
    return set(r) == CAMPOS and all((r["url"].startswith("https://"), r["http"] == 200, _instante(r["coletado_em"])))


def _conteudo_confere(pasta: Path, r: dict) -> bool:
    corpo = pasta / r["arquivo"]
    return corpo.exists() and hashlib.sha256(corpo.read_bytes()).hexdigest() == r["sha256"]


def _recorte_declarado(pasta: Path, r: dict) -> bool:
    return r["recorte"] is not None or r["sha256"] == r["sha256_original"]


# Na ordem: a primeira regra violada é a que aparece no erro.
REGRAS = (("registro incompleto", _registro_completo), ("conteúdo não confere", _conteudo_confere), ("alterado sem declarar recorte", _recorte_declarado))


def _problema(pasta: Path, r: dict) -> str | None:
    return next((f"{motivo}: {r.get('url')}" for motivo, cumpre in REGRAS if not cumpre(pasta, r)), None)


def conferir_gravacoes(pasta: Path) -> list[str]:
    manifesto = json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))
    _instante(manifesto["relogio"])
    respostas = manifesto["respostas"]
    if not respostas:
        return ["nenhuma resposta gravada"]
    citados = {r["arquivo"] for r in respostas}
    erros = [e for r in respostas if (e := _problema(pasta, r))]
    return erros + [f"arquivo fora do manifesto: {p.name}" for p in pasta.glob("*.txt") if p.name not in citados]


def _servidores(linha: str) -> set[str]:
    return {urlsplit(u).hostname or "" for u in ENDERECO.findall(linha)} | set(SERVIDOR.findall(linha))


def _do_log(execucao: dict) -> set[str]:
    linhas = filter(LINHA_DE_FALHA.search, (execucao.get("log") or "").splitlines())
    return set().union(*map(_servidores, linhas))


def _pelo_nome(execucao: dict, item: dict) -> set[str]:
    """`news` junta os quatro temas: só aponta o Google News se os quatro ficaram sem resposta na mesma execução."""
    fora = {i["item"] for i in execucao["itens"] if i["status"] == "fonte_indisponivel"}
    if item["item"] == "news" and fora.issuperset(TEMAS):
        return {"news.google.com"}
    return {NOMES[item["item"]]} if item["item"] in NOMES else set()


def fonte_do_item(execucao: dict, item: dict) -> str:
    """A fonte de um item, só com evidência dele: endereço no detalhe ou nome conhecido.

    O log é da execução inteira. Só serve de evidência quando um único item falhou; com vários,
    não há como saber a quem pertence cada servidor, e a fonte fica como desconhecida.
    """
    achados = _servidores(item["detalhe"] or "") or _pelo_nome(execucao, item)
    if not achados and len(execucao["itens"]) <= 1:
        achados = _do_log(execucao)
    return ", ".join(sorted(achados - {""})) or DESCONHECIDA


def _celula(texto: str) -> str:
    return re.sub(r"[|\r\n`<>@]", " ", texto or "").strip()[:160]


def _linhas_de_falha(e: dict) -> list[str]:
    itens = e["itens"] or [{"item": "execução", "status": e["status"], "detalhe": "sem item registrado"}]
    return [f"| {e['coletor']} | {fonte_do_item(e, i)} | {_celula(i['item'])} | {i['status']} | {_celula(i['detalhe'])} |" for i in itens]


def _ultimas(execucoes: list[dict]) -> dict[str, dict]:
    """Vale a última execução de cada coletor: tentativa recuperada não é falha."""
    return {e["coletor"]: e for e in sorted(execucoes, key=lambda e: e["inicio"])}


def _tabela(ultimas: dict[str, dict], ausentes: list[str]) -> list[str]:
    linhas = [f"| {n} | {e['status']} | {e['segundos']} |" for n, e in sorted(ultimas.items())]
    return ["| Coletor | Resultado | Segundos |", "|---|---|---:|", *linhas, *(f"| {n} | sem registro | |" for n in ausentes)]


def _falhas(ruins: list[dict]) -> list[str]:
    if not ruins:
        return []
    titulo = ["", "### Falhas", "| Coletor | Fonte responsável | Item | Situação | Detalhe |", "|---|---|---|---|---|"]
    return titulo + [linha for e in ruins for linha in _linhas_de_falha(e)]


def relatar(execucoes: list[dict]) -> tuple[str, bool]:
    """Só aprova com os seis coletores presentes e o último estado de cada um em APROVADOS. O resto é falha."""
    ultimas = _ultimas(execucoes)
    ausentes = [c for c in COLETORES if c not in ultimas]
    ruins = [e for e in ultimas.values() if e["status"] not in APROVADOS]
    aviso = ["", f"**Evidência incompleta:** sem registro de {', '.join(ausentes)}."] if ausentes else []
    return "\n".join(_tabela(ultimas, ausentes) + _falhas(ruins) + aviso) + "\n", bool(ruins or ausentes)


def _relatar_arquivo(entrada: Path) -> tuple[str, bool]:
    try:
        return relatar(json.loads(entrada.read_text(encoding="utf-8")))
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        return f"**Evidência ilegível:** {type(e).__name__}. Nenhuma fonte pôde ser conferida.\n", True


def _comando_conferir(pasta: str) -> int:
    erros = conferir_gravacoes(Path(pasta))
    print("\n".join(f"::error::{e}" for e in erros) or "Gravações conferidas: origem, data e SHA-256.")
    return bool(erros)


def _comando_relatar(entrada: str, destino: str) -> int:
    texto, falhou = _relatar_arquivo(Path(entrada))
    Path(destino).write_text(texto, encoding="utf-8")
    print(texto)
    if saida := os.environ.get("GITHUB_OUTPUT"):
        with open(saida, "a", encoding="utf-8") as f:
            f.write(f"falhou={str(falhou).lower()}\n")
    return 0


COMANDOS = {"conferir-gravacoes": _comando_conferir, "relatar": _comando_relatar}


def main(args: list[str]) -> int:
    return COMANDOS[args[0]](*args[1:])


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
