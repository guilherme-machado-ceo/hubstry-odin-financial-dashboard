# Imagens do ODIN-INFRA-01. Contexto de build: raiz do repositório.
#   coletor        diario, mercados, agro (Node + biblioteca padrão do Python)
#   coletor-clima  previsao, oceano
#   coletor-chuva  chuva
#   carga          histórico do Git, já exportado em infra/odin/.historico
#   copia          envia o backup para fora do cluster
# Os coletores e validadores são copiados de scripts/, sem alteração.
FROM node:24-bookworm-slim@sha256:57701ab7c5e907b8a28c043c4ae5dad66156fc2016bc05602f07d688cf2c0202 AS node

FROM python:3.12-slim-bookworm@sha256:632b142d1919e68b62ff253ce73cec78dc0ea7ae7809f096f50e36311ac3d0b2 AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=/app/infra/odin ODIN_APP=/app HOME=/tmp MPLCONFIGDIR=/tmp
WORKDIR /app
COPY infra/odin/requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
COPY infra/odin/sql infra/odin/sql
COPY infra/odin/odin_infra infra/odin/odin_infra
USER 10001

FROM base AS coletor
COPY --from=node /usr/local/bin/node /usr/local/bin/node
COPY package.json ./
COPY scripts scripts
COPY src/lib src/lib
ENTRYPOINT ["python", "-m", "odin_infra.coletar"]

FROM base AS coletor-clima
USER root
COPY scripts/forecast/requirements.txt /tmp/forecast.txt
COPY scripts/oisst/requirements.txt /tmp/oisst.txt
RUN pip install --no-cache-dir -r /tmp/forecast.txt -r /tmp/oisst.txt
COPY scripts/forecast scripts/forecast
COPY scripts/oisst scripts/oisst
USER 10001
ENTRYPOINT ["python", "-m", "odin_infra.coletar"]

FROM base AS coletor-chuva
USER root
COPY scripts/rainfall/requirements.txt /tmp/chuva.txt
RUN pip install --no-cache-dir -r /tmp/chuva.txt
COPY scripts/rainfall scripts/rainfall
USER 10001
ENTRYPOINT ["python", "-m", "odin_infra.coletar"]

FROM base AS carga
COPY infra/odin/.historico /historico
ENTRYPOINT ["python", "-m", "odin_infra.historico", "carregar", "/historico"]

FROM base AS copia
USER root
RUN pip install --no-cache-dir boto3==1.45.7
USER 10001
ENTRYPOINT ["python", "-m", "odin_infra.copia", "/copia"]
