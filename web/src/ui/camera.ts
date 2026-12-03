import type {
  AlertaView,
  CamData,
  CamMeta,
  FrameView,
} from '../types.ts';
import { ehLocal } from '../core/data.ts';
import { segmentoEm } from '../core/toFrameView.ts';
import { AlertTracker } from '../core/alerts.ts';
import { ReplaySource } from '../core/replay.ts';
import {
  CloudLiveSource,
  LocalLiveSource,
  type LiveEventos,
} from '../core/live.ts';
import { num, relogio, segundos, sinal } from '../core/format.ts';
import { abrirClipe, abrirClipeIndisponivel } from './clipModal.ts';
import { TechPanel } from './techPanel.ts';
import { ajustarCanvas, desenhar } from './overlay.ts';
import { esc, q, selo, toast, vibrar } from './dom.ts';

export function montarCamera(
  raiz: HTMLElement,
  cam: CamMeta,
  dados: CamData | null,
): () => void {
  const replayMode = cam.modo === 'replay' && !!dados;
  const liveMode = cam.modo === 'ao_vivo';
  const inicioS = cam.startAt_s ?? 0;

  let frameAtual: FrameView | null = null;
  let tAtual = 0;
  let tecnico = false;
  let avisoAtivo = false;
  let pausadoManual = false;
  let pausadoPorOculto = false;
  let replay: ReplaySource | null = null;
  let live: CloudLiveSource | LocalLiveSource | null = null;
  let tech: TechPanel | null = null;
  const tracker = new AlertTracker();
  let exibidos: AlertaView[] = [];

  const nome = esc(cam.nome);
  const local = esc(cam.local);
  raiz.innerHTML = `
    <section class="pagina shell">
      <a class="voltar" href="#/">← Todas as câmeras</a>
      <div class="cam-head">
        <div>
          <h1>${nome}</h1>
          <div class="sub">
            ${liveMode ? selo('AO VIVO', 'ao-vivo') : selo('REPRODUÇÃO', 'replay')}
            <span>${local}</span>
            <span>·</span>
            <span>${liveMode ? 'telemetria da mesa' : `vídeo processado · ${num(dados?.meta.duracao_s, 1)} s`}</span>
          </div>
        </div>
        <div class="cam-acoes">
          <button class="btn" id="btn-aviso" aria-pressed="false">Ativar aviso</button>
          ${replayMode ? '<button class="btn" id="btn-tech" aria-pressed="false">Modo técnico</button>' : ''}
        </div>
      </div>

      <div class="stage-wrap">
        <div>
          <div class="stage" id="stage" style="aspect-ratio:${replayMode ? `${dados!.meta.w} / ${dados!.meta.h}` : `${cam.live_w ?? 640} / ${cam.live_h ?? 480}`}">
            ${
              replayMode
                ? '<video id="video" muted playsinline autoplay controls preload="auto" aria-label="Vídeo da câmera"></video>'
                : '<div class="live-bg"><img id="live-snapshot" alt="Vídeo ao vivo" /><div class="live-bg-grid"></div></div>'
            }
            <canvas id="canvas" aria-label="Sobreposição de zonas e pessoas"></canvas>
            ${
              liveMode
                ? '<div class="live-tag" id="live-tag"><span class="ponto red"></span>AO VIVO · telemetria</div>'
                : ''
            }
            <div class="stage-corner" id="corner" aria-hidden="true"></div>
            <div class="stage-msg" id="stage-msg" hidden>
              <div class="titulo" id="msg-titulo"></div>
              <p id="msg-texto"></p>
              <div class="dica" id="msg-dica"></div>
            </div>
          </div>

          <div class="banner-fov" id="banner-fov" hidden>
            <strong>FOV</strong><span id="fov-txt"></span>
          </div>

          <div class="faixa grey" id="faixa" role="status" aria-live="polite">
            <span class="farol" aria-hidden="true"></span>
            <div class="txt">
              <strong id="faixa-titulo">CARREGANDO</strong>
              <small id="faixa-sub">Preparando a câmera.</small>
            </div>
            <div class="lado" id="faixa-lado"></div>
          </div>

          <div class="contadores">
            <div class="contador">
              <span>Pessoas</span>
              <strong id="c-pessoas">—</strong>
              <small>no quadro</small>
            </div>
            <div class="contador">
              <span>Alertas</span>
              <strong id="c-alertas">0</strong>
              <small>${replayMode ? 'neste loop' : 'neste run'}</small>
            </div>
            <div class="contador">
              <span>Carga</span>
              <strong id="c-carga">—</strong>
              <small>suspensa / apoiada</small>
            </div>
          </div>

          <div id="tech-slot"></div>
        </div>

        <aside class="lateral">
          <div class="painel">
            <div class="painel-head">
              <h2>Alertas</h2>
              <span class="cont" id="cont-alertas">0</span>
            </div>
            <div class="painel-body">
              <div class="lista-alertas ${liveMode ? 'live' : ''}" id="lista-alertas"></div>
            </div>
          </div>
          <div class="painel" style="margin-top:12px">
            <div class="painel-head"><h2>Como ler</h2></div>
            <div class="painel-body" style="color:var(--mut);font-size:12.5px;line-height:1.6">
              <p><strong style="color:var(--green)">Verde</strong> — ninguém na zona de risco.</p>
              <p><strong style="color:var(--yellow)">Amarelo</strong> — pessoa na faixa de atuação.</p>
              <p><strong style="color:var(--red)">Vermelho</strong> — intrusão confirmada; o clipe é gravado.</p>
              <p style="margin-top:8px;color:var(--mut-2)">Sem quadro novo, a faixa fica <strong>cinza</strong>. O sistema não mostra “seguro” com dado velho.</p>
            </div>
          </div>
        </aside>
      </div>
    </section>
  `;

  const stage = q<HTMLDivElement>('#stage', raiz);
  const canvas = q<HTMLCanvasElement>('#canvas', raiz);
  const ctx = canvas.getContext('2d');
  const video = raiz.querySelector<HTMLVideoElement>('#video');
  const liveSnapshot = raiz.querySelector<HTMLImageElement>('#live-snapshot');
  const faixa = q<HTMLDivElement>('#faixa', raiz);
  const faixaTitulo = q<HTMLElement>('#faixa-titulo', raiz);
  const faixaSub = q<HTMLElement>('#faixa-sub', raiz);
  const faixaLado = q<HTMLElement>('#faixa-lado', raiz);
  const corner = q<HTMLElement>('#corner', raiz);
  const msg = q<HTMLElement>('#stage-msg', raiz);
  const msgTitulo = q<HTMLElement>('#msg-titulo', raiz);
  const msgTexto = q<HTMLElement>('#msg-texto', raiz);
  const msgDica = q<HTMLElement>('#msg-dica', raiz);
  const bannerFov = q<HTMLElement>('#banner-fov', raiz);
  const fovTxt = q<HTMLElement>('#fov-txt', raiz);
  const cBessoas = q<HTMLElement>('#c-pessoas', raiz);
  const cAlertas = q<HTMLElement>('#c-alertas', raiz);
  const cCarga = q<HTMLElement>('#c-carga', raiz);
  const lista = q<HTMLElement>('#lista-alertas', raiz);
  const contAlertas = q<HTMLElement>('#cont-alertas', raiz);
  const btnAviso = q<HTMLButtonElement>('#btn-aviso', raiz);
  const btnTech = raiz.querySelector<HTMLButtonElement>('#btn-tech');
  const liveTag = raiz.querySelector<HTMLElement>('#live-tag');

  if (!ctx) throw new Error('canvas 2d indisponível');

  btnAviso.addEventListener('click', async () => {
    if (avisoAtivo) {
      avisoAtivo = false;
      btnAviso.setAttribute('aria-pressed', 'false');
      btnAviso.textContent = 'Ativar aviso';
      btnAviso.classList.remove('primario');
      toast('Aviso desativado neste aparelho.');
      return;
    }
    try {
      if ('Notification' in window && Notification.permission === 'default') {
        await Notification.requestPermission();
      }
    } catch {
      /* iPhone: segue só com toast */
    }
    avisoAtivo = true;
    btnAviso.setAttribute('aria-pressed', 'true');
    btnAviso.textContent = 'Aviso ativado';
    btnAviso.classList.add('primario');
    toast('Aviso ativado: você verá um toast e o celular vibra quando houver alerta.');
  });

  function faixaEstado(
    tom: 'ok' | 'warn' | 'danger' | 'grey',
    titulo: string,
    sub: string,
    lado: string,
  ): void {
    faixa.className = `faixa ${tom}`;
    faixaTitulo.textContent = titulo;
    faixaSub.textContent = sub;
    faixaLado.textContent = lado;
  }

  function mostrarMsg(
    titulo: string,
    texto: string,
    dica = '',
  ): void {
    msg.hidden = false;
    msgTitulo.textContent = titulo;
    msgTexto.textContent = texto;
    msgDica.textContent = dica;
  }

  function esconderMsg(): void {
    msg.hidden = true;
  }

  function atualizarFov(f: FrameView | null): void {
    const fov = f?.fov ?? (replayMode ? dados!.meta.fov : null);
    if (!fov || fov.calibrado !== false) {
      bannerFov.hidden = true;
      return;
    }
    bannerFov.hidden = false;
    const partes = [
      fov.aviso ?? 'Delimitação aproximada e conservadora.',
      fov.graus != null
        ? `FOV informado ${num(fov.graus, 0, '°')}${fov.incerteza_graus != null ? ` ± ${num(fov.incerteza_graus, 1, '°')}` : ''}.`
        : '',
    ].filter(Boolean);
    fovTxt.textContent = partes.join(' ');
  }

  function atualizarCorner(): void {
    if (liveMode) {
      const idade = frameAtual?.idade_s;
      corner.textContent =
        frameAtual && idade != null
          ? `último quadro há ${num(idade, 1, ' s')}`
          : frameAtual
            ? 'ao vivo'
            : 'sem quadro';
    } else {
      corner.textContent = `${relogio(tAtual)} / ${relogio((dados?.meta.duracao_s ?? 0) * 1000)}`;
    }
  }

  function atualizarContadores(): void {
    const f = frameAtual;
    cBessoas.textContent = f ? String(f.pessoas.length) : '—';
    cAlertas.textContent = String(exibidos.length);
    let carga = '—';
    if (f) {
      if (
        replayMode &&
        dados &&
        segmentoEm(dados.linha_tempo, tAtual) === 'apoiada'
      ) {
        carga = 'apoiada';
      } else if (f.carga) {
        carga = 'suspensa';
      }
    }
    cCarga.textContent = carga;
  }

  function atualizarFaixa(): void {
    const f = frameAtual;
    if (liveMode) {
      if (!f) {
        faixaEstado(
          'grey',
          'SEM IMAGEM',
          'Sem quadro novo da mesa. O sistema não mostra “seguro” com dado velho.',
          liveTag ? 'aguardando' : '',
        );
        return;
      }
      if (f.estado === 'indeterminate' || f.nivel === 'none') {
        faixaEstado(
          'grey',
          'RISCO NÃO AVALIADO',
          'A carga saiu do quadro ou a geometria não foi confirmada.',
          f.idade_s != null ? `há ${num(f.idade_s, 1, ' s')}` : 'ao vivo',
        );
        return;
      }
    } else if (!f) {
      faixaEstado('grey', 'CARREGANDO', 'Preparando a reprodução.', '');
      return;
    } else if (f.estado === 'indeterminate' || f.nivel === 'none') {
      faixaEstado(
        'grey',
        'RISCO NÃO AVALIADO',
        'A carga saiu do quadro ou a geometria não foi confirmada.',
        `${relogio(tAtual)}`,
      );
      return;
    }

    const ladoTxt = replayMode
      ? `${relogio(tAtual)} / ${relogio((dados?.meta.duracao_s ?? 0) * 1000)}`
      : f?.idade_s != null
        ? `há ${num(f.idade_s, 1, ' s')}`
        : 'ao vivo';

    if (f.nivel === 'red' || f.estado === 'intrusion_detected') {
      faixaEstado(
        'danger',
        'ALERTA',
        'Pessoa dentro da zona de risco confirmada.',
        ladoTxt,
      );
      if (liveTag) liveTag.innerHTML = '<span class="ponto red"></span>AO VIVO · alerta';
    } else if (f.nivel === 'yellow' || f.pessoas.some((p) => p.nivel === 'y')) {
      faixaEstado(
        'warn',
        'AVISO',
        'Pessoa na faixa de atuação. Aproximação monitorada.',
        ladoTxt,
      );
      if (liveTag) liveTag.innerHTML = '<span class="ponto yellow"></span>AO VIVO · aviso';
    } else {
      faixaEstado(
        'ok',
        'MONITORANDO',
        'Nenhuma pessoa na zona de risco.',
        ladoTxt,
      );
      if (liveTag) liveTag.innerHTML = '<span class="ponto red"></span>AO VIVO · telemetria';
    }
  }

  function notificar(a: AlertaView): void {
    if (!avisoAtivo) return;
    const texto =
      `Alerta em ${cam.nome}: ${a.pessoas.length} pessoa(s) em risco` +
      (a.sinais.length ? ` · ${a.sinais.map(sinal).join(' · ')}` : '');
    toast(texto, 'alerta');
    vibrar();
    try {
      if ('Notification' in window && Notification.permission === 'granted') {
        new Notification(`V.I.G.I.A. · ${cam.nome}`, { body: texto, tag: a.id });
      }
    } catch {
      /* alguns navegadores móveis não permitem Notification */
    }
  }

  function renderAlertas(): void {
    contAlertas.textContent = String(exibidos.length);
    if (!exibidos.length) {
      lista.innerHTML = `
        <div class="vazio">
          <strong>Nenhum alerta ${replayMode ? 'neste loop' : 'até agora'}.</strong><br>
          O semáforo só fica vermelho quando o motor confirma uma pessoa na zona de risco.
        </div>`;
      return;
    }
    lista.innerHTML = exibidos
      .map((a) => {
        const pessoas = a.pessoas.map((p) => `#${p}`).join(' ');
        const sinais = (a.sinais ?? []).map((s) => `<span class="chip">${esc(sinal(s))}</span>`).join('');
        const quando = replayMode ? segundos(a.t) : `t=${segundos(a.t)}`;
        const botao = a.clip
          ? `<button class="btn pequeno" data-clip="${esc(a.clip)}" data-id="${esc(a.id)}">Ver clipe</button>`
          : `<span class="chip">clipe na mesa</span>`;
        return `
          <div class="alerta-item">
            <div class="alerta-hora">${esc(quando)}</div>
            <div class="alerta-txt">
              <strong>${a.nivel === 'red' ? 'Intrusão confirmada' : 'Alerta'} · ${esc(pessoas)}</strong>
              <small>${a.raio_balanco_m != null ? `raio de balanço ${num(a.raio_balanco_m, 2, ' m')}` : 'zona de risco ativa'}</small>
              ${sinais ? `<div class="chips">${sinais}</div>` : ''}
            </div>
            ${botao}
          </div>`;
      })
      .join('');
  }

  function reiniciarAlertasReplay(ateMs: number): void {
    if (!dados) return;
    tracker.reset();
    const passados = dados.alertas.filter((a) => a.t <= ateMs);
    tracker.marcarTudo(passados);
    exibidos = passados.slice().reverse();
    renderAlertas();
  }

  lista.addEventListener('click', (ev) => {
    const b = (ev.target as HTMLElement).closest<HTMLButtonElement>('[data-clip]');
    if (!b) return;
    const a = exibidos.find((x) => x.id === b.dataset.id);
    if (!a) return;
    const sub = `${cam.nome} · ${segundos(a.t)} · ${a.pessoas.length} pessoa(s)`;
    if (a.clip) {
      abrirClipe(a.clip, 'Clipe do alerta', sub);
    } else {
      abrirClipeIndisponivel(
        'Clipe ainda indisponível',
        'O motor pode estar gravando o trecho. Tente de novo em alguns segundos.',
      );
    }
  });

  function checarAlertasReplay(tms: number): void {
    if (!dados) return;
    const novos = tracker.novos(dados.alertas, (a) => a.t <= tms);
    if (!novos.length) return;
    exibidos = [...novos.slice().reverse(), ...exibidos];
    renderAlertas();
    for (const a of novos) notificar(a);
  }

  function pintar(f: FrameView, tms: number): void {
    frameAtual = f;
    tAtual = tms;
    ajustarCanvas(canvas, f);
    desenhar(ctx!, f, tecnico);
    atualizarFaixa();
    atualizarFov(f);
    atualizarContadores();
    atualizarCorner();
    tech?.atualizar(f, tms, replay?.playing ?? false);
  }

  // ---------------- replay ----------------
  if (replayMode && dados && video) {
    reiniciarAlertasReplay(inicioS * 1000);

    const eventos = {
      onFrame(view: FrameView, tms: number) {
        pintar(view, tms);
        checarAlertasReplay(tms);
      },
      onLoop() {
        reiniciarAlertasReplay(inicioS * 1000);
      },
      onBloqueado(bloqueado: boolean) {
        if (bloqueado) {
          esconderMsg();
        } else {
          esconderMsg();
        }
      },
      onPlaying(playing: boolean) {
        if (playing) esconderMsg();
        if (tech && frameAtual) tech.atualizar(frameAtual, tAtual, playing);
      },
      onErro(mensagem: string) {
        mostrarMsg('VÍDEO INDISPONÍVEL', mensagem, 'Rode o checador de dados antes do deploy.');
        faixaEstado('grey', 'SEM IMAGEM', mensagem, '');
      },
    };

    replay = new ReplaySource(video, dados, inicioS, eventos);

    tech = new TechPanel(dados, {
      onBuscar(ms) {
        pausadoManual = true;
        replay?.pause();
        replay?.buscar(ms);
        reiniciarAlertasReplay(ms);
      },
      onVelocidade(v) {
        replay?.velocidade(v);
      },
      onPlayPause() {
        if (!replay) return;
        if (replay.playing) {
          pausadoManual = true;
          replay.pause();
        } else {
          pausadoManual = false;
          void replay.play();
        }
      },
    });
    q<HTMLElement>('#tech-slot', raiz).append(tech.el);

    btnTech?.addEventListener('click', () => {
      tecnico = !tecnico;
      tech?.alternar(tecnico);
      btnTech.setAttribute('aria-pressed', String(tecnico));
      btnTech.textContent = tecnico ? 'Sair do modo técnico' : 'Modo técnico';
      if (frameAtual) desenhar(ctx!, frameAtual, tecnico);
    });

    reiniciarAlertasReplay(inicioS * 1000);
    void replay.start();

    const aoVisibilidade = (): void => {
      if (!replay) return;
      if (document.hidden) {
        if (replay.playing) {
          pausadoPorOculto = true;
          replay.pause();
        }
      } else if (pausadoPorOculto && !pausadoManual) {
        pausadoPorOculto = false;
        void replay.play();
      }
    };
    document.addEventListener('visibilitychange', aoVisibilidade);

    return () => {
      document.removeEventListener('visibilitychange', aoVisibilidade);
      replay?.destroy();
    };
  }

  // ---------------- ao vivo ----------------
  if (liveMode) {
    let snapshotTimer = 0;

    const eventos: LiveEventos = {
      onFrame(view, info) {
        if (!view) {
          frameAtual = null;
          ctx!.clearRect(0, 0, canvas.width, canvas.height);
          mostrarMsg(
            'SEM IMAGEM',
            info.erro ?? 'Aguardando quadro novo da mesa.',
            'O sistema não mostra “seguro” sem dado novo.',
          );
          if (liveTag) liveTag.innerHTML = '<span class="ponto grey"></span>SEM IMAGEM';
          faixaEstado(
            'grey',
            'SEM IMAGEM',
            info.erro ?? 'Aguardando quadro novo da mesa.',
            info.idade_s != null ? `último quadro há ${num(info.idade_s, 1, ' s')}` : 'aguardando',
          );
          atualizarFov(null);
          bannerFov.hidden = true;
          cBessoas.textContent = '—';
          cCarga.textContent = '—';
          cAlertas.textContent = String(exibidos.length);
          corner.textContent = 'sem quadro';
          return;
        }
        esconderMsg();
        if (view.snapshot_url && liveSnapshot) {
          liveSnapshot.onload = () => { canvas.style.opacity = '0'; };
          liveSnapshot.onerror = () => { canvas.style.opacity = '1'; };
          liveSnapshot.src = `${view.snapshot_url}${view.snapshot_url.includes('?') ? '&' : '?'}t=${Date.now()}`;
        }
        if (view.w && view.h) {
          stage.style.aspectRatio = `${view.w} / ${view.h}`;
          stage.classList.toggle('retrato', view.h > view.w);
        }
        pintar(view, view.t);
      },
      onAlerts(lista, historico) {
        if (historico) {
          tracker.marcarTudo(lista);
          exibidos = lista.slice().reverse();
          renderAlertas();
          return;
        }
        const novos = tracker.novos(lista);
        if (!novos.length) return;
        exibidos = [...novos.slice().reverse(), ...exibidos];
        renderAlertas();
        for (const a of novos) notificar(a);
      },
    };

    if (ehLocal()) {
      live = new LocalLiveSource(
        cam.camera_id ?? 'mesa-ao-vivo',
        cam.live_w ?? 640,
        cam.live_h ?? 480,
        eventos,
      );
      void (live as LocalLiveSource).start();
      snapshotTimer = window.setInterval(async () => {
        if (!liveSnapshot) return;
        try {
          const rr = await fetch('/api/v1/runs', { cache: 'no-store' });
          if (!rr.ok) return;
          const runs = await rr.json() as Array<{ camera_id: string; run_id: string; finished_at?: string | null }>;
          const run = runs.find((r) => r.camera_id === (cam.camera_id ?? 'mesa-ao-vivo') && !r.finished_at);
          if (!run) return;
          liveSnapshot.onload = () => { canvas.style.opacity = '0'; };
          liveSnapshot.onerror = () => { canvas.style.opacity = '1'; };
          liveSnapshot.src = `/api/v1/snapshot?run_id=${encodeURIComponent(run.run_id)}&t=${Date.now()}`;
        } catch {
          canvas.style.opacity = '1';
        }
      }, 500);
    } else {
      live = new CloudLiveSource(eventos);
      (live as CloudLiveSource).start();
    }
    renderAlertas();
    mostrarMsg(
      'CONECTANDO',
      'Aguardando a ponte da mesa publicar o primeiro quadro.',
      'O cartão só fica AO VIVO quando chega telemetria nova.',
    );
    return () => {
      if (snapshotTimer) window.clearInterval(snapshotTimer);
      live?.destroy();
    };
  }

  // ---------------- fallback (não deve ocorrer) ----------------
  mostrarMsg('CÂMERA INDISPONÍVEL', 'Não há dados para esta câmera.', '');
  return () => {};
}

// --- botão de aviso (comum aos dois modos) ---
export function ligarBotaoAviso(raiz: HTMLElement): void {
  const btn = raiz.querySelector<HTMLButtonElement>('#btn-aviso');
  if (!btn) return;
  btn.addEventListener('click', async () => {
    const ativo = btn.getAttribute('aria-pressed') === 'true';
    if (ativo) {
      btn.setAttribute('aria-pressed', 'false');
      btn.textContent = 'Ativar aviso';
      btn.classList.remove('primario');
      toast('Aviso desativado neste aparelho.');
      return;
    }
    try {
      if ('Notification' in window && Notification.permission === 'default') {
        await Notification.requestPermission();
      }
    } catch {
      /* iPhone: segue só com toast */
    }
    btn.setAttribute('aria-pressed', 'true');
    btn.textContent = 'Aviso ativado';
    btn.classList.add('primario');
    toast('Aviso ativado: você verá um toast e o celular vibra quando houver alerta.');
  });
}
