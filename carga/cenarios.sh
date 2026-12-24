#!/usr/bin/env bash
# Repete os cenários de docs/cenarios.md.
# Uso: bash carga/cenarios.sh            (todos)
#      bash carga/cenarios.sh api-morta  (só um)
set -uo pipefail
cd "$(dirname "$0")/.."

dc() { docker compose --progress quiet "$@"; }

# As vendas abrem 3 s depois de o teste começar: as quedas abaixo contam com isso.
vender() { # compradores ingressos cliques
  COMPRADORES=$1 INGRESSOS=$2 CLIQUES=${3:-1} dc run --rm --no-deps k6 2>&1 |
    grep -aE 'AUDITORIA|compras_|entraram_|http_req_duration|level=error' |
    sed -E 's/.*AUDITORIA/  AUDITORIA/; s/\\"//g; s/" source.*//; s/\.{3,}//; s/^ +/  /'
}

matar() { # serviço: mata à força uma cópia, sem dar tempo de encerrar direito
  docker kill "$(docker compose ps -q "$1" | head -1)" >/dev/null
}

# The sale lasts about a second, so a fixed delay would strike before or after it.
first_order() { # returns as soon as someone buys
  dc exec -T postgres psql -U tickets -qc "DO \$\$
    DECLARE last int := (SELECT coalesce(max(id), 0) FROM pedidos);
    BEGIN
      WHILE NOT EXISTS (SELECT FROM pedidos WHERE id > last) LOOP PERFORM pg_sleep(0.01); END LOOP;
    END \$\$"
}

normal() { vender 5000 500; }
sobra-ingresso() { vender 300 1000; }
clique-duplo() { vender 2500 500 2; }

lista-espera() { ESPERA=1 vender 5000 500; }

muitas-recusas() { # metade dos pagamentos é negada, e a fila anda muito
  PAGAMENTO_RECUSA=0.5 dc up -d --no-deps worker
  ESPERA=1 vender 1000 200
}

fila-parada() {
  dc stop rabbitmq
  (sleep 13; dc start rabbitmq) &
  vender 1000 500
  wait
}

worker-morto() {
  (sleep 8; matar worker; sleep 5; dc up -d --no-deps worker) &
  vender 1000 500
  wait
}

api-morta() {
  local api
  api=$(docker compose ps -q api | head -1)
  (first_order; docker kill "$api" >/dev/null) &
  vender 5000 500
  wait
  # Without cut requests, the copy died too early or too late and nothing was tested.
  echo "  failed attempts, retried in another copy: $(dc logs --since 40s nginx 2>&1 |
    grep -cE 'prematurely closed|reset by peer|Connection refused|timed out')"
}

api-sumida() {
  # Uma "cópia" que nunca responde ao Nginx e some no meio da venda. Quem tentava
  # falar com ela fica esperando e precisa ser atendido por outra.
  local ip
  ip=$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' "$(docker compose ps -q nginx)")
  docker run -d --rm --name tickets-api-sumida --network tickets-manager_default --network-alias api \
    --cap-add NET_ADMIN --entrypoint sh tickets-manager-site \
    -c "ip route add blackhole $ip && sleep 120" >/dev/null
  (sleep 6; docker kill tickets-api-sumida >/dev/null) &
  vender 1000 500
  wait
}

sem-worker() {
  dc stop -t 2 worker
  RESERVA_SEGUNDOS=5 dc up -d --wait --no-deps api nginx
  vender 200 100
}

pagamento-fora() {
  PAGAMENTO_FALHA=1 dc up -d --no-deps worker
  RESERVA_SEGUNDOS=20 dc up -d --wait --no-deps api nginx
  vender 50 100
}

todos=(normal sobra-ingresso clique-duplo lista-espera muitas-recusas fila-parada worker-morto api-morta api-sumida sem-worker pagamento-fora)
trap 'dc up -d --wait >/dev/null 2>&1' EXIT # nunca deixa o ambiente alterado
for cenario in "${@:-${todos[@]}}"; do
  [[ " ${todos[*]} " == *" $cenario "* ]] || { echo "Cenários: ${todos[*]}"; exit 1; }
  dc up -d --wait || exit 1
  echo "== $cenario"
  $cenario
done
