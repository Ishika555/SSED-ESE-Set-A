"""Generates grafana/online-bookstore-dashboard.json (provisioned into Grafana)."""
import json, pathlib

DS = {"type": "prometheus", "uid": "prometheus"}
J = 'job="bookstore-backend"'

def target(expr, legend, ref="A", instant=False):
    return {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": ref,
            "range": not instant, "instant": instant}

def panel(pid, title, typ, grid, targets, desc, unit=None, extra=None):
    p = {"id": pid, "title": title, "type": typ, "description": desc, "datasource": DS,
         "gridPos": dict(zip("xywh", grid)), "targets": targets,
         "fieldConfig": {"defaults": {}, "overrides": []}, "options": {}}
    if unit: p["fieldConfig"]["defaults"]["unit"] = unit
    if typ == "timeseries":
        p["fieldConfig"]["defaults"]["custom"] = {"lineWidth": 2, "fillOpacity": 12, "showPoints": "never"}
        p["options"] = {"legend": {"displayMode": "table", "placement": "bottom", "calcs": ["lastNotNull", "max"]},
                        "tooltip": {"mode": "multi"}}
    if extra: 
        for k, v in extra.items():
            if k == "defaults": p["fieldConfig"]["defaults"].update(v)
            else: p[k] = v
    return p

thresholds = lambda steps: {"thresholds": {"mode": "absolute", "steps": steps}}

panels = [
  # Row 1 — headline stats
  panel(1, "Backend scrape target UP", "stat", (0, 0, 6, 4),
        [target(f'sum(up{{{J}}})', "targets up", instant=True)],
        "Number of backend Pods Prometheus scrapes successfully.", "none",
        {"defaults": {**thresholds([{"color": "red", "value": None}, {"color": "green", "value": 1}])},
         "options": {"colorMode": "background", "reduceOptions": {"calcs": ["lastNotNull"]}}}),
  panel(2, "Total request rate (req/s)", "stat", (6, 0, 6, 4),
        [target(f'sum(rate(http_requests_total{{{J}}}[5m]))', "req/s", instant=True)],
        "Query 1 — overall HTTP request rate over the last 5 minutes.", "reqps",
        {"defaults": {"color": {"mode": "fixed", "fixedColor": "green"}}, "options": {"colorMode": "value", "graphMode": "area", "reduceOptions": {"calcs": ["lastNotNull"]}}}),
  panel(3, "HTTP 5xx error rate (%)", "stat", (12, 0, 6, 4),
        [target(f'(sum(rate(http_requests_total{{{J},status_code=~"5.."}}[5m])) or vector(0)) / clamp_min(sum(rate(http_requests_total{{{J}}}[5m])), 0.001) * 100', "5xx %", instant=True)],
        "Share of responses with a 5xx status — the alert fires above 5%.", "percent",
        {"defaults": {**thresholds([{"color": "green", "value": None}, {"color": "orange", "value": 2}, {"color": "red", "value": 5}])},
         "options": {"colorMode": "background", "reduceOptions": {"calcs": ["lastNotNull"]}}}),
  panel(4, "Demo orders placed", "stat", (18, 0, 6, 4),
        [target(f'sum(bookstore_orders_total{{{J}}})', "orders", instant=True)],
        "Total demo orders accepted by the API (since Pod start).", "none",
        {"defaults": {"color": {"mode": "fixed", "fixedColor": "blue"}},
         "options": {"colorMode": "value", "reduceOptions": {"calcs": ["lastNotNull"]}}}),

  # Panel 1 — request rate over time
  panel(5, "HTTP request rate over time", "timeseries", (0, 4, 12, 8),
        [target(f'sum(rate(http_requests_total{{{J}}}[5m]))', "all requests", "A"),
         target(f'sum by (route) (rate(http_requests_total{{{J}}}[5m]))', "{{route}}", "B")],
        "sum(rate(http_requests_total[5m])) — total and per-route request throughput.", "reqps"),
  # Panel 2 — by status code
  panel(6, "HTTP requests by status code (rate)", "timeseries", (12, 4, 12, 8),
        [target(f'sum by (status_code) (rate(http_requests_total{{{J}}}[5m]))', "{{status_code}}")],
        "Request rate split by HTTP status code. 5xx series indicate server errors.", "reqps",
        {"fieldConfig": {"defaults": {"unit": "reqps", "custom": {"lineWidth": 2, "fillOpacity": 25, "stacking": {"mode": "normal"}, "showPoints": "never"}},
          "overrides": [{"matcher": {"id": "byRegexp", "options": "5.."}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "red"}}]},
                        {"matcher": {"id": "byRegexp", "options": "2.."}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "green"}}]},
                        {"matcher": {"id": "byRegexp", "options": "4.."}, "properties": [{"id": "color", "value": {"mode": "fixed", "fixedColor": "orange"}}]}]}}),
  panel(7, "Total HTTP requests grouped by status code", "bargauge", (0, 12, 12, 7),
        [target(f'sum by (status_code) (http_requests_total{{{J}}})', "{{status_code}}", instant=True)],
        "Query 2 — cumulative request counter per status code (since Pod start).", "none",
        {"defaults": {"color": {"mode": "palette-classic"}},
         "options": {"orientation": "horizontal", "displayMode": "basic", "showUnfilled": True,
                     "valueMode": "color", "reduceOptions": {"calcs": ["lastNotNull"], "values": False}}}),
  # Panel 3 — CPU
  panel(8, "Backend CPU usage (cores)", "timeseries", (12, 12, 12, 7),
        [target('sum by (pod) (rate(container_cpu_usage_seconds_total{namespace="bookstore", container="backend"}[5m]))', "{{pod}}", "A"),
         target('sum(rate(container_cpu_usage_seconds_total{namespace="bookstore", container!="", container!="POD"}[5m]))', "all bookstore containers", "B")],
        "Query 3 — cAdvisor CPU usage per backend Pod, plus the whole bookstore namespace.", "cores"),
  # Panel 4 — availability
  panel(9, "Backend Pod readiness", "timeseries", (0, 19, 12, 7),
        [target('sum(kube_pod_status_ready{namespace="bookstore", condition="true", pod=~"backend-.*"})', "ready backend pods", "A"),
         target('kube_deployment_spec_replicas{namespace="bookstore", deployment="backend"}', "desired replicas", "B")],
        "kube-state-metrics: ready backend Pods vs desired replicas.", "none",
        {"fieldConfig": {"defaults": {"unit": "none", "min": 0, "decimals": 0, "custom": {"lineWidth": 2, "fillOpacity": 10, "lineInterpolation": "stepAfter", "showPoints": "never"}}, "overrides": []}}),
  panel(10, "Deployment availability (available / desired)", "stat", (12, 19, 12, 7),
        [target('kube_deployment_status_replicas_available{namespace="bookstore"} / kube_deployment_spec_replicas{namespace="bookstore"} * 100', "{{deployment}}", instant=True)],
        "Percentage of available replicas for every Deployment in the bookstore namespace.", "percent",
        {"defaults": {"min": 0, "max": 100, **thresholds([{"color": "red", "value": None}, {"color": "orange", "value": 50}, {"color": "green", "value": 100}])},
         "options": {"orientation": "auto", "colorMode": "background", "graphMode": "none", "textMode": "value_and_name",
                     "reduceOptions": {"calcs": ["lastNotNull"], "values": False}}}),
  # Extra
  panel(11, "Backend memory (working set)", "timeseries", (0, 26, 12, 7),
        [target('sum by (pod) (container_memory_working_set_bytes{namespace="bookstore", container="backend"})', "{{pod}}")],
        "Container memory working set per backend Pod.", "bytes"),
  panel(12, "Request latency p95", "timeseries", (12, 26, 12, 7),
        [target(f'histogram_quantile(0.95, sum by (le, route) (rate(http_request_duration_seconds_bucket{{{J}}}[5m])))', "{{route}}")],
        "95th percentile latency per route.", "s"),
]

dashboard = {
  "uid": "online-bookstore", "title": "Online Bookstore Monitoring",
  "tags": ["bookstore", "kubernetes", "ese-set-a"], "timezone": "browser",
  "schemaVersion": 39, "version": 1, "editable": True, "refresh": "15s",
  "time": {"from": "now-30m", "to": "now"}, "panels": panels,
  "templating": {"list": []}, "annotations": {"list": []},
  "description": "Online Bookstore (SSED ESE Set A) — traffic, HTTP errors, CPU and availability."
}
out = pathlib.Path(__file__).resolve().parent.parent / "grafana" / "online-bookstore-dashboard.json"
with open(out, "w", encoding="utf-8", newline="\n") as f:
    f.write(json.dumps(dashboard, indent=2) + "\n")
print("wrote", out)
