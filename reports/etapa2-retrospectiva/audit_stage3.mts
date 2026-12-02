/** Read-only audit against actual preserved payloads and isolated backend cases. */
import assert from 'node:assert/strict';
import {readFile,writeFile} from 'node:fs/promises';
import {randomBytes} from 'node:crypto';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import {runSchema,statusSchema,latestSchema,alertSchema,metricsSchema} from '../../frontend/lib/contracts.ts';
import {handler} from '../../frontend/lib/handlers.ts';
import {issueSessionCookie} from '../../frontend/lib/auth.ts';
import {getJson,pathFor} from '../../frontend/lib/upstream.ts';
const out=path.dirname(fileURLToPath(import.meta.url)),root=path.resolve(out,'../..');
const load=async(p:string)=>JSON.parse(await readFile(p,'utf8'));
const preserved=await load(path.join(root,'reports/etapa1-local/api-evidence.json'));
const cases=await load(path.join(out,'backend-cases.json'));
const checks:any[]=[];
for(const record of preserved.runs){
  assert.ok(runSchema.safeParse(record.run).success);
  for(const [key,schema] of [['status',statusSchema],['telemetry/latest',latestSchema],['metrics',metricsSchema]] as const){
    if(typeof record[key]==='object'){const p=schema.safeParse(record[key]);assert.ok(p.success,JSON.stringify(p.error));checks.push({name:'preserved '+key+' '+record.run.camera_id,pass:true});}
  }
  if(Array.isArray(record.alerts))for(const a of record.alerts)assert.ok(alertSchema.safeParse(a).success);
}
for(const c of cases){
  if(c.status===200 && c.path.includes('/telemetry/latest'))assert.ok(latestSchema.safeParse(c.body).success,c.name);
  if(c.status===200 && c.path.startsWith('/metrics'))assert.ok(metricsSchema.safeParse(c.body).success,c.name);
  if(c.status===200 && c.path.startsWith('/status'))assert.ok(statusSchema.safeParse(c.body).success,c.name);
}
checks.push({name:'isolated optional/null depth and metrics accepted',pass:true});
const legacy=structuredClone(cases.find((c:any)=>c.name==='latest_legacy_depth_null').body);delete legacy.telemetry.frame.depth;
assert.ok(latestSchema.safeParse(legacy).success);checks.push({name:'absent depth accepted',pass:true});
assert.equal(runSchema.safeParse({...preserved.runs[0].run,finished_at:undefined}).success,false);
checks.push({name:'finished_at optional in OpenAPI but mandatory in Zod',accepted:false,classification:'potential_future_break; current backend serializes default null'});
const actualFetch=globalThis.fetch;
process.env.VIGIA_BACKEND_URL='https://audit.invalid/api/v1';process.env.VIGIA_TUNNEL_USER='audit-user';process.env.VIGIA_TUNNEL_PASSWORD=randomBytes(20).toString('hex');process.env.VIGIA_SESSION_SECRET=randomBytes(48).toString('hex');
const real=preserved.runs.find((r:any)=>r.run.camera_id==='etapa1-yolo-synthetic');const rid=real.run.run_id;
process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify({sup:{role:'supervisor',grants:[{run_id:rid,camera_id:real.run.camera_id}]}});
const request=(resource:string)=>new Request('http://localhost/api/vigia/'+resource+'?run_id='+rid,{headers:{Cookie:issueSessionCookie('sup').split(';')[0]}});
try{
  for(const code of [404,409,422,503]){
    globalThis.fetch=async()=>Response.json({detail:'isolated-error'},{status:code});
    const r=await handler('status')(request('status'));
    // First upstream call verifies metadata via GET runs; same normalized behavior for JSON errors.
    assert.equal(r.status,code===404?404:502);
    checks.push({name:'upstream error mapping',backend_status:code,adapter_status:r.status,body:await r.json()});
  }
  globalThis.fetch=async()=>new Response('<html>fixture</html>',{headers:{'Content-Type':'text/html'}});
  assert.equal((await handler('status')(request('status'))).status,502);
  globalThis.fetch=async()=>{throw new DOMException('fixture','TimeoutError');};
  assert.equal((await handler('status')(request('status'))).status,504);
  delete process.env.VIGIA_BACKEND_URL;
  assert.equal((await handler('status')(request('status'))).status,503);
  assert.throws(()=>pathFor('http://outside.invalid' as any));
  assert.equal((await handler('status')(new Request('http://localhost/api/vigia/status',{method:'POST'}))).status,405);
  checks.push({name:'HTML timeout missing configuration path method',pass:true});
}finally{globalThis.fetch=actualFetch;}

// Real API read-only differential: conditional Range must not silently lose If-Range.
const backend='http://127.0.0.1:8000/api/v1';
const liveRuns=await (await actualFetch(backend+'/runs')).json();
const liveRun=liveRuns.find((r:any)=>r.camera_id==='etapa1-repeat-2')??liveRuns.find((r:any)=>r.source_mode==='video'&&r.finished_at);
if(liveRun){
  const lrid=liveRun.run_id;
  const events=await(await actualFetch(backend+'/alerts?run_id='+lrid)).json();
  const event=events.find((e:any)=>e.event.clip);
  if(event){
    process.env.VIGIA_BACKEND_URL=backend;process.env.VIGIA_ALLOW_LOCAL_HTTP='1';
    process.env.VIGIA_ASSIGNMENTS_JSON=JSON.stringify({sup:{role:'supervisor',grants:[{run_id:lrid,camera_id:liveRun.camera_id}]}});
    const headers={Range:'bytes=0-99','If-Range':'"audit-obsolete-etag"'};
    const direct=await actualFetch(backend+'/alerts/'+event.event_id+'/clip?run_id='+lrid,{headers});
    const directBytes=await direct.arrayBuffer();
    const forwarded=await handler('clip')(new Request('http://localhost/api/vigia/clips/'+event.event_id+'?run_id='+lrid,{headers:{...headers,Cookie:issueSessionCookie('sup').split(';')[0]}}),event.event_id);
    const forwardedBytes=await forwarded.arrayBuffer();
    const finding={name:'conditional_range_real_backend_vs_adapter',request_headers:headers,run_id:lrid,event_id:event.event_id,
      direct:{status:direct.status,bytes:directBytes.byteLength,content_range:direct.headers.get('content-range')},
      adapter:{status:forwarded.status,bytes:forwardedBytes.byteLength,content_range:forwarded.headers.get('content-range')},
      material_conflict:direct.status===200&&forwarded.status===206};
    checks.push(finding);
    console.log('RANGE DIFFERENTIAL',JSON.stringify(finding));
  }
}
await writeFile(path.join(out,'stage3-contract-checks.json'),JSON.stringify(checks,null,2));
console.log('CONTRACT CHECKS',checks.length,'material findings',checks.filter(c=>c.material_conflict).length);
