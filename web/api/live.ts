import { redis } from './_redis.ts';

interface FrameSalvo {
  recebido_ms?: number;
  [k: string]: unknown;
}

/**
 * Leitura pública. `stale` zera o frame para o front NUNCA mostrar "seguro"
 * com dado velho. O CDN junta vários celulares em ~1 consulta/s ao Redis.
 */
export async function GET(): Promise<Response> {
  try {
    const frame = (await redis.get<FrameSalvo>('live:frame')) ?? null;
    const alertasMap =
      (await redis.hgetall<Record<string, unknown>>('live:alertas')) ?? null;

    const alertas = Object.values(alertasMap ?? {})
      .map((v) => (typeof v === 'string' ? JSON.parse(v) : v))
      .filter((a): a is { t: number } => !!a && typeof (a as { t?: unknown }).t === 'number')
      .sort((a, b) => a.t - b.t);

    let idade_s: number | null = null;
    if (frame && typeof frame.recebido_ms === 'number') {
      idade_s = Math.max(0, (Date.now() - frame.recebido_ms) / 1000);
    }
    const stale = idade_s === null || idade_s >= 5.2;

    return new Response(
      JSON.stringify({
        ok: true,
        frame: stale ? null : frame,
        stale,
        idade_s,
        alertas,
      }),
      {
        headers: {
          'content-type': 'application/json; charset=utf-8',
          'cache-control': 'public, s-maxage=1, stale-while-revalidate=2',
          'access-control-allow-origin': '*',
        },
      },
    );
  } catch (e) {
    console.error('[vigia] live falhou', e);
    return new Response(
      JSON.stringify({
        ok: false,
        frame: null,
        stale: true,
        idade_s: null,
        alertas: [],
        erro: 'redis',
      }),
      {
        status: 503,
        headers: {
          'content-type': 'application/json; charset=utf-8',
          'cache-control': 'no-store',
        },
      },
    );
  }
}
