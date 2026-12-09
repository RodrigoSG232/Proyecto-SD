import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api, money, type Product, type Order } from './api';
import './styles.css';

function App() {
  const [products, setProducts] = useState<Product[]>([]);
  const [cart, setCart] = useState<Record<string, number>>({});
  const [name, setName] = useState('');
  const [mode, setMode] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [order, setOrder] = useState<Order | null>(null);
  const [lookup, setLookup] = useState('');
  const pending = useRef<{ body: string; key: string } | null>(null);
  const lines = products.filter(p => (cart[p.id] ?? 0) > 0);
  const total = lines.reduce((sum, p) => sum + p.price_cents * cart[p.id], 0);
  const currency = lines[0]?.currency ?? products[0]?.currency ?? 'PEN';

  async function load() {
    setLoading(true); setError('');
    try {
      const [items, health] = await Promise.all([
        api<Product[]>('/api/products'), api<{ catalog_mode: string }>('/health'),
      ]);
      setProducts(items); setMode(health.catalog_mode);
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo cargar el catálogo.'); }
    finally { setLoading(false); }
  }
  useEffect(() => { void load(); }, []);

  function change(product: Product, amount: number) {
    if (busy) return;
    if (amount > 0 && lines.some(p => p.currency !== product.currency)) {
      setError('Elige productos de una sola moneda.'); return;
    }
    setCart(old => ({ ...old, [product.id]: Math.max(0, Math.min(99, (old[product.id] ?? 0) + amount)) }));
  }

  async function checkout(event: React.FormEvent) {
    event.preventDefault();
    if (!lines.length || busy) return;
    setBusy(true); setError('');
    const body = JSON.stringify({ customer_name: name.trim(), items: lines.map(p => ({
      product_id: p.id, quantity: cart[p.id],
    })) });
    if (pending.current?.body !== body) pending.current = { body, key: crypto.randomUUID() };
    try {
      const result = await api<Order>('/api/orders', {
        method: 'POST', body, headers: { 'Idempotency-Key': pending.current.key },
      });
      setOrder(result); setLookup(result.id); setCart({}); pending.current = null;
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo enviar el pedido.'); }
    finally { setBusy(false); }
  }

  async function findOrder(event: React.FormEvent) {
    event.preventDefault(); setBusy(true); setError('');
    try { setOrder(await api<Order>(`/api/orders/${encodeURIComponent(lookup.trim())}`)); }
    catch (e) { setError(e instanceof Error ? e.message : 'Pedido no encontrado.'); }
    finally { setBusy(false); }
  }

  return <>
    <header><a className="brand" href="#">CHASKI<span>FOOD</span><i>↗</i></a>
      <span className="tag">Sabor que conecta</span></header>
    <main>
      <section className="hero"><div>
        <span className="eyebrow">DE NUESTRA COCINA A TU MESA</span>
        <h1>Un antojo.<br /><em>Mucho Perú.</em></h1>
        <p>Elige tus favoritos y envía tu pedido. Nosotros conectamos el resto.</p>
        <a className="hero-link" href="#menu">Explora la carta <span>↓</span></a>
      </div><div className="hero-art" aria-hidden="true"><div className="plate">✳</div>
        <span className="seal">HECHO CON<br />CORAZÓN<br />PERUANO</span></div></section>
      <div className="notice">Proyecto académico · {mode === 'demo' ? 'Catálogo de demostración' : mode === 'shopify' ? 'Catálogo conectado a Shopify' : 'Conectando catálogo'} · Pedidos locales sin pago</div>
      {error && <div className="error" role="alert">{error}</div>}
      <div className="layout"><section id="menu">
        <div className="section-heading"><h2>La carta</h2><span>{products.length} favoritos</span></div>
        {loading ? <p role="status">Cargando sabores…</p> : products.length === 0 ?
          <div className="empty"><p>No hay productos disponibles.</p><button onClick={() => void load()}>Volver a cargar</button></div> :
          <div className="products">{products.map((p, i) => <article className="product" key={p.id}>
            <div className={`food-art food-${i % 4}`} aria-hidden="true"><span>{['✳', '◒', '❋', '◍'][i % 4]}</span><small>CHASKI / {String(i + 1).padStart(2, '0')}</small></div>
            <div className="product-info"><h3>{p.title}</h3><p>{p.description || 'Un favorito de nuestra carta.'}</p>
              <div className="product-bottom"><strong>{money(p.price_cents, p.currency)}</strong>
                <button disabled={busy || (cart[p.id] ?? 0) >= 99} onClick={() => change(p, 1)} aria-label={`Agregar ${p.title}`}>+ Agregar</button></div>
            </div></article>)}</div>}
      </section><aside>
        <form className="cart" onSubmit={checkout}><span className="eyebrow">TU PRÓXIMO ANTOJO</span><h2>Tu pedido <span>↗</span></h2>
          {!lines.length ? <p className="empty">Tu mesa está lista.<br />Agrega algo rico para comenzar.</p> :
            <ul>{lines.map(p => <li key={p.id}><div><strong>{p.title}</strong><small>{money(p.price_cents * cart[p.id], p.currency)}</small></div>
              <div className="quantity"><button type="button" disabled={busy} onClick={() => change(p, -1)} aria-label={`Quitar una unidad de ${p.title}`}>−</button>
                <span>{cart[p.id]}</span><button type="button" disabled={busy || cart[p.id] >= 99} onClick={() => change(p, 1)} aria-label={`Agregar una unidad de ${p.title}`}>+</button></div></li>)}</ul>}
          <div className="total"><span>Total</span><strong>{money(total, currency)}</strong></div>
          <label htmlFor="name">¿A nombre de quién?</label><input id="name" value={name} onChange={e => setName(e.target.value)} maxLength={100} placeholder="Tu nombre" required disabled={busy} />
          <button className="primary" type="submit" disabled={!lines.length || !name.trim() || busy}>{busy ? 'Conectando…' : 'Confirmar pedido →'}</button>
          <small className="hint">El importe final se valida con el catálogo al confirmar.</small>
        </form>
        <form className="lookup" onSubmit={findOrder}><h3>Consulta tu pedido</h3><label htmlFor="lookup">Código de pedido</label><input id="lookup" value={lookup} onChange={e => setLookup(e.target.value)} placeholder="Pega el código UUID" required />
          <button type="submit" disabled={busy}>Consultar estado</button></form>
      </aside></div>
      {order && <section className="receipt" aria-live="polite"><span className="eyebrow">PEDIDO RECIBIDO</span><h2>¡Gracias, {order.customer_name}!</h2>
        <p>Estado: {order.status === 'received' ? 'Recibido' : order.status}. Total: <strong>{money(order.total_cents, order.currency)}</strong>.</p>
        <ul>{order.items.map(i => <li key={i.product_id}>{i.quantity} × {i.title}</li>)}</ul>
        <p>Guarda tu código: <code>{order.id}</code></p><small>Esta demostración registra pedidos; no cobra ni coordina entregas.</small></section>}
    </main><footer><span className="brand">CHASKI<span>FOOD</span></span><p>Sistemas Distribuidos · Sabores peruanos, sistemas conectados.</p></footer>
  </>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
