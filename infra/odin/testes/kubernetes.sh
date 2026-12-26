#!/usr/bin/env bash
# Prova no Kubernetes temporário (kind): carga do histórico, coletas, perda do pod e restauração.
#   MODO=gravado (padrão, em cada PR)  respostas reais gravadas, sem internet: resultado e tempo previsíveis
#   MODO=real    (semanal ou manual)   fontes reais; fonte fora do ar não reprova, mas fica registrada no banco
set -euo pipefail
cd "$(dirname "$0")/../../.."
SAIDA=${SAIDA:-/tmp/evidencias}; mkdir -p "$SAIDA/dados"; MODO=${MODO:-gravado}
. infra/odin/testes/comum.sh
. infra/odin/testes/cenarios.sh

echo "== 1. Implantação"
kubectl apply -f infra/odin/k8s/base/namespace.yaml
criar_segredos
kubectl apply -k infra/odin/k8s/kind
K rollout status statefulset/postgres --timeout=240s

echo "== 2. Histórico do Git"
carregar_historico "$SAIDA"
coletor_sem_privilegios | tee "$SAIDA/privilegios.txt"

REAIS=(diario mercados agro previsao oceano chuva agro-2)
coletas_reais() {
  local c
  for c in "${REAIS[@]}"; do marcar "$c"; coletar_agora "$(nome_do_job "$c")" "${c%-2}"; done
}

coletas_gravadas() {
  local antes n
  preparar_gravacoes
  # Os seis coletores, no banco com histórico: dois com respostas gravadas, quatro sem internet.
  for n in diario mercados previsao oceano chuva; do cenario "teste-$n" "$n" odin; done
  cenario teste-agro agro odin modis.ornl.gov
  terminar teste-diario teste-agro teste-mercados teste-previsao teste-oceano teste-chuva
  for n in mercados:open-markets previsao:aifs-forecast oceano:enso-oisst chuva:rainfall-rj; do
    exigir "${n%:*} sem internet" "Failed | 1 | falha 1 | ${n#*:}=fonte_indisponivel" "$(estado odin "teste-${n%:*}" | sed -E "s/ \| [^|]*\b(${n#*:}=[a-z_]+)[^|]*$/ | \1/")"
  done
  exigir "agro com histórico, só o satélite fora do ar" "Failed | 1 | falha_parcial 2 | agro=atualizado, agro.ndvi=fonte_indisponivel" "$(estado odin teste-agro)"
  exigir "vegetação preservada com a data da consulta original" "t" "$(ndvi_preservado)"

  # Daqui em diante, banco vazio: cada cenário tem um único resultado certo.
  cenario d1 diario "$CENARIOS"; terminar d1
  exigir "diario, sucesso" "Complete | 1 | sucesso 0 | $(todos atualizado)" "$(estado "$CENARIOS" d1)"
  cenario d2 diario "$CENARIOS" "" 60; terminar d2
  exigir "diario, dado igual" "Complete | 1 | inalterado 0 | $(todos inalterado)" "$(estado "$CENARIOS" d2)"
  # Prova da própria conferência: o Job falha antes de registrar e o sucesso anterior do mesmo coletor não pode valer.
  # O banco "postgres" existe, mas não tem as tabelas do ODIN.
  cenario x1 diario postgres; terminar x1
  exigir "falha antes do registro não herda resultado anterior" "Failed | sem registro" "$(estado "$CENARIOS" x1)"

  if grep -q modis.ornl.gov infra/odin/testes/gravacao/manifesto.json; then
    cenario a1 agro "$CENARIOS"; terminar a1
    exigir "agro, sucesso" "Complete | 1 | sucesso 0 | agro=atualizado" "$(estado "$CENARIOS" a1)"
    cenario a2 agro "$CENARIOS" "" 60; terminar a2
    exigir "agro, dado igual" "Complete | 1 | inalterado 0 | agro=inalterado" "$(estado "$CENARIOS" a2)"
  else
    echo "PENDENTE agro, sucesso e dado igual: o serviço de satélite estava fora do ar na gravação. Refazer com gravar.sh."
    echo "::warning::Cenários de sucesso do agro pendentes: sem resposta gravada do satélite."
  fi

  cenario d3 diario "$CENARIOS" stablecoins.llama.fi 120; terminar d3
  exigir "diario, uma fonte fora do ar" "Failed | 1 | falha_parcial 2 | $(todos inalterado | sed 's/stablecoins=inalterado/stablecoins=fonte_indisponivel/')" "$(estado "$CENARIOS" d3)"

  antes=$(dados)
  cenario d4 diario "$CENARIOS" "*" 180; cenario a4 agro "$CENARIOS" "*" 180 1; terminar d4 a4
  exigir "diario, tudo fora do ar" "Failed | 1 | falha 1" "$(estado "$CENARIOS" d4 | cut -d'|' -f1-3 | xargs)"
  exigir "diario, nenhuma fonte aproveitada" 0 "$(estado "$CENARIOS" d4 | grep -cE '=(atualizado|inalterado)' || true)"
  exigir "agro, tudo fora do ar, com nova tentativa do Kubernetes" "Failed | 2 | falha 1 | agro=fonte_indisponivel" "$(estado "$CENARIOS" a4)"
  exigir "falha não altera os dados" "$antes" "$(dados)"
  # As fontes do agro são independentes: sem satélite, a safra do IBGE é publicada.
  cenario a5 agro "$CENARIOS" modis.ornl.gov 240; terminar a5
  exigir "agro, só o satélite fora do ar" "Failed | 1 | falha_parcial 2 | agro=atualizado, agro.ndvi=fonte_indisponivel" "$(estado "$CENARIOS" a5)"
}

echo "== 3. Coletas ($MODO)"
if [ "$MODO" = real ]; then coletas_reais; else coletas_gravadas | tee "$SAIDA/cenarios.txt"; fi
SQL -c "SELECT coletor, status, codigo_saida, round(extract(epoch FROM fim-inicio)) AS segundos FROM odin.execucao ORDER BY inicio" | tee "$SAIDA/execucoes.txt"
SQL -c "SELECT e.coletor, i.item, i.status, left(i.detalhe, 90) AS detalhe FROM odin.execucao_item i JOIN odin.execucao e ON e.id=i.execucao_id WHERE i.status NOT IN ('atualizado','inalterado') ORDER BY 1,2" | tee "$SAIDA/falhas.txt"
SQL -tAc "SELECT coalesce(json_agg(x), '[]') FROM (SELECT coletor, inicio, status, round(extract(epoch FROM fim-inicio)) AS segundos, log, (SELECT coalesce(json_agg(json_build_object('item', item, 'status', i.status, 'detalhe', detalhe) ORDER BY item), '[]') FROM odin.execucao_item i WHERE i.execucao_id=e.id AND i.status NOT IN ('atualizado','inalterado')) AS itens FROM odin.execucao e) x" > "$SAIDA/dados/execucoes.json"
seis_coletores_registrados
if [ "$MODO" = real ]; then
  for c in "${REAIS[@]}"; do case "$(registros odin "$c")" in sem*) echo "::error::coleta $c terminou sem registro completo"; exit 1;; esac; done
fi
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
