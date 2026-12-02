import 'server-only';
import { createHmac } from 'node:crypto';
import { HttpError } from './errors';

export function privateKey(namespace:string,value:string) {
  const secret=process.env.VIGIA_SESSION_SECRET;
  if(!secret||Buffer.byteLength(secret)<32) throw new HttpError(503,'auth_not_configured');
  return 'vigia:v1:'+namespace+':'+createHmac('sha256',secret).update(value).digest('hex');
}
// REST Redis only, configured by the operator. No browser supplied URL/command/header.
export async function redis(command:(string|number)[]) {
  try {
    const url=new URL(process.env.VIGIA_AUTH_REDIS_URL??'');
    const token=process.env.VIGIA_AUTH_REDIS_TOKEN;
    const local=process.env.VIGIA_ALLOW_LOCAL_HTTP==='1'&&['127.0.0.1','localhost','[::1]'].includes(url.hostname);
    if(!token||url.username||url.password||url.search||url.hash||url.pathname!=='/'||
      (url.protocol!=='https:'&&!(url.protocol==='http:'&&local))) throw Error();
    const r=await fetch(url,{method:'POST',headers:{Authorization:'Bearer '+token,'Content-Type':'application/json'},
      body:JSON.stringify(command),cache:'no-store',redirect:'error',signal:AbortSignal.timeout(3000)});
    if(!r.ok) {await r.body?.cancel();throw Error();}
    // Auth commands have tiny scalar responses; bound the response before parsing.
    if(!r.body) throw Error();
    const reader=r.body.getReader();const parts:Uint8Array[]=[];let size=0;
    for(;;) {const {done,value}=await reader.read();if(done)break;size+=value.length;if(size>4096){await reader.cancel();throw Error();}parts.push(value);}
    const data=JSON.parse(Buffer.concat(parts).toString('utf8'));
    if(data.error||!Object.hasOwn(data,'result'))throw Error();
    return data.result as unknown;
  } catch {throw new HttpError(503,'auth_store_unavailable');}
}
export async function limitLogin(username:string) {
  // Atomic fixed window: all attempts count, including valid/unknown subjects.
  const script="local a=redis.call('INCR',KEYS[1]);if a==1 then redis.call('EXPIRE',KEYS[1],900) end;local b=redis.call('INCR',KEYS[2]);if b==1 then redis.call('EXPIRE',KEYS[2],900) end;if a>5 or b>120 then return 0 end;return 1";
  const result=await redis(['EVAL',script,2,privateKey('attempt',username),privateKey('attempt','GLOBAL')]);
  if(result===0)throw new HttpError(429,'try_later');
  if(result!==1)throw new HttpError(503,'auth_store_unavailable');
}
export async function checkRevoked(token:string) {
  const result=await redis(['GET',privateKey('logout',token)]);
  if(result==='1')throw new HttpError(401,'invalid_session');
  if(result!==null)throw new HttpError(503,'auth_store_unavailable');
}
export async function revokeToken(token:string) {
  if(await redis(['SET',privateKey('logout',token),'1','EX',3600])!=='OK')throw new HttpError(503,'auth_store_unavailable');
}
export async function checkBinding(identity:string,frame:number,invalid:boolean) {
  // Revocation is sticky and shared across instances. Only a new operator binding can clear it.
  const script="local old=redis.call('GET',KEYS[1]);if old=='revoked' then return 0 end;if ARGV[2]=='1' or (old and tonumber(ARGV[1])<tonumber(old)) then redis.call('SET',KEYS[1],'revoked');return 0 end;redis.call('SET',KEYS[1],ARGV[1]);return 1";
  const result=await redis(['EVAL',script,1,privateKey('binding',identity),frame,invalid?'1':'0']);
  if(result===0)throw new HttpError(403,'assignment_revalidation_required');
  if(result!==1)throw new HttpError(503,'auth_store_unavailable');
}
