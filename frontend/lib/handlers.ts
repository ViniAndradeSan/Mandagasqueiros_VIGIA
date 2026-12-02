import 'server-only';
import { z } from 'zod';
import { authorizeRun, demoEnabled, requireSession, sessionToken, uuid, type Session, type Grant } from './auth';
import { checkRevoked } from './auth-store';
import { revalidateWorker } from './association';
import { alertSchema, latestSchema, metricsSchema, runSchema, statusSchema, type Alert } from './contracts';
import { failure, HttpError, json, methodNotAllowed } from './errors';
import { getJson, integer, validateRange, validateIfRange } from './upstream';
import { clipResponse } from './clip';

export type Endpoint='runs'|'status'|'telemetry'|'alerts'|'metrics'|'clip';
function query(request:Request,kind:Endpoint):{run_id?:string;offset?:string;limit?:string} {
  const raw=new URL(request.url).searchParams;
  const allowed=kind==='runs'?[]:kind==='alerts'?['run_id','offset','limit']:['run_id'];
  for(const key of raw.keys()) if(!allowed.includes(key) || raw.getAll(key).length!==1) throw new HttpError(400,'invalid_query');
  if(kind==='runs') return {};
  const run=uuid.safeParse(raw.get('run_id'));
  if(!run.success) throw new HttpError(400,'invalid_query');
  const parsed:{run_id:string;offset?:string;limit?:string}={run_id:run.data};
  if(kind==='alerts') {
    parsed.offset=String(integer(raw.get('offset')??'0',1_000_000));
    const limit=integer(raw.get('limit')??'50',100);if(limit<1) throw new HttpError(400,'invalid_query');
    parsed.limit=String(limit);
  }
  return parsed;
}
async function verifyRun(grant:Grant,signal:AbortSignal) {
  const runs=await getJson('runs',{},z.array(runSchema),undefined,signal);
  const run=runs.find(r=>r.run_id===grant.run_id);
  if(!run) throw new HttpError(404,'not_found');
  if(run.camera_id!==grant.camera_id) throw new HttpError(403,'assignment_mismatch');
  return run;
}
function sameRun(value:{run_id:string},runId:string) {if(value.run_id!==runId) throw new HttpError(502,'invalid_upstream');}
function viewAlert(session:Session,grant:Grant,a:Alert) {
  if(session.role==='supervisor') return {run_id:a.run_id,event_id:a.event_id,received_at:a.received_at,event:{...a.event,clip:undefined,clip_available:!!a.event.clip}};
  if(!a.event.person_ids.includes(grant.track_id!)) return null;
  return {run_id:a.run_id,event_id:a.event_id,event:{frame_id:a.event.frame_id,timestamp_ms:a.event.timestamp_ms,
    person_ids:[grant.track_id],level:a.event.level,assessment:a.event.assessment,approximate:a.event.approximate}};
}
export function handler(kind:Endpoint) {
  return async(request:Request,eventId?:string):Promise<Response>=>{
    try {
      if(request.method!=='GET') return methodNotAllowed();
      const session=requireSession(request);
      if(demoEnabled())await checkRevoked(sessionToken(request));
      const q=query(request,kind);
      if(kind==='runs') {
        // No assignments: no reason to consult upstream at all.
        if(!session.grants.length) return json([]);
        const runs=await getJson('runs',{},z.array(runSchema),undefined,request.signal);
        return json(runs.filter(r=>session.grants.some(g=>g.run_id===r.run_id&&g.camera_id===r.camera_id)));
      }
      const runId=q.run_id!;const grant=authorizeRun(session,runId);
      if((kind==='clip'||kind==='metrics') && session.role!=='supervisor') throw new HttpError(403,'forbidden');
      let range:string|undefined;
      let ifRange:string|undefined;
      if(kind==='clip') {
        const event=uuid.safeParse(eventId);if(!event.success) throw new HttpError(400,'invalid_event');eventId=event.data;
        range=validateRange(request.headers.get('range'));
        ifRange=validateIfRange(request.headers.get('if-range'));
      }
      await verifyRun(grant,request.signal);
      const personal=demoEnabled()&&session.role==='worker'?await revalidateWorker(session,grant,request.signal):undefined;
      if(kind==='clip') {
        const alert=await getJson('event',{run_id:runId},alertSchema,eventId,request.signal);
        sameRun(alert,runId);if(alert.event_id!==eventId) throw new HttpError(502,'invalid_upstream');
        return await clipResponse(runId,eventId!,range,request.signal,ifRange);
      }
      if(kind==='status') {
        const status=personal?.status??await getJson('status',{run_id:runId},statusSchema,undefined,request.signal);
        sameRun(status.run,runId);if(status.run.camera_id!==grant.camera_id) throw new HttpError(502,'invalid_upstream');
        return json(session.role==='supervisor'?status:{run:status.run,state:status.state,last_telemetry_at:status.last_telemetry_at,telemetry_age_s:status.telemetry_age_s,stale_after_s:status.stale_after_s});
      }
      if(kind==='telemetry') {
        const latest=personal?.latest??await getJson('telemetry/latest',{run_id:runId},latestSchema,undefined,request.signal);
        sameRun(latest.telemetry,runId);
        if(session.role==='supervisor') return json(latest);
        const status=personal?.status??await getJson('status',{run_id:runId},statusSchema,undefined,request.signal);sameRun(status.run,runId);
        if(status.run.camera_id!==grant.camera_id) throw new HttpError(502,'invalid_upstream');
        const frame=latest.telemetry.frame;
        const visible=frame.vision.people.some(p=>p.id===grant.track_id);
        const current=status.state==='receiving'&&!latest.stale&&!latest.run_finished&&visible&&frame.risk.risk.status!=='indeterminate'&&!frame.risk.unassessed_person_ids.includes(grant.track_id!);
        return json({run_id:runId,frame_id:frame.frame_id,timestamp_ms:frame.timestamp_ms,state:status.state,
          personal_assessment:!current?'not_evaluable':frame.risk.risk.person_ids.includes(grant.track_id!)?'critical':'no_personal_alert_confirmed'});
      }
      if(kind==='metrics') {
        const metrics=await getJson('metrics',{run_id:runId},metricsSchema,undefined,request.signal);sameRun(metrics,runId);
        // Do not expose machine filenames, even to scoped supervisors.
        const {video,modelo,video_processado,...fields}=metrics.metrics;
        return json({run_id:runId,received_at:metrics.received_at,metrics:fields});
      }
      const raw=await getJson('alerts',q,z.array(alertSchema).max(Number(q.limit)),undefined,request.signal);
      for(const item of raw) sameRun(item,runId);
      return json({items:raw.map(a=>viewAlert(session,grant,a)).filter(a=>a!==null),nextOffset:Number(q.offset)+raw.length,hasMore:raw.length===Number(q.limit)});
    } catch(e) {return failure(e);}
  };
}
export { methodNotAllowed };
