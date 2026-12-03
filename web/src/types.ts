export type Nivel = 'r' | 'y' | 'g' | 'u';
export type Estado = 'monitoring' | 'intrusion_detected' | 'indeterminate';
export type NivelRisco = 'green' | 'yellow' | 'red' | 'none';
export type Modo = 'replay' | 'ao_vivo';

export interface FovInfo {
  graus?: number | null;
  fonte?: string | null;
  calibrado?: boolean | null;
  incerteza_graus?: number | null;
  aviso?: string | null;
}

export interface TecLeituras {
  z?: number | null;
  zp?: number | null;
  zg?: number | null;
  src?: string | null;
  S?: number | null;
  m?: number | null;
}

/** Frame compacto de `data/<cam>.json` (exportado do motor). */
export interface FrameData {
  t: number;
  p: [number, number, number, number, number, number, number, Nivel][];
  z: { l: 'r' | 'y'; poly: [number, number][][] }[];
  L: [number, number, number, number] | null;
  H: [number, number] | null;
  st: Estado;
  lv: NivelRisco;
  ids: number[];
  sg: string[];
  d: TecLeituras;
  m: number | null;
}

export interface AlertaData {
  id: string;
  t: number;
  pessoas: number[];
  nivel: string;
  sinais: string[];
  raio_balanco_m?: number | null;
  assessment?: string | null;
  clip?: string | null;
}

export interface CamMetaInfo {
  id: string;
  video: string;
  thumb: string;
  thumb_ini?: number;
  w: number;
  h: number;
  fps: number;
  duracao_s: number;
  fov: FovInfo;
  motor: { fps_medio?: number | null; modelo?: string | null; imgsz?: number | null };
}

export interface CamData {
  meta: CamMetaInfo;
  frames: FrameData[];
  alertas: AlertaData[];
  resumo: {
    frames?: number | null;
    alertas_criticos?: number | null;
    fps_medio?: number | null;
    pct_indeterminado?: number | null;
    angulo_max_deg?: number | null;
  };
  linha_tempo: [number, number, string][];
}

export interface CamMeta {
  id: string;
  nome: string;
  local: string;
  modo: Modo;
  dados?: string;
  startAt_s?: number;
  fallback?: string;
  selo?: string;
  camera_id?: string;
  live_w?: number;
  live_h?: number;
}

export interface Manifest {
  versao: string;
  cameras: CamMeta[];
}

/** O que o overlay consome, venha de replay ou de telemetria ao vivo. */
export interface FrameView {
  t: number;
  w: number;
  h: number;
  pessoas: {
    id: number;
    bbox: [number, number, number, number];
    pe: [number, number];
    nivel: Nivel;
  }[];
  zonas: { l: 'r' | 'y'; poly: [number, number][][] }[];
  carga: [number, number, number, number] | null;
  gancho: [number, number] | null;
  estado: Estado;
  nivel: NivelRisco;
  sinais: string[];
  tec: TecLeituras;
  fov: FovInfo;
  semImagem: boolean;
  snapshot_url?: string | null;
  idade_s?: number | null;
}

export interface AlertaView extends AlertaData {
  isLive?: boolean;
}

export interface HubCam {
  id: string;
  nome: string;
  local: string;
  modo: Modo;
  selo: string;
  thumb: string;
  thumb_ini: number;
  duracao_s: number;
  linha_tempo: [number, number, string][];
  alertas_n: number;
  dados?: string;
  camera_id?: string;
  live_w?: number;
  live_h?: number;
}

/** Telemetria crua da API local (subconjunto do contrato 0.4.0). */
export interface TelemetryFrame {
  timestamp_ms: number;
  vision: {
    load: { bbox: [number, number, number, number]; status: string };
    hook: { point: [number, number] | null; status: string };
    people: { id: number; bbox: [number, number, number, number]; foot_point: [number, number] }[];
  };
  risk: {
    zones: { level: 'red' | 'yellow'; polygon: [number, number][][] }[];
    risk: { status: Estado; level: NivelRisco; person_ids: number[] };
    signals: string[];
    unassessed_person_ids: number[];
  };
  depth?: {
    final_m?: number | null;
    prumo_m?: number | null;
    gancho_m?: number | null;
    fonte_altura?: string | null;
    S_gancho_m?: number | null;
  } | null;
  fov?: FovInfo | null;
  margem_conservadora_m?: number | null;
}

export interface LivePayload {
  ok: boolean;
  frame: FrameView | null;
  stale: boolean;
  idade_s: number | null;
  alertas: AlertaView[];
}
