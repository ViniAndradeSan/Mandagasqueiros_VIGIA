import { put } from '@vercel/blob';
import { redis, autorizado } from './_redis.ts';

export async function POST(req: Request): Promise<Response> {
  if (!autorizado(req)) return new Response('forbidden', { status: 403 });

  const id = new URL(req.url).searchParams.get('id') ?? '';
  if (!/^live-[\w-]{1,64}$/.test(id)) return new Response('id inválido', { status: 400 });

  const data = await req.arrayBuffer();
  if (!data.byteLength) return new Response('corpo vazio', { status: 400 });
  if (data.byteLength > 1_500_000) return new Response('snapshot grande', { status: 413 });

  try {
    const blob = await put(`live/${id}.jpg`, data, {
      access: 'public',
      contentType: 'image/jpeg',
      addRandomSuffix: true,
    });

    const raw = await redis.get<Record<string, unknown>>('live:frame');
    if (raw) {
      await redis.set('live:frame', {
        ...raw,
        snapshot_url: blob.url,
        recebido_ms: Date.now(),
      }, { ex: 15 });
    }

    return Response.json({ ok: true, url: blob.url });
  } catch (e) {
    console.error('[vigia] snapshot falhou', e);
    return Response.json({ ok: false, erro: 'snapshot' }, { status: 503 });
  }
}

export function GET(): Response {
  return new Response('use POST', { status: 405, headers: { allow: 'POST' } });
}
