import 'server-only';
import { z } from 'zod';
import { accounts, cookieName, demoEnabled, issueSessionCookie, requireSession, sessionToken } from './auth';
import { checkRevoked, limitLogin, revokeToken } from './auth-store';
import { failure, HttpError, json } from './errors';
import { passwordHashPattern, verifyPassword } from './passwords';

const username=z.string().regex(/^[a-z0-9][a-z0-9_-]{0,63}$/);
const usersSchema=z.record(username,z.object({password_hash:z.string().regex(passwordHashPattern)}).strict());
function users() {
  try {
    const values=usersSchema.parse(JSON.parse(process.env.VIGIA_DEMO_USERS_JSON??''));
    const assignments=accounts();
    if(!Object.keys(values).length||Object.keys(values).length>100||Object.keys(values).some(s=>!Object.hasOwn(assignments,s)))throw Error();
    return values;
  } catch {throw new HttpError(503,'auth_not_configured');}
}
function sameOrigin(request:Request) {
  // Fixed operator origin; do not trust Host/X-Forwarded-* from the client.
  const origin=process.env.VIGIA_APP_ORIGIN;
  try {
    const url=new URL(origin??'');
    const local=process.env.VIGIA_ALLOW_LOCAL_HTTP==='1'&&['127.0.0.1','localhost','[::1]'].includes(url.hostname);
    if(url.origin!==origin||(url.protocol!=='https:'&&!(url.protocol==='http:'&&local)))throw Error();
  } catch {throw new HttpError(503,'auth_not_configured');}
  if(request.headers.get('origin')!==origin||!['same-origin',null].includes(request.headers.get('sec-fetch-site')))
    throw new HttpError(403,'forbidden');
  if(new URL(request.url).search)throw new HttpError(400,'invalid_request');
}
async function credentials(request:Request) {
  if(request.headers.get('content-type')?.split(';')[0].trim()!=='application/json')throw new HttpError(400,'invalid_request');
  if(!request.body)throw new HttpError(400,'invalid_request');
  const reader=request.body.getReader();const parts:Uint8Array[]=[];let size=0;
  let timer:ReturnType<typeof setTimeout>|undefined;
  const timeout=new Promise<never>((_,reject)=>{timer=setTimeout(()=>reject(Error()),5000);});
  try {
    for(;;){const {done,value}=await Promise.race([reader.read(),timeout]);if(done)break;size+=value.length;if(size>1024)throw Error();parts.push(value);}
    return z.object({username,password:z.string().min(1).max(256)}).strict().parse(JSON.parse(Buffer.concat(parts).toString('utf8')));
  } catch {void reader.cancel().catch(()=>{});throw new HttpError(400,'invalid_request');}
  finally {clearTimeout(timer);}
}
export async function login(request:Request) {
  try {
    if(request.method!=='POST')return json({error:'method_not_allowed'},405,{Allow:'POST'});
    sameOrigin(request);
    const all=users(),input=await credentials(request);
    await limitLogin(input.username);
    // Unknown users perform the same fixed scrypt work, with a configured dummy hash.
    const entry=Object.hasOwn(all,input.username)?all[input.username]:undefined;
    const ok=await verifyPassword(input.password,(entry??Object.values(all)[0]).password_hash);
    if(!entry||!ok)throw new HttpError(401,'invalid_credentials');
    return json({authenticated:true},200,{'Set-Cookie':issueSessionCookie(input.username)});
  } catch(e) {
    if(e instanceof HttpError&&e.status===429)return json({error:'try_later'},429,{'Retry-After':'900'});
    return failure(e);
  }
}
export async function logout(request:Request) {
  try {
    if(request.method!=='POST')return json({error:'method_not_allowed'},405,{Allow:'POST'});
    sameOrigin(request);
    if(!demoEnabled())throw new HttpError(503,'auth_not_configured');
    const token=sessionToken(request);
    if(token) {
      let valid=false;
      try {requireSession(request);valid=true;}
      catch(e) {if(!(e instanceof HttpError&&[401,403].includes(e.status)))throw e;}
      // Unauthenticated garbage must not allocate revocation records in Redis.
      if(valid)await revokeToken(token);
    }
    return json({authenticated:false},200,{'Set-Cookie':`${cookieName}=; Path=/; HttpOnly; Secure; SameSite=Strict; Max-Age=0`});
  } catch(e) {return failure(e);}
}
export async function currentSession(request:Request) {
  try {
    const session=requireSession(request);
    if(demoEnabled())await checkRevoked(sessionToken(request));
    return json({authenticated:true,role:session.role});
  }catch(e){return failure(e);}
}
