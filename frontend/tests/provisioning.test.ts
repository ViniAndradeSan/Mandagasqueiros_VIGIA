import { test } from 'node:test';
import assert from 'node:assert/strict';
import { mkdtemp, readFile, rm, writeFile, readdir } from 'node:fs/promises';
import { randomBytes } from 'node:crypto';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { verifyPassword } from '../lib/passwords';
import { RID, run } from './demo-fixture';

const provision=path.resolve('scripts/create-demo-accounts.ts'),loader=import.meta.resolve('tsx');
const valid=[RID,run.camera_id,run.created_at,'worker-a','5','worker-b','12'];
const invoke=(directory:string,args=valid)=>spawnSync(process.execPath,['--import',loader,provision,...args],{cwd:directory,encoding:'utf8',windowsHide:true});
async function temporary(action:(directory:string)=>Promise<void>) {
  const directory=await mkdtemp(path.join(tmpdir(),'vigia-demo-test-'));
  try{await action(directory);}finally{
    assert.ok(path.resolve(directory).startsWith(path.resolve(tmpdir())+path.sep)&&path.basename(directory).startsWith('vigia-demo-test-'));
    await rm(directory,{recursive:true,force:true});
  }
}
async function values(directory:string) {
  const module=import.meta.resolve('@next/env');
  const result=spawnSync(process.execPath,['--input-type=module','-e',
    `import mod from ${JSON.stringify(module)};const r=mod.loadEnvConfig(process.cwd(),false,{info(){},error(){}},true).combinedEnv;process.stdout.write(JSON.stringify({users:r.VIGIA_DEMO_USERS_JSON,assignments:r.VIGIA_ASSIGNMENTS_JSON,secret:r.VIGIA_SESSION_SECRET}));`],
    {cwd:directory,encoding:'utf8',windowsHide:true,env:{...process.env,VIGIA_DEMO_USERS_JSON:undefined,VIGIA_ASSIGNMENTS_JSON:undefined,VIGIA_SESSION_SECRET:undefined}});
  assert.equal(result.status,0,'dotenv_process_failed');
  const raw=JSON.parse(result.stdout);return {users:JSON.parse(raw.users),assignments:JSON.parse(raw.assignments),secret:raw.secret as string};
}
test('provisioner accepts explicit arbitrary tracks, hashes/salts and preserves $ through Next dotenv',async()=>temporary(async directory=>{
    const first=invoke(directory);assert.equal(first.status,0,first.stderr);
    const privateSource=await readFile(path.join(directory,'.demo-credentials.json'),'utf8');
    const passwords=JSON.parse(privateSource) as Record<string,string>;
    assert.deepEqual(Object.keys(passwords),['supervisor-demo','worker-a','worker-b']);
    for(const password of Object.values(passwords))assert.equal(first.stdout.includes(password),false);
    const {users,assignments,secret}=await values(directory);assert.ok(Buffer.byteLength(secret)>=32);
    for(const [name,password] of Object.entries(passwords))assert.equal(await verifyPassword(password,users[name].password_hash),true);
    assert.equal(assignments['worker-a'].grants[0].track_id,5);assert.equal(assignments['worker-b'].grants[0].track_id,12);
    assert.ok(assignments['worker-a'].grants[0].binding_id);assert.equal(assignments['worker-a'].grants[0].run_created_at,run.created_at);
    assert.notEqual(users['worker-a'].password_hash,users['worker-b'].password_hash);
    const second=invoke(directory);assert.notEqual(second.status,0);assert.ok((await readFile(path.join(directory,'.demo-credentials.json'),'utf8'))===privateSource);
}));
test('provisioner preserves existing Redis, backend, secret, comments, CRLF and unrelated multiline content byte for byte',async()=>temporary(async directory=>{
  const secret=randomBytes(48).toString('base64url'),token=randomBytes(24).toString('base64url');
  const preserved=`# keep this comment\r\nVIGIA_AUTH_REDIS_URL=https://fixture.invalid/\r\nVIGIA_AUTH_REDIS_TOKEN=${token}\r\nVIGIA_BACKEND_URL=https://backend.invalid/api/v1\r\nVIGIA_SESSION_SECRET=${secret}\r\nOTHER='first\r\nVIGIA_ASSIGNMENTS_JSON=literal-unrelated-text\r\nlast'\r\n`;
  await writeFile(path.join(directory,'.env.local'),preserved+"VIGIA_ASSIGNMENTS_JSON='{}'\r\nVIGIA_DEMO_USERS_JSON='{}'\r\n");
  const result=invoke(directory);assert.equal(result.status,0,result.stderr);
  const updated=await readFile(path.join(directory,'.env.local'),'utf8');assert.ok(updated.startsWith(preserved),'protected_content_changed');
  const parsed=await values(directory);assert.ok(parsed.secret===secret);assert.equal(parsed.assignments['worker-b'].grants[0].track_id,12);
  for(const value of [secret,token])assert.equal((result.stdout+result.stderr).includes(value),false);
}));
test('tracks and account names are mandatory, distinct and validated before any writes',async()=>temporary(async directory=>{
  const invalid=[valid.slice(0,3),[...valid.slice(0,4),'-1',...valid.slice(5)], [...valid.slice(0,6),'5'],
    [...valid.slice(0,4),'1.5',...valid.slice(5)],[...valid.slice(0,4),'9007199254740992',...valid.slice(5)],
    [...valid.slice(0,5),'worker-a','12'],[...valid.slice(0,3),'supervisor-demo',...valid.slice(4)],
    [...valid.slice(0,2),'2026-02-30T00:00:00Z',...valid.slice(3)]];
  for(const args of invalid){assert.notEqual(invoke(directory,args).status,0);assert.equal((await readdir(directory)).length,0);}
}));
test('dry-run prints only account/variable names and never creates or modifies private files',async()=>temporary(async directory=>{
  const source=`VIGIA_AUTH_REDIS_TOKEN=${randomBytes(24).toString('base64url')}\n`;await writeFile(path.join(directory,'.env.local'),source);
  const result=invoke(directory,[...valid,'--dry-run']);assert.equal(result.status,0,result.stderr);
  assert.deepEqual(JSON.parse(result.stdout),{mode:'dry-run',accounts:['supervisor-demo','worker-a','worker-b'],variables:['VIGIA_SESSION_SECRET','VIGIA_ASSIGNMENTS_JSON','VIGIA_DEMO_USERS_JSON']});
  assert.ok((await readFile(path.join(directory,'.env.local'),'utf8'))===source);assert.deepEqual(await readdir(directory),['.env.local']);
  for(const value of [RID,run.camera_id,run.created_at])assert.equal(result.stdout.includes(value),false);
}));
test('explicit credential rotation changes passwords/bindings while preserving the existing session secret',async()=>temporary(async directory=>{
  assert.equal(invoke(directory).status,0);const before=await values(directory),passwords=await readFile(path.join(directory,'.demo-credentials.json'),'utf8');
  const result=invoke(directory,[...valid,'--rotate-credentials']);assert.equal(result.status,0,result.stderr);
  const after=await values(directory);assert.ok(after.secret===before.secret);assert.ok((await readFile(path.join(directory,'.demo-credentials.json'),'utf8'))!==passwords);
  assert.notEqual(after.assignments['worker-a'].grants[0].binding_id,before.assignments['worker-a'].grants[0].binding_id);
}));
test('invalid existing session secret and private lock fail without changing configuration',async()=>temporary(async directory=>{
  const source='VIGIA_SESSION_SECRET=short\nVIGIA_AUTH_REDIS_TOKEN=fixture\n';await writeFile(path.join(directory,'.env.local'),source);
  const result=invoke(directory);assert.notEqual(result.status,0);assert.ok((await readFile(path.join(directory,'.env.local'),'utf8'))===source);assert.deepEqual(await readdir(directory),['.env.local']);
  await writeFile(path.join(directory,'.env.local'),'');await writeFile(path.join(directory,'.env.provision.lock'),'');
  assert.notEqual(invoke(directory).status,0);assert.equal(await readFile(path.join(directory,'.env.local'),'utf8'),'');
}));
