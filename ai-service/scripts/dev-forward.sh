#!/usr/bin/env bash
# Yerel geliştirme için port-forward'lari acar; kopanlari 1 sn sonra yeniden kurar.
# Durdurmak icin Ctrl+C.
NS=quantumshop

forward() {
  while true; do
    kubectl port-forward "$@" -n "$NS" >/dev/null 2>&1
    sleep 1
  done
}

trap 'kill $(jobs -p) 2>/dev/null' EXIT
forward svc/product-service 8081:8081 &
forward svc/basket-cache 6379:6379 &
forward svc/ai-db 5433:5432 &
forward svc/ai-service 8100:8000 &
echo "8081 product-service | 6379 redis | 5433 ai-db | 8100 ai-service (cluster)"
wait
