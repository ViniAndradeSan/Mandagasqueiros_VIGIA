import type { HubCam, NivelRisco, TelemetryFrame } from '../types.ts';
import { carregarHub, ehLocal } from '../core/data.ts';
import { segmentoEm } from '../core/toFrameView.ts';
import { esc, selo } from './dom.ts';

interface EstadoCartao {
  tom: 'green' | 'yellow' | 'red' | 'grey';
  texto: string;
}

function estadoDoSegmento(seg: string): EstadoCartao {
  if (seg === 'red' || seg === 'intrusion_detected') {
    return { tom: 'red', texto: 'ALERTA' };
  }
  if (seg === 'yellow' || seg === 'warn') {
    return { tom: 'yellow', texto: 'AVISO' };
  }
  if (seg === 'indeterminate' || seg === 'unknown') {
    return { tom: 'grey', texto: 'NÃO AVALIADO' };
  }
  if (seg === 'apoiada') {
    return { tom: 'green', texto: 'CARGA APOIADA' };
  }
  return { tom: 'green', texto: 'MONITORANDO' };
}

function estadoDoNivel(nivel: NivelRisco | string | null | undefined): EstadoCartao {
  if (nivel === 'red') return { tom: 'red', texto: 'ALERTA' };
  if (nivel === 'yellow') return { tom: 'yellow', texto: 'AVISO' };
  if (nivel === 'green') return { tom: 'green', texto: 'MONITORANDO' };
  return { tom: 'grey', texto: 'SEM IMAGEM' };
}

function aplicarEstado(card: HTMLElement, est: EstadoCartao): void {
  const chip = card.querySelector<HTMLElement>('[data-role="estado"]');
  if (!chip) return;
  const ponto = chip.querySelector<HTMLElement>('.ponto');
  if (ponto) ponto.className = `ponto ${est.tom}`;
  const texto = chip.querySelector<HTMLElement>('[data-role="estado-txt"]');
  if (texto) texto.textContent = est.texto;
}

function cartaoCam(cam: HubCam): string {
  const tempo = cam.modo === 'replay' ? `${Math.round(cam.duracao_s)} s` : 'tempo real';
  const alertas =
    cam.modo === 'replay'
      ? `${cam.alertas_n} ${cam.alertas_n === 1 ? 'alerta' : 'alertas'}`
      : 'telemetria';
  const midia =
    cam.modo === 'replay' && cam.thumb
      ? `<video data-thumb src="${esc(cam.thumb)}" muted playsinline loop preload="metadata" aria-hidden="true"></video>`
      : `<div class="cam-placeholder"><span>TELEMETRIA AO VIVO<br />sem vídeo público</span></div>`;
  return `
    <a class="cam-card" href="#/cam/${esc(cam.id)}" data-cam="${esc(cam.id)}" data-ini="${cam.thumb_ini * 1000}" data-modo="${esc(cam.modo)}">
      <div class="cam-thumb">
        ${midia}
        <div class="cam-top">
          <span class="cam-estado" data-role="estado">
            <span class="ponto grey"></span>
            <span data-role="estado-txt">${cam.modo === 'replay' ? 'CARREGANDO' : 'CONECTANDO'}</span>
          </span>
          ${selo(cam.modo === 'ao_vivo' ? 'AO VIVO' : 'REPRODUÇÃO', cam.modo === 'ao_vivo' ? 'ao-vivo' : 'replay')}
        </div>
      </div>
      <div class="cam-info">
        <div>
          <h3>${esc(cam.nome)}</h3>
          <p>${esc(cam.local)}</p>
        </div>
        <div class="cam-meta">
          <strong>${esc(tempo)}</strong>
          ${esc(alertas)}
        </div>
      </div>
    </a>`;
}

function cartaoBancada(): string {
  return `
    <a class="cam-card" href="#/testes">
      <div class="cam-thumb">
        <div class="cam-placeholder">
          <span style="text-align:center;line-height:1.9">BANCADA<br />SIMULAÇÃO CONTROLADA<br />NÚMEROS REAIS</span>
        </div>
        <div class="cam-top">
          <span class="cam-estado"><span class="ponto grey"></span>MODO TÉCNICO</span>
          <span class="selo cinza"><i></i>TESTES</span>
        </div>
      </div>
      <div class="cam-info">
        <div>
          <h3>Testes e limites</h3>
          <p>O que foi medido — e o que não foi.</p>
        </div>
        <div class="cam-meta">
          <strong>6 critérios</strong>
          público
        </div>
      </div>
    </a>`;
}

export async function montarHub(raiz: HTMLElement): Promise<() => void> {
  const cams = await carregarHub();
  raiz.innerHTML = `
    <section class="hero shell">
      <div class="eyebrow">V.I.G.I.A. · demonstração</div>
      <h1>Segurança de içamento, <em>verificada a cada quadro.</em></h1>
      <p class="lead">
        Visão computacional estima a altura da carga, reconstrói o volume de risco em 3D
        e avisa quando alguém entra na zona de queda. <strong>Sem login, sem instalar nada.</strong>
      </p>
      <div class="legenda" aria-label="Legenda de estados">
        <span><i class="ponto green"></i>Monitorando</span>
        <span><i class="ponto yellow"></i>Aviso: faixa de atuação</span>
        <span><i class="ponto red"></i>Alerta: zona de risco</span>
        <span><i class="ponto grey"></i>Sem imagem / risco não avaliado</span>
      </div>
    </section>

    <section class="shell" aria-labelledby="titulo-cameras">
      <div class="secao-head">
        <h2 id="titulo-cameras">Câmeras</h2>
        <span>replay e ao vivo</span>
      </div>
      <div class="grid-cams">
        ${cams.map(cartaoCam).join('')}
        ${cams.length < 4 ? cartaoBancada() : ''}
      </div>
    </section>

    <section class="shell" aria-labelledby="titulo-como">
      <div class="secao-head">
        <h2 id="titulo-como">O que você está vendo</h2>
        <span>pipeline</span>
      </div>
      <div class="pipeline">
        <div class="pipe-step"><b>01</b><strong>Câmera</strong><small>Um ângulo fixo no pátio ou na mesa.</small></div>
        <div class="pipe-step"><b>02</b><strong>YOLO + rastreador</strong><small>Pessoas, carga e gancho com ID por quadro.</small></div>
        <div class="pipe-step"><b>03</b><strong>Homografia + 3D</strong><small>Altura da carga e raio de queda no chão.</small></div>
        <div class="pipe-step"><b>04</b><strong>Zonas e alerta</strong><small>Vermelho confirma intrusão; clipe é gravado.</small></div>
      </div>
    </section>
  `;

  const videos: HTMLVideoElement[] = [];
  const limpezas: (() => void)[] = [];
  const estados = new Map<string, string>();
  const cards = Array.from(raiz.querySelectorAll<HTMLElement>('.cam-card[data-cam]'));

  for (const card of cards) {
    const modo = card.dataset.modo;
    if (modo !== 'replay') continue;
    const v = card.querySelector<HTMLVideoElement>('video[data-thumb]');
    if (!v) continue;
    videos.push(v);
    const ini = Number(card.dataset.ini || 0);

    const atualizar = (): void => {
      const seg = segmentoEm(
        cams.find((c) => c.id === card.dataset.cam)?.linha_tempo ?? [],
        ini + v.currentTime * 1000,
      );
      const chave = `${card.dataset.cam}:${seg}`;
      if (estados.get(card.dataset.cam ?? '') === chave) return;
      estados.set(card.dataset.cam ?? '', chave);
      aplicarEstado(card, estadoDoSegmento(seg));
    };

    v.addEventListener('timeupdate', atualizar);
    v.addEventListener('loadedmetadata', atualizar);
    v.addEventListener('error', () => {
      v.remove();
      const box = card.querySelector('.cam-thumb');
      if (box) {
        const ph = document.createElement('div');
        ph.className = 'cam-placeholder';
        ph.innerHTML = '<span>MINIATURA INDISPONÍVEL</span>';
        box.prepend(ph);
      }
      aplicarEstado(card, { tom: 'grey', texto: 'SEM MINIATURA' });
    });
    limpezas.push(() => {
      v.removeEventListener('timeupdate', atualizar);
      v.pause();
    });
  }

  const io = new IntersectionObserver(
    (entradas) => {
      for (const e of entradas) {
        const v = e.target as HTMLVideoElement;
        if (document.hidden) continue;
        if (e.isIntersecting) void v.play().catch(() => {});
        else v.pause();
      }
    },
    { rootMargin: '180px' },
  );
  for (const v of videos) io.observe(v);
  limpezas.push(() => io.disconnect());

  const aoVisibilidade = (): void => {
    if (document.hidden) for (const v of videos) v.pause();
    else
      for (const v of videos) {
        const r = v.getBoundingClientRect();
        if (r.top < innerHeight + 180 && r.bottom > -180) void v.play().catch(() => {});
      }
  };
  document.addEventListener('visibilitychange', aoVisibilidade);
  limpezas.push(() => document.removeEventListener('visibilitychange', aoVisibilidade));

  // cartão ao vivo: sem vídeo público; consulta o estado da ponte
  for (const cam of cams.filter((c) => c.modo === 'ao_vivo')) {
    const card = raiz.querySelector<HTMLElement>(`.cam-card[data-cam="${CSS.escape(cam.id)}"]`);
    if (!card) continue;
    let emVoo = false;
    let vivo = true;

    const consultarCloud = async (): Promise<void> => {
      try {
        const r = await fetch('/api/live', {
          cache: 'no-store',
          signal: AbortSignal.timeout(2500),
        });
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const j = (await r.json()) as {
          stale: boolean;
          frame: { nivel: NivelRisco } | null;
        };
        if (j.stale || !j.frame) {
          aplicarEstado(card, { tom: 'grey', texto: 'SEM IMAGEM' });
        } else {
          aplicarEstado(card, estadoDoNivel(j.frame.nivel));
        }
      } catch {
        aplicarEstado(card, { tom: 'grey', texto: 'SEM IMAGEM' });
      }
    };

    const consultarLocal = async (): Promise<void> => {
      try {
        const rr = await fetch('/api/v1/runs', {
          cache: 'no-store',
          signal: AbortSignal.timeout(2000),
        });
        if (!rr.ok) throw new Error(`HTTP ${rr.status}`);
        const runs = (await rr.json()) as {
          run_id: string;
          camera_id: string;
          created_at: string;
          finished_at?: string | null;
        }[];
        const run = runs
          .filter((x) => x.camera_id === cam.camera_id && !x.finished_at)
          .sort((a, b) => b.created_at.localeCompare(a.created_at))[0];
        if (!run) {
          aplicarEstado(card, { tom: 'grey', texto: 'SEM IMAGEM' });
          return;
        }
        const [st, tl] = await Promise.all([
          fetch(`/api/v1/status?run_id=${run.run_id}`, {
            cache: 'no-store',
            signal: AbortSignal.timeout(1500),
          }),
          fetch(`/api/v1/telemetry/latest?run_id=${run.run_id}`, {
            cache: 'no-store',
            signal: AbortSignal.timeout(1500),
          }),
        ]);
        const s = st.ok
          ? ((await st.json()) as { state: string; telemetry_age_s: number | null })
          : null;
        if (
          !s ||
          s.state === 'finished' ||
          s.state === 'stale' ||
          s.state === 'waiting' ||
          (s.telemetry_age_s ?? 0) > 6
        ) {
          aplicarEstado(card, { tom: 'grey', texto: 'SEM IMAGEM' });
          return;
        }
        if (!tl.ok) {
          aplicarEstado(card, { tom: 'grey', texto: 'SEM IMAGEM' });
          return;
        }
        const t = (await tl.json()) as {
          telemetry: { frame: TelemetryFrame } | null;
          stale: boolean;
        };
        if (t.stale || !t.telemetry?.frame) {
          aplicarEstado(card, { tom: 'grey', texto: 'SEM IMAGEM' });
          return;
        }
        aplicarEstado(card, estadoDoNivel(t.telemetry.frame.risk.risk.level));
      } catch {
        aplicarEstado(card, { tom: 'grey', texto: 'SEM IMAGEM' });
      }
    };

    const consultar = async (): Promise<void> => {
      if (!vivo || emVoo) return;
      emVoo = true;
      try {
        if (ehLocal()) await consultarLocal();
        else await consultarCloud();
      } finally {
        emVoo = false;
      }
    };

    void consultar();
    const timer = window.setInterval(() => void consultar(), 2200);
    limpezas.push(() => {
      vivo = false;
      window.clearInterval(timer);
    });
  }

  return () => {
    for (const l of limpezas) l();
  };
}
