"""Builds docs/REPORT.md and the Word report from one list of sections + screenshots.
Usage:  python docs/build_report.py
"""
import pathlib, re
from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt, RGBColor

DOCS = pathlib.Path(__file__).resolve().parent
NAME, REG = "Ishika Sharma", "202401100300129"
TITLE = "SSED ESE Set A (AI316B): Deployment and Monitoring of an Online Bookstore on Kubernetes"
DOCX = DOCS / f"ESE-Set-A-Report-{NAME.replace(' ', '-')}-{REG}.docx"

INFO = [
    ("Student", NAME), ("Registration number", REG),
    ("GitHub fork", "https://github.com/Ishika555/SSED-ESE-Set-A (branch ese-set-a-solution)"),
    ("Pull request", "https://github.com/atindeRR/SSED-ESE-Set-A/pull/262"),
    ("Docker images", "docker.io/ishika555/bookstore-backend:1.0.0, docker.io/ishika555/bookstore-frontend:1.0.0"),
    ("Docker Hub", "https://hub.docker.com/r/ishika555/bookstore-backend · https://hub.docker.com/r/ishika555/bookstore-frontend"),
    ("Application URL", "http://localhost:8081 (Ingress controller port-forward); NodePort 30081; host bookstore.local"),
    ("Prometheus / Grafana", "http://localhost:9091 · http://localhost:3001"),
    ("Cluster", "kind (Kubernetes v1.37.0), single node; namespaces bookstore and monitoring"),
]

# (heading, intro paragraph, [(screenshot, caption), ...])
SECTIONS = [
    ("1. Architecture",
     "React/Vite frontend served by unprivileged nginx. nginx reverse-proxies /api to the backend "
     "Service (backend.bookstore.svc.cluster.local:3000). The Node.js/Express API connects to PostgreSQL "
     "through the Service DNS name postgres.bookstore.svc.cluster.local:5432 and stores data on a 1Gi PVC. "
     "The frontend is exposed with an nginx Ingress and a NodePort Service. Prometheus scrapes the backend "
     "endpoints, kubelet/cAdvisor and kube-state-metrics. Grafana visualises the data and evaluates the 5xx alert.",
     []),
    ("2. Q1 Part A: Docker containerization",
     "The backend image is a two-stage node:22-alpine build: production dependencies only, a non-root user, "
     "a HEALTHCHECK, and DATABASE_URL injected at runtime. The frontend image is a multi-stage build: "
     "Vite builds the bundle, which is then served by nginx-unprivileged on port 8080. BACKEND_URL is "
     "templated into nginx at start-up. Both images were tagged 1.0.0 and latest and pushed to Docker Hub.",
     [("q1-01-docker-images.png", "Built and tagged images, and the pushed manifest digest (docker buildx imagetools inspect)"),
      ("q1-01b-dockerhub-backend.png", "Docker Hub: ishika555/bookstore-backend"),
      ("q1-01c-dockerhub-frontend.png", "Docker Hub: ishika555/bookstore-frontend, tags latest and 1.0.0")]),
    ("3. Q1 Part B: Kubernetes deployment",
     "kubectl apply -f k8s/ creates the following:\n"
     "- the bookstore Namespace;\n"
     "- ConfigMap bookstore-config (DB_HOST, DB_PORT, DB_NAME, PORT, BACKEND_URL);\n"
     "- Secret postgres-credentials;\n"
     "- PVC postgres-data;\n"
     "- Deployments for postgres, backend (2 replicas) and frontend (2 replicas);\n"
     "- ClusterIP Services backend and postgres, a NodePort Service frontend, and Ingress bookstore.\n"
     "Backend and frontend have CPU and memory requests and limits. The backend has startup, readiness "
     "and liveness probes on /health. DATABASE_URL is assembled from the ConfigMap and Secret values "
     "with Kubernetes dependent environment variables.",
     [("q1-02-pods-services.png", "kubectl get namespace/pods/svc/deploy -n bookstore: all Pods Running and Ready"),
      ("q1-03-pvc-config-secret-ingress.png", "PVC Bound, ConfigMap data, Secret, Ingress (class nginx) and the (optional) HPA"),
      ("q1-04-probes-resources.png", "Resource requests/limits, probes on /health, DATABASE_URL built from ConfigMap + Secret, Service endpoints")]),
    ("4. Q1 Verification: catalogue, demo order and persistence",
     "The catalogue loads through the Ingress (localhost:8081), and POST /api/orders returns HTTP 201. "
     "To test persistence, the PostgreSQL Pod was deleted. The Deployment recreated it on the same PVC, "
     "and the order count and last order ID were unchanged (89 before, 89 after).",
     [("q1-05-api-tests.png", "curl through the Ingress: /health, /api/books, and POST /api/orders returning 201 Created"),
      ("q1-07-frontend-catalogue.png", "React frontend at http://localhost:8081 showing the book catalogue"),
      ("q1-08-frontend-order-success.png", "Placing a demo order from the UI: \"Demo order accepted, ORD-..., HTTP 201\""),
      ("q1-09-frontend-book-details.png", "Book details view"),
      ("q1-06-pvc-persistence.png", "Persistence test: data survives deleting and recreating the PostgreSQL Pod")]),
    ("5. Q2 Part A: metrics endpoint and Prometheus",
     "The backend is instrumented with prom-client. It exposes http_requests_total{method,route,status_code}, "
     "a latency histogram, bookstore_orders_total, and the default process metrics (CPU, memory, heap). "
     "prometheus/prometheus.yml discovers the endpoints of Service backend in namespace bookstore. "
     "Both backend Pods are UP. Container CPU comes from kubelet/cAdvisor, and Pod readiness comes "
     "from kube-state-metrics.",
     [("q2-01-backend-metrics-endpoint.png", "GET /metrics on a backend Pod, plus the monitoring namespace"),
      ("q2-02-prometheus-targets-up.png", "Prometheus target health: bookstore-backend 2/2 UP and kube-state-metrics UP")]),
    ("6. Q2 Part A: PromQL queries",
     "Query 1, sum(rate(http_requests_total[5m])): the per-second request rate across all backend Pods, "
     "averaged over 5 minutes (about 1.5 req/s). rate() also handles counter resets.\n"
     "Query 2, sum by (status_code) (http_requests_total): cumulative requests per status code "
     "(200: 575, 201: 70, 404: 20, 304: 2), showing the success/error mix. It is a raw counter, "
     "so it drops when a Pod restarts.\n"
     "Query 3, sum(rate(container_cpu_usage_seconds_total{namespace=\"bookstore\", container!=\"\", container!=\"POD\"}[5m])): "
     "CPU cores used by all real containers in the namespace (about 0.1 cores). It excludes the pod-level "
     "cgroup and the pause container to avoid double counting.",
     [("q2-03a-promql-all-queries-table-1.png", "Queries 1 and 2: table results"),
      ("q2-03a-promql-all-queries-table-2.png", "Queries 2 and 3: table results"),
      ("q2-03b-promql-q1-request-rate-graph.png", "Query 1 graph: request rate over 30 minutes"),
      ("q2-04-promql-q2-by-status-code-graph.png", "Query 2 graph: requests by status code"),
      ("q2-05-promql-q3-cpu-graph.png", "Query 3 graph: CPU usage of bookstore containers")]),
    ("7. Q2 Part B: Grafana dashboard \"Online Bookstore Monitoring\"",
     "The Prometheus datasource, the dashboard and the alert rule are all provisioned from files "
     "(ConfigMaps). The panels are:\n"
     "- HTTP request rate over time;\n"
     "- HTTP requests by status code (rate) and total requests grouped by status code;\n"
     "- backend CPU usage per Pod;\n"
     "- backend Pod readiness and Deployment availability (kube-state-metrics);\n"
     "- stat panels (targets UP, req/s, 5xx %, orders), memory, and p95 latency.\n"
     "The dashboard JSON export is grafana/online-bookstore-dashboard.export.json.",
     [("q2-06a-grafana-dashboard-top.png", "Dashboard: headline stats, request rate and status-code panels"),
      ("q2-06b-grafana-dashboard-full.png", "Dashboard: all panels including CPU, readiness, availability, memory, latency")]),
    ("8. Q2 Part C: alert rule and demonstration",
     "Rule \"Bookstore backend HTTP 5xx error rate above 5%\" is evaluated every 1m with a pending period of 2m. "
     "A is the 5xx percentage: sum(rate(5xx[5m])) / clamp_min(sum(rate(all[5m])), 0.001) * 100. "
     "B is the request rate. The condition is ($A > 5) && ($B > 0.1).\n"
     "False alerts are avoided in four ways. The B > 0.1 req/s minimum-traffic guard ignores quiet "
     "periods. clamp_min prevents division by zero. noDataState is OK, so an idle system is not an "
     "incident. The 2-minute pending period ignores short spikes.\n"
     "Controlled test: with ENABLE_FAULT_INJECTION=true, scripts/traffic.sh fault sent HTTP 500/503 responses "
     "via /api/fault alongside normal traffic. The alert went Normal, then Pending at 12:14:50 (A = 5.0%), "
     "then Alerting at 12:16:51 (A = 12.4%), with the error rate peaking at 17.5%. "
     "After the fault traffic stopped, it returned to Normal at 12:30:50.",
     [("q2-07a-alert-rule-normal.png", "Alert rule provisioned, state Normal, evaluation every 1m"),
      ("q2-07b-alert-rule-query-conditions.png", "Alert queries A (error %), B (traffic) and condition C, state Normal"),
      ("q2-08a-alert-pending.png", "During fault injection: error rate 8.6%, state Pending"),
      ("q2-08b-alert-firing.png", "After 2 consecutive minutes above 5%: state Firing (15.2%)"),
      ("q2-08c-alert-state-history.png", "State history: Pending 12:14:50, then Alerting 12:16:51"),
      ("q2-08d-alert-resolved-history.png", "After fault traffic stopped: back to Normal at 12:30:50 (A = 0%, B = 1.76 req/s)"),
      ("q2-09-dashboard-during-5xx-incident.png", "Dashboard during the incident: 5xx rate 17.5%, with 500/503 visible")]),
    ("9. Final state and notes",
     "The node in this lab is a single kind node with 4 CPUs and 3.7 GB RAM, shared with another project. "
     "kube-prometheus-stack overloaded the control plane, so it was replaced with plain Prometheus, "
     "kube-state-metrics and Grafana 12.1 manifests. The Pod restart counts and the graph gaps around "
     "11:48–11:55 come from that overload period, not from application failures. "
     "The full reproduction steps are in README.md.",
     [("q2-10-final-cluster-state.png", "Final state of the bookstore and monitoring namespaces")]),
    ("10. Submission: pull request",
     "The commits were pushed to branch ese-set-a-solution of the fork. A pull request was opened to the "
     "instructor repository: https://github.com/atindeRR/SSED-ESE-Set-A/pull/262 - its description has the "
     "name, roll number, deployment details, application URL and task summary.",
     [("q3-01-pull-request.png", "Pull request #262 from Ishika555:ese-set-a-solution into atindeRR:main")]),
]


URL_RE = re.compile(r"https?://[^\s,)]+[^\s,).]")


def add_linked_text(par, text, bold=False):
    """Append text to a paragraph, turning every http(s) URL into a clickable blue hyperlink."""
    pos = 0
    for m in URL_RE.finditer(text):
        if m.start() > pos:
            par.add_run(text[pos:m.start()]).bold = bold
        rid = par.part.relate_to(m.group(0), "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink", is_external=True)
        link = OxmlElement("w:hyperlink"); link.set(qn("r:id"), rid)
        run = OxmlElement("w:r"); rpr = OxmlElement("w:rPr")
        color = OxmlElement("w:color"); color.set(qn("w:val"), "0563C1"); rpr.append(color)
        u = OxmlElement("w:u"); u.set(qn("w:val"), "single"); rpr.append(u)
        run.append(rpr); t = OxmlElement("w:t"); t.text = m.group(0); run.append(t)
        link.append(run); par._p.append(link)
        pos = m.end()
    if pos < len(text):
        par.add_run(text[pos:]).bold = bold


def build_markdown():
    out = [f"# {TITLE}", "", "| | |", "|---|---|"]
    out += [f"| **{k}** | {v} |" for k, v in INFO]
    out.append("")
    for head, intro, shots in SECTIONS:
        out += [f"## {head}", "", intro.replace("\n", "\n\n"), ""]
        for f, cap in shots:
            out += [f"**{cap}**", "", f"![{cap}](screenshots/{f})", ""]
    (DOCS / "REPORT.md").write_text("\n".join(out), encoding="utf-8", newline="\n")


# Shorter submission copy: only the most important screenshot per requirement.
KEY = {
    "q1-01-docker-images.png", "q1-01b-dockerhub-backend.png", "q1-02-pods-services.png",
    "q1-03-pvc-config-secret-ingress.png", "q1-04-probes-resources.png", "q1-05-api-tests.png",
    "q1-07-frontend-catalogue.png", "q1-08-frontend-order-success.png", "q1-06-pvc-persistence.png",
    "q2-01-backend-metrics-endpoint.png", "q2-02-prometheus-targets-up.png",
    "q2-03a-promql-all-queries-table-1.png", "q2-03a-promql-all-queries-table-2.png",
    "q2-06b-grafana-dashboard-full.png", "q2-07b-alert-rule-query-conditions.png",
    "q2-08b-alert-firing.png", "q2-08c-alert-state-history.png", "q2-08d-alert-resolved-history.png",
    "q3-01-pull-request.png",
}
KEY_DOCX = DOCS / f"ESE-Set-A-Key-Screenshots-{NAME.replace(' ', '-')}-{REG}.docx"


def build_docx(out=DOCX, key_only=False):
    doc = Document()
    sec = doc.sections[0]
    sec.left_margin = sec.right_margin = Inches(0.7)
    sec.top_margin = sec.bottom_margin = Inches(0.7)
    st = doc.styles["Normal"]; st.font.name = "Calibri"; st.font.size = Pt(10.5)

    t = doc.add_paragraph(); t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = t.add_run(TITLE); r.bold = True; r.font.size = Pt(18); r.font.color.rgb = RGBColor(0x17, 0x25, 0x54)
    s = doc.add_paragraph(); s.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = s.add_run(f"{NAME}  ·  Registration No. {REG}"); r.font.size = Pt(13); r.bold = True

    tbl = doc.add_table(rows=0, cols=2); tbl.style = "Light Grid Accent 1"
    for k, v in INFO:
        row = tbl.add_row().cells
        row[0].text = k
        row[0].paragraphs[0].runs[0].bold = True
        add_linked_text(row[1].paragraphs[0], v)
        row[0].width = Inches(1.7); row[1].width = Inches(5.3)

    fig = 0
    for head, intro, shots in SECTIONS:
        doc.add_heading(head, level=1)
        for para in intro.split("\n"):
            if para.startswith("- "):
                add_linked_text(doc.add_paragraph(style="List Bullet"), para[2:])
            else:
                add_linked_text(doc.add_paragraph(), para)
        for f, cap in shots:
            if key_only and f not in KEY:
                continue
            fig += 1
            p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(str(DOCS / "screenshots" / f), width=Inches(6.9))
            c = doc.add_paragraph(); c.alignment = WD_ALIGN_PARAGRAPH.CENTER
            rr = c.add_run(f"Figure {fig}: {cap}"); rr.italic = True; rr.font.size = Pt(9)
    doc.save(out)
    return out


if __name__ == "__main__":
    build_markdown()
    print("wrote", DOCS / "REPORT.md", build_docx(), build_docx(KEY_DOCX, key_only=True))
