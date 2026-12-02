import type { CamData, FrameView } from '../types.ts';
import { inteiro, num, relogio, sinal } from '../core/format.ts';

export interface TechAcoes {
  onBuscar(ms: number): void;
  onVelocidade(v: number): void;
  onPlayPause(): void;
}

export class TechPanel {
  readonly el: HTMLElement;
  private dados: CamData;
  private acoes: TechAcoes;
  private slider: HTMLInputElement;
  private tmp: HTMLElement;
  private btnPlay: HTMLButtonElement;
  private arrastando = false;

  constructor(dados: CamData, acoes: TechAcoes) {
    this.dados = dados;
    this.acoes = acoes;
    this.el = document.createElement('div');
    this.el.className = 'tech';
    this.el.hidden = true;
    this.el.innerHTML = `
      <div class="tech-grid">
        <div class="tech-card">
          <h3>Leituras do motor · por frame</h3>
          <div class="tech-linhas">
            <div class="tech-linha"><span>Altura final</span><strong data-k="z">—</strong></div>
            <div class="tech-linha"><span>Prumo</span><strong data-k="zp">—</strong></div>
            <div class="tech-linha"><span>Gancho</span><strong data-k="zg">—</strong></div>
            <div class="tech-linha"><span>Fonte da altura</span><strong data-k="src">—</strong></div>
            <div class="tech-linha"><span>S do gancho</span><strong data-k="S">—</strong></div>
            <div class="tech-linha"><span>Margem conservadora</span><strong data-k="m">—</strong></div>
            <div class="tech-linha"><span>Sinais</span><strong data-k="sg">—</strong></div>
          </div>
        </div>
        <div class="tech-card">
          <h3>FOV e calibração</h3>
          <div class="tech-linhas">
            <div class="tech-linha"><span>FOV</span><strong data-k="fov">—</strong></div>
            <div class="tech-linha"><span>Fonte</span><strong data-k="fov-fonte">—</strong></div>
            <div class="tech-linha"><span>Calibrado</span><strong data-k="fov-cal">—</strong></div>
            <div class="tech-linha"><span>Incerteza</span><strong data-k="fov-inc">—</strong></div>
            <div class="tech-linha"><span>Ângulo máx. observado</span><strong data-k="ang">—</strong></div>
          </div>
          <p class="tech-linha" style="margin-top:9px;border:0;display:block;color:var(--mut);font-size:11.5px" data-k="fov-aviso"></p>
        </div>
        <div class="tech-card">
          <h3>Resumo da execução</h3>
          <div class="tech-linhas">
            <div class="tech-linha"><span>Frames</span><strong data-k="r-frames">—</strong></div>
            <div class="tech-linha"><span>Alertas críticos</span><strong data-k="r-alertas">—</strong></div>
            <div class="tech-linha"><span>fps médio do motor</span><strong data-k="r-fps">—</strong></div>
            <div class="tech-linha"><span>% indeterminado</span><strong data-k="r-ind">—</strong></div>
            <div class="tech-linha"><span>Modelo / imgsz</span><strong data-k="r-modelo">—</strong></div>
          </div>
        </div>
      </div>
      <div class="tech-card" style="margin-top:12px">
        <h3>Tempo e velocidade · só no modo técnico</h3>
        <div class="tempo-barra">
          <button class="btn ghost pequeno" data-play aria-label="Pausar ou reproduzir">Pausar</button>
          <input type="range" min="0" max="1" step="10" value="0" aria-label="Tempo do vídeo" />
          <span class="tmp" data-tmp>00:00,0 / 00:00,0</span>
        </div>
        <div class="velocidades" role="group" aria-label="Velocidade de reprodução" style="margin-top:9px">
          <button data-v="0.5" aria-pressed="false">0,5×</button>
          <button data-v="1" aria-pressed="true">1×</button>
          <button data-v="2" aria-pressed="false">2×</button>
        </div>
        <div class="diagrama" aria-label="Pipeline do sistema">
          <span>Câmera</span><b>→</b><span>YOLO + rastreador</span><b>→</b>
          <span>homografia + geometria 3D</span><b>→</b><span>zonas</span><b>→</b>
          <span>alerta + clipe</span><b>→</b><span>API</span><b>→</b><span>celular</span>
        </div>
      </div>
    `;
    this.slider = this.el.querySelector<HTMLInputElement>('input[type="range"]')!;
    this.slider.max = String(Math.round(dados.meta.duracao_s * 1000));
    this.tmp = this.el.querySelector<HTMLElement>('[data-tmp]')!;
    this.btnPlay = this.el.querySelector<HTMLButtonElement>('[data-play]')!;

    this.slider.addEventListener('pointerdown', () => {
      this.arrastando = true;
    });
    this.slider.addEventListener('pointerup', () => {
      this.arrastando = false;
    });
    this.slider.addEventListener('input', () => {
      this.acoes.onBuscar(Number(this.slider.value));
    });
    this.btnPlay.addEventListener('click', () => this.acoes.onPlayPause());
    for (const b of this.el.querySelectorAll<HTMLButtonElement>('[data-v]')) {
      b.addEventListener('click', () => {
        const v = Number(b.dataset.v);
        for (const o of this.el.querySelectorAll<HTMLButtonElement>('[data-v]')) {
          o.setAttribute('aria-pressed', String(o === b));
        }
        this.acoes.onVelocidade(v);
      });
    }
    this.preencherResumo();
  }

  private preencherResumo(): void {
    const r = this.dados.resumo;
    const set = (k: string, v: string, classe?: 'good' | 'bad'): void => {
      const el = this.el.querySelector<HTMLElement>(`[data-k="${k}"]`);
      if (!el) return;
      el.textContent = v;
      el.classList.toggle('good', classe === 'good');
      el.classList.toggle('bad', classe === 'bad');
    };
    set('r-frames', inteiro(r.frames));
    set('r-alertas', inteiro(r.alertas_criticos));
    set('r-fps', num(r.fps_medio, 1));
    set('r-ind', num(r.pct_indeterminado, 1, '%'));
    set(
      'r-modelo',
      `${this.dados.meta.motor.modelo ?? '—'} / ${inteiro(this.dados.meta.motor.imgsz)}`,
    );
    set('ang', num(r.angulo_max_deg, 1, '°'));
  }

  atualizar(f: FrameView, tms: number, tocando: boolean): void {
    const set = (k: string, v: string, classe?: 'good' | 'bad'): void => {
      const el = this.el.querySelector<HTMLElement>(`[data-k="${k}"]`);
      if (!el) return;
      el.textContent = v;
      el.classList.toggle('good', classe === 'good');
      el.classList.toggle('bad', classe === 'bad');
    };
    set('z', num(f.tec.z, 2, ' m'));
    set('zp', num(f.tec.zp, 2, ' m'));
    set('zg', num(f.tec.zg, 2, ' m'));
    set('src', f.tec.src ?? '—');
    set('S', num(f.tec.S, 2, ' m'));
    set('m', num(f.tec.m, 2, ' m'));
    set('sg', f.sinais.length ? f.sinais.map(sinal).join(' · ') : '—');

    set('fov', f.fov.graus != null ? `${num(f.fov.graus, 0, '°')}` : '—');
    set('fov-fonte', f.fov.fonte ?? '—');
    set(
      'fov-cal',
      f.fov.calibrado == null ? '—' : f.fov.calibrado ? 'sim' : 'não',
      f.fov.calibrado ? 'good' : 'bad',
    );
    set(
      'fov-inc',
      f.fov.incerteza_graus != null ? `± ${num(f.fov.incerteza_graus, 1, '°')}` : '—',
    );
    const aviso = this.el.querySelector<HTMLElement>('[data-k="fov-aviso"]');
    if (aviso) aviso.textContent = f.fov.aviso ?? '';

    this.tmp.textContent = `${relogio(tms)} / ${relogio(this.dados.meta.duracao_s * 1000)}`;
    if (!this.arrastando) this.slider.value = String(Math.round(tms));
    this.btnPlay.textContent = tocando ? 'Pausar' : 'Reproduzir';
  }

  alternar(aberto: boolean): void {
    this.el.hidden = !aberto;
  }
}
