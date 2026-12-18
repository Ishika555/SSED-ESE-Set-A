import express from 'express';
import cors from 'cors';
import pg from 'pg';
import client from 'prom-client';

// ---------------------------------------------------------------------------
// Configuration — everything comes from environment variables so the same image
// runs under docker-compose and Kubernetes (ConfigMap + Secret).
// ---------------------------------------------------------------------------
const port = Number(process.env.PORT || 3000);
const databaseUrl = process.env.DATABASE_URL;
const enableFaultInjection = process.env.ENABLE_FAULT_INJECTION === 'true';
if (!databaseUrl) {
  console.error('DATABASE_URL is not set');
  process.exit(1);
}

const app = express();
const pool = new pg.Pool({ connectionString: databaseUrl, max: 10 });
app.disable('x-powered-by');
app.use(cors());
app.use(express.json({ limit: '100kb' }));

// ---------------------------------------------------------------------------
// Prometheus instrumentation
//   * default process metrics (CPU, memory, event loop, GC, fds)
//   * http_requests_total{method,route,status_code}
//   * http_request_duration_seconds histogram
// ---------------------------------------------------------------------------
const register = client.register;
register.setDefaultLabels({ app: 'bookstore-backend' });
client.collectDefaultMetrics({ register });

const httpRequests = new client.Counter({
  name: 'http_requests_total',
  help: 'Total HTTP requests',
  labelNames: ['method', 'route', 'status_code']
});
const httpDuration = new client.Histogram({
  name: 'http_request_duration_seconds',
  help: 'HTTP request latency in seconds',
  labelNames: ['method', 'route', 'status_code'],
  buckets: [0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5]
});
const ordersPlaced = new client.Counter({
  name: 'bookstore_orders_total',
  help: 'Demo orders accepted by the API'
});

app.use((req, res, next) => {
  const end = httpDuration.startTimer();
  res.on('finish', () => {
    // Use the matched route template to keep label cardinality bounded.
    const route = req.route?.path ? (req.baseUrl || '') + req.route.path : 'unmatched';
    const labels = { method: req.method, route, status_code: String(res.statusCode) };
    httpRequests.inc(labels);
    end(labels);
  });
  next();
});

// ---------------------------------------------------------------------------
// Database bootstrap with retry (PostgreSQL may start after the API in K8s)
// ---------------------------------------------------------------------------
const sleep = ms => new Promise(r => setTimeout(r, ms));

async function initDb(retries = 30) {
  for (let attempt = 1; ; attempt++) {
    try {
      await pool.query(`CREATE TABLE IF NOT EXISTS books (
        id SERIAL PRIMARY KEY, title TEXT NOT NULL, author TEXT NOT NULL,
        price NUMERIC(10,2) NOT NULL DEFAULT 0, created_at TIMESTAMPTZ DEFAULT NOW()
      )`);
      await pool.query(`CREATE TABLE IF NOT EXISTS orders (
        id SERIAL PRIMARY KEY, order_ref TEXT NOT NULL UNIQUE,
        book_ids INTEGER[] NOT NULL, created_at TIMESTAMPTZ DEFAULT NOW()
      )`);
      const count = await pool.query('SELECT COUNT(*) FROM books');
      if (Number(count.rows[0].count) === 0) {
        await pool.query(`INSERT INTO books(title,author,price) VALUES
          ('The Kubernetes Book','Nigel Poulton',29.99),
          ('Designing Data-Intensive Applications','Martin Kleppmann',45.00),
          ('Site Reliability Engineering','Betsy Beyer et al.',39.50),
          ('Prometheus: Up & Running','Julien Pivotto',34.99)`);
      }
      return;
    } catch (err) {
      if (attempt >= retries) throw err;
      console.warn(`Database not ready (attempt ${attempt}/${retries}): ${err.message}`);
      await sleep(2000);
    }
  }
}

// Readiness: API can reach the database (used by the readinessProbe).
app.get('/health', async (_req, res) => {
  try {
    await pool.query('SELECT 1');
    res.json({ status: 'ok', database: 'up' });
  } catch {
    res.status(503).json({ status: 'degraded', database: 'down' });
  }
});
// Liveness: the Node process is serving requests (no DB dependency).
app.get('/health/live', (_req, res) => res.json({ status: 'ok' }));

app.get('/api/books', async (_req, res, next) => {
  try { res.json((await pool.query('SELECT * FROM books ORDER BY id')).rows); }
  catch (e) { next(e); }
});
app.get('/api/books/:id', async (req, res, next) => {
  try {
    const id = Number(req.params.id);
    if (!Number.isInteger(id)) return res.status(400).json({ error: 'invalid id' });
    const r = await pool.query('SELECT * FROM books WHERE id=$1', [id]);
    if (!r.rows.length) return res.status(404).json({ error: 'not found' });
    res.json(r.rows[0]);
  } catch (e) { next(e); }
});
app.post('/api/books', async (req, res, next) => {
  try {
    const { title, author, price = 0 } = req.body;
    if (!title || !author) return res.status(400).json({ error: 'title and author are required' });
    const result = await pool.query(
      'INSERT INTO books(title,author,price) VALUES($1,$2,$3) RETURNING *', [title, author, price]);
    res.status(201).json(result.rows[0]);
  } catch (e) { next(e); }
});

app.post('/api/orders', async (req, res, next) => {
  try {
    const bookIds = Array.isArray(req.body?.bookIds)
      ? req.body.bookIds.map(Number).filter(Number.isInteger) : [];
    if (!bookIds.length) return res.status(400).json({ error: 'bookIds must be a non-empty array' });
    const orderId = `ORD-${Date.now()}-${Math.floor(Math.random() * 1000)}`;
    await pool.query('INSERT INTO orders(order_ref, book_ids) VALUES($1,$2)', [orderId, bookIds]);
    ordersPlaced.inc();
    res.status(201).json({ message: 'Demo order accepted', bookIds, orderId });
  } catch (e) { next(e); }
});
app.get('/api/orders', async (_req, res, next) => {
  try { res.json((await pool.query('SELECT * FROM orders ORDER BY id DESC LIMIT 20')).rows); }
  catch (e) { next(e); }
});

// Controlled fault injection, used ONLY to demonstrate the 5xx alert rule.
// Returns 404 unless ENABLE_FAULT_INJECTION=true.
app.get('/api/fault', (req, res) => {
  if (!enableFaultInjection) return res.status(404).json({ error: 'fault injection disabled' });
  const code = Math.min(599, Math.max(500, Number(req.query.code) || 500));
  res.status(code).json({ error: 'Simulated server error', code });
});

app.get('/metrics', async (_req, res) => {
  res.set('Content-Type', register.contentType);
  res.end(await register.metrics());
});

app.use((err, _req, res, _next) => {
  console.error(err); res.status(500).json({ error: 'Internal server error' });
});

let server;
initDb()
  .then(() => { server = app.listen(port, '0.0.0.0', () => console.log(`Bookstore API on ${port}`)); })
  .catch(err => { console.error('Database initialization failed', err); process.exit(1); });

// Graceful shutdown so Kubernetes rolling updates do not drop in-flight requests.
for (const sig of ['SIGTERM', 'SIGINT']) {
  process.on(sig, () => {
    console.log(`${sig} received, shutting down`);
    (server ? new Promise(r => server.close(r)) : Promise.resolve())
      .then(() => pool.end())
      .finally(() => process.exit(0));
  });
}
