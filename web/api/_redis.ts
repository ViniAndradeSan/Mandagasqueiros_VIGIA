import { Redis } from '@upstash/redis';

const url =
  process.env.UPSTASH_REDIS_REST_URL ?? process.env.KV_REST_API_URL ?? '';
const token =
  process.env.UPSTASH_REDIS_REST_TOKEN ?? process.env.KV_REST_API_TOKEN ?? '';

if (!url || !token) {
  console.error('[vigia] Redis sem URL/token: configure UPSTASH_* ou KV_REST_API_*.');
}

export const redis = new Redis({ url, token });

/** Comparação em tempo constante para não vazar o token por timing. */
export function autorizado(req: Request): boolean {
  const esperado = `Bearer ${process.env.INGEST_TOKEN ?? ''}`;
  const recebido = req.headers.get('authorization') ?? '';
  if (!process.env.INGEST_TOKEN) return false;
  if (recebido.length !== esperado.length) return false;
  let d = 0;
  for (let i = 0; i < recebido.length; i++) {
    d |= recebido.charCodeAt(i) ^ esperado.charCodeAt(i);
  }
  return d === 0;
}
