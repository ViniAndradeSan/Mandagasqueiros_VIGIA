/** Opt-in synthetic integration test. Never imported by the application or fixture suite.
 * Real YOLO/CUDA, FastAPI, compiled Next and external Redis; automatic COLOR rule is
 * authorized only for generated test figures, never a human identity assertion.
 */
import nextEnv from '@next/env';
import { randomBytes, randomUUID } from 'node:crypto';
import { readFile, writeFile, access, readdir, unlink } from 'node:fs/promises';
import { createWriteStream } from 'node:fs';
import { spawn, execFileSync, type ChildProcess } from 'node:child_process';
import { createServer } from 'node:http';
import path from 'node:path';
import { redis, privateKey } from '../lib/auth-store';
import { hashPassword } from '../lib/passwords';

const uiMode=process.argv.includes('--ui'),privateUi=path.resolve('.env.ui-auto-credentials.json');
const root=path.resolve('..'),folder=path.resolve(process.argv[2]??''),origin=uiMode?'http://localhost:3146':'http://127.0.0.1:3146',base='http://127.0.0.1:8014/api/v1/';
class Failure extends Error {constructor(readonly code:string){super(code);}}
const ensure:(ok:unknown,code:string)=>asserts ok=(ok,code)=>{if(!ok)throw new Failure(code);};
const delay=(ms:number)=>new Promise(r=>setTimeout(r,ms));
const exists=async(file:string)=>{try{await access(file);return true;}catch{return false;}};
const save=async(name:string,value:unknown)=>writeFile(path.join(folder,name),JSON.stringify(value,null,2));
const remote=async(resource:string)=>{const r=await fetch(base+resource,{signal:AbortSignal.timeout(3000)});ensure(r.ok,'source_api_unavailable');return r.json();};
let next:ChildProcess|undefined,observer:ChildProcess|undefined,bridge:ReturnType<typeof createServer>|undefined;
let originalEnvironment:Buffer|undefined,prefix='',assignment:any,completed=false,errorCode:string|undefined;
const created=new Set<string>(),markers:string[]=[],checks:{name:string;status:number;state:string}[]=[],commands:Record<string,number>={};
const cookies:Record<string,string>={};let bridgeUrl='',childEnv:NodeJS.ProcessEnv={...process.env},allReceiving=true;
const logs:ReturnType<typeof createWriteStream>[]=[];
async function stop(child?:ChildProcess){if(!child||child.exitCode!==null||child.signalCode!==null)return;child.kill();await new Promise<void>(r=>child.once('exit',()=>r()));}
function launch(args:string[],env:NodeJS.ProcessEnv,logName:string,executable=process.execPath){
  const log=createWriteStream(path.join(folder,logName));logs.push(log);
  const child=spawn(executable,args,{cwd:process.cwd(),env,windowsHide:true,stdio:['ignore','pipe','pipe']});
  child.stdout!.pipe(log,{end:false});child.stderr!.pipe(log,{end:false});child.once('exit',()=>log.end());return child;
}
async function ready(){for(let i=0;i<150;i++){ensure(next?.exitCode===null,'next_start_failed');try{if((await fetch(origin,{signal:AbortSignal.timeout(500)})).ok)return;}catch{}await delay(100);}throw new Failure('next_not_ready');}
async function current(){
  ensure(!await exists(path.join(folder,'auto-invalidated.json')),'assignment_invalidated');
  const q='?run_id='+assignment.run.run_id;
  const [s,l]=await Promise.all([remote('status'+q),remote('telemetry/latest'+q)]);
  const live=JSON.parse(await readFile(path.join(folder,'auto-live.json'),'utf8'));
  ensure(s.run.run_id===assignment.run.run_id&&s.run.camera_id===assignment.run.camera_id&&s.run.created_at===assignment.run.created_at,'run_identity_changed');
  ensure(s.state==='receiving'&&!l.stale&&!l.run_finished&&Date.now()-live.observed_at_ms<2500&&!live.loss_or_change_since_assignment,'not_current_receiving');
  for(const p of assignment.people)ensure(l.telemetry.frame.vision.people.some((v:any)=>v.id===p.track_id)&&live.people.some((v:any)=>v.username===p.username&&v.track_id===p.track_id),'assigned_track_lost');
  return s;
}
async function check(name:string,route:string,status:number,cookie?:string,options:RequestInit={}){
  await current();
  const r=await fetch(origin+route,{...options,headers:{...(cookie?{Cookie:cookie}:{}),...options.headers},signal:AbortSignal.timeout(6500)});
  const text=await r.text();ensure(!markers.some(m=>m&&text.includes(m)),'private_marker_in_response');
  ensure(r.status===status,'http_'+name.replace(/[^a-z0-9]/gi,'_')+'_'+r.status+'_expected_'+status);
  if(route.startsWith('/api/'))ensure(r.headers.get('cache-control')?.includes('no-store'),'cache_control_missing');
  const state=await current();allReceiving&&=state.state==='receiving';checks.push({name,status:r.status,state:state.state});await save('http-progress.json',{checks});
  return {headers:r.headers,body:text?JSON.parse(text):null};
}
const post=(body:unknown,extra:Record<string,string>={}):RequestInit=>({method:'POST',headers:{Origin:origin,'Content-Type':'application/json',...extra},body:JSON.stringify(body)});
async function assets(dir:string):Promise<string[]>{const entries=await readdir(dir,{withFileTypes:true});return(await Promise.all(entries.map(e=>e.isDirectory()?assets(path.join(dir,e.name)):Promise.resolve([path.join(dir,e.name)])))).flat();}

try {
  ensure(folder.startsWith(path.join(root,'reports/etapa4-associacao')+path.sep),'invalid_report_folder');
  ensure(!await exists(path.join(folder,'auto-authorization.json')),'test_already_started_no_automatic_retry');
  for(const file of ['.env.local','.demo-credentials.json']){
    execFileSync('git',['check-ignore','--quiet','--','frontend/'+file],{cwd:root,stdio:'ignore'});
    ensure(!execFileSync('git',['ls-files','--','frontend/'+file],{cwd:root,encoding:'utf8'}).trim(),'private_file_tracked');
  }
  originalEnvironment=await readFile('.env.local');
  ensure(!await exists('.demo-credentials.json'),'operational_credentials_exist');
  if(uiMode)ensure(!await exists(privateUi),'private_ui_credentials_exist');
  for(const key of Object.keys(process.env))if(key.startsWith('VIGIA_'))delete process.env[key];
  nextEnv.loadEnvConfig(process.cwd(),false,{info(){},error(){}},true);
  for(const key of ['VIGIA_AUTH_REDIS_URL','VIGIA_AUTH_REDIS_TOKEN','VIGIA_SESSION_SECRET'])ensure(process.env[key]?.trim(),'private_config_missing');
  const u=new URL(process.env.VIGIA_AUTH_REDIS_URL!);ensure(u.protocol==='https:'&&u.pathname==='/'&&!u.username&&!u.password&&!u.search&&!u.hash,'redis_endpoint_invalid');
  for(const key of ['VIGIA_DEMO_USERS_JSON','VIGIA_ASSIGNMENTS_JSON'])ensure(!process.env[key]?.trim()||Object.keys(JSON.parse(process.env[key]!)).length===0,'operational_accounts_exist');
  markers.push(process.env.VIGIA_AUTH_REDIS_URL!,process.env.VIGIA_AUTH_REDIS_TOKEN!,process.env.VIGIA_SESSION_SECRET!);
  ensure((await remote('health')).status==='ok','api_health_failed');
  ensure(await exists('.next/BUILD_ID'),'compiled_next_missing');
  let busy=false;try{await fetch(origin,{signal:AbortSignal.timeout(500)});busy=true;}catch{}ensure(!busy,'test_port_busy');
  ensure(await exists(path.join(folder,'media/sintetico.mp4')),'render_not_finished');
  prefix='vigia:test:auto:'+randomUUID()+':';
  ensure(await redis(['GET',prefix+'preflight'])===null,'redis_preflight_failed');
  const secret=randomBytes(48).toString('base64url'),bridgeToken=randomBytes(32).toString('hex'),basic=randomBytes(32).toString('hex');
  markers.push(secret,bridgeToken,basic);process.env.VIGIA_SESSION_SECRET=secret;
  const passwords=Object.fromEntries(['supervisor-demo','worker-a','worker-b'].map(s=>[s,randomBytes(24).toString('base64url')]));
  const users=Object.fromEntries(await Promise.all(Object.entries(passwords).map(async([s,p])=>[s,{password_hash:await hashPassword(p)}])));
  markers.push(...Object.values(passwords),...Object.values(users).map((v:any)=>v.password_hash));
  const source=await readFile('lib/auth-store.ts','utf8'),scripts=[...source.matchAll(/const script="([^"]+)"/g)].map(m=>m[1]);ensure(scripts.length===2,'redis_script_allowlist_changed');
  bridge=createServer(async(req,res)=>{
    try {
      ensure(req.method==='POST'&&req.url==='/'&&req.headers.authorization==='Bearer '+bridgeToken,'bridge_request_denied');
      const chunks:Buffer[]=[];let size=0;for await(const c of req){size+=c.length;ensure(size<=8192,'bridge_request_large');chunks.push(c);}
      const args=JSON.parse(Buffer.concat(chunks).toString());ensure(Array.isArray(args)&&args.every(x=>typeof x==='string'||typeof x==='number'),'bridge_invalid_command');
      let indexes:number[]=[];const name=args[0];
      if(name==='GET'&&args.length===2)indexes=[1];
      else if(name==='SET'&&args.length===5&&args[2]==='1'&&args[3]==='EX'&&args[4]===3600)indexes=[1];
      else if(name==='EVAL'&&typeof args[1]==='string'&&scripts.includes(args[1])&&typeof args[2]==='number'&&[1,2].includes(args[2])){
        ensure((args[2]===2&&args.length===5&&args[1].includes("'INCR'"))||(args[2]===1&&args.length===6&&args[1].includes("'revoked'")&&/^\d+$/.test(String(args[4]))&&['0','1'].includes(String(args[5]))),'bridge_script_args_invalid');
        indexes=Array.from({length:args[2]},(_,i)=>i+3);
      }else throw new Failure('bridge_command_denied');
      for(const i of indexes){ensure(typeof args[i]==='string'&&/^vigia:v1:(attempt|binding|logout):[a-f0-9]{64}$/.test(String(args[i])),'bridge_key_denied');args[i]=prefix+args[i];created.add(String(args[i]));}
      commands[name]=(commands[name]??0)+1;
      const result=await redis(args);res.setHeader('Content-Type','application/json');res.end(JSON.stringify({result}));
    }catch{res.writeHead(503,{'Content-Type':'application/json'}).end('{"error":"isolated_test_store_unavailable"}');}
  });
  await new Promise<void>(r=>bridge!.listen(0,'127.0.0.1',r));bridgeUrl='http://127.0.0.1:'+(bridge.address() as {port:number}).port;
  await save('auto-authorization.json',{scope:'synthetic_test_only',no_per_run_human_confirmation:true,authorization:'User: Sem confirmacao por run',mapping:{'worker-a':'blue synthetic figure','worker-b':'red synthetic figure'},no_automatic_retry:true,credentials:'ephemeral process environment only',redis:'real external Redis with isolated test namespace',human_confirmation:false});
  const observerEnv={...process.env};for(const key of Object.keys(observerEnv))if(key.startsWith('VIGIA_'))delete observerEnv[key];
  observer=launch([path.join(root,'reports/etapa4-associacao/auto_observer.py'),folder],observerEnv,'observer.log',path.join(root,'.venv-engine/Scripts/python.exe'));
  for(let i=0;i<1800;i++){
    ensure(observer.exitCode===null,'observer_ended_before_assignment');
    if(await exists(path.join(folder,'auto-assignment.json'))){assignment=JSON.parse(await readFile(path.join(folder,'auto-assignment.json'),'utf8'));break;}
    await delay(250);
  }
  ensure(assignment?.scope==='synthetic_test_only'&&assignment.human_confirmation===false,'automatic_assignment_missing');await current();
  const run=assignment.run,q='?run_id='+run.run_id;
  const grants:any={'supervisor-demo':{role:'supervisor',grants:[{run_id:run.run_id,camera_id:run.camera_id}]}};
  for(const p of assignment.people)grants[p.username]={role:'worker',grants:[{run_id:run.run_id,camera_id:run.camera_id,track_id:p.track_id,binding_id:randomUUID(),run_created_at:run.created_at}]};
  childEnv={...process.env,NEXT_TELEMETRY_DISABLED:'1',VIGIA_ALLOW_LOCAL_HTTP:'1',VIGIA_BACKEND_URL:base.slice(0,-1),VIGIA_TUNNEL_USER:'synthetic-test',VIGIA_TUNNEL_PASSWORD:basic,VIGIA_APP_ORIGIN:origin,VIGIA_AUTH_REDIS_URL:bridgeUrl,VIGIA_AUTH_REDIS_TOKEN:bridgeToken,VIGIA_DEMO_USERS_JSON:JSON.stringify(users),VIGIA_ASSIGNMENTS_JSON:JSON.stringify(grants)};
  const nextArgs=['node_modules/next/dist/bin/next','start','--hostname','127.0.0.1','--port','3146'];
  next=launch(nextArgs,childEnv,'next-auto.log');await ready();
  const html=await(await fetch(origin)).text();ensure(!markers.some(m=>html.includes(m)),'private_marker_in_html');
  await check('no session','/api/vigia/runs',401);
  await check('cross origin','/api/auth/login',403,undefined,post({username:'worker-a',password:passwords['worker-a']},{Origin:'https://evil.invalid'}));
  for(const subject of Object.keys(passwords)){
    const login=await check('login '+subject,'/api/auth/login',200,undefined,post({username:subject,password:passwords[subject]}));
    const c=login.headers.get('set-cookie')??'';ensure(['HttpOnly','Secure','SameSite=Strict','Max-Age=3600','Path=/'].every(x=>c.includes(x)),'cookie_flags_missing');cookies[subject]=c.split(';')[0];
    const session=await check('session '+subject,'/api/auth/session',200,cookies[subject]);ensure(session.body.role===grants[subject].role,'session_role_wrong');
    const runs=await check('scoped runs '+subject,'/api/vigia/runs',200,cookies[subject]);ensure(runs.body.length===1&&runs.body[0].run_id===run.run_id,'run_scope_wrong');
  }
  await check('supervisor telemetry','/api/vigia/telemetry'+q,200,cookies['supervisor-demo']);
  const eventId=randomUUID(),other=randomUUID();
  for(const p of assignment.people){
    const c=cookies[p.username];
    const t=await check('personal telemetry '+p.username,'/api/vigia/telemetry'+q,200,c);
    ensure(Object.keys(t.body).sort().join(',')==='frame_id,personal_assessment,run_id,state,timestamp_ms','worker_telemetry_leak');
    await check('deny metrics '+p.username,'/api/vigia/metrics'+q,403,c);
    await check('deny clips '+p.username,'/api/vigia/clips/'+eventId+q,403,c);
    await check('deny other run '+p.username,'/api/vigia/status?run_id='+other,403,c);
    for(const key of ['track_id','camera_id','role'])await check('deny '+key+' '+p.username,'/api/vigia/alerts'+q+'&'+key+'=other',400,c);
    const binding=prefix+privateKey('binding',JSON.stringify([p.username,grants[p.username].grants[0]]));
    const observed=await redis(['GET',binding]);ensure(typeof observed==='string'&&/^\d+$/.test(observed),'real_binding_missing');
  }
  let alertCount=0;const alertDeadline=Date.now()+60000;
  while(Date.now()<alertDeadline){await current();const group=await check('supervisor alerts','/api/vigia/alerts'+q,200,cookies['supervisor-demo']);alertCount=group.body.items.length;if(alertCount)break;await delay(1500);}
  const personalCounts:Record<string,number>={};
  for(const p of assignment.people){const a=await check('personal alerts '+p.username,'/api/vigia/alerts'+q,200,cookies[p.username]);personalCounts[p.username]=a.body.items.length;
    for(const item of a.body.items)ensure(JSON.stringify(item.event.person_ids)===JSON.stringify([p.track_id])&&item.event.clip===undefined&&item.event.scale===undefined,'worker_alert_leak');
  }
  for(const subject of Object.keys(passwords)){
    const key=prefix+privateKey('attempt',subject),count=await redis(['GET',key]),ttl=await redis(['TTL',key]);ensure(count==='1'&&typeof ttl==='number'&&ttl>0&&ttl<=900,'real_login_counter_wrong');
    const out=await check('logout '+subject,'/api/auth/logout',200,cookies[subject],post({}));ensure(out.headers.get('set-cookie')?.includes('Max-Age=0'),'logout_cookie_missing');
    await check('copied cookie revoked '+subject,'/api/vigia/runs',401,cookies[subject]);
    const token=cookies[subject].slice(cookies[subject].indexOf('=')+1),keyOut=prefix+privateKey('logout',token);
    ensure(await redis(['GET',keyOut])==='1','real_logout_missing');const ttlOut=await redis(['TTL',keyOut]);ensure(typeof ttlOut==='number'&&ttlOut>0&&ttlOut<=3600,'logout_ttl_wrong');
  }
  await stop(next);next=launch(nextArgs,childEnv,'next-auto-restarted.log');await ready();
  await check('revocation survives Next restart','/api/vigia/runs',401,cookies['worker-a']);
  if(uiMode){
    // Opt-in Stage 5 only: private credentials for normal browser login, never a URL/API bypass.
    await writeFile(privateUi,JSON.stringify({origin,passwords}),{mode:0o600});
    if(process.platform==='win32')execFileSync('pwsh.exe',['-NoProfile','-NonInteractive','-Command',
      "$ErrorActionPreference='Stop';$p=Join-Path (Get-Location) '.env.ui-auto-credentials.json';$u=[Security.Principal.WindowsIdentity]::GetCurrent().Name;& icacls.exe $p /inheritance:r /grant:r \"${u}:(F)\" \"$($env:COMPUTERNAME)\\CodexSandboxUsers:(R)\" | Out-Null;if($LASTEXITCODE -ne 0){throw 'Private test ACL failed'}"],{stdio:'ignore',windowsHide:true});
    await save('ui-ready.json',{origin,run,scope:'synthetic test only',expires_after_s:100,private_credential_file:true});
    console.log(JSON.stringify({ui:'READY',origin,run_id:run.run_id,window_s:100}));
    const deadline=Date.now()+100000;while(Date.now()<deadline&&!await exists(path.join(folder,'ui-complete.json'))){await current();await delay(500);}
    await save('ui-window.json',{completed:await exists(path.join(folder,'ui-complete.json')),scope:'browser tests are separately recorded; not an HTTPS proof'});
    await unlink(privateUi);
  }
  await stop(next);
  const staticFiles=await assets('.next/static');for(const file of staticFiles){const s=await readFile(file,'utf8');ensure(!markers.some(m=>s.includes(m)),'private_marker_in_static');}
  await save('http-result.json',{status:'PASS',scope:'automatic synthetic test only; no human supervised enrollment',run,people:assignment.people,checks,all_receiving:allReceiving,alerts:{supervisor:alertCount,personal:personalCounts,nonempty_filter_coverage:alertCount>0},redis:{real:true,isolated_namespace:true,commands},static_files:staticFiles.length,private_marker_hits:0,https:'PENDING; loopback HTTP test with Secure cookie carried explicitly by test client'});
  completed=true;console.log(JSON.stringify({http:'PASS',checks:checks.length,alert_count:alertCount,awaiting_natural_engine_end:true}));
}catch(e){errorCode=e instanceof Failure?e.code:'controlled_test_failure';console.log(JSON.stringify({status:'FAIL',error:errorCode}));}
finally {
  await stop(next);
  if(uiMode&&await exists(privateUi))await unlink(privateUi);
  let cleanup=true;let deleted=0;
  for(const key of created){try{ensure(key.startsWith(prefix)&&prefix.startsWith('vigia:test:auto:'),'cleanup_prefix_invalid');await redis(['DEL',key]);ensure(await redis(['GET',key])===null,'cleanup_not_verified');deleted++;}catch{cleanup=false;}}
  if(bridge){bridge.closeAllConnections();await new Promise<void>(r=>bridge!.close(()=>r()));}
  const unchanged=originalEnvironment?(await readFile('.env.local')).equals(originalEnvironment):false;
  await save('cleanup.json',{status:cleanup?'PASS':'FAIL',registered:created.size,deleted,private_environment_unchanged:unchanged,operational_credentials_file_absent:!await exists('.demo-credentials.json')});
  // Let the finite input end naturally. No loop, pause, invented confirmation or new run.
  if(observer&&observer.exitCode===null)await new Promise<void>(r=>observer!.once('exit',()=>r()));
  for(const log of logs)if(!log.writableFinished)await new Promise<void>(r=>log.once('finish',r));
  let leak=false;for(const name of ['next-auto.log','next-auto-restarted.log','observer.log'])if(await exists(path.join(folder,name))){const s=await readFile(path.join(folder,name),'utf8');if(markers.some(m=>s.includes(m)))leak=true;}
  const final=await exists(path.join(folder,'observer-final.json'))?JSON.parse(await readFile(path.join(folder,'observer-final.json'),'utf8')):null;
  const pass=completed&&cleanup&&unchanged&&!leak&&final?.engine_exit===0;
  await save('automatic-result.json',{status:pass?'TESTE_SINTETICO_AUTOMATIZADO_PASS':'PARTIAL',error:errorCode??null,http_pass:completed,cleanup_pass:cleanup,private_environment_unchanged:unchanged,private_marker_hits:leak?1:0,observer:final,human_confirmation:false,human_supervised_validation:'NOT_CLAIMED',https:'PENDING',etapa5:uiMode?'BROWSER_TEST_REQUESTED':'NOT_STARTED',...(uiMode?{browser_window_completed:await exists(path.join(folder,'ui-complete.json'))}:{})});
  console.log(JSON.stringify({status:pass?'TESTE_SINTETICO_AUTOMATIZADO_PASS':'PARTIAL',checks:checks.length,cleanup,private_environment_unchanged:unchanged,private_marker_hits:leak?1:0}));process.exitCode=pass?0:1;
}
