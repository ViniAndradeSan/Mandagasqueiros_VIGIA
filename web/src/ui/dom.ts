export function q<T extends Element>(sel: string, root: ParentNode = document): T {
  const el = root.querySelector<T>(sel);
  if (!el) throw new Error(`elemento não encontrado: ${sel}`);
  return el;
}

export function qa<T extends Element>(sel: string, root: ParentNode = document): T[] {
  return Array.from(root.querySelectorAll<T>(sel));
}

export function esc(s: string | number | null | undefined): string {
  return String(s ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

export function criar<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  classe?: string,
  html?: string,
): HTMLElementTagNameMap[K] {
  const el = document.createElement(tag);
  if (classe) el.className = classe;
  if (html !== undefined) el.innerHTML = html;
  return el;
}

let toastTimer = 0;

export function toast(mensagem: string, tipo: 'info' | 'alerta' = 'info'): void {
  let box = document.querySelector<HTMLDivElement>('#toast');
  if (!box) {
    box = criar('div');
    box.id = 'toast';
    box.setAttribute('role', 'status');
    box.setAttribute('aria-live', 'polite');
    document.body.append(box);
  }
  const item = criar('div', `toast-item ${tipo}`, esc(mensagem));
  box.append(item);
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    item.classList.add('sai');
    window.setTimeout(() => item.remove(), 300);
  }, 5200);
}

export function vibrar(): void {
  try {
    navigator.vibrate?.([200, 100, 200]);
  } catch {
    /* iPhone não vibra via web */
  }
}

export function selo(texto: string, tom: 'ao-vivo' | 'replay' | 'cinza' = 'replay'): string {
  return `<span class="selo ${tom}"><i aria-hidden="true"></i>${esc(texto)}</span>`;
}

export function pontoNivel(nivel: string): string {
  const cor =
    nivel === 'r' || nivel === 'red'
      ? 'red'
      : nivel === 'y' || nivel === 'yellow'
        ? 'yellow'
        : nivel === 'g' || nivel === 'green'
          ? 'green'
          : 'grey';
  return `<span class="ponto ${cor}" aria-hidden="true"></span>`;
}

export function rotuloNivel(nivel: string): string {
  if (nivel === 'r' || nivel === 'red') return 'ALERTA';
  if (nivel === 'y' || nivel === 'yellow') return 'AVISO';
  if (nivel === 'g' || nivel === 'green') return 'MONITORANDO';
  return 'RISCO NÃO AVALIADO';
}
