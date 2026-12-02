import type { Manifest } from '../types.ts';
import { carregarManifest, ehLocal } from '../core/data.ts';
import { agora } from '../core/format.ts';
import { esc } from './dom.ts';

type Tom = 'ok' | 'err' | 'warn';

interface Verificacao {
  rotulo: string;
  detalhe: string;
  tom: Tom;
  tag: string;
}

function linha(v: Verificacao): string {
  return `
    <div class="status-item ${v.tom}">
      <span class="ponto ${v.tom === 'ok' ? 'green' : v.tom === 'err' ? 'red' : 'yellow'}"></span>
      <div class="txt">
        <strong>${esc(v.rotulo)}</strong>
        <small>${esc(v.detalhe)}</small>
      </div>
      <span class="tag">${esc(v.tag)}</span>
    </div>`;
}

async function tentar<T>(fn: () => Promise<T>, ms = 2500): Promise<T> {
  return await Promise.race([
    fn(),
    new Promise<T>((_, rej) =>
      setTimeout(() => rej(new Error('timeout')), ms),
    ),
  ]);
}

export function montarStatus(raiz: HTMLElement): () => void {
  let vivo = true;
  let geracao = 0;

  raiz.innerHTML = `
    <section class="pagina-titulo shell">
      <div class="eyebrow">Status</div>
      <h1>Pré-voo do Demo Day.</h1>
      <p>
        Esta página não está linkada no hub. Ela confirma dados, vídeos, autoplay,
        telemetria e a API local antes do pitch. Verde aqui, verde na mesa.
      </p>
    </section>
    <section class="shell">
      <div class="painel">
        <div class="painel-head">
          <h2>Verificações</h2>
          <button class="btn pequeno" id="status-atualizar">Verificar de novo</button>
        </div>
        <div class="painel-body">
          <div class="status-grid" id="status-lista">
            <div class="vazio"><strong>Verificando…</strong></div>
          </div>
        </div>
      </div>
      <p class="rodape-honesto" id="status-hora">Última verificação: —</p>
    </section>
  `;

  const lista = raiz.querySelector<HTMLElement>('#status-lista')!;
  const hora = raiz.querySelector<HTMLElement>('#status-hora')!;
  const botao = raiz.querySelector<HTMLButtonElement>('#status-atualizar')!;

  async function executar(): Promise<void> {
    const minha = ++geracao;
    botao.disabled = true;
    const local = ehLocal();
    const out: Verificacao[] = [];
    let manifest: Manifest | null = null;

    // 1) dados
    try {
      manifest = await carregarManifest();
      let dadosOk = 0;
      for (const cam of manifest.cameras) {
        if (!cam.dados) continue;
        const r = await tentar(() =>
          fetch(`/${cam.dados}`, { cache: 'no-store' }).then((x) => {
            if (!x.ok) throw new Error(String(x.status));
            return x.json();
          }),
        );
        if (r) dadosOk++;
      }
      out.push({
        rotulo: 'Dados carregados',
        detalhe: `${dadosOk} JSON(s) + manifest v${manifest.versao} · ${manifest.cameras.length} câmera(s)`,
        tom: 'ok',
        tag: 'OK',
      });
    } catch {
      out.push({
        rotulo: 'Dados carregados',
        detalhe: 'manifest.json ou um JSON de câmera não abriu.',
        tom: 'err',
        tag: 'FALHOU',
      });
    }

    // 2) vídeos e miniaturas
    if (manifest) {
      try {
        let total = 0;
        for (const cam of manifest.cameras) {
          if (!cam.dados) continue;
          const r = await fetch(`/${cam.dados}`, { cache: 'no-store' });
          const d = (await r.json()) as { meta?: { video?: string; thumb?: string } };
          for (const url of [d.meta?.video, d.meta?.thumb]) {
            if (!url) continue;
            total++;
            const hr = await tentar(
              () => fetch(`/${url}`, { method: 'HEAD', cache: 'no-store' }),
              2000,
            );
            if (!hr.ok) throw new Error(`HTTP ${hr.status} em ${url}`);
          }
        }
        out.push({
          rotulo: 'Vídeos e miniaturas',
          detalhe: `${total} arquivo(s) respondendo com HTTP 200.`,
          tom: 'ok',
          tag: 'OK',
        });
      } catch (e) {
        out.push({
          rotulo: 'Vídeos e miniaturas',
          detalhe: e instanceof Error ? e.message : 'arquivo ausente.',
          tom: 'err',
          tag: 'FALHOU',
        });
      }
    }

    // 3) autoplay (miniatura menor)
    try {
      const primeira = manifest?.cameras.find((c) => c.modo === 'replay' && c.dados);
      if (!primeira?.dados) throw new Error('sem câmera de replay');
      const r = await fetch(`/${primeira.dados}`, { cache: 'no-store' });
      const d = (await r.json()) as { meta: { thumb: string } };
      const v = document.createElement('video');
      v.muted = true;
      v.playsInline = true;
      v.preload = 'auto';
      v.src = `/${d.meta.thumb}`;
      v.style.cssText = 'position:fixed;width:1px;height:1px;opacity:0;pointer-events:none;left:-99px';
      document.body.append(v);
      await tentar(
        () =>
          new Promise<void>((res, rej) => {
            v.addEventListener('canplay', () => res(), { once: true });
            v.addEventListener('error', () => rej(new Error('vídeo não carregou')), {
              once: true,
            });
            v.load();
          }),
        3000,
      );
      let tocou = true;
      try {
        await v.play();
      } catch {
        tocou = false;
      }
      v.pause();
      v.remove();
      out.push({
        rotulo: 'Autoplay',
        detalhe: tocou
          ? 'Miniatura tocou sem clique (mudo + playsinline).'
          : 'Bloqueado neste navegador; a página mostra o botão Iniciar.',
        tom: tocou ? 'ok' : 'warn',
        tag: tocou ? 'OK' : 'BOTÃO',
      });
    } catch {
      out.push({
        rotulo: 'Autoplay',
        detalhe: 'Não foi possível testar a miniatura.',
        tom: 'warn',
        tag: 'TESTE',
      });
    }

    // 4) ao vivo
    if (local) {
      try {
        const rr = await tentar(() =>
          fetch('/api/v1/runs', { cache: 'no-store' }),
        );
        if (!rr.ok) throw new Error(`runs HTTP ${rr.status}`);
        const runs = (await rr.json()) as {
          run_id: string;
          camera_id: string;
          finished_at?: string | null;
        }[];
        const run = runs.find((x) => !x.finished_at);
        if (!run) throw new Error('nenhum run ativo no motor');
        const st = await tentar(() =>
          fetch(`/api/v1/status?run_id=${run.run_id}`, { cache: 'no-store' }),
        );
        if (!st.ok) throw new Error(`status HTTP ${st.status}`);
        const s = (await st.json()) as {
          state: string;
          telemetry_age_s: number | null;
        };
        const idade = s.telemetry_age_s ?? 999;
        const ok = s.state !== 'finished' && s.state !== 'stale' && idade <= 2;
        out.push({
          rotulo: 'Telemetria local',
          detalhe: `run ${run.run_id.slice(0, 8)} · ${run.camera_id} · estado ${s.state} · idade ${idade.toFixed(1)} s`,
          tom: ok ? 'ok' : 'err',
          tag: ok ? 'AO VIVO' : 'SEM IMAGEM',
        });
      } catch (e) {
        out.push({
          rotulo: 'Telemetria local',
          detalhe: e instanceof Error ? e.message : 'API local não respondeu.',
          tom: 'err',
          tag: 'FALHOU',
        });
      }
      try {
        const h = await tentar(() =>
          fetch('/api/v1/health', { cache: 'no-store' }),
        );
        const j = (await h.json()) as { status?: string };
        out.push({
          rotulo: 'API local',
          detalhe: j.status === 'ok' ? 'http://127.0.0.1:8000 · saudável' : 'resposta inesperada',
          tom: j.status === 'ok' ? 'ok' : 'err',
          tag: j.status === 'ok' ? 'OK' : 'FALHOU',
        });
      } catch {
        out.push({
          rotulo: 'API local',
          detalhe: 'health não respondeu em 127.0.0.1:8000.',
          tom: 'err',
          tag: 'FALHOU',
        });
      }
    } else {
      try {
        const r = await tentar(() =>
          fetch('/api/live', { cache: 'no-store' }),
        );
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        const j = (await r.json()) as {
          ok?: boolean;
          stale?: boolean;
          idade_s?: number | null;
        };
        const idade = j.idade_s ?? 999;
        const ok = !j.stale && idade <= 2;
        out.push({
          rotulo: 'Ponte pública',
          detalhe: j.stale
            ? 'sem quadro novo; o cartão fica SEM IMAGEM.'
            : `GET /api/live · idade ${idade.toFixed(1)} s`,
          tom: ok ? 'ok' : 'err',
          tag: ok ? 'AO VIVO' : 'SEM IMAGEM',
        });
      } catch {
        out.push({
          rotulo: 'Ponte pública',
          detalhe: '/api/live não respondeu ou não existe neste deploy.',
          tom: 'err',
          tag: 'FALHOU',
        });
      }
    }

    // 5) fps do canvas (rAF)
    const fps = await new Promise<number>((res) => {
      let n = 0;
      const t0 = performance.now();
      const passo = (): void => {
        n++;
        if (performance.now() - t0 < 550) requestAnimationFrame(passo);
        else res((n * 1000) / (performance.now() - t0));
      };
      requestAnimationFrame(passo);
    });
    out.push({
      rotulo: 'Canvas / animação',
      detalhe: `${fps.toFixed(0)} fps medidos por requestAnimationFrame.`,
      tom: fps >= 24 ? 'ok' : 'err',
      tag: fps >= 24 ? 'OK' : 'LENTO',
    });

    if (!vivo || minha !== geracao) return;
    lista.innerHTML = out.map(linha).join('');
    const ruins = out.filter((x) => x.tom === 'err').length;
    hora.textContent = `Última verificação: ${agora()} · ${ruins === 0 ? 'tudo verde' : `${ruins} item(ns) em vermelho`}`;
    botao.disabled = false;
  }

  botao.addEventListener('click', () => void executar());
  void executar();

  return () => {
    vivo = false;
    geracao++;
  };
}
