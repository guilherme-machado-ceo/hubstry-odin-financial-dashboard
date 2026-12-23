# ODIN-INFRA-01: banco, contêineres e Kubernetes

Dá ao ODIN um banco PostgreSQL com o histórico das coletas e um registro de cada execução. Os coletores e validadores de `scripts/` rodam sem alteração. **A produção não muda:** os workflows atuais continuam gravando os JSON no Git, e o painel continua lendo esses arquivos.

## O que há aqui

| Pasta | Conteúdo |
| --- | --- |
| `sql/` | Esquema do banco |
| `odin_infra/` | Extração, histórico do Git, execução dos coletores e conferência |
| `docker/` | Quatro imagens: três de coleta e uma de carga do histórico |
| `k8s/base` | Banco, seis coletores agendados, carga e backup |
| `k8s/kind`, `gke`, `eks` | Variações para teste, Google Cloud e AWS |
| `testes/` | Testes de código e prova no Kubernetes temporário |

## Regras dos dados

- **Arquivo original:** cada versão é guardada byte a byte, com SHA-256 conferido pelo próprio banco e o commit de origem.
- **Natureza declarada:** todo valor é `observacao`, `derivado`, `estimativa` ou `previsao`. O banco recusa qualquer outra.
- **Fallback não entra:** as constantes fixas do painel, como as de `src/lib/loadClimate.ts`, ficam fora do catálogo. O índice de risco climático do AIFS também não é carregado, por ser heurístico.
- **Ausência não vira zero.**
- **Revisões são preservadas:** a visão `observacao_vigente` mostra o valor da coleta mais recente.
- **Sem duplicar:** repetir a carga ou a coleta não cria linhas repetidas, inclusive com gravações simultâneas.
- **Retrato comparável:** perda de pod e backup são conferidos por SHA-256 de todas as colunas de todas as tabelas e da estrutura do banco.

## Situação de cada execução

| Situação | Significado | Saída |
| --- | --- | --- |
| `sucesso` | Ao menos um dado mudou e nada falhou | 0 |
| `inalterado` | A fonte respondeu, mas o dado é o mesmo | 0 |
| `falha_parcial` | Parte das fontes falhou | 2 |
| `falha` | Nada foi aproveitado | 1 |

A tabela `execucao_item` diz qual fonte falhou e se foi indisponibilidade, reprovação na validação ou outro erro. Hoje, `fetch-data.mjs` termina com sucesso mesmo quando uma fonte falha.

## Achados no histórico real (23/12/2026)

- **Duas coletas falharam em 21/12:** o IBGE recusou o acesso do agro (HTTP 403), e a validação bloqueou mercados abertos por falta de séries. As duas coletas foram refeitas em 23/12, com sucesso.
- **Lacuna:** cripto, stablecoins, RWA (ativos reais tokenizados) e CO₂ têm uma versão de 19/07 e só voltam em 30/09.
- **Atraso do agendador:** em dezembro, metade das coletas diárias começou mais de 10 horas depois do horário configurado no GitHub.
- **Notícias:** numa das provas, o Google News recusou duas das quatro buscas (HTTP 429, excesso de pedidos). O registro marcou `falha_parcial`; no workflow atual, o mesmo caso termina como sucesso.
- **CO₂:** as 86 versões têm só 2 conteúdos diferentes. O carimbo muda todo dia, o dado não.
- **Filtro de carbono tokenizado:** a busca por "moss" traz AtmosSoft (jogos) e Moss Genomics, que não são créditos de carbono. Registrado na issue #94.
- **Gatilhos do GitHub Pages:** o painel não lê `enso-oisst.json`, então a falta desse gatilho não afeta a página. A chuva é trimestral e entra na publicação seguinte, disparada pela coleta diária. Nenhuma mudança foi feita.

## Limites

- Não há Google Cloud nem AWS neste PR. As variações `gke` e `eks` foram aceitas pela API do Kubernetes de teste, mas não implantadas.
- O backup fica num segundo volume do mesmo cluster. Nas nuvens, falta copiá-lo para fora.
- O banco tem uma única instância: se o pod cai, há interrupção até ele voltar.
- Os coletores alimentam só este banco de teste. Trocar a fonte do painel é decisão de outra etapa.

## Rodar

```bash
python -m unittest discover -s infra/odin/testes      # os testes de banco exigem DATABASE_URL
PYTHONPATH=infra/odin python -m odin_infra.historico exportar infra/odin/.historico
```

A prova completa roda no workflow `odin-infra.yml`, em pull request ou por disparo manual.
