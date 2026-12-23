#!/usr/bin/env bash
# Prova no Kubernetes temporário (kind): carga do histórico, coletas reais, perda do pod e restauração.
# Fonte externa fora do ar não reprova o teste, desde que a falha fique registrada no banco.
set -euo pipefail
cd "$(dirname "$0")/../../.."
SAIDA=${SAIDA:-/tmp/evidencias}; mkdir -p "$SAIDA"
. infra/odin/testes/comum.sh

echo "== 1. Implantação"
kubectl apply -f infra/odin/k8s/base/namespace.yaml
criar_segredos
kubectl apply -k infra/odin/k8s/kind
K rollout status statefulset/postgres --timeout=240s

echo "== 2. Histórico do Git"
carregar_historico "$SAIDA"
coletor_sem_privilegios | tee "$SAIDA/privilegios.txt"

echo "== 3. Coletas reais"
for c in diario mercados agro previsao oceano chuva agro-2; do
  coletar_agora "teste-$c" "${c%-2}"
done
SQL -c "SELECT coletor, status, codigo_saida, round(extract(epoch FROM fim-inicio)) AS segundos FROM odin.execucao ORDER BY inicio" | tee "$SAIDA/execucoes.txt"
SQL -c "SELECT e.coletor, i.item, i.status, left(i.detalhe, 90) AS detalhe FROM odin.execucao_item i JOIN odin.execucao e ON e.id=i.execucao_id WHERE i.status NOT IN ('atualizado','inalterado') ORDER BY 1,2" | tee "$SAIDA/falhas.txt"
seis_coletores_registrados
test "$(SQL -tAc "SELECT count(*) FROM odin.execucao WHERE status='em_andamento'")" = 0

echo "== 4. Perda do pod do banco"
ferramenta retrato-antes odin --retrato > "$SAIDA/antes.json"
UID1=$(K get pod postgres-0 -o jsonpath='{.metadata.uid}'); INICIO=$(date +%s)
K delete pod postgres-0 --wait=true
until UID2=$(K get pod postgres-0 -o jsonpath='{.metadata.uid}' 2>/dev/null) && [ "$UID2" != "$UID1" ]; do sleep 1; done
K wait --for=condition=Ready pod/postgres-0 --timeout=240s
test "$(SQL -tAc "SELECT 1")" = 1
echo "Pod excluído e banco respondendo em $(( $(date +%s) - INICIO )) s" | tee "$SAIDA/recuperacao.txt"
ferramenta retrato-depois odin --retrato > "$SAIDA/depois.json"
cmp "$SAIDA/antes.json" "$SAIDA/depois.json"; echo "Dados idênticos após a perda do pod." | tee -a "$SAIDA/recuperacao.txt"

echo "== 5. Backup e restauração em outro banco"
K create job backup-teste --from=cronjob/backup >/dev/null
esperar backup-teste 300 || { K logs job/backup-teste --all-containers; exit 1; }
K logs job/backup-teste | tee "$SAIDA/backup.txt"
kubectl apply -f infra/odin/testes/restaurar.yaml
esperar restaurar 300 || { K logs job/restaurar; exit 1; }
ferramenta retrato-restaurado odin_restaurado --retrato > "$SAIDA/restaurado.json"
cmp "$SAIDA/depois.json" "$SAIDA/restaurado.json"; echo "Banco restaurado idêntico ao original." | tee -a "$SAIDA/recuperacao.txt"

echo "== 6. Retrato final"
SQL -c "SELECT natureza, count(*) AS valores, count(DISTINCT serie) AS series, min(referencia)::date AS de, max(referencia)::date AS ate FROM odin.observacao GROUP BY 1 ORDER BY 1" | tee "$SAIDA/naturezas.txt"
SQL -c "SELECT arquivo, count(*) AS versoes, count(DISTINCT sha256_dados) AS dados_distintos, min(coletado_em)::date AS de, max(coletado_em)::date AS ate FROM odin.snapshot GROUP BY 1 ORDER BY 1" | tee "$SAIDA/arquivos.txt"
SQL -c "SELECT pg_size_pretty(pg_database_size('odin')) AS tamanho" | tee "$SAIDA/tamanho.txt"
