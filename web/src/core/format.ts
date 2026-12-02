export const SINAIS: Record<string, string> = {
  strong_sway: 'Balanço forte',
  people_grouped: 'Pessoas agrupadas',
  load_descending_fast: 'Carga descendo rápido',
};

export const NOMES_ESTADO: Record<string, string> = {
  monitoring: 'Monitorando',
  intrusion_detected: 'Alerta',
  indeterminate: 'Risco não avaliado',
};

export function sinal(nome: string): string {
  return SINAIS[nome] ?? nome.replaceAll('_', ' ');
}

export function segundos(ms: number, casas = 1): string {
  return `${(ms / 1000).toLocaleString('pt-BR', {
    minimumFractionDigits: casas,
    maximumFractionDigits: casas,
  })} s`;
}

export function relogio(ms: number): string {
  const total = Math.max(0, ms / 1000);
  const m = Math.floor(total / 60);
  const s = total - m * 60;
  return `${String(m).padStart(2, '0')}:${s.toFixed(1).padStart(4, '0')}`;
}

export function num(v: number | null | undefined, casas = 2, sufixo = ''): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return `${v.toLocaleString('pt-BR', {
    minimumFractionDigits: casas,
    maximumFractionDigits: casas,
  })}${sufixo}`;
}

export function inteiro(v: number | null | undefined): string {
  if (v === null || v === undefined || Number.isNaN(v)) return '—';
  return v.toLocaleString('pt-BR');
}

export function nivelRotulo(nivel: string): string {
  return (
    {
      red: 'Vermelho',
      yellow: 'Amarelo',
      green: 'Verde',
      none: 'Sem risco',
      r: 'Vermelho',
      y: 'Amarelo',
      g: 'Verde',
      u: 'Não avaliada',
    }[nivel] ?? nivel
  );
}

export function agora(): string {
  return new Date().toLocaleTimeString('pt-BR', {
    hour: '2-digit',
    minute: '2-digit',
    second: '2-digit',
  });
}
