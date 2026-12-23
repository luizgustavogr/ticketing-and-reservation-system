#!/usr/bin/env bash
# Measures only the purchase, with payments paused, alternating the strategies so
# that whatever else the computer is doing weighs on all of them equally.
# Usage: bash carga/benchmark.sh ROUNDS strategy...
#        BUYERS=5000 TICKETS=5000 bash carga/benchmark.sh 5 atomico sharded
set -euo pipefail
cd "$(dirname "$0")/.."
BUYERS=${BUYERS:-5000}
TICKETS=${TICKETS:-5000}
EVENT=benchmark # only events with this name are deleted

dc() { docker compose --progress quiet "$@"; }
sql() { dc exec -T postgres psql -U tickets -qAt "$@"; }
shards_of() { [[ $1 == *:* ]] && echo "${1#*:}" || echo 16; }
clean() {
  sql -c "DELETE FROM pedidos USING eventos e WHERE evento_id = e.id AND e.nome = '$EVENT'" \
    -c "DELETE FROM eventos WHERE nome = '$EVENT'"
}
# Right after the API copies are replaced, Nginx may still look for the old ones.
settle() {
  local ok=0
  while ((ok < 10)); do
    curl -fs -m 1 -o /dev/null http://127.0.0.1:8010/api/saude && ok=$((ok + 1)) || ok=0
    sleep 0.2
  done
}
trap 'clean; dc up -d --wait >/dev/null 2>&1' EXIT

rounds=$1
shift
dc stop worker rotinas 2>/dev/null
[[ " $* " == *" redis "* ]] && dc --profile redis up -d --wait redis 2>/dev/null
# "sharded:32" means the sharded strategy with 32 shards.
for ((i = 1; i <= rounds; i++)); do
  for strategy in "$@"; do
    clean
    sql -c 'VACUUM ANALYZE eventos, pedidos'
    ESTRATEGIA=${strategy%:*} STOCK_SHARDS=$(shards_of "$strategy") dc up -d --wait --no-deps api nginx 2>/dev/null
    settle
    WAIT_PAYMENTS=0 EVENTO=$EVENT COMPRADORES=$BUYERS INGRESSOS=$TICKETS \
      dc run --rm --no-deps k6 >benchmark.tmp 2>&1 &
    waits=$( # what the database is waiting for, sampled during the sale
      while kill -0 $! 2>/dev/null; do
        sql -c "SELECT coalesce(wait_event_type || ':' || wait_event, 'running') FROM pg_stat_activity
                WHERE datname = 'tickets' AND state = 'active' AND pid <> pg_backend_pid()" 2>/dev/null || true
        sleep 0.3
      done | sort | uniq -c | sort -rn | awk '{t += $1; n[NR] = $2; c[NR] = $1} END {for (k = 1; k <= 3 && k <= NR; k++) printf "%s %d%% ", n[k], 100 * c[k] / t}'
    )
    wait || true
    p95=$(grep -a 'http_req_duration\.' benchmark.tmp | grep -oE 'med=[^ ]+|p\(95\)=[^ ]+' | tr '\n' ' ')
    errors=$(grep -a compras_com_erro benchmark.tmp | grep -oE ': [0-9]+' | tr -d ': ' || true)
    # Tickets sold per second, from the first order to the last.
    rate=$(sql -c "SELECT count(*), round(count(*) / extract(epoch FROM max(p.criado_em) - min(p.criado_em)))
                   FROM pedidos p JOIN eventos e ON e.id = p.evento_id WHERE e.nome = '$EVENT'")
    [[ $rate == 0* ]] && { echo "$strategy #$i FAILED: nothing sold"; tail -5 benchmark.tmp; continue; }
    echo "$strategy #$i sold|per_second=$rate errors=${errors:-0} $p95| $waits"
  done
done
rm -f benchmark.tmp
