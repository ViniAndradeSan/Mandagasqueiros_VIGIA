import './styles.css';
import { carregarPorId } from './core/data.ts';
import { montarHub } from './ui/hub.ts';
import { montarCamera } from './ui/camera.ts';
import { montarTestes } from './ui/tests.ts';
import { montarSobre } from './ui/about.ts';
import { montarStatus } from './ui/status.ts';
import { q } from './ui/dom.ts';

const app = q<HTMLDivElement>('#app');
let limpar: (() => void) | null = null;
let geracao = 0;

app.innerHTML = `
  <a class="skip" href="#conteudo">Pular para o conteúdo</a>
  <header class="topbar">
    <div class="shell topbar-in">
      <a class="brand" href="#/" aria-label="V.I.G.I.A. — início">
        <span class="marca" aria-hidden="true">◈</span>
        <span>V.I.G.I.A.<small>Visão Inteligente para Gestão de Içamento e Alertas</small></span>
      </a>
      <nav class="nav" aria-label="Navegação principal">
        <a href="#/" data-nav="cams">Câmeras</a>
        <a href="#/testes" data-nav="testes">Testes</a>
        <a href="#/sobre" data-nav="sobre">Sobre</a>
      </nav>
    </div>
  </header>
  <main id="conteudo" tabindex="-1"></main>
  <footer>
    <div class="shell">
      <span>V.I.G.I.A. · visão computacional para segurança de içamento · Demo Day 2026</span>
      <span><a href="#/testes">Testes e limites</a> · <a href="#/sobre">Sobre</a></span>
    </div>
  </footer>
`;

const conteudo = q<HTMLElement>('#conteudo');

function ativarNav(chave: string): void {
  for (const a of document.querySelectorAll<HTMLAnchorElement>('.nav a')) {
    if (a.dataset.nav === chave) a.setAttribute('aria-current', 'page');
    else a.removeAttribute('aria-current');
  }
}

function carregando(titulo: string): void {
  conteudo.innerHTML = `
    <section class="shell" style="padding:60px 0 90px">
      <div class="vazio"><strong>${titulo}</strong><br>Carregando os dados da demonstração.</div>
    </section>`;
}

function erro(mensagem: string): void {
  conteudo.innerHTML = `
    <section class="shell" style="padding:60px 0 90px">
      <div class="vazio">
        <strong>Não foi possível abrir esta câmera.</strong><br>
        ${mensagem}<br><br>
        <a class="btn" href="#/">Voltar ao hub</a>
      </div>
    </section>`;
}

function rotear(): void {
  const g = ++geracao;
  limpar?.();
  limpar = null;

  const hash = location.hash.replace(/^#\/?/, '');
  const partes = hash.split('/').filter(Boolean);
  const rota = partes[0] ?? '';
  window.scrollTo({ top: 0, behavior: 'auto' });

  if (rota === '') {
    ativarNav('cams');
    document.title = 'V.I.G.I.A. — Segurança de içamento';
    carregando('Abrindo as câmeras…');
    void montarHub(conteudo)
      .then((fn) => {
        if (g !== geracao) {
          fn();
          return;
        }
        limpar = fn;
      })
      .catch(() => {
        if (g !== geracao) return;
        erro('O manifest de dados não respondeu. Rode o checador de dados.');
      });
    return;
  }

  if (rota === 'cam' && partes[1]) {
    ativarNav('cams');
    const id = decodeURIComponent(partes[1]);
    document.title = `Câmera · V.I.G.I.A.`;
    carregando('Abrindo a câmera…');
    void carregarPorId(id)
      .then(({ cam, dados }) => {
        if (g !== geracao) return;
        document.title = `${cam.nome} · V.I.G.I.A.`;
        limpar = montarCamera(conteudo, cam, dados);
      })
      .catch((e: unknown) => {
        if (g !== geracao) return;
        erro(e instanceof Error ? e.message : 'câmera desconhecida.');
      });
    return;
  }

  if (rota === 'testes') {
    ativarNav('testes');
    document.title = 'Testes e limites · V.I.G.I.A.';
    void montarTestes(conteudo)
      .then((fn) => {
        if (g !== geracao) {
          fn();
          return;
        }
        limpar = fn;
      })
      .catch(() => {
        if (g !== geracao) return;
        erro('A página de testes não carregou.');
      });
    return;
  }

  if (rota === 'sobre') {
    ativarNav('sobre');
    document.title = 'Sobre · V.I.G.I.A.';
    limpar = montarSobre(conteudo);
    return;
  }

  if (rota === 'status') {
    ativarNav('');
    document.title = 'Status · V.I.G.I.A.';
    limpar = montarStatus(conteudo);
    return;
  }

  ativarNav('');
  document.title = 'Não encontrado · V.I.G.I.A.';
  conteudo.innerHTML = `
    <section class="shell" style="padding:60px 0 90px">
      <div class="vazio">
        <strong>Página não encontrada.</strong><br>
        <a class="btn" href="#/" style="margin-top:12px">Voltar ao hub</a>
      </div>
    </section>`;
}

window.addEventListener('hashchange', rotear);
rotear();
