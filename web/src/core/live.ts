import type { AlertaView, FrameView, LivePayload, TelemetryFrame } from '../types.ts';
import { telemetriaParaView } from './toFrameView.ts';

export interface LiveEventos {
  onFrame(
    view: FrameView | null,
    info: { idade_s: number | null; stale: boolean; erro?: string },
  ): void;
  onAlerts(alertas: AlertaView[], historico: boolean): void;
}

interface RunInfo {
  run_id: string;
  camera_id: string;
  created_at: string;
  finished_at?: string | null;
}

interface AlertRecord {
  event_id: string;
  received_at?: string;
  event: {
    timestamp_ms: number;
    person_ids: number[];
    level: string;
    signals?: string[];
    swing_radius_m?: number | null;
    assessment?: string | null;
    clip?: string | null;
  };
}

/** Público: /api/live na mesma origem (Vercel), polling de 500 ms. */
export class CloudLiveSource {
  private timer = 0;
  private vivo = true;
  private emVoo = false;
  private conectou = false;

  constructor(private eventos: LiveEventos) {}

  start(): void {
    this.passo();
    this.timer = window.setInterval(() => this.passo(), 500);
  }

  private async passo(): Promise<void> {
    if (!this.vivo || this.emVoo) return;
    this.emVoo = true;
    try {
      const r = await fetch('/api/live', {
        cache: 'no-store',
        signal: AbortSignal.timeout(2500),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const j = (await r.json()) as LivePayload;
      if (j.frame && !j.stale) {
        this.eventos.onFrame(
          { ...j.frame, idade_s: j.idade_s, semImagem: false },
          { idade_s: j.idade_s, stale: false },
        );
      } else {
        this.eventos.onFrame(null, {
          idade_s: j.idade_s,
          stale: true,
          erro: 'Sem quadro novo da mesa.',
        });
      }
      this.eventos.onAlerts(j.alertas ?? [], !this.conectou);
      this.conectou = true;
    } catch (e) {
      this.eventos.onFrame(null, {
        idade_s: null,
        stale: true,
        erro: e instanceof Error ? e.message : 'sem conexão',
      });
    } finally {
      this.emVoo = false;
    }
  }

  destroy(): void {
    this.vivo = false;
    window.clearInterval(this.timer);
  }
}

/**
 * Local (notebook da mesa): lê a API do motor por /api/v1 na MESMA origem.
 * O `vite preview` faz proxy para 127.0.0.1:8000 — a porta 8000 nunca é
 * exposta ao jurado e não há CORS.
 */
export class LocalLiveSource {
  private vivo = true;
  private run: RunInfo | null = null;
  private timerTel = 0;
  private timerLento = 0;
  private emVoo = false;
  private conectou = false;
  private ultimoFrame: FrameView | null = null;

  constructor(
    private cameraId: string,
    private w: number,
    private h: number,
    private eventos: LiveEventos,
  ) {}

  async start(): Promise<void> {
    await this.descobrir();
    this.timerTel = window.setInterval(() => void this.telemetria(), 200);
    this.timerLento = window.setInterval(() => void this.lento(), 1000);
    void this.lento();
  }

  private async descobrir(): Promise<void> {
    try {
      const r = await fetch('/api/v1/runs', {
        cache: 'no-store',
        signal: AbortSignal.timeout(2000),
      });
      if (!r.ok) throw new Error(`runs ${r.status}`);
      const runs = (await r.json()) as RunInfo[] | { runs?: RunInfo[] };
      const lista = Array.isArray(runs) ? runs : (runs.runs ?? []);
      const cand = lista.filter(
        (x) => x.camera_id === this.cameraId && !x.finished_at,
      );
      this.run =
        cand.sort((a, b) => b.created_at.localeCompare(a.created_at))[0] ?? null;
      if (!this.run) {
        this.eventos.onFrame(null, {
          idade_s: null,
          stale: true,
          erro: 'Aguardando o motor criar o run.',
        });
      }
    } catch {
      this.run = null;
      this.eventos.onFrame(null, {
        idade_s: null,
        stale: true,
        erro: 'API local não respondeu.',
      });
    }
  }

  private async telemetria(): Promise<void> {
    if (!this.vivo) return;
    if (!this.run) {
      if (this.emVoo) return;
      this.emVoo = true;
      await this.descobrir();
      this.emVoo = false;
      return;
    }
    if (this.emVoo) return;
    this.emVoo = true;
    try {
      const r = await fetch(
        `/api/v1/telemetry/latest?run_id=${this.run.run_id}`,
        { cache: 'no-store', signal: AbortSignal.timeout(1500) },
      );
      if (r.status === 404) {
        this.eventos.onFrame(null, {
          idade_s: null,
          stale: true,
          erro: 'Conectando ao run…',
        });
        return;
      }
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const lt = (await r.json()) as {
        telemetry: { frame: TelemetryFrame } | null;
        stale: boolean;
        run_finished: boolean;
      };
      if (lt.run_finished) {
        this.run = null;
        this.ultimoFrame = null;
        this.eventos.onFrame(null, { idade_s: null, stale: true });
        return;
      }
      if (lt.stale || !lt.telemetry?.frame) {
        this.eventos.onFrame(null, {
          idade_s: null,
          stale: true,
          erro: 'Sem quadro novo.',
        });
        return;
      }
      const view = telemetriaParaView(lt.telemetry.frame, this.w, this.h);
      this.ultimoFrame = view;
      this.eventos.onFrame(view, { idade_s: null, stale: false });
    } catch {
      this.eventos.onFrame(null, {
        idade_s: null,
        stale: true,
        erro: 'Sem resposta da API local.',
      });
    } finally {
      this.emVoo = false;
    }
  }

  private async lento(): Promise<void> {
    if (!this.vivo) return;
    if (!this.run) {
      await this.descobrir();
      return;
    }
    try {
      const [st, al] = await Promise.all([
        fetch(`/api/v1/status?run_id=${this.run.run_id}`, {
          cache: 'no-store',
          signal: AbortSignal.timeout(1500),
        }),
        fetch(`/api/v1/alerts?run_id=${this.run.run_id}&limit=50`, {
          cache: 'no-store',
          signal: AbortSignal.timeout(1500),
        }),
      ]);
      if (st.ok) {
        const s = (await st.json()) as {
          state: string;
          telemetry_age_s: number | null;
        };
        if (s.state === 'finished') {
          this.run = null;
          this.eventos.onFrame(null, { idade_s: null, stale: true });
          return;
        }
        if (this.ultimoFrame && s.telemetry_age_s !== null) {
          this.ultimoFrame = {
            ...this.ultimoFrame,
            idade_s: s.telemetry_age_s,
          };
        }
      }
      if (al.ok) {
        const recs = (await al.json()) as AlertRecord[];
        const alertas: AlertaView[] = recs.map((rec) => ({
          id: rec.event_id,
          t: rec.event.timestamp_ms,
          pessoas: rec.event.person_ids,
          nivel: rec.event.level,
          sinais: rec.event.signals ?? [],
          raio_balanco_m: rec.event.swing_radius_m ?? null,
          assessment: rec.event.assessment ?? null,
          clip: rec.event.clip
            ? `/api/v1/alerts/${rec.event_id}/clip?run_id=${this.run!.run_id}`
            : null,
          isLive: true,
        }));
        this.eventos.onAlerts(alertas, !this.conectou);
        this.conectou = true;
      }
    } catch {
      /* o polling de telemetria já sinaliza a queda */
    }
  }

  destroy(): void {
    this.vivo = false;
    window.clearInterval(this.timerTel);
    window.clearInterval(this.timerLento);
  }
}
