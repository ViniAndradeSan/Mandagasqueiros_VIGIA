import { test, before, beforeEach, after } from 'node:test';
import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { hashPassword, verifyPassword } from '../lib/passwords';
import { login, logout, currentSession } from '../lib/login';
import { issueSessionCookie } from '../lib/auth';
import { handler } from '../lib/handlers';
import { limitLogin } from '../lib/auth-store';
import { assignments, RID, OTHER, EID, run, event, makeLatest, makeStatus, redisModel } from './demo-fixture';

const origin='https://app.example.invalid',originalFetch=globalThis.fetch;
const passwords=Object.fromEntries(['sup','worker3','worker7'].map(s=>[s,randomBytes(24).toString('base64url')]));
let users:Record<string,{password_hash:string}>,model=redisModel(),latest=makeLatest(),status=makeStatus(),backendCalls=0,storeDown=false;
before(async()=>{users=Object.fromEntries(await Promise.all(Object.entries(passwords).map(async([s,p])=>[s,{password_hash:await hashPassword(p)}])));});
beforeEach(()=>{
  process.env.VIGIA_SESSION_SECRET=randomBytes(48).toString('base64url');
  process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify(assignments());process.env.VIGIA_DEMO_USERS_JSON=JSON.stringify(users);
  process.env.VIGIA_APP_ORIGIN=origin;process.env.VIGIA_AUTH_REDIS_URL='https://redis.example.invalid';process.env.VIGIA_AUTH_REDIS_TOKEN='test-only-redis';
  process.env.VIGIA_BACKEND_URL='https://backend.example.invalid/api/v1';process.env.VIGIA_TUNNEL_USER='test-user';process.env.VIGIA_TUNNEL_PASSWORD='test-private';
  delete process.env.VIGIA_ALLOW_LOCAL_HTTP;model=redisModel();latest=makeLatest();status=makeStatus();backendCalls=0;storeDown=false;
  globalThis.fetch=async(input,init)=>{
    const url=new URL(String(input));
    if(url.hostname==='redis.example.invalid') {if(storeDown)throw Error('private');return Response.json({result:model.command(JSON.parse(String(init?.body)))});}
    backendCalls++;
    if(url.pathname.endsWith('/runs'))return Response.json([run]);
    if(url.pathname.endsWith('/status'))return Response.json(status);
    if(url.pathname.endsWith('/telemetry/latest'))return Response.json(latest);
    if(url.pathname.endsWith('/alerts'))return Response.json([event([3]),event([7]),event([3,7])]);
    return new Response('',{status:404});
  };
});
after(()=>{globalThis.fetch=originalFetch;});
function post(path:string,body:unknown={},headers:Record<string,string>={}){return new Request(origin+'/api/auth/'+path,{method:'POST',headers:{Origin:origin,'Content-Type':'application/json',...headers},body:JSON.stringify(body)});}
async function signIn(sub='worker3'){const r=await login(post('login',{username:sub,password:passwords[sub]}));assert.equal(r.status,200);return r.headers.get('set-cookie')!.split(';')[0];}
const req=(kind:string,cookie:string,query='?run_id='+RID)=>new Request(origin+'/api/vigia/'+kind+query,{headers:{Cookie:cookie}});

test('scrypt uses random 16-byte salts and verifies without storing plaintext',async()=>{
  const password=randomBytes(24).toString('base64url'),a=await hashPassword(password),b=await hashPassword(password);
  assert.notEqual(a,b);assert.ok(!a.includes(password));assert.equal(await verifyPassword(password,a),true);assert.equal(await verifyPassword('wrong',a),false);
  await assert.rejects(()=>hashPassword('short'));
});
test('login issues secure expiring cookie; public session contains only role',async()=>{
  const r=await login(post('login',{username:'sup',password:passwords.sup}));assert.equal(r.status,200);
  const cookie=r.headers.get('set-cookie')!;for(const flag of ['__Host-vigia-session=','HttpOnly','Secure','SameSite=Strict','Path=/','Max-Age=3600'])assert.ok(cookie.includes(flag));
  const session=await currentSession(req('runs',cookie.split(';')[0],''));assert.deepEqual(await session.json(),{authenticated:true,role:'supervisor'});
  assert.equal(r.headers.get('cache-control'),'private, no-store');assert.equal(backendCalls,0);
});
test('unknown user and wrong password return identical errors',async()=>{
  const a=await login(post('login',{username:'nobody',password:passwords.sup})),b=await login(post('login',{username:'sup',password:'wrong'}));
  assert.equal(a.status,401);assert.equal(b.status,401);assert.deepEqual(await a.json(),await b.json());assert.equal(a.headers.get('set-cookie'),null);
});
test('login rejects cross-origin, missing Origin, query, extra role/track, malformed/oversized input and GET',async()=>{
  for(const headers of [{Origin:'https://evil.invalid'},{Origin:''},{'Sec-Fetch-Site':'cross-site'}] as Record<string,string>[])assert.equal((await login(post('login',{},headers))).status,403);
  for(const body of [{username:'sup',password:passwords.sup,role:'supervisor'},{username:'worker3',password:passwords.worker3,track_id:7},{username:'sup',password:'x'.repeat(2000)}])assert.equal((await login(post('login',body))).status,400);
  assert.equal((await login(post('login?run_id='+RID))).status,400);
  assert.equal((await login(new Request(origin+'/api/auth/login'))).status,405);
  assert.equal(backendCalls,0);
});
test('stalled login body is bounded and cancelled before password verification or upstream',async()=>{
  let cancelled=false;
  const body=new ReadableStream<Uint8Array>({cancel(){cancelled=true;}});
  const request=new Request(origin+'/api/auth/login',{method:'POST',headers:{Origin:origin,'Content-Type':'application/json'},body,duplex:'half'} as RequestInit);
  const start=Date.now(),r=await login(request);
  assert.equal(r.status,400);assert.ok(Date.now()-start>=4800);assert.equal(cancelled,true);assert.equal(backendCalls,0);assert.equal(model.state.size,0);
});
test('durable atomic limiter persists across calls, counts successes, expires and has a global cap',async()=>{
  for(let i=0;i<5;i++)await limitLogin('worker3');
  await assert.rejects(()=>limitLogin('worker3'),{status:429});
  model.advance(900);await limitLogin('worker3');
  for(let i=0;i<119;i++)await limitLogin('name'+i);
  await assert.rejects(()=>limitLogin('one-more'),{status:429});
});
test('HTTP login returns 429 with Retry-After after five attempts',async()=>{
  for(let i=0;i<5;i++)assert.equal((await login(post('login',{username:'worker3',password:'wrong'}))).status,401);
  const r=await login(post('login',{username:'worker3',password:passwords.worker3}));assert.equal(r.status,429);assert.equal(r.headers.get('retry-after'),'900');
});
test('logout revokes copied token server-side; immediate new login still works',async()=>{
  const token=await signIn();assert.equal((await handler('runs')(req('runs',token,''))).status,200);
  const r=await logout(post('logout',{}, {Cookie:token}));assert.equal(r.status,200);assert.ok(r.headers.get('set-cookie')!.includes('Max-Age=0'));
  assert.equal((await handler('runs')(req('runs',token,''))).status,401);assert.equal((await currentSession(req('runs',token,''))).status,401);
  const next=await signIn();assert.notEqual(next,token);assert.equal((await currentSession(req('runs',next,''))).status,200);
  const count=model.state.size;
  const junk='__Host-vigia-session=abc.'+'x'.repeat(43);
  assert.equal((await logout(post('logout',{}, {Cookie:junk}))).status,200);assert.equal(model.state.size,count);
});
test('worker 3 and 7 get only personal alerts and assessment; supervisor sees scoped group',async()=>{
  for(const [subject,id,assessment] of [['worker3',3,'critical'],['worker7',7,'no_personal_alert_confirmed']] as const){
    const cookie=await signIn(subject),r=await handler('alerts')(req('alerts',cookie));assert.equal(r.status,200);
    const body=await r.json();assert.equal(body.items.length,2);
    for(const item of body.items){assert.deepEqual(item.event.person_ids,[id]);assert.equal(item.event.clip,undefined);assert.equal(item.event.scale,undefined);}
    const telemetry=await(await handler('telemetry')(req('telemetry',cookie))).json();assert.equal(telemetry.personal_assessment,assessment);assert.equal(telemetry.vision,undefined);
  }
  const cookie=await signIn('sup');const b=await(await handler('alerts')(req('alerts',cookie))).json();assert.equal(b.items.length,3);assert.deepEqual(b.items[2].event.person_ids,[3,7]);assert.equal(b.items[2].event.clip,undefined);
});
test('absent expired forged and duplicate sessions denied before backend',async()=>{
  const cookie=await signIn();const expired=issueSessionCookie('worker3',Math.floor(Date.now()/1000)-3601).split(';')[0];
  for(const c of ['',expired,cookie+'x',cookie+'; '+cookie])assert.equal((await handler('runs')(req('runs',c,''))).status,401);
  assert.equal(backendCalls,0);
});
test('run/track/camera/role/query tampering cannot expand worker permissions',async()=>{
  const cookie=await signIn();for(const q of ['?run_id='+OTHER,'?run_id='+RID+'&track_id=7','?run_id='+RID+'&camera_id=other','?run_id='+RID+'&role=supervisor','?run_id='+RID+'&run_id='+OTHER]){
    const r=await handler('alerts')(req('alerts',cookie,q));assert.ok([400,403].includes(r.status));}
  for(const kind of ['metrics','clip'] as const)assert.equal((await handler(kind)(req(kind,cookie),EID)).status,403);
  assert.equal(backendCalls,0);
});
test('server assignment or credential changes invalidate the signed session',async()=>{
  const cookie=await signIn(),changed=assignments();changed.worker3.grants[0].track_id=8;
  process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify(changed);assert.equal((await handler('runs')(req('runs',cookie,''))).status,401);assert.equal(backendCalls,0);
  process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify(assignments());
  const changedUsers=structuredClone(users);changedUsers.worker3.password_hash=await hashPassword(randomBytes(24).toString('base64url'));
  process.env.VIGIA_DEMO_USERS_JSON=JSON.stringify(changedUsers);assert.equal((await currentSession(req('runs',cookie,''))).status,401);
});
test('observed lost track permanently revokes binding, even if the ID returns',async()=>{
  const cookie=await signIn();assert.equal((await handler('alerts')(req('alerts',cookie))).status,200);
  latest.telemetry.frame.vision.people=latest.telemetry.frame.vision.people.filter(p=>p.id!==3);
  assert.equal((await handler('alerts')(req('alerts',cookie))).status,403);
  latest=makeLatest();assert.equal((await handler('alerts')(req('alerts',cookie))).status,403);
  const next=await signIn();assert.equal((await handler('alerts')(req('alerts',next))).status,403);
});
test('restart frame rollback and changed run creation time revoke association',async()=>{
  const cookie=await signIn();assert.equal((await handler('status')(req('status',cookie))).status,200);
  latest.telemetry.frame.frame_id=0;assert.equal((await handler('telemetry')(req('telemetry',cookie))).status,403);
  model=redisModel();status.run.created_at='2026-11-29T00:01:00Z';assert.equal((await handler('alerts')(req('alerts',cookie))).status,403);
});
test('waiting stale finished and upstream-unavailable cannot reveal personal alerts',async()=>{
  const cookie=await signIn();
  for(const state of ['waiting','stale']){status.state=state;assert.equal((await handler('alerts')(req('alerts',cookie))).status,503);}
  status.state='receiving';latest.stale=true;assert.equal((await handler('alerts')(req('alerts',cookie))).status,503);
  latest.stale=false;status.state='finished';assert.equal((await handler('alerts')(req('alerts',cookie))).status,403);
});
test('Redis unavailable/missing config fails closed for login and authenticated reads',async()=>{
  const cookie=await signIn();storeDown=true;
  assert.equal((await login(post('login',{username:'sup',password:passwords.sup}))).status,503);
  assert.equal((await handler('runs')(req('runs',cookie,''))).status,503);assert.equal(backendCalls,0);
  storeDown=false;delete process.env.VIGIA_AUTH_REDIS_URL;
  assert.equal((await currentSession(req('runs',cookie,''))).status,503);
});
test('store redirects, HTML, oversized or malformed response fail closed',async()=>{
  const cookie=await signIn();
  for(const response of [new Response('',{status:302}),new Response('<html>private</html>'),Response.json({result:'unexpected'}),new Response('x'.repeat(4097))]) {
    globalThis.fetch=async()=>response;
    assert.equal((await currentSession(req('runs',cookie,''))).status,503);
  }
  assert.equal(backendCalls,0);
});
test('missing enrollment/duplicate worker assignment fails closed, not automatic pairing',async()=>{
  const changed=assignments();changed.worker7.grants[0].track_id=3;process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify(changed);
  assert.equal((await login(post('login',{username:'sup',password:passwords.sup}))).status,503);
  const missing=assignments();delete (missing.worker3.grants[0] as Partial<typeof missing.worker3.grants[0]>).binding_id;
  process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify(missing);assert.equal((await login(post('login',{username:'worker3',password:passwords.worker3}))).status,503);
});
