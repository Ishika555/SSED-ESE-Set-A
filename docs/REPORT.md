# SSED ESE Set A (AI316B): Deployment and Monitoring of an Online Bookstore on Kubernetes

| | |
|---|---|
| **Student** | Ishika Sharma |
| **Registration number** | 202401100300129 |
| **GitHub fork** | https://github.com/Ishika555/SSED-ESE-Set-A (branch ese-set-a-solution) |
| **Pull request** | https://github.com/atindeRR/SSED-ESE-Set-A/pull/262 |
| **Docker images** | docker.io/ishika555/bookstore-backend:1.0.0, docker.io/ishika555/bookstore-frontend:1.0.0 |
| **Docker Hub** | https://hub.docker.com/r/ishika555/bookstore-backend · https://hub.docker.com/r/ishika555/bookstore-frontend |
| **Application URL** | http://localhost:8081 (Ingress controller port-forward); NodePort 30081; host bookstore.local |
| **Prometheus / Grafana** | http://localhost:9091 · http://localhost:3001 |
| **Cluster** | kind (Kubernetes v1.37.0), single node; namespaces bookstore and monitoring |

## 1. Architecture

React/Vite frontend served by unprivileged nginx. nginx reverse-proxies /api to the backend Service (backend.bookstore.svc.cluster.local:3000). The Node.js/Express API connects to PostgreSQL through the Service DNS name postgres.bookstore.svc.cluster.local:5432 and stores data on a 1Gi PVC. The frontend is exposed with an nginx Ingress and a NodePort Service. Prometheus scrapes the backend endpoints, kubelet/cAdvisor and kube-state-metrics. Grafana visualises the data and evaluates the 5xx alert.

## 2. Q1 Part A: Docker containerization

The backend image is a two-stage node:22-alpine build: production dependencies only, a non-root user, a HEALTHCHECK, and DATABASE_URL injected at runtime. The frontend image is a multi-stage build: Vite builds the bundle, which is then served by nginx-unprivileged on port 8080. BACKEND_URL is templated into nginx at start-up. Both images were tagged 1.0.0 and latest and pushed to Docker Hub.

**Built and tagged images, and the pushed manifest digest (docker buildx imagetools inspect)**

![Built and tagged images, and the pushed manifest digest (docker buildx imagetools inspect)](screenshots/q1-01-docker-images.png)

**Docker Hub: ishika555/bookstore-backend**

![Docker Hub: ishika555/bookstore-backend](screenshots/q1-01b-dockerhub-backend.png)

**Docker Hub: ishika555/bookstore-frontend, tags latest and 1.0.0**

![Docker Hub: ishika555/bookstore-frontend, tags latest and 1.0.0](screenshots/q1-01c-dockerhub-frontend.png)

## 3. Q1 Part B: Kubernetes deployment

kubectl apply -f k8s/ creates the following:

- the bookstore Namespace;

- ConfigMap bookstore-config (DB_HOST, DB_PORT, DB_NAME, PORT, BACKEND_URL);

- Secret postgres-credentials;

- PVC postgres-data;

- Deployments for postgres, backend (2 replicas) and frontend (2 replicas);

- ClusterIP Services backend and postgres, a NodePort Service frontend, and Ingress bookstore.

Backend and frontend have CPU and memory requests and limits. The backend has startup, readiness and liveness probes on /health. DATABASE_URL is assembled from the ConfigMap and Secret values with Kubernetes dependent environment variables.

**kubectl get namespace/pods/svc/deploy -n bookstore: all Pods Running and Ready**

![kubectl get namespace/pods/svc/deploy -n bookstore: all Pods Running and Ready](screenshots/q1-02-pods-services.png)

**PVC Bound, ConfigMap data, Secret, Ingress (class nginx) and the (optional) HPA**

![PVC Bound, ConfigMap data, Secret, Ingress (class nginx) and the (optional) HPA](screenshots/q1-03-pvc-config-secret-ingress.png)

**Resource requests/limits, probes on /health, DATABASE_URL built from ConfigMap + Secret, Service endpoints**

![Resource requests/limits, probes on /health, DATABASE_URL built from ConfigMap + Secret, Service endpoints](screenshots/q1-04-probes-resources.png)

## 4. Q1 Verification: catalogue, demo order and persistence

The catalogue loads through the Ingress (localhost:8081), and POST /api/orders returns HTTP 201. To test persistence, the PostgreSQL Pod was deleted. The Deployment recreated it on the same PVC, and the order count and last order ID were unchanged (89 before, 89 after).

**curl through the Ingress: /health, /api/books, and POST /api/orders returning 201 Created**

![curl through the Ingress: /health, /api/books, and POST /api/orders returning 201 Created](screenshots/q1-05-api-tests.png)

**React frontend at http://localhost:8081 showing the book catalogue**

![React frontend at http://localhost:8081 showing the book catalogue](screenshots/q1-07-frontend-catalogue.png)

**Placing a demo order from the UI: "Demo order accepted, ORD-..., HTTP 201"**

![Placing a demo order from the UI: "Demo order accepted, ORD-..., HTTP 201"](screenshots/q1-08-frontend-order-success.png)

**Book details view**

![Book details view](screenshots/q1-09-frontend-book-details.png)

**Persistence test: data survives deleting and recreating the PostgreSQL Pod**

![Persistence test: data survives deleting and recreating the PostgreSQL Pod](screenshots/q1-06-pvc-persistence.png)

## 5. Q2 Part A: metrics endpoint and Prometheus

The backend is instrumented with prom-client. It exposes http_requests_total{method,route,status_code}, a latency histogram, bookstore_orders_total, and the default process metrics (CPU, memory, heap). prometheus/prometheus.yml discovers the endpoints of Service backend in namespace bookstore. Both backend Pods are UP. Container CPU comes from kubelet/cAdvisor, and Pod readiness comes from kube-state-metrics.

**GET /metrics on a backend Pod, plus the monitoring namespace**

![GET /metrics on a backend Pod, plus the monitoring namespace](screenshots/q2-01-backend-metrics-endpoint.png)

**Prometheus target health: bookstore-backend 2/2 UP and kube-state-metrics UP**

![Prometheus target health: bookstore-backend 2/2 UP and kube-state-metrics UP](screenshots/q2-02-prometheus-targets-up.png)

## 6. Q2 Part A: PromQL queries

Query 1, sum(rate(http_requests_total[5m])): the per-second request rate across all backend Pods, averaged over 5 minutes (about 1.5 req/s). rate() also handles counter resets.

Query 2, sum by (status_code) (http_requests_total): cumulative requests per status code (200: 575, 201: 70, 404: 20, 304: 2), showing the success/error mix. It is a raw counter, so it drops when a Pod restarts.

Query 3, sum(rate(container_cpu_usage_seconds_total{namespace="bookstore", container!="", container!="POD"}[5m])): CPU cores used by all real containers in the namespace (about 0.1 cores). It excludes the pod-level cgroup and the pause container to avoid double counting.

**Queries 1 and 2: table results**

![Queries 1 and 2: table results](screenshots/q2-03a-promql-all-queries-table-1.png)

**Queries 2 and 3: table results**

![Queries 2 and 3: table results](screenshots/q2-03a-promql-all-queries-table-2.png)

**Query 1 graph: request rate over 30 minutes**

![Query 1 graph: request rate over 30 minutes](screenshots/q2-03b-promql-q1-request-rate-graph.png)

**Query 2 graph: requests by status code**

![Query 2 graph: requests by status code](screenshots/q2-04-promql-q2-by-status-code-graph.png)

**Query 3 graph: CPU usage of bookstore containers**

![Query 3 graph: CPU usage of bookstore containers](screenshots/q2-05-promql-q3-cpu-graph.png)

## 7. Q2 Part B: Grafana dashboard "Online Bookstore Monitoring"

The Prometheus datasource, the dashboard and the alert rule are all provisioned from files (ConfigMaps). The panels are:

- HTTP request rate over time;

- HTTP requests by status code (rate) and total requests grouped by status code;

- backend CPU usage per Pod;

- backend Pod readiness and Deployment availability (kube-state-metrics);

- stat panels (targets UP, req/s, 5xx %, orders), memory, and p95 latency.

The dashboard JSON export is grafana/online-bookstore-dashboard.export.json.

**Dashboard: headline stats, request rate and status-code panels**

![Dashboard: headline stats, request rate and status-code panels](screenshots/q2-06a-grafana-dashboard-top.png)

**Dashboard: all panels including CPU, readiness, availability, memory, latency**

![Dashboard: all panels including CPU, readiness, availability, memory, latency](screenshots/q2-06b-grafana-dashboard-full.png)

## 8. Q2 Part C: alert rule and demonstration

Rule "Bookstore backend HTTP 5xx error rate above 5%" is evaluated every 1m with a pending period of 2m. A is the 5xx percentage: sum(rate(5xx[5m])) / clamp_min(sum(rate(all[5m])), 0.001) * 100. B is the request rate. The condition is ($A > 5) && ($B > 0.1).

False alerts are avoided in four ways. The B > 0.1 req/s minimum-traffic guard ignores quiet periods. clamp_min prevents division by zero. noDataState is OK, so an idle system is not an incident. The 2-minute pending period ignores short spikes.

Controlled test: with ENABLE_FAULT_INJECTION=true, scripts/traffic.sh fault sent HTTP 500/503 responses via /api/fault alongside normal traffic. The alert went Normal, then Pending at 12:14:50 (A = 5.0%), then Alerting at 12:16:51 (A = 12.4%), with the error rate peaking at 17.5%. After the fault traffic stopped, it returned to Normal at 12:30:50.

**Alert rule provisioned, state Normal, evaluation every 1m**

![Alert rule provisioned, state Normal, evaluation every 1m](screenshots/q2-07a-alert-rule-normal.png)

**Alert queries A (error %), B (traffic) and condition C, state Normal**

![Alert queries A (error %), B (traffic) and condition C, state Normal](screenshots/q2-07b-alert-rule-query-conditions.png)

**During fault injection: error rate 8.6%, state Pending**

![During fault injection: error rate 8.6%, state Pending](screenshots/q2-08a-alert-pending.png)

**After 2 consecutive minutes above 5%: state Firing (15.2%)**

![After 2 consecutive minutes above 5%: state Firing (15.2%)](screenshots/q2-08b-alert-firing.png)

**State history: Pending 12:14:50, then Alerting 12:16:51**

![State history: Pending 12:14:50, then Alerting 12:16:51](screenshots/q2-08c-alert-state-history.png)

**After fault traffic stopped: back to Normal at 12:30:50 (A = 0%, B = 1.76 req/s)**

![After fault traffic stopped: back to Normal at 12:30:50 (A = 0%, B = 1.76 req/s)](screenshots/q2-08d-alert-resolved-history.png)

**Dashboard during the incident: 5xx rate 17.5%, with 500/503 visible**

![Dashboard during the incident: 5xx rate 17.5%, with 500/503 visible](screenshots/q2-09-dashboard-during-5xx-incident.png)

## 9. Final state and notes

The node in this lab is a single kind node with 4 CPUs and 3.7 GB RAM, shared with another project. kube-prometheus-stack overloaded the control plane, so it was replaced with plain Prometheus, kube-state-metrics and Grafana 12.1 manifests. The Pod restart counts and the graph gaps around 11:48–11:55 come from that overload period, not from application failures. The full reproduction steps are in README.md.

**Final state of the bookstore and monitoring namespaces**

![Final state of the bookstore and monitoring namespaces](screenshots/q2-10-final-cluster-state.png)

## 10. Submission: pull request

The commits were pushed to branch ese-set-a-solution of the fork. A pull request was opened to the instructor repository: https://github.com/atindeRR/SSED-ESE-Set-A/pull/262 - its description has the name, roll number, deployment details, application URL and task summary.

**Pull request #262 from Ishika555:ese-set-a-solution into atindeRR:main**

![Pull request #262 from Ishika555:ese-set-a-solution into atindeRR:main](screenshots/q3-01-pull-request.png)
