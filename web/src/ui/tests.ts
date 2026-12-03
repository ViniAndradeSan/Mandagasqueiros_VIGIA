import type { FrameView, Nivel, NivelRisco } from '../types.ts';
import { carregarResultados, type ItemResultado } from '../core/data.ts';
import { desenhar, ajustarCanvas } from './overlay.ts';
import { esc } from './dom.ts';

type Cenario = 'invasao' | 'perdida' | 'fov' | 'grupo';

const TEXTOS: Record<
  Cenario,
  { titulo: string; curto: string; explicacao: string }
> = {
  invasao: {
    titulo: 'Invasão da zona',
    curto: 'Pessoa entra no raio de queda',
    explicacao:
      'A carga está suspensa. O motor projeta o raio de queda no chão; quando o pé da pessoa cruza o polígono vermelho, o risco vira alerta e o clipe é gravado.',
  },
  perdida: {
    titulo: 'Carga perdida',
    curto: 'Sem altura, sem verde',
    explicacao:
      'Se a carga sai do quadro ou o rastreador perde o objeto, não há altura confiável. O sistema assume “risco não avaliado” e nunca mostra verde, e o clipe é gravado.',
  },
  fov: {
    titulo: 'Sem FOV calibrado',
    curto: 'Delimitação conservadora',
    explicacao:
      'Sem calibração do campo de visão, o gancho pode ficar na sombra. O sistema usa o prumo e alarga a faixa de atuação para não subestimar o risco.',
  },
  grupo: {
    titulo: 'Pessoas agrupadas',
    curto: 'Balanço e aglomeração',
    explicacao:
      'Duas pessoas juntas na faixa de atuação ativam sinais de aglomeração e balanço. O nível sobe para aviso antes de qualquer intrusão confirmada.',
  },
};

function retangulo(
  x1: number,
  y1: number,
  x2: number,
  y2: number,
): [number, number][][] {
  return [[[x1, y1], [x2, y1], [x2, y2], [x1, y2]]];
}

function cenarioView(c: Cenario, t: number): FrameView {
  const w = 960;
  const h = 540;
  const base = {
    t: Math.round(t * 1000),
    w,
    h,
    zonas: [] as FrameView['zonas'],
    carga: [580, 110, 710, 235] as [number, number, number, number] | null,
    gancho: [645, 102] as [number, number] | null,
    estado: 'monitoring' as FrameView['estado'],
    nivel: 'green' as NivelRisco,
    sinais: [] as string[],
    tec: {
      z: 4.82,
      zp: 4.79,
      zg: 4.86,
      src: 'gancho+prumo',
      S: 2.6,
      m: 0.35,
    },
    fov: { graus: 75, fonte: 'calibração sintética', calibrado: true },
    semImagem: false,
  };

  if (c === 'perdida') {
    return {
      ...base,
      zonas: [],
      pessoas: [],
      carga: [580, 110, 710, 235] as [number, number, number, number] | null,
      gancho: null,
      estado: 'indeterminate',
      nivel: 'none',
      sinais: [],
      tec: { z: null, zp: null, zg: null, src: null, S: null, m: null },
    };
  }

  const fovNaoCalibrado = c === 'fov';
  const zonaAmarela = fovNaoCalibrado
    ? retangulo(360, 140, 900, 540)
    : retangulo(450, 180, 830, 500);
  const zonaVermelha = fovNaoCalibrado
    ? retangulo(470, 205, 830, 520)
    : retangulo(520, 230, 765, 470);

  let pessoas: FrameView['pessoas'] = [];
  let nivel: NivelRisco = 'green';
  let sinais: string[] = [];

  if (c === 'invasao') {
    const fase = t % 9;
    const x = 390 + fase * 48;
    const dentroVermelho = x >= 545 && x <= 745;
    const nivelPessoa: Nivel = dentroVermelho ? 'r' : x > 470 ? 'y' : 'g';
    pessoas = [
      { id: 7, bbox: [x - 34, 300, x + 34, 470], pe: [x, 470], nivel: nivelPessoa },
    ];
    nivel = dentroVermelho ? 'red' : nivelPessoa === 'y' ? 'yellow' : 'green';
    sinais = dentroVermelho ? ['load_descending_fast'] : [];
  } else if (c === 'fov') {
    pessoas = [
      { id: 4, bbox: [466, 300, 534, 470], pe: [500, 470], nivel: 'y' },
    ];
    nivel = 'yellow';
    sinais = ['strong_sway'];
  } else {
    const dx = Math.sin(t * 1.3) * 12;
    pessoas = [
      {
        id: 11,
        bbox: [510 + dx, 305, 570 + dx, 470],
        pe: [540 + dx, 470],
        nivel: 'y',
      },
      {
        id: 12,
        bbox: [575 - dx, 315, 635 - dx, 470],
        pe: [605 - dx, 470],
        nivel: 'y',
      },
    ];
    nivel = 'yellow';
    sinais = ['people_grouped', 'strong_sway'];
  }

  return {
    ...base,
    zonas: [
      { l: 'y', poly: zonaAmarela },
      { l: 'r', poly: zonaVermelha },
    ],
    pessoas,
    nivel,
    sinais,
    estado: nivel === 'red' ? 'intrusion_detected' : 'monitoring',
    fov: fovNaoCalibrado
      ? {
          graus: 70,
          fonte: 'não calibrado',
          calibrado: false,
          incerteza_graus: 12,
          aviso: 'Delimitação aproximada e conservadora.',
        }
      : base.fov,
  };
}

function cartaoResultado(item: ItemResultado): string {
  const cor = item.aceito === false ? 'var(--yellow)' : 'var(--green)';
  return `
    <div class="resultado" style="--cor-resultado:${cor}">
      <div class="rot">${esc(item.rotulo)}</div>
      <div class="val" style="color:${cor}">${esc(item.valor)}</div>
      <p>${esc(item.detalhe)}</p>
    </div>`;
}

export async function montarTestes(raiz: HTMLElement): Promise<() => void> {
  raiz.innerHTML = `
    <section class="pagina-titulo shell">
      <div class="eyebrow">Testes</div>
      <h1>Regras e Métricas</h1>
      <p>
        A seção A é uma <strong>simulação controlada</strong> para mostrar as regras do sistema.<br> 
        A seção B traz os números dos relatórios reais, sem arredondar promessas.
      </p>
      <div class="aviso-sim"><span class="ponto grey"></span>Seção A · simulação controlada</div>
    </section>

    <section class="shell" aria-labelledby="titulo-sim">
      <div class="secao-head">
        <h2 id="titulo-sim">A · Regras do sistema em cena</h2>
        <span>interativo</span>
      </div>
      <div class="sim">
        <div class="sim-stage" id="sim-stage">
          <canvas id="sim-canvas" aria-label="Simulação das zonas de risco"></canvas>
        </div>
        <div class="sim-lado">
          <div class="sim-tabs" role="group" aria-label="Cenários da simulação">
            ${(Object.keys(TEXTOS) as Cenario[])
              .map(
                (c, i) => `
              <button class="sim-tab" type="button" data-c="${c}" aria-pressed="${i === 0 ? 'true' : 'false'}">
                <strong>${esc(TEXTOS[c].titulo)}</strong>
                <small>${esc(TEXTOS[c].curto)}</small>
              </button>`,
              )
              .join('')}
          </div>
          <div class="faixa grey" id="sim-faixa" role="status" aria-live="polite">
            <span class="farol"></span>
            <div class="txt">
              <strong id="sim-faixa-titulo">SIMULAÇÃO</strong>
              <small id="sim-faixa-sub">Carregando cenário.</small>
            </div>
          </div>
          <div class="sim-explica">
            <h3>O que o sistema faz</h3>
            <p id="sim-explica-texto"></p>
          </div>
          <div class="banner-fov" id="sim-fov" hidden>
            <strong>FOV</strong><span>Delimitação aproximada e conservadora; a faixa amarela cresce para não subestimar o risco.</span>
          </div>
        </div>
      </div>
    </section>

    <section class="shell" aria-labelledby="titulo-numeros">
      <div class="secao-head">
        <h2 id="titulo-numeros">B · Números dos relatórios</h2>
        <span>dados reais</span>
      </div>
      <div class="resultados" id="resultados">
        <div class="vazio"><strong>Carregando números…</strong></div>
      </div>
      <p class="rodape-honesto">
        Validado em vídeo sintético e demonstração controlada; não substitui certificação de segurança.
      </p>
    </section>
  `;

  const stage = raiz.querySelector<HTMLElement>('#sim-stage')!;
  const canvas = raiz.querySelector<HTMLCanvasElement>('#sim-canvas')!;
  const ctx = canvas.getContext('2d');
  const faixa = raiz.querySelector<HTMLElement>('#sim-faixa')!;
  const faixaTitulo = raiz.querySelector<HTMLElement>('#sim-faixa-titulo')!;
  const faixaSub = raiz.querySelector<HTMLElement>('#sim-faixa-sub')!;
  const explica = raiz.querySelector<HTMLElement>('#sim-explica-texto')!;
  const fovBox = raiz.querySelector<HTMLElement>('#sim-fov')!;
  const tabs = Array.from(raiz.querySelectorAll<HTMLButtonElement>('.sim-tab'));
  if (!ctx) throw new Error('canvas indisponível');

  let cenario: Cenario = 'invasao';
  let vivo = true;
  let raf = 0;
  const inicio = performance.now();
  let ultimoEstado = '';

  function aplicarCenario(): void {
    explica.textContent = TEXTOS[cenario].explicacao;
    fovBox.hidden = cenario !== 'fov';
    for (const b of tabs) {
      b.setAttribute('aria-pressed', String(b.dataset.c === cenario));
    }
  }

  function laco(): void {
    if (!vivo) return;
    const t = (performance.now() - inicio) / 1000;
    const f = cenarioView(cenario, t);
    ajustarCanvas(canvas, f);
    desenhar(ctx!, f, true);

    let chave = 'grey';
    if (f.estado === 'indeterminate' || f.nivel === 'none') {
      faixa.className = 'faixa grey';
      faixaTitulo.textContent = 'RISCO NÃO AVALIADO';
      faixaSub.textContent = 'Carga perdida: sem altura confiável, clipe seria gravado. ';
      chave = 'grey';
    } else if (f.nivel === 'red') {
      faixa.className = 'faixa danger';
      faixaTitulo.textContent = 'ALERTA';
      faixaSub.textContent = 'Pessoa dentro do raio de queda — clipe seria gravado.';
      chave = 'red';
    } else if (f.nivel === 'yellow') {
      faixa.className = 'faixa warn';
      faixaTitulo.textContent = 'AVISO';
      faixaSub.textContent = 'Pessoa na faixa de atuação; aproximação monitorada.';
      chave = 'yellow';
    } else {
      faixa.className = 'faixa ok';
      faixaTitulo.textContent = 'MONITORANDO';
      faixaSub.textContent = 'Nenhuma pessoa na zona de risco.';
      chave = 'green';
    }
    if (chave !== ultimoEstado) {
      ultimoEstado = chave;
      faixa.setAttribute(
        'aria-label',
        `Simulação: ${faixaTitulo.textContent}. ${faixaSub.textContent}`,
      );
    }
    raf = requestAnimationFrame(laco);
  }

  const aoClicar = (ev: Event): void => {
    const b = (ev.target as HTMLElement).closest<HTMLButtonElement>('.sim-tab');
    if (!b) return;
    cenario = b.dataset.c as Cenario;
    aplicarCenario();
  };
  raiz.addEventListener('click', aoClicar);

  const observador = new ResizeObserver(() => {
    const f = cenarioView(cenario, 0);
    ajustarCanvas(canvas, f);
    desenhar(ctx!, f, true);
  });
  observador.observe(stage);

  aplicarCenario();
  raf = requestAnimationFrame(laco);

  // ---- números reais ----
  const alvo = raiz.querySelector<HTMLElement>('#resultados')!;
  try {
    const r = await carregarResultados();
    alvo.innerHTML = r.itens.map(cartaoResultado).join('');
  } catch {
    alvo.innerHTML = `
      <div class="vazio">
        <strong>Números indisponíveis.</strong><br>
        Rode <code>tools/exportar_web.py</code> para gerar <code>data/resultados.json</code>.
      </div>`;
  }

  return () => {
    vivo = false;
    cancelAnimationFrame(raf);
    observador.disconnect();
    raiz.removeEventListener('click', aoClicar);
  };
}
