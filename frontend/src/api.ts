export type Product = {
  id_producto: string; nombre: string; descripcion: string | null; categoria: string | null;
  precio_actual: string; precio_sincronizado: string | null; moneda: string;
  version_precio: string; version_sincronizada: string; shopify_variant_id: string;
};
export type Operation = {
  id_operacion: string; id_producto: string; precio_objetivo: string; version: string;
  estado: string; cantidad_intentos: number; ultimo_error: string | null;
  proximo_reintento: string | null; created_at: string;
};
export type History = {
  id_historial: string; precio_anterior: string; precio_nuevo: string;
  version: string; motivo: string | null; fecha_cambio: string;
};
export type Attempt = {
  id_intento: string; numero_intento: number; resultado: string; codigo_respuesta: string | null;
  mensaje_error: string | null; duracion_ms: number | null; fecha_intento: string;
};
export type Pending = { id: string; body: string; key: string };
const BASE = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000').replace(/\/$/, '');

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${BASE}${path}`, {
      ...options, signal: AbortSignal.timeout(15000),
      headers: { 'Content-Type': 'application/json', ...options?.headers },
    });
  } catch { throw new ApiError('No se recibió respuesta. Puedes reintentar con la misma clave.', 0); }
  const data = await response.json();
  if (!response.ok) throw new ApiError(typeof data.detail === 'string' ? data.detail : 'Datos inválidos; revisa precio y versión.', response.status);
  return data as T;
}

export function readPending(): Pending | null {
  try {
    const value = JSON.parse(sessionStorage.getItem('chaski.pending-price') ?? 'null');
    return value && typeof value.id === 'string' && typeof value.body === 'string' && typeof value.key === 'string' ? value : null;
  } catch { return null; }
}
export function storePending(value: Pending | null) {
  if (value) sessionStorage.setItem('chaski.pending-price', JSON.stringify(value));
  else sessionStorage.removeItem('chaski.pending-price');
}
export function money(value: string | null, currency = 'PEN') {
  return value === null ? 'Sin confirmar' : new Intl.NumberFormat('es-PE', { style: 'currency', currency }).format(Number(value));
}
