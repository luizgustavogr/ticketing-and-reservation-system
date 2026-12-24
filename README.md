![Tickets Manager: 3,190 tickets sold per second, and not one of them twice](docs/imagens/capa.png)

# Tickets Manager

[![CI](https://github.com/luizgustavogr/ticketing-and-reservation-system/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/luizgustavogr/ticketing-and-reservation-system/actions/workflows/ci.yml)
[![CodeQL](https://github.com/luizgustavogr/ticketing-and-reservation-system/actions/workflows/codeql.yml/badge.svg?branch=main)](https://github.com/luizgustavogr/ticketing-and-reservation-system/actions/workflows/codeql.yml)

**[Screens](#screens) · [How to run](#how-to-run) · [How it works](#how-it-works) · [Results](#results) · [Decisions](docs/decisoes.md)**

A ticket sales system built for the worst possible moment: **thousands of people trying to buy the same tickets at the same time**.

The challenge is to sell exactly what is available, without overselling, charging twice or losing orders, even when parts of the system go down in the middle of the sale.

| 3,190 per second | 0 oversold | 9 times faster | 1,000+ purchases saved |
|:---:|:---:|:---:|:---:|
| tickets sold, on a single laptop | with 5,000 people after 500 tickets | than writing one purchase at a time | when an API was killed in the middle of the sale |

![Live panel during a load test](docs/imagens/painel.png)

*Live panel during a load test: 2,000 simultaneous people, 1,500 tickets. Each dot is worth 3 tickets: green is paid, yellow is being paid.*

## Highlights

- **No ticket is oversold.** With 5,000 simultaneous buyers for 500 tickets, the first version sold 5,000. The current one never goes past 500.
- **From 352 to 3,190 tickets sold per second**, on the same computer and with no errors, by writing purchases in groups. The 95th percentile fell from 12.85 to 1.13 s. [How it was measured](#removing-the-database-bottleneck).
- **A double click does not buy twice.** Each attempt has a unique key, and repeating it returns the same order.
- **It survives failures.** In 5 tests with 5,000 people, one of the APIs was killed in the middle of the sale, cutting off more than a thousand purchases. Nginx repeated all of them on another copy, and nobody got an error. With RabbitMQ down, sales went on.
- **Four kinds of events, each with its own place.** A stadium around the field, a concert with floor and boxes, an auditorium, and online events without a limit. Each section has its own price, stock and waitlist.
- **Numbered seats.** People choose their seat on a live map, and the database guarantees that no seat is sold twice. With 2,000 people after 500 seats, 5,089 tries lost to someone faster and none was repeated.
- **Waitlist.** If a payment is declined, the ticket goes straight to the next person in line.
- **Everything live.** Tickets left, place in line and order status change on the screen without reloading.

## Screens

| Events | Purchase |
|---|---|
| ![List of events](docs/imagens/eventos.png) | ![Buying a ticket](docs/imagens/compra.png) |

**Choosing a place**

| Stadium | Concert |
|---|---|
| ![Stadium with its sections](docs/imagens/estadio.png) | ![Stage, floor and boxes](docs/imagens/show.png) |

**Waitlist**

![Place on the waitlist](docs/imagens/espera.png)

**On a phone, in the dark theme**

![Phone screens](docs/imagens/celular.png)

Each event gets its own poster, drawn from its name: colors and drawing are always the same for the same name, and no image needs to be uploaded.

| Category | Place | Numbered seats |
|---|---|---|
| Talks | Auditorium with 300 seats, in three groups of rows | All |
| Sports | Stadium with 3,600 seats, in 24 sections | All |
| Music | Concert for 2,168 people: two floors and three boxes | Only the boxes; the floors are cheaper |
| Online | No place and no limit | None |

People choose a section on the map, which opens its seats. Clicking a seat does not hold it: whoever buys first gets it, and the other person is told right away.

## Technologies

| Part | Technology | What for |
|---|---|---|
| API | Python 3.13, FastAPI, SQLAlchemy (async) | Reservations, waitlist and live updates (SSE) |
| Database | PostgreSQL 17, Alembic | Stock and orders; it is what guarantees a correct sale |
| Queue | RabbitMQ 4 | Payments in the background, with retries |
| Entrance | Nginx | Spreads requests over 4 copies of the API and serves the site |
| Site | React 19, TypeScript, Vite | Purchase screens and live panel |
| Metrics | Prometheus, Grafana | Shows where the system struggles during a sale |
| Tests | pytest, Vitest, k6 | Rules, screens and load |
| Environment | Docker Compose | Starts everything with one command |

Payment is **simulated**: it takes a moment, declines 10% and fails temporarily 10% of the time. No card details are ever asked for.

## How to run

**You need:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) open. For the tests and the sample events, also [uv](https://docs.astral.sh/uv/).

1. In the project folder, start everything. The first time takes a few minutes:

   ```powershell
   docker compose up -d --build --wait
   ```

2. Create some sample events:

   ```powershell
   uv run python carga/exemplos.py
   ```

3. Open **http://localhost:8010**.

| Address | What it is |
|---|---|
| http://localhost:8010 | Site |
| http://localhost:8010/live | Live panel of the newest event |
| http://localhost:8010/api/docs | Interactive API documentation |
| http://localhost:15672 | RabbitMQ panel (user and password `tickets`, for local use only) |

To stop without losing data:

```powershell
docker compose down
```

## Watch the rush happen

Keep the live panel open and, in a terminal, release 5,000 buyers on 500 tickets:

```powershell
$env:COMPRADORES=5000; $env:INGRESSOS=500; $env:ESPERA=1; docker compose run --rm k6
```

The panel switches to the test event by itself. At the end, the line `AUDITORIA FINAL` (final audit) shows whether stock, orders and charges add up.

| Variable | What it changes | Default |
|---|---|---|
| `COMPRADORES` | People buying at the same time | 1000 |
| `INGRESSOS` | Tickets of the event | 500 |
| `ESPERA` | `1`: whoever is left out joins the waitlist | 0 |
| `CLIQUES` | `2`: everybody double-clicks | 1 |
| `CATEGORY` | `talk`, `sports`, `music` or `online`: an event with sections, each person goes for a random one. Ignores `INGRESSOS` | none |
| `SEATED` | `1`: numbered seats (up to 600), each person tries random ones. Ignores `CLIQUES` and `ESPERA` | 0 |

If memory or CPU runs short, start with 1,000 buyers.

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

## How it works

```mermaid
flowchart LR
    P[Buyers] --> N[Nginx]
    N --> A[API<br/>4 copies]
    A -->|reservation + order| B[(PostgreSQL)]
    B --> R[Routines]
    R -->|publish orders| Q[[RabbitMQ]]
    Q --> W[Worker]
    W -->|charges| G[Simulated<br/>payment]
    W -->|confirms or returns| B
    R -->|expire reservations and refund| B
```

1. **Reservation:** the API gathers the purchases that arrive at the same time and writes stock and orders in a single transaction. People know right away whether they got a ticket.
2. **Payment:** the routines publish the order to RabbitMQ, and the worker makes the charge. If payment fails, it tries again up to 5 times.
3. **Result:** the order is confirmed. If payment is declined or the 2-minute deadline passes, the ticket goes to the first person on the waitlist or back on sale.

## Results

Simultaneous buyers competing for 500 tickets. Everything runs on the same machine, including the load generator (i5-12450HX, 16 GB of RAM, Docker Desktop on Windows).

| Version | Buyers | Oversold | p95 |
|---|---|---|---|
| Naive: reads, calculates and writes | 5,000 | **4,500** | 25.05 s |
| Atomic UPDATE | 5,000 | 0 | 8.90 s |
| With a key per attempt | 5,000 | 0 | 13.53 s |
| 4 APIs behind Nginx, purchase in one statement | 5,000 | 0 | 7.18 s |
| With the waitlist, nobody joining it | 5,000 | 0 | 4.55 and 5.04 s |

The p95 is the time within which 95% of the requests were answered. It varies a lot between rounds and with whatever else is open on the computer. The methods and full measurements are in [cenarios.md](docs/cenarios.md).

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

## Tests

Backend rules, with the services running (they use a separate database; run one at a time):

```powershell
uv run pytest
```

The tests of the Redis version are skipped if it is off. To include them, first run `docker compose --profile redis up -d redis`.

Site:

```powershell
npm --prefix frontend ci
npm --prefix frontend test
```

Failure scenarios, in Git Bash. They take parts of the system down and back up during the sale:

```bash
bash carga/cenarios.sh             # all
bash carga/cenarios.sh api-morta   # just one
```

On GitHub, every change goes through style, tests, a simulated sale with the whole system and searches for security flaws (`.github/workflows`). Before pushing, check the style:

```powershell
uv run ruff check .
uv run ruff format .
```

Security, with everything running. It attacks the local copy as a visitor would:

```powershell
uv run python carga/security.py
```

## Working only on the site

A simulated server lets you change the screens without Docker:

```powershell
npm --prefix frontend ci
npm --prefix frontend run demo
```

## Structure

The first files were written in Portuguese, so some names still are.

```
app/          API, worker and routines
  compras.py    purchase rule and the versions compared
  batching.py   purchases written in groups (the default)
  seats.py      numbered seats: who gets each one
  venues.py     the places: sections, sizes and prices
  stock.py      free tickets, and the stock split into shards
  gate.py       Redis in front of the database (optional)
  espera.py     waitlist
  pagamentos.py confirmation, refusal, expiration and refund
  ao_vivo.py    screen updates
  metrics.py    numbers collected by Prometheus
carga/        load tests, failure scenarios and sample events
docs/         API contract, decisions, problems and scenarios
frontend/     React site
  look.ts       colors and drawing of each poster
  Hall.tsx      the audience of the live panel
  venues.ts     where each section is drawn
  VenueMap.tsx  stadium, concert and auditorium
  SeatMap.tsx   the map where people choose their seat
migracoes/    database changes
monitoring/   Prometheus settings and the Grafana dashboard
nginx/        entrance and distribution among the APIs
tests/        backend tests
```

## Documentation

Partly in Portuguese:

- [API contract](docs/api.md)
- [Tested scenarios](docs/cenarios.md): what was simulated and the result
- [Problems found](docs/problemas.md): what went wrong, why and how it was solved
- [Decisions](docs/decisoes.md): what was chosen and what is lost

## Next steps

- HTTPS, and passwords other than the example ones, before putting it on the internet
- Real login and payment: today anyone can create events, and the buyer is just a name
