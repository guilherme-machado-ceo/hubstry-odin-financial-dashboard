# Changelog

Todas as mudanças notáveis deste projeto são documentadas neste arquivo.
Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/).

## [Agro: IBGE e NASA independentes] — 2026-12-26

### Alterado
- A safra (IBGE) é publicada mesmo sem resposta do satélite, e vice-versa. A fonte
  que falha mantém o último valor válido, com a data da consulta original.
- `agro.json` ganha `retrievedAt` por fonte, a situação de cada uma e a
  identificação do satélite, do produto e da resolução. Os arquivos antigos seguem aceitos.

### Adicionado
- Aviso de série encerrada em PT/EN: o satélite Terra parou de observar em 1/12/2026.
- Exportação da seção, com a data e a identificação de cada fonte.
- `scripts/test-agro-ui.mjs` no `data-checks.yml`.

## [Prova em Kubernetes com respostas gravadas] — 2026-12-26

### Alterado
- Em pull request, a prova usa respostas reais gravadas, com origem, data e
  SHA-256, e confere o estado exato de cada cenário no banco. Limite: 10 minutos.
- As fontes reais passam a uma execução semanal ou manual
  (`odin-fontes-reais.yml`), que abre uma issue com a fonte responsável pela falha.

## [Carbono tokenizado por identificador · issue #94] — 2026-12-26

### Corrigido
- A coleta escolhia protocolos por trecho do nome e incluía AtmosSoft (jogos) e
  Moss Genomics. Agora usa o `id` da DefiLlama: 1953 (Toucan Protocol) e 781
  (KlimaDAO). A tela e a exportação também descartam os dois de arquivos antigos.
- Zero, ausência de valor, protocolo fora da lista, coleta atrasada e falha de
  leitura passam a ser estados distintos, com aviso em PT/EN.
- A exportação JSON da seção só é liberada depois que cripto, stablecoins e RWA
  terminam de carregar. Valores de reserva levam a data de referência
  (19/07/2026) no selo e no arquivo.
- O validador confere `id`, `slug`, `status` e duplicidade, e segue aceitando os
  arquivos históricos.

### Adicionado
- `scripts/test-tokenized-carbon.mjs` no `data-checks.yml`.

## [Correção factual · Panda Bond soberano do Brasil] — 2026-12-26

Atualiza o painel com o resultado oficial da emissão (Tesouro Nacional,
10/12/2026, via Agência Gov). Substitui a versão de 09/12 deste PR, que
tratava a oferta como anunciada e não executada.

### Corrigido
- Banner, `i18n` (`banner.*`), pontos de inflexão e camada "Brasil em foco":
  RMB 4,5 bilhões emitidos (3 anos, 2,60% a.a.; 5 anos, 2,99% a.a.).
- Textos que ainda diziam "não emitido" ou "marca a ser superada pelo Brasil",
  e o legado "CNY 6 bilhões · junho de 2025".

### Adicionado
- PandaBondTracker: evento de 10/12/2026 (`issued`) com volume, cupom e
  vencimento por série, e link para a Ed. 019.
- Status `historic` para a carta de 25/06, a entrevista de 05/08 e o anúncio
  de 08/12, preservados como registro.
- `scripts/test-panda-ed019.mjs` no `data-checks.yml`.

## [CL-01 · Chuva por estação no RJ (experimental)] — 2026-12-09

Piloto do módulo climático (RFC-ODIN-CLIMATE-001), com gate da revisão
independente (Luna, v0.3) e autorização do founder. Série histórica, não alerta.

### Adicionado
- `scripts/rainfall/`: núcleo puro (`rain_core.py`, só biblioteca padrão),
  coleta via pyuniplu (`fetch_rain.py`), gate independente (`validate_rain.py`)
  e 37 testes offline (`test_rain.py`). Só entram estações com resolução
  declarada de 1440 min; sub-diárias e de resolução desconhecida são excluídas
  e contadas. Relatório técnico com duplicidades e conflitos por estação.
- `.github/workflows/rainfall.yml`: mesmo desenho de permissões do ENSO e do
  Agro; escrita só no job `commit_snapshot`, que nunca roda em PR.
- `src/components/RainfallSection.tsx` e `src/data/rainfall.ts`: seção PT/EN,
  24 meses-calendário com lacunas preservadas; sem snapshot válido (validação
  estrutural de metadados, avisos, escopo, normais e séries), não renderiza.
- `scripts/test-rainfall-ui.mjs` (no `data-checks.yml`) e verificações do
  `rainfall.yml` em `scripts/test-security-baseline.mjs`.
- `docs/adr/0001-rainfall-uniplu-rj.md`.

## [Remoção da camada de insights por LLM] — 2026-10-20

Decisão de produto: o ODIN deixa de gerar leituras por modelo de linguagem e de
usar NVIDIA e Huawei MaaS. Passa a ser um dashboard de dados determinístico.
Etapa 1 (#73): interface e workflows. Etapa 2 (esta): limpeza do repositório.

### Removido
- **Geração, gate, promoção, proveniência, revisão e correções editoriais** dos
  insights, com os scripts (`ai-provider`, geradores, validadores, promoção,
  `evidence-consistency`, `contract-v11`, `editorial-contract`, perfis de seção,
  uso de tokens, `nvidia-smoke`), os testes correspondentes, `contracts/`,
  os manifestos de `editorial-corrections/` e os artefatos
  `public/data/insights.json`, `insights.v2.json` e `evidence/`.
- **Earth-2**: `scripts/earth2/` e `public/data/earth2-forecast.json`
  (a seção de previsão usa o ECMWF AIFS desde o AIFS-2).
- **Documentação de insights**: contratos de inteligência (v1 e v1.1) e os ADRs
  de MaaS, ODIN Insights vNext, versionamento de prompt, proveniência por seção,
  section profiles e merge de seções.
- **`public/data/sources/cbam-carbon.json`**: `src/data/carbonData.ts` passa a
  ser a única fonte do preço do CBAM (revisão manual trimestral a partir da
  fonte oficial); `dataAudit.ts` e `docs/data-audit.md` apontam para ele.
- Comandos `insights:usage`, `insights:validate` e `insights:consistency`.

### Alterado
- `README.md` e `docs/README.md` descrevem só arquitetura e operação dos dados.
- `scripts/test-credibility.mjs` deixa de testar o Briefing (removido no #73) e
  passa a rodar no `data-checks.yml`.
- Comentários de `Earth2ForecastSection.tsx`, `aifs_core.py` e `test_aifs.py` não
  citam mais arquivos nem provedores removidos (sem mudança de comportamento).

### Mantido
Seções de dados, "Fontes e sinais", auditoria das fontes, vocabulário
controlado, workflows de dados e o ECMWF AIFS.

## [AIFS-2 · seção de previsão passa a exibir o ECMWF AIFS] — 2026-10-07

Escopo restrito à apresentação da previsão. Nemotron, Insights, demais seções
e os arquivos/workflows do Earth-2 não foram alterados.

### Alterado
- **Seção de previsão** (`Earth2ForecastSection.tsx`, mesmo componente e mesmo
  contrato de dados): passa a ler `public/data/aifs-forecast.json`. Título,
  selo e descrição citam o ECMWF AIFS; horizonte em dias calculado do dado
  (15 dias) em vez de "10 dias" fixo; horário do ciclo formatado em UTC de
  fato; sai a afirmação "atualizada 2x/dia".
- **Retirada do snapshot Earth-2 de 29/09 da tela**: o site deixa de ler
  `earth2-forecast.json` (o arquivo permanece no repositório, sem uso).
- **README**: as duas linhas da tabela de fontes que citavam o Earth-2.

### Adicionado
- **Atribuição ECMWF** (CC BY 4.0) abaixo da seção, lida do próprio snapshot,
  e fonte `ecmwf-aifs` no painel de fontes (o antigo `nvidia-earth2` nunca
  esteve registrado, então o clique não abria nada).
- **Rótulo da fonte corrigido**: a linha reaproveitava o texto da seção vizinha
  ("Open-Meteo / NASA GISS") antes do nome da fonte; agora diz só "Fonte: ECMWF
  AIFS — Open Data (CC BY 4.0)".
- **Aviso de defasagem**: se o ciclo tiver mais de 36 h, a seção mostra a data
  do ciclo e "atualização pendente".

## [AIFS-1 · previsão por IA do ECMWF, sem GPU] — 2026-10-07

O endpoint hospedado do FourCastNet (NVIDIA Earth-2) passou a aceitar só
amostras de demonstração (`input_id` 0–3), sem estado inicial próprio; o
workflow Earth-2 nunca concluiu no CI e foi desabilitado manualmente. Este
passo adiciona uma fonte substituta que não exige GPU. **O site não muda
ainda**: o arquivo novo não é lido pela interface; a troca na tela é o passo
seguinte. Nenhum arquivo do Earth-2 foi alterado ou removido.

### Adicionado
- `scripts/forecast/fetch_aifs.py`: baixa o ciclo mais recente do ECMWF AIFS
  Single (dado aberto, CC BY 4.0, uso comercial com atribuição) — 2t, 10u,
  10v, msl de 6 em 6 h até 15 dias — e extrai as mesmas 8 cidades, no mesmo
  formato de `earth2-forecast.json`, gravando `public/data/aifs-forecast.json`.
- `scripts/forecast/aifs_core.py` + `validate_forecast.py`: gate
  determinístico (completude, horário válido, faixas físicas, saltos em 6 h,
  piso tropical, frescor do ciclo). Se bloquear, nada é gravado.
- `scripts/forecast/test_aifs.py`: 17 testes offline, inclusive leitura de um
  GRIB sintético ponta a ponta.
- `.github/workflows/aifs-forecast.yml`: no PR roda testes + previsão real +
  gate e publica o JSON como artefato (sem gravar); por disparo manual no
  `main`, grava o snapshot. Sem agendamento nesta etapa.

## [M3 passo 2 · gerador e prompt Founder/CEO (contrato v1.1)] — 2026-10-01

Aprovado por Guilherme e pela IA parceira. **Sem chamada ao Nemotron**: o
shadow continua manual e o primeiro run com custo é o passo 3. O M1 publicado
(v1.0) não foi alterado e segue como baseline de regressão.

### Alterado
- **Recomendação × obrigação legal × implicação** (revisão da IA parceira):
  deôntico dirigido a um ator é recomendação com QUALQUER verbo ("governos
  devem avaliar" agora bloqueia); só passa necessidade hipotética com verbo de
  acompanhamento ("podem precisar acompanhar"). Obrigação legal só é aceita
  quando ancorada em norma da seção ou referência jurídica da evidência — a
  mesma frase sem âncora bloqueia. Fixtures em três categorias (17
  contextuais, 3 obrigações ancoradas, 23 recomendações) + 2 sem âncora.
- **Gerador** (`generate-insights-shadow.mjs`, prompt 4.0.0, contrato 1.1):
  provenance com `verification × derivation` definida pelo código; eventos do
  CBAM montados pelo código a partir das datas-chave (EVENT opcional); prompt
  pede What to Watch PT/EN e lente Founder/CEO com claimRefs e linguagem
  contextual; retry de contrato usa `validateModelOutputV11` (estrutura +
  regras semânticas da lente e da recomendação).
- **Interface**: InsightBox mostra a lente Founder/CEO e o What to Watch no
  idioma; Briefing usa a 1ª implicação da lente em "Por que importa" (v1.1),
  What to Watch em EN quando gerado e passa a mostrar "De onde veio" (link da
  fonte do fato). Resumo de revisão mostra lente, What to Watch EN e eixos de
  procedência.
- **Workflow shadow**: toda geração (aprovada ou bloqueada) é salva no branch
  `shadow-samples` (`samples/<runId>/`), para calibração; `vercel.json` não
  faz deploy desse branch.

### Adicionado
- `scripts/test-pipeline-v11.mjs` (CI): roda gerador → gate → promoção →
  Briefing num diretório temporário, com entradas congeladas e
  `scripts/pipeline-mock.mjs` (relógio fixo, Open-Meteo sintético, respostas
  v1.1). Cenários ok, retry (lente com recomendação corrigida no retry) e
  block (gate bloqueia, artefato é escrito, promoção recusa).
- `scripts/briefing-literal-check.mjs`: regra literal do Briefing + as 4
  respostas do teste dos 3 minutos (CI), compartilhada pelos testes.

## [Contrato v1.1 · Data & Intelligence Contract] — 2026-10-01

Passo 1 do M3, aprovado por Guilherme e pela IA parceira: congelar o contrato
antes de gerar a lente Founder/CEO. Sem geração por IA neste PR.

### Adicionado
- `docs/odin-intelligence-contract-v1.1.md`: cadeia SOURCE → DATA → (EVENT)
  → CLAIM → CONTEXT → INTERPRETATION → DECISION LENS; procedência em dois
  eixos na provenance; EVENT opcional; What to Watch bilíngue
  (`signalPt/En`, `whyItMattersPt/En`, `sourceId`, `expectedDate`); lente
  Founder/CEO sem número, data, fonte ou causalidade novos; correção editorial
  `wording | structural`; critérios de aceite do M3.
- `scripts/contract-v11.mjs`: regras determinísticas. Linguagem de
  recomendação bloqueada por padrões (R1 deôntico + ação, R2 ato de fala,
  R3 imperativo inicial, R4 oferta de oportunidade), com exceção para
  obrigação jurídica descrita.
- Fixtures `contracts/contract-v1.1/`: 20 frases contextuais e 19
  recomendações (PT/EN) e uma seção carbon v1.1 completa.
- `scripts/test-contract-v11.mjs` no CI: fixtures, base v1.1 em schema +
  consistência + regras, 24 mutações com a regra esperada, compatibilidade
  do M1 publicado (v1.0).

### Alterado
- Shadow gate e promoção aceitam `intelligenceContractVersion` 1.0 e 1.1;
  para 1.1, `contractV11Valid` entra no gate, no `generationReport` e no
  resumo de revisão. A promoção preserva a versão do artefato.
- Consistência e contrato editorial leem What to Watch nas duas formas e
  passam a cobrir o texto da lente.

## [PR 2c · dados abertos, procedência em dois eixos e retiradas] — 2026-10-01

Origem: plano aprovado por Guilherme e pela IA parceira. Regras: só dados
abertos; sem equivalente metodologicamente compatível, a série sai ou fica
como não verificada — nunca é renomeada para parecer equivalente.

### Adicionado
- **Coleta de dados abertos** `scripts/fetch-open-markets.mjs` + workflow
  `open-markets.yml` (semanal e manual, sem chave). Gera
  `src/data/generated/open-markets.json` com método, verificação, derivação,
  URL e datas de cada série. Coleta de 2026-10-01.
- **Diferencial de juros soberanos de 10 anos vs EUA (pb)**, OCDE MEI: México +448 pb (2026-08), Índia +218 pb (2026-07), África do Sul +407 pb (2026-08), Chile +95 pb (2026-07).
  Δ12m e tendência pela regra |Δ| < 25 pb = estável. Lacunas declaradas:
  Brasil, China, Rússia, Colômbia, Argentina.
- **Volatilidade cambial anualizada** calculada do câmbio diário (Fed H.10;
  TRM): 2025 — BRL 11%, MXN 9.5%, INR 4.6%, CNY 2.6%, ZAR 10.1%, COP 11.7%. Lacunas: ARS, RUB, TRY, IDR.
- **Petróleo**: médias anuais de Brent e WTI (EIA). Brent 2025 = US$
  69.14 (era 74,5 na série antiga).
- **Procedência em dois eixos obrigatória** em todo indicador das camadas:
  `verification` (verified | unverified) e `derivation` (direct |
  transformed | derived | estimated), com atributos `data-*` e *tooltip*.
  Glossário ganha "verificado", "direto" e "transformado".
- Teste `scripts/test-open-markets.mjs` no CI.

### Removido
- **Score de estabilidade**: gráfico, camada, entrada do filtro regional,
  exports, tipos, textos e testes.
- **Série Bloomberg** (spreads, volatilidade "2025e", médias de petróleo) e o
  `sourceRef` correspondente; **produção BRICS+ e petroyuan** do gráfico de
  petróleo. Todos registrados como "retirado" em `dataAudit.ts`.

### Alterado
- Botões de fonte dos pontos de inflexão apontam para a fonte de cada ponto
  (antes, todos abriam "Bloomberg").

## [PR 2b · Briefing ODIN e linguagem de produto] — 2026-10-01

Origem: plano aprovado por Guilherme e pela IA parceira, com duas salvaguardas:
vocabulário controlado só para rótulos/títulos/selos/estados, e Briefing sem
inferência nova (seleção + condensação do M1 revisado).

### Adicionado
- **Briefing ODIN** no topo (`src/components/BriefingODIN.tsx`,
  `src/data/briefing.ts`): por seção com M1 aprovado e `reviewedBy`, *O que
  aconteceu* (primeiro claim de fato), *Por que importa* (Tese ODIN, sem o
  rótulo "Interpretação:" e com maiúscula inicial), *O que observar* (What to Watch) e *Ver
  evidências* (âncora da seção). Trechos literais; nenhuma tese entre seções.
- **Glossário PT/EN** (`src/data/glossary.ts`, 24 termos) para rótulos,
  títulos, selos e estados; elementos marcados com `data-term`.
- Teste `scripts/test-briefing.mjs` no CI: cada linha do Briefing é trecho
  literal do M1 da própria seção, nada vem de outra seção, seções não
  revisadas ficam fora; todo `data-term` exibe exatamente o termo do
  glossário em PT e EN; nomes das camadas do M1 iguais ao glossário.

### Alterado
- "Camadas ODIN · estruturais · sem IA" → **"Fontes e sinais"** (· sem IA
  como informação secundária).
- **"não verificado"** em cinza (antes laranja, como alerta), com a definição
  no *tooltip* e uma **legenda única** abaixo dos KPIs do topo.

### Sem alteração
- Dados, fontes, série Bloomberg, score de estabilidade e pipeline de IA.

## [PR 2a · auditoria das fontes públicas] — 2026-10-01

Origem: plano aprovado por Guilherme e pela IA parceira (PR 1 → 2a → 2b → 2c →
M3). Regra: nenhum número entra como verificado sem URL oficial e data. Só
dados abertos (OSINT); nenhuma fonte paga.

### Adicionado
- **Registro de auditoria** `src/data/dataAudit.ts` (fonte única) e resumo
  `docs/data-audit.md`: 21 conjuntos de dados — 7 verificados, 4 corrigidos,
  6 não verificados, 4 a substituir no PR 2c.
- **Marca "não verificado"** nos KPIs do topo (mercado LC, crescimento,
  comércio BRICS em moeda local, desembolsos do NDB) e nos indicadores das
  Camadas ODIN cujo dado não tem fonte oficial conferida.
- Teste `scripts/test-data-audit.mjs` no CI: evidência com URL e data para
  todo dado verificado/corrigido, valores do código iguais às evidências e
  marcação visível na interface.

### Corrigido
- **TCX**: volume de 2025 de US$ 3,2 bi para **US$ 2,84 bi**; KPI "hedge
  acumulado" de US$ 8,1 bi (número de carteira) para **~US$ 20 bi desde 2007**;
  "71 moedas" passa a dizer "desde 2007" (em 2025 foram 54). Fonte:
  comunicado de resultados de 28/05/2026.
- **Dívida bruta do Brasil**: 80,4% (abr/2026) para **82,6% (jul/2026)**, BCB
  SGS 13762; rótulo de "Governo Federal" para **Governo Geral**.
- **Reservas de ouro**: série 2015–2025 refeita com o arquivo trimestral do
  World Gold Council (dados FMI IFS, set/2026). Brasil em 2025: 270 t →
  **172,4 t**; China 2.353 → 2.306,3; Polônia 516 → 550,2; Turquia 765 →
  614,3 (ajuste técnico do WGC). "Ouro como % das reservas" atualizado para
  o fim de 2025; Rússia removida (total de reservas não publicado na série).
  Selo "est." removido do gráfico de ouro.
- **NDB**: o marco "25% → 30%" vira "meta de 30% (2022–2026)", conferida na
  estratégia oficial; a participação atual de 25% fica como não verificada.
- **Fontes**: swap PBOC–BCB passa a citar o anúncio oficial (gov.cn,
  13/05/2025); CIPS cita a divulgação oficial de 2024; `sourceRefs` com URLs
  e datas das evidências.

- **"%%" na interface**: rótulos com porcentagem (ex.: "Dívida Bruta (%% do
  PIB)", "Ouro como %% das reservas") exibiam o escape literal; `t()` agora
  converte para "%".

### Documentado
- A série atribuída ao **Bloomberg Terminal** não tem metodologia registrada
  no repositório; marcada para substituição por dados abertos no PR 2c.

## [PR 1 · filtro regional e apresentação de datas] — 2026-10-01

Origem: relato do Guilherme ("o filtro de regiões não muda nada") e revisão de
UX com a IA parceira. Reproduzido no navegador: o clique funcionava, mas o
efeito era invisível no topo, parcial na Volatilidade e contraditório nas
Camadas ODIN.

### Corrigido
- **Onde o filtro age**: com BRICS/LATAM selecionado, o topo mostra "Filtro
  aplicado: Spreads · Volatilidade · Dívida · Estabilidade ↓" (links para as
  seções). Os KPIs do topo são globais.
- **Volatilidade**: a tabela de detalhes passa a obedecer ao filtro (antes só
  o ranking).
- **Dívida**: pertencimento por país, como nas demais seções — o Brasil
  sumia do filtro BRICS porque a seção usava outro critério.
- **Camadas ODIN das 4 seções filtráveis** recalculam os indicadores com o
  subconjunto da região e exibem "região: X". Regra: nenhum número aparece
  como da região sem ter sido recalculado. Antes, com BRICS, o bloco dizia
  "maior spread · Argentina".
- **KPIs do topo**: cifrão duplicado ("$~$12B", "$$8.1B").

### Alterado
- **Datas, não julgamentos**: a interface deixa de exibir "desatualizado".
  Cada fonte mostra sua data de referência; o cabeçalho do bloco mostra o
  intervalo ("referência dos dados: 2024–2026"); só fontes ao vivo têm selo.
  O frescor continua calculado no modelo (`sourceFreshness`) para governança.
- `src/data/regions.ts`: fonte única de pertencimento regional.

### Testes
- `test-section-layers.mjs`: nenhum país fora da região nos indicadores
  recalculados (falha com o comportamento antigo — verificado); rótulo de
  região; visão global sem rótulo; nenhum "desatualizado" no HTML; "ao vivo"
  nas fontes ao vivo; as 4 seções usando `inRegion`; tabela da volatilidade
  filtrada; aviso no topo.

## [M2 · camadas estruturais] — 2026-10-01

Meta do M2: camadas ODIN nas 10 seções de dados sem ODIN Insight, **sem IA**.
M1 aceito em produção por Guilherme em 01/10/2026.

### Adicionado
- `src/data/sectionLayers.ts` — registro das camadas estruturais de Hero/PTAX,
  Brasil + Panda Bonds, Tamanho do mercado, Spreads, Volatilidade, TCX,
  Composição da dívida, Estabilidade, Ouro e Petróleo: fontes e data de
  referência, frescor (curado > 180 dias = desatualizado; APIs ao vivo
  marcadas), 2 a 3 indicadores **extraídos dos mesmos módulos de dados que a
  seção exibe** (nada digitado), eventos, 1 What to Watch ligado a uma fonte da
  seção e status da lente de Direito Econômico ("não aplicável nesta edição").
  Valores bilíngues (formatação pt-BR/en-US); estimativas marcadas.
- `src/components/SectionLayers.tsx` — bloco recolhível "Camadas ODIN ·
  estruturais · sem IA", fechado por padrão, com selo quando há dado
  desatualizado. Montado no `App.tsx` abaixo de cada seção; componentes das
  seções intocados. Earth-2 fora do escopo.
- `scripts/test-section-layers.mjs` — empacota registro e componente com
  esbuild e **renderiza** os 10 blocos em PT e EN (react-dom/server): fontes,
  datas, indicadores, What to Watch, lente jurídica, bloco fechado, nenhum
  `undefined`/`NaN`, App montando cada bloco. No CI de PR (com `npm ci`).

### Corrigido
- README: Panda Bonds tem data registrada por evento (verificação set/2026);
  a célula "sem data registrada" do #38 estava errada.

## [docs · README M1] — 2026-09-30

### Alterado
- README reescrito para o estado pós-M1: nome canônico, resumo em inglês,
  status e roadmap M1–M4, mapa das 16 seções (origem do dado, fonte, data de
  referência, camadas ODIN), as 5 camadas e suas regras, pipeline governado,
  proveniência e auditoria, fontes e providers (NVIDIA Nemotron ativo;
  Huawei Cloud MaaS como provider alternativo), operação e testes.
- Corrigido: a geração não roda mais localmente nem via MaaS por padrão; o
  diretório `logs/` citado antes não existe no repositório; PTAX, petróleo e
  clima consultam APIs ao vivo no navegador (não são snapshots).
- `docs/README.md`: nota apontando para a cadeia vigente (pipeline v2).

## [M1 fechado · revisão editorial do run adef] — 2026-09-30

Revisão humana do run `odin-20260930-174643-adef` (prompt 3.3.0), promovido
por guilherme-machado-ceo (shadow `36753798426`). Correção manual sobre o
artefato promovido, sem nova geração e sem fato novo; cada seção registra
`editorialCorrection`. Após a correção: gate completo PASS contra a
evidência do próprio run; proveniência intacta.

### Corrigido
- **carbon** — tese extrapolava "estabilidade de preço" a partir de dois
  pontos (agora marcada como interpretação, sem tendência); implicação
  `corporate` invertia a direção dos pedidos de dados (são importadores da UE
  que pedem a exportadores); `investors` repetia "preço estável"; grafia de
  "de minimis" e unidade em pt.
- **blockchain** — "permanece concentrado" pressupunha série temporal; a
  participação de 64% (cálculo do modelo) passa a ≈64,5%, explicitada como
  derivada.
- **climate** — "anomalia"/"déficit" pressupunham climatologia oficial; What
  to Watch ancorado em Brasília e na cadência diária da fonte; grafia.

### Matriz de aceite M1
Carbon, Blockchain e Climate × Contexto, Tese, Direito Econômico,
Stakeholders, What to Watch: **15/15**, com evidência, proveniência e
revisão humana.

### Pauta do M2 (autonomia editorial)
Tese sempre marcada como interpretação; proibir estabilidade/tendência a
partir de dois pontos; direção dos pedidos de dados do CBAM no contexto;
cálculos derivados explicitados; cadência da fonte também no whyItMatters.

## [insights-v3.3.0 · M1 Emergency MVP Gate] — 2026-09-30

Meta do M1: 3 seções (carbon, blockchain, climate) × 5 camadas (Contexto,
Tese, Direito Econômico, Stakeholders, What to Watch) × evidência × revisão
humana. Sem novos gates, profiles ou ADRs.

### Alterado
- **What to Watch = exatamente 1 item** por seção (temporário no M1).
- **Direito Econômico com fallback `not_material`**: declaração explícita de
  não materialidade e listas vazias; `low` sem obrigação de aparato normativo.
- **Mínimo de 2 stakeholders.** Completude das 5 camadas verificada no
  retry de contrato, no gate shadow e no promote (`checkLayerCompleteness`).
- **Retry de contrato de schema** (`ai-provider.mjs`): uma única nova
  tentativa devolvendo ao modelo os erros estruturais (ex.: itens vazios do
  run c876). Nada é apagado ou corrigido localmente; se persistir, o gate
  bloqueia. Eventos `schema_retry` registrados no `generationReport`.
- **Blockchain explicitamente snapshot** no contexto, com o What to Watch
  sugerido "próxima atualização do DefiLlama" (primeira comparação temporal).
- Correção de falso positivo do `snapshot_trend` (run c876): `limitations` e
  frases com negação explícita ("não é possível inferir tendência") não
  contam como linguagem de tendência.
- `InsightBox`: rótulo para `not_material` (antes aparecia cru) e tipo de
  `limitations` alinhado ao contrato (string).
- `PROMPT_VERSION` 3.2.0 → 3.3.0.

### Adicionado
- `scripts/test-contract-render.mjs` — alinhamento contrato ↔ InsightBox
  (5 camadas com cabeçalho e campos; todo enum com rótulo). Pegou as 3
  lacunas acima no código anterior.
- `scripts/test-m1-layers.mjs` — completude, caso c876, fallback
  not_material, negação em snapshot. Ambos no CI de PR.

## [gate-v1.4.1] — 2026-09-30

### Adicionado
- Observabilidade do gate: erros do validate-shadow e do promote viram
  anotações `::error::` do GitHub Actions (9 individuais + 1 agregada) e o
  resultado do gate vira `::notice::` — legíveis pela API de check-runs, sem
  baixar logs ou artefatos (`scripts/gh-annotations.mjs`).
- Shadow bloqueado publica o artefato `odin-insights-v2-shadow-blocked`
  para diagnóstico. **Não é promovível**: o promote só baixa
  `odin-insights-v2-shadow` e revalida tudo de qualquer forma.

## [insights-v3.2.0] — 2026-09-30

### Alterado
- Prompt do gerador shadow, alinhado ao contrato editorial do gate v1.4:
  - a mensagem por seção declara **forma temporal** (`snapshot`,
    `two_points`, `window_aggregate`), **referências jurídicas disponíveis**
    (ou "nenhuma") e, para cada fonte, **o que ela publica** (registry);
  - SYSTEM prompt: Direito Econômico só com referências listadas (sem
    citar de memória; pt e en com as mesmas referências); What to Watch só
    com sinais que a fonte publica, `expectedDate` nulo salvo data do
    contexto, sem limiares nem cadência inventados; snapshot não sustenta
    tendência; proibido reproduzir instruções no texto.
- Contexto de blockchain: a amostra RWA é descrita como dado ("amostra
  parcial, não total do setor") em vez de instrução ("do not sum"), que
  vazava para o texto publicado no run 8ab9.
- `PROMPT_VERSION` 3.1.0 → 3.2.0.

## [gate-v1.4] — 2026-09-30

Origem: revisão editorial humana do run `odin-20260930-155006-8ab9`, que
passou nos gates v1.3 mas continha afirmações não rastreáveis. Cada erro
encontrado virou fixture de regressão. Princípio: **rastreabilidade à
evidência, não presença de texto**.

### Adicionado
- `contracts/sources/registry.json` — capacidades declaradas por fonte:
  o que publica (`supports`), o que não publica (`outOfScope`) e a cadência
  de cada métrica.
- `scripts/editorial-contract.mjs`, aplicado dentro da consistência
  claim ↔ evidência (gate shadow e promote):
  - **What to Watch**: `expectedDate` e datas/números do texto presentes no
    material da seção; sinal sustentável pela fonte citada (registry);
    cadência compatível com a métrica (ex.: preço do CBAM é trimestral);
  - **Economic Law**: toda norma/instituição listada corresponde a uma
    referência jurídica registrada na evidência (`legalRefs`), em qualquer
    relevância; `high` exige norma + instituição + sourceRef; menções a
    normas numeradas ou siglas regulatórias sem registro bloqueiam;
    **equivalência referencial pt ↔ en** (mesmas referências, nomes podem
    diferir);
  - **forma temporal**: fonte `snapshot` não sustenta linguagem de tendência
    (What to Watch excluído);
  - **vazamento de prompt**: instruções reproduzidas no texto bloqueiam.
- `cbam-carbon.json`: `legalReferences` (Reg. (UE) 2023/956, simplificação
  de 2025, Comissão Europeia/DG TAXUD) e `temporalShape`.
- Fixtures: `8ab9-{carbon,blockchain,climate}.fail.json` (artefato real) e
  versões corrigidas `*.pass.json`; testes unitários de falso positivo e de
  equivalência pt/en.

### Alterado
- `corrected-climate.pass.json`: What to Watch reescrito — os sinais
  originais (regiões produtoras, bacias, INMET/CPTEC) não são publicados
  pela fonte citada.

### Atenção
- O `insights.v2.json` publicado (df75 corrigido) não passaria neste
  contrato no What to Watch de clima e blockchain; será substituído na
  próxima promoção. A fonte jurídica de blockchain continua fora de escopo:
  sem `legalRefs`, a seção deve declarar normas e instituições vazias.

## [gate-v1.3] — 2026-09-30

### Adicionado
- **Revisão humana auditável**: `scripts/review-summary.mjs` publica no
  resumo do job shadow (`$GITHUB_STEP_SUMMARY`) o que será aprovado —
  decisão e flags do gate, bloqueios, claims (tipo, texto, evidência,
  confiança), What to Watch, implicações e evidências com hash — e o
  `shadow_run_id` a informar na promoção. Roda também quando o gate bloqueia.
- O promote exige `ODIN_REVIEWER` (no workflow: `github.actor`) e grava por
  seção `reviewedBy`, `reviewedAt` e `reviewSource`
  (`shadowRunId`, `generationRunId`); o resumo do artefato promovido fica no
  job de promoção.
- `scripts/test-review-summary.mjs` no CI de PR.

## [gate-v1.2] — 2026-09-30

### Adicionado
- **Proveniência reproduzível**: o gerador shadow grava os bytes exatos de
  cada fonte usada em `public/data/evidence/<runId>/` e calcula o SHA-256
  sobre esses bytes; `provenance.dataPath` aponta para a cópia de evidência
  (imutável por run), não para o snapshot diário sobrescrito.
- `public/data/sources/cbam-carbon.json` — fonte curada do CBAM (preços
  trimestrais, datas-chave, de minimis, `validAsOf`, `nextReviewAt`),
  versionada; os valores saem do código do gerador.
- `scripts/verify-provenance.mjs` — recalcula os hashes; `--require` no
  gate shadow e no promote; verificação do `insights.v2.json` publicado no
  CI de PR.
- Workflow shadow publica as evidências no artefato; o promote as copia
  para o repositório, verifica os hashes e as commita junto com o insight.

### Alterado
- Clima: a resposta do Open-Meteo é persistida como evidência antes do
  cálculo (antes: buscada ao vivo e descartada, hash irreprodutível).
- Blockchain: hash sobre os bytes do arquivo (antes: `JSON.stringify` do
  objeto reparseado); `asOf` do snapshot de preços vem do arquivo (antes:
  data fixa no código).

### Manutenção
- Atualização do preço do CBAM: editar `public/data/sources/cbam-carbon.json`
  (novo trimestre em `prices`, `validAsOf`, `nextReviewAt`).

## [gate-v1.1] — 2026-09-30

### Adicionado
- **Freshness no gate v2** (`checkFreshness`, validate-shadow e promote):
  `validAsOf` dentro do `maxAge` da seção (carbon 100 d, blockchain 7 d,
  climate 45 d), sem data futura, e `nextReviewAt` não vencido.
- **Carbon Section Profile em produção**: o gerador shadow emite
  `sectionProfile`, `profileVersion` e `layers` para seções com profile
  registrado, via `scripts/section-profile-builder.mjs` — camadas
  determinísticas (fontes, datas-chave, indicadores, claims), não pedidas
  ao LLM.
- Testes: gate estrito, builder e freshness em `test-insights-profiles.mjs`.

### Alterado
- `validateSectionProfile(entry, id, { strict: true })` no gate: seção com
  profile registrado **sem** profile agora bloqueia (antes passava como
  "legado"). O modo padrão, compatível com o contrato legado, fica para o
  `insights.v2.json` publicado até a próxima promoção.

### Atenção operacional
- Com os valores atuais do contexto de carbono (`validAsOf` 2026-07-06,
  `nextReviewAt` 2026-10-05), a seção carbon passa a ser bloqueada no gate
  a partir de 2026-10-05, até o dado de preço do CBAM ser atualizado.

## [insights-v3.1.0] — 2026-09-30

### Adicionado
- `scripts/evidence-consistency.mjs` — consistência claim ↔ evidência
  determinística, aplicada no gate shadow e, de novo, no promote:
  1. números e datas de claims `fact` devem existir no material de fonte,
     com normalização pt/en (`1.321`/`1321`, `22,4`/`22.4`, datas por
     extenso → ISO);
  2. datas-chave com papel semântico (`keyDates`): a data associada a um
     evento deve ser a registrada para ele (início do regime definitivo do
     CBAM ≠ prazo da primeira declaração anual);
  3. comparações recalculadas em código (`comparisons`): acima/abaixo da
     referência não é inferido pelo modelo.
- O gerador shadow grava o material de fonte (e seu SHA-256), as datas-chave
  e as comparações por seção no `generationReport.json`.
- Fixtures de regressão com os erros reais do run
  `odin-20260930-134927-df75` (devem ser bloqueadas) e com as versões
  corrigidas (devem passar); rodam no CI de PR.

### Alterado
- Contexto de carbono: vigência do regime definitivo (2026-01-01) explícita
  e distinta do prazo da primeira declaração anual (2027-09-30).
- Contexto de clima: direção das comparações calculada e declarada.
- SYSTEM prompt: regras de datas-chave e de comparações.
- `PROMPT_VERSION` 3.0.1 → 3.1.0.

### Limitações conhecidas
- Inteiros de 0 a 10 e números colados a letras (CO2, Q2) não são checados.
- Comparações são avaliadas por frase; uma frase com as duas direções passa.

## [insights-v3.0.1] — 2026-09-30

### Alterado
- Nome canônico: **ODIN = Omnibus Digital Intelligence News** (decisão de
  marca de Guilherme Gonçalves Machado). "Financial & Geoeconomic
  Intelligence" permanece apenas como descritor do produto dashboard
  ("ODIN Intelligence Dashboard"). Substitui "Open Financial & Geoeconomic
  Intelligence Platform" no SYSTEM prompt do gerador shadow e no README.
- `PROMPT_VERSION` 3.0.0 → 3.0.1 (mudança de prompt, convenção do ADR 0003).

## [insights-v3.0.0-hotfix.1] — 2026-09-30

Correção editorial manual do artefato publicado (run
`odin-20260930-134927-df75`). **Sem nova geração**: o texto foi corrigido
diretamente no `insights.v2.json`; cada seção corrigida registra
`editorialCorrection` (data, método, motivo e campos alterados).

### Corrigido
- **carbon** — o regime definitivo do CBAM (Carbon Border Adjustment
  Mechanism) vigora desde 2026-01-01; 2027-09-30 é o prazo da primeira
  declaração anual. O artefato afirmava, como `fact` de confiança alta, que
  o regime "começa em 2027-09-30". Corrigidos: texto pt/en, `claim-2`,
  item do What to Watch e implicação `corporate`.
- **climate** — comparação invertida: 1321 mm está **abaixo** da
  referência de 1550 mm (a temperatura, 22,4 °C, está acima de 21,4 °C).
  Corrigidos: texto pt/en e `clim-bsb-003`.

### Origem
MVP Readiness Gate — auditoria de 2026-09-30. Ambos os erros passaram pelo
gate atual porque `evidenceRef` existente não verifica se a evidência
sustenta o claim; a checagem determinística claim ↔ evidência entra em PR
posterior.

## [auditoria-v1.2] — 2026-07-20

### Adicionado
- `npm run insights:validate` — primeiro teste automatizado do projeto:
  valida schema e proveniência do `insights.json` (campos obrigatórios,
  formatos ISO, `runId`, `generationStatus`) e regressão editorial
  bloqueante (siglas CBAM/BRICS+/RWA expandidas na 1ª ocorrência);
  heurística anti-total derivado (RN-006) como aviso. Referências:
  RNF-010 e "testes de regressão" do dogma editorial (SPEC/SDD no Notion).
- SPEC-001 (ODIN Insights) redigida no template SDD — documento de
  gestão mantido no Notion, conforme a tabela de fontes de verdade.

## [auditoria-v1.1] — 2026-07-19

Rodada de refinamento da estrutura de auditoria, incorporando 11 pontos
de revisão externa (IA):

### Adicionado
- `runId` por execução e por seção, vinculando run log ↔ insights.json
  sem depender de correlação por horário (commit d4d1b4d).
- Hashes SHA-256 de entrada/saída no run log (prova de qual snapshot
  alimentou o modelo).
- Registros de falha com `latencyMs`, `errorType` e `tokens: null`
  (null = consumo indeterminado; zero só com confirmação da API).
- Rotação mensal do run log (`logs/insights-runs-AAAA-MM.jsonl`).
- `npm run insights:usage` — soma auditável do consumo de tokens
  (commit 2d2b466).
- ADRs 0001–0004 marcados como Retrospectivos, com datas de decisão e
  documentação; template ganha política de edição.

### Corrigido
- Narrativa de "imutabilidade" substituída por "registros versionados,
  identificáveis e protegidos contra alteração não controlada" (git não
  é livro-razão imutável: force push e poderes de admin existem).
- Run log reclassificado como "registro técnico de consumo reportado
  pela API" — referência de cobrança é o painel comercial.
- Label de revisão renomeada para `external-ai-review` (o revisor é uma
  IA, não um auditor humano); issues #2–#5 atualizadas.
- Bump acidental de `react-dom` revertido (commit eccba6a).

## [insights-v2.3.1] — 2026-07-19

### Adicionado
- Prompt v2.3.1: capitalização definida como "estoque de valor de mercado
  (preço × oferta)" — proibido "capital alocado/investido"; proibido
  afirmar concentração sem métrica (participação percentual, HHI).
  Origem: revisão externa (microcorreções editoriais não bloqueantes).
- Estrutura de auditoria docs-as-code: `docs/adr/` (ADRs 0001–0004
  retroativos + template), este CHANGELOG e run log com consumo de
  tokens por execução.

## [insights-v2.3] — 2026-07-19

### Adicionado
- Regra anti-soma derivada: totais só com campo de total validado no
  contexto. Origem: revisão externa — o modelo somou os 3 maiores RWA
  (US$ 9,3 bi) e apresentou como total do setor (lista tem 8).
- Contexto blockchain: amostra RWA rotulada como parcial ("3 de N,
  não totalize").
- Filtro `SECTIONS` para regeneração direcionada (ADR 0004).

## [insights-v2.2] — 2026-07-19

### Adicionado
- Proveniência por seção: `promptVersion`, `generatedAt`,
  `generationStatus` (ADR 0002); InsightBox exibe "Gerado em" da seção e
  nota de texto preservado (i18n `insight.preserved`).
- Calibragem de confiança: inferência econômica não medida nos dados →
  `interpretation` nunca `high`. Origem: revisão externa.
- Hedge obrigatório em efeitos econômicos ("pode elevar/afetar").
- Framing legal do CBAM: obrigação de declarar é do importador
  autorizado na UE; exportador brasileiro pressionado indiretamente.

### Corrigido
- Removida chave espúria `precipAnomaly` do i18n EN (commit 93e74ea).

## [insights-v2.1] — 2026-07-19

### Corrigido
- Siglas com formato literal obrigatório na 1ª ocorrência (CBAM, BRICS+,
  RWA) — o modelo ignorava a regra genérica de nomenclatura.

## [insights-v2.0] — 2026-07-19

### Adicionado
- Schema v2 por seção: `dataAsOf`, `freshness` (fresh/stale por
  `maxAge`), `confidence` estruturada `{data, interpretation}`.
- Contexto carbono com `currentPeriod/currentPrice` — insight lidera com
  o dado vigente (antes citava Q1 em vez de Q2; revisão externa).
- Nota metodológica do score climático (`climate.scoreNote`) e rótulo de
  fuso horário nos timestamps (`formatUpdatedAt` com `timeZoneName`).

### Corrigido
- Removido argumento de emissões per capita do contexto CBAM (falácia
  ecológica: o mecanismo incide sobre emissões embutidas por
  produto/instalação — revisão externa).

## [insights-v1.x] — 2026-07-19

### Adicionado
- ODIN Insights: geração local via MaaS (ADR 0001) →
  `public/data/insights.json` → InsightBox nas seções carbon,
  blockchain e climate; selo "IA assistida · não revisado por analista".
- Merge com preservação de seções em caso de falha (ADR 0004) e timeout
  Open-Meteo ampliado para 30 s.

### Corrigido
- Limiar de minimis CBAM: anual e agregado por importador (o primeiro
  texto dizia "por produto" — erro factual).
- Timeout de uma seção não apaga mais as demais (perda do clima v1).
