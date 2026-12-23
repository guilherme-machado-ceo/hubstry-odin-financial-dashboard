#!/usr/bin/env bash
# Comando único de cada nuvem do ODIN-INFRA-02. Reconhece onde está rodando.
# Cria o cluster temporário, o acesso do GitHub e o desligamento automático em 7 dias.
# A partir daqui há cobrança: cerca de US$ 4,60 por dia na AWS e US$ 1,90 a 4,30 por dia no Google.
# Não altera nenhum recurso que já existia.
set -euo pipefail
cd "$(dirname "$0")"
DIAS=7
REPO=guilherme-machado-ceo/hubstry-odin-financial-dashboard
data() { date -u -d "+$1 days" "+$2"; }
parar() { echo "PAROU: $*"; exit 1; }
tentar() { local e; e=$(mktemp); for _ in 1 2 3 4 5 6 7 8; do "$@" >/dev/null 2>"$e" && return 0; sleep 10; done; cat "$e" >&2; return 1; }

preparar_aws() {
  export AWS_PAGER="" AWS_DEFAULT_REGION=us-east-1
  local conta=000185047928 prazo decisoes email zonas
  [ "$(aws sts get-caller-identity --query Account --output text)" = "$conta" ] || parar "conta AWS inesperada"
  aws iam get-open-id-connect-provider --open-id-connect-provider-arn "arn:aws:iam::$conta:oidc-provider/token.actions.githubusercontent.com" >/dev/null || parar "falta o provedor do GitHub na AWS"
  if aws cloudformation describe-stacks --stack-name odin-infra-02 >/dev/null 2>&1; then parar "o cluster já existe; nada foi alterado"; fi

  echo "AWS 1/3 Acesso do GitHub, bucket das cópias e desligamento automático"
  prazo=$(data $DIAS %Y-%m-%dT%H:%M:%S)
  aws cloudformation deploy --stack-name odin-infra-02-base --template-file aws-base.yaml --capabilities CAPABILITY_NAMED_IAM \
    --no-fail-on-empty-changeset --parameter-overrides "Prazo=$prazo" "FimDoFreio=$(data $((DIAS + 2)) %Y-%m-%dT%H:%M:%S)"
  [ "$(aws scheduler get-schedule --name odin-infra-02-desligar --query State --output text)" = ENABLED ] || parar "o desligamento automático não ficou ativo"
  decisoes=$(aws iam simulate-principal-policy --policy-source-arn "arn:aws:iam::$conta:role/odin-infra-02-limpeza" \
    --action-names eks:DeleteCluster --resource-arns "arn:aws:eks:us-east-1:$conta:cluster/odin-infra-02" --query 'EvaluationResults[].EvalDecision' --output text)
  [ "$decisoes" = allowed ] || parar "o papel de limpeza não consegue apagar o cluster"

  echo "AWS 2/3 Alerta de gasto diário (US$ 8 na conta inteira)"
  email=$(git log -50 --format=%ae | grep -v noreply | head -1 || true)
  if aws budgets describe-budget --account-id $conta --budget-name odin-infra-02 >/dev/null 2>&1; then echo "  já existe"
  elif [ -n "$email" ] && aws budgets create-budget --account-id $conta \
    --budget '{"BudgetName":"odin-infra-02","BudgetType":"COST","TimeUnit":"DAILY","BudgetLimit":{"Amount":"8","Unit":"USD"}}' \
    --notifications-with-subscribers "[{\"Notification\":{\"NotificationType\":\"ACTUAL\",\"ComparisonOperator\":\"GREATER_THAN\",\"Threshold\":100},\"Subscribers\":[{\"SubscriptionType\":\"EMAIL\",\"Address\":\"$email\"}]}]"; then echo "  aviso irá para $email"
  else echo "  AVISO: alerta não criado. O desligamento automático não depende dele."; fi

  echo "AWS 3/3 Cluster (a criação segue sozinha por cerca de 15 minutos)"
  # A zona use1-az3 não aceita o plano de controle do EKS.
  zonas=$(aws ec2 describe-availability-zones --filters Name=zone-type,Values=availability-zone Name=state,Values=available --query "AvailabilityZones[?ZoneId!='use1-az3'].ZoneName | sort(@) | [0:2]" --output text)
  # shellcheck disable=SC2086
  set -- $zonas
  [ $# = 2 ] || parar "não encontrei duas zonas"
  aws cloudformation create-stack --stack-name odin-infra-02 --template-body file://aws-cluster.yaml --capabilities CAPABILITY_NAMED_IAM \
    --on-failure DELETE --tags Key=projeto,Value=odin-infra-02 --parameters "ParameterKey=Zona1,ParameterValue=$1" "ParameterKey=Zona2,ParameterValue=$2" >/dev/null
  echo; echo "PRONTO NA AWS. Desligamento automático: $prazo UTC. Pode fechar esta janela."
}

preparar_gcp() {
  local P=hubstry-app N=631798606703 R=us-central1 Z=us-central1-a NOME=odin-infra-02 prazo expira perms acao regra condicao conta moeda valor saida
  G() { gcloud --project="$P" --quiet "$@"; }
  existe() { G "$@" >/dev/null 2>&1; }
  local GITHUB="odin-infra-02-github@$P.iam.gserviceaccount.com" FREIO="odin-infra-02-freio@$P.iam.gserviceaccount.com" MAQUINA="odin-infra-02-maquina@$P.iam.gserviceaccount.com"
  [ "$(G projects describe $P --format='value(projectNumber)')" = "$N" ] || parar "projeto inesperado"
  prazo=$(data $DIAS %s); expira=$(data $((DIAS + 5)) %Y-%m-%dT%H:%M:%SZ)
  condicao="title=odin-infra-02,expression=request.time < timestamp('$expira')"

  echo "GOOGLE 1/6 APIs"
  G services enable container.googleapis.com compute.googleapis.com artifactregistry.googleapis.com workflows.googleapis.com workflowexecutions.googleapis.com \
    cloudscheduler.googleapis.com iam.googleapis.com iamcredentials.googleapis.com sts.googleapis.com storage.googleapis.com billingbudgets.googleapis.com
  if existe container clusters describe $NOME --zone=$Z; then parar "o cluster já existe; nada foi alterado"; fi
  [ -z "$(G container clusters list --format='value(name)')" ] || parar "há outro cluster neste projeto; o acesso do GitHub alcançaria esse cluster também"

  echo "GOOGLE 2/6 Contas de serviço, com permissões que expiram em $((DIAS + 5)) dias"
  for conta in github freio maquina; do
    existe iam service-accounts describe "odin-infra-02-$conta@$P.iam.gserviceaccount.com" || G iam service-accounts create "odin-infra-02-$conta" --display-name="ODIN-INFRA-02: $conta"
  done
  perms=container.clusters.get,container.clusters.delete,container.operations.get,compute.disks.get,compute.disks.delete,compute.networks.get,compute.networks.delete,compute.networks.updatePolicy,compute.subnetworks.get,compute.subnetworks.delete,artifactregistry.repositories.get,artifactregistry.repositories.delete
  if existe iam roles describe odinInfra02Freio; then acao=update; else acao=create; fi
  G iam roles $acao odinInfra02Freio --title="ODIN-INFRA-02 freio" --permissions=$perms >/dev/null
  papel() { tentar G projects add-iam-policy-binding $P --member="serviceAccount:$1" --role="$2" --condition="$condicao"; }
  papel "$FREIO" "projects/$P/roles/odinInfra02Freio"
  papel "$FREIO" roles/workflows.invoker
  papel "$MAQUINA" roles/container.defaultNodeServiceAccount
  papel "$GITHUB" roles/container.admin
  papel "$GITHUB" roles/compute.viewer
  papel "$GITHUB" roles/artifactregistry.reader
  papel "$GITHUB" roles/workflows.invoker
  tentar G iam service-accounts add-iam-policy-binding "$MAQUINA" --role=roles/iam.serviceAccountUser --member="serviceAccount:$GITHUB"

  echo "GOOGLE 3/6 Confiança no GitHub (só o workflow odin-nuvens.yml, na main)"
  regra="assertion.repository_id == '1283590616' && assertion.ref == 'refs/heads/main' && assertion.workflow_ref == '$REPO/.github/workflows/odin-nuvens.yml@refs/heads/main' && assertion.event_name in ['workflow_dispatch', 'schedule']"
  existe iam workload-identity-pools describe odin-github --location=global || G iam workload-identity-pools create odin-github --location=global --display-name="ODIN GitHub"
  if existe iam workload-identity-pools providers describe github --workload-identity-pool=odin-github --location=global; then acao=update-oidc; else acao=create-oidc; fi
  tentar G iam workload-identity-pools providers $acao github --workload-identity-pool=odin-github --location=global --issuer-uri=https://token.actions.githubusercontent.com \
    --attribute-mapping="google.subject=assertion.repository_id,attribute.repository_id=assertion.repository_id" --attribute-condition="$regra"
  tentar G iam service-accounts add-iam-policy-binding "$GITHUB" --role=roles/iam.workloadIdentityUser \
    --member="principalSet://iam.googleapis.com/projects/$N/locations/global/workloadIdentityPools/odin-github/attribute.repository_id/1283590616"

  echo "GOOGLE 4/6 Bucket das cópias (cada arquivo some em 30 dias) e alerta de gasto"
  existe storage buckets describe "gs://$P-$NOME" || G storage buckets create "gs://$P-$NOME" --location=$R --uniform-bucket-level-access --public-access-prevention --soft-delete-duration=0
  echo '{"rule":[{"action":{"type":"Delete"},"condition":{"age":30}}]}' > /tmp/odin-ciclo.json
  G storage buckets update "gs://$P-$NOME" --lifecycle-file=/tmp/odin-ciclo.json >/dev/null
  tentar G storage buckets add-iam-policy-binding "gs://$P-$NOME" --member="serviceAccount:$GITHUB" --role=roles/storage.admin
  conta=$(G billing projects describe $P --format='value(billingAccountName.basename())' || true)
  moeda=$(gcloud billing accounts describe "$conta" --format='value(currencyCode)' 2>/dev/null || true)
  case "$moeda" in BRL) valor=200BRL;; USD) valor=35USD;; *) valor=;; esac
  if [ -n "$valor" ] && { grep -qx $NOME <<< "$(gcloud billing budgets list --billing-account="$conta" --format='value(displayName)' 2>/dev/null)" ||
    gcloud --quiet billing budgets create --billing-account="$conta" --display-name=$NOME --budget-amount=$valor --filter-projects="projects/$P" --threshold-rule=percent=0.5 --threshold-rule=percent=1.0 >/dev/null; }; then echo "  alerta de $valor por mês no projeto"
  else echo "  AVISO: alerta não criado. O desligamento automático não depende dele."; fi

  rede() {
    existe compute networks describe $NOME || G compute networks create $NOME --subnet-mode=custom >/dev/null
    existe compute networks subnets describe $NOME --region=$R || G compute networks subnets create $NOME --network=$NOME --region=$R --range=10.78.0.0/20 \
      --secondary-range=pods=10.80.0.0/16,servicos=10.79.0.0/20 >/dev/null
    existe compute disks describe $NOME-dados --zone=$Z || G compute disks create $NOME-dados --zone=$Z --size=10GB --type=pd-balanced --labels=projeto=$NOME >/dev/null
    existe artifacts repositories describe $NOME --location=$R || G artifacts repositories create $NOME --location=$R --repository-format=docker --labels=projeto=$NOME >/dev/null
  }
  echo "GOOGLE 5/6 Desligamento automático, testado de verdade antes de ligar o cluster"
  tentar G workflows deploy odin-infra-02-desligar --location=$R --source=gcp-desligar.yaml --service-account="$FREIO"
  rede
  for _ in 1 2 3 4; do
    saida=$(G workflows run odin-infra-02-desligar --location=$R --data='{"prazo":0}' --format='value(state)' || true)
    [ "$saida" = SUCCEEDED ] && break; sleep 30
  done
  [ "$saida" = SUCCEEDED ] || parar "o desligamento automático não funcionou; o cluster não foi criado"
  if existe compute networks describe $NOME || existe compute disks describe $NOME-dados --zone=$Z; then parar "o desligamento automático deixou recursos para trás"; fi
  echo "  teste aprovado: disco, registro de imagens e rede foram apagados"
  if existe scheduler jobs describe odin-infra-02-desligar --location=$R; then acao=update; else acao=create; fi
  G scheduler jobs $acao http odin-infra-02-desligar --location=$R --schedule="7 */2 * * *" --time-zone=Etc/UTC --oauth-service-account-email="$FREIO" \
    --uri="https://workflowexecutions.googleapis.com/v1/projects/$P/locations/$R/workflows/odin-infra-02-desligar/executions" \
    --message-body="{\"argument\": \"{\\\"prazo\\\": $prazo}\"}" >/dev/null

  echo "GOOGLE 6/6 Cluster (a criação segue sozinha por cerca de 8 minutos)"
  rede
  tentar G artifacts repositories add-iam-policy-binding $NOME --location=$R --role=roles/artifactregistry.writer --member="serviceAccount:$GITHUB"
  tentar G artifacts repositories add-iam-policy-binding $NOME --location=$R --role=roles/artifactregistry.reader --member="serviceAccount:$MAQUINA"
  G container clusters create $NOME --zone=$Z --release-channel=regular --num-nodes=1 --machine-type=e2-standard-2 --disk-type=pd-balanced --disk-size=30 \
    --network=$NOME --subnetwork=$NOME --enable-ip-alias --cluster-secondary-range-name=pods --services-secondary-range-name=servicos \
    --service-account="$MAQUINA" --workload-pool=$P.svc.id.goog --logging=SYSTEM --monitoring=SYSTEM --no-enable-managed-prometheus \
    --labels=projeto=$NOME --async >/dev/null
  echo; echo "PRONTO NO GOOGLE CLOUD. Desligamento automático: $(data $DIAS '%Y-%m-%dT%H:%M:%S') UTC. Pode fechar esta janela."
}

if [ -n "${AWS_EXECUTION_ENV:-}" ] || ! command -v gcloud >/dev/null; then preparar_aws; else preparar_gcp; fi
