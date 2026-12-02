import 'server-only';
import { createHmac, randomUUID, timingSafeEqual } from 'node:crypto';
import { z } from 'zod';
import { HttpError } from './errors';

export const uuid = z.string().regex(/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i).transform(s=>s.toLowerCase());
const grantSchema = z.object({run_id:uuid,camera_id:z.string().regex(/^[a-zA-Z0-9_-]{1,80}$/),track_id:z.number().int().nonnegative().optional(),binding_id:uuid.optional(),run_created_at:z.string().datetime().optional()}).strict();
const accountSchema=z.object({role:z.enum(['supervisor','worker']),grants:z.array(grantSchema).max(32)}).strict();
const accountsSchema=z.record(z.string().min(1).max(128),accountSchema);
const claimsSchema=z.object({sub:z.string().min(1).max(128),iat:z.number().int(),exp:z.number().int(),iss:z.literal('vigia-session-v1'),v:z.string().optional(),jti:uuid.optional()}).strict();
export type Grant=z.infer<typeof grantSchema>;
export type Session=z.infer<typeof accountSchema> & {sub:string};
export const cookieName='__Host-vigia-session';
function secret() {
  const value=process.env.VIGIA_SESSION_SECRET;
  if (!value || Buffer.byteLength(value)<32) throw new HttpError(503,'auth_not_configured');
  return value;
}
export const demoEnabled=()=>process.env.VIGIA_DEMO_USERS_JSON!==undefined;
export function accounts() {
  try {
    const data=accountsSchema.parse(JSON.parse(process.env.VIGIA_ASSIGNMENTS_JSON??''));
    const assigned=new Set<string>();
    for (const a of Object.values(data)) {
      if (new Set(a.grants.map(g=>g.run_id)).size!==a.grants.length || (a.role==='worker' && a.grants.some(g=>g.track_id===undefined))) throw Error();
      if(demoEnabled()&&a.role==='worker')for(const g of a.grants) {
        if(!g.binding_id||!g.run_created_at)throw Error();
        const key=JSON.stringify([g.run_id,g.camera_id,g.track_id]);
        if(assigned.has(key))throw Error();assigned.add(key);
      }
    }
    return data;
  } catch { throw new HttpError(503,'auth_not_configured'); }
}
const signature=(body:string)=>createHmac('sha256',secret()).update(body).digest('base64url');
const revision=(subject:string)=>signature(JSON.stringify([accounts()[subject],process.env.VIGIA_DEMO_USERS_JSON??'']));

// Trusted server adapter only: call AFTER identity verification by the login provider.
// Not a Server Action. The login route invokes it only after password verification.
export function issueSessionCookie(subject:string,now=Math.floor(Date.now()/1000)) {
  if (!Object.hasOwn(accounts(),subject)) throw new HttpError(403,'forbidden');
  const body=Buffer.from(JSON.stringify({sub:subject,iat:now,exp:now+3600,iss:'vigia-session-v1',v:revision(subject),jti:randomUUID()})).toString('base64url');
  return `${cookieName}=${body}.${signature(body)}; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=3600`;
}
export function requireSession(request:Request):Session {
  const matches=(request.headers.get('cookie')??'').split(';').map(s=>s.trim()).filter(s=>s.startsWith(cookieName+'='));
  if(matches.length!==1) throw new HttpError(401,'session_required');
  const token=matches[0].slice(cookieName.length+1);
  if(token.length>2048 || !/^[A-Za-z0-9_-]+\.[A-Za-z0-9_-]{43}$/.test(token)) throw new HttpError(401,'invalid_session');
  const [body,sig]=token.split('.');
  if(!timingSafeEqual(Buffer.from(sig),Buffer.from(signature(body)))) throw new HttpError(401,'invalid_session');
  let claims:z.infer<typeof claimsSchema>;
  try { claims=claimsSchema.parse(JSON.parse(Buffer.from(body,'base64url').toString('utf8'))); }
  catch { throw new HttpError(401,'invalid_session'); }
  const now=Math.floor(Date.now()/1000);
  if(claims.exp<=now || claims.iat>now || claims.exp<=claims.iat || claims.exp-claims.iat>3600) throw new HttpError(401,'expired_session');
  const all=accounts();
  if(!Object.hasOwn(all,claims.sub)) throw new HttpError(403,'forbidden');
  if((demoEnabled()||claims.v!==undefined)&&claims.v!==revision(claims.sub))throw new HttpError(401,'invalid_session');
  if(demoEnabled()&&!claims.jti)throw new HttpError(401,'invalid_session');
  return {...all[claims.sub],sub:claims.sub};
}
export function sessionToken(request:Request) {
  const tokens=(request.headers.get('cookie')??'').split(';').map(s=>s.trim()).filter(s=>s.startsWith(cookieName+'='));
  return tokens.length===1?tokens[0].slice(cookieName.length+1):'';
}
export function authorizeRun(session:Session,runId:string):Grant {
  const grant=session.grants.find(g=>g.run_id===runId);
  if(!grant) throw new HttpError(403,'forbidden');
  return grant;
}
