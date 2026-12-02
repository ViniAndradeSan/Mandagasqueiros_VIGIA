import 'server-only';
import { z } from 'zod';
import { uuid } from './auth';
import { HttpError } from './errors';

type Resource='runs'|'status'|'telemetry/latest'|'alerts'|'metrics'|'event'|'clip';
type Query={run_id?:string;offset?:string;limit?:string};
const digit=/^(0|[1-9]\d*)$/;
export function integer(value:string,max=Number.MAX_SAFE_INTEGER) {
  if(!digit.test(value) || !Number.isSafeInteger(Number(value)) || Number(value)>max) throw new HttpError(400,'invalid_query');
  return Number(value);
}
export function config() {
  const base=process.env.VIGIA_BACKEND_URL,user=process.env.VIGIA_TUNNEL_USER,password=process.env.VIGIA_TUNNEL_PASSWORD;
  try {
    if(!base || !user || !password || /[:\r\n]/.test(user)) throw Error();
    const url=new URL(base);
    const local=process.env.VIGIA_ALLOW_LOCAL_HTTP==='1' && ['127.0.0.1','localhost','[::1]'].includes(url.hostname);
    if((url.protocol!=='https:' && !(url.protocol==='http:'&&local)) || url.username || url.password || url.search || url.hash || !/^\/api\/v1\/?$/.test(url.pathname)) throw Error();
    return {base:url.href.replace(/\/$/,''),auth:'Basic '+Buffer.from(user+':'+password).toString('base64')};
  } catch { throw new HttpError(503,'backend_not_configured'); }
}
export function pathFor(resource:Resource,eventId?:string) {
  if(['runs','status','telemetry/latest','alerts','metrics'].includes(resource)) return resource;
  if((resource==='event'||resource==='clip') && uuid.safeParse(eventId).success) return 'alerts/'+uuid.parse(eventId)+(resource==='clip'?'/clip':'');
  throw new HttpError(400,'invalid_resource');
}
export function validateRange(value:string|null) {
  if(value===null) return undefined;
  const match=/^bytes=(\d*)-(\d*)$/.exec(value);
  if(!match || (!match[1]&&!match[2])) throw new HttpError(400,'invalid_range');
  const a=match[1]?integer(match[1]):undefined,b=match[2]?integer(match[2]):undefined;
  if((a!==undefined&&b!==undefined&&a>b) || (a===undefined&&b===0)) throw new HttpError(400,'invalid_range');
  return value;
}
// Restricted If-Range grammar: one strong ASCII ETag (at most 128 opaque bytes),
// or a canonical IMF-fixdate. Weak tags, lists, controls and obsolete dates fail closed.
export function validateIfRange(value:string|null) {
  if(value===null) return undefined;
  if(/^"[\x21\x23-\x7e]{0,128}"$/.test(value)) return value;
  if(/^(Mon|Tue|Wed|Thu|Fri|Sat|Sun), \d{2} (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec) \d{4} \d{2}:\d{2}:\d{2} GMT$/.test(value)) {
    const time=Date.parse(value);
    if(Number.isFinite(time)&&new Date(time).toUTCString()===value) return value;
  }
  throw new HttpError(400,'invalid_if_range');
}
export async function upstream(resource:Resource,query:Query,eventId?:string,range?:string,signal?:AbortSignal,ifRange?:string) {
  const path=pathFor(resource,eventId);
  const allowed=resource==='runs'?[]:resource==='alerts'?['run_id','offset','limit']:['run_id'];
  if(Object.keys(query).some(k=>!allowed.includes(k))) throw new HttpError(400,'invalid_query');
  if(resource!=='runs'&&!uuid.safeParse(query.run_id).success) throw new HttpError(400,'invalid_query');
  if(query.offset!==undefined) integer(query.offset);
  if(query.limit!==undefined && (integer(query.limit,100)<1)) throw new HttpError(400,'invalid_query');
  if(range && resource!=='clip') throw new HttpError(400,'invalid_range');
  if(range) validateRange(range);
  if(ifRange!==undefined) {
    if(resource!=='clip') throw new HttpError(400,'invalid_if_range');
    validateIfRange(ifRange);
  }
  // RFC semantics: a valid If-Range without Range is ignored, never forwarded on JSON requests.
  const condition=range?ifRange:undefined;
  const c=config(), url=new URL(c.base+'/'+path);
  for(const [key,value] of Object.entries(query)) if(value!==undefined) url.searchParams.set(key,value);
  try {
    return await fetch(url,{method:'GET',cache:'no-store',redirect:'error',
      headers:{Authorization:c.auth,'ngrok-skip-browser-warning':'1',Accept:resource==='clip'?'video/mp4':'application/json','Accept-Encoding':'identity',...(range?{Range:range}:{}),...(condition?{'If-Range':condition}:{})},
      signal:AbortSignal.any([AbortSignal.timeout(resource==='clip'?15000:4000),...(signal?[signal]:[])])});
  } catch(e) {
    throw new HttpError(e instanceof Error && ['TimeoutError','AbortError'].includes(e.name)?504:502,'upstream_unavailable');
  }
}
export async function getJson<T>(resource:Resource,query:Query,schema:z.ZodType<T>,eventId?:string,signal?:AbortSignal):Promise<T> {
  const response=await upstream(resource,query,eventId,undefined,signal);
  if(response.status!==200) {
    await response.body?.cancel();
    throw new HttpError(response.status===404?404:502,response.status===404?'not_found':'upstream_unavailable');
  }
  if(response.headers.get('content-type')?.split(';')[0].trim().toLowerCase()!=='application/json' || !response.body) { await response.body?.cancel(); throw new HttpError(502,'invalid_upstream'); }
  const reader=response.body.getReader(); let bytes=0; const chunks:Uint8Array[]=[];
  try {
    for(;;) { const {done,value}=await reader.read(); if(done) break; bytes+=value.length; if(bytes>2*1024*1024) {await reader.cancel();throw new HttpError(502,'invalid_upstream');} chunks.push(value); }
    const parsed=schema.safeParse(JSON.parse(Buffer.concat(chunks).toString('utf8')));
    if(!parsed.success) throw new HttpError(502,'invalid_upstream');
    return parsed.data;
  } catch(e) {
    if(e instanceof HttpError) throw e;
    throw new HttpError(e instanceof Error&&['AbortError','TimeoutError'].includes(e.name)?504:502,'invalid_upstream');
  }
}
