/** Opt-in real Redis validation. Never imported by the fixture suite or application. */
import nextEnv from '@next/env';
import { randomBytes, randomUUID } from 'node:crypto';
import { appendFile, readFile, writeFile, mkdir, readdir, stat } from 'node:fs/promises';
import { execFileSync, spawn } from 'node:child_process';
import { createServer } from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { redis, privateKey, limitLogin, checkBinding, checkRevoked, revokeToken } from '../lib/auth-store';
import { HttpError } from '../lib/errors';

const root=path.resolve('..'),report=path.join(root,'reports/etapa4-redis-real');
const script=fileURLToPath(import.meta.url),worker=process.argv[2]==='worker';
const originalFetch=globalThis.fetch,created=new Set<string>();
let prefix='',phase='basic',operation='preflight',lastStatus:number|null=null;
class SafeFailure extends Error {constructor(readonly code:string){super(code);}}
const assert:(ok:unknown,code:string)=>asserts ok=(ok,code)=>{if(!ok)throw new SafeFailure(code);};
const checkedNames=['VIGIA_AUTH_REDIS_URL','VIGIA_AUTH_REDIS_TOKEN','VIGIA_SESSION_SECRET'];
async function configure() {
  // Ignore check precedes every private read, including subprocesses.
  for(const file of ['frontend/.env.local','frontend/.demo-credentials.json']) {
    try {execFileSync('git',['check-ignore','--quiet','--',file],{cwd:root,stdio:'ignore'});}
    catch {throw new SafeFailure('private_file_not_ignored');}
    assert(!execFileSync('git',['ls-files','--',file],{cwd:root,encoding:'utf8'}).trim(),'private_file_tracked');
  }
  for(const name of Object.keys(process.env))if(name.startsWith('VIGIA_'))delete process.env[name];
  nextEnv.loadEnvConfig(process.cwd(),false,{info(){},error(){}},true);
  for(const name of checkedNames.slice(0,2))if(!process.env[name]?.trim())throw new SafeFailure(name);
  try {const u=new URL(process.env.VIGIA_AUTH_REDIS_URL!);assert(u.protocol==='https:'&&!u.username&&!u.password&&!u.search&&!u.hash&&u.pathname==='/','VIGIA_AUTH_REDIS_URL');}
  catch {throw new SafeFailure('VIGIA_AUTH_REDIS_URL');}
  if(/[\s\x00-\x1f\x7f]/.test(process.env.VIGIA_AUTH_REDIS_TOKEN!))throw new SafeFailure('VIGIA_AUTH_REDIS_TOKEN');
  if(!process.env.VIGIA_SESSION_SECRET) {
    if(worker)throw new SafeFailure('VIGIA_SESSION_SECRET');
    const value=randomBytes(48).toString('base64url');
    await appendFile('.env.local','\nVIGIA_SESSION_SECRET='+value+'\n');
    process.env.VIGIA_SESSION_SECRET=value;
  }
  if(Buffer.byteLength(process.env.VIGIA_SESSION_SECRET!)<32)throw new SafeFailure('VIGIA_SESSION_SECRET');
}
function mapped(key:string){return prefix+phase+':'+key;}
function transport() {
  globalThis.fetch=async(input,init)=>{
    // This wrapper changes only test key names, leaving actual production Lua/logic unchanged.
    const args=JSON.parse(String(init?.body)) as (string|number)[];
    const name=String(args[0]);let indexes:number[]=[];
    if(['SET','GET','EXPIRE','TTL','DEL'].includes(name))indexes=[1];
    else if(name==='EVAL')indexes=Array.from({length:Number(args[2])},(_,i)=>i+3);
    else throw new SafeFailure('command_not_allowlisted');
    for(const i of indexes){args[i]=mapped(String(args[i]));assert(String(args[i]).startsWith(prefix),'namespace_violation');created.add(String(args[i]));}
    const response=await originalFetch(input,{...init,body:JSON.stringify(args)});lastStatus=response.status;return response;
  };
}
async function command(args:(string|number)[]){return redis(args);}
async function expectedError(action:()=>Promise<unknown>,status:number,code:string){
  try{await action();}catch(e){assert(e instanceof HttpError&&e.status===status&&e.code===code,'unexpected_error_contract');return;}
  throw new SafeFailure('expected_error_not_received');
}
async function ttl(key:string,upper:number){const value=await command(['TTL',key]);assert(typeof value==='number'&&value>0&&value<=upper,'ttl_missing_or_wrong');return value as number;}
const token='synthetic-not-a-login-token',binding='redis-validation-binding',rollback='redis-validation-rollback';
async function child(action:string,clientPhase:string) {
  // Register possible writes before spawn, so even a killed client cannot orphan its keys.
  const logicalKeys=action.startsWith('counter-')?[privateKey('attempt','shared-worker'),privateKey('attempt','GLOBAL')]:
    action.startsWith('logout-')?[privateKey('logout',token)]:action==='binding-observe'?[privateKey('binding',binding)]:[];
  for(const key of logicalKeys)created.add(prefix+clientPhase+':'+key);
  const env={...process.env};for(const name of Object.keys(env))if(name.startsWith('VIGIA_'))delete env[name];
  const data=await new Promise<string>((resolve,reject)=>{
    const processChild=spawn(process.execPath,['--conditions=react-server','--import',import.meta.resolve('tsx'),script,'worker',action,prefix,clientPhase],
      {cwd:process.cwd(),env,windowsHide:true,stdio:['ignore','pipe','pipe']});
    let stdout='',overflow=false;processChild.stdout.on('data',chunk=>{stdout+=String(chunk);if(stdout.length>65536){overflow=true;processChild.kill();}});
    // Never echo a subprocess stack, environment or raw network error.
    processChild.stderr.resume();
    const timer=setTimeout(()=>{processChild.kill();reject(new SafeFailure('child_deadline'));},15000);
    processChild.once('error',()=>{clearTimeout(timer);reject(new SafeFailure('child_start_failed'));});
    processChild.once('exit',code=>{clearTimeout(timer);if(code!==0||overflow)reject(new SafeFailure('isolated_check_failed'));else resolve(stdout);});
  });
  const result=JSON.parse(data) as {ok:boolean;keys:string[]};assert(result.ok&&Array.isArray(result.keys),'isolated_check_failed');
  for(const key of result.keys){assert(key.startsWith(prefix),'namespace_violation');created.add(key);}
}
async function workerMain(action:string) {
  if(action==='missing-token') {
    delete process.env.VIGIA_AUTH_REDIS_TOKEN;let calls=0;globalThis.fetch=async()=>{calls++;throw Error();};
    await expectedError(()=>redis(['GET','test']),503,'auth_store_unavailable');assert(calls===0,'missing_credential_network_call');return;
  }
  transport();
  if(action==='counter-create')await limitLogin('shared-worker');
  else if(action==='counter-observe'){assert(await command(['GET',privateKey('attempt','shared-worker')])==='1','shared_counter_not_observed');await limitLogin('shared-worker');}
  else if(action==='counter-restarted'){assert(await command(['GET',privateKey('attempt','shared-worker')])==='2','counter_not_persistent');await ttl(privateKey('attempt','shared-worker'),900);}
  else if(action==='logout-create')await revokeToken(token);
  else if(action==='logout-observe'){await expectedError(()=>checkRevoked(token),401,'invalid_session');await ttl(privateKey('logout',token),3600);}
  else if(action==='binding-observe')await expectedError(()=>checkBinding(binding,100,false),403,'assignment_revalidation_required');
  else throw new SafeFailure('invalid_worker_action');
}
async function scanSecrets() {
  const markers=new Set<string>();
  for(const [name,value] of Object.entries(process.env))if(name.startsWith('VIGIA_')&&value&&
    /(SECRET|TOKEN|PASSWORD|USER|REDIS_URL|DEMO_USERS_JSON)/.test(name)) {
    if(name==='VIGIA_DEMO_USERS_JSON'){try{const users=JSON.parse(value);for(const v of Object.values(users) as {password_hash?:string}[])if(v.password_hash)markers.add(v.password_hash);}catch{}}
    else markers.add(value);
  }
  try{const values=JSON.parse(await readFile('.demo-credentials.json','utf8'));for(const v of Object.values(values))if(typeof v==='string')markers.add(v);}catch{}
  const files=new Set<string>(execFileSync('git',['ls-files','--cached','--others','--exclude-standard'],{cwd:root,encoding:'utf8'}).trim().split(/\r?\n/).filter(Boolean));
  async function walk(dir:string){try{for(const item of await readdir(dir,{withFileTypes:true})){const p=path.join(dir,item.name);if(item.isDirectory())await walk(p);else files.add(path.relative(root,p));}}catch{}}
  await walk(path.resolve('.next'));await walk(path.join(root,'reports'));
  let hits=0,count=0;for(const relative of files){const file=path.resolve(root,relative);if(!file.startsWith(root+path.sep))continue;
    try{if((await stat(file)).size>100*1024*1024)continue;const bytes=await readFile(file);count++;if([...markers].some(v=>bytes.includes(Buffer.from(v))))hits++;}catch{}}
  assert(hits===0,'secret_marker_detected');return {files_scanned:count,marker_hits:hits};
}
async function main() {
  await configure();
  if(process.argv[2]==='preflight'){const scan=await scanSecrets();process.stdout.write(JSON.stringify({configuration:'valid',...scan})+'\n');return;}
  if(worker){prefix=process.argv[4];phase=process.argv[5];assert(/^vigia:test:stage4:[a-f0-9-]{36}:$/.test(prefix),'invalid_test_prefix');await workerMain(process.argv[3]);
    process.stdout.write(JSON.stringify({ok:true,keys:[...created]}));return;}
  await mkdir(report,{recursive:true});
  prefix='vigia:test:stage4:'+randomUUID()+':';transport();
  const checks:{name:string;status:'PASS';detail?:unknown}[]=[];
  const check=async(name:string,action:()=>Promise<unknown>)=>{operation=name;const detail=await action();checks.push({name,status:'PASS',...(detail===undefined?{}:{detail})});};
  let failure:unknown,cleanup=false;
  try {
    await check('secret_scan_before',scanSecrets);
    await check('REST_SET_GET_EXPIRE_TTL_DEL',async()=>{
      assert(await command(['SET','basic','value','EX',120])==='OK','set_result');assert(await command(['GET','basic'])==='value','get_result');
      assert(await command(['EXPIRE','basic',60])===1,'expire_result');const observed=await ttl('basic',60);
      assert(await command(['DEL','basic'])===1,'del_result');assert(await command(['GET','basic'])===null,'deleted_value_visible');return {ttl_seconds:observed};
    });
    await check('EVAL_individual_window_900_limit_5',async()=>{
      phase='individual';for(let i=0;i<5;i++)await limitLogin('individual');await expectedError(()=>limitLogin('individual'),429,'try_later');
      assert(await command(['GET',privateKey('attempt','individual')])==='6','individual_count');await ttl(privateKey('attempt','individual'),900);await ttl(privateKey('attempt','GLOBAL'),900);
    });
    await check('EVAL_global_window_900_limit_120',async()=>{
      phase='global';for(let i=0;i<120;i++)await limitLogin('user-'+i);await expectedError(()=>limitLogin('user-120'),429,'try_later');
      assert(await command(['GET',privateKey('attempt','GLOBAL')])==='121','global_count');await ttl(privateKey('attempt','GLOBAL'),900);
    });
    await check('EVAL_concurrent_functional_atomicity',async()=>{
      phase='concurrent';const values=await Promise.allSettled(Array.from({length:12},()=>limitLogin('parallel')));
      assert(values.filter(v=>v.status==='fulfilled').length===5,'concurrent_allowed_count');
      assert(values.filter(v=>v.status==='rejected'&&v.reason instanceof HttpError&&v.reason.status===429).length===7,'concurrent_blocked_count');
      assert(await command(['GET',privateKey('attempt','parallel')])==='12','concurrent_counter');
    });
    await check('EVAL_sticky_binding_and_frame_regression',async()=>{
      phase='binding';await checkBinding(binding,10,false);await checkBinding(binding,11,false);
      await expectedError(()=>checkBinding(binding,12,true),403,'assignment_revalidation_required');
      await expectedError(()=>checkBinding(binding,100,false),403,'assignment_revalidation_required');
      await checkBinding(rollback,50,false);await expectedError(()=>checkBinding(rollback,49,false),403,'assignment_revalidation_required');
      await expectedError(()=>checkBinding(rollback,100,false),403,'assignment_revalidation_required');
      assert(await command(['TTL',privateKey('binding',binding)])===-1,'binding_unexpected_ttl');
      await child('binding-observe',phase);
    });
    await check('logout_revocation_TTL_3600_process_A_B_restart',async()=>{
      phase='logout';await child('logout-create',phase);await child('logout-observe',phase);await child('logout-observe',phase);
      await expectedError(()=>checkRevoked(token),401,'invalid_session');return {ttl_seconds:await ttl(privateKey('logout',token),3600)};
    });
    await check('counter_process_A_B_restart',async()=>{
      phase='shared';await child('counter-create',phase);await child('counter-observe',phase);await child('counter-restarted',phase);
    });
    await check('isolated_missing_credential_fail_closed',async()=>{await child('missing-token','isolated');});
    // Transport-failure checks run against disposable local HTTP servers, never a modified real credential.
    await check('timeout_redirect_size_external_errors_fail_closed',async()=>{
      const actual={url:process.env.VIGIA_AUTH_REDIS_URL,token:process.env.VIGIA_AUTH_REDIS_TOKEN,local:process.env.VIGIA_ALLOW_LOCAL_HTTP};
      let mode='headers',redirectHits=0;
      const server=createServer((req,res)=>{
        if(req.url==='/redirect-target'){redirectHits++;res.end('{}');return;}
        if(mode==='headers')return;
        if(mode==='body'){res.writeHead(200,{'Content-Type':'application/json'});res.write('{');return;}
        if(mode==='redirect'){res.writeHead(302,{Location:'/redirect-target'});res.end();return;}
        if(mode==='large'){res.end('x'.repeat(4097));return;}
        if(mode==='error'){res.end(JSON.stringify({error:'sanitized-test-error'}));return;}
        res.writeHead(401).end('{}');
      });
      await new Promise<void>(resolve=>server.listen(0,'127.0.0.1',resolve));
      try{
        process.env.VIGIA_AUTH_REDIS_URL='http://127.0.0.1:'+(server.address() as {port:number}).port;
        process.env.VIGIA_AUTH_REDIS_TOKEN='synthetic-transport-test';process.env.VIGIA_ALLOW_LOCAL_HTTP='1';globalThis.fetch=originalFetch;
        for(const next of ['headers','body','redirect','large','error','unauthorized']){mode=next;await expectedError(()=>redis(['GET','test']),503,'auth_store_unavailable');}
        assert(redirectHits===0,'redirect_was_followed');
      }finally{
        for(const [key,value] of Object.entries({VIGIA_AUTH_REDIS_URL:actual.url,VIGIA_AUTH_REDIS_TOKEN:actual.token,VIGIA_ALLOW_LOCAL_HTTP:actual.local}))if(value===undefined)delete process.env[key];else process.env[key]=value;
        server.closeAllConnections();await new Promise<void>(resolve=>server.close(()=>resolve()));transport();
      }
    });
  }catch(e){failure=e;}
  finally {
    operation=failure?operation:'cleanup';globalThis.fetch=originalFetch;
    try {
      for(const key of created){assert(key.startsWith(prefix),'namespace_violation');if(await redis(['GET',key])!==null)assert(await redis(['DEL',key])===1,'cleanup_delete');assert(await redis(['GET',key])===null,'cleanup_remaining_key');}
      cleanup=true;
    }catch{cleanup=false;if(!failure)failure=new SafeFailure('cleanup_failed');}
  }
  const summary={status:failure?'FAIL':'PASS',provider:'Upstash-compatible',region:'not_obtained',checks,cleanup:{pass:cleanup,keys_registered:created.size},
    ...(failure?{failed_operation:operation,error:failure instanceof SafeFailure?failure.code:failure instanceof HttpError?`${failure.status} ${failure.code}`:'sanitized_external_error',http_status:lastStatus}:{})};
  await writeFile(path.join(report,'redis-results.json'),JSON.stringify(summary,null,2));
  if(failure)throw new SafeFailure('redis_validation_stopped');
  const scan=await scanSecrets();await writeFile(path.join(report,'secret-scan.json'),JSON.stringify(scan,null,2));
  process.stdout.write(JSON.stringify({status:'PASS',checks:checks.length,cleanup:true,keys:created.size,secret_marker_hits:scan.marker_hits})+'\n');
}
try{await main();}catch(e){
  const code=e instanceof SafeFailure?e.code:e instanceof HttpError?`${e.status} ${e.code}`:'sanitized_validation_error';
  process.stdout.write(JSON.stringify({status:'STOPPED',operation,code})+'\n');process.exitCode=1;
}
