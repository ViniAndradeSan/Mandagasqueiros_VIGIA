/** Operator-only live-run harness. No application endpoint, no automatic human confirmation. */
import nextEnv from '@next/env';
import { readFile, writeFile, access, mkdir } from 'node:fs/promises';
import { createWriteStream } from 'node:fs';
import { spawn, execFileSync } from 'node:child_process';
import { randomBytes } from 'node:crypto';
import path from 'node:path';
import { checkRevoked, redis, privateKey } from '../lib/auth-store';
import { HttpError } from '../lib/errors';
import { consumeConsoleDecision, helperAlive, validateRequest } from '../scripts/association-channel';

const mode=process.argv[2],folder=path.resolve(process.argv[3]??''),root=path.resolve('..');
const base='http://127.0.0.1:8014/api/v1/',origin='http://127.0.0.1:3144';
const ensure=(ok:unknown,code:string)=>{if(!ok)throw Error(code);};
async function exists(file:string){try{await access(file);return true;}catch{return false;}}
async function remote(resource:string){const r=await fetch(base+resource,{signal:AbortSignal.timeout(1500)});ensure(r.ok,'api_unavailable');return r.json();}
function load() {
  for(const name of Object.keys(process.env))if(name.startsWith('VIGIA_'))delete process.env[name];
  nextEnv.loadEnvConfig(process.cwd(),false,{info(){},error(){}},true);
}
async function preflight() {
  ensure(folder.startsWith(path.join(root,'reports/etapa4-associacao')+path.sep),'invalid_report_folder');
  for(const file of ['.env.local','.demo-credentials.json','.env.associacao-backup','.env.provision-check.tmp']) {
    execFileSync('git',['check-ignore','--quiet','--','frontend/'+file],{cwd:root,stdio:'ignore'});
    ensure(!execFileSync('git',['ls-files','--','frontend/'+file],{cwd:root,encoding:'utf8'}).trim(),'private_file_tracked');
  }
  load();
  for(const name of ['VIGIA_AUTH_REDIS_URL','VIGIA_AUTH_REDIS_TOKEN','VIGIA_SESSION_SECRET'])ensure(process.env[name]?.trim(),name);
  const u=new URL(process.env.VIGIA_AUTH_REDIS_URL!);ensure(u.protocol==='https:'&&!u.username&&!u.password&&!u.search&&!u.hash&&u.pathname==='/','VIGIA_AUTH_REDIS_URL');
  ensure(Buffer.byteLength(process.env.VIGIA_SESSION_SECRET!)>=32,'VIGIA_SESSION_SECRET');
  ensure(!await exists('.demo-credentials.json'),'operational_credentials_exist_STOP');
  for(const name of ['VIGIA_ASSIGNMENTS_JSON','VIGIA_DEMO_USERS_JSON']) {
    const value=process.env[name];if(value?.trim())ensure(Object.keys(JSON.parse(value)).length===0,'operational_grants_or_users_exist_STOP');
  }
  ensure(await exists('.next/BUILD_ID'),'build_missing');
  ensure((await remote('health')).status==='ok','api_unavailable');
  let busy=false;try{await fetch(origin,{signal:AbortSignal.timeout(700)});busy=true;}catch{}
  ensure(!busy,'frontend_test_port_busy');
  const probe='vigia:test:association-preflight:'+randomBytes(16).toString('hex');
  // Only a unique read, never a write into application counters/revocations during preflight.
  ensure(await redis(['GET',probe])===null,'redis_preflight_read_failed');
  await mkdir(folder,{recursive:true});
  await writeFile(path.join(folder,'preflight.json'),JSON.stringify({status:'PASS',private_files_ignored:true,operational_credentials_or_grants:false,
    redis_configured:true,redis_authenticated_read:true,api_healthy:true,built_frontend:true,frontend_port_free:true,production_changes:false},null,2));
  process.stdout.write(JSON.stringify({preflight:'PASS',operational_credentials_or_grants:false,redis:'PASS',api:'PASS'})+'\n');
}
async function validateCurrent(request:any) {
  const run=request.run,q='?run_id='+run.run_id;
  const [status,latest]=await Promise.all([remote('status'+q),remote('telemetry/latest'+q)]);
  ensure(status.run.run_id===run.run_id&&status.run.camera_id===run.camera_id&&status.run.created_at===run.created_at,'ASSOCIACAO_REQUER_NOVA_RUN');
  ensure(status.state==='receiving'&&!latest.stale&&!latest.run_finished&&status.telemetry_age_s<5,'ASSOCIACAO_REQUER_NOVA_RUN');
  const live=JSON.parse(await readFile(path.join(folder,'live-state.json'),'utf8'));
  ensure(Date.now()-live.observed_at_ms<2000&&live.loss_or_change_since_capture===false,'ASSOCIACAO_REQUER_NOVA_RUN');
  for(const person of request.people)ensure(person.track_id>=0&&latest.telemetry.frame.vision.people.some((p:any)=>p.id===person.track_id)&&
    live.people.some((p:any)=>p.username===person.username&&p.track_id===person.track_id),'ASSOCIACAO_REQUER_NOVA_RUN');
  return {status,latest};
}
async function apply() {
  load();
  const environmentBefore=await readFile('.env.local','utf8');
  const request=JSON.parse(await readFile(path.join(folder,'confirmation-request.json'),'utf8'));
  const consoleMode=mode==='apply-console';
  ensure(consoleMode||!await exists(path.join(folder,'channel.json')),'visible_console_confirmation_required');
  const decision=consoleMode?await consumeConsoleDecision(folder,request):undefined;
  const confirmation=decision?{phrase:'CONFIRMO_ASSOCIACAO_NOVA_RUN',...decision.run,
    ...Object.fromEntries(decision.people.map(p=>[p.username,p.track_id])),received_at:new Date(decision.responded_at_ms).toISOString()}:
    JSON.parse(await readFile(path.join(folder,'human-confirmation.json'),'utf8'));
  ensure(confirmation.phrase==='CONFIRMO_ASSOCIACAO_NOVA_RUN','exact_confirmation_required');
  for(const key of ['run_id','camera_id','created_at'])ensure(confirmation[key]===request.run[key],'confirmation_mismatch');
  for(const p of request.people)ensure(confirmation[p.username]===p.track_id,'confirmation_mismatch');
  ensure(!await exists('.demo-credentials.json'),'operational_credentials_exist_STOP');
  const before=await validateCurrent(request);await writeFile(path.join(folder,'before-confirmed-provision.json'),JSON.stringify(before.status,null,2));
  const people=request.people,run=request.run;
  const args=[run.run_id,run.camera_id,run.created_at,'worker-a',String(people.find((p:any)=>p.username==='worker-a').track_id),
    'worker-b',String(people.find((p:any)=>p.username==='worker-b').track_id)];
  const execute=(extra:string[])=>execFileSync(process.execPath,['--import',import.meta.resolve('tsx'),'scripts/create-demo-accounts.ts',...args,...extra],
    {cwd:process.cwd(),encoding:'utf8',stdio:['ignore','pipe','pipe'],windowsHide:true});
  const dry=JSON.parse(execute(['--dry-run']));ensure(dry.mode==='dry-run','dry_run_failed');
  await validateCurrent(request);
  if(consoleMode){await helperAlive(folder);await validateRequest(folder,JSON.parse(await readFile(path.join(folder,'console-request.json'),'utf8')));}
  ensure(await readFile('.env.local','utf8')===environmentBefore,'unexpected_environment_change');
  const provision=JSON.parse(execute([]));ensure(provision.mode==='provisioned','provision_failed');
  const environmentAfter=await readFile('.env.local','utf8');
  const protectedText=(source:string)=>source.replace(/^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*('(?:\\'|[^'])*'|"(?:\\.|[^"\\])*"|[^\r\n]*)([ \t]*(?:#[^\r\n]*)?)(\r?\n|$)/gm,
    (full,name:string,_value:string,comment:string)=>['VIGIA_ASSIGNMENTS_JSON','VIGIA_DEMO_USERS_JSON'].includes(name)?(comment.trim()?comment+'\n':''):full);
  const oldProtected=protectedText(environmentBefore),newProtected=protectedText(environmentAfter);
  const preserved=newProtected===oldProtected||(!oldProtected.endsWith('\n')&&newProtected===oldProtected+(environmentBefore.includes('\r\n')?'\r\n':'\n'));
  await writeFile(path.join(folder,'private-env-preservation.json'),JSON.stringify({only_authorized_variables_changed:preserved,redis_backend_comments_and_unrelated_content_preserved:preserved},null,2));
  ensure(preserved,'unexpected_environment_change');
  const immediatelyAfter=await remote('status?run_id='+run.run_id);
  await writeFile(path.join(folder,'after-provision-status.json'),JSON.stringify(immediatelyAfter,null,2));
  if(process.platform==='win32')execFileSync('powershell.exe',['-NoProfile','-NonInteractive','-Command',
    "$p=Join-Path (Get-Location) '.demo-credentials.json';$a=Get-Acl -LiteralPath $p;$a.SetAccessRuleProtection($true,$false);$u=[Security.Principal.WindowsIdentity]::GetCurrent().Name;$r=New-Object Security.AccessControl.FileSystemAccessRule($u,'FullControl','Allow');$a.AddAccessRule($r);Set-Acl -LiteralPath $p -AclObject $a"],{stdio:'ignore',windowsHide:true});
  load();
  await writeFile(path.join(folder,'provision-summary.json'),JSON.stringify({status:'PASS',accounts:provision.accounts,variables:provision.variables,
    confirmed_by:consoleMode?'operator via local visible console':'operator in chat',confirmation_received_at:confirmation.received_at,applied_at:new Date().toISOString()},null,2));
  const passwords=JSON.parse(await readFile('.demo-credentials.json','utf8')) as Record<string,string>;
  const markers=[process.env.VIGIA_AUTH_REDIS_URL!,process.env.VIGIA_AUTH_REDIS_TOKEN!,process.env.VIGIA_SESSION_SECRET!,...Object.values(passwords)];
  const users=JSON.parse(process.env.VIGIA_DEMO_USERS_JSON!);for(const v of Object.values(users) as {password_hash:string}[])markers.push(v.password_hash);
  const basic=randomBytes(24).toString('base64url');markers.push(basic);
  const log=createWriteStream(path.join(folder,'next-live.log'));
  const child=spawn(process.execPath,['node_modules/next/dist/bin/next','start','--hostname','127.0.0.1','--port','3144'],
    {stdio:['ignore','pipe','pipe'],windowsHide:true,env:{...process.env,NEXT_TELEMETRY_DISABLED:'1',VIGIA_BACKEND_URL:base.replace(/\/$/,''),
      VIGIA_APP_ORIGIN:origin,VIGIA_ALLOW_LOCAL_HTTP:'1',VIGIA_TUNNEL_USER:'local-association-validation',VIGIA_TUNNEL_PASSWORD:basic}});
  child.stdout.pipe(log);child.stderr.pipe(log);
  const checks:unknown[]=[];let allReceiving=immediatelyAfter.state==='receiving';
  async function check(name:string,url:string,expected:number,cookie?:string,options:RequestInit={}) {
    const r=await fetch(origin+url,{...options,headers:{...(cookie?{Cookie:cookie}:{}),...options.headers},signal:AbortSignal.timeout(6000)});
    const text=await r.text();ensure(!markers.some(m=>m&&text.includes(m)),'private_marker_in_response');
    const state=await remote('status?run_id='+run.run_id);if(state.state!=='receiving')allReceiving=false;
    checks.push({name,status:r.status,expected,run_state:state.state,frame:state.latest_frame_id});
    await writeFile(path.join(folder,'quick-progress.json'),JSON.stringify({all_checks_during_receiving:allReceiving,checks},null,2));
    ensure(r.status===expected,'http_check_failed_'+name);return {response:r,body:text?JSON.parse(text):null};
  }
  try {
    let ready=false;for(let i=0;i<50;i++){try{if((await fetch(origin)).ok){ready=true;break;}}catch{}await new Promise(r=>setTimeout(r,100));}ensure(ready,'frontend_start_failed');
    const html=await(await fetch(origin)).text();ensure(!markers.some(m=>m&&html.includes(m)),'private_marker_in_html');
    const cookies:Record<string,string>={};
    for(const username of ['supervisor-demo','worker-a','worker-b']) {
      const {response}=await check('login_'+username,'/api/auth/login',200,undefined,{method:'POST',headers:{Origin:origin,'Content-Type':'application/json'},body:JSON.stringify({username,password:passwords[username]})});
      const header=response.headers.get('set-cookie')!;ensure(header.includes('Secure')&&header.includes('HttpOnly')&&header.includes('SameSite=Strict'),'cookie_flags');cookies[username]=header.split(';')[0];
      const {body}=await check('session_'+username,'/api/auth/session',200,cookies[username]);ensure(body.role===(username==='supervisor-demo'?'supervisor':'worker'),'role_mismatch');
    }
    const q='?run_id='+run.run_id;
    const scoped=await check('supervisor_scope','/api/vigia/runs',200,cookies['supervisor-demo']);ensure(scoped.body.length===1&&scoped.body[0].run_id===run.run_id&&scoped.body[0].camera_id===run.camera_id,'scope_mismatch');
    for(const p of people) {
      const cookie=cookies[p.username];
      const personal=await check('personal_'+p.username,'/api/vigia/telemetry'+q,200,cookie);ensure(personal.body.vision===undefined&&personal.body.depth===undefined&&personal.body.run_id===run.run_id,'projection_mismatch');
      ensure(Object.keys(personal.body).every(k=>['run_id','frame_id','timestamp_ms','state','personal_assessment'].includes(k)),'projection_extra_fields');
      await writeFile(path.join(folder,'personal-'+p.username+'.json'),JSON.stringify(personal.body,null,2));
      const alerts=await check('alerts_'+p.username,'/api/vigia/alerts'+q,200,cookie);
      for(const item of alerts.body.items)ensure(item.event.person_ids.length===1&&item.event.person_ids[0]===p.track_id&&item.event.clip===undefined&&item.event.scale===undefined,'alert_isolation_failed');
      for(const suffix of ['&track_id=999','&camera_id=other','&role=supervisor'])await check('query_denied_'+p.username+suffix.split('=')[0],'/api/vigia/alerts'+q+suffix,400,cookie);
      await check('other_run_denied_'+p.username,'/api/vigia/status?run_id=00000000-0000-4000-8000-000000000000',403,cookie);
      await check('metrics_denied_'+p.username,'/api/vigia/metrics'+q,403,cookie);
      await check('clips_denied_'+p.username,'/api/vigia/clips/00000000-0000-4000-8000-000000000000'+q,403,cookie);
    }
    const configured=JSON.parse(process.env.VIGIA_ASSIGNMENTS_JSON!);
    for(const username of ['worker-a','worker-b']) {
      const identity=JSON.stringify([username,configured[username].grants[0]]);
      const value=await redis(['GET',privateKey('binding',identity)]);ensure(typeof value==='string'&&/^\d+$/.test(value),'real_redis_binding_missing');
    }
    for(const username of ['worker-a','worker-b','supervisor-demo']) {
      const attempts=await redis(['GET',privateKey('attempt',username)]),attemptTtl=await redis(['TTL',privateKey('attempt',username)]);
      ensure(Number(attempts)>=1&&typeof attemptTtl==='number'&&attemptTtl>0&&attemptTtl<=900,'real_redis_attempt_missing');
      await check('logout_'+username,'/api/auth/logout',200,cookies[username],{method:'POST',headers:{Origin:origin}});
      await check('copied_token_denied_'+username,'/api/auth/session',401,cookies[username]);
      const token=cookies[username].split('=')[1];let denied=false;try{await checkRevoked(token);}catch(e){denied=e instanceof HttpError&&e.status===401;}ensure(denied,'real_redis_logout_missing');
      const remaining=await redis(['TTL',privateKey('logout',token)]);ensure(typeof remaining==='number'&&remaining>0&&remaining<=3600,'real_redis_logout_ttl');
    }
    await writeFile(path.join(folder,'quick-tests.json'),JSON.stringify({status:allReceiving?'PASS':'PARTIAL',all_checks_during_receiving:allReceiving,checks,redis_real:true,https_browser:'PENDING',credentials_printed:false},null,2));
    process.stdout.write(JSON.stringify({status:allReceiving?'ASSOCIACAO_VALIDADA_LOCALMENTE':'ASSOCIACAO_VALIDADA_COM_JANELA_PARCIAL',checks:checks.length,https:'PENDENTE'})+'\n');
  }catch(e){
    await writeFile(path.join(folder,'quick-tests.json'),JSON.stringify({status:'PARTIAL',provisioned:true,all_checks_during_receiving:allReceiving,checks,https_browser:'PENDING',failure:'sanitized_check_failure'},null,2));throw e;
  }finally {child.kill();await new Promise<void>(resolve=>{if(child.exitCode!==null)resolve();else child.once('exit',()=>resolve());});log.end();}
}
try {if(mode==='preflight')await preflight();else if(mode==='apply'||mode==='apply-console')await apply();else throw Error('invalid_mode');}
catch(e){const code=e instanceof Error&&/^[a-zA-Z0-9_]+$/.test(e.message)?e.message:'sanitized_live_validation_error';process.stdout.write(JSON.stringify({status:'STOPPED',code})+'\n');process.exitCode=1;}
