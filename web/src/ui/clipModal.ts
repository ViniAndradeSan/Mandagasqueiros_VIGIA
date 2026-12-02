import { esc } from './dom.ts';

let dialog: HTMLDialogElement | null = null;
let video: HTMLVideoElement | null = null;
let tituloEl: HTMLElement | null = null;
let subEl: HTMLElement | null = null;
let vazioEl: HTMLElement | null = null;

function garantir(): void {
  if (dialog) return;
  dialog = document.createElement('dialog');
  dialog.className = 'clip';
  dialog.innerHTML = `
    <div class="clip-head">
      <div>
        <strong data-titulo>Clipe do alerta</strong>
        <small data-sub></small>
      </div>
      <button class="btn ghost pequeno" data-fechar aria-label="Fechar clipe">Fechar</button>
    </div>
    <video class="clip-video" data-video controls playsinline preload="metadata"></video>
    <div class="vazio" data-vazio hidden></div>
    <div class="clip-foot">Clipe curto gerado pelo motor no momento do alerta. Sem áudio.</div>
  `;
  document.body.append(dialog);
  video = dialog.querySelector<HTMLVideoElement>('[data-video]');
  tituloEl = dialog.querySelector<HTMLElement>('[data-titulo]');
  subEl = dialog.querySelector<HTMLElement>('[data-sub]');
  vazioEl = dialog.querySelector<HTMLElement>('[data-vazio]');
  dialog.querySelector('[data-fechar]')?.addEventListener('click', () => dialog?.close());
  dialog.addEventListener('click', (ev) => {
    if (ev.target === dialog) dialog?.close();
  });
  dialog.addEventListener('close', () => {
    if (video) {
      video.pause();
      video.removeAttribute('src');
      video.load();
      video.hidden = false;
      if (vazioEl) vazioEl.hidden = true;
    }
  });
  video?.addEventListener('error', () => {
    if (!video?.getAttribute('src')) return;
    video.pause();
    video.hidden = true;
    if (vazioEl) {
      vazioEl.hidden = false;
      vazioEl.innerHTML =
        '<strong>Clipe ainda indisponível.</strong><br>O motor pode estar gravando o trecho. Tente de novo em alguns segundos.';
    }
  });
}

export function abrirClipe(url: string, titulo: string, sub: string): void {
  garantir();
  if (!dialog || !video || !vazioEl) return;
  vazioEl.hidden = true;
  video.hidden = false;
  video.src = url;
  if (tituloEl) tituloEl.textContent = titulo;
  if (subEl) subEl.textContent = sub;
  dialog.showModal();
  void video.play().catch(() => {
    /* o usuário pode apertar play; alguns navegadores bloqueiam autoplay com som */
  });
}

export function abrirClipeIndisponivel(titulo: string, mensagem: string): void {
  garantir();
  if (!dialog || !video || !vazioEl) return;
  video.pause();
  video.removeAttribute('src');
  video.load();
  video.hidden = true;
  vazioEl.hidden = false;
  vazioEl.innerHTML = `<strong>${esc(titulo)}</strong><br>${esc(mensagem)}`;
  if (tituloEl) tituloEl.textContent = 'Clipe do alerta';
  if (subEl) subEl.textContent = '';
  dialog.showModal();
}
