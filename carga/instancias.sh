#!/usr/bin/env bash
# Mede a venda com quantidades diferentes de cópias da API.
# Uso: bash carga/instancias.sh REPETICOES copias...
set -euo pipefail
cd "$(dirname "$0")/.."
trap 'docker compose --progress quiet up -d --wait >/dev/null 2>&1' EXIT
repeticoes=$1
shift
for ((i = 1; i <= repeticoes; i++)); do
  for copias in "$@"; do
    APIS=$copias docker compose --progress quiet up -d --wait 2>/dev/null
    sleep 2
    echo "== copias=$copias #$i"
    COMPRADORES=5000 INGRESSOS=500 docker compose --progress quiet run --rm --no-deps k6 2>&1 |
      grep -aE 'FINAL|compras_com_erro|duracao_confirmadas|http_req_duration|level=error' |
      sed -E 's/.*AUDITORIA/  AUDITORIA/; s/\\"//g; s/" source.*//; s/\.{3,}//; s/^ +/  /'
  done
done
