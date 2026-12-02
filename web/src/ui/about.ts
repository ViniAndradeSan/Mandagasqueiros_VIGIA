import { esc } from './dom.ts';

export function montarSobre(raiz: HTMLElement): () => void {
  raiz.innerHTML = `
    <section class="pagina-titulo shell">
      <div class="eyebrow">Sobre</div>
      <h1>Geometria, não adivinhação.</h1>
      <p>
        O V.I.G.I.A. transforma um vídeo fixo em uma estimativa conservadora do volume de
        risco no chão. O motor é determinístico: as mesmas leituras produzem o mesmo alerta.
      </p>
    </section>

    <section class="shell" aria-labelledby="titulo-pipe">
      <div class="secao-head">
        <h2 id="titulo-pipe">Pipeline</h2>
        <span>do pixel ao celular</span>
      </div>
      <div class="pipeline">
        <div class="pipe-step"><b>01</b><strong>Câmera fixa</strong><small>Um enquadramento calibrado; sem PTZ e sem movimento de câmera.</small></div>
        <div class="pipe-step"><b>02</b><strong>Detecção e tracking</strong><small>YOLO encontra pessoas, carga e gancho; o rastreador mantém IDs entre quadros.</small></div>
        <div class="pipe-step"><b>03</b><strong>Homografia e 3D</strong><small>O plano do chão é mapeado; a altura da carga é estimada por gancho, prumo e sombra.</small></div>
        <div class="pipe-step"><b>04</b><strong>Zona conservadora</strong><small>O raio de queda é projetado no chão e alargado pela incerteza de altura.</small></div>
        <div class="pipe-step"><b>05</b><strong>Alerta + clipe</strong><small>Intrusão confirmada gera evento, clipe curto e telemetria.</small></div>
        <div class="pipe-step"><b>06</b><strong>API → celular</strong><small>O site lê replay ou telemetria; sem login e sem instalar aplicativo.</small></div>
      </div>
    </section>

    <section class="shell" aria-labelledby="titulo-limites">
      <div class="secao-head">
        <h2 id="titulo-limites">Limites, sem letra miúda</h2>
        <span>honestidade técnica</span>
      </div>
      <div class="limites">
        <div class="bom">
          <h2>O que ele faz</h2>
          <ul>
            <li>Mostra pessoas, carga, gancho e zonas em tempo real ou replay.</li>
            <li>Fica cinza quando não tem quadro novo ou não consegue avaliar o risco.</li>
            <li>Marca o alerta com horário, sinais e clipe curto para revisão.</li>
            <li>Funciona em celular comum, sem app e sem login.</li>
            <li>Expõe as leituras do motor no modo técnico.</li>
          </ul>
        </div>
        <div>
          <h2>O que ele não faz</h2>
          <ul>
            <li>Não certifica segurança nem substitui procedimento, inspeção ou responsável técnico.</li>
            <li>Não promete precisão em qualquer câmera, lente, clima ou iluminação.</li>
            <li>Não usa LLM para decidir risco: a regra é geométrica e determinística.</li>
            <li>Não publica vídeo ao vivo na internet; o ao vivo é telemetria sobre fundo escuro.</li>
            <li>Não inventa número: o que não foi medido aparece como não avaliado.</li>
          </ul>
        </div>
      </div>
    </section>

    <section class="shell" aria-labelledby="titulo-fov">
      <div class="secao-head">
        <h2 id="titulo-fov">Campo de visão e incerteza</h2>
        <span>por que a faixa amarela existe</span>
      </div>
      <div class="tech-grid">
        <div class="tech-card">
          <h3>FOV calibrado</h3>
          <p style="color:var(--mut);font-size:13px;line-height:1.6">
            A lente é calibrada e o gancho aparece no quadro. A altura usa a geometria do
            gancho e o prumo; a zona vermelha fica mais próxima do raio real.
          </p>
        </div>
        <div class="tech-card">
          <h3>FOV não calibrado</h3>
          <p style="color:var(--mut);font-size:13px;line-height:1.6">
            O gancho pode ficar na sombra da carga. O sistema usa o prumo e alarga a faixa
            amarela. A página mostra o banner de delimitação aproximada — não esconde a
            incerteza.
          </p>
        </div>
        <div class="tech-card">
          <h3>Carga perdida</h3>
          <p style="color:var(--mut);font-size:13px;line-height:1.6">
            Sem carga rastreada não existe altura confiável. O estado vira
            <strong style="color:var(--tx)">indeterminate</strong>, a faixa fica cinza e
            nenhum verde é exibido.
          </p>
        </div>
      </div>
      <p class="rodape-honesto">
        Validação em vídeo sintético e demonstração controlada. Nenhuma métrica desta página
        deve ser lida como certificação ou garantia de desempenho em outro canteiro.
      </p>
    </section>

    <section class="shell" aria-labelledby="titulo-privacidade">
      <div class="secao-head">
        <h2 id="titulo-privacidade">Privacidade e escopo</h2>
        <span>demonstração</span>
      </div>
      <div class="painel">
        <div class="painel-body" style="color:var(--mut);font-size:13.5px;line-height:1.7">
          <p>
            O site público mostra apenas clipes de demonstração gerados para o Demo Day.
            A câmera ao vivo envia <strong style="color:var(--tx-soft)">telemetria</strong>
            (caixas, zonas e leituras), não o vídeo. O acesso à API de escrita exige token
            e fica no notebook da mesa.
          </p>
          <p style="margin-top:10px">
            Contato do projeto: equipe V.I.G.I.A. · ${esc('Demo Day 2026')}.
          </p>
        </div>
      </div>
    </section>
  `;
  return () => {};
}
