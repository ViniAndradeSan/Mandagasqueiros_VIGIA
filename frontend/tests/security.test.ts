import { test, beforeEach, after } from 'node:test';
import assert from 'node:assert/strict';
import { handler } from '../lib/handlers';
import { cookieName, issueSessionCookie } from '../lib/auth';
import { getJson, pathFor, validateRange, validateIfRange, upstream } from '../lib/upstream';
import { runSchema } from '../lib/contracts';
import { z } from 'zod';
import { createServer } from 'node:http';

const RID='11111111-1111-4111-8111-111111111111',OTHER='22222222-2222-4222-8222-222222222222',EID='33333333-3333-4333-8333-333333333333';
const run={run_id:RID,camera_id:'camera-01',source_mode:'video',created_at:'2026-11-29T00:00:00Z',finished_at:null};
const event=(ids=[3,7],rid=RID)=>({run_id:rid,event_id:EID,received_at:run.created_at,event:{frame_id:30,timestamp_ms:1000,person_ids:ids,level:'red',assessment:'geo3d_pendulum',approximate:false,scale:{person_height_px:100,source:'homography_local_scale'},swing_radius_m:1,load_moving:false,unassessed_people:0,signals:[],clip:'private.mp4'}});
const status={run,state:'receiving',latest_frame_id:30,last_telemetry_at:run.created_at,telemetry_age_s:0,stale_after_s:5,alerts_count:20,metrics_available:true};
const latest={stale:false,run_finished:false,telemetry:{run_id:RID,received_at:run.created_at,frame:{frame_id:30,timestamp_ms:1000,vision:{load:{bbox:[0,0,10,10],status:'tracking',velocity_px_s:[0,0]},hook:{point:[0,0],status:'tracking'},people:[{id:3,bbox:[0,0,1,1],foot_point:[0,1]},{id:7,bbox:[1,1,2,2],foot_point:[1,2]}]},risk:{scale:{person_height_px:100,source:'homography_local_scale'},zones:[{level:'red',polygon:[]},{level:'yellow',polygon:[]}],risk:{status:'intrusion_detected',level:'red',person_ids:[3,7],assessment:'geo3d_pendulum'},signals:[],unassessed_person_ids:[]}}}};
const originalFetch=globalThis.fetch;
let calls:{url:string;init:RequestInit|undefined}[]=[];
let responder:(url:URL,init:RequestInit|undefined)=>Response|Promise<Response>;
beforeEach(()=>{
  process.env.VIGIA_BACKEND_URL='https://fixture.invalid/api/v1';process.env.VIGIA_TUNNEL_USER='server-canary-user';process.env.VIGIA_TUNNEL_PASSWORD='server-canary-private-password';
  process.env.VIGIA_SESSION_SECRET='session-canary-'.repeat(4);
  process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify({sup:{role:'supervisor',grants:[{run_id:RID,camera_id:'camera-01'}]},worker:{role:'worker',grants:[{run_id:RID,camera_id:'camera-01',track_id:3}]}});
  calls=[];
  delete process.env.VIGIA_ALLOW_LOCAL_HTTP;
  responder=(url)=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/status')?Response.json(status):url.pathname.endsWith('/telemetry/latest')?Response.json(latest):url.pathname.endsWith('/clip')?new Response(new Uint8Array([0,0,0,20]),{headers:{'Content-Type':'video/mp4','Content-Length':'4'}}):Response.json(event());
  globalThis.fetch=async(input,init)=>{const url=String(input);calls.push({url,init});return responder(new URL(url),init);};
});
after(()=>{globalThis.fetch=originalFetch;});
function request(path:string,subject='sup',extra:Record<string,string>={},method='GET') {
  const cookie=issueSessionCookie(subject).split(';')[0];
  return new Request('http://localhost/api/vigia/'+path,{method,headers:{Cookie:cookie,...extra}});
}
function responseFor(kind:Parameters<typeof handler>[0],subject='sup',query='?run_id='+RID,extra:Record<string,string>={},eventId?:string) {return handler(kind)(request(kind+query,subject,extra),eventId);}
async function error(response:Response,code:number){assert.equal(response.status,code);assert.equal(response.headers.get('cache-control'),'private, no-store');}

test('all routes require session before upstream',async()=>{for(const kind of ['runs','status','telemetry','alerts','metrics','clip'] as const) await error(await handler(kind)(new Request('http://localhost/api/vigia/'+kind+'?run_id='+RID),EID),401);assert.equal(calls.length,0);});
test('forged/expired/duplicate cookies rejected',async()=>{
  let r=request('runs');const token=r.headers.get('cookie')!;
  await error(await handler('runs')(new Request(r.url,{headers:{Cookie:token.slice(0,-1)+(token.endsWith('A')?'B':'A')}})),401);
  await error(await handler('runs')(new Request(r.url,{headers:{Cookie:token+'; '+token}})),401);
  const expired=issueSessionCookie('sup',Math.floor(Date.now()/1000)-3601).split(';')[0];
  await error(await handler('runs')(new Request(r.url,{headers:{Cookie:expired}})),401);assert.equal(calls.length,0);
});
test('cookie adapter secure flags and no public issuer',()=>{const c=issueSessionCookie('sup');for(const flag of ['HttpOnly','Secure','SameSite=Strict','Path=/','Max-Age=3600'])assert.ok(c.includes(flag));assert.ok(c.startsWith(cookieName+'='));});
test('deny unassigned run and worker metrics/clips before upstream',async()=>{
  await error(await responseFor('status','sup','?run_id='+OTHER),403);
  await error(await responseFor('metrics','worker'),403);await error(await responseFor('clip','worker',undefined,{},EID),403);assert.equal(calls.length,0);
});
test('strict queries UUID duplicate keys injection and numbers',async()=>{
  for(const q of ['?run_id=bad','?run_id='+RID+'&url=https://evil.invalid','?run_id='+RID+'&run_id='+RID,'?run_id='+RID+'&offset=-1','?run_id='+RID+'&limit=101','?run_id='+RID+'&offset=1e2','?run_id='+RID+'&limit=0','?run_id='+RID+'&track_id=7']) await error(await responseFor('alerts','sup',q),400);
  await error(await responseFor('runs','sup','?run_id='+RID),400);assert.equal(calls.length,0);
});
test('fixed method path cache redirect auth and no incoming auth forwarded',async()=>{
  const r=await responseFor('runs','sup','',{Authorization:'Bearer browser-controlled'});assert.equal(r.status,200);
  assert.equal(calls[0].url,'https://fixture.invalid/api/v1/runs');const init=calls[0].init!;
  assert.equal(init.method,'GET');assert.equal(init.cache,'no-store');assert.equal(init.redirect,'error');
  assert.equal(new Headers(init.headers).get('authorization'),'Basic '+Buffer.from('server-canary-user:server-canary-private-password').toString('base64'));
  assert.throws(()=>pathFor('../runs' as never));assert.throws(()=>pathFor('clip','../x'));
  await error(await handler('runs')(request('runs','sup',{},'POST')),405);assert.equal(calls.length,1);
});
test('scoped runs, camera reassignment and empty grants',async()=>{
  responder=()=>Response.json([run,{...run,run_id:OTHER,camera_id:'other'}]);const r=await responseFor('runs','worker','');assert.deepEqual(await r.json(),[run]);
  responder=()=>Response.json([{...run,camera_id:'changed'}]);await error(await responseFor('status'),403);
  process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify({sup:{role:'supervisor',grants:[]}});calls=[];assert.deepEqual(await (await responseFor('runs','sup','')).json(),[]);assert.equal(calls.length,0);
});
test('worker pagination advances by raw page not filtered count; no other IDs or paths',async()=>{
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):Response.json([event([7]),event([3,7])]);
  const r=await responseFor('alerts','worker','?run_id='+RID+'&offset=20&limit=2');const body=await r.json();
  assert.equal(body.items.length,1);assert.equal(body.nextOffset,22);assert.equal(body.hasMore,true);assert.deepEqual(body.items[0].event.person_ids,[3]);
  for(const field of ['clip','unassessed_people','signals','scale'])assert.equal(field in body.items[0].event,false);
});
test('empty filtered full page keeps advancing',async()=>{responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):Response.json([event([7])]);const b=await(await responseFor('alerts','worker','?run_id='+RID+'&limit=1')).json();assert.deepEqual(b.items,[]);assert.equal(b.nextOffset,1);assert.equal(b.hasMore,true);});
test('cross-run payload rejected rather than leaked',async()=>{responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):Response.json([event([3],OTHER)]);await error(await responseFor('alerts'),502);});
test('worker status omits global counters and metrics availability',async()=>{const b=await(await responseFor('status','worker')).json();assert.equal('alerts_count' in b,false);assert.equal('metrics_available' in b,false);});
test('worker telemetry projects self and stale/finished never imply safety',async()=>{
  const b=await(await responseFor('telemetry','worker')).json();assert.equal(b.personal_assessment,'critical');assert.equal('vision' in b,false);assert.equal('depth' in b,false);
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/status')?Response.json({...status,state:'finished'}):Response.json(latest);
  assert.equal((await(await responseFor('telemetry','worker')).json()).personal_assessment,'not_evaluable');
});
test('missing configuration and invalid assignments fail closed',async()=>{
  const r=request('runs');delete process.env.VIGIA_BACKEND_URL;await error(await handler('runs')(r),503);assert.equal(calls.length,0);
  delete process.env.VIGIA_SESSION_SECRET;await error(await handler('runs')(r),503);
});
test('reject unsafe base URL query/userinfo/path and HTTP without explicit local flag',async()=>{
  for(const url of ['https://user:pass@fixture.invalid/api/v1','https://fixture.invalid/api/v1?x=y','https://fixture.invalid/','http://fixture.invalid/api/v1']){process.env.VIGIA_BACKEND_URL=url;await error(await responseFor('runs','sup',''),503);}assert.equal(calls.length,0);
});
test('timeout HTML invalid JSON bad schema and upstream errors controlled',async()=>{
  responder=()=>{throw new DOMException('private details','TimeoutError');};await error(await responseFor('runs','sup',''),504);
  responder=()=>new Response('<html>secret upstream</html>',{headers:{'content-type':'text/html'}});let r=await responseFor('runs','sup','');await error(r,502);assert.ok(!(await r.text()).includes('secret'));
  responder=()=>new Response('{',{headers:{'content-type':'application/json'}});await error(await responseFor('runs','sup',''),502);
  responder=()=>Response.json({wrong:true});await error(await responseFor('runs','sup',''),502);
  responder=()=>Response.json({detail:'private'}, {status:401});await error(await responseFor('runs','sup',''),502);
  responder=()=>Response.json({detail:'private'},{status:404});await error(await responseFor('runs','sup',''),404);
});
test('oversized JSON body bounded',async()=>{responder=()=>new Response(' '.repeat(2*1024*1024+1),{headers:{'Content-Type':'application/json'}});await assert.rejects(()=>getJson('runs',{},z.array(runSchema)));});
test('Range syntax rejects multi ranges overflow reversed zero suffix',()=>{for(const s of ['bytes=0-1,3-4','bytes=2-1','bytes=-0','items=0-1','bytes=','bytes=9007199254740992-']) assert.throws(()=>validateRange(s));for(const s of ['bytes=0-1','bytes=2-','bytes=-2'])assert.equal(validateRange(s),s);});
test('clip scope event validation happens before binary request',async()=>{
  await error(await responseFor('clip','sup',undefined,{},'bad'),400);assert.equal(calls.length,0);
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):Response.json(event([3],OTHER));await error(await responseFor('clip','sup',undefined,{},EID),502);assert.equal(calls.length,2);
});
test('clip streams 200 and validates 206 Range headers',async()=>{
  let r=await responseFor('clip','sup',undefined,{},EID);assert.equal(r.status,200);assert.equal((await r.arrayBuffer()).byteLength,4);assert.equal(r.headers.get('content-type'),'video/mp4');
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response(new Uint8Array([1,2]),{status:206,headers:{'Content-Type':'video/mp4','Content-Length':'2','Content-Range':'bytes 1-2/4'}}):Response.json(event());
  r=await responseFor('clip','sup',undefined,{Range:'bytes=1-2'},EID);assert.equal(r.status,206);assert.equal(r.headers.get('content-range'),'bytes 1-2/4');assert.equal((await r.arrayBuffer()).byteLength,2);
});
test('clip transient 404 and 416 controlled',async()=>{
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response('',{status:404}):Response.json(event());
  let r=await responseFor('clip','sup',undefined,{},EID);await error(r,404);assert.equal(r.headers.get('retry-after'),'2');
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response('',{status:416,headers:{'Content-Range':'bytes */4'}}):Response.json(event());
  r=await responseFor('clip','sup',undefined,{Range:'bytes=9-'},EID);await error(r,416);assert.equal(r.headers.get('content-range'),'bytes */4');
});
test('clip HTML missing length malformed or mismatched Content-Range rejected',async()=>{
  for(const headers of [{'Content-Type':'text/html','Content-Length':'2'},{'Content-Type':'video/mp4'},{'Content-Type':'video/mp4','Content-Length':'2','Content-Range':'bytes 2-3/4'}] as Record<string,string>[]) {
    responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response(new Uint8Array([1,2]),{status:206,headers}):Response.json(event());
    await error(await responseFor('clip','sup',undefined,{Range:'bytes=0-1'},EID),502);
  }
});
test('normalize observed legacy Starlette 416 Content-Range safely',async()=>{
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response('',{status:416,headers:{'Content-Range':'*/4'}}):Response.json(event());
  const r=await responseFor('clip','sup',undefined,{Range:'bytes=9-'},EID);await error(r,416);assert.equal(r.headers.get('content-range'),'bytes */4');
});
test('truncated clip errors the stream instead of completing successfully',async()=>{
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response(new Uint8Array([1]),{headers:{'Content-Type':'video/mp4','Content-Length':'2'}}):Response.json(event());
  const r=await responseFor('clip','sup',undefined,{},EID);await assert.rejects(()=>r.arrayBuffer());
});
const clipETag='"clip-v1"', clipDate='Sun, 29 Nov 2026 00:00:00 GMT';
function conditionalClipFixture(url:URL,init:RequestInit|undefined) {
  if(url.pathname.endsWith('/runs'))return Response.json([run]);
  if(!url.pathname.endsWith('/clip'))return Response.json(event());
  const headers=new Headers(init?.headers),condition=headers.get('if-range');
  const partial=!!headers.get('range')&&(!condition||condition===clipETag||condition===clipDate);
  return new Response(new Uint8Array(partial?[1,2]:[1,2,3,4]),{status:partial?206:200,
    headers:{'Content-Type':'video/mp4','Content-Length':partial?'2':'4',ETag:clipETag,'Last-Modified':clipDate,...(partial?{'Content-Range':'bytes 0-1/4'}:{})}});
}
test('If-Range absent keeps ordinary 206 without forwarding arbitrary headers',async()=>{
  responder=conditionalClipFixture;
  const r=await responseFor('clip','sup',undefined,{Range:'bytes=0-1','X-Arbitrary':'do-not-forward'},EID);
  assert.equal(r.status,206);assert.equal((await r.arrayBuffer()).byteLength,2);
  const sent=new Headers(calls.at(-1)!.init?.headers);assert.equal(sent.get('if-range'),null);assert.equal(sent.get('x-arbitrary'),null);
});
test('If-Range matching strong ETag preserves 206 and forwards only validated condition',async()=>{
  responder=conditionalClipFixture;
  const r=await responseFor('clip','sup',undefined,{Range:'bytes=0-1','If-Range':clipETag},EID);
  assert.equal(r.status,206);assert.equal((await r.arrayBuffer()).byteLength,2);
  assert.equal(new Headers(calls.at(-1)!.init?.headers).get('if-range'),clipETag);
  assert.equal(r.headers.get('etag'),clipETag);
});
test('If-Range matching IMF-fixdate preserves 206',async()=>{
  responder=conditionalClipFixture;
  const r=await responseFor('clip','sup',undefined,{Range:'bytes=0-1','If-Range':clipDate},EID);
  assert.equal(r.status,206);assert.equal((await r.arrayBuffer()).byteLength,2);
  assert.equal(new Headers(calls.at(-1)!.init?.headers).get('if-range'),clipDate);
  assert.equal(r.headers.get('last-modified'),clipDate);
});
test('If-Range divergent ETag or date preserves complete 200 and body',async()=>{
  responder=conditionalClipFixture;
  for(const validator of ['"clip-old"','Sat, 28 Nov 2026 00:00:00 GMT']) {
    const r=await responseFor('clip','sup',undefined,{Range:'bytes=0-1','If-Range':validator},EID);
    assert.equal(r.status,200);assert.equal(r.headers.get('content-range'),null);assert.equal(r.headers.get('content-length'),'4');
    assert.deepEqual(new Uint8Array(await r.arrayBuffer()),new Uint8Array([1,2,3,4]));
  }
});
test('invalid If-Range rejected before any upstream request',async()=>{
  responder=conditionalClipFixture;
  for(const validator of ['', 'W/"clip-v1"','*','"one", "two"','Sun, 31 Feb 2026 00:00:00 GMT','Mon, 29 Nov 2026 00:00:00 GMT','"'+ 'x'.repeat(129)+'"','opaque-unquoted']) {
    await error(await responseFor('clip','sup',undefined,{Range:'bytes=0-1','If-Range':validator},EID),400);
  }
  assert.equal(calls.length,0);
});
test('valid If-Range without Range is ignored and complete 200 preserved',async()=>{
  responder=conditionalClipFixture;
  const r=await responseFor('clip','sup',undefined,{'If-Range':clipETag},EID);
  assert.equal(r.status,200);assert.equal((await r.arrayBuffer()).byteLength,4);
  assert.equal(new Headers(calls.at(-1)!.init?.headers).get('if-range'),null);
});
test('If-Range validator blocks controls and cross-resource forwarding',async()=>{
  for(const value of ['"tag"\r\nX-Injected: value','"tab\tinside"','"non-ascii-é"','Sun, 29 Nov 2026 99:00:00 GMT'])assert.throws(()=>validateIfRange(value));
  await assert.rejects(()=>upstream('runs',{},undefined,undefined,undefined,clipETag));assert.equal(calls.length,0);
});
test('conditional Range retains 404 and 416 behavior',async()=>{
  for(const code of [404,416]) {
    responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response('',{status:code,headers:code===416?{'Content-Range':'*/4'}:{}}):Response.json(event());
    const r=await responseFor('clip','sup',undefined,{Range:'bytes=9-','If-Range':clipETag},EID);await error(r,code);
    if(code===404)assert.equal(r.headers.get('retry-after'),'2');else assert.equal(r.headers.get('content-range'),'bytes */4');
  }
});
test('conditional 206 inconsistent validator rejected and arbitrary response headers stripped',async()=>{
  responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response(new Uint8Array([1,2]),{status:206,headers:{'Content-Type':'video/mp4','Content-Length':'2','Content-Range':'bytes 0-1/4',ETag:'"another-version"'}}):Response.json(event());
  await error(await responseFor('clip','sup',undefined,{Range:'bytes=0-1','If-Range':clipETag},EID),502);
  responder=(url,init)=>{
    const r=conditionalClipFixture(url,init);
    if(url.pathname.endsWith('/clip')){r.headers.set('Set-Cookie','do-not-forward');r.headers.set('X-Arbitrary','do-not-forward');}
    return r;
  };
  const r=await responseFor('clip','sup',undefined,{Range:'bytes=0-1','If-Range':clipETag},EID);
  assert.equal(r.status,206);assert.equal(r.headers.get('set-cookie'),null);assert.equal(r.headers.get('x-arbitrary'),null);await r.arrayBuffer();
});
test('conditional fallback 200 cannot bypass clip size and content-type limits',async()=>{
  for(const headers of [{'Content-Type':'video/mp4','Content-Length':String(256*1024*1024+1)},{'Content-Type':'text/html','Content-Length':'1'}]){
    responder=url=>url.pathname.endsWith('/runs')?Response.json([run]):url.pathname.endsWith('/clip')?new Response(new Uint8Array([1]),{headers}):Response.json(event());
    await error(await responseFor('clip','sup',undefined,{Range:'bytes=0-1','If-Range':'"old-version"'},EID),502);
  }
});
test('real socket timeout covers headers and stalled JSON body; redirects never followed',async()=>{
  globalThis.fetch=originalFetch;
  process.env.VIGIA_ALLOW_LOCAL_HTTP='1';
  let mode='headers',redirectTargetHits=0;
  const server=createServer((req,res)=>{
    if(req.url==='/redirect-target'){redirectTargetHits++;res.end('must not reach');return;}
    if(mode==='body'){res.writeHead(200,{'Content-Type':'application/json'});res.write('[');}
    if(mode==='redirect'){res.writeHead(302,{Location:'/redirect-target'});res.end();}
  });
  await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
  const address=server.address();assert.ok(address&&typeof address==='object');
  process.env.VIGIA_BACKEND_URL=`http://127.0.0.1:${address.port}/api/v1`;
  try {
    for(mode of ['headers','body']) {const started=Date.now();await error(await responseFor('runs','sup',''),504);assert.ok(Date.now()-started>=3800);}
    mode='redirect';await error(await responseFor('runs','sup',''),502);assert.equal(redirectTargetHits,0);
  } finally {server.closeAllConnections();await new Promise<void>(resolve=>server.close(()=>resolve()));}
});
