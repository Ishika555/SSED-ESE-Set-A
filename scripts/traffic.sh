#!/usr/bin/env bash
# Generates traffic against the bookstore through the Ingress.
#   ./scripts/traffic.sh normal [seconds]   healthy traffic: catalogue reads, book details, demo orders, a few 4xx
#   ./scripts/traffic.sh fault  [seconds]   same traffic plus ~30% HTTP 500s from /api/fault (alert demo)
set -u
MODE=${1:-normal}; DURATION=${2:-600}; BASE=${BASE_URL:-http://localhost:8081}
end=$((SECONDS + DURATION)); i=0
while [ $SECONDS -lt $end ]; do
  i=$((i + 1))
  curl -s -o /dev/null "$BASE/api/books"
  curl -s -o /dev/null "$BASE/api/books/$(( (i % 4) + 1 ))"
  [ $((i % 3)) -eq 0 ] && curl -s -o /dev/null -X POST -H 'Content-Type: application/json' \
      -d "{\"bookIds\":[$(( (i % 4) + 1 ))]}" "$BASE/api/orders"
  [ $((i % 10)) -eq 0 ] && curl -s -o /dev/null "$BASE/api/books/999"          # 404
  if [ "$MODE" = fault ]; then
    curl -s -o /dev/null "$BASE/api/fault?code=500"
    [ $((i % 2)) -eq 0 ] && curl -s -o /dev/null "$BASE/api/fault?code=503"
  fi
  sleep 0.5
done
