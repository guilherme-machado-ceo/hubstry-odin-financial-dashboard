#!/usr/bin/env bash
# Refaz as respostas gravadas consultando as fontes reais: infra/odin/testes/gravar.sh
# Use quando uma fonte mudar de formato ou de endereço. Todas precisam responder, com uma exceção:
# se o serviço de satélite estiver fora do ar, as demais são gravadas e os cenários que dependem dele ficam pendentes.
set -euo pipefail
cd "$(dirname "$0")/../../.."
RAIZ=$PWD; DESTINO=$RAIZ/infra/odin/testes/gravacao
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT; mkdir "$TMP/g" "$TMP/saida"
export ODIN_REDE=gravar ODIN_REDE_PASTA=$TMP/g ODIN_REDE_RELOGIO; ODIN_REDE_RELOGIO=$(date -u +%Y-%m-%dT%H:%M:%S.000Z)
cd "$TMP/saida"
SATELITE=modis.ornl.gov; [ "$(curl -s -o /dev/null -m 45 -w '%{http_code}' "https://$SATELITE/rst/api/v1/products")" = 200 ] || { echo "AVISO: $SATELITE fora do ar; satélite sem gravação."; export ODIN_REDE_FORA=$SATELITE; }
{ NODE_OPTIONS="--import $DESTINO/rede.mjs" node --experimental-strip-types --no-warnings "$RAIZ/scripts/fetch-data.mjs"
  NODE_OPTIONS="--import $DESTINO/rede.mjs" node "$RAIZ/scripts/fetch-news.mjs"
  PYTHONPATH=$DESTINO python3 "$RAIZ/scripts/agro/fetch_agro.py" || [ -n "${ODIN_REDE_FORA:-}" ]; } 2>&1 | tee "$TMP/log"
if grep -E "^(SKIP|FAIL)|  falhou: |BLOQUEADO" "$TMP/log" | grep -vE "${ODIN_REDE_FORA:-nenhuma}|BLOQUEADO — 1 problema" || ! grep -lq apisidra.ibge.gov.br "$TMP"/g/*.json; then echo "Uma fonte falhou: gravação anterior mantida."; exit 1; fi
python3 - "$TMP/g" <<'P'
import json, os, sys
from pathlib import Path
p = Path(sys.argv[1]); itens = []
for f in sorted(p.glob("*.txt.json")):
    itens.append(json.loads(f.read_text())); f.unlink()
(p / "manifesto.json").write_text(json.dumps({"relogio": os.environ["ODIN_REDE_RELOGIO"], "respostas": sorted(itens, key=lambda r: r["url"])}, ensure_ascii=False, indent=1) + "\n")
P
rm -f "$DESTINO"/*.txt; cp "$TMP"/g/* "$DESTINO"/
echo "Gravadas: $(find "$DESTINO" -name '*.txt' | wc -l) respostas, $(du -sh "$DESTINO" | cut -f1)"
