# ODIN-INFRA: banco, contêineres e Kubernetes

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
- **Filtro de carbono tokenizado:** a busca por "moss" traz AtmosSoft (jogos) e Moss Genomics, que não são créditos de carbono. Registrado na issue #94; a coleta passou a usar o identificador da DefiLlama.
- **Gatilhos do GitHub Pages:** o painel não lê `enso-oisst.json`, então a falta desse gatilho não afeta a página. A chuva é trimestral e entra na publicação seguinte, disparada pela coleta diária. Nenhuma mudança foi feita.

## Etapa 2: Google e AWS por sete dias

A mesma aplicação roda no GKE (Kubernetes do Google) e no EKS (Kubernetes da AWS). A produção atual continua no GitHub Actions, sem alteração.

**Para ligar**, o mesmo comando em cada Cloud Shell:

```bash
rm -rf odin && git clone -q --depth 50 https://github.com/guilherme-machado-ceo/hubstry-odin-financial-dashboard odin && bash odin/infra/odin/nuvens/preparar.sh
```

O resto é feito por `odin-nuvens.yml`, que registra tudo numa issue: implantação, relatório diário, um dia com o Google desligado, relatório final e limpeza.

| Critério | Como é conferido |
| --- | --- |
| Mesmas imagens | Construídas uma vez e copiadas para as duas nuvens; os códigos SHA-256 precisam ser iguais |
| Mesmo histórico | Cada versão do Git é comparada com o banco de cada nuvem |
| Cópia cruzada | O backup de uma nuvem é restaurado na outra e comparado tabela a tabela, nos dois sentidos |
| Seis coletores | Previstas, feitas, falhas e atraso de cada um, ao lado do GitHub |
| Continuidade | O Google fica desligado por cerca de um dia; a AWS precisa continuar coletando |

Continuidade não é alta disponibilidade: os dois bancos são independentes e não se sincronizam.

### Desligamento, em três camadas

1. **Prazo menos 12 horas:** o workflow gera o relatório final, apaga as duas nuvens e procura sobras (máquinas, discos, IPs, redes, imagens). Ele antecipa o fim se a estimativa chegar a US$ 64.
2. **Prazo:** cada nuvem se apaga sozinha, sem depender do GitHub, e repete a tentativa a cada duas horas. O comando do Google testa essa exclusão com recursos vazios antes de criar o cluster. Na AWS, só a permissão para excluir o cluster é simulada; a exclusão completa acontece pela primeira vez no fim.
3. **Alertas de gasto:** só avisam; não são limite.

Ficam sem custo relevante: os buckets das cópias (cada arquivo some em 30 dias), as contas de acesso e o agendamento. As permissões do projeto no Google expiram em 12 dias.

### Custo previsto para sete dias (preços de tabela de 23/12/2026)

| Item | Google | AWS |
| --- | ---: | ---: |
| Cluster | US$ 16,80 (em geral coberto pelo crédito mensal do GKE) | US$ 16,80 |
| Máquina | US$ 11,26 | US$ 13,98 |
| IP público e discos | US$ 1,76 | US$ 1,58 |
| **Total** | **US$ 29,82** | **US$ 32,36** |

Sem nenhum crédito, US$ 62,18, mais o tráfego. Com o crédito do GKE, cerca de US$ 45. O relatório final traz a fatura da AWS com os créditos aplicados; a do Google aparece no console de faturamento.

### Proteções

- **Coletores com permissão mínima:** leem e acrescentam dados, mas não apagam, não alteram valores e não mudam o esquema.
- **Horários afastados:** o Google coleta duas horas (nas previsões e no oceano, uma hora) antes da AWS, para reduzir recusas por excesso de pedidos (HTTP 429).
- **Acesso do GitHub sem chave guardada:** vale só para `odin-nuvens.yml` na `main`. No Google, o papel administra clusters do projeto; por isso o comando para se já houver outro cluster ali.

## Limites

- O banco tem uma única instância: se o pod cai, há interrupção até ele voltar.
- Os coletores alimentam só estes bancos de teste. Trocar a fonte do painel é decisão de outra etapa.

## Rodar

```bash
python -m unittest discover -s infra/odin/testes      # os testes de banco exigem DATABASE_URL
PYTHONPATH=infra/odin python -m odin_infra.historico exportar infra/odin/.historico
```

A prova roda em dois modos:

- **Em cada pull request** (`odin-infra.yml`): os coletores rodam sem alteração, mas recebem respostas reais gravadas, sem internet. Cada cenário (sucesso, dado igual, falha parcial, tudo fora do ar) precisa deixar no banco o estado exato previsto em `testes/kubernetes.sh`.
- **Aos sábados ou por disparo manual** (`odin-fontes-reais.yml`): a mesma prova com as fontes de verdade. Se alguma falhar, abre uma issue com a fonte responsável; quando tudo volta, fecha.

As respostas ficam em `testes/gravacao`, com endereço, data e SHA-256 no manifesto. Algumas são recortes: os registros mantidos são idênticos aos originais, e o manifesto traz a regra e o SHA-256 do original. Servem só ao teste. Para refazer: `infra/odin/testes/gravar.sh`.

**Pendente:** o serviço de satélite (modis.ornl.gov) estava fora do ar em 26/12/2026. Os cenários de sucesso do agro entram sozinhos na prova quando a gravação incluir esse serviço.
