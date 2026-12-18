#!/usr/bin/env bash
# Exposes the bookstore app and monitoring UIs on localhost, restarting a forward if it drops.
#   App (via Ingress controller) : http://localhost:8081
#   Prometheus                   : http://localhost:9091
#   Grafana                      : http://localhost:3001   (admin / bookstore-admin)
forward() {  # namespace target local:remote
  while true; do
    kubectl port-forward -n "$1" "$2" "$3" --address 127.0.0.1 >/dev/null 2>&1
    sleep 2
  done
}
forward ingress-nginx svc/ingress-nginx-controller 8081:80 &
forward monitoring svc/prometheus 9091:9090 &
forward monitoring svc/grafana 3001:3000 &
echo "Port-forwards running (Ctrl+C to stop)"
wait
