import 'server-only';
import { z } from 'zod';
import { uuid } from './auth';
const nonnegative=z.number().int().nonnegative();
export const runSchema=z.object({run_id:uuid,camera_id:z.string().max(80),source_mode:z.enum(['simulation','video','camera']),created_at:z.string().datetime(),finished_at:z.string().datetime().nullable()});
export const statusSchema=z.object({run:runSchema,state:z.enum(['waiting','receiving','stale','finished']),latest_frame_id:nonnegative.nullable(),last_telemetry_at:z.string().datetime().nullable(),telemetry_age_s:z.number().nullable(),stale_after_s:z.number(),alerts_count:nonnegative,metrics_available:z.boolean()});
const assessment=z.enum(['homography_2d','unavailable','geo3d_altura_medida','geo3d_pendulum','geo3d_pendulum+scale']);
const signals=z.array(z.enum(['strong_sway','people_grouped','load_descending_fast']));
const scale=z.object({person_height_px:z.number(),source:z.enum(['homography_local_scale','homography_human_scale','homography_default'])});
export const alertSchema=z.object({run_id:uuid,event_id:uuid,received_at:z.string().datetime(),event:z.object({frame_id:nonnegative,timestamp_ms:nonnegative,person_ids:z.array(nonnegative),level:z.literal('red'),assessment,approximate:z.boolean(),scale,swing_radius_m:z.number(),load_moving:z.boolean(),unassessed_people:nonnegative,signals,clip:z.string().nullable().optional()})});
const point=z.tuple([z.number(),z.number()]);
const box=z.tuple([z.number(),z.number(),z.number(),z.number()]);
const tracking=z.enum(['tracking','lost']);
export const latestSchema=z.object({stale:z.boolean(),run_finished:z.boolean(),telemetry:z.object({run_id:uuid,received_at:z.string().datetime(),frame:z.object({frame_id:nonnegative,timestamp_ms:nonnegative,
  vision:z.object({load:z.object({bbox:box,status:tracking,velocity_px_s:point}),hook:z.object({point:point.nullable(),status:tracking}),people:z.array(z.object({id:z.number().int(),bbox:box,foot_point:point}))}),
  risk:z.object({scale,zones:z.array(z.object({level:z.enum(['red','yellow']),polygon:z.array(z.array(point))})),risk:z.object({status:z.enum(['monitoring','intrusion_detected','indeterminate']),level:z.enum(['red','yellow','green','none']),person_ids:z.array(nonnegative),assessment}),signals,unassessed_person_ids:z.array(z.number().int())}),
  depth:z.object({prumo_m:z.number().nullable().optional(),escala_m:z.number().nullable().optional(),final_m:z.number().nullable().optional(),peso_escala:z.number(),erro_h_m:z.number(),prumo_ok:z.boolean(),largura_px:z.number(),metodo:assessment}).nullable().optional()
})})});
export const metricsSchema=z.object({run_id:uuid,received_at:z.string().datetime(),metrics:z.object({video:z.string(),frames:nonnegative,alertas_criticos:nonnegative,fps_medio:z.number().nullable(),pct_indeterminado:z.number(),pct_aproximado:z.number(),angulo_max_observado_deg:z.number().nullable(),cobertura_balanco_pct:z.number().nullable(),escala_px_por_m:z.number(),escala_fonte:z.string(),modelo:z.string(),imgsz:nonnegative,largura_carga_m:z.number(),video_processado:z.string().nullable().optional(),profundidade:z.object({metodo:z.string(),pct_fusao_escala:z.number(),pct_prumo_congelado:z.number(),pct_escala_descartada:z.number(),erro_altura_admitido_m:z.number(),erro_altura_medio_m:z.number().nullable().optional()}).nullable().optional()})});
export type Alert= z.infer<typeof alertSchema>;
