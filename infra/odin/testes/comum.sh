# shellcheck shell=bash
# Funções usadas pela prova no kind e pela operação nas nuvens. Exige kubectl apontado para o cluster.
K() { kubectl -n odin "$@"; }
SQL() { K exec -i postgres-0 -- psql -U odin -d "${BANCO:-odin}" -v ON_ERROR_STOP=1 -P pager=off "$@"; }

esperar() { # 0 = concluído, 1 = falhou ou passou do tempo
  local fim=$((SECONDS + $2)) s
  while [ $SECONDS -lt "$fim" ]; do
    s=$(K get job "$1" -o jsonpath='{range .status.conditions[?(@.status=="True")]}{.type} {end}')
    case " $s" in *" Complete "*) return 0;; *" Failed "*) return 1;; esac
    sleep 3
  done
  return 1
}

ferramenta() { # roda odin_infra.conferir dentro do cluster: ferramenta <nome> <banco> <argumentos>
  local nome=$1 banco=$2; shift 2
  K delete job "$nome" --ignore-not-found >/dev/null
  K get job carga-historico -o json | python3 -c '
import json,sys
j=json.load(sys.stdin); nome,banco,*args=sys.argv[1:]
s=j["spec"]["template"]["spec"]; c=s["containers"][0]
c.update(name="t",command=["python","-m","odin_infra.conferir"],args=args,env=[{"name":"PGDATABASE","value":banco}])
print(json.dumps({"apiVersion":"batch/v1","kind":"Job","metadata":{"name":nome,"namespace":"odin"},"spec":{"backoffLimit":0,"template":{"spec":s}}}))' "$nome" "$banco" "$@" | kubectl apply -f - >/dev/null
  esperar "$nome" 300 || { K logs "job/$nome" >&2; return 1; }
  K logs "job/$nome"
}

criar_segredos() { # não troca senhas de um banco que já existe
  K get secret odin-postgres >/dev/null 2>&1 || K create secret generic odin-postgres --from-literal=PGPASSWORD="$(openssl rand -hex 24)"
  K get secret odin-coletor >/dev/null 2>&1 || K create secret generic odin-coletor --from-literal=PGUSER=odin_coletor --from-literal=PGPASSWORD="$(openssl rand -hex 24)"
}

carregar_historico() { # carregar_historico <pasta de saída>
  esperar carga-historico 900 || { K get pods; K logs job/carga-historico --tail=40; return 1; }
  K logs job/carga-historico | tee "$1/carga.json"
  ferramenta conferir-historico odin /historico | tee "$1/historico-conferido.json"
}

coletar_agora() { # coletar_agora <nome do job> <coletor>: uma coleta real fora do horário
  K delete job "$1" --ignore-not-found >/dev/null
  K create job "$1" --from="cronjob/$2" >/dev/null
  esperar "$1" 1500 || true   # falha de fonte externa fica registrada no banco
  K logs "job/$1" --tail=40 | grep -E "^$2: |^  " || K get pods -l "job-name=$1"
}

seis_coletores_registrados() {
  [ "$(SQL -tAc "SELECT count(DISTINCT coletor) FROM odin.execucao WHERE fim IS NOT NULL")" = 6 ] || { echo "::error::coletor sem registro de execução"; return 1; }
  [ "$(SQL -tAc "SELECT count(*) FROM odin.execucao WHERE status IN ('sucesso','inalterado','falha_parcial')")" -ge 1 ] || { echo "::error::nenhuma coleta real chegou ao banco"; return 1; }
}

coletor_sem_privilegios() { # o usuário dos coletores não pode apagar nem mudar o esquema
  local comando
  for comando in "DELETE FROM odin.snapshot" "UPDATE odin.observacao SET valor=0" "DROP TABLE odin.noticia" "CREATE TABLE odin.x(i int)" "ALTER TABLE odin.fonte ADD x int"; do
    if SQL -qc "SET ROLE odin_coletor; $comando" >/dev/null 2>&1; then echo "::error::odin_coletor conseguiu: $comando"; return 1; fi
  done
  echo "Usuário dos coletores: apagar, alterar valores e mudar o esquema foram negados."
}
