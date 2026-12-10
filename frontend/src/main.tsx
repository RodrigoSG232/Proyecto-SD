import React, { useEffect, useRef, useState } from 'react';
import { createRoot } from 'react-dom/client';
import { api, ApiError, money, readPending, storePending, type Product, type Operation, type History, type Attempt, type Pending } from './api';
import './styles.css';

type Edit = { product: Product; price: string; reason: string };
type Remote = { id: string; nombre: string; price: string; currency: string };
const stateNames: Record<string, string> = {
  PENDIENTE: 'Pendiente', ENVIANDO: 'Enviando', SINCRONIZADO: 'Sincronizado',
  REINTENTO: 'Reintento', INCIERTO: 'Incierto', ERROR: 'Error', OBSOLETO: 'Obsoleto',
};

function App() {
  const [products, setProducts] = useState<Product[]>([]);
  const [operations, setOperations] = useState<Operation[]>([]);
  const [remote, setRemote] = useState<Remote[]>([]);
  const [mode, setMode] = useState('');
  const [connected, setConnected] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [edit, setEdit] = useState<Edit | null>(null);
  const [busy, setBusy] = useState(false);
  const [pending, setPending] = useState<Pending | null>(readPending);
  const [history, setHistory] = useState<{ name: string; rows: History[] } | null>(null);
  const [attempts, setAttempts] = useState<{ id: string; rows: Attempt[] } | null>(null);
  const [selectedFailure, setSelectedFailure] = useState('throttle');
  const inFlight = useRef(false);
  const synced = products.filter(p => p.version_precio === p.version_sincronizada).length;
  const unresolved = operations.filter(o => ['PENDIENTE', 'ENVIANDO', 'REINTENTO', 'INCIERTO'].includes(o.estado)).length;

  async function refresh(manual = false) {
    if (inFlight.current) return;
    inFlight.current = true;
    try {
      const [items, ops, health] = await Promise.all([
        api<Product[]>('/api/v1/productos'), api<Operation[]>('/api/v1/operaciones'),
        api<{ shopify_mode: string }>('/health'),
      ]);
      setProducts(items); setOperations(ops); setMode(health.shopify_mode); setConnected(true);
      if (health.shopify_mode === 'simulator') {
        try { setRemote(await api<Remote[]>('/api/v1/demo/storefront')); } catch { setRemote([]); }
      }
      if (manual) { setError(''); setNotice('Datos actualizados.'); }
    } catch (e) {
      setConnected(false);
      if (manual || loading) setError(e instanceof Error ? e.message : 'No se pudo conectar a la API.');
    } finally { setLoading(false); inFlight.current = false; }
  }
  useEffect(() => {
    void refresh();
    const interval = setInterval(() => { void refresh(); }, 2500);
    return () => clearInterval(interval);
  }, []);

  async function submit(change: Pending) {
    if (busy) return;
    setBusy(true); setError(''); setNotice(''); setPending(change); storePending(change);
    try {
      const result = await api<{ operacion: Operation; notificacion_grpc: string }>(
        `/api/v1/productos/${change.id}/precio`, {
          method: 'PUT', body: change.body, headers: { 'Idempotency-Key': change.key },
        });
      setPending(null); storePending(null); setEdit(null);
      setNotice(`Operación #${result.operacion.id_operacion} guardada. ${result.notificacion_grpc === 'pendiente' ? 'gRPC no respondió; el worker recuperará el cambio pendiente.' : 'Consulta su estado en la tabla de sincronización.'}`);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : 'No se pudo guardar el precio.');
      if (e instanceof ApiError && [404, 409, 422].includes(e.status)) {
        setPending(null); storePending(null); setEdit(null); await refresh();
      }
    } finally { setBusy(false); }
  }

  function save(event: React.FormEvent) {
    event.preventDefault();
    if (!edit || pending || busy) return;
    if (!/^(0|[1-9]\d{0,9})(\.\d{1,2})?$/.test(edit.price)) {
      setError('Escribe un precio desde 0 con un máximo de dos decimales y punto decimal.'); return;
    }
    void submit({ id: edit.product.id_producto, key: crypto.randomUUID(), body: JSON.stringify({
      precio_nuevo: edit.price, version_esperada: edit.product.version_precio,
      motivo: edit.reason.trim() || null,
    }) });
  }

  async function showHistory(product: Product) {
    try { setHistory({ name: product.nombre, rows: await api<History[]>(`/api/v1/productos/${product.id_producto}/historial`) }); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error al consultar historial.'); }
  }
  async function showAttempts(id: string) {
    try { setAttempts({ id, rows: await api<Attempt[]>(`/api/v1/operaciones/${id}/intentos`) }); }
    catch (e) { setError(e instanceof Error ? e.message : 'Error al consultar intentos.'); }
  }
  async function reconcile(id: string) {
    setBusy(true);
    try {
      await api(`/api/v1/operaciones/${id}/reconciliar`, { method: 'POST' });
      setNotice('Se solicitó verificar el precio remoto. No se reenvía la escritura incierta.'); await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo solicitar reconciliación.'); }
    finally { setBusy(false); }
  }
  async function injectFailure() {
    setBusy(true);
    try {
      await api('/api/v1/demo/fallo', { method: 'POST', body: JSON.stringify({ modo: selectedFailure, demora_segundos: 6, veces: 1 }) });
      setNotice('Fallo preparado para la siguiente mutación al simulador. Ahora cambia un precio.');
    } catch (e) { setError(e instanceof Error ? e.message : 'No se pudo configurar el simulador.'); }
    finally { setBusy(false); }
  }

  return <>
    <header><a className="brand" href="#">CHASKI<span>FOOD</span><i>↗</i></a><div className="connection"><span className={connected ? 'dot online' : 'dot'} />{connected ? 'API conectada' : 'API sin conexión'}</div></header>
    <main>
      <section className="hero"><div><span className="eyebrow">CENTRO DE PRECIOS / SISTEMAS DISTRIBUIDOS</span><h1>Un precio.<br /><em>Todos conectados.</em></h1><p>Actualiza tu carta y sigue cada cambio hasta su confirmación en la tienda.</p></div><div className="flow" aria-label="Flujo de integración"><span>React</span><b>↓ REST</b><span>Catálogo y precios</span><b>↓ gRPC</b><span>Sincronización</span><b>↓ GraphQL</b><span>{mode === 'shopify' ? 'Shopify' : 'Tienda simulada'}</span></div></section>
      <div className="toolbar"><span className="mode">{mode === 'shopify' ? 'SHOPIFY REAL · LOS CAMBIOS MODIFICAN TU TIENDA' : 'SIMULADOR LOCAL · SIN CAMBIOS EN SHOPIFY REAL'}</span><button onClick={() => void refresh(true)}>↻ Actualizar</button></div>
      {error && <div className="message error" role="alert">{error}</div>}
      {notice && <div className="message success" role="status">{notice}</div>}
      {pending && <div className="message pending" role="status"><div><strong>Solicitud pendiente de confirmación</strong><p>Conservamos la clave para evitar duplicados, incluso si recargas esta pestaña.</p></div><button disabled={busy} onClick={() => void submit(pending)}>Reintentar la misma solicitud</button></div>}
      <section className="metrics" aria-label="Resumen"><article><span>PRODUCTOS CARGADOS</span><strong>{products.length}</strong></article><article><span>VERSIONES SINCRONIZADAS</span><strong>{synced}<small> / {products.length}</small></strong></article><article><span>OPERACIONES EN SEGUIMIENTO</span><strong>{unresolved}</strong></article></section>
      <section className="section"><div className="heading"><div><span className="eyebrow">CATÁLOGO</span><h2>Precios de tu carta</h2></div><small>Últimos 50 productos · actualización cada 2,5 s</small></div>
        {loading ? <p role="status">Cargando productos…</p> : !products.length ? <div className="empty"><h3>El catálogo está vacío</h3><p>Usa tus productos existentes o carga los productos DEMO con el comando indicado en README.</p></div> : <div className="table-wrap"><table><thead><tr><th>Producto</th><th>Precio local</th><th>Confirmado en destino</th><th>Versiones</th><th>Acciones</th></tr></thead><tbody>{products.map(p => <tr key={p.id_producto}><td><strong>{p.nombre}</strong><small>#{p.id_producto} · {p.categoria ?? 'Sin categoría'}</small></td><td className="price">{money(p.precio_actual, p.moneda)}</td><td>{money(p.precio_sincronizado, p.moneda)}</td><td><span className={`badge ${p.version_precio === p.version_sincronizada ? 'SINCRONIZADO' : 'PENDIENTE'}`}>Local {p.version_precio} / destino {p.version_sincronizada}</span></td><td><div className="actions"><button disabled={busy || !!pending} onClick={() => { setEdit({ product: p, price: p.precio_actual, reason: '' }); setError(''); }}>Editar precio</button><button className="quiet" onClick={() => void showHistory(p)}>Historial</button></div></td></tr>)}</tbody></table></div>}
      </section>
      {edit && <section className="editor"><div><span className="eyebrow">NUEVO CAMBIO</span><h2>{edit.product.nombre}</h2><p>Versión esperada: {edit.product.version_precio}. El servidor rechazará cambios concurrentes sobre esta versión.</p></div><form onSubmit={save}><label htmlFor="price">Nuevo precio ({edit.product.moneda})</label><input id="price" inputMode="decimal" value={edit.price} onChange={e => setEdit({ ...edit, price: e.target.value })} required autoFocus disabled={busy || !!pending} /><label htmlFor="reason">Motivo (opcional)</label><input id="reason" value={edit.reason} maxLength={1000} onChange={e => setEdit({ ...edit, reason: e.target.value })} disabled={busy || !!pending} /><div className="actions"><button className="primary" type="submit" disabled={busy || !!pending}>{busy ? 'Guardando…' : 'Guardar y sincronizar →'}</button><button type="button" onClick={() => setEdit(null)} disabled={busy}>Cerrar</button></div></form></section>}
      <section className="section"><div className="heading"><div><span className="eyebrow">CONSISTENCIA EVENTUAL</span><h2>Seguimiento de sincronización</h2></div><small>Últimas 50 operaciones</small></div>
        {!operations.length ? <p className="empty">Los cambios de precio aparecerán aquí con su estado e intentos.</p> : <div className="table-wrap"><table><thead><tr><th>Operación</th><th>Precio objetivo</th><th>Estado</th><th>Intentos</th><th>Detalle</th></tr></thead><tbody>{operations.map(o => <tr key={o.id_operacion}><td><strong>#{o.id_operacion}</strong><small>Producto {o.id_producto} · versión {o.version}</small></td><td>{o.precio_objetivo}</td><td><span className={`badge ${o.estado}`}>{stateNames[o.estado] ?? o.estado}</span></td><td>{o.cantidad_intentos}</td><td><p className="error-detail">{o.ultimo_error}</p><div className="actions"><button className="quiet" onClick={() => void showAttempts(o.id_operacion)}>Ver intentos</button>{o.estado === 'INCIERTO' && <button disabled={busy} onClick={() => void reconcile(o.id_operacion)}>Reconciliar</button>}</div></td></tr>)}</tbody></table></div>}
      </section>
      {history && <section className="detail"><div className="heading"><h2>Historial · {history.name}</h2><button onClick={() => setHistory(null)}>Cerrar</button></div>{history.rows.length ? <ul>{history.rows.map(h => <li key={h.id_historial}><strong>v{h.version}: {h.precio_anterior} → {h.precio_nuevo}</strong><span>{h.motivo ?? 'Sin motivo'} · {new Date(h.fecha_cambio).toLocaleString('es-PE')}</span></li>)}</ul> : <p>No hay cambios registrados.</p>}</section>}
      {attempts && <section className="detail"><div className="heading"><h2>Intentos · operación #{attempts.id}</h2><button onClick={() => setAttempts(null)}>Cerrar</button></div>{attempts.rows.length ? <ul>{attempts.rows.map(a => <li key={a.id_intento}><strong>Intento {a.numero_intento} · {a.resultado} · {a.codigo_respuesta ?? 'En curso'}</strong><span>{a.mensaje_error ?? 'Sin error'} · {a.duracion_ms ?? '—'} ms</span></li>)}</ul> : <p>El worker aún no inició un intento.</p>}</section>}
      {mode === 'simulator' && <section className="demo"><div><span className="eyebrow">LABORATORIO DE FALLOS</span><h2>Prueba la red, no la suerte.</h2><p>Prepara un fallo para la siguiente actualización y observa cómo cambia el estado.</p><div className="actions"><select aria-label="Fallo del simulador" value={selectedFailure} onChange={e => setSelectedFailure(e.target.value)}><option value="throttle">Límite de API (429)</option><option value="error503">Error temporal (503 sin efecto)</option><option value="timeout_after">Timeout después de aplicar</option><option value="slow">Petición lenta que termina después</option><option value="timeout_before">Timeout sin efecto (queda incierto)</option><option value="ok">Respuesta correcta</option></select><button disabled={busy} onClick={() => void injectFailure()}>Preparar fallo</button></div></div><div className="remote"><h3>Precios en la tienda simulada</h3>{remote.length ? remote.map(r => <p key={r.id}><span>{r.nombre}</span><strong>{money(r.price, r.currency)}</strong></p>) : <p>El simulador no responde o su catálogo está vacío.</p>}</div></section>}
    </main><footer><span className="brand">CHASKI<span>FOOD</span></span><p>Catálogo · Versiones · Idempotencia · Sincronización</p></footer>
  </>;
}

createRoot(document.getElementById('root')!).render(<React.StrictMode><App /></React.StrictMode>);
