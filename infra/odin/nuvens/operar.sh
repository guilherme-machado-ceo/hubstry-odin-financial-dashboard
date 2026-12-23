#!/usr/bin/env bash
# Operação do ODIN-INFRA-02, chamada pelo workflow odin-nuvens.yml. <n> é gke ou eks.
#   imagens | aguardar <n> | implantar <n> | evidencias <n> | cruzar <origem> <destino>
#   pausar | religar | desligar | conferir-limpeza
set -euo pipefail
cd "$(dirname "$0")/../../.."
SAIDA=${SAIDA:-/tmp/evidencias}; mkdir -p "$SAIDA"
. infra/odin/testes/comum.sh
export AWS_PAGER="" AWS_DEFAULT_REGION=us-east-1
NOME=odin-infra-02; P=hubstry-app; Z=us-central1-a; CONTA=000185047928
declare -A REGISTRO=([gke]=us-central1-docker.pkg.dev/$P/$NOME [eks]=$CONTA.dkr.ecr.us-east-1.amazonaws.com/$NOME)
declare -A BALDE=([gke]=gs://$P-$NOME/gke [eks]=s3://$NOME-$CONTA/eks)
IMAGENS=(odin-coletor odin-coletor-clima odin-coletor-chuva odin-carga odin-copia)
G() { gcloud --project=$P --quiet "$@"; }

usar() { # direciona o kubectl para a nuvem pedida
  export KUBECONFIG=/tmp/kube-$1
  [ -s "$KUBECONFIG" ] && return
  if [ "$1" = gke ]; then G container clusters get-credentials $NOME --zone=$Z 2>/dev/null
  else aws eks update-kubeconfig --name $NOME >/dev/null; fi
}

imagens() { # constrói uma vez e copia os mesmos bytes para as duas nuvens
  local i n versao="${GITHUB_RUN_ID:-local}-${GITHUB_RUN_ATTEMPT:-1}" base
  gcloud auth print-access-token | skopeo login -u oauth2accesstoken --password-stdin us-central1-docker.pkg.dev
  aws ecr get-login-password | skopeo login -u AWS --password-stdin "${REGISTRO[eks]%%/*}"
  : > "$SAIDA/digests.txt"
  for i in "${IMAGENS[@]}"; do
    docker buildx build --provenance=false --platform linux/amd64 -f infra/odin/docker/Dockerfile --target "${i#odin-}" --output "type=oci,dest=/tmp/$i.tar" . 
    for n in gke eks; do
      skopeo copy --retry-times 3 --preserve-digests --digestfile "/tmp/$i.$n" "oci-archive:/tmp/$i.tar" "docker://${REGISTRO[$n]}/$i:$versao"
    done
  done
  base=$(grep -oE 'sha256:[0-9a-f]{64}' infra/odin/k8s/base/kustomization.yaml)
  for n in gke eks; do
    skopeo copy --retry-times 3 --preserve-digests --digestfile "/tmp/postgres.$n" --override-arch amd64 --override-os linux "docker://docker.io/library/postgres@$base" "docker://${REGISTRO[$n]}/postgres:$versao"
  done
  for i in "${IMAGENS[@]}" postgres; do
    cmp "/tmp/$i.gke" "/tmp/$i.eks" || { echo "::error::digest diferente entre as nuvens: $i"; return 1; }
    echo "$i $(cat "/tmp/$i.gke")" | tee -a "$SAIDA/digests.txt"
  done
}

aguardar() {
  local fim=$((SECONDS + 2700)) s
  while [ $SECONDS -lt $fim ]; do
    if [ "$1" = gke ]; then s=$(G container clusters describe $NOME --zone=$Z --format='value(status)' 2>/dev/null || true)
    else s=$(aws cloudformation describe-stacks --stack-name $NOME --query 'Stacks[0].StackStatus' --output text 2>/dev/null || true); fi
    case "$s" in RUNNING|CREATE_COMPLETE) echo "$1: cluster pronto"; return 0;; ERROR|DEGRADED|*FAILED|*ROLLBACK*|DELETE*) echo "::error::$1: $s"; return 1;; esac
    sleep 20
  done
  echo "::error::$1: cluster não ficou pronto"; return 1
}

manifesto() { # manifesto <n> <disco> <zona>: overlay com os valores desta execução
  local regras=(-e "s|ODIN_REGISTRO|${REGISTRO[$1]}|g" -e "s|ODIN_DISCO|$2|g" -e "s|ODIN_ZONA|$3|g" -e "s|ODIN_DESTINO_COPIA|${BALDE[$1]}|g") i d
  while read -r i d; do regras+=(-e "s|ODIN_DIGEST_$i\$|$d|g" -e "s|ODIN_DIGEST_$i\([^a-z-]\)|$d\1|g"); done < "$SAIDA/digests.txt"
  kubectl kustomize "infra/odin/k8s/$1" | sed "${regras[@]}" > "/tmp/$1.yaml"
  if grep -n 'ODIN_\(REGISTRO\|DIGEST\|DISCO\|ZONA\|DESTINO_COPIA\)' "/tmp/$1.yaml" | grep -v 'ODIN_COPIA_DESTINO: [gs]'; then echo "::error::valor não preenchido"; return 1; fi
}

saida_aws() { aws cloudformation describe-stacks --stack-name $NOME --query "Stacks[0].Outputs[?OutputKey=='$1'].OutputValue" --output text; }

implantar() {
  usar "$1"
  local c membro
  if [ "$1" = gke ]; then
    manifesto gke "projects/$P/zones/$Z/disks/$NOME-dados" $Z
    # A identidade do pod de cópia só passa a existir depois do cluster; pode gravar, não ler nem apagar.
    membro="principal://iam.googleapis.com/projects/631798606703/locations/global/workloadIdentityPools/$P.svc.id.goog/subject/ns/odin/sa/backup"
    G storage buckets add-iam-policy-binding "gs://$P-$NOME" --member="$membro" --role=roles/storage.objectCreator >/dev/null
  else manifesto eks "$(saida_aws Disco)" "$(saida_aws Zona)"; fi
  kubectl wait --for=condition=Ready node --all --timeout=600s
  kubectl apply -f infra/odin/k8s/base/namespace.yaml
  criar_segredos
  K delete job carga-historico --ignore-not-found >/dev/null   # um Job não aceita troca de imagem
  kubectl apply -f "/tmp/$1.yaml"
  K rollout status statefulset/postgres --timeout=600s
  mkdir -p "$SAIDA/$1"
  carregar_historico "$SAIDA/$1"
  coletor_sem_privilegios | tee "$SAIDA/$1/privilegios.txt"
  for c in diario mercados agro previsao oceano chuva; do coletar_agora "primeira-$c" $c; done
  seis_coletores_registrados
}

copiar() { # faz uma cópia agora e a baixa do bucket para /tmp/<n>.dump
  local n=$1 arquivo
  K delete job copia-agora --ignore-not-found >/dev/null
  K create job copia-agora --from=cronjob/backup >/dev/null
  esperar copia-agora 600 || { K logs job/copia-agora --all-containers; return 1; }
  arquivo=$(K logs job/copia-agora -c enviar | awk '/\.dump$/ {print $2}')
  if [ "$n" = gke ]; then G storage cp "${BALDE[gke]}/$arquivo" "${BALDE[gke]}/$arquivo.sha256" /tmp/ >/dev/null
  else for s in "" .sha256; do aws s3 cp --only-show-errors "${BALDE[eks]}/$arquivo$s" /tmp/; done; fi
  (cd /tmp && sha256sum -c "$arquivo.sha256") && mv "/tmp/$arquivo" "/tmp/$n.dump"
}

cruzar() { # a cópia feita na origem é restaurada no destino, em outro banco, e comparada tabela a tabela
  local de=$1 para=$2 tentativa
  for tentativa in 1 2 3; do # uma coleta no meio da cópia muda o retrato; então repete
    usar "$de"; ferramenta retrato-origem odin --retrato > "/tmp/antes-$de.json"
    copiar "$de"; ferramenta retrato-origem odin --retrato > "/tmp/depois-$de.json"
    cmp -s "/tmp/antes-$de.json" "/tmp/depois-$de.json" && break
    [ "$tentativa" = 3 ] && { echo "::error::o banco mudou durante as três tentativas"; return 1; }
    sleep 300
  done
  usar "$para"
  K exec postgres-0 -- dropdb -U odin --if-exists odin_cruzado
  K exec postgres-0 -- createdb -U odin odin_cruzado
  K exec -i postgres-0 -- pg_restore -U odin --exit-on-error -d odin_cruzado < "/tmp/$de.dump"
  ferramenta retrato-cruzado odin_cruzado --retrato > "/tmp/cruzado-$para.json"
  K exec postgres-0 -- dropdb -U odin odin_cruzado
  cmp "/tmp/depois-$de.json" "/tmp/cruzado-$para.json"
  echo "Cópia feita em $de ($(stat -c %s "/tmp/$de.dump") bytes) restaurada em $para: idêntica em todas as tabelas." | tee -a "$SAIDA/copias-cruzadas.txt"
}

evidencias() { # tudo o que o relatório precisa, direto do banco e do cluster
  usar "$1"; mkdir -p "$SAIDA/$1"
  local lista
  for lista in "execucoes:SELECT coletor,ambiente,inicio,fim,status,codigo_saida,agendado_para FROM odin.execucao ORDER BY inicio" \
    "falhas:SELECT e.coletor,e.inicio,i.item,i.status,left(i.detalhe,160) AS detalhe FROM odin.execucao_item i JOIN odin.execucao e ON e.id=i.execucao_id WHERE i.status NOT IN ('atualizado','inalterado') ORDER BY 2" \
    "arquivos:SELECT DISTINCT ON (arquivo) arquivo,sha256_dados,coletado_em,(SELECT count(*) FROM odin.snapshot t WHERE t.arquivo=s.arquivo) AS versoes FROM odin.snapshot s ORDER BY arquivo,coletado_em DESC,id DESC"; do
    SQL -tAc "SELECT coalesce(json_agg(x),'[]') FROM (${lista#*:}) x" > "$SAIDA/$1/${lista%%:*}.json"
  done
  K get cronjobs -o json > "$SAIDA/$1/horarios.json"
  K get pods -o wide > "$SAIDA/$1/pods.txt"
}

suspender() { K get cronjobs -o name | xargs -I{} kubectl -n odin patch {} -p "{\"spec\":{\"suspend\":$1}}" >/dev/null; }
sem_jobs_ativos() { local fim=$((SECONDS + 3600)); until [ -z "$(K get jobs -o jsonpath='{range .items[?(@.status.active)]}{.metadata.name} {end}')" ]; do [ $SECONDS -lt $fim ] || return 1; sleep 15; done; }

pausar() { # desliga a máquina do Google; a AWS precisa continuar sozinha
  usar gke; suspender true; sem_jobs_ativos
  ferramenta retrato-pausa odin --retrato > "$SAIDA/retrato-pausa.json"
  G container clusters resize $NOME --zone=$Z --num-nodes=0 >/dev/null
  sha256sum < "$SAIDA/retrato-pausa.json" | cut -d' ' -f1 > "$SAIDA/retrato-pausa.sha256"
}

religar() { # religar <sha256 do retrato de antes da pausa>
  usar gke
  G container clusters resize $NOME --zone=$Z --num-nodes=1 >/dev/null
  kubectl wait --for=condition=Ready node --all --timeout=600s
  K rollout status statefulset/postgres --timeout=600s
  ferramenta retrato-volta odin --retrato > "$SAIDA/retrato-volta.json"
  suspender false
  [ "$(sha256sum < "$SAIDA/retrato-volta.json" | cut -d' ' -f1)" = "$1" ] || { echo "::error::o banco do Google voltou diferente"; return 1; }
  echo "O banco do Google voltou idêntico ao de antes da pausa."
}

desligar() { # as duas exclusões são pedidas mesmo que uma delas falhe
  local erro=0
  aws cloudformation delete-stack --stack-name $NOME --role-arn "arn:aws:iam::$CONTA:role/$NOME-limpeza" || erro=1
  G workflows run $NOME-desligar --location=us-central1 --data='{"prazo":0}' --format='value(state)' | grep -x SUCCEEDED || erro=1
  aws cloudformation wait stack-delete-complete --stack-name $NOME || erro=1
  return $erro
}

conferir_limpeza() { # procura sobras que ainda cobrariam; qualquer erro de consulta reprova
  local sobras="" achado c rotulo="labels.goog-k8s-cluster-name=$NOME OR name~$NOME"
  anotar() { achado=$("${@:2}") || { echo "::error::consulta falhou: $1"; return 1; }; [ -z "$achado" ] || [ "$achado" = None ] || sobras+="$1: $achado"$'\n'; }
  anotar "Google cluster" G container clusters list --filter="name=$NOME" --format='value(name)' || return 1
  for c in instances disks addresses forwarding-rules networks; do anotar "Google $c" G compute $c list --filter="$rotulo" --format='value(name)' || return 1; done
  anotar "Google imagens" G artifacts repositories list --location=us-central1 --filter="name~$NOME" --format='value(name)' || return 1
  local marca="Name=tag:projeto,Values=$NOME" dono="Name=tag-key,Values=kubernetes.io/cluster/$NOME"
  for c in "$marca" "$dono"; do
    anotar "AWS discos" aws ec2 describe-volumes --filters "$c" --query 'Volumes[].VolumeId' --output text || return 1
    anotar "AWS máquinas" aws ec2 describe-instances --filters "$c" Name=instance-state-name,Values=pending,running,stopping,stopped --query 'Reservations[].Instances[].InstanceId' --output text || return 1
    anotar "AWS IPs" aws ec2 describe-addresses --filters "$c" --query 'Addresses[].PublicIp' --output text || return 1
    anotar "AWS interfaces de rede" aws ec2 describe-network-interfaces --filters "$c" --query 'NetworkInterfaces[].NetworkInterfaceId' --output text || return 1
  done
  anotar "AWS rede" aws ec2 describe-vpcs --filters "$marca" --query 'Vpcs[].VpcId' --output text || return 1
  anotar "AWS imagens" aws ecr describe-repositories --query "repositories[?starts_with(repositoryName,'$NOME/')].repositoryName" --output text || return 1
  if aws eks describe-cluster --name $NOME >/dev/null 2>/tmp/eks-erro; then sobras+="AWS cluster"$'\n'
  elif ! grep -q ResourceNotFoundException /tmp/eks-erro; then cat /tmp/eks-erro; return 1; fi
  [ -z "$sobras" ] || { echo "::error::ainda há recursos que cobram"; echo "$sobras" | tee "$SAIDA/limpeza.txt"; return 1; }
  echo "Nenhum cluster, máquina, disco, IP, rede ou repositório de imagens restante nas duas nuvens." | tee "$SAIDA/limpeza.txt"
}

comando=$1; shift
"${comando//-/_}" "$@"
