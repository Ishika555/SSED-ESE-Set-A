#!/usr/bin/env bash
# Deploys the Online Bookstore and its monitoring stack to the current
# kubectl context (a kind cluster; see README for cluster creation).
set -euo pipefail
cd "$(dirname "$0")/.."

echo "==> Application (namespace bookstore)"
kubectl apply -f k8s/
kubectl -n bookstore rollout status deploy/postgres --timeout=180s
kubectl -n bookstore rollout status deploy/backend  --timeout=180s
kubectl -n bookstore rollout status deploy/frontend --timeout=120s

echo "==> Monitoring (namespace monitoring)"
kubectl apply -f k8s/monitoring/00-namespace.yaml
# ConfigMaps are generated from the files in prometheus/ and grafana/ so
# those files stay the single source of truth.
kubectl -n monitoring create configmap prometheus-config \
  --from-file=prometheus.yml=prometheus/prometheus.yml \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n monitoring create configmap grafana-provisioning \
  --from-file=grafana/provisioning/ \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl -n monitoring create configmap grafana-dashboards \
  --from-file=grafana/dashboards/ \
  --dry-run=client -o yaml | kubectl apply -f -
kubectl apply -f k8s/monitoring/
kubectl -n monitoring rollout status deploy/kube-state-metrics --timeout=180s
kubectl -n monitoring rollout status deploy/prometheus --timeout=180s
kubectl -n monitoring rollout status deploy/grafana --timeout=240s

cat <<MSG

Done.
  App (NodePort):  http://localhost:30080
  App (Ingress):   http://localhost/
  Prometheus:      http://localhost:30090/targets
  Grafana:         http://localhost:30030  (Online Bookstore Monitoring)
MSG
