# Contrato da API

Tudo fica em `http://localhost:8010/api`. O frontend é servido em `http://localhost:8010/`.
Erros vêm como `{"detail": "mensagem"}`. Em erro de validação (422), `detail` é uma lista.

## Situações de um pedido

| `status` | Significado | Final? |
|---|---|---|
| `em_espera` | Na lista de espera, sem ingresso | Não |
| `reservado` | Tem ingresso separado, pagamento em andamento | Não |
| `confirmado` | Pago | Sim |
| `recusado` | Pagamento negado, ingresso devolvido | Sim |
| `expirado` | O prazo da reserva acabou, ingresso devolvido | Sim |
| `desistiu` | Saiu da lista de espera | Sim |

`em_espera` vira `reservado` sozinho quando um ingresso volta. O pagamento é simulado e automático:
não há dados de cartão em nenhum momento.

## Objetos

```ts
type Evento = {
  id: number; nome: string; capacidade: number; disponiveis: number; em_espera: number
  seated: boolean // numbered seats, or general admission
}

type Pedido = {
  pedido_id: number
  evento_id: number
  status: 'em_espera' | 'reservado' | 'confirmado' | 'recusado' | 'expirado' | 'desistiu'
  expira_em: string | null // ISO 8601; null enquanto está em espera
  seat: number | null      // from 1, closest to the stage; null in general admission or on the waitlist
  posicao: number | null   // 1 = próximo da fila; null fora da espera
}

type Resumo = {
  evento_id: number; nome: string; capacidade: number; disponiveis: number
  reservados: number; confirmados: number; recusados: number; expirados: number
  em_espera: number; desistencias: number
  seated: boolean; seats_paid: number[]; seats_held: number[] // both empty in general admission
  ultimos: { pedido_id: number; status: Pedido['status'] }[] // 10 mais recentes, sem nomes
}
```

## Rotas

| Rota | Resposta |
|---|---|
| `GET /eventos?limite=20` | 200 `Evento[]`, do mais novo para o mais antigo |
| `GET /eventos/{id}` | 200 `Evento`; 404 |
| `POST /eventos` `{nome, capacidade, seated?}` | 201 `Evento`. With `seated: true`, at most 600 tickets |
| `POST /eventos/{id}/compras` `{comprador, seat?}` | 201 `Pedido` novo; 200 repetição, mesmo `Pedido`; 409 esgotado; 409 with `"code": "seat_taken"` if someone else has the seat; 422 without a seat in a seated event, or with one in general admission; 503 muita procura |
| `POST /eventos/{id}/espera` `{comprador}` | 201 `Pedido` em espera; 200 repetição; 409 ainda há ingressos, é só comprar; 503 muita procura |
| `GET /pedidos/{id}` | 200 `Pedido`; 404 |
| `POST /pedidos/{id}/desistir` | 200 `Pedido` com `desistiu`; 409 não está mais em espera; 404 pedido inexistente ou chave errada |
| `GET /eventos/{id}/auditoria` | 200, conferência de estoque, pedidos e cobranças |

Every route may answer 429 when one address asks for too much. Wait and repeat with the same key.
Load tests should use port 8011, which has no limit.

### `Idempotency-Key`

Cabeçalho obrigatório em `compras`, `espera` e `desistir`: um código aleatório (UUID) por tentativa.

- Se a rede falhar, repita **com a mesma chave**: o mesmo pedido volta, sem comprar de novo.
- Para uma nova compra, gere uma chave nova.
- Em `desistir`, envie a chave usada para criar o pedido. Ela prova que o pedido é seu.
- Usar uma chave com outro comprador ou evento retorna 422. The same goes for another seat: choosing again is a new attempt.

## Ao vivo (SSE)

Use `EventSource`. O estado atual chega ao conectar e depois a cada mudança, no máximo uma vez por
segundo. Ao reconectar, o estado completo é enviado de novo.

| Rota | Evento | Dados |
|---|---|---|
| `GET /eventos/{id}/ao-vivo` | `resumo` | `Resumo` |
| `GET /pedidos/{id}/ao-vivo` | `pedido` | `Pedido` |

O servidor não fecha a conexão. Quem consome deve fechá-la quando o pedido chega a uma situação final.
