import type { CamData, CamMeta, HubCam, Manifest } from '../types.ts';

const cache = new Map<string, Promise<unknown>>();

function url(path: string): string {
  return path.startsWith('/') ? path : `/${path}`;
}

async function json<T>(path: string, semCache = false): Promise<T> {
  if (!semCache && cache.has(path)) return cache.get(path) as Promise<T>;
  const p = fetch(url(path), { cache: semCache ? 'no-store' : 'no-cache' }).then(
    async (r) => {
      if (!r.ok) throw new Error(`HTTP ${r.status} em ${path}`);
      return (await r.json()) as T;
    },
  );
  if (!semCache) cache.set(path, p);
  return p;
}

export function ehLocal(): boolean {
  return (
    location.protocol === 'http:' &&
    /^(localhost|127\.0\.0\.1|\[::1\])$/.test(location.hostname)
  );
}

export function carregarManifest(): Promise<Manifest> {
  return json<Manifest>('data/manifest.json');
}

export function carregarCamera(cam: CamMeta): Promise<CamData> {
  if (!cam.dados) return Promise.reject(new Error(`câmera ${cam.id} sem dados`));
  return json<CamData>(cam.dados);
}

export function carregarPorId(id: string): Promise<{ cam: CamMeta; dados: CamData }> {
  return carregarManifest().then(async (m) => {
    const cam = m.cameras.find((c) => c.id === id);
    if (!cam) throw new Error(`câmera ${id} não encontrada`);
    if (cam.modo === 'ao_vivo') {
      return { cam, dados: null as unknown as CamData };
    }
    return { cam, dados: await carregarCamera(cam) };
  });
}

export async function carregarHub(): Promise<HubCam[]> {
  try {
    const h = await json<{ cameras: HubCam[] }>('data/hub.json');
    if (h.cameras?.length) return h.cameras;
  } catch {
    /* fallback abaixo */
  }
  const m = await carregarManifest();
  const out: HubCam[] = [];
  for (const cam of m.cameras) {
    if (cam.modo === 'ao_vivo') {
      out.push({
        id: cam.id,
        nome: cam.nome,
        local: cam.local,
        modo: cam.modo,
        selo: cam.selo ?? 'AO VIVO',
        thumb: '',
        thumb_ini: 0,
        duracao_s: 0,
        linha_tempo: [],
        alertas_n: 0,
        camera_id: cam.camera_id,
        live_w: cam.live_w,
        live_h: cam.live_h,
      });
      continue;
    }
    const d = await carregarCamera(cam);
    out.push({
      id: cam.id,
      nome: cam.nome,
      local: cam.local,
      modo: cam.modo,
      selo: cam.selo ?? 'REPRODUÇÃO',
      thumb: d.meta.thumb,
      thumb_ini: d.meta.thumb_ini ?? 0,
      duracao_s: d.meta.duracao_s,
      linha_tempo: d.linha_tempo,
      alertas_n: d.alertas.length,
      dados: cam.dados,
    });
  }
  return out;
}

export interface ItemResultado {
  rotulo: string;
  valor: string;
  detalhe: string;
  aceito?: boolean;
}

export interface Resultados {
  gerado_em: string;
  itens: ItemResultado[];
}

export function carregarResultados(): Promise<Resultados> {
  return json<Resultados>('data/resultados.json');
}

export function limparCache(): void {
  cache.clear();
}
