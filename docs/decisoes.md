# Decisões

| Decisão | Escolha | Motivo | O que se perde |
|---|---|---|---|
| Linguagem | Python + FastAPI | Código fácil de ler | Menos requisições por processo |
| Estoque | Contador no evento | Simples e deixa a disputa visível | Sem lugar marcado; todos disputam uma linha |
| Acesso ao banco | SQLAlchemy async + Alembic | Comum com FastAPI; permite SQL direto | Uma camada a mais |
| Teste de carga | k6 com painel web | Menos CPU para gerar a carga | Script em JavaScript |
| Mensageria | RabbitMQ (etapa 3) | Absorve o pico de pedidos | Mais uma peça para operar |
| Correção da concorrência | UPDATE atômico, após medir três opções | Correto e o mais rápido, por pouco | Difícil de usar se a regra de compra ficar complexa |
| Registro de problemas | `docs/problemas.md` | Guarda erro, causa, solução e motivo | Precisa ser atualizado a cada problema |
| Compra repetida | Chave por tentativa (`Idempotency-Key`) | Padrão em pagamentos; permite comprar de novo de propósito | Quem usa a API precisa gerar e reenviar o código; consulta mais pesada |
| Momento da reserva | Na API, na hora | A pessoa sabe imediatamente se conseguiu | A API continua acessando o banco no pico |
| Envio ao RabbitMQ | Outbox: o pedido é gravado e publicado depois pelas rotinas | A venda funciona com a fila fora do ar e nenhum pedido se perde | A mesma mensagem pode ser enviada duas vezes; o worker ignora repetidas |
| Expiração da reserva | Consulta periódica no banco | Funciona mesmo sem o RabbitMQ; o banco é a única fonte da verdade | Até cerca de 1 s de atraso |
| Novas tentativas | Fila de espera de 2 s, até 5 vezes, depois fila de mortas | Dá tempo de o provedor voltar sem travar a fila | A fila de mortas precisa ser acompanhada por alguém |
| Estorno | Rotina que procura cobranças aprovadas de pedidos expirados | Corrige qualquer caminho que leve a esse estado | Com um provedor real, seria preciso consultar o extrato dele |
| Várias instâncias | Containers atrás do Nginx, 4 cópias | Cresce para várias máquinas; uma cópia pode cair sem erro | Mais uma peça para configurar |
| Repetir compra em outra cópia | Nginx repete o POST, só na rota de compra | A chave de idempotência torna a repetição segura | Depende de a chave continuar obrigatória |
| Compra em um comando | Estoque e pedido no mesmo comando SQL | A linha disputada fica travada por menos tempo | SQL mais difícil de ler |
| Migrações | Um container que roda uma vez antes das APIs | As cópias não disputam a migração | Mais um passo na inicialização |
| Registro de cenários | `docs/cenarios.md` e `carga/cenarios.sh` | Qualquer pessoa pode repetir e conferir | Precisa ser atualizado quando o comportamento muda |
| Ingressos devolvidos | Lista de espera, em que a pessoa escolhe entrar | Nenhum ingresso sobra se há interessados; ninguém é cobrado sem pedir | Mais uma situação para o pedido e mais regras |
| Como guardar a espera | O próprio pedido, com a situação `em_espera` | Aproveita chave, pagamento e expiração que já existiam | Pedido passa a existir sem ingresso |
| Quem recebe o ingresso | O primeiro da fila, na mesma transação da devolução | Quem chega agora não passa na frente | Entrar na fila e devolver ingresso esperam um pelo outro |
| Site | React + TypeScript | Muito pedido em vagas e bom para telas ao vivo | Node e uma etapa de build |
| Atualização ao vivo | SSE, com uma consulta por segundo por API | Mais simples que WebSocket; reconecta sozinho | Uma conexão aberta por tela |
| Prova de dono do pedido | A chave da tentativa | Não exige login | Só dá para desistir na aba em que o pedido foi feito |
| Compra sem resposta | O site insiste nela antes de oferecer a espera | A compra pode ter funcionado, e a pessoa acabaria com dois ingressos | Um clique a mais para quem realmente ficou de fora |
| Proteção do repositório | A mesma do analyst-b3: `main` só por pull request com os testes passando, CodeQL, auditoria e Dependabot | Código quebrado não chega à `main`, e ninguém apaga o histórico | Toda mudança espera alguns minutos de testes |
| Metrics | Prometheus and Grafana, started only on request | Free, the market standard, and shows the bottleneck while the sale happens | About 400 MB of memory while running |
| Where metrics are served | A separate port, reachable only inside Docker | Visitors of the site cannot read them | One more port per process |
| Collection interval | 2 seconds instead of the usual 15 | A sale lasts seconds; 15 would show two or three points | More data stored, so only 7 days are kept |
| Repository language | English for everything new | Same as analyst-b3, and reaches more readers | Older parts remain in Portuguese |
| Writing purchases | In groups: those that arrive while one group is being written form the next | 9 times more sales per second, measured against three alternatives | More complex code; if a group fails for lack of a database, everyone in it hears about it |
| Group timer | None: a lone buyer is served at once | No artificial delay when it is quiet | Small groups when traffic is light, which is when it does not matter |
| Stock split into shards | Built, measured and kept only for comparison | 22% faster, against 806% with groups | A table and a strategy that production does not use |
| Redis in front of the database | Built, measured and off by default | No gain in either case measured: groups already answer "sold out" cheaply | Would be worth revisiting with many more API copies |
| Who confirms a sale | Always Postgres, after saving to disk | A crash never loses a ticket someone was told they had | Confirming from memory would be faster |
| Look of the site | A wall of posters: a neutral page, and each event brings its own colors | Different from the usual template, and the event is what stands out | Strong colors leave little room for other highlights |
| Event images | Drawn by the code from the name | No uploads, no copyright issues, and every new event looks finished | Two events with the same name look the same |
| Live panel | An audience that fills up from the stage | Shows the sale at a glance; the exact numbers are below it | Above 600 tickets, each dot is worth more than one |
| Fonts | Anybody and Instrument Sans, free and served by the site itself | No request to third parties, which protects visitors | About 115 KB on the first visit |
| My tickets | Only the orders made in that tab | There is no login yet | Closing the tab loses the list, not the tickets |
| Limit per visitor | By address, in Nginx: 10 purchases per second | Stops scripts before they reach the API | People sharing an address share the limit; tickets per person still needs login |
| Load tests | A port without limits, reachable only from this computer | The tests simulate thousands of people from a single address | One more port, which must never be exposed |
| Order page | Anyone with the number can see it | It shows no name or payment, and there is no login yet | Sequential numbers reveal how many orders exist |
| Language of the site | English, including page addresses and API messages | The project is meant to be read by anyone | The API field names and routes stay in Portuguese, since changing them would break the contract |
| Seats | Each event is either seated or general admission | Theaters and open shows work differently, and general admission keeps its speed | Two ways of buying to maintain |
| When a seat is taken | On purchase; clicking only selects | Nobody can block seats without buying, and there is no deadline to manage | Someone may lose the seat while typing their name, and is told right away |
| No seat sold twice | The event row is locked while seats are given, and a unique index covers mistakes | Purchases already lock that row, so it costs one query per group | The rule lives in two places |
| Returned seat | Goes to the first on the waitlist, closest to the stage first | Keeps the rule that nobody waits while there is a free ticket | People on the waitlist do not choose |
| Seats on the map | At most 600 per event; rows and numbers come from the layout | One dot per seat still fits a phone, by scrolling | Changing the layout would rename seats already sold; arenas would need sections |
| Event categories | Talks, sports, music and online; the category decides the place, its sections and the drawing | The map is always faithful to what is on sale | Every stadium is the same; a real one would need its own plan |
| Older events | Stay without a category, and so do load tests that do not ask for one | Nothing already sold changes, and new measurements can be compared with old ones | Two kinds of events to maintain |
| Stock of a section | Its own row, with its own lock and waitlist | People in different sections never wait for each other's lock | 24 sections make many small groups, which cost more than a few large ones |
| Choosing in a stadium | Section first, then seat | Works on a phone and with thousands of seats | One more click |
| Concert | Only the boxes have numbered seats; the floors are cheaper and without seats | It is how concerts work | None |
| Price | Per section, derived from the cheapest one, in dollars | Whoever creates the event types a single number | The proportions between sections are fixed |
| Online events | No limit, no waitlist | A broadcast does not run out of places | Nothing to compete for, so they do not show what the project is about |
| Seats on the live screen | Only those of the open section are sent, together with the summary | A whole stadium every second would be too much, and the browser allows few connections | Looking at another section takes about a moment to load |
