import type { FrameView } from '../types.ts';

const COR = { r: '#ff4f4a', y: '#ffc531', g: '#38d68a', u: '#8a949e' } as const;

function rotulo(
  ctx: CanvasRenderingContext2D,
  s: string,
  x: number,
  y: number,
  dpr: number,
): void {
  ctx.font = `600 ${12 * dpr}px "IBM Plex Sans", system-ui, sans-serif`;
  ctx.lineWidth = 3 * dpr;
  ctx.strokeStyle = 'rgba(0,0,0,.82)';
  ctx.strokeText(s, x, y);
  ctx.fillStyle = '#eef3f7';
  ctx.fillText(s, x, y);
}

/** O ÚNICO desenhista de overlay: replay, nuvem e local passam por aqui. */
export function desenhar(
  ctx: CanvasRenderingContext2D,
  f: FrameView,
  tecnico: boolean,
): void {
  const { width: W, height: H } = ctx.canvas;
  ctx.clearRect(0, 0, W, H);
  if (f.semImagem || !f.w || !f.h) return;

  const sx = W / f.w;
  const sy = H / f.h;
  const dpr = W / (ctx.canvas.clientWidth || W);

  // amarela primeiro, vermelha por cima (ordem do plano)
  for (const l of ['y', 'r'] as const) {
    for (const z of f.zonas.filter((z) => z.l === l)) {
      for (const poly of z.poly) {
        if (poly.length < 3) continue;
        ctx.beginPath();
        poly.forEach(([x, y], i) =>
          i ? ctx.lineTo(x * sx, y * sy) : ctx.moveTo(x * sx, y * sy),
        );
        ctx.closePath();
        ctx.fillStyle =
          l === 'r' ? 'rgba(255,79,74,.28)' : 'rgba(255,197,49,.18)';
        ctx.fill();
        if (l === 'r') {
          ctx.strokeStyle = COR.r;
          ctx.lineWidth = 2 * dpr;
          ctx.stroke();
        }
      }
    }
  }

  if (f.carga) {
    const [a, b, c, d] = f.carga;
    ctx.strokeStyle = '#4fd1f5';
    ctx.lineWidth = 2 * dpr;
    ctx.strokeRect(a * sx, b * sy, (c - a) * sx, (d - b) * sy);
    if (tecnico) rotulo(ctx, 'carga', a * sx, b * sy - 6 * dpr, dpr);
  }

  if (f.gancho) {
    ctx.fillStyle = '#ff8a24';
    ctx.beginPath();
    ctx.arc(f.gancho[0] * sx, f.gancho[1] * sy, 5 * dpr, 0, Math.PI * 2);
    ctx.fill();
    ctx.strokeStyle = 'rgba(0,0,0,.55)';
    ctx.lineWidth = 1.5 * dpr;
    ctx.stroke();
    if (tecnico)
      rotulo(ctx, 'gancho', f.gancho[0] * sx + 8 * dpr, f.gancho[1] * sy + 4 * dpr, dpr);
  }

  for (const p of f.pessoas) {
    const [a, b, c, d] = p.bbox;
    ctx.strokeStyle = COR[p.nivel];
    ctx.lineWidth = 2 * dpr;
    ctx.strokeRect(a * sx, b * sy, (c - a) * sx, (d - b) * sy);

    // pé (ponto que decide a zona)
    ctx.fillStyle = COR[p.nivel];
    ctx.beginPath();
    ctx.arc(p.pe[0] * sx, p.pe[1] * sy, 2.2 * dpr, 0, Math.PI * 2);
    ctx.fill();

    const texto =
      p.nivel === 'u'
        ? 'não avaliada'
        : tecnico
          ? `ID ${p.id}`
          : null;
    if (texto) {
      const y = Math.max(12 * dpr, b * sy - 6 * dpr);
      rotulo(ctx, texto, a * sx, y, dpr);
    }
  }

  if (tecnico && f.sinais.length) {
    const txt = f.sinais.join(' · ');
    rotulo(ctx, txt, 10 * dpr, 18 * dpr, dpr);
  }
}

/** Ajusta o canvas ao tamanho CSS exibido × devicePixelRatio (limitado a 2). */
export function ajustarCanvas(
  canvas: HTMLCanvasElement,
  f: FrameView | null,
): void {
  const rect = canvas.getBoundingClientRect();
  if (rect.width < 2 || rect.height < 2) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.round(rect.width * dpr);
  const h = Math.round(rect.height * dpr);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  void f;
}
