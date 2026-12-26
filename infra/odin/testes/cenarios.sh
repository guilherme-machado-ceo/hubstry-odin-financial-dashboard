# shellcheck shell=bash
# Coletas com respostas gravadas: cada cenário precisa deixar no banco exatamente o estado esperado.
# Usa K, SQL e esperar, de comum.sh. As gravações e a data de cada uma ficam em gravacao/manifesto.json.
CENARIOS=odin_cenarios
# Cada Job recebe um número próprio no fim do nome. O coletor grava esse número em agendado_para, como faz com o
# horário dos CronJobs, e a conferência só aceita os registros desse Job, nunca os de uma execução anterior.
declare -A MARCA=() DESFECHO=(); SEQUENCIA=10000000
marcar() { MARCA[$1]=$((++SEQUENCIA)); }
nome_do_job() { echo "$1-${MARCA[$1]}"; }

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
  marcar "$1"
  K create job "$(nome_do_job "$1")" --from="cronjob/$2" --dry-run=client -o json | python3 -c '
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

desfecho() { # desfecho <job> <segundos>: Complete, Failed ou "tempo esgotado"
  local fim=$((SECONDS + $2)) s
  while [ $SECONDS -lt "$fim" ]; do
    s=$(K get job "$1" -o jsonpath='{range .status.conditions[?(@.status=="True")]}{.type} {end}')
    case " $s" in *" Complete "*) echo Complete; return;; *" Failed "*) echo Failed; return;; esac
    sleep 1
  done
  echo "tempo esgotado"
}

terminar() { local j; for j in "$@"; do DESFECHO[$j]=$(desfecho "$(nome_do_job "$j")" "${PRAZO:-180}"); done; }

registros() { # registros <banco> <job>: "sem registro", "sem término" ou "<execuções> | status código | item=status, ..." da última
  BANCO=$1 SQL -tAc "WITH r AS (SELECT * FROM odin.execucao WHERE agendado_para=to_timestamp(${MARCA[$2]}::bigint*60))
    SELECT CASE WHEN count(*)=0 THEN 'sem registro' WHEN bool_or(fim IS NULL) THEN 'sem término' ELSE count(*)||' | '||(SELECT u.status||' '||u.codigo_saida||' | '||coalesce(
      (SELECT string_agg(i.item||'='||i.status, ', ' ORDER BY i.item COLLATE \"C\") FROM odin.execucao_item i WHERE i.execucao_id=u.id), 'sem itens') FROM r u ORDER BY u.inicio DESC LIMIT 1) END FROM r"
}

estado() { echo "${DESFECHO[$2]:-não aguardado} | $(registros "$1" "$2")"; } # estado <banco> <job>: como o Job terminou e o que ele registrou

exigir() { # exigir <título> <esperado> <obtido>
  if [ "$2" = "$3" ]; then echo "ok   $1: $3"; else echo "ERRO $1: esperado [$2], obtido [$3]"; echo "::error::$1"; return 1; fi
}

ndvi_preservado() { # a coleta mais nova repete a vegetação da anterior e mantém a data da consulta dela
  SQL -tAc "WITH a AS (SELECT convert_from(conteudo,'UTF8')::jsonb j, row_number() OVER (ORDER BY coletado_em DESC, id DESC) n FROM odin.snapshot WHERE arquivo='public/data/agro.json')
    SELECT novo.j->'ndvi' = velho.j->'ndvi' AND novo.j#>>'{retrievedAt,ndvi}' = coalesce(velho.j#>>'{retrievedAt,ndvi}', velho.j->>'generatedAt') AND novo.j#>>'{retrievedAt,lspa}' = novo.j->>'generatedAt'
    FROM a novo, a velho WHERE novo.n=1 AND velho.n=2"
}

dados() { BANCO=$CENARIOS SQL -tAc "SELECT (SELECT count(*) FROM odin.snapshot)||' arquivos, '||(SELECT count(*) FROM odin.observacao)||' valores, '||(SELECT count(*) FROM odin.noticia)||' notícias'"; }

todos() { local i; for i in crypto-market news owid-co2 quotes rwa-protocols stablecoins; do printf '%s=%s\n' "$i" "$1"; done | paste -sd, | sed 's/,/, /g'; }
