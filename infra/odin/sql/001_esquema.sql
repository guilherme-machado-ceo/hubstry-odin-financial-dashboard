-- ODIN-INFRA-01: persistência das coletas. Idempotente.
CREATE SCHEMA IF NOT EXISTS odin;
SET search_path = odin;

CREATE TABLE IF NOT EXISTS fonte (
  id text PRIMARY KEY, nome text NOT NULL, url text NOT NULL, licenca text
);

-- Uma linha por execução de coletor, inclusive as que falham.
CREATE TABLE IF NOT EXISTS execucao (
  id uuid PRIMARY KEY, coletor text NOT NULL, ambiente text NOT NULL,
  inicio timestamptz NOT NULL, fim timestamptz,
  status text NOT NULL CHECK (status IN ('em_andamento','sucesso','inalterado','falha_parcial','falha')),
  codigo_saida int, log text
);
CREATE INDEX IF NOT EXISTS execucao_coletor_inicio ON execucao (coletor, inicio DESC);

-- O que aconteceu com cada fonte ou arquivo dentro da execução.
CREATE TABLE IF NOT EXISTS execucao_item (
  execucao_id uuid NOT NULL REFERENCES execucao ON DELETE CASCADE, item text NOT NULL,
  status text NOT NULL CHECK (status IN ('atualizado','inalterado','fonte_indisponivel','bloqueado_validacao','falhou')),
  detalhe text, PRIMARY KEY (execucao_id, item)
);

-- Arquivo exatamente como foi publicado. O SHA-256 identifica os bytes.
-- sha256_dados ignora o carimbo de coleta: mostra quando o dado de fato mudou.
CREATE TABLE IF NOT EXISTS snapshot (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, arquivo text NOT NULL,
  sha256 char(64) NOT NULL, sha256_dados char(64) NOT NULL, bytes int NOT NULL,
  coletado_em timestamptz NOT NULL, conteudo bytea NOT NULL,
  execucao_id uuid REFERENCES execucao,
  UNIQUE (arquivo, sha256),
  CHECK (sha256 = encode(sha256(conteudo), 'hex')), CHECK (bytes = octet_length(conteudo))
);
CREATE TABLE IF NOT EXISTS snapshot_commit (
  commit_sha char(40) NOT NULL, arquivo text NOT NULL, commit_em timestamptz NOT NULL,
  snapshot_id bigint NOT NULL REFERENCES snapshot, PRIMARY KEY (commit_sha, arquivo)
);

-- Valor numérico com a natureza declarada. Valores de fallback não têm natureza aceita: o banco os recusa.
CREATE TABLE IF NOT EXISTS observacao (
  serie text NOT NULL, referencia timestamptz NOT NULL,
  emitido_em timestamptz NOT NULL DEFAULT '-infinity',   -- só previsões: início do ciclo do modelo
  valor double precision NOT NULL CHECK (valor = valor AND abs(valor) < 'infinity'),
  unidade text NOT NULL,
  natureza text NOT NULL CHECK (natureza IN ('observacao','derivado','estimativa','previsao')),
  preliminar boolean NOT NULL DEFAULT false,
  fonte_id text NOT NULL REFERENCES fonte,
  snapshot_id bigint NOT NULL REFERENCES snapshot,       -- primeiro arquivo carregado com o valor
  visto_em timestamptz NOT NULL,                         -- coleta mais recente que trouxe o valor
  PRIMARY KEY (serie, referencia, emitido_em, valor, preliminar)  -- revisões viram novas linhas
);
CREATE INDEX IF NOT EXISTS observacao_snapshot ON observacao (snapshot_id);

CREATE TABLE IF NOT EXISTS noticia (
  url_sha256 char(64) PRIMARY KEY, titulo text NOT NULL, url text NOT NULL, veiculo text,
  publicado_em timestamptz, tema text, snapshot_id bigint NOT NULL REFERENCES snapshot
);

-- Valor vigente de cada ponto: o do arquivo coletado mais recentemente.
CREATE OR REPLACE VIEW observacao_vigente AS
SELECT DISTINCT ON (serie, referencia, emitido_em) *
FROM observacao ORDER BY serie, referencia, emitido_em, visto_em DESC, preliminar;

CREATE OR REPLACE VIEW situacao_coletas AS
SELECT coletor, count(*) AS execucoes,
  count(*) FILTER (WHERE status IN ('sucesso','inalterado')) AS boas,
  count(*) FILTER (WHERE status = 'falha_parcial') AS parciais,
  count(*) FILTER (WHERE status = 'falha') AS falhas,
  max(inicio) FILTER (WHERE status IN ('sucesso','inalterado')) AS ultima_boa
FROM execucao GROUP BY coletor;
