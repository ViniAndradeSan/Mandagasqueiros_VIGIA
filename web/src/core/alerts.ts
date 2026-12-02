import type { AlertaView } from '../types.ts';

/**
 * Deduplicação por id. Histórico carregado ao conectar NÃO deve vibrar/toast:
 * o chamador marca `historico=true` e apenas adiciona à lista.
 */
export class AlertTracker {
  private vistos = new Set<string>();

  novos(lista: AlertaView[], filtro?: (a: AlertaView) => boolean): AlertaView[] {
    const out: AlertaView[] = [];
    for (const a of lista) {
      if (this.vistos.has(a.id)) continue;
      if (filtro && !filtro(a)) continue;
      this.vistos.add(a.id);
      out.push(a);
    }
    return out;
  }

  marcarTudo(lista: AlertaView[]): void {
    for (const a of lista) this.vistos.add(a.id);
  }

  reset(): void {
    this.vistos.clear();
  }

  get tamanho(): number {
    return this.vistos.size;
  }
}
