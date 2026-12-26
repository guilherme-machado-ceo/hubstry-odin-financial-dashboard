#!/usr/bin/env bash
# Refaz as respostas gravadas consultando as fontes reais: infra/odin/testes/gravar.sh
# Só troca a pasta se todas as fontes responderem. Use quando uma fonte mudar de formato ou de endereço.
set -euo pipefail
cd "$(dirname "$0")/../../.."
RAIZ=$PWD; DESTINO=$RAIZ/infra/odin/testes/gravacao
TMP=$(mktemp -d); trap 'rm -rf "$TMP"' EXIT; mkdir "$TMP/g" "$TMP/saida"
export ODIN_REDE=gravar ODIN_REDE_PASTA=$TMP/g ODIN_REDE_RELOGIO; ODIN_REDE_RELOGIO=$(date -u +%Y-%m-%dT%H:%M:%S.000Z)
cd "$TMP/saida"
{ NODE_OPTIONS="--import $DESTINO/rede.mjs" node --experimental-strip-types --no-warnings "$RAIZ/scripts/fetch-data.mjs"
  NODE_OPTIONS="--import $DESTINO/rede.mjs" node "$RAIZ/scripts/fetch-news.mjs"
  PYTHONPATH=$DESTINO python3 "$RAIZ/scripts/agro/fetch_agro.py"; } 2>&1 | tee "$TMP/log"
if grep -E "^(SKIP|FAIL)|falhou|BLOQUEADO" "$TMP/log"; then echo "Uma fonte falhou: gravação anterior mantida."; exit 1; fi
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
