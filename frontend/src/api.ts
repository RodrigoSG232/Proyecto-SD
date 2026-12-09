export type Product = {
  id: string; title: string; description: string; price_cents: number; currency: string;
};
export type Order = {
  id: string; customer_name: string; status: string; currency: string;
  total_cents: number; created_at: string;
  items: { product_id: string; title: string; quantity: number; unit_price_cents: number }[];
};
const BASE = (import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000').replace(/\/$/, '');

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(`${BASE}${path}`, {
    ...options, signal: AbortSignal.timeout(20000),
    headers: { 'Content-Type': 'application/json', ...options?.headers },
  });
  const data = await response.json();
  if (!response.ok) {
    throw new Error(typeof data.detail === 'string' ? data.detail : 'Revisa los datos del pedido.');
  }
  return data as T;
}

export function money(cents: number, currency: string) {
  return new Intl.NumberFormat('es-PE', { style: 'currency', currency }).format(cents / 100);
}
