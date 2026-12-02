/** Real built Next.js -> real FastAPI, using only ephemeral local test credentials. */
import assert from 'node:assert/strict';
import { createHmac, randomBytes, createHash } from 'node:crypto';
import { spawn } from 'node:child_process';
import { createWriteStream } from 'node:fs';
import { readFile,writeFile,readdir,mkdir } from 'node:fs/promises';
import path from 'node:path';

const report=path.resolve(process.env.VIGIA_TEST_REPORT_DIR??'../reports/etapa3-local');
await mkdir(report,{recursive:true});
const port=Number(process.env.VIGIA_TEST_PORT??'3100');
assert.ok(Number.isInteger(port)&&port>1023&&port<65536);
const backend='http://127.0.0.1:8000/api/v1', origin='http://127.0.0.1:'+port;
const remote=async(p:string)=>{const r=await fetch(backend+'/'+p);assert.equal(r.status,200);return r.json();};
const runs=await remote('runs');
const run=runs.find((r:{camera_id:string})=>r.camera_id==='etapa1-repeat-2')??runs.find((r:{source_mode:string;finished_at:string})=>r.source_mode==='video'&&r.finished_at);
assert.ok(run,'A completed real local run is required');
const rid=run.run_id,q='?run_id='+rid;
const alerts=await remote('alerts'+q);assert.ok(alerts.length);
const eid=alerts[0].event_id,track=alerts[0].event.person_ids[0];
const canaries={user:'stage3-test-user-'+randomBytes(10).toString('hex'),password:'stage3-test-password-'+randomBytes(16).toString('hex'),secret:randomBytes(48).toString('base64url')};
const accounts={sup:{role:'supervisor',grants:[{run_id:rid,camera_id:run.camera_id}]},worker:{role:'worker',grants:[{run_id:rid,camera_id:run.camera_id,track_id:track}]}};
function cookie(sub:string) {
  const iat=Math.floor(Date.now()/1000),body=Buffer.from(JSON.stringify({sub,iat,exp:iat+3600,iss:'vigia-session-v1'})).toString('base64url');
  return '__Host-vigia-session='+body+'.'+createHmac('sha256',canaries.secret).update(body).digest('base64url');
}
const logfile=createWriteStream(path.join(report,'next-http.log'));
// Refuse an existing service: never mistake another build/process for this test server.
let occupied=false;try{await fetch(origin);occupied=true;}catch{}
assert.equal(occupied,false,'Integration port must be free');
const child=spawn(process.execPath,['node_modules/next/dist/bin/next','start','--hostname','127.0.0.1','--port',String(port)],{
  env:{...process.env,NEXT_TELEMETRY_DISABLED:'1',VIGIA_ALLOW_LOCAL_HTTP:'1',VIGIA_BACKEND_URL:backend,VIGIA_TUNNEL_USER:canaries.user,VIGIA_TUNNEL_PASSWORD:canaries.password,VIGIA_SESSION_SECRET:canaries.secret,VIGIA_ASSIGNMENTS_JSON:JSON.stringify(accounts)},stdio:['ignore','pipe','pipe'],windowsHide:true
});
child.stdout.pipe(logfile);child.stderr.pipe(logfile);
const checks:{name:string;status:number}[]=[];
async function check(name:string,url:string,expected:number,subject?:string,extra:RequestInit={}) {
  const r=await fetch(origin+url,{...extra,headers:{...(subject?{Cookie:cookie(subject)}:{}),...extra.headers}});
  assert.equal(r.status,expected,name);
  if(url.startsWith('/api/')) {
    const directives=(r.headers.get('cache-control')??'').split(',').map(s=>s.trim());
    assert.ok(directives.includes('private')&&directives.includes('no-store'));
  }
  checks.push({name,status:r.status});return r;
}
try {
  let ready=false;
  for(let i=0;i<100;i++) {try{if((await fetch(origin)).ok){ready=true;break;}}catch{} await new Promise(r=>setTimeout(r,200));}
  assert.ok(ready,'Built Next server did not start');
  await check('no cookie','/api/vigia/runs',401);
  await check('forged cookie','/api/vigia/runs',401,undefined,{headers:{Cookie:'__Host-vigia-session=invalid'}});
  const scoped=await(await check('authorized scoped runs','/api/vigia/runs',200,'sup')).json();assert.deepEqual(scoped,[run]);
  for(const name of ['status','telemetry','alerts','metrics']) {
    const r=await check('real '+name,'/api/vigia/'+name+q,200,'sup');const body=await r.json();
    assert.ok(!JSON.stringify(body).includes(canaries.password));
    if(name==='status')assert.equal(body.state,'finished');
    if(name==='alerts'){assert.equal(body.items.length,alerts.length);assert.equal(body.nextOffset,alerts.length);}
    if(name==='metrics')assert.equal(body.metrics.frames,960);
  }
  const workerStatus=await(await check('worker scoped status','/api/vigia/status'+q,200,'worker')).json();assert.equal('alerts_count' in workerStatus,false);
  const workerTelemetry=await(await check('worker finished not evaluable','/api/vigia/telemetry'+q,200,'worker')).json();assert.equal(workerTelemetry.personal_assessment,'not_evaluable');assert.equal('vision' in workerTelemetry,false);
  const workerAlerts=await(await check('worker filtered alerts','/api/vigia/alerts'+q,200,'worker')).json();
  for(const item of workerAlerts.items)assert.deepEqual(item.event.person_ids,[track]);
  await check('worker metrics denied','/api/vigia/metrics'+q,403,'worker');
  await check('worker clip denied','/api/vigia/clips/'+eid+q,403,'worker');
  await check('unassigned run denied','/api/vigia/status?run_id=ffffffff-ffff-4fff-8fff-ffffffffffff',403,'sup');
  await check('query manipulation denied','/api/vigia/alerts'+q+'&track_id=999',400,'sup');
  await check('duplicate UUID denied','/api/vigia/status'+q+'&run_id='+rid,400,'sup');
  await check('post rejected','/api/vigia/runs',405,'sup',{method:'POST'});
  await check('head rejected','/api/vigia/runs',405,'sup',{method:'HEAD'});
  await check('no catch-all proxy','/api/vigia/anything?url=https://example.com',404,'sup');
  const upstreamClip=await fetch(backend+'/alerts/'+eid+'/clip'+q);assert.equal(upstreamClip.status,200);
  const original=Buffer.from(await upstreamClip.arrayBuffer());
  const etag=upstreamClip.headers.get('etag'),modified=upstreamClip.headers.get('last-modified');
  assert.ok(etag&&modified,'Real backend must expose representation validators');
  const full=await check('full clip','/api/vigia/clips/'+eid+q,200,'sup');assert.equal(full.headers.get('content-type'),'video/mp4');
  const data=Buffer.from(await full.arrayBuffer());assert.deepEqual(data,original);
  const part=await check('bounded range','/api/vigia/clips/'+eid+q,206,'sup',{headers:{Range:'bytes=0-99'}});assert.equal(part.headers.get('content-range'),`bytes 0-99/${original.length}`);assert.deepEqual(Buffer.from(await part.arrayBuffer()),original.subarray(0,100));
  const suffix=await check('suffix range','/api/vigia/clips/'+eid+q,206,'sup',{headers:{Range:'bytes=-100'}});assert.deepEqual(Buffer.from(await suffix.arrayBuffer()),original.subarray(-100));
  const open=await check('open range','/api/vigia/clips/'+eid+q,206,'sup',{headers:{Range:'bytes=100-'}});assert.deepEqual(Buffer.from(await open.arrayBuffer()),original.subarray(100));
  await check('unsatisfiable range','/api/vigia/clips/'+eid+q,416,'sup',{headers:{Range:'bytes=999999999-'}});
  await check('multi range denied','/api/vigia/clips/'+eid+q,400,'sup',{headers:{Range:'bytes=0-1,4-5'}});
  const conditionalResults=[];
  for(const [name,validator,expected] of [['matching ETag',etag,206],['matching date',modified,206],['divergent ETag','"obsolete-test-version"',200],['divergent date','Sat, 01 Jan 2000 00:00:00 GMT',200]] as const){
    const headers={Range:'bytes=0-99','If-Range':validator};
    const direct=await fetch(backend+'/alerts/'+eid+'/clip'+q,{headers});assert.equal(direct.status,expected,name+' direct');
    const proxied=await check('If-Range '+name,'/api/vigia/clips/'+eid+q,expected,'sup',{headers});
    const directData=Buffer.from(await direct.arrayBuffer()),proxyData=Buffer.from(await proxied.arrayBuffer());
    assert.deepEqual(proxyData,directData);
    assert.equal(proxied.headers.get('content-range'),direct.headers.get('content-range'));
    assert.equal(proxied.headers.get('etag'),etag);assert.equal(proxied.headers.get('last-modified'),modified);
    conditionalResults.push({name,status:proxied.status,bytes:proxyData.length,sha256:createHash('sha256').update(proxyData).digest('hex')});
  }
  for(const validator of ['W/'+etag,'"one", "two"','invalid','Sun, 31 Feb 2026 00:00:00 GMT'])await check('If-Range invalid','/api/vigia/clips/'+eid+q,400,'sup',{headers:{Range:'bytes=0-99','If-Range':validator}});
  await check('conditional unsatisfiable range','/api/vigia/clips/'+eid+q,416,'sup',{headers:{Range:'bytes=999999999-','If-Range':etag}});
  const tokens=[canaries.user,canaries.password,canaries.secret,Buffer.from(canaries.user+':'+canaries.password).toString('base64'),backend,'VIGIA_TUNNEL_PASSWORD','VIGIA_SESSION_SECRET','ngrok-skip-browser-warning','vigia-session-v1'];
  let scanned=0;
  async function scan(dir:string) {for(const f of await readdir(dir,{withFileTypes:true})){const p=path.join(dir,f.name);if(f.isDirectory())await scan(p);else{const text=await readFile(p,'utf8');assert.ok(tokens.every(t=>!text.includes(t)),'Private marker leaked to static asset');scanned++;}}}
  await scan('.next/static');
  const page=await(await fetch(origin)).text();assert.ok(tokens.every(t=>!page.includes(t)));
  await writeFile(path.join(report,'http-integration.json'),JSON.stringify({backend:'local FastAPI',run_id:rid,checks,conditional_results:conditionalResults,static_files_scanned:scanned,secret_markers_found:0,clip_sha256:createHash('sha256').update(data).digest('hex')},null,2));
  console.log(JSON.stringify({passed:checks.length,static_files_scanned:scanned,secret_markers_found:0,run_id:rid}));
} finally {child.kill();logfile.end();}
