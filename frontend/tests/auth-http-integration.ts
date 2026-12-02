/** Real compiled Next process; backend + Redis REST are explicitly local TEST FIXTURES. */
import assert from 'node:assert/strict';
import { createServer, type Server } from 'node:http';
import { spawn } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import { createWriteStream } from 'node:fs';
import { mkdir, writeFile, readdir, readFile } from 'node:fs/promises';
import path from 'node:path';
import { hashPassword } from '../lib/passwords';
import { assignments, RID, OTHER, EID, run, event, makeStatus, makeLatest, redisModel } from './demo-fixture';

const report=path.resolve('../reports/etapa4-local/http-auth');await mkdir(report,{recursive:true});
const port=3140,origin='http://127.0.0.1:'+port;
let occupied=false;try{await fetch(origin);occupied=true;}catch{}
assert.equal(occupied,false,'Port 3140 must be free');
const secret=randomBytes(48).toString('base64url'),redisToken=randomBytes(24).toString('hex'),backendSecret=randomBytes(24).toString('hex');
const passwords=Object.fromEntries(['sup','worker3','worker7'].map(s=>[s,randomBytes(24).toString('base64url')]));
const users:Record<string,{password_hash:string}>=Object.fromEntries(await Promise.all(Object.entries(passwords).map(async([s,p])=>[s,{password_hash:await hashPassword(p)}] as const)));
const model=redisModel();let latest=makeLatest(),status=makeStatus(),redisDown=false;
const listen=(server:Server)=>new Promise<string>(resolve=>server.listen(0,'127.0.0.1',()=>resolve('http://127.0.0.1:'+(server.address() as {port:number}).port)));
const backend=createServer((req,res)=>{
  if(req.headers.authorization!=='Basic '+Buffer.from('fixture:'+backendSecret).toString('base64')){res.writeHead(401).end();return;}
  res.setHeader('Content-Type','application/json');const url=new URL(req.url!,'http://local');
  const data=url.pathname.endsWith('/runs')?[run]:url.pathname.endsWith('/status')?status:url.pathname.endsWith('/telemetry/latest')?latest:
    url.pathname.endsWith('/alerts')?[event([3]),event([7]),event([3,7])]:undefined;
  if(!data){res.writeHead(404).end('{}');return;}res.end(JSON.stringify(data));
});
const store=createServer(async(req,res)=>{
  if(redisDown){res.writeHead(503).end();return;}
  if(req.method!=='POST'||req.headers.authorization!=='Bearer '+redisToken){res.writeHead(401).end();return;}
  const parts:Buffer[]=[];for await(const part of req)parts.push(part);
  try{res.setHeader('Content-Type','application/json');res.end(JSON.stringify({result:model.command(JSON.parse(Buffer.concat(parts).toString()))}));}
  catch{res.writeHead(500).end('{}');}
});
const backendUrl=await listen(backend),redisUrl=await listen(store),log=createWriteStream(path.join(report,'next-http.log'));
const child=spawn(process.execPath,['node_modules/next/dist/bin/next','start','--hostname','127.0.0.1','--port',String(port)],{
  windowsHide:true,stdio:['ignore','pipe','pipe'],env:{...process.env,NEXT_TELEMETRY_DISABLED:'1',VIGIA_ALLOW_LOCAL_HTTP:'1',
    VIGIA_BACKEND_URL:backendUrl+'/api/v1',VIGIA_TUNNEL_USER:'fixture',VIGIA_TUNNEL_PASSWORD:backendSecret,
    VIGIA_SESSION_SECRET:secret,VIGIA_ASSIGNMENTS_JSON:JSON.stringify(assignments()),VIGIA_DEMO_USERS_JSON:JSON.stringify(users),
    VIGIA_APP_ORIGIN:origin,VIGIA_AUTH_REDIS_URL:redisUrl,VIGIA_AUTH_REDIS_TOKEN:redisToken}});
child.stdout.pipe(log);child.stderr.pipe(log);
const checks:{name:string;status:number}[]=[];
async function check(name:string,route:string,expected:number,cookie?:string,options:RequestInit={}) {
  const r=await fetch(origin+route,{...options,headers:{...(cookie?{Cookie:cookie}:{}),...options.headers}});
  assert.equal(r.status,expected,name);if(route.startsWith('/api/'))assert.ok(r.headers.get('cache-control')?.includes('no-store'));
  checks.push({name,status:r.status});return r;
}
const post=(body:unknown,headers:Record<string,string>={}):RequestInit=>({method:'POST',headers:{Origin:origin,'Content-Type':'application/json',...headers},body:JSON.stringify(body)});
async function signIn(subject:string){const r=await check('login '+subject,'/api/auth/login',200,undefined,post({username:subject,password:passwords[subject]}));
  const cookie=r.headers.get('set-cookie')!;assert.ok(cookie.includes('HttpOnly')&&cookie.includes('Secure')&&cookie.includes('SameSite=Strict')&&cookie.includes('Max-Age=3600'));return cookie.split(';')[0];}
const q='?run_id='+RID;
try {
  let ready=false;for(let i=0;i<100;i++){try{if((await fetch(origin)).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,100));}
  assert.ok(ready,'Next did not start');
  const html=await(await check('login page','/',200)).text();assert.ok(html.includes('type="password"')&&html.includes('autoComplete="current-password"')&&html.includes('method="post"'));
  await check('no session','/api/vigia/runs',401);
  await check('cross origin blocked','/api/auth/login',403,undefined,post({username:'sup',password:passwords.sup},{Origin:'https://evil.invalid'}));
  const a=await check('unknown account','/api/auth/login',401,undefined,post({username:'unknown',password:passwords.sup}));
  const b=await check('wrong password','/api/auth/login',401,undefined,post({username:'sup',password:'wrong'}));assert.deepEqual(await a.json(),await b.json());
  const cookies={sup:await signIn('sup'),worker3:await signIn('worker3'),worker7:await signIn('worker7')};
  for(const [subject,id] of [['worker3',3],['worker7',7]] as const) {
    const cookie=cookies[subject];
    const body=await(await check('personal alerts '+id,'/api/vigia/alerts'+q,200,cookie)).json();assert.equal(body.items.length,2);
    for(const item of body.items){assert.deepEqual(item.event.person_ids,[id]);assert.equal(item.event.clip,undefined);assert.equal(item.event.scale,undefined);}
    await check('deny metrics '+id,'/api/vigia/metrics'+q,403,cookie);
    await check('deny clips '+id,'/api/vigia/clips/'+EID+q,403,cookie);
    await check('deny run manipulation '+id,'/api/vigia/status?run_id='+OTHER,403,cookie);
    await check('deny track manipulation '+id,'/api/vigia/alerts'+q+'&track_id=7',400,cookie);
    const telemetry=await(await check('personal telemetry '+id,'/api/vigia/telemetry'+q,200,cookie)).json();assert.equal(telemetry.vision,undefined);
  }
  const group=await(await check('supervisor group view','/api/vigia/alerts'+q,200,cookies.sup)).json();assert.equal(group.items.length,3);
  await check('session role','/api/auth/session',200,cookies.worker3);
  latest.telemetry.frame.vision.people=latest.telemetry.frame.vision.people.filter(p=>p.id!==3);
  await check('lost track revoked','/api/vigia/alerts'+q,403,cookies.worker3);
  latest=makeLatest();await check('reused ID remains revoked','/api/vigia/alerts'+q,403,cookies.worker3);
  await check('worker7 unaffected','/api/vigia/alerts'+q,200,cookies.worker7);
  status.state='stale';await check('stale denied','/api/vigia/alerts'+q,503,cookies.worker7);status=makeStatus();
  await check('logout CSRF denied','/api/auth/logout',403,cookies.worker7,post({}, {Origin:'https://evil.invalid'}));
  const out=await check('logout','/api/auth/logout',200,cookies.worker7,post({}));assert.ok(out.headers.get('set-cookie')?.includes('Max-Age=0'));
  await check('copied token after logout','/api/vigia/runs',401,cookies.worker7);
  for(let i=0;i<4;i++)await check('failed retry '+i,'/api/auth/login',401,undefined,post({username:'worker3',password:'wrong'}));
  const limited=await check('attempt limit','/api/auth/login',429,undefined,post({username:'worker3',password:passwords.worker3}));assert.equal(limited.headers.get('retry-after'),'900');
  redisDown=true;await check('store unavailable denies session','/api/vigia/runs',503,cookies.sup);
  const markers=[secret,redisToken,backendSecret,...Object.values(passwords),...Object.values(users).map(v=>v.password_hash)];
  async function files(dir:string):Promise<string[]>{const entries=await readdir(dir,{withFileTypes:true});return(await Promise.all(entries.map(e=>e.isDirectory()?files(path.join(dir,e.name)):Promise.resolve([path.join(dir,e.name)])))).flat();}
  const assets=await files('.next/static');for(const file of assets){const source=await readFile(file,'utf8');for(const marker of markers)assert.equal(source.includes(marker),false,'private marker in client asset');}
  for(const marker of markers)assert.equal(html.includes(marker),false,'private marker in HTML');
  const result={status:'PASS',kind:'Real compiled Next HTTP; SIMULATED backend and Redis REST fixtures, not external deployment',checks,static_files:assets.length,private_marker_hits:0};
  await writeFile(path.join(report,'http-integration.json'),JSON.stringify(result,null,2));
  process.stdout.write(JSON.stringify({status:result.status,checks:checks.length,static_files:assets.length,private_marker_hits:0})+'\n');
}finally {
  child.kill();await new Promise<void>(resolve=>{if(child.exitCode!==null)resolve();else child.once('exit',()=>resolve());});
  backend.closeAllConnections();store.closeAllConnections();await Promise.all([new Promise<void>(r=>backend.close(()=>r())),new Promise<void>(r=>store.close(()=>r()))]);log.end();
}
