import type {
  CamData,
  FrameData,
  FrameView,
  Nivel,
  TelemetryFrame,
} from '../types.ts';

export function dentro(pt: [number, number], polys: [number, number][][]): boolean {
  const [x, y] = pt;
  for (const poly of polys) {
    let ok = false;
    const n = poly.length;
    for (let i = 0; i < n; i++) {
      const [x1, y1] = poly[i];
      const [x2, y2] = poly[(i + 1) % n];
      if (
        y1 > y !== y2 > y &&
        x < ((x2 - x1) * (y - y1)) / (y2 - y1 || 1e-9) + x1
      ) {
        ok = !ok;
      }
    }
    if (ok) return true;
  }
  return false;
}

export function frameParaView(f: FrameData, w: number, h: number): FrameView {
  return {
    t: f.t,
    w,
    h,
    pessoas: f.p.map(([id, x1, y1, x2, y2, fx, fy, nivel]) => ({
      id,
      bbox: [x1, y1, x2, y2],
      pe: [fx, fy],
      nivel,
    })),
    zonas: f.z.map((z) => ({ l: z.l, poly: z.poly })),
    carga: f.L,
    gancho: f.H,
    estado: f.st,
    nivel: f.lv,
    sinais: f.sg,
    tec: f.d,
    fov: {},
    semImagem: false,
  };
}

/** Converte o frame da API local (telemetria crua) para o que o overlay desenha. */
export function telemetriaParaView(
  fr: TelemetryFrame,
  w: number,
  h: number,
): FrameView {
  const risco = fr.risk.risk;
  const naoAvaliadas = new Set(fr.risk.unassessed_person_ids ?? []);
  const vermelhas =
    risco.level === 'red' ? new Set(risco.person_ids ?? []) : new Set<number>();

  const zonas = (fr.risk.zones ?? []).map((z) => ({
    l: z.level === 'red' ? ('r' as const) : ('y' as const),
    poly: z.polygon,
  }));
  const amarelas = zonas.filter((z) => z.l === 'y').flatMap((z) => z.poly);

  const pessoas = (fr.vision.people ?? []).map((p) => {
    let nivel: Nivel;
    if (naoAvaliadas.has(p.id)) nivel = 'u';
    else if (vermelhas.has(p.id)) nivel = 'r';
    else if (dentro(p.foot_point, amarelas)) nivel = 'y';
    else nivel = 'g';
    return { id: p.id, bbox: p.bbox, pe: p.foot_point, nivel };
  });

  const load = fr.vision.load;
  const hook = fr.vision.hook;

  return {
    t: fr.timestamp_ms,
    w,
    h,
    pessoas,
    zonas,
    carga: load?.status === 'tracking' ? load.bbox : null,
    gancho:
      hook?.status === 'tracking' && hook.point ? hook.point : null,
    estado: risco.status,
    nivel: risco.level,
    sinais: fr.risk.signals ?? [],
    tec: {
      z: fr.depth?.final_m ?? null,
      zp: fr.depth?.prumo_m ?? null,
      zg: fr.depth?.gancho_m ?? null,
      src: fr.depth?.fonte_altura ?? null,
      S: fr.depth?.S_gancho_m ?? null,
      m: fr.margem_conservadora_m ?? null,
    },
    fov: fr.fov ?? {},
    semImagem: false,
  };
}

export function segmentoEm(
  linha: [number, number, string][],
  tms: number,
): string {
  for (const [ini, fim, estado] of linha) {
    if (tms >= ini && tms < fim) return estado;
  }
  return linha.length ? linha[linha.length - 1][2] : 'ok';
}

/** Busca binaria: ultimo frame com t <= tms (nunca interpola). */
export function acharFrame(frames: { t: number }[], tms: number): number {
  let lo = 0;
  let hi = frames.length - 1;
  let r = 0;
  while (lo <= hi) {
    const m = (lo + hi) >> 1;
    if (frames[m].t <= tms) {
      r = m;
      lo = m + 1;
    } else {
      hi = m - 1;
    }
  }
  return r;
}

export function dadosDaCamera(d: CamData): {
  w: number;
  h: number;
  startAt: number;
  duracao: number;
} {
  return {
    w: d.meta.w,
    h: d.meta.h,
    startAt: 0,
    duracao: d.meta.duracao_s,
  };
}
