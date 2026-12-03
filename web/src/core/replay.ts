import type { CamData, FrameView } from '../types.ts';
import { acharFrame, frameParaView } from './toFrameView.ts';

export interface ReplayEventos {
  onFrame(view: FrameView, tms: number): void;
  onLoop(): void;
  onBloqueado(bloqueado: boolean): void;
  onPlaying(playing: boolean): void;
  onErro(msg: string): void;
}

/**
 * Reprodução: o vídeo é a fonte do relógio; o frame exibido é sempre o último
 * com t <= currentTime (sem interpolar). Ao terminar, volta para startAt e
 * avisa a página para resetar a lista de alertas.
 */
export class ReplaySource {
  private video: HTMLVideoElement;
  private data: CamData;
  private eventos: ReplayEventos;
  private inicio: number;
  private vivo = true;
  private rvfcId: number | null = null;
  private rafId = 0;
  private ultimoT = -1;
  private _playing = false;

  constructor(
    video: HTMLVideoElement,
    data: CamData,
    inicioS: number,
    eventos: ReplayEventos,
  ) {
    this.video = video;
    this.data = data;
    this.inicio = Math.max(0, inicioS) * 1000;
    this.eventos = eventos;

    video.muted = true;
    video.playsInline = true;
    video.preload = 'auto';
    video.src = new URL(data.meta.video, document.baseURI).href;
    video.addEventListener('ended', this.aoTerminar);
    video.addEventListener('error', this.aoErro);
    video.addEventListener('play', this.aoPlay);
    video.addEventListener('pause', this.aoPause);
    video.addEventListener('seeked', this.renderAgora);
    video.addEventListener('loadedmetadata', this.aoMeta);
  }

  get playing(): boolean {
    return this._playing;
  }

  get duracaoMs(): number {
    return this.data.meta.duracao_s * 1000;
  }

  get atualMs(): number {
    return this.video.currentTime * 1000;
  }

  private aoMeta = (): void => {
    if (this.video.currentTime * 1000 < this.inicio) {
      this.video.currentTime = this.inicio / 1000;
    }
    this.renderAgora();
  };

  private aoTerminar = (): void => {
    if (!this.vivo) return;
    this.eventos.onLoop();
    this.video.currentTime = this.inicio / 1000;
    this.ultimoT = -1;
    void this.play();
  };

  private aoErro = (): void => {
    if (!this.vivo) return;
    this.eventos.onErro('Não foi possível carregar o vídeo desta câmera.');
  };

  private aoPlay = (): void => {
    this._playing = true;
    this.eventos.onPlaying(true);
  };

  private aoPause = (): void => {
    this._playing = false;
    this.eventos.onPlaying(false);
  };

  async start(): Promise<void> {
    try {
      await this.video.play();
      this.eventos.onBloqueado(false);
    } catch {
      this.eventos.onBloqueado(true);
    }
    this.agendar();
  }

  async play(): Promise<boolean> {
    try {
      await this.video.play();
      this.eventos.onBloqueado(false);
      this.agendar();
      return true;
    } catch {
      this.eventos.onBloqueado(true);
      this.agendar();
      return false;
    }
  }

  pause(): void {
    this.video.pause();
  }

  alternar(): void {
    if (this.video.paused) void this.play();
    else this.pause();
  }

  buscar(ms: number): void {
    const alvo = Math.min(Math.max(ms, this.inicio), this.duracaoMs);
    this.video.currentTime = alvo / 1000;
    this.ultimoT = -1;
    this.renderAgora();
  }

  velocidade(v: number): void {
    this.video.playbackRate = v;
  }

  renderAgora = (): void => {
    if (!this.vivo) return;
    this.emitir(this.video.currentTime * 1000);
  };

  private emitir(tms: number): void {
    const i = acharFrame(this.data.frames, tms);
    const view = frameParaView(
      this.data.frames[i],
      this.data.meta.w,
      this.data.meta.h,
    );
    view.fov = this.data.meta.fov;
    this.eventos.onFrame(view, tms);
  }

  private agendar(): void {
    if (!this.vivo) return;
    if (this.rvfcId !== null || this.rafId) return;
    const v = this.video as HTMLVideoElement & {
      requestVideoFrameCallback?: (cb: () => void) => number;
    };
    if (typeof v.requestVideoFrameCallback === 'function') {
      const passo = (): void => {
        if (!this.vivo) return;
        this.rvfcId = null;
        const t = this.video.currentTime * 1000;
        if (Math.abs(t - this.ultimoT) > 0.5) {
          this.ultimoT = t;
          this.emitir(t);
        }
        this.rvfcId = v.requestVideoFrameCallback!(passo);
      };
      this.rvfcId = v.requestVideoFrameCallback(passo);
    } else {
      const passo = (): void => {
        if (!this.vivo) return;
        const t = this.video.currentTime * 1000;
        if (Math.abs(t - this.ultimoT) > 0.5) {
          this.ultimoT = t;
          this.emitir(t);
        }
        this.rafId = requestAnimationFrame(passo);
      };
      this.rafId = requestAnimationFrame(passo);
    }
  }

  destroy(): void {
    this.vivo = false;
    this.video.removeEventListener('ended', this.aoTerminar);
    this.video.removeEventListener('error', this.aoErro);
    this.video.removeEventListener('play', this.aoPlay);
    this.video.removeEventListener('pause', this.aoPause);
    this.video.removeEventListener('seeked', this.renderAgora);
    this.video.removeEventListener('loadedmetadata', this.aoMeta);
    if (this.rvfcId !== null) {
      const v = this.video as HTMLVideoElement & {
        cancelVideoFrameCallback?: (id: number) => void;
      };
      v.cancelVideoFrameCallback?.(this.rvfcId);
      this.rvfcId = null;
    }
    if (this.rafId) cancelAnimationFrame(this.rafId);
    this.video.pause();
    this.video.removeAttribute('src');
    this.video.load();
  }
}
