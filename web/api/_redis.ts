import { Redis } from '@upstash/redis';

function limparEnv(nome: string): string {
  const bruto = process.env[nome]?.trim() ?? '';
  let valor = bruto;

  // Aceita entradas exportadas como "NOME=https://..." ou com aspas.
  if (valor.startsWith(`${nome}=`)) {
    valor = valor.slice(nome.length + 1).trim();
  }
  if (
    (valor.startsWith('"') && valor.endsWith('"')) ||
    (valor.startsWith("'") && valor.endsWith("'"))
  ) {
    valor = valor.slice(1, -1).trim();
  }
  return valor;
}

const url =
  limparEnv('KV_REST_API_URL') ||
  limparEnv('UPSTASH_REDIS_REST_URL') ||
  '';
const token =
  limparEnv('KV_REST_API_TOKEN') ||
  limparEnv('UPSTASH_REDIS_REST_TOKEN') ||
  '';

if (!url.startsWith('https://')) {
  throw new Error('Redis inválido: use KV_REST_API_URL/UPSTASH_REDIS_REST_URL com URL HTTPS REST');
}
if (!token) {
  throw new Error('Redis inválido: token REST ausente');
}

export const redis = new Redis({ url, token });

/** Comparação em tempo constante para não vazar o token por timing. */
export function autorizado(req: Request): boolean {
  const esperado = `Bearer ${process.env.INGEST_TOKEN ?? ''}`;
  const recebido = req.headers.get('authorization') ?? '';
  if (!process.env.INGEST_TOKEN) return false;
  if (recebido.length !== esperado.length) return false;
  let d = 0;
  for (let i = 0; i < recebido.length; i++) {
    d |= recebido.charCodeAt(i) ^ esperado.charCodeAt(i);
  }
  return d === 0;
}
