/** Loopback-only deterministic UI fixture. Not production API, not Redis/YOLO evidence. */
import {createServer,type Server} from 'node:http';
import {randomBytes,randomUUID} from 'node:crypto';
import {spawn} from 'node:child_process';
import {createWriteStream} from 'node:fs';
import {readFile,writeFile,unlink,access,mkdir} from 'node:fs/promises';
import path from 'node:path';
import {hashPassword} from '../lib/passwords';
import {assignments,assignment,RID,OTHER,event,makeLatest,makeStatus,redisModel,run} from './demo-fixture';
const report=path.resolve('../reports/etapa5-local/fixture'),privateFile=path.resolve('.env.ui-test-credentials.json');
await mkdir(report,{recursive:true});
try{await access(privateFile);throw Error('private_test_file_exists');}catch(e){if((e as NodeJS.ErrnoException).code!=='ENOENT')throw e;}
let busy=false;try{await fetch('http://localhost:3150');busy=true;}catch{}if(busy)throw Error('fixture_port_busy');
const origin='http://localhost:3150',token=randomBytes(32).toString('hex'),secret=randomBytes(48).toString('hex'),basic=randomBytes(24).toString('hex');
const passwords=Object.fromEntries(['sup','worker3','worker7'].map(s=>[s,randomBytes(24).toString('base64url')]));
const users=Object.fromEntries(await Promise.all(Object.entries(passwords).map(async([s,p])=>[s,{password_hash:await hashPassword(p)}])));
const grantMap:Record<string,{role:string;grants:{run_id:string;camera_id:string;track_id?:number;binding_id?:string;run_created_at?:string}[]}>=assignments(),second={...run,run_id:OTHER,camera_id:'fixture-second'};
for(const [subject,a] of Object.entries(grantMap)){a.grants.push({...a.grants[0],run_id:OTHER,camera_id:second.camera_id,...(subject==='sup'?{}:{...assignment(subject==='worker3'?3:7),run_id:OTHER,camera_id:second.camera_id,binding_id:randomUUID()})});}
const model=redisModel(),counts:Record<string,number>={};
await writeFile(path.join(report,'control.json'),JSON.stringify({state:'receiving',events:12,delay_ms:0}));
const eventIds=Array.from({length:150},(_,i)=>`90000000-0000-4000-8000-${String(i).padStart(12,'0')}`);
const backend=createServer(async(req,res)=>{
  const control=JSON.parse(await readFile(path.join(report,'control.json'),'utf8'));
  if(req.headers.authorization!=='Basic '+Buffer.from('fixture:'+basic).toString('base64')){res.writeHead(401).end();return;}
  const url=new URL(req.url!,'http://fixture'),rid=url.searchParams.get('run_id')??RID,current=rid===OTHER?second:run;
  counts[url.pathname]=(counts[url.pathname]??0)+1;
  if(control.delay_ms)await new Promise(r=>setTimeout(r,control.delay_ms));
  res.setHeader('Content-Type','application/json');
  if(control.state==='offline'){req.socket.destroy();return;}
  if(control.state==='error'){res.end('{"invalid":"deterministic malformed upstream contract"}');return;}
  if(control.state==='missing'){res.writeHead(404).end('{}');return;}
  if(url.pathname.endsWith('/clip')&&control.clip_fixture){const bytes=await readFile(path.join(report,'codec-fixture.mp4'));res.writeHead(200,{'Content-Type':'video/mp4','Content-Length':bytes.length});res.end(bytes);return;}
  const s=makeStatus(),t=makeLatest();s.run={...current};t.telemetry.run_id=rid;if(rid===OTHER)t.telemetry.frame.frame_id=99;
  if(control.state==='finished'){s.state='finished';s.run.finished_at=new Date().toISOString() as any;t.run_finished=true;}
  if(['waiting','stale'].includes(control.state))s.state=control.state;
  if(control.state==='stale')t.stale=true;
  if(control.state==='indeterminate'){t.telemetry.frame.risk.risk.status='indeterminate';t.telemetry.frame.risk.risk.level='none';}
  if(control.state==='green'){t.telemetry.frame.risk.risk.status='monitoring';t.telemetry.frame.risk.risk.level='green';}
  if(control.state==='no-telemetry'&&url.pathname.endsWith('/telemetry/latest')){res.writeHead(404).end('{}');return;}
  if(control.state==='denied')s.run.camera_id='mismatch';
  const all=Array.from({length:Math.min(control.events??12,150)},(_,i)=>({...event(i%2?[7]:[3]),run_id:rid,event_id:eventIds[i],event:{...event(i%2?[7]:[3]).event,frame_id:30+i,timestamp_ms:1000+i*100,clip:i===0?'fixture-pending.mp4':null}}));
  const offset=Number(url.searchParams.get('offset')??0),limit=Number(url.searchParams.get('limit')??100);
  const data=url.pathname.endsWith('/runs')?[{...run,camera_id:control.state==='denied'?'mismatch':run.camera_id,finished_at:control.state==='finished'?s.run.finished_at:null},second]:url.pathname.endsWith('/status')?s:url.pathname.endsWith('/telemetry/latest')?t:
    url.pathname.endsWith('/alerts')?all.slice(offset,offset+limit):url.pathname.endsWith('/metrics')&&control.state==='finished'?{run_id:rid,received_at:run.created_at,metrics:{video:'fixture.mp4',modelo:'fixture',frames:120,alertas_criticos:12,fps_medio:15,pct_indeterminado:5,pct_aproximado:10,angulo_max_observado_deg:8,cobertura_balanco_pct:100,escala_px_por_m:100,escala_fonte:'fixture',imgsz:928,largura_carga_m:.6}}:
    url.pathname.includes('/alerts/')&&!url.pathname.endsWith('/clip')?all.find(e=>url.pathname.endsWith(e.event_id)):null;
  if(control.state==='finished')s.metrics_available=true;
  if(data===null||data===undefined){res.writeHead(404).end('{}');return;}res.end(JSON.stringify(data));
});
const store=createServer(async(req,res)=>{if(req.headers.authorization!=='Bearer '+token){res.writeHead(401).end();return;}const chunks:Buffer[]=[];for await(const chunk of req)chunks.push(chunk);try{const command=JSON.parse(Buffer.concat(chunks).toString()),control=JSON.parse(await readFile(path.join(report,'control.json'),'utf8'));res.setHeader('Content-Type','application/json');res.end(JSON.stringify({result:control.state==='expired'&&command[0]==='GET'&&String(command[1]).includes(':logout:')?'1':model.command(command)}));}catch{res.writeHead(503).end('{}');}});
const listen=(server:Server)=>new Promise<string>(r=>server.listen(0,'127.0.0.1',()=>r('http://127.0.0.1:'+(server.address() as {port:number}).port)));
const backendUrl=await listen(backend),storeUrl=await listen(store),log=createWriteStream(path.join(report,'next.log'));
const child=spawn(process.execPath,['node_modules/next/dist/bin/next','start','--hostname','127.0.0.1','--port','3150'],{windowsHide:true,stdio:['ignore','pipe','pipe'],env:{...process.env,NEXT_TELEMETRY_DISABLED:'1',VIGIA_ALLOW_LOCAL_HTTP:'1',VIGIA_APP_ORIGIN:origin,VIGIA_BACKEND_URL:backendUrl+'/api/v1',VIGIA_TUNNEL_USER:'fixture',VIGIA_TUNNEL_PASSWORD:basic,VIGIA_SESSION_SECRET:secret,VIGIA_AUTH_REDIS_URL:storeUrl,VIGIA_AUTH_REDIS_TOKEN:token,VIGIA_ASSIGNMENTS_JSON:JSON.stringify(grantMap),VIGIA_DEMO_USERS_JSON:JSON.stringify(users)}});
child.stdout.pipe(log);child.stderr.pipe(log);
await writeFile(privateFile,JSON.stringify({origin,passwords}),{mode:0o600});
console.log(JSON.stringify({fixture:'READY',origin,credentials:'private ignored local file; not printed',kind:'SIMULATED backend and Redis'}));
try{for(let i=0;i<3600;i++){if(child.exitCode!==null||await access(path.join(report,'stop')).then(()=>true,()=>false))break;await new Promise(r=>setTimeout(r,1000));}}
finally{child.kill();await new Promise<void>(r=>child.once('exit',()=>r()));backend.closeAllConnections();store.closeAllConnections();backend.close();store.close();await unlink(privateFile);await writeFile(path.join(report,'requests.json'),JSON.stringify({kind:'deterministic simulated UI fixtures',counts,private_credentials_removed:true},null,2));console.log('FIXTURE_CLEANED');}
