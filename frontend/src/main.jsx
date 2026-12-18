import React, { useEffect, useState } from 'react';
import { createRoot } from 'react-dom/client';
import './style.css';

// Same-origin by default: nginx (in the frontend container) proxies /api to the
// backend Service, so the browser never needs to know the backend address.
const API = import.meta.env.VITE_API_URL || '';

function App() {
  const [books, setBooks] = useState([]);
  const [selected, setSelected] = useState(null);
  const [message, setMessage] = useState('Loading catalogue...');
  const [toast, setToast] = useState(null);

  async function load() {
    try {
      const r = await fetch(`${API}/api/books`);
      if (!r.ok) throw new Error('API unavailable');
      setBooks(await r.json()); setMessage('');
    } catch { setMessage('Could not load books. Check that the backend is running.'); }
  }
  useEffect(() => { load(); }, []);

  async function order(book) {
    try {
      const r = await fetch(`${API}/api/orders`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ bookIds: [book.id] })
      });
      const data = await r.json();
      if (!r.ok) throw new Error(data.error || 'Order failed');
      setToast({ ok: true, text: `${data.message} — ${data.orderId} (HTTP ${r.status})` });
    } catch (e) { setToast({ ok: false, text: e.message }); }
  }

  return <main>
    <header><h1>Campus Bookstore</h1><p>Browse the catalogue, view details and place demo orders</p></header>
    {toast && <div className={`toast ${toast.ok ? 'ok' : 'err'}`} role="status">{toast.text}</div>}
    {message && <p>{message}</p>}
    <section className="grid">{books.map(b =>
      <article key={b.id}>
        <h2>{b.title}</h2><p>by {b.author}</p>
        <strong>${Number(b.price).toFixed(2)}</strong>
        <div className="actions">
          <button className="ghost" onClick={() => setSelected(b)}>View details</button>
          <button onClick={() => order(b)}>Place demo order</button>
        </div>
      </article>)}
    </section>
    {selected && <aside className="details">
      <h3>Book details</h3>
      <dl>
        <dt>ID</dt><dd>{selected.id}</dd>
        <dt>Title</dt><dd>{selected.title}</dd>
        <dt>Author</dt><dd>{selected.author}</dd>
        <dt>Price</dt><dd>${Number(selected.price).toFixed(2)}</dd>
        <dt>Added</dt><dd>{new Date(selected.created_at).toLocaleString()}</dd>
      </dl>
      <button className="ghost" onClick={() => setSelected(null)}>Close</button>
    </aside>}
    <footer>React frontend · Node API · PostgreSQL · Kubernetes</footer>
  </main>;
}
createRoot(document.getElementById('root')).render(<App />);
