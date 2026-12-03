import { redis, autorizado } from './_redis.ts';

interface CorpoIngest {
  run_id?: unknown;
  cam?: unknown;
  frame?: Record<string, unknown> | null;
  snapshot_url?: unknown;
  alertas?: unknown;
}

/**
 * Escrita pública somente com Bearer INGEST_TOKEN. A ponte roda no PC da mesa
 * e empurra o FrameView já compacto; o Redis expira sozinho se a ponte cair.
 */
export async function POST(req: Request): Promise<Response> {
  if (!autorizado(req)) return new Response('forbidden', { status: 403 });

  const raw = await req.text();
  if (raw.length > 60_000) return new Response('payload grande', { status: 413 });

  let b: CorpoIngest;
  try {
    b = JSON.parse(raw) as CorpoIngest;
  } catch {
    return new Response('json inválido', { status: 400 });
  }
  if (!b || typeof b !== 'object') {
    return new Response('json inválido', { status: 400 });
  }

  const agora = Date.now();
  const runId = typeof b.run_id === 'string' ? b.run_id.slice(0, 80) : null;
  const cam = typeof b.cam === 'string' ? b.cam.slice(0, 80) : null;

  try {
    if (b.frame && typeof b.frame === 'object') {
      const snapshotUrl =
        typeof b.snapshot_url === 'string'
          ? b.snapshot_url
          : typeof (b.frame as { snapshot_url?: unknown }).snapshot_url === 'string'
          ? (b.frame as { snapshot_url: string }).snapshot_url
          : null;
      await redis.set(
        'live:frame',
        {
          ...b.frame,
          recebido_ms: agora,
          run_id: runId,
          cam,
          ...(snapshotUrl ? { snapshot_url: snapshotUrl } : {}),
        },
        { ex: 15 },
      );
    }

    if (Array.isArray(b.alertas)) {
      const pares: Record<string, string> = {};
      for (const a of b.alertas.slice(0, 10)) {
        if (!a || typeof a !== 'object') continue;
        const id = String((a as { id?: unknown }).id ?? '').slice(0, 64);
        if (!id) continue;
        pares[id] = JSON.stringify(a);
      }
      if (Object.keys(pares).length) {
        await redis.hset('live:alertas', pares);
        await redis.expire('live:alertas', 6 * 3600);
      }
    }

    if (runId) await redis.set('live:run', runId, { ex: 6 * 3600 });
    return Response.json({ ok: true, recebido_ms: agora });
  } catch (e) {
    console.error('[vigia] ingest falhou', e);
    return Response.json({ ok: false, erro: 'redis' }, { status: 503 });
  }
}

export function GET(): Response {
  return new Response('use POST', { status: 405, headers: { allow: 'POST' } });
}
