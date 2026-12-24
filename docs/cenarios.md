# Cenários testados

O que foi simulado, o que deveria acontecer e o que aconteceu.

**Ambiente:** tudo na mesma máquina (i5-12450HX, 16 GB de RAM, Docker Desktop no Windows): gerador
de carga, Nginx, 4 cópias da API, Postgres, RabbitMQ, 1 worker e as rotinas. Os números mudam de uma
rodada para outra, porque o pagamento simulado recusa 10% e falha em 10% das vezes, por sorteio.

**Para repetir**, no Git Bash:

```bash
bash carga/cenarios.sh              # todos, em cerca de 7 minutos
bash carga/cenarios.sh api-morta    # só um
```

O script para e derruba serviços do projeto durante os testes e religa tudo no fim.

## O que é conferido em todos

| Conferência | Deve ser |
|---|---|
| Reservados + confirmados + disponíveis = capacidade | Sempre verdadeiro |
| Vendidos a mais | 0 |
| Pessoas cobradas sem ingresso | 0 no fim |
| Ingressos confirmados sem cobrança | 0 |
| Reservas pendentes | 0 no fim |
| Alguém na lista de espera com ingresso livre | Nunca |

Durante a venda, pode aparecer por instantes uma pessoa cobrada sem ingresso: é o intervalo entre a
cobrança e a confirmação do pedido. **Todos os cenários da seção seguinte passaram em todas as conferências.**

## Results with purchases in groups (current code)

Run on 2026-12-23, one round per scenario and three of `api-morta`. Every check above passed in all of them, with no errors.
"Before" is the p95 of the previous version, in the next section.

| Scenario | People | Tickets | Reserved | Confirmed | Declined | Expired | Left over | p95 | Before |
|---|---|---|---|---|---|---|---|---|---|
| `normal` | 5,000 | 500 | 504 | 453 | 51 | 0 | 47 | 0.61 s | 5.62 s |
| `lista-espera` | 5,000 | 500 | 548 | **500** | 48 | 0 | **0** | 6.88 s | 12.73 s |
| `muitas-recusas` | 1,000 | 200 | 404 | **200** | 204 | 0 | **0** | 0.83 s | 2.58 s |
| `sobra-ingresso` | 300 | 1,000 | 300 | 268 | 32 | 0 | 732 | 0.12 s | 0.67 s |
| `clique-duplo` | 2,500 (2 clicks) | 500 | 509 | 465 | 44 | 0 | 35 | 1.30 s | 7.13 s |
| `api-morta` | 5,000 | 500 | 506 to 528 | 450 to 482 | 41 to 56 | 0 | 18 to 50 | 1.48 to 5.12 s | 13.58 s |
| `api-sumida` | 1,000 | 500 | 527 | 470 | 57 | 0 | 30 | 5.07 s | 5.18 s |
| `fila-parada` | 1,000 | 500 | 500 | 451 | 49 | 0 | 49 | 0.30 s | 1.39 s |
| `worker-morto` | 1,000 | 500 | 500 | 455 | 45 | 0 | 45 | 0.20 s | 1.66 s |
| `sem-worker` | 200 | 100 | 100 | 0 | 0 | 100 | 100 | 0.12 s | 0.77 s |
| `pagamento-fora` | 50 | 100 | 50 | 0 | 0 | 50 | 100 | 0.10 s | 0.31 s |

- **Joining the waitlist is now the slowest path.** It still writes one person at a time.
- **About 5 s in `api-morta` and `api-sumida`** is the time Nginx waits before giving up on a copy that vanished.
- **`api-morta` had to change.** The sale now ends before the fixed moment in which the copy was killed, so the first run
  passed without testing anything. The copy now dies as soon as the first order is saved. In the three rounds,
  1,151 to 2,308 failed attempts were retried in another copy.

## Removing the database bottleneck

`bash carga/benchmark.sh ROUNDS strategy...` alternates the versions, with payments paused. No errors in any round.
"Per second" goes from the first order saved to the last.

5,000 people, 5,000 tickets, 5 rounds each. Median, with the range in parentheses:

| Version | Tickets per second | p95 | Main waits in the database |
|---|---|---|---|
| `atomico`: one at a time | 352 (347 to 360) | 12.85 s (12.39 to 13.16) | Locks, about 90% |
| `sharded`: 16 shards | 430 (400 to 445) | 10.54 s (10.01 to 10.77) | Disk confirmation |
| **`batched`: in groups (default)** | **3,190** (2,743 to 3,557) | **1.13 s** (0.87 to 1.28) | Few samples: too short |
| `redis`: groups, with Redis in front | 2,200 (1,762 to 2,244) | 1.65 s (1.50 to 2.12) | Few samples: too short |

5,000 people, 500 tickets, 3 rounds each: p95 of 4.49 s with `atomico`, 1.21 s with `batched` and 1.29 s with `redis`.

Number of shards, 3 rounds each: 4 gave 400 to 474 per second, 16 gave 320 to 461, and 64 gave 367 to 449. The ranges overlap.

**Limit not found.** With 10,000 people, the load generator alone used up the memory of the computer, and the test was
stopped. Going further needs a second machine to generate the load.

## Resumo da versão anterior (compras gravadas uma a uma)

Execução de 23/12/2026, uma rodada por cenário. `api-morta` (5 rodadas) e `api-sumida` (2) foram refeitos depois da correção do
[problema 21](problemas.md#21-às-vezes-centenas-de-erros-quando-uma-api-caía); a tabela mostra a primeira de cada.

| Cenário | Pessoas | Ingressos | Reservas | Confirmados | Recusados | Expirados | Sobraram | Erros | p95 |
|---|---|---|---|---|---|---|---|---|---|
| [`normal`](#normal) | 5.000 | 500 | 526 | 480 | 46 | 0 | 20 | 0 | 5,62 s |
| [`lista-espera`](#lista-espera) | 5.000 | 500 | 551 | **500** | 51 | 0 | **0** | 0 | 12,73 s |
| [`muitas-recusas`](#muitas-recusas) | 1.000 | 200 | 392 | **200** | 192 | 0 | **0** | 0 | 2,58 s |
| [`sobra-ingresso`](#sobra-ingresso) | 300 | 1.000 | 300 | 273 | 27 | 0 | 727 | 0 | 0,67 s |
| [`clique-duplo`](#clique-duplo) | 2.500 (2 cliques) | 500 | 528 | 489 | 39 | 0 | 11 | 0 | 7,13 s |
| [`api-morta`](#api-morta) | 5.000 | 500 | 547 | 496 | 51 | 0 | 4 | 0 | 13,58 s |
| [`api-sumida`](#api-sumida) | 1.000 | 500 | 520 | 474 | 46 | 0 | 26 | 0 | 5,18 s |
| [`fila-parada`](#fila-parada) | 1.000 | 500 | 500 | 452 | 48 | 0 | 48 | 0 | 1,39 s |
| [`worker-morto`](#worker-morto) | 1.000 | 500 | 508 | 443 | 65 | 0 | 57 | 0 | 1,66 s |
| [`sem-worker`](#sem-worker) | 200 | 100 | 100 | 0 | 0 | 100 | 100 | 0 | 0,77 s |
| [`pagamento-fora`](#pagamento-fora) | 50 | 100 | 50 | 0 | 0 | 50 | 100 | 0 | 0,31 s |

As reservas podem passar do número de ingressos porque os recusados voltam ao estoque e são vendidos
de novo. "Sobraram" conta os que voltaram quando ninguém mais tentava comprar.
Isso só acontece nos cenários em que ninguém entra na lista de espera.

## Casos de compra

### normal

- **Situação:** 5.000 pessoas tentam comprar 500 ingressos no mesmo instante.
- **Esperado:** nunca haver mais de 500 ingressos ocupados, e os demais receberem "esgotado".
- **Resultado:** 526 reservas, 46 pagamentos recusados e 480 confirmados. As outras 4.474 pessoas receberam "esgotado", e 20 ingressos sobraram.

### lista-espera

- **Situação:** igual ao `normal`, mas todos que ouvem "esgotado" entram na lista de espera no mesmo instante. É o pior caso: na vida real, as pessoas levam alguns segundos para clicar.
- **Esperado:** todos os ingressos vendidos, apesar das recusas.
- **Resultado:** os 500 foram vendidos. Dos 51 ingressos recusados, os que voltaram depois de a fila se formar foram para quem esperava. O p95 é maior que no `normal` porque quase todos fazem dois pedidos: a compra e a entrada na fila. O tempo varia bastante: em rodadas anteriores, com o computador mais ocupado, ficou entre 14 e 19 s.

### muitas-recusas

- **Situação:** metade dos pagamentos é negada, para a fila andar muito.
- **Esperado:** cada ingresso devolvido passar para o próximo até alguém conseguir pagar.
- **Resultado:** 192 pagamentos negados e, ainda assim, os 200 ingressos vendidos. Sobraram 607 pessoas na fila.

### sobra-ingresso

- **Situação:** há mais ingressos do que interessados.
- **Esperado:** todos conseguirem reservar.
- **Resultado:** 300 de 300 reservaram, e ninguém recebeu "esgotado" por engano.

### clique-duplo

- **Situação:** cada pessoa envia a mesma compra duas vezes ao mesmo tempo, com a mesma chave.
- **Esperado:** no máximo um ingresso por pessoa.
- **Resultado:** 528 reservas e 514 repetições que receberam o pedido já existente. As 14 restantes são reservas de pessoas que ouviram "esgotado" em um clique e conseguiram no outro, quando um ingresso voltou ao estoque.

## Falhas provocadas

### api-morta

- **Situação:** uma das 4 cópias da API é morta à força no meio da venda.
- **Esperado:** ninguém perceber.
- **Resultado:** nenhum erro em 5 rodadas de 5.000 pessoas, com p95 de 8,19 a 13,58 s. Cada queda cortou de 1.122 a 2.249 tentativas, segundo o log do Nginx, que refez todas em outra cópia. Até 19 compras por rodada já tinham sido gravadas quando a cópia caiu: a outra devolveu as mesmas compras em vez de vender outros ingressos.

### api-sumida

- **Situação:** uma cópia não responde às conexões e some da rede no meio da venda.
- **Esperado:** quem estava esperando por ela ser atendido por outra.
- **Resultado:** cerca de 200 pessoas esperaram 5 s e foram atendidas, sem erros, em 2 rodadas.

### fila-parada

- **Situação:** o RabbitMQ está fora do ar durante toda a venda.
- **Esperado:** as reservas continuarem e os pagamentos esperarem.
- **Resultado:** 500 reservas aceitas. Com o RabbitMQ de volta, todas foram processadas em 28 s contados do fim da venda.

### worker-morto

- **Situação:** o worker é morto à força enquanto processa pagamentos e volta 5 s depois.
- **Esperado:** nenhum pedido perdido nem cobrado duas vezes.
- **Resultado:** as mensagens não confirmadas voltaram para a fila, e as 508 reservas chegaram ao fim.

### sem-worker

- **Situação:** ninguém processa pagamentos, e a reserva vale 5 s.
- **Esperado:** as reservas expirarem e os ingressos voltarem.
- **Resultado:** as 100 reservas expiraram, e os 100 ingressos ficaram disponíveis de novo.

### pagamento-fora

- **Situação:** o provedor de pagamento falha sempre, e a reserva vale 20 s.
- **Esperado:** desistir após 5 tentativas, sem prender ingressos.
- **Resultado:** os 50 pedidos foram para a fila de mortas, as reservas expiraram e os ingressos voltaram.

## Cópias da API

5.000 pessoas, 500 ingressos, 3 rodadas por linha (`bash carga/instancias.sh 3 1 2 4`):

| Cópias | p95 mediano | Mínimo a máximo |
|---|---|---|
| 1 | 14,46 s | 12,76 a 15,14 s |
| 2 | 8,60 s | 8,08 a 11,39 s |
| **4** (padrão) | **7,18 s** | 6,41 a 11,80 s |

Medido antes da lista de espera. Depois dela, duas rodadas com 4 cópias deram 5,04 e 4,55 s. A diferença inclui o quanto o computador estava ocupado em cada momento.

De 2 para 4 o ganho é menor, e as faixas se sobrepõem. A máquina também roda o banco e o gerador de carga.

## Cost of the metrics

5,000 people, 2,000 tickets, everyone joining the waitlist. No errors in any run.

| Order | Without metrics (p95) | With metrics, Prometheus and Grafana (p95) |
|---|---|---|
| Without always first, 3 runs each | 11.94, 12.76 and 17.12 s | 15.51, 17.63 and 25.00 s |
| With after without, stopped early | 17.05 s | 15.28 and 14.31 s |

The two series disagree, so the difference is within the noise of this computer. Measured in isolation, the code
adds about 10 microseconds per request.

## Cenários de etapas anteriores

Rodados em versões antigas do código, então servem de histórico.

| Versão | Cenário | Resultado |
|---|---|---|
| Ingênua | 100 pessoas, 500 ingressos | 100 vendas, mas estoque em 494 (correto: 400) |
| Ingênua | 1.000 pessoas, 500 ingressos | 1.000 vendas: **500 a mais** |
| Ingênua | 5.000 pessoas, 500 ingressos | 5.000 vendas: **4.500 a mais** |
| UPDATE atômico e trava | 5.000 pessoas, 500 ingressos | 500 vendas, nenhum erro |
| Otimista | 5.000 pessoas, 500 ingressos | 500 vendas; de 0 a 138 erros por rodada |
| Otimista | 1.000 pessoas, 1.000 ingressos | Só 645 a 648 vendas: **352 a 355 recusas com ingresso sobrando** |
| Sem chave de idempotência | 200 pessoas com clique duplo | **400 vendas** |
| Com chave de idempotência | 200 pessoas com clique duplo | 200 vendas |
| RabbitMQ, 1 API sem Nginx | 5.000 pessoas, 500 ingressos | 571 reservas, 71 recusados, 500 confirmados |

## Security

`uv run python carga/security.py` attacks the running system as a visitor would. Run on 2026-12-23, first against the
version without protections:

| Attack | Before | Now |
|---|---|---|
| One script buying 200 tickets at once | Got all 200 | Stopped by the limit |
| Creating events in bulk | 100 of 100 | At most 6 at once, then 10 per minute |
| Hundreds of live screens from one address | 300 open | 100 |
| Null character or infinite number | Error 500 | Refused |
| Redirect to another site | Possible | Refused |
| Showing the site inside another page | Possible | Refused by the browser |
| SQL injection, scripts in names, files of the server, posting from another site | Refused | Refused |
| Using or cancelling the order of someone else | Refused | Refused |

Dependencies have no known vulnerabilities (`pip-audit` and `npm audit`), and no secret was found in the Git history.
The attacks leave events named "security" behind.

## Numbered seats

2,000 people choosing random seats at the same time, in an event with 500, trying another one whenever they lost.
Run on 2026-12-24 with `SEATED=1 COMPRADORES=2000 INGRESSOS=500 docker compose run --rm k6`:

| What | Result |
|---|---|
| Seats sold twice | 0 |
| Tries lost to someone faster | 5,089 |
| p95 of each try | 0.83 s |
| Errors | 0 |
| Final audit | Consistent: 462 paid tickets, 462 different seats, 38 back on sale |

508 purchases were accepted because seats from declined payments were sold again.

## Events with sections

Everybody arrives at the same time and goes for a random section, larger ones more often. In numbered
sections, whoever loses a seat tries another one. Run on 2026-12-24 with `CATEGORY=sports COMPRADORES=2000`
and `CATEGORY=music COMPRADORES=3000`:

| What | Stadium, 2,000 people | Concert, 3,000 people |
|---|---|---|
| Oversold, in any section | 0 | 0 |
| Seats sold twice | 0 | 0 |
| Seats lost to someone faster | 880 | 431 |
| Errors | 0 | 0 |
| p95 of each try | 3.27 s | 4.10 s |
| Final audit | Consistent, 1,802 paid | Consistent, 1,955 paid |

**Known limit:** a stadium answers more slowly than a single hall (0.83 s above). With 24 sections and 4
copies of the API, purchases form many small groups instead of a few large ones. During the sale, most
of the open database connections were waiting for the API or for the turn of their section, not for the disk.

Sales without sections kept their speed: 5,000 people and 5,000 tickets, 3 alternating rounds of each version,
medians of 1,190 per second before and 1,210 after. The computer was busy with other programs, which is why both
are below the 3,190 measured earlier.

## Casos cobertos por testes automatizados

`uv run pytest` verifica situações difíceis de acertar em um teste de carga:

- Vender exatamente o estoque nas três estratégias corretas, e detectar o erro na ingênua.
- 20 cliques simultâneos com a mesma chave, inclusive no último ingresso.
- Usar a chave de outra pessoa: recusado, sem gastar ingresso.
- A mesma pessoa comprar de novo com outra chave: permitido.
- A mesma mensagem de pagamento processada 6 vezes: uma só confirmação.
- Pagamento recusado processado 5 vezes ao mesmo tempo: o ingresso volta uma única vez.
- Reserva expirada antes do pagamento: não cobra.
- Reserva expirada **durante** a cobrança: estorna.
- Worker que cai depois de cobrar: não cobra de novo.
- Ingresso devolvido: vai para o primeiro da fila, e quem chega agora não passa na frente.
- Entrar na fila no instante em que um ingresso volta: a pessoa descobre que pode comprar.
- Desistir no instante em que ganha o ingresso: não perde o ingresso.
- Desistir do pedido de outra pessoa: recusado.
- Groups of purchases: exact stock with four processes at once, one order per key, and one invalid purchase does not take down the group.
- Database down during a group: everyone in it gets the error at once.
- Seats: 80 people after the same one, 150 filling a hall of 60, returned seats inherited by the waitlist, and a repeated seat refused by the database itself.
- Sections: 500 people emptying five at once, a returned ticket going only to who waits for that section, online events without a limit, and an audit that notices one section hiding the mistake of another.
- Redis: exact stock, a returned ticket reopens the sale, and sales continue without it.

`npm --prefix frontend test` verifica as telas:

- Resposta perdida: repete com a mesma chave, mesmo se esgotar ou a página for recarregada.
- "Esgotado" leva à lista de espera, e "ainda há ingressos" leva de volta à compra.
- Choosing a section by map or by field, joining the waitlist of one section, and buying online.
- Choosing a seat by map or by fields, losing it to someone else, and keeping it when the answer is lost.
- As conexões ao vivo são fechadas ao sair da tela ou quando o pedido termina.

## O que ainda não foi testado

- Milhares de telas ao vivo abertas ao mesmo tempo. Só foram usadas algumas.
- More than 5,000 simultaneous people.
- Carga vinda de outra máquina, pela rede.
- Queda do PostgreSQL durante a venda.
