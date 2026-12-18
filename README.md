# Online Bookstore on Kubernetes — Deployment & Monitoring

React (Vite) frontend · Node.js/Express API · PostgreSQL, containerised, deployed on a
local **kind** cluster in the `bookstore` namespace, and monitored with
**Prometheus + Grafana** (dashboard **Online Bookstore Monitoring** and a 5xx alert rule).

> This is a practice build of the SSED Set A task. The original question paper is kept
> in [QUESTION.md](QUESTION.md).

## URLs

| What | URL |
|---|---|
| Bookstore (NodePort) | http://localhost:30080 |
| Bookstore (Ingress, ingress-nginx) | http://localhost/ |
| Prometheus targets | http://localhost:30090/targets |
| Grafana dashboard | http://localhost:30030/d/online-bookstore (anonymous view; admin login: see `k8s/monitoring/03-grafana.yaml`) |
| Grafana alert rules | http://localhost:30030/alerting/list |
| Docker Hub — frontend | https://hub.docker.com/r/1sh1ka/bookstore-frontend |
| Docker Hub — backend | https://hub.docker.com/r/1sh1ka/bookstore-backend |

## Repository layout

```
backend/            Express API + Dockerfile (+ /health, /metrics via prom-client)
frontend/           React app, multi-stage Dockerfile, nginx.conf
k8s/                Namespace, ConfigMap, Secret, PVC, Deployments, Services, Ingress, HPA
k8s/monitoring/     Prometheus (+RBAC), kube-state-metrics, Grafana
k8s/tests/          Traffic generator used for the dashboard and alert demo
prometheus/         prometheus.yml (scrape configuration)
grafana/            Data source, dashboard JSON, alert rule (provisioned into Grafana)
scripts/deploy.sh   One-shot deploy of app + monitoring
evidence/           Screenshots and command outputs
docker-compose.yml  Local run without Kubernetes
```

---

## Q1 — Containerisation and Kubernetes deployment

### Part A — Docker images

| Image | Tags | Size | Dockerfile |
|---|---|---|---|
| `docker.io/1sh1ka/bookstore-frontend` | `1.0.0`, `latest` | 76 MB (22 MB compressed) | [frontend/Dockerfile](frontend/Dockerfile) |
| `docker.io/1sh1ka/bookstore-backend` | `1.0.1`, `1.0.0`, `latest` | 206 MB (51 MB compressed) | [backend/Dockerfile](backend/Dockerfile) |

**Frontend — multi-stage.** Stage `build` (`node:20-alpine`) runs `npm install` and
`vite build`; the runtime stage (`nginx:1.27-alpine`) receives only `dist/` and
`nginx.conf`. No Node, `node_modules` or source code ships in the final image. nginx
serves the SPA, answers `/health`, and proxies `/api/` and `/metrics` to the `backend`
Service. `VITE_API_URL` is built as empty, so the browser calls `/api/...` on its own
origin (the starter defaulted to `http://localhost:3000`, which cannot work inside a
cluster; `main.jsx` now uses `??` so an empty value is respected).

**Backend — optimised.** A `deps` stage installs production dependencies only
(`--omit=dev`) and cleans the npm cache; the final stage copies `node_modules`, `src/`
and `package.json`, owned by and running as the non-root `node` user. `.dockerignore`
keeps local `node_modules`/`.env` out of the build context. The PostgreSQL connection
string comes from the `DATABASE_URL` environment variable at runtime, never from the image.

Backend `1.0.1` adds a `pool.on('error')` handler: without it, a dropped idle database
connection crashed the whole Node process instead of returning HTTP 500.

```bash
docker build -t 1sh1ka/bookstore-backend:1.0.1  -t 1sh1ka/bookstore-backend:latest  backend
docker build -t 1sh1ka/bookstore-frontend:1.0.0 -t 1sh1ka/bookstore-frontend:latest frontend
docker push 1sh1ka/bookstore-backend:1.0.1  && docker push 1sh1ka/bookstore-backend:latest
docker push 1sh1ka/bookstore-frontend:1.0.0 && docker push 1sh1ka/bookstore-frontend:latest
```

### Part B — Kubernetes manifests (`k8s/`)

| File | Objects | Notes |
|---|---|---|
| `00-namespace.yaml` | Namespace `bookstore` | |
| `01-configmap.yaml` | ConfigMap `bookstore-config` | `DB_HOST=postgres`, `DB_PORT`, `POSTGRES_DB`, `PORT`, `NODE_ENV` |
| `02-secret.yaml` | Secret `bookstore-db-secret` | `POSTGRES_USER`, `POSTGRES_PASSWORD` (practice value) |
| `03-database-pvc.yaml` | PVC `postgres-data` (1 Gi, RWO, `standard`) | dynamically provisioned by kind's local-path provisioner |
| `04-database.yaml` | Deployment + ClusterIP Service `postgres` | `Recreate` strategy, `pg_isready` probes, data on the PVC |
| `05-backend.yaml` | Deployment (2 replicas) + ClusterIP Service `backend` | `/health` liveness + readiness, init container waits for Postgres |
| `06-frontend.yaml` | Deployment (2 replicas) + NodePort Service `frontend` (30080) | `/health` probes |
| `07-ingress.yaml` | Ingress `bookstore` (class `nginx`) | `http://localhost/` → `frontend:80` |
| `08-hpa.yaml` | HPA backend 2–4 Pods at 70% CPU | uses the cluster's metrics-server |

**Service DNS.** The backend builds
`DATABASE_URL=postgresql://$(POSTGRES_USER):$(POSTGRES_PASSWORD)@$(DB_HOST):$(DB_PORT)/$(POSTGRES_DB)`
from the ConfigMap and Secret, so it reaches the database as `postgres:5432` (the
`postgres` ClusterIP Service). nginx reaches the API as `backend:3000`.

**Requests and limits.**

| Container | CPU request / limit | Memory request / limit |
|---|---|---|
| frontend | 50m / 200m | 32 Mi / 128 Mi |
| backend | 100m / 500m | 128 Mi / 256 Mi |
| postgres | 100m / 500m | 128 Mi / 384 Mi |

### Deploy

```bash
# 1. Cluster (kind) with host ports for Ingress and the NodePorts
cat <<'EOF' | kind create cluster --name bookstore --config=-
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
  - role: control-plane
    kubeadmConfigPatches:
      - |
        kind: InitConfiguration
        nodeRegistration:
          kubeletExtraArgs:
            node-labels: "ingress-ready=true"
    extraPortMappings:
      - { containerPort: 80,    hostPort: 80 }
      - { containerPort: 30080, hostPort: 30080 }
      - { containerPort: 30090, hostPort: 30090 }
      - { containerPort: 30030, hostPort: 30030 }
EOF

# 2. ingress-nginx for kind, and metrics-server for the HPA
kubectl apply -f https://kind.sigs.k8s.io/examples/ingress/deploy-ingress-nginx.yaml
kubectl -n ingress-nginx wait --for=condition=ready pod -l app.kubernetes.io/component=controller --timeout=180s
kubectl apply -f https://github.com/kubernetes-sigs/metrics-server/releases/latest/download/components.yaml
kubectl -n kube-system patch deploy metrics-server --type=json \
  -p '[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--kubelet-insecure-tls"}]'

# 3. App + monitoring
./scripts/deploy.sh
```

### Verification (Q1)

```bash
kubectl get pods -n bookstore            # all Running / Ready
kubectl get svc  -n bookstore            # backend + postgres ClusterIP, frontend NodePort
kubectl get pvc  -n bookstore            # postgres-data Bound
curl http://localhost:30080/api/books                     # catalogue (also via http://localhost/)
curl -X POST -H 'Content-Type: application/json' \
     -d '{"bookIds":[1]}' http://localhost:30080/api/orders # {"message":"Demo order accepted",...} HTTP 201
```

Evidence: [kubectl output](evidence/01-kubectl-bookstore.txt) ·
[images and Docker Hub tags](evidence/02-docker-images.txt) ·
[endpoint tests](evidence/03-app-endpoints.txt) ·
[catalogue screenshot](evidence/05-frontend-catalogue.jpg) ·
[demo order screenshot](evidence/06-frontend-demo-order.jpg)

---

## Q2 — Monitoring, dashboarding and alerting

### Part A — Metrics and Prometheus

The backend uses `prom-client`: default process/Node.js metrics plus the counter
`http_requests_total{method, route, status_code}`, exposed at `/metrics`
([sample](evidence/04-backend-metrics.txt)).

[prometheus/prometheus.yml](prometheus/prometheus.yml) has four jobs:

| Job | How | Gives |
|---|---|---|
| `bookstore-backend` | `endpointslice` discovery in namespace `bookstore`, keeps Services labelled `metrics=enabled`, port `http`, path `/metrics` | one target per backend Pod, labelled `namespace`, `service`, `pod` |
| `kubernetes-cadvisor` | node discovery, scraped through the API-server proxy | `container_cpu_usage_seconds_total`, `container_memory_working_set_bytes` |
| `kube-state-metrics` | static target `kube-state-metrics.monitoring.svc:8080` | Pod readiness, Deployment replicas |
| `prometheus` | self | |

All targets are `UP`: [screenshot](evidence/07-prometheus-targets-up.jpg) ·
[text](evidence/08-prometheus-targets.txt).

**PromQL queries** ([screenshots](evidence/), files `09-*`):

1. `sum(rate(http_requests_total[5m]))` — total requests per second handled by all
   backend Pods, averaged over 5 minutes. `rate()` turns the ever-growing counter into a
   per-second rate; `sum()` adds the Pods together.
2. `sum by (status_code) (http_requests_total)` — total requests since the Pods started,
   split by HTTP status (200 catalogue/health/metrics, 201 orders, 404 unknown routes,
   500 failures). Counters reset when a Pod restarts.
3. `sum(rate(container_cpu_usage_seconds_total{namespace="bookstore", container!="", container!="POD"}[5m]))`
   — CPU cores used by all containers in the namespace. `container!=""` drops the
   Pod-level aggregate series and `container!="POD"` drops the pause container, so
   nothing is counted twice.

### Part B — Grafana dashboard "Online Bookstore Monitoring"

Grafana is provisioned from files: the Prometheus data source
([grafana/provisioning/datasource.yaml](grafana/provisioning/datasource.yaml)), the
dashboard ([grafana/dashboards/online-bookstore-monitoring.json](grafana/dashboards/online-bookstore-monitoring.json))
and the alert rule. The export taken from the running Grafana API is
[evidence/grafana-dashboard-export.json](evidence/grafana-dashboard-export.json).

| Panel | Visualisation | Query |
|---|---|---|
| Backend Pods ready | Stat | `sum(kube_pod_status_ready{namespace="bookstore", pod=~"backend-.*", condition="true"})` vs `kube_deployment_spec_replicas` |
| Request rate (now) | Stat | `sum(rate(http_requests_total[5m]))` |
| HTTP 5xx error rate (API) | Stat, red above 5% | same expression as the alert |
| Bookstore CPU (cores) | Stat | Query 3 |
| HTTP request rate over time | Time series | Query 1, plus per-route split |
| HTTP requests by status code | Bar gauge | Query 2 |
| HTTP requests per second by status code | Time series | `sum by (status_code) (rate(http_requests_total[5m]))` |
| Backend CPU usage | Time series | `sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="bookstore", container="backend"}[5m]))` |
| Backend Pod readiness over time | Time series | kube-state-metrics ready / available |
| Backend memory (working set) | Time series | `container_memory_working_set_bytes` per backend Pod |

### Part C — Alert rule

Rule **"Bookstore backend HTTP 5xx error rate above 5%"**
([grafana/provisioning/alert-rules.yaml](grafana/provisioning/alert-rules.yaml)),
folder *Online Bookstore*, group `online-bookstore`, **evaluated every 30 s**, pending
period **`for: 2m`**.

```promql
# A — 5xx share of API traffic, %
((sum(rate(http_requests_total{namespace="bookstore", status_code=~"5..", route!~"/health|/metrics"}[1m])) or vector(0))
  / clamp_min(sum(rate(http_requests_total{namespace="bookstore", route!~"/health|/metrics"}[1m])), 0.001)) * 100

# B — API request rate, req/s
sum(rate(http_requests_total{namespace="bookstore", route!~"/health|/metrics"}[1m])) or vector(0)

# C — condition (math expression)
$A > 5 && $B > 0.1
```

How false alerts are avoided:

- **Minimum-traffic guard:** `$B > 0.1` — the rule only fires with at least ~6 API
  requests per minute. One failed request out of two at night is "50%", but not an
  incident.
- **Probes and scrapes excluded:** `/health` (kubelet probes) and `/metrics`
  (Prometheus) are filtered out with `route!~"/health|/metrics"`. Otherwise their steady
  200s would dilute the error percentage *and* satisfy the traffic guard even when no
  user is on the site.
- **No traffic is not an error:** `clamp_min(..., 0.001)` avoids division by zero,
  `or vector(0)` turns "no 5xx series" into 0, and `noDataState: OK`.
- **Sustained, not a blip:** the condition must hold on every evaluation for 2
  consecutive minutes before the state goes Pending → Firing.

**Controlled test.** With the traffic generator running
(`kubectl apply -f k8s/tests/traffic-generator.yaml`, ~2 API req/s), PostgreSQL is
stopped with `kubectl -n bookstore scale deploy/postgres --replicas=0`. `/api/books`
then returns 500 while `/api/orders` (no database) still returns 201, so about half the
API traffic fails. The rule goes Pending and, after 2 minutes, Firing. Scaling Postgres
back to 1 returns it to Normal.

Result of the test run: Postgres stopped at 07:04:12 UTC → rule **Pending** at
07:05:40 → **Firing** at 07:07:40 (error rate 47%, ~1.9 req/s) → Postgres restored at
07:08:42, catalogue served again from the persisted volume → rule back to **Normal** at
07:09:43. Full log: [evidence/alert-test-timeline.txt](evidence/alert-test-timeline.txt).

## Evidence index

| File | Shows |
|---|---|
| [01-kubectl-bookstore.txt](evidence/01-kubectl-bookstore.txt) | Pods Running/Ready, Services, PVC Bound, Ingress, HPA, ConfigMap, Secret |
| [02-docker-images.txt](evidence/02-docker-images.txt) | Local images and Docker Hub tags |
| [03-app-endpoints.txt](evidence/03-app-endpoints.txt) | `/health`, catalogue via NodePort and Ingress, demo order 201, `DATABASE_URL` uses `postgres` Service DNS |
| [04-backend-metrics.txt](evidence/04-backend-metrics.txt) | `/metrics` output: `http_requests_total` and process metrics |
| [05-frontend-catalogue.jpg](evidence/05-frontend-catalogue.jpg) · [06-frontend-demo-order.jpg](evidence/06-frontend-demo-order.jpg) | Frontend loading books and placing a demo order (the order response, normally a browser `alert()`, is shown as a banner so it appears in the screenshot) |
| [07-prometheus-targets-up.jpg](evidence/07-prometheus-targets-up.jpg) · [08-prometheus-targets.txt](evidence/08-prometheus-targets.txt) | All scrape targets UP |
| [09a](evidence/09a-promql-query1-request-rate.jpg) · [09b](evidence/09b-promql-query2-by-status-code.jpg) · [09c](evidence/09c-promql-query3-cpu.jpg) | The three PromQL queries, taken while the 5-minute rate window was still filling after traffic started |
| [10-grafana-alert-firing-list.jpg](evidence/10-grafana-alert-firing-list.jpg) · [11-grafana-alert-rule-queries.jpg](evidence/11-grafana-alert-rule-queries.jpg) | Alert rule Firing, 30 s evaluation interval, queries (A = 46.99%) |
| [12a](evidence/12a-grafana-dashboard-top.jpg) · [12b](evidence/12b-grafana-dashboard-bottom.jpg) | All dashboard panels with data during the test |
| [grafana-dashboard-export.json](evidence/grafana-dashboard-export.json) · [grafana-alert-rule-export.yaml](evidence/grafana-alert-rule-export.yaml) | Exports from the running Grafana |
| [alert-test-timeline.txt](evidence/alert-test-timeline.txt) | Controlled 5xx test, step by step |

### Reproduce the monitoring setup

```bash
./scripts/deploy.sh                                   # creates the ConfigMaps from prometheus/ and grafana/, applies k8s/monitoring/
open http://localhost:30090/targets                   # all targets UP
open http://localhost:30030/d/online-bookstore        # dashboard
kubectl apply -f k8s/tests/traffic-generator.yaml     # traffic for the panels
```

To change the scrape config, dashboard or alert, edit the file under `prometheus/` or
`grafana/`, re-run `./scripts/deploy.sh`, then
`kubectl -n monitoring rollout restart deploy/prometheus deploy/grafana`.

## Clean up

```bash
kubectl delete -f k8s/tests/traffic-generator.yaml
kubectl delete ns bookstore monitoring
kind delete cluster --name bookstore
```
