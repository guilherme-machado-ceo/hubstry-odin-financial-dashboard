# ADR 0001: Chuva por estação no RJ a partir do UNIPLU-BR (CL-01)

- Status: proposto
- Data da decisão: 2026-12-09
- Data da documentação: 2026-12-09
- Natureza: Contemporâneo

## Contexto

A RFC-ODIN-CLIMATE-001 propôs incorporar dados de chuva de estações brasileiras ao ODIN. A primeira versão previa uma API com cadastro (Atlantic Cloud), cache em Parquet e DuckDB, armazenamento de objetos e oito sprints. Para o modo lean, a proposta foi reduzida a um ciclo único (CL-01), com piloto no estado do Rio de Janeiro. A redução passou pelo gate da revisão independente (Luna, v0.3, "GO condicionado"), e o founder autorizou a implementação.

As fontes de dados foram conferidas em 09/12/2026:

- **UNIPLU-BR** (Lemos, F. C. et al., 2026; DOI 10.5281/zenodo.18883358; CC BY 4.0). Unifica redes da ANA e do SGB-CPRM. O dataset entrega os valores originais das agências, sem controle de qualidade. O período total vai de 1855 a 2025, e cada rede tem o seu. As fontes trazem duas contagens de estações (21.277 e 21.395), e nenhuma delas é publicada aqui.
- **pyuniplu 0.1.0** (PyPI, MIT). Baixa os dados sob demanda, por estado e ano, sem chave.
- **Atlantic Cloud** (AIR Centre). A camada de controle de qualidade está confirmada no código aberto, mas os termos de uso, as quotas e a permissão de republicação só aparecem depois do login. Por isso, fica fora deste ciclo.

## Decisão

1. **Fonte:** UNIPLU-BR via pyuniplu, só o recorte do RJ, ano a ano, de 1991 até o fim da série. O dataset nacional não é baixado.
2. **Arquitetura:** o mesmo padrão dos módulos ENSO e Agro.
   - Núcleo puro (`scripts/rainfall/rain_core.py`, só biblioteca padrão), coleta (`fetch_rain.py`), gate independente (`validate_rain.py`) e testes offline.
   - Workflow `rainfall.yml`. O único job com escrita é `commit_snapshot`, que nunca roda em PR e não instala pacotes.
   - JSON estático em `public/data/rainfall-rj.json`, lido por `RainfallSection`.
   - Sem banco, sem armazenamento de objetos, sem chave e sem serviço permanente. Custo esperado: US$ 0, porque o repositório é público.
3. **Resolução:** só entram estações com resolução **declarada** de 1440 min (`time_step`), via `rain_core.classify_resolution`. Não há inferência a partir das datas.
   - Estações sub-diárias ficam fora e são contadas em `scope.subDailyExcluded`.
   - Estações com `time_step` ausente, vazio ou não numérico, ou sem metadados, ficam fora e são contadas em `scope.unknownResolutionExcluded`.
   - O gate exige que diárias, sub-diárias e desconhecidas somem o total avaliado. Correção CL01 P1 da revisão do PR #82.
4. **Total mensal (WMO-No. 1203, seção 4.4.1(c)):** o total só é calculado com todos os dias do mês observados. O ODIN não estima dias faltantes. Leituras acumuladas só seriam aceitas se o dataset as marcasse, e o esquema documentado não traz essa marcação.
5. **Normal climatológica (WMO-No. 1203, seção 4.4.2):** média de 1991–2020, com pelo menos 80% dos anos válidos (24 de 30). A norma recomenda não aplicar critério de anos consecutivos faltantes para parâmetros que não são extremos, e este ADR segue essa recomendação. O JSON registra `yearsValid` para cada mês.
6. **Elegibilidade:** a estação só entra com normal válida nos 12 meses.
7. **Anomalia:** `anom = p − normal`, que pode ser negativa. `anomPct = 100 × anom / normal`, ou `null` quando a normal é zero. NaN e Infinity são proibidos, e a serialização falha se aparecerem.
8. **Integridade antes da completude:** antes de contar os dias, o núcleo trata os casos abaixo e registra as contagens no JSON, em `integrity`.
   - datas inválidas (incluindo 29/02 fora de ano bissexto);
   - duplicidade idêntica, que é descartada;
   - conflito na mesma data, que torna o dia inválido;
   - sentinelas e nulos, que viram ausência e nunca zero;
   - negativos, que viram ausência;
   - valores acima do limite físico diário.
8b. **Rastreabilidade de duplicidades e conflitos (CL01 P2):**
   - O relatório técnico (`rainfall-report/run-report.json`, artefato do workflow) registra as contagens de integridade por estação (`integrityByStation`) e a concentração nas 10 estações mais afetadas (`integrityHotspots`, com `topShare`). O log da execução também traz a concentração.
   - Na primeira execução real (PR #82), havia 119.410 duplicidades idênticas e 3.103 dias em conflito. A causa fica para investigação posterior.
9. **Limites físicos por resolução:** 1825 mm para 24 h (Foc-Foc, La Réunion, 1966) e 9300 mm para 1 mês (Cherrapunji, 1861), ambos recordes mundiais documentados pela WMO, com as fontes no JSON. Um recorde diário nunca valida total mensal. Esses tetos só descartam valores fisicamente impossíveis e não substituem controle de qualidade.
10. **Território:** a análise é estação por estação. Não há média estadual nem interpolação, e a interface mostra quantas estações passaram nos critérios ("N de M").
11. **Interface:**
    - mostra os últimos 24 meses-calendário consecutivos; mês inválido entra como `null` e interrompe a linha;
    - textos em PT/EN, na identidade visual atual;
    - aviso fixo: "série histórica, sem controle de qualidade na origem, não é monitoramento em tempo real nem alerta".
12. **Bootstrap:** sem `rainfall-rj.json` válido, a seção não renderiza, e `scripts/test-rainfall-ui.mjs` cobre esse caso. Depois do merge, o workflow é disparado uma vez (`workflow_dispatch`) para gravar o primeiro snapshot.
13. **Procedência (`dataAudit.ts`):** o registro `dataAudit.ts` cobre valores curados escritos no código, e os snapshots gerados por workflow (ENSO, Agro, AIFS) não são registrados nele. Por consistência, esta série também fica fora. A procedência fica no próprio JSON (DOI, licença, versão da biblioteca, método, contagens de integridade e limites com fonte), neste ADR e no README. A derivação é "derivado": agregação mensal, normal e anomalia calculadas pela Hubstry. Isso não certifica a qualidade meteorológica, porque o dataset de origem não tem controle de qualidade.

## Alternativas consideradas

- **Atlantic Cloud como fonte principal:** traz controle de qualidade, mas os termos de uso e de republicação não são públicos. Fica adiada até a conta ser criada e os termos lidos.
- **Parquet e DuckDB com armazenamento de objetos:** é infraestrutura antes de produto. O JSON agregado é pequeno e não pede dependência nova no navegador.
- **Média estadual ou mapa interpolado:** extrapola poucas estações para o território. Foi rejeitado (CL-R04).
- **Regra "3/5" de dias faltantes:** vale para médias, não para totais de precipitação. Foi rejeitada.
- **Critério de 3 anos consecutivos faltantes** (Guia de Práticas Climatológicas, 2011): a WMO-No. 1203 recomenda não aplicá-lo a parâmetros que não são extremos. Foi rejeitado.

## Consequências

- Positivas:
  - a série tem regra reproduzível, rastreável e testada;
  - o custo é zero e não há infraestrutura nova;
  - o padrão é o mesmo dos módulos existentes.
- Negativas:
  - a regra de completude é rígida, e o RJ pode ter poucas estações elegíveis;
  - qualquer afrouxamento exige novo ADR;
  - o dataset não tem controle de qualidade, e os tetos físicos não o substituem.
- Neutras:
  - o esquema real do pyuniplu foi conhecido na primeira execução do workflow no PR;
  - as dependências transitivas ficam registradas no artefato `pip-freeze.txt` e devem ser fixadas em PR próprio.

## Dívida técnica registrada

A revisão do PR #82 (CodeScene) apontou complexidade ciclomática 37 em `fetch_rain.main()` e 27 em `rain_core._validate_station()`. As duas rotinas foram divididas em funções menores, sem mudar a metodologia:

- `Collector.add_year`, `register_metas`, `classify_codes`, `clean_all`, `build` e `write_report`;
- `_validate_normals`, `_validate_lengths` e `_validate_month`.

O adaptador ao retorno do pyuniplu (`frames_from`, `split_frames`) mantém alternativas defensivas de nomes de coluna. Se uma nova medição do CodeScene ainda apontar complexidade acima do limite do repositório, o ajuste fica para PR próprio.

## Fora deste ciclo

Atlantic Cloud, AgroAPI (Embrapa), fontes operacionais (como o CEMADEN), outros estados e a atualização do PandaBondTracker, que segue fluxo próprio.

---

## Política de edição de ADRs

- ADR aceito **nunca é editado substancialmente**;
- correções factuais pequenas são permitidas e devem ser registradas
  (nota de rodapé com data);
- mudança de decisão gera **novo ADR**; o anterior recebe status
  `substituído por ADR-NNNN` — nunca é apagado.
