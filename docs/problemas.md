# Registro de problemas

Tudo que deu errado no projeto: o que aconteceu, por que aconteceu, como foi resolvido e por que
essa solução foi escolhida. O mais recente fica no fim.

| # | Problema | Situação |
|---|---|---|
| 1 | [`python` não funcionava no terminal](#1-python-não-funcionava-no-terminal) | Contornado |
| 2 | [Porta 5432 já ocupada](#2-porta-5432-já-ocupada) | Resolvido |
| 3 | [Venda de ingressos a mais](#3-venda-de-ingressos-a-mais) | Resolvido |
| 4 | [Teste de concorrência que não testava nada](#4-teste-de-concorrência-que-não-testava-nada) | Resolvido |
| 5 | [Versão otimista recusava compras com ingresso sobrando](#5-versão-otimista-recusava-compras-com-ingresso-sobrando) | Descartada |
| 6 | [UPDATE atômico mais lento que a trava](#6-update-atômico-mais-lento-que-a-trava) | Resolvido |
| 7 | [Latência alta com 5.000 compradores](#7-latência-alta-com-5000-compradores) | Reduzido |
| 8 | [Clique duplo comprava dois ingressos](#8-clique-duplo-comprava-dois-ingressos) | Resolvido |
| 9 | [Evitar a compra repetida deixou a API mais lenta](#9-evitar-a-compra-repetida-deixou-a-api-mais-lenta) | Reduzido |
| 10 | [Ingressos sobrando depois de dizer "esgotado"](#10-ingressos-sobrando-depois-de-dizer-esgotado) | Resolvido |
| 11 | [Nginx recusava compradores com a API lenta](#11-nginx-recusava-compradores-com-a-api-lenta) | Resolvido |
| 12 | [Checagem do RabbitMQ consumia a CPU](#12-checagem-do-rabbitmq-consumia-a-cpu) | Resolvido |
| 13 | [Comando do site falhava com ENOENT](#13-comando-do-site-falhava-com-enoent) | Resolvido |
| 14 | [Chave apagada voltava a valer no navegador](#14-chave-apagada-voltava-a-valer-no-navegador) | Resolvido |
| 15 | [Contagem regressiva dependia do relógio da pessoa](#15-contagem-regressiva-dependia-do-relógio-da-pessoa) | Resolvido |
| 16 | [Metade das pessoas recebia erro ao entrar na fila](#16-metade-das-pessoas-recebia-erro-ao-entrar-na-fila) | Resolvido |
| 17 | [Teste da fila passava mesmo sem a trava](#17-teste-da-fila-passava-mesmo-sem-a-trava) | Resolvido |
| 18 | [Teste de expiração falhou uma vez](#18-teste-de-expiração-falhou-uma-vez) | Contornado |
| 19 | [Painel ao vivo congelava no pico](#19-painel-ao-vivo-congelava-no-pico) | Resolvido |
| 20 | [Painel mostrava números que não batiam](#20-painel-mostrava-números-que-não-batiam) | Resolvido |
| 21 | [Às vezes, centenas de erros quando uma API caía](#21-às-vezes-centenas-de-erros-quando-uma-api-caía) | Resolvido |
| 22 | [Errors in the first load test with metrics](#22-errors-in-the-first-load-test-with-metrics) | Not reproduced |
| 23 | [Two purchases blocked each other forever](#23-two-purchases-blocked-each-other-forever) | Solved |
| 24 | [Removing the lock barely made it faster](#24-removing-the-lock-barely-made-it-faster) | Solved |
| 25 | [A retry could hear "sold out" with a ticket in hand](#25-a-retry-could-hear-sold-out-with-a-ticket-in-hand) | Solved |
| 26 | [A benchmark round sold nothing](#26-a-benchmark-round-sold-nothing) | Solved |
| 27 | [A failure test passed without a failure](#27-a-failure-test-passed-without-a-failure) | Solved |
| 28 | [One script could buy every ticket](#28-one-script-could-buy-every-ticket) | Reduced |
| 29 | [An invalid character caused an error 500](#29-an-invalid-character-caused-an-error-500) | Solved |
| 30 | [The API redirected to any address](#30-the-api-redirected-to-any-address) | Solved |
| 31 | [The browser received no protection rules](#31-the-browser-received-no-protection-rules) | Solved |

---

## 1. `python` não funcionava no terminal

- **O que deu errado:** `python --version` pedia para instalar o Python pela Microsoft Store.
- **Por quê:** o Windows tem um atalho chamado `python` que aponta para a loja. O Python 3.14 estava instalado, mas fora desse caminho.
- **Solução:** usar o `uv`, que encontra o Python e cria o ambiente do projeto (`uv run ...`).
- **Por que essa solução:** não exige mudar nada no Windows, e o `uv.lock` ainda fixa as versões das dependências.

## 2. Porta 5432 já ocupada

- **O que deu errado:** a porta padrão do Postgres já estava em uso na máquina.
- **Por quê:** havia outro serviço escutando nela, provavelmente outro Postgres.
- **Solução:** publicar o Postgres do projeto na porta 5433.
- **Por que essa solução:** os dois convivem, sem precisar desligar nada de outro projeto.

## 3. Venda de ingressos a mais

- **O que deu errado:** com 500 ingressos e 5.000 compradores simultâneos, 5.000 compras foram confirmadas. Nenhuma requisição retornou erro.
- **Por quê:** condição de corrida (*lost update*). O código lia o estoque, calculava o novo valor no Python e gravava. Duas compras liam 500 e ambas gravavam 499.
- **Solução:** `UPDATE eventos SET disponiveis = disponiveis - 1 WHERE id = ? AND disponiveis > 0`. O banco verifica e subtrai em um só comando, e o pedido é gravado na mesma transação.
- **Por que essa solução:** foram medidas três alternativas corretas.

| Estratégia | p95, 5.000 pessoas / 500 ingressos | p95, 1.000 / 1.000 | Recusas indevidas (1.000 / 1.000) |
|---|---|---|---|
| **UPDATE atômico** (escolhido) | **8,90 s** (8,08 a 10,92) | **4,87 e 4,98 s** | 0 |
| Trava (`SELECT FOR UPDATE`) | 10,68 s (9,47 a 11,04) | 5,50 e 6,08 s | 0 |
| Versão (otimista) | 31,72 s (27,98 a 32,42) | 25,55 e 29,61 s | 352 de 1.000 |

Na primeira coluna, mediana de 3 rodadas (mínimo a máximo); na segunda, 2 rodadas. A vantagem do
atômico sobre a trava é **pequena** e as faixas se sobrepõem. Quem conseguiu comprar às vezes esperou
menos com a trava. O desempate foi o desenho: o atômico segura a linha por menos tempo, e quem
encontra tudo esgotado não espera trava nenhuma. Se a regra de compra ficar complexa demais para um
`UPDATE`, a trava é a alternativa.

## 4. Teste de concorrência que não testava nada

- **O que deu errado:** o teste automatizado mostrou que até a versão ingênua vendia certo, embora a carga já tivesse provado o contrário. O teste também levava 23 s.
- **Por quê:** no Windows, `localhost` tentava IPv6 primeiro e cada conexão levava 2 s, porque a porta só existe em IPv4. As primeiras conexões compravam tudo enquanto as outras abriam, e não havia disputa.
- **Solução:** usar `127.0.0.1` (0,016 s por conexão) e abrir todas as conexões antes da largada. O teste passou a detectar o erro em 5 de 5 execuções, em cerca de 6 s.
- **Por que essa solução:** ataca a causa. Colocar um `sleep` na compra também forçaria o erro, mas mudaria o código testado. O mesmo atraso reapareceu depois no script de eventos de exemplo, que caiu de mais de 2 minutos para 3 s com a mesma correção. O teste da versão ingênua foi mantido porque prova que os outros conseguem detectar o problema.

## 5. Versão otimista recusava compras com ingresso sobrando

- **O que deu errado:** com 1.000 ingressos para 1.000 pessoas, só 648 compraram. As outras 352 receberam erro 503 com ingresso disponível.
- **Por quê:** a cada venda, a versão muda e quase todos que leram antes precisam recomeçar. Foram cerca de 11.800 tentativas desfeitas para 648 vendas, e 352 pessoas passaram do limite de 20 tentativas.
- **Solução:** não usar essa estratégia aqui. O código continua no projeto apenas para comparação.
- **Por que essa solução:** aumentar o limite reduziria as recusas, mas aumentaria a espera, que já era a pior. A versão otimista serve quando conflitos são raros, como na edição de um cadastro.

## 6. UPDATE atômico mais lento que a trava

- **O que deu errado:** na primeira medição, o atômico perdeu da trava nas três rodadas (p95 mediano de 12,95 s contra 10,04 s).
- **Por quê:** ao encontrar tudo esgotado, ele fazia duas consultas: o `UPDATE` que não alterava nada e outra para saber se o evento existia. Isso valia para 4.500 das 5.000 pessoas.
- **Solução:** ler o estoque antes e responder "esgotado" com uma única consulta. O p95 mediano caiu para 8,90 s.
- **Por que essa solução:** é segura porque a leitura só serve de atalho. Mesmo desatualizada, quem decide a venda é o `UPDATE`.

## 7. Latência alta com 5.000 compradores

- **O que deu errado:** o p95 era de cerca de 9 s e chegou perto de 14 s depois da chave de idempotência e do pagamento.
- **Primeira hipótese, incompleta:** a API usava 97% de um núcleo e o banco estava folgado, então bastaria ter mais cópias da API. Com o Nginx e 1, 2, 4 e 6 cópias, o p95 mediano ficou em 12,83, 13,11, 14,47 e 12,68 s: nenhum ganho claro.
- **Por quê:** havia um segundo gargalo. Todos disputam a mesma linha do evento, e ela ficava travada durante três idas e vindas entre a API e o banco (UPDATE, INSERT, COMMIT). Com 4 cópias, até 84 conexões esperavam por essa linha. Os problemas 11 e 12 também distorciam as medições.
- **Solução:** corrigir os problemas 11 e 12 e baixar o estoque e gravar o pedido em **um único comando**. O p95 mediano passou a 14,46 s com 1 cópia, 8,60 s com 2 e 7,18 s com 4.
- **Por que essa solução:** a trava passa a durar só a execução do comando, sem depender da velocidade da API, e a garantia continua no banco. Parte do ganho veio dos problemas 11 e 12: só com eles, 4 cópias já davam 8,66 e 9,52 s.
- **O que sobrou:** 7 s ainda é muito para quem espera. Falta medir o que limita agora. Nesta máquina, o banco, o RabbitMQ e o gerador de carga disputam os mesmos núcleos.
- **Lição:** CPU alta em um componente não prova que ele é o único gargalo. Só medir depois da mudança mostrou isso.

## 8. Clique duplo comprava dois ingressos

- **O que deu errado:** 200 pessoas com clique duplo levaram 400 ingressos. A auditoria dizia "consistente", porque o estoque batia com os pedidos.
- **Por quê:** a API não tinha como saber se a segunda requisição era uma repetição ou uma nova compra. O mesmo aconteceria se a internet caísse e a tela tentasse de novo.
- **Solução:** a tela envia um código único por tentativa no cabeçalho `Idempotency-Key`, e o banco só aceita um pedido por código (`UNIQUE`). Repetir devolve o pedido original com status 200, mesmo depois de esgotar. A mesma chave com outro comprador ou evento é recusada (422). No mesmo teste, as 200 pessoas passaram a levar 200 ingressos.
- **Por que essa solução:** "uma compra por pessoa" impediria comprar um segundo ingresso de propósito. A garantia fica no banco porque só verificar no código teria a mesma condição de corrida do problema 3: dois cliques simultâneos não encontrariam a chave e ambos comprariam.
- **Limite conhecido:** respostas de "esgotado" não ficam guardadas. Se um ingresso voltar ao estoque, repetir a mesma chave pode comprar.

## 9. Evitar a compra repetida deixou a API mais lenta

- **O que deu errado:** depois do problema 8, o p95 mediano com 5.000 compradores foi de 8,90 s para 16,82 s.
- **Por quê:** antes de responder "esgotado", a API precisa saber se aquela pessoa já comprou. A primeira versão desfazia a transação e abria outra só para isso, em 4.500 das 5.000 requisições.
- **Solução:** buscar o estoque e a chave em uma única consulta. O p95 mediano caiu para 13,53 s (3 rodadas, de 10,57 a 13,74 s).
- **Por que essa solução:** reduz o trabalho sem abrir mão da garantia. A consulta única também evita ler o estoque em um instante e a chave em outro.
- **O que sobrou:** ainda está acima dos 8,90 s. Não foi medido quanto é custo da nova consulta e quanto é variação entre rodadas. Como o limite é a CPU da API (problema 7), qualquer trabalho a mais por requisição aparece na latência.

## 10. Ingressos sobrando depois de dizer "esgotado"

- **O que deu errado:** em um teste com 1.000 pessoas e 500 ingressos, 500 pessoas ouviram "esgotado", mas 46 ingressos terminaram sem dono.
- **Por quê:** os 500 foram reservados, e 46 pagamentos foram recusados depois. Os ingressos voltaram ao estoque quando ninguém mais estava tentando comprar. O estoque está correto; o que falta é avisar quem ficou de fora.
- **Solução:** lista de espera. Quem ouve "esgotado" pode entrar na fila, e o ingresso devolvido vai direto para o primeiro, sem passar pelo estoque. Com 5.000 pessoas e 51 recusas, os 500 ingressos foram vendidos.
- **Por que essa solução:** só avisar melhor ainda deixaria ingressos sobrando. A pessoa escolhe entrar, para ninguém ser cobrado sem ter pedido.

## 11. Nginx recusava compradores com a API lenta

- **O que deu errado:** com 1 cópia da API, de 1.678 a 2.212 das 5.000 pessoas receberam erro. Com 2, até 1.602.
- **Por quê:** o Nginx desistia de conectar após 2 s, o que é comum no pico. Depois da falha, considerava a cópia fora do ar. Com todas marcadas assim, recusava qualquer pessoa na hora ("no live upstreams").
- **Solução:** esperar até 15 s pela conexão e não marcar cópias como fora do ar por lentidão (`max_fails=0`). As cópias que caem de verdade somem do DNS do Docker, consultado a cada segundo. Os erros foram a zero.
- **Por que essa solução:** numa venda disputada, esperar é melhor do que receber erro. Em troca, o Nginx não protege mais uma cópia que esteja lenta por defeito.
- **Depois:** a espera caiu para 5 s por causa do [problema 21](#21-às-vezes-centenas-de-erros-quando-uma-api-caía).

## 12. Checagem do RabbitMQ consumia a CPU

- **O que deu errado:** o RabbitMQ chegava a usar de 2 a 3 núcleos em picos, mesmo com pouca mensagem, e isso atrapalhava as medições.
- **Por quê:** a checagem de saúde rodava a cada 5 s, e cada uma abre uma máquina virtual Erlang inteira. Essa é a explicação mais provável: os picos também apareciam com o sistema parado.
- **Solução:** checar a cada 3 s só na inicialização e depois a cada 60 s.
- **Por que essa solução:** mantém a checagem oficial sem pesar durante a venda. Em troca, uma queda leva mais tempo para aparecer no painel do Docker, o que não afeta as vendas.

## 13. Comando do site falhava com ENOENT

- **O que deu errado:** `npm run dev` dizia que não encontrava o `package.json`.
- **Por quê:** a instrução não informava a pasta. O terminal abre na raiz do projeto, e o `package.json` do site fica em `frontend/`.
- **Solução:** `npm --prefix frontend run demo`, que funciona a partir da raiz e sobe o site e o servidor simulado juntos.
- **Por que essa solução:** um comando em vez de dois terminais, sem depender da pasta atual.

## 14. Chave apagada voltava a valer no navegador

- **O que deu errado:** um teste mostrou o botão de desistir em um pedido cuja chave já tinha sido apagada.
- **Por quê:** as chaves eram guardadas no `sessionStorage` e sempre copiadas na memória, e a cópia continuava lá.
- **Solução:** usar a memória só quando o navegador bloqueia o armazenamento.
- **Por que essa solução:** mantém a proteção para quem bloqueia o armazenamento, sem duas fontes da verdade para os demais.

## 15. Contagem regressiva dependia do relógio da pessoa

- **O que estava errado:** com o relógio do computador adiantado, a reserva pareceria vencida antes da hora. Foi percebido ao escrever a tela, antes de acontecer.
- **Por quê:** a API informa o horário em que a reserva expira, mas não que horas são no servidor.
- **Solução:** calcular a diferença pelo cabeçalho `Date`, que já vem em toda resposta.
- **Por que essa solução:** não exige mudar a API. A precisão de 1 s basta para uma contagem.

## 16. Metade das pessoas recebia erro ao entrar na fila

- **O que deu errado:** com 5.000 pessoas, 2.567 receberam erro e o p95 passou de 46 s. O estoque continuou correto.
- **Por quê:** cerca de 4.500 pessoas entram na fila logo que esgota. Cada entrada fazia 3 consultas e pegava uma conexão do banco **duas vezes**, voltando ao fim da fila de conexões na segunda. O banco ficava parado enquanto as requisições esperavam mais de 30 s e falhavam com erro 500.
- **Solução:** entrar na fila e calcular a posição em um único comando. Se ainda assim faltar conexão, a resposta é 503, "muita procura", que o site repete com a mesma chave. Os erros foram a zero em 3 rodadas.
- **Por que essa solução:** aumentar o número de conexões só mudaria a espera de lugar. Reduzir o trabalho por pessoa ataca a causa.

## 17. Teste da fila passava mesmo sem a trava

- **O que deu errado:** ao remover de propósito a trava que protege a fila, o teste continuou passando.
- **Por quê:** ele disparava tudo ao mesmo tempo e contava com a sorte para acertar um intervalo de milissegundos.
- **Solução:** segurar a devolução de um ingresso pela metade e, nesse instante, entrar na fila ou desistir. Sem a trava, o teste falha; com ela, passa.
- **Por que essa solução:** é repetível. Remover a proteção e ver o teste falhar é a forma de saber que ele serve para algo.

## 18. Teste de expiração falhou uma vez

- **O que deu errado:** um teste esperava "expirado" e encontrou "confirmado".
- **Primeira hipótese, errada:** reservas antigas acumuladas no banco de testes. Havia só 7.
- **Por quê:** havia duas execuções dos testes ao mesmo tempo no mesmo banco. É a explicação mais provável, mas a falha não foi reproduzida. O estado encontrado era válido: pago, com ingresso e estoque certo.
- **Solução:** rodar uma execução por vez, e limpar o banco de testes no início. O cenário foi repetido 640 vezes, metade com outras expirações em paralelo, e todas terminaram corretas.
- **Por que essa solução:** as repetições indicam que o sistema está certo, então a mudança ficou nos testes.

## 19. Painel ao vivo congelava no pico

- **O que deu errado:** durante a venda, os números do painel ficavam parados por até 4 s. Aberto no meio da venda, ele só aparecia depois de esgotar.
- **Por quê:** o painel usava as mesmas conexões do banco que os compradores e esperava atrás de milhares deles.
- **Solução:** quatro conexões por API só para mostrar eventos: a lista e as telas ao vivo. A primeira versão cobria só as telas ao vivo e não bastou, porque a consulta que descobre o evento mais novo ainda esperava.
- **Por que essa solução:** custa pouco, porque cada API faz uma consulta por segundo para todas as telas abertas nela, e não uma por tela.

## 20. Painel mostrava números que não batiam

- **O que deu errado:** um teste recebeu "2 disponíveis" junto com um pedido já reservado. O teste falhava às vezes: 3 falhas em 50 repetições.
- **Por quê:** o painel lia o estoque em uma consulta e os últimos pedidos em outra. Uma compra entre as duas aparecia só na segunda. O erro era apenas na tela e sumia em 1 s; o estoque estava certo.
- **Solução:** ler tudo em um único comando, que enxerga o banco em um só instante. Depois disso, 60 repetições seguidas passaram.
- **Por que essa solução:** ajustar o teste para tolerar a diferença esconderia um defeito real. Uma transação com isolamento maior também resolveria, mas com mais idas ao banco.

## 21. Às vezes, centenas de erros quando uma API caía

- **O que deu errado:** ao derrubar uma API no meio da venda, algumas rodadas tiveram 24, 725 e 829 erros; outras, nenhum. O estoque fechou em todas.
- **Primeira hipótese, errada:** a atualização do Nginx de 1.29 para 1.31, feita pouco antes. Alternando as duas versões, o erro apareceu em ambas.
- **Por quê:** quem tentava conectar na cópia que sumiu esperava 15 s. Nesse tempo, o Nginx percebia a queda e atualizava a lista de cópias. Quem tinha começado com a lista antiga não conseguia mais escolher outra e recebia "no live upstreams", com três cópias funcionando.
- **Solução:** nesses casos, o pedido recomeça do zero, já com a lista nova (`@de_novo` no `nginx.conf`), e a espera pela conexão caiu para 5 s. Em 5 quedas reais e 2 simuladas, nenhum erro. Em uma das quedas reais, 626 pedidos passaram por esse caminho.
- **Por que essa solução:** o recomeço só vale para rotas com chave por tentativa, então ninguém compra duas vezes. Só reduzir a espera diminuiria a chance do erro, sem eliminá-la.
- **Lição:** duas rodadas sem erro não provavam que o defeito não existia. O cenário `api-sumida` provoca a situação sempre, sem depender da sorte: antes da correção, 197 erros em 1.000 pessoas.

## 22. Errors in the first load test with metrics

- **What went wrong:** with 5,000 people and 2,000 tickets, 1,181 people got an error. Stock stayed correct.
- **What the dashboard showed:** all 20 database connections in use, over 4,000 people waiting and API CPU *falling*. The API was idle, waiting for the database, and requests failed after 30 s without a connection.
- **First suspect, not confirmed:** the metrics themselves. They cost about 10 microseconds per request, and 13 later runs, with and without them, had no errors.
- **Most likely cause:** the computer. It had about 1 GB of free memory, Grafana was starting for the first time and a browser was taking screenshots.
- **Solution:** none in the code. Grafana and Prometheus start only on request, so they take no memory when not in use.
- **What it taught:** when 2,000 tickets are on sale, the limit is the database: every purchase updates the same row, one at a time. More API copies would not help there.

## 23. Two purchases blocked each other forever

- **What went wrong:** the first version with the stock split into shards failed the test that sells exactly the stock. Postgres reported a deadlock.
- **Why:** when every shard was busy, a purchase waited for one. If it ran out meanwhile, the purchase kept holding it and went on to wait for another. Two purchases doing this in opposite orders waited for each other.
- **Solution:** choose one shard first, without locking, and lock only that one. If it ran out, start over holding nothing. 40 contests in a row passed.
- **Why this solution:** nobody waits while holding something, so a deadlock is impossible. Always locking in the same order would also work, but everyone would line up at the first shard.

## 24. Removing the lock barely made it faster

- **What went wrong:** with the stock split into 16 shards, waiting for locks fell from about 90% of the database waits to almost none, but sales only rose from 352 to 430 tickets per second.
- **Why:** the lock was hiding the next limit. Each purchase was still its own transaction, and each transaction waits for the disk to confirm it (`WALWrite` and `WalSync` in the measurements). Using 4, 16 or 64 shards made no difference beyond noise.
- **Solution:** write the purchases that arrive together in a single transaction (`app/batching.py`). Sales rose to 3,190 per second, and the p95 fell from 12.85 to 1.13 s.
- **Why this solution:** one group pays for one lock and one disk confirmation, no matter how many purchases it has. Turning off the disk confirmation would also be fast, but a power cut could lose tickets already sold.
- **What it taught:** measure again after each fix. The first diagnosis was right and still was not enough.

## 25. A retry could hear "sold out" with a ticket in hand

- **What went wrong:** found while reviewing the version with Redis, before it ran. Someone who bought while Redis was still loading the stock was not remembered there. If their answer got lost and they retried after the event sold out, they would hear "sold out".
- **Why:** Redis answered "sold out" on its own, based on an incomplete list of purchases.
- **Solution:** whoever goes ahead during loading is recorded in Redis before the purchase. A test reproduces the situation.
- **What is left:** the same can happen if one API copy loses Redis while the others keep it. This is one of the reasons why Redis is not the default.

## 26. A benchmark round sold nothing

- **What went wrong:** the first round of a comparison showed zero sales and exactly 15 s of response time.
- **Why:** the script had just replaced the API copies, and Nginx still sent requests to the addresses of the old ones.
- **Solution:** the script waits for 10 good answers in a row before each round, and reports a round without sales as failed instead of as a result.
- **Why this solution:** a fixed pause would be shorter or longer than needed depending on the computer.

## 27. A failure test passed without a failure

- **What went wrong:** the scenario that kills an API copy during the sale had no errors, but the copy died after the sale was over.
- **Why:** the copy was killed at a fixed moment, 3 s into the sale. Sales became 9 times faster and now last about a second.
- **Solution:** kill the copy as soon as the first order is saved, and print how many attempts had to be retried. Zero means the scenario tested nothing.
- **What it taught:** after a big speed gain, check whether the tests still reach what they are meant to test.

## 28. One script could buy every ticket

- **What went wrong:** in the security test, a single script bought 200 of 200 tickets, created 100 events and kept 300 live screens open.
- **Why:** nothing limited how much one visitor could ask for.
- **Solution:** Nginx limits each address to 10 purchases per second, 10 new events per minute and 100 live screens. Above that, the answer is 429, and the site asks the person to wait and retries with the same key.
- **Why this solution:** it stops the request before it costs anything to the API. Load tests use port 8011, which has no limit and is reachable only from this computer.
- **What is left:** whoever has many addresses, or patience, still gets through. A real limit of tickets per person needs login.

## 29. An invalid character caused an error 500

- **What went wrong:** a buyer named with a null character, or a capacity of `1e400`, was answered with "Internal Server Error".
- **Why:** Postgres does not store some characters that JSON accepts. For the number, the API refused it but failed while writing the refusal, which repeated the infinite value.
- **Solution:** the API checks names before the database, and its refusals no longer repeat what was sent. Names made only of spaces are refused too.
- **Why this solution:** a 500 hides real failures among invalid requests, and makes the site offer a retry that would never work.

## 30. The API redirected to any address

- **What went wrong:** `/api/eventos/`, with a slash at the end, redirected to the host named in the request, such as `http://evil.test/eventos`.
- **Why:** the framework fixes the slash with a redirect, and builds the address from a header that the visitor controls.
- **Solution:** that automatic redirect is off, and the address answers 404.
- **Why this solution:** nothing on the site uses the slash at the end. The redirect was also wrong, because it lost the `/api`.

## 31. The browser received no protection rules

- **What went wrong:** another page could show the site inside a frame to trick someone into clicking, and an injected script would have no second barrier.
- **Why:** Nginx sent none of the security headers.
- **Solution:** the headers forbid frames and only allow scripts, styles and fonts from the site itself. The Nginx version is hidden, and the API no longer runs as root in its container.
- **Why this solution:** no injection was found, since React writes names as plain text. This limits the damage if one ever appears.
