#!/usr/bin/env bash
# Mede cada estratégia nas mesmas condições, uma de cada vez.
# Uso: bash carga/comparar.sh COMPRADORES INGRESSOS REPETICOES estrategia...
set -euo pipefail
export COMPRADORES=$1 INGRESSOS=$2
repeticoes=$3
shift 3

rollbacks() {
  docker compose exec -T postgres psql -U tickets -Atc \
    "select xact_rollback from pg_stat_database where datname='tickets'"
}

for ((i = 1; i <= repeticoes; i++)); do
  for estrategia in "$@"; do
    ESTRATEGIA=$estrategia docker compose --progress quiet up -d --wait api nginx
    antes=$(rollbacks)
    saida=$(ESTRATEGIA=$estrategia docker compose --progress quiet run --rm --no-deps k6 2>&1)
    sleep 1 # o Postgres publica as estatísticas com um pequeno atraso
    echo "== $estrategia #$i | compradores=$COMPRADORES ingressos=$INGRESSOS | rollbacks=$(($(rollbacks) - antes))"
    grep -aE 'AUDITORIA|compras_|duracao_confirmadas|http_req_duration|http_reqs|level=error' <<<"$saida" |
      sed -E 's/.*AUDITORIA/  AUDITORIA/; s/\\"/"/g; s/" source=console//; s/\.{3,}//; s/^ +/  /' | cut -c1-400
  done
done
docker compose --progress quiet up -d --wait api nginx # volta para a estratégia padrão
