import { put } from '@vercel/blob';
import { redis, autorizado } from './_redis.ts';

/**
 * Upload de clipe pelo PC da mesa (mesmo Bearer do ingest). O Blob é público
 * porque o jurado precisa abrir o MP4 no celular; o id é o event_id do alerta.
 */
export async function POST(req: Request): Promise<Response> {
  if (!autorizado(req)) return new Response('forbidden', { status: 403 });

  const id = new URL(req.url).searchParams.get('id') ?? '';
  if (!/^[\w-]{1,64}$/.test(id)) return new Response('id inválido', { status: 400 });

  const buf = await req.arrayBuffer();
  if (!buf.byteLength) return new Response('corpo vazio', { status: 400 });
  if (buf.byteLength > 4_000_000) return new Response('grande', { status: 413 });

  try {
    const blob = await put(`clipes/${id}.mp4`, buf, {
      access: 'public',
      contentType: 'video/mp4',
      addRandomSuffix: true,
    });

    const raw = await redis.hget<unknown>('live:alertas', id);
    if (raw) {
      const a = typeof raw === 'string' ? JSON.parse(raw) : raw;
      if (a && typeof a === 'object') {
        (a as { clip?: string }).clip = blob.url;
        await redis.hset('live:alertas', { [id]: JSON.stringify(a) });
      }
    }
    return Response.json({ ok: true, url: blob.url });
  } catch (e) {
    console.error('[vigia] clip falhou', e);
    return Response.json({ ok: false, erro: 'upload' }, { status: 503 });
  }
}

export function GET(): Response {
  return new Response('use POST', { status: 405, headers: { allow: 'POST' } });
}
