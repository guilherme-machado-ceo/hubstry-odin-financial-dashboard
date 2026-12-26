# shellcheck shell=bash
# Coletas com respostas gravadas: cada cenário precisa deixar no banco exatamente o estado esperado.
# Usa K, SQL e esperar, de comum.sh. As gravações e a data de cada uma ficam em gravacao/manifesto.json.
CENARIOS=odin_cenarios

preparar_gravacoes() {
  local g=infra/odin/testes/gravacao
  python3 infra/odin/testes/fontes.py conferir-gravacoes "$g"
  K create configmap gravacao --from-file="$g"
  # Mesmo esquema e mesmas permissões, sem dados: o resultado não depende do histórico do dia.
  K exec postgres-0 -- createdb -U odin -T odin "$CENARIOS"
  BANCO=$CENARIOS SQL -qc "TRUNCATE odin.execucao, odin.snapshot CASCADE"
}

# cenario <job> <coletor> <banco> [fontes fora do ar] [segundos de adianto] [novas tentativas do Job]
cenario() {
  K create job "$1" --from="cronjob/$2" --dry-run=client -o json | python3 -c '
import json, sys
j = json.load(sys.stdin); banco, fora, adianto, tentativas = sys.argv[1:]
j["spec"]["backoffLimit"] = int(tentativas); s = j["spec"]["template"]["spec"]; c = s["containers"][0]
env = {"PGDATABASE": banco, "ODIN_REDE": "reproduzir", "ODIN_REDE_PASTA": "/gravacao", "ODIN_REDE_FORA": fora, "ODIN_REDE_ADIANTO": adianto,
       "NODE_OPTIONS": "--import /gravacao/rede.mjs", "PYTHONPATH": "/gravacao:/app/infra/odin"}
c["env"] += [{"name": k, "value": v} for k, v in env.items()]
c.setdefault("volumeMounts", []).append({"name": "gravacao", "mountPath": "/gravacao", "readOnly": True})
s.setdefault("volumes", []).append({"name": "gravacao", "configMap": {"name": "gravacao"}})
print(json.dumps(j))' "$3" "${4:-}" "${5:-0}" "${6:-0}" | K apply -f - >/dev/null
}

terminar() { local j; for j in "$@"; do esperar "$j" 180 || true; done; } # Job com falha é resultado esperado em alguns cenários

estado() { # estado <banco> <coletor>: "status código | item=status, ..." da última execução
  BANCO=$1 SQL -tAc "SELECT e.status||' '||e.codigo_saida||' | '||(SELECT string_agg(i.item||'='||i.status, ', ' ORDER BY i.item COLLATE \"C\") FROM odin.execucao_item i WHERE i.execucao_id=e.id) FROM odin.execucao e WHERE e.coletor='$2' AND e.fim IS NOT NULL ORDER BY e.inicio DESC LIMIT 1"
}

exigir() { # exigir <título> <esperado> <obtido>
  if [ "$2" = "$3" ]; then echo "ok   $1: $3"; else echo "ERRO $1: esperado [$2], obtido [$3]"; echo "::error::$1"; return 1; fi
}

dados() { BANCO=$CENARIOS SQL -tAc "SELECT (SELECT count(*) FROM odin.snapshot)||' arquivos, '||(SELECT count(*) FROM odin.observacao)||' valores, '||(SELECT count(*) FROM odin.noticia)||' notícias'"; }

todos() { local i; for i in crypto-market news owid-co2 quotes rwa-protocols stablecoins; do printf '%s=%s\n' "$i" "$1"; done | paste -sd, | sed 's/,/, /g'; }
