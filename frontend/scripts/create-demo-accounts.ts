/** Local provisioning only. Explicit observed tracks; never an HTTP endpoint. */
import { randomBytes, randomUUID } from 'node:crypto';
import { readFile, writeFile, unlink, rename, lstat, open } from 'node:fs/promises';
import nextEnv from '@next/env';
import { hashPassword } from '../lib/passwords';

class ProvisionError extends Error {}
const reject=(code:string):never=>{throw new ProvisionError(code);};
async function existing(file:string) {
  try {const info=await lstat(file);if(!info.isFile()||info.isSymbolicLink())reject('private_path_not_regular_file');return await readFile(file,'utf8');}
  catch(e){if((e as NodeJS.ErrnoException).code==='ENOENT')return undefined;throw e;}
}
const managed=['VIGIA_SESSION_SECRET','VIGIA_ASSIGNMENTS_JSON','VIGIA_DEMO_USERS_JSON'];
function update(source:string,values:Record<string,string>,parsedNames:string[]) {
  const newline=source.includes('\r\n')?'\r\n':'\n',seen=new Set<string>();
  // Complete quoted values may span lines. Only managed assignments are replaced.
  const pattern=/^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_]*)[ \t]*=[ \t]*('(?:\\'|[^'])*'|"(?:\\.|[^"\\])*"|[^\r\n]*)[ \t]*(?:#[^\r\n]*)?(\r?\n|$)/gm;
  const encode=(name:string,value:string)=>`${name}='${value.replace(/\$/g,'\\$')}'`;
  let result=source.replace(pattern,(match,name:string,raw:string,end:string)=>{
    if(!Object.hasOwn(values,name))return match;
    if((raw.startsWith("'")&&!raw.endsWith("'"))||(raw.startsWith('"')&&!raw.endsWith('"')))reject('unsupported_managed_assignment');
    if(seen.has(name))return '';seen.add(name);return encode(name,values[name])+end;
  });
  for(const [name,value] of Object.entries(values))if(!seen.has(name)) {
    // Refuse malformed managed entries rather than append ambiguous overrides.
    if(parsedNames.includes(name))reject('unsupported_managed_assignment');
    if(result&&!result.endsWith('\n'))result+=newline;
    result+=encode(name,value)+newline;
  }
  return result;
}
async function main() {
  const argv=process.argv.slice(2),flags=argv.filter(v=>v.startsWith('--')),args=argv.filter(v=>!v.startsWith('--'));
  if(flags.some(v=>!['--dry-run','--rotate-credentials'].includes(v))||new Set(flags).size!==flags.length||args.length!==7)
    reject('usage_RUN_CAMERA_CREATED_WORKER_A_TRACK_A_WORKER_B_TRACK_B');
  const [run,camera,created,nameA,idA,nameB,idB]=args;
  if(!/^[a-f0-9]{8}-(?:[a-f0-9]{4}-){3}[a-f0-9]{12}$/i.test(run)||!/^[-a-zA-Z0-9_]{1,80}$/.test(camera))reject('invalid_run_or_camera');
  if(!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?Z$/.test(created)||!Number.isFinite(Date.parse(created))||new Date(created).toISOString().slice(0,19)!==created.slice(0,19))reject('invalid_created_at');
  if([nameA,nameB].some(n=>!/^[a-z0-9][a-z0-9_-]{0,63}$/.test(n)||n==='supervisor-demo')||nameA===nameB)reject('invalid_worker_names');
  if([idA,idB].some(id=>!/^(0|[1-9]\d*)$/.test(id)||!Number.isSafeInteger(Number(id)))||idA===idB)reject('invalid_tracks');
  const envFile='.env.local',credentialsFile='.demo-credentials.json',source=await existing(envFile)??'',previousCredentials=await existing(credentialsFile);
  if(previousCredentials!==undefined&&!flags.includes('--rotate-credentials'))reject('credentials_exist_use_explicit_rotation');
  for(const name of managed)delete process.env[name];
  let parseError=false;
  const [,parsed]=nextEnv.processEnv([{path:envFile,contents:source,env:{}}],process.cwd(),{info(){},error(){parseError=true;}},true);
  if(parseError)reject('private_env_parse_failed');
  const secret=parsed.VIGIA_SESSION_SECRET;
  if(secret&&Buffer.byteLength(secret)<32)reject('VIGIA_SESSION_SECRET');
  const variableNames=[...(!secret?['VIGIA_SESSION_SECRET']:[]),'VIGIA_ASSIGNMENTS_JSON','VIGIA_DEMO_USERS_JSON'];
  if(flags.includes('--dry-run')) {
    process.stdout.write(JSON.stringify({mode:'dry-run',accounts:['supervisor-demo',nameA,nameB],variables:variableNames})+'\n');return;
  }
  const lockPath='.env.provision.lock';let lock;
  try{lock=await open(lockPath,'wx',0o600);}catch{reject('provision_locked');}
  const envTemp='.env.provision-'+randomUUID()+'.tmp',credentialTemp='.env.provision-'+randomUUID()+'.tmp';
  let credentialsChanged=false,completed=false;
  try {
    const assignments:Record<string,unknown>={},users:Record<string,unknown>={},passwords:Record<string,string>={};
    for(const [name,track] of [['supervisor-demo',null],[nameA,Number(idA)],[nameB,Number(idB)]] as const) {
      const password=randomBytes(24).toString('base64url');passwords[name]=password;users[name]={password_hash:await hashPassword(password)};
      assignments[name]={role:track===null?'supervisor':'worker',grants:[{run_id:run.toLowerCase(),camera_id:camera,
        ...(track===null?{}:{track_id:track,binding_id:randomUUID(),run_created_at:created})}]};
    }
    const values={...(!secret?{VIGIA_SESSION_SECRET:randomBytes(48).toString('base64url')}:{}),
      VIGIA_ASSIGNMENTS_JSON:JSON.stringify(assignments),VIGIA_DEMO_USERS_JSON:JSON.stringify(users)};
    const next=update(source,values,Object.keys(parsed));
    await writeFile(envTemp,next,{flag:'wx',mode:0o600});await writeFile(credentialTemp,JSON.stringify(passwords,null,2),{flag:'wx',mode:0o600});
    if((await existing(envFile)??'')!==source||await existing(credentialsFile)!==previousCredentials)reject('private_files_changed_retry');
    await rename(credentialTemp,credentialsFile);credentialsChanged=true;
    await rename(envTemp,envFile);completed=true;
    process.stdout.write(JSON.stringify({mode:'provisioned',accounts:['supervisor-demo',nameA,nameB],variables:variableNames,credentials_file:credentialsFile})+'\n');
  }catch(e){
    if(credentialsChanged&&!completed) {
      if(previousCredentials===undefined)await unlink(credentialsFile);
      else {await writeFile(credentialTemp,previousCredentials,{flag:'wx',mode:0o600});await rename(credentialTemp,credentialsFile);}
    }
    throw e;
  }finally {
    for(const file of [envTemp,credentialTemp])try{await unlink(file);}catch{}
    await lock?.close();await unlink(lockPath);
  }
}
try{await main();}catch(e){process.stderr.write((e instanceof ProvisionError?e.message:'provision_failed_no_private_details')+'\n');process.exitCode=1;}
