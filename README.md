# Online Bookstore on Kubernetes — SSED ESE Set A (AI316B)

| | |
|---|---|
| **Student** | Ishika Sharma |
| **Registration / Roll No.** | 202401100300129 |
| **Fork** | https://github.com/Ishika555/SSED-ESE-Set-A (branch `ese-set-a-solution`) |
| **Question paper** | [docs/QUESTION.md](docs/QUESTION.md) |
| **Pull request** | https://github.com/atindeRR/SSED-ESE-Set-A/pull/262 |
| **Full report with screenshots** | [docs/REPORT.md](docs/REPORT.md) · [Word](docs/ESE-Set-A-Report-Ishika-Sharma-202401100300129.docx) · [PDF](docs/ESE-Set-A-Report-Ishika-Sharma-202401100300129.pdf) · [Short PDF (key screenshots)](docs/ESE-Set-A-Key-Screenshots-Ishika-Sharma-202401100300129.pdf) |

React (Vite) frontend → Node.js/Express API → PostgreSQL, containerised, deployed to a
**kind** Kubernetes cluster, monitored with **Prometheus + kube-state-metrics + Grafana**,
with a Grafana alert on HTTP 5xx error rate.

```
                 ┌──────────────── namespace: bookstore ─────────────────┐
 browser ──► Ingress (nginx) ──► Service frontend (NodePort 30081) ──► frontend Pods (nginx :8080)
 localhost:8081                     │  /api/* reverse proxy → http://backend.bookstore.svc.cluster.local:3000
                                    ▼
                         Service backend (ClusterIP :3000) ──► backend Pods ×2 (/health, /metrics)
                                    │  DATABASE_URL → postgres.bookstore.svc.cluster.local:5432
                                    ▼
                         Service postgres (ClusterIP :5432) ──► postgres Pod ── PVC postgres-data (1Gi)
                 └───────────────────────────────────────────────────────┘
                 ┌──────────────── namespace: monitoring ────────────────┐
                 Prometheus ─ scrapes backend endpoints, kubelet/cAdvisor, kube-state-metrics
                 Grafana ─ datasource + "Online Bookstore Monitoring" dashboard + 5xx alert rule
                 └───────────────────────────────────────────────────────┘
```

## Application URLs

| What | URL | How it is exposed |
|---|---|---|
| Bookstore (via Ingress) | http://localhost:8081 | `kubectl port-forward -n ingress-nginx svc/ingress-nginx-controller 8081:80` |
| Bookstore (friendly host) | http://bookstore.local:8081 | add `127.0.0.1 bookstore.local` to the hosts file |
| Bookstore (NodePort) | `http://<node-ip>:30081` | Service `frontend` type NodePort. On kind the node IP is inside Docker's network, so test it from the node: `docker exec ssed-control-plane curl -s localhost:30081` (HTTP 200). From Windows, use the Ingress URL above. |
| API | http://localhost:8081/api/books · `POST /api/orders` · http://localhost:8081/health | proxied by the frontend nginx |
| Prometheus | http://localhost:9091 | `kubectl port-forward -n monitoring svc/prometheus 9091:9090` |
| Grafana | http://localhost:3001 (admin / `bookstore-admin`, demo only) | `kubectl port-forward -n monitoring svc/grafana 3001:3000` |

`scripts/port-forward.sh` starts all three port-forwards and restarts them if they drop.

## Container images (Docker Hub)

| Image | Link | Size (compressed) |
|---|---|---|
| `docker.io/ishika555/bookstore-backend:1.0.0` (+ `latest`) | https://hub.docker.com/r/ishika555/bookstore-backend | 63.6 MB |
| `docker.io/ishika555/bookstore-frontend:1.0.0` (+ `latest`) | https://hub.docker.com/r/ishika555/bookstore-frontend | 21 MB |

* **Backend** ([backend/Dockerfile](backend/Dockerfile)): two stages on `node:22-alpine`. The `deps` stage runs `npm ci --omit=dev`. The runtime stage copies only `node_modules` and `src`, runs as the non-root `node` user, and has a `HEALTHCHECK`. The connection string comes **only** from the `DATABASE_URL` environment variable.
* **Frontend** ([frontend/Dockerfile](frontend/Dockerfile)): multi-stage build. `node:22-alpine` runs `vite build`, and `nginxinc/nginx-unprivileged:1.27-alpine` serves it on port 8080. At start, the nginx config template is rendered with `BACKEND_URL`, so `/api/*` is proxied to the backend Service. The browser always calls the same origin, so there is no CORS or hard-coded API host.

## Repository layout

| Path | Purpose |
|---|---|
| `backend/`, `frontend/` | Source + Dockerfiles (+ `.dockerignore`, lockfiles) |
| `docker-compose.yml` | Local smoke test of the same images (`http://localhost:8088`) |
| `k8s/00…07-*.yaml` | Namespace, ConfigMap, Secret, PVC, PostgreSQL, backend, frontend, Ingress |
| `k8s/optional/08-hpa.yaml` | Optional backend HPA (needs metrics-server) |
| `prometheus/prometheus.yml` | Prometheus scrape configuration (mounted into Prometheus as ConfigMap `prometheus-config`) |
| `monitoring/` | Prometheus, kube-state-metrics, Grafana manifests + `deploy.sh`; `build_dashboard.py` generates the dashboard JSON |
| `grafana/online-bookstore-dashboard.json` | Dashboard (provisioned) · `*.export.json` = export from the running Grafana |
| `grafana/alert-rules.yaml` | Alert rule (provisioned) · `alert-rules.export.yaml` = export from the running Grafana |
| `scripts/traffic.sh` | Traffic generator (`normal` / `fault` for the alert demo) |
| `docs/screenshots/` | Evidence screenshots · `docs/REPORT.md` report |

## Setup (reproduce from scratch)

Prerequisites: Docker, kind, kubectl, Helm.

```bash
# 0. Cluster + ingress controller
kind create cluster --name bookstore
helm upgrade --install ingress-nginx ingress-nginx/ingress-nginx -n ingress-nginx --create-namespace \
  --set controller.service.type=ClusterIP --set controller.admissionWebhooks.enabled=false

# 1. Build, tag and push images  (Q1 Part A)
docker build -t ishika555/bookstore-backend:1.0.0  -t ishika555/bookstore-backend:latest  backend
docker build -t ishika555/bookstore-frontend:1.0.0 -t ishika555/bookstore-frontend:latest frontend
docker push ishika555/bookstore-backend:1.0.0  && docker push ishika555/bookstore-backend:latest
docker push ishika555/bookstore-frontend:1.0.0 && docker push ishika555/bookstore-frontend:latest

# 2. Deploy the application  (Q1 Part B)
kubectl apply -f k8s/
kubectl -n bookstore rollout status deploy/postgres deploy/backend deploy/frontend

# 3. Deploy monitoring  (Q2)
bash monitoring/deploy.sh

# 4. Open the UIs and generate traffic
bash scripts/port-forward.sh &        # app :8081, Prometheus :9091, Grafana :3001
bash scripts/traffic.sh normal 600 &  # healthy traffic
```

## Verification

```bash
kubectl get pods -n bookstore          # backend ×2, frontend ×2, postgres ×1 — all 1/1 Running
kubectl get svc  -n bookstore          # backend ClusterIP:3000, postgres ClusterIP:5432, frontend NodePort 80:30081
kubectl get pvc  -n bookstore          # postgres-data Bound 1Gi (standard / local-path)
kubectl get ingress -n bookstore       # bookstore  nginx  bookstore.local
curl http://localhost:8081/health                       # {"status":"ok","database":"up"}
curl http://localhost:8081/api/books                    # JSON book catalogue
curl -X POST http://localhost:8081/api/orders -H 'Content-Type: application/json' -d '{"bookIds":[1,3]}'
# -> HTTP/1.1 201 Created {"message":"Demo order accepted","bookIds":[1,3],"orderId":"ORD-..."}
```

Persistence: the order count and last order ID were identical before and after deleting the PostgreSQL Pod (89 → 89). See `docs/screenshots/q1-06-pvc-persistence.png`.

## Q1 — how each requirement is met

| # | Requirement | Where |
|---|---|---|
| 1 | Namespace `bookstore` | `k8s/00-namespace.yaml` |
| 2 | Deployments for frontend, backend, PostgreSQL | `k8s/04-database.yaml`, `05-backend.yaml`, `06-frontend.yaml` |
| 3 | ClusterIP Services for backend & PostgreSQL | Services `backend` (3000) and `postgres` (5432) |
| 4 | Frontend via Ingress / NodePort | `k8s/07-ingress.yaml` (class `nginx`) + Service `frontend` NodePort 30081 |
| 5 | ConfigMap (DB host, DB name, port) | `bookstore-config`: `DB_HOST`, `DB_PORT`, `DB_NAME`, `PORT`, `BACKEND_URL` |
| 6 | Secret for PostgreSQL user/password | `postgres-credentials`: `POSTGRES_USER`, `POSTGRES_PASSWORD` |
| 7 | PVC for PostgreSQL | `postgres-data` 1Gi RWO, mounted at `/var/lib/postgresql/data` (`PGDATA` sub-dir), `Recreate` strategy |
| 8 | CPU/memory requests & limits | backend 100m/128Mi → 500m/256Mi · frontend 50m/64Mi → 250m/128Mi (postgres too) |
| 9 | Liveness & readiness probes on `/health` | backend `startupProbe` + `readinessProbe` + `livenessProbe` → `GET /health` (checks DB with `SELECT 1`) |
| 10 | Service DNS for backend → DB | `DATABASE_URL=postgresql://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@$(DB_HOST):$(DB_PORT)/$(DB_NAME)` with `DB_HOST=postgres.bookstore.svc.cluster.local` |
| 11 | Catalogue loads & demo order succeeds | UI + curl evidence (`q1-05`, `q1-07`, `q1-08`, `q1-09`) |

Extras: non-root containers with `seccompProfile: RuntimeDefault`, `allowPrivilegeEscalation: false`, dropped capabilities, and a read-only root filesystem for the backend. Also zero-downtime rolling updates (`maxUnavailable: 0`), graceful `SIGTERM` handling, and orders stored in PostgreSQL.

## Q2 — monitoring, dashboard, alerting

### Part A — metrics and Prometheus
The backend uses **prom-client**. `GET /metrics` exposes:
* `http_requests_total{method,route,status_code}`. The `route` label is the matched route template, for example `/api/books/:id`, which keeps label cardinality bounded.
* The `http_request_duration_seconds` histogram.
* `bookstore_orders_total`.
* Default process metrics, such as `process_cpu_seconds_total`, `process_resident_memory_bytes` and Node.js heap/GC/event-loop metrics.

Container metrics such as `container_cpu_usage_seconds_total` come from the kubelet's cAdvisor.

[`prometheus/prometheus.yml`](prometheus/prometheus.yml) has four jobs:
* **`bookstore-backend`**: Kubernetes endpoints discovery in Namespace `bookstore`. It keeps Service `backend`, port `http` and every backend Pod, which shows as **UP**.
* **`kubernetes-cadvisor`**: kubelet `/metrics/cadvisor`.
* **`kube-state-metrics`**.
* **`prometheus`**: Prometheus scraping itself.

| PromQL | Meaning | Observed |
|---|---|---|
| `sum(rate(http_requests_total[5m]))` | Requests per second served by all backend Pods, averaged over a 5-minute window. `rate()` turns the monotonically increasing counter into a per-second rate and handles counter resets on Pod restarts. | ≈1.3–2.7 req/s under the traffic generator |
| `sum by (status_code) (http_requests_total)` | Cumulative number of requests per HTTP status code since the Pods started. Shows the mix of 2xx/3xx/4xx/5xx. Being a raw counter it drops when a Pod restarts, so `rate()` is used for alerting. | 200: 575 · 201: 70 · 404: 20 · 304: 2 (before the fault test); 500/503 appear during it |
| `sum(rate(container_cpu_usage_seconds_total{namespace="bookstore", container!="", container!="POD"}[5m]))` | CPU cores used by all real containers in the namespace. It excludes the pod-level cgroup (`container=""`) and the pause container (`POD`) to avoid double counting. | ≈0.09–0.12 cores |

### Part B — Grafana dashboard “Online Bookstore Monitoring”
Provisioned from [`grafana/online-bookstore-dashboard.json`](grafana/online-bookstore-dashboard.json); folder *Online Bookstore*; datasource `Prometheus` (uid `prometheus`).

| Panel | Visualization | Query |
|---|---|---|
| HTTP request rate over time | Time series | `sum(rate(http_requests_total{job="bookstore-backend"}[5m]))` + per route |
| HTTP requests by status code (rate) | Stacked time series (5xx red) | `sum by (status_code) (rate(http_requests_total[5m]))` |
| Total HTTP requests grouped by status code | Bar gauge | `sum by (status_code) (http_requests_total)` |
| Backend CPU usage (cores) | Time series per Pod | `sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="bookstore",container="backend"}[5m]))` |
| Backend Pod readiness | Time series (step) | `sum(kube_pod_status_ready{namespace="bookstore",condition="true",pod=~"backend-.*"})` vs `kube_deployment_spec_replicas` |
| Deployment availability | Stat per Deployment | `kube_deployment_status_replicas_available / kube_deployment_spec_replicas * 100` |
| Extra stats | Stat | targets UP, total req/s, 5xx %, orders placed; plus memory working set and p95 latency |

### Part C — alert rule
[`grafana/alert-rules.yaml`](grafana/alert-rules.yaml) (Grafana-managed, provisioned):

* **Name:** `Bookstore backend HTTP 5xx error rate above 5%` (folder *Online Bookstore*, group `bookstore-backend`)
* **Evaluation interval:** every **1m**. **Pending period (`for`):** **2m**, so the condition must hold on consecutive evaluations for 2 minutes.
* **A, error %:** `(sum(rate(http_requests_total{job="bookstore-backend",status_code=~"5.."}[5m])) or vector(0)) / clamp_min(sum(rate(http_requests_total{job="bookstore-backend"}[5m])), 0.001) * 100`
* **B, traffic:** `sum(rate(http_requests_total{job="bookstore-backend"}[5m]))`
* **C, condition:** `($A > 5) && ($B > 0.1)`

**Avoiding false alerts:**
1. *Minimum traffic:* the alert fires only when the backend serves more than 0.1 req/s (6 req/min). A single failed request out of 3 during a quiet period does not page anyone.
2. `clamp_min(..., 0.001)` prevents division by zero when there is no traffic.
3. `or vector(0)` makes "no 5xx series" read as 0% instead of "no data".
4. `noDataState: OK` means an idle system is not an incident.
5. The 2-minute pending period ignores short spikes.

**Demonstration (controlled test):** set `ENABLE_FAULT_INJECTION=true` in the ConfigMap. Then `GET /api/fault?code=500|503` returns a simulated 5xx; the endpoint returns 404 when the flag is off. Running `scripts/traffic.sh fault 720` alongside normal traffic gave this timeline:

| Time (IST) | State | A (error %) | B (req/s) |
|---|---|---|---|
| before 12:14 | Normal | 0 | ≈1.7 |
| 12:14:50 | **Pending** | 5.00 | 1.96 |
| 12:16:51 | **Alerting (Firing)** | 12.43 | 2.41 |
| 12:30:50 | **Normal (resolved)** after the fault traffic stopped | 0.00 | 1.76 |
| during incident | Firing | up to 17.5 | ≈2.7 |

No external notification channel is configured, which the paper says is not required; the firing state is visible in Grafana Alerting.

## Notes and deviations (documented honestly)

* **Cluster:** I used the existing single-node kind cluster `ssed` on this laptop (4 CPUs and 3.7 GB for the Docker VM, shared with another project). The bookstore runs in its own `bookstore` and `monitoring` namespaces. The `kind load` command failed on multi-platform images, so images were side-loaded with `ctr images import`. The manifests still reference the Docker Hub images and pull them on any normal cluster.
* **Monitoring stack:** I first deployed `kube-prometheus-stack` (values kept in `monitoring/alternative-helm/`). On this laptop it pushed the single control-plane node into CPU starvation: the API server restarted and the controller-manager and scheduler lost their leader lease. I replaced it with plain manifests (Prometheus + kube-state-metrics + Grafana) that use `prometheus/prometheus.yml` directly. That setup is lighter and needs no CRDs or operator.
* **Grafana version:** 12.1.0. Grafana 13 was too heavy for the overloaded node: its dashboard API timed out.
* **Pod restarts:** the restart counts come from CPU/memory pressure on this laptop: one kind node with 4 CPUs and 3.7 GB, shared with other workloads. They are not application bugs. Most happened while kube-prometheus-stack was overloading the node (≈11:00–11:47). One more happened at 12:57, when the PostgreSQL container was stopped cleanly under heavy host load. Kubernetes restarted it on the same PVC; the backend's `/health` returned 503 until the DB was back, the probes recovered the backend Pods automatically, and no data was lost (1082 orders still present). The backend liveness probe is deliberately tolerant (`failureThreshold: 6`).
* **Gaps in graphs:** the gaps around 11:48–11:55 are when Prometheus restarted during the overload. Its `emptyDir` storage is in-memory for this lab; production would use a PVC.
* **HPA:** moved to `k8s/optional/` to save resources on the laptop.
* Secrets in `k8s/02-secret.yaml` and Grafana's admin password are **demo values** committed for grading. In production they would be created out-of-band, for example with Sealed Secrets or External Secrets.
