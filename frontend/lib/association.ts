import 'server-only';
import { type Grant, type Session } from './auth';
import { checkBinding } from './auth-store';
import { latestSchema, statusSchema } from './contracts';
import { HttpError } from './errors';
import { getJson } from './upstream';

export async function revalidateWorker(session:Session,grant:Grant,signal:AbortSignal) {
  if(!grant.binding_id||!grant.run_created_at)throw new HttpError(503,'auth_not_configured');
  const status=await getJson('status',{run_id:grant.run_id},statusSchema,undefined,signal);
  if(status.run.run_id!==grant.run_id||status.run.camera_id!==grant.camera_id)throw new HttpError(502,'invalid_upstream');
  const identity=JSON.stringify([session.sub,grant]);
  if(Date.parse(status.run.created_at)!==Date.parse(grant.run_created_at)||status.state==='finished'||status.run.finished_at!==null)
    await checkBinding(identity,0,true);
  // A stale/waiting source cannot establish identity continuity. Deny without claiming safety.
  if(status.state!=='receiving')throw new HttpError(503,'assignment_unavailable');
  const latest=await getJson('telemetry/latest',{run_id:grant.run_id},latestSchema,undefined,signal);
  if(latest.telemetry.run_id!==grant.run_id)throw new HttpError(502,'invalid_upstream');
  if(latest.run_finished)await checkBinding(identity,0,true);
  if(latest.stale)throw new HttpError(503,'assignment_unavailable');
  const frame=latest.telemetry.frame;
  await checkBinding(identity,frame.frame_id,!frame.vision.people.some(p=>p.id===grant.track_id));
  return {status,latest};
}
