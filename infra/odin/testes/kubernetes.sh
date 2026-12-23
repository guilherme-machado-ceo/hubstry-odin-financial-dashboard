#!/usr/bin/env bash
# Prova no Kubernetes temporário (kind): carga do histórico, coletas reais, perda do pod e restauração.
# Fonte externa fora do ar não reprova o teste, desde que a falha fique registrada no banco.
set -euo pipefail
cd "$(dirname "$0")/../../.."
SAIDA=${SAIDA:-/tmp/evidencias}; mkdir -p "$SAIDA"
K() { kubectl -n odin "$@"; }
SQL() { K exec -i postgres-0 -- psql -U odin -d "${BANCO:-odin}" -v ON_ERROR_STOP=1 -P pager=off "$@"; }
ferramenta() { # roda odin_infra.conferir dentro do cluster, com o histórico da imagem de carga
  local nome=$1 banco=$2; shift 2
  K delete job "$nome" --ignore-not-found >/dev/null
  K get job carga-historico -o json | python3 -c '
import json,sys
j=json.load(sys.stdin); nome,banco,*args=sys.argv[1:]
s=j["spec"]["template"]["spec"]; c=s["containers"][0]
c.update(name="t",command=["python","-m","odin_infra.conferir"],args=args,env=[{"name":"PGDATABASE","value":banco}])
print(json.dumps({"apiVersion":"batch/v1","kind":"Job","metadata":{"name":nome,"namespace":"odin"},"spec":{"backoffLimit":0,"template":{"spec":s}}}))' "$nome" "$banco" "$@" | kubectl apply -f - >/dev/null
  esperar "$nome" 300 || { K logs "job/$nome"; return 1; }
  K logs "job/$nome"
}
esperar() { # 0 = concluído, 1 = falhou ou passou do tempo
  local fim=$((SECONDS + $2)) s
  while [ $SECONDS -lt $fim ]; do
    s=$(K get job "$1" -o jsonpath='{range .status.conditions[?(@.status=="True")]}{.type} {end}')
    case " $s" in *" Complete "*) return 0;; *" Failed "*) return 1;; esac
    sleep 3
  done
  return 1
}

echo "== 1. Implantação"
kubectl apply -f infra/odin/k8s/base/namespace.yaml
K create secret generic odin-postgres --from-literal=PGPASSWORD="$(openssl rand -hex 24)"
kubectl apply -k infra/odin/k8s/kind
K rollout status statefulset/postgres --timeout=240s

echo "== 2. Histórico do Git"
esperar carga-historico 600 || { K get pods; K logs job/carga-historico --tail=40; exit 1; }
K logs job/carga-historico | tee "$SAIDA/carga.json"
ferramenta conferir-1 odin /historico | tee "$SAIDA/historico-conferido.json"

echo "== 3. Coletas reais"
for c in diario mercados agro previsao oceano chuva agro-2; do
  K create job "teste-$c" --from="cronjob/${c%-2}" >/dev/null
  esperar "teste-$c" 1500 || true
  K logs "job/teste-$c" --tail=40 | grep -E '^(diario|mercados|agro|previsao|oceano|chuva): |^  ' || K get pods -l "job-name=teste-$c"
done
SQL -c "SELECT coletor, status, codigo_saida, round(extract(epoch FROM fim-inicio)) AS segundos FROM odin.execucao ORDER BY inicio" | tee "$SAIDA/execucoes.txt"
SQL -c "SELECT e.coletor, i.item, i.status, left(i.detalhe, 90) AS detalhe FROM odin.execucao_item i JOIN odin.execucao e ON e.id=i.execucao_id WHERE i.status NOT IN ('atualizado','inalterado') ORDER BY 1,2" | tee "$SAIDA/falhas.txt"
test "$(SQL -tAc "SELECT count(DISTINCT coletor) FROM odin.execucao WHERE fim IS NOT NULL")" = 6 || { echo "::error::coletor sem registro de execução"; exit 1; }
test "$(SQL -tAc "SELECT count(*) FROM odin.execucao WHERE status='em_andamento'")" = 0
BOAS=$(SQL -tAc "SELECT count(*) FROM odin.execucao WHERE status IN ('sucesso','inalterado','falha_parcial')")
test "$BOAS" -ge 1 || { echo "::error::nenhuma coleta real chegou ao banco"; exit 1; }

echo "== 4. Perda do pod do banco"
ferramenta retrato-antes odin --retrato > "$SAIDA/antes.json"
UID1=$(K get pod postgres-0 -o jsonpath='{.metadata.uid}'); INICIO=$(date +%s)
K delete pod postgres-0 --grace-period=0 --force 2>/dev/null
until [ -n "$(K get pod postgres-0 -o jsonpath='{.metadata.uid}' 2>/dev/null)" ] && [ "$(K get pod postgres-0 -o jsonpath='{.metadata.uid}')" != "$UID1" ]; do sleep 1; done
K wait --for=condition=Ready pod/postgres-0 --timeout=240s
echo "Banco de volta em $(( $(date +%s) - INICIO )) s" | tee "$SAIDA/recuperacao.txt"
ferramenta retrato-depois odin --retrato > "$SAIDA/depois.json"
cmp "$SAIDA/antes.json" "$SAIDA/depois.json" && echo "Dados idênticos após a perda do pod." | tee -a "$SAIDA/recuperacao.txt"

echo "== 5. Backup e restauração em outro banco"
K create job backup-teste --from=cronjob/backup >/dev/null
esperar backup-teste 300 || { K logs job/backup-teste; exit 1; }
K logs job/backup-teste | tee "$SAIDA/backup.txt"
kubectl apply -f infra/odin/testes/restaurar.yaml
esperar restaurar 300 || { K logs job/restaurar; exit 1; }
ferramenta retrato-restaurado odin_restaurado --retrato > "$SAIDA/restaurado.json"
cmp "$SAIDA/depois.json" "$SAIDA/restaurado.json" && echo "Banco restaurado idêntico ao original." | tee -a "$SAIDA/recuperacao.txt"

echo "== 6. Retrato final"
SQL -c "SELECT natureza, count(*) AS valores, count(DISTINCT serie) AS series, min(referencia)::date AS de, max(referencia)::date AS ate FROM odin.observacao GROUP BY 1 ORDER BY 1" | tee "$SAIDA/naturezas.txt"
SQL -c "SELECT arquivo, count(*) AS versoes, count(DISTINCT sha256_dados) AS dados_distintos, min(coletado_em)::date AS de, max(coletado_em)::date AS ate FROM odin.snapshot GROUP BY 1 ORDER BY 1" | tee "$SAIDA/arquivos.txt"
SQL -c "SELECT pg_size_pretty(pg_database_size('odin')) AS tamanho" | tee "$SAIDA/tamanho.txt"
