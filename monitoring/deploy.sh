#!/usr/bin/env bash
# Deploys Prometheus + kube-state-metrics + Grafana for the Online Bookstore.
set -euo pipefail
cd "$(dirname "$0")/.."
kubectl apply -f monitoring/00-namespace.yaml
kubectl create configmap prometheus-config -n monitoring \
  --from-file=prometheus.yml=prometheus/prometheus.yml --dry-run=client -o yaml | kubectl apply -f -
kubectl create configmap grafana-dashboards -n monitoring \
  --from-file=online-bookstore-dashboard.json=grafana/online-bookstore-dashboard.json --dry-run=client -o yaml | kubectl apply -f -
kubectl create configmap grafana-alert-rules -n monitoring \
  --from-file=bookstore-alert-rules.yaml=grafana/alert-rules.yaml --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f monitoring/01-rbac.yaml -f monitoring/02-prometheus.yaml \
  -f monitoring/03-kube-state-metrics.yaml -f monitoring/04-grafana.yaml
# Reload Prometheus config without a restart after editing prometheus.yml:
#   kubectl -n monitoring exec deploy/prometheus -- wget -qO- --post-data= http://localhost:9090/-/reload
