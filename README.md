# Tickets Manager

Sistema de venda de ingressos feito para o pior momento possível: **milhares de pessoas tentando comprar os mesmos ingressos ao mesmo tempo**.

O desafio é vender exatamente a quantidade disponível, sem vender a mais, cobrar duas vezes ou perder pedidos, mesmo quando partes do sistema caem no meio da venda.

![Painel ao vivo durante um teste de carga](docs/imagens/painel.png)

*Live panel during a load test: 2,000 simultaneous people, 1,500 tickets. Each dot is worth 3 tickets: green is paid, yellow is being paid.*

## Destaques

- **Nenhum ingresso vendido a mais.** Com 5.000 compradores simultâneos para 500 ingressos, a primeira versão vendeu 5.000. A atual nunca passa de 500.
- **From 352 to 3,190 tickets sold per second**, on the same computer and with no errors, by writing purchases in groups. The 95th percentile fell from 12.85 to 1.13 s. [How it was measured](#removing-the-database-bottleneck).
- **Clique duplo não compra duas vezes.** Cada tentativa tem uma chave única, e repetir devolve o mesmo pedido.
- **Aguenta quedas.** Em 5 testes com 5.000 pessoas, uma das APIs foi morta no meio da venda, cortando mais de mil compras. O Nginx refez todas em outra cópia, e ninguém recebeu erro. Com o RabbitMQ parado, as vendas continuaram.
- **Lista de espera.** Se um pagamento é recusado, o ingresso vai direto para o próximo da fila.
- **Tudo ao vivo.** Estoque, posição na fila e situação do pedido mudam na tela sem recarregar.

## Telas

| Eventos | Compra |
|---|---|
| ![Lista de eventos](docs/imagens/eventos.png) | ![Compra de ingresso](docs/imagens/compra.png) |

**Lista de espera**

![Posição na lista de espera](docs/imagens/espera.png)

**No celular, em tema escuro**

![Telas no celular](docs/imagens/celular.png)

Each event gets its own poster, drawn from its name: colors and drawing are always the same for the same name, and no image needs to be uploaded.

## Tecnologias

| Parte | Tecnologia | Para quê |
|---|---|---|
| API | Python 3.13, FastAPI, SQLAlchemy (async) | Reservas, lista de espera e atualizações ao vivo (SSE) |
| Banco | PostgreSQL 17, Alembic | Estoque e pedidos; é quem garante a venda correta |
| Fila | RabbitMQ 4 | Pagamentos em segundo plano, com novas tentativas |
| Entrada | Nginx | Distribui entre 4 cópias da API e entrega o site |
| Site | React 19, TypeScript, Vite | Telas de compra e painel ao vivo |
| Metrics | Prometheus, Grafana | Shows where the system struggles during a sale |
| Testes | pytest, Vitest, k6 | Regras, telas e carga |
| Ambiente | Docker Compose | Sobe tudo com um comando |

O pagamento é **simulado**: demora um pouco, recusa 10% e falha temporariamente em 10% das vezes. Nenhum dado de cartão é pedido.

## Como rodar

**Você precisa de:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) aberto. Para os testes e os eventos de exemplo, também do [uv](https://docs.astral.sh/uv/).

1. Na pasta do projeto, suba tudo. Na primeira vez, leva alguns minutos:

   ```powershell
   docker compose up -d --build --wait
   ```

2. Crie alguns eventos de exemplo:

   ```powershell
   uv run python carga/exemplos.py
   ```

3. Abra **http://localhost:8010**.

| Endereço | O que é |
|---|---|
| http://localhost:8010 | Site |
| http://localhost:8010/ao-vivo | Painel ao vivo do evento mais novo |
| http://localhost:8010/api/docs | Documentação interativa da API |
| http://localhost:15672 | Painel do RabbitMQ (usuário e senha `tickets`, só para uso local) |

Para parar, sem perder os dados:

```powershell
docker compose down
```

## Veja a disputa acontecendo

Deixe o painel ao vivo aberto e, em um terminal, solte 5.000 compradores sobre 500 ingressos:

```powershell
$env:COMPRADORES=5000; $env:INGRESSOS=500; $env:ESPERA=1; docker compose run --rm k6
```

O painel troca sozinho para o evento do teste. No fim, a linha `AUDITORIA FINAL` mostra se estoque, pedidos e cobranças fecham.

| Variável | O que muda | Padrão |
|---|---|---|
| `COMPRADORES` | Pessoas comprando ao mesmo tempo | 1000 |
| `INGRESSOS` | Ingressos do evento | 500 |
| `ESPERA` | `1`: quem fica de fora entra na lista de espera | 0 |
| `CLIQUES` | `2`: todos dão clique duplo | 1 |

Se faltar memória ou CPU, comece com 1.000 compradores.

## Metrics

![Grafana dashboard during a load test](docs/imagens/grafana.png)

Prometheus collects numbers from every process every 2 seconds, and Grafana draws them. Both are free, run locally and start only when asked:

```powershell
docker compose --profile metrics up -d --wait
```

Open **http://localhost:3000**, start a sale as shown above and watch it. The dashboard answers three questions: how the sale is going, where the bottleneck is and how payments are doing. To stop only the metrics:

```powershell
docker compose --profile metrics stop prometheus grafana
```

## Como funciona

```mermaid
flowchart LR
    P[Compradores] --> N[Nginx]
    N --> A[API<br/>4 cópias]
    A -->|reserva + pedido| B[(PostgreSQL)]
    B --> R[Rotinas]
    R -->|publica pedidos| Q[[RabbitMQ]]
    Q --> W[Worker]
    W -->|cobra| G[Pagamento<br/>simulado]
    W -->|confirma ou devolve| B
    R -->|expira reservas e estorna| B
```

1. **Reserva:** a API junta as compras que chegam ao mesmo tempo e grava estoque e pedidos em uma única transação. A pessoa sabe na hora se conseguiu.
2. **Pagamento:** as rotinas publicam o pedido no RabbitMQ, e o worker faz a cobrança. Se o pagamento falhar, ele tenta de novo até 5 vezes.
3. **Resultado:** o pedido é confirmado. Se o pagamento for recusado ou o prazo de 2 minutos acabar, o ingresso vai para o primeiro da lista de espera ou volta ao estoque.

## Resultados

Compradores simultâneos disputando 500 ingressos. Tudo roda na mesma máquina, inclusive o gerador de carga (i5-12450HX, 16 GB de RAM, Docker Desktop no Windows).

| Versão | Compradores | Vendidos a mais | p95 |
|---|---|---|---|
| Ingênua: lê, calcula e grava | 5.000 | **4.500** | 25,05 s |
| UPDATE atômico | 5.000 | 0 | 8,90 s |
| Com chave por tentativa | 5.000 | 0 | 13,53 s |
| 4 APIs com Nginx, compra em um comando | 5.000 | 0 | 7,18 s |
| Com lista de espera (atual), sem ninguém entrar nela | 5.000 | 0 | 4,55 e 5,04 s |

O p95 é o tempo em que 95% das requisições foram respondidas. Ele varia bastante entre rodadas e com o que mais estiver aberto no computador. Os métodos e as medições completas estão em [cenarios.md](docs/cenarios.md).

### Removing the database bottleneck

With thousands of tickets on sale, every purchase waited for its turn to update the same row. Three solutions were built and compared: 5,000 people, 5,000 tickets, 4 API copies, 5 alternating rounds each, payments paused. Medians:

| Version | Tickets sold per second | p95 | Errors |
|---|---|---|---|
| One purchase at a time (before) | 352 | 12.85 s | 0 |
| Stock split into 16 shards | 430 | 10.54 s | 0 |
| **Purchases written in groups (current)** | **3,190** | **1.13 s** | 0 |
| Groups, with Redis in front | 2,200 | 1.65 s | 0 |

Splitting the stock removed the lock but exposed the next limit: one disk confirmation per purchase. Groups solve both. Redis added a step without removing any work. To repeat, in Git Bash:

```bash
bash carga/benchmark.sh 5 atomico sharded batched redis   # about 12 minutes
```

## Testes

Regras do backend, com os serviços rodando (usam um banco separado; rode uma execução por vez):

```powershell
uv run pytest
```

The tests of the Redis version are skipped if it is off. To include them, first run `docker compose --profile redis up -d redis`.

Site:

```powershell
npm --prefix frontend ci
npm --prefix frontend test
```

Cenários de falha, no Git Bash. Derrubam e religam partes do sistema durante a venda:

```bash
bash carga/cenarios.sh             # todos
bash carga/cenarios.sh api-morta   # só um
```

No GitHub, cada mudança passa por estilo, testes, uma venda simulada com o sistema inteiro e buscas por falhas de segurança (`.github/workflows`). Antes de enviar, confira o estilo:

```powershell
uv run ruff check .
uv run ruff format .
```

Security, with everything running. It attacks the local copy as a visitor would:

```powershell
uv run python carga/security.py
```

## Desenvolver só o site

Um servidor simulado permite mexer nas telas sem Docker:

```powershell
npm --prefix frontend ci
npm --prefix frontend run demo
```

## Estrutura

```
app/          API, worker e rotinas
  compras.py    regra de compra e as versões comparadas
  batching.py   purchases written in groups (the default)
  stock.py      free tickets, and the stock split into shards
  gate.py       Redis in front of the database (optional)
  espera.py     lista de espera
  pagamentos.py confirmação, recusa, expiração e estorno
  ao_vivo.py    atualizações das telas
  metrics.py    numbers collected by Prometheus
carga/        testes de carga, cenários de falha e eventos de exemplo
docs/         contrato da API, decisões, problemas e cenários
frontend/     site em React
  look.ts       colors and drawing of each poster
  Hall.tsx      the audience of the live panel
migracoes/    mudanças no banco
monitoring/   Prometheus settings and the Grafana dashboard
nginx/        entrada e distribuição entre as APIs
tests/        testes do backend
```

## Documentação

- [Contrato da API](docs/api.md)
- [Cenários testados](docs/cenarios.md): o que foi simulado e o resultado
- [Problemas encontrados](docs/problemas.md): o que deu errado, por quê e como foi resolvido
- [Decisões](docs/decisoes.md): o que foi escolhido e o que se perde

## Próximos passos

- HTTPS, and passwords other than the example ones, before putting it on the internet
- Login e pagamento de verdade: hoje qualquer pessoa pode criar eventos, e o comprador é só um nome
