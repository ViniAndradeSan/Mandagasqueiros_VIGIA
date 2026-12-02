/** Public, one-shot local confirmation protocol. Contains no credentials or grant writer. */
import { createHash } from 'node:crypto';
import { readFile, writeFile, link, unlink, rename } from 'node:fs/promises';
import path from 'node:path';
import { z } from 'zod';

const uuid=z.string().uuid();
const run=z.object({run_id:uuid,camera_id:z.string().regex(/^[a-zA-Z0-9_-]{1,80}$/),created_at:z.string().datetime()}).strict();
const person=z.object({username:z.enum(['worker-a','worker-b']),color:z.enum(['azul','vermelha']),track_id:z.number().int().nonnegative().safe()}).strict();
const people=z.array(person).length(2).refine(p=>p[0].username==='worker-a'&&p[0].color==='azul'&&p[1].username==='worker-b'&&p[1].color==='vermelha'&&p[0].track_id!==p[1].track_id);
export const channelSchema=z.object({version:z.literal(1),channel_id:uuid,created_at_ms:z.number().int().positive()}).strict();
export const requestSchema=z.object({version:z.literal(1),channel_id:uuid,request_id:uuid,issued_at_ms:z.number().int().positive(),expires_at_ms:z.number().int().positive(),
  run,state:z.literal('receiving'),frame_id:z.number().int().nonnegative(),people,image:z.string(),image_sha256:z.string().regex(/^[a-f0-9]{64}$/),request_hash:z.string().regex(/^[a-f0-9]{64}$/)}).strict();
export type ConsoleRequest=z.infer<typeof requestSchema>;
const responseSchema=z.object({version:z.literal(1),channel_id:uuid,request_id:uuid,request_hash:z.string(),image_sha256:z.string(),image:z.string(),run,people,
  decision:z.enum(['CONFIRMO_ASSOCIACAO','CANCELAR']),responded_at_ms:z.number().int().positive(),source:z.literal('local_visible_console'),stdin_tty:z.literal(true),helper_pid:z.number().int().positive()}).strict();
export type ConsoleResponse=z.infer<typeof responseSchema>;
export const ensure=(ok:unknown,code:string)=>{if(!ok)throw Error(code);};
export function canonical(value:unknown):string {
  if(Array.isArray(value))return '['+value.map(canonical).join(',')+']';
  if(value!==null&&typeof value==='object')return '{'+Object.entries(value).sort(([a],[b])=>a<b?-1:a>b?1:0).map(([k,v])=>JSON.stringify(k)+':'+canonical(v)).join(',')+'}';
  return JSON.stringify(value);
}
export const sha=(bytes:Buffer|string)=>createHash('sha256').update(bytes).digest('hex');
export function requestHash(request:Omit<ConsoleRequest,'request_hash'>|ConsoleRequest) {
  const payload={...request} as Partial<ConsoleRequest>;delete payload.request_hash;return sha(canonical(payload));
}
export async function retrySharing<T>(action:()=>Promise<T>,pause:(ms:number)=>Promise<void>=ms=>new Promise(resolve=>setTimeout(resolve,ms))) {
  for(let attempt=0;;attempt++) {
    try{return await action();}catch(e){
      if(attempt>=9||!['EACCES','EPERM','EBUSY'].includes((e as NodeJS.ErrnoException).code??''))throw e;
      await pause(20);
    }
  }
}
export async function atomicJson(file:string,value:unknown,exclusive=false) {
  const temp=file+'.tmp-'+crypto.randomUUID();
  try {await writeFile(temp,JSON.stringify(value,null,2),{flag:'wx'});
    if(exclusive)await retrySharing(()=>link(temp,file));else await retrySharing(()=>rename(temp,file));
  }finally{await unlink(temp).catch(()=>{});}
}
export async function readJson(file:string){return JSON.parse(await readFile(file,'utf8'));}
export async function validateRequest(folder:string,value:unknown,now=Date.now()) {
  const request=requestSchema.parse(value),channel=channelSchema.parse(await readJson(path.join(folder,'channel.json')));
  ensure(channel.channel_id===request.channel_id,'channel_mismatch');
  ensure(request.request_hash===requestHash(request),'request_hash_mismatch');
  ensure(request.issued_at_ms>=channel.created_at_ms&&request.issued_at_ms<=now&&request.expires_at_ms>now&&request.expires_at_ms-request.issued_at_ms<=25000,'request_expired_or_invalid');
  ensure(path.isAbsolute(request.image)&&path.resolve(request.image)===path.join(path.resolve(folder),'associacao.png'),'image_path_mismatch');
  const bytes=await readFile(request.image);ensure(bytes.subarray(0,8).equals(Buffer.from('89504e470d0a1a0a','hex'))&&sha(bytes)===request.image_sha256,'image_hash_mismatch');
  return request;
}
export function validateResponse(request:ConsoleRequest,value:unknown,now=Date.now()) {
  const response=responseSchema.parse(value);
  for(const key of ['channel_id','request_id','request_hash','image_sha256','image'] as const)ensure(response[key]===request[key],'response_identifier_mismatch');
  ensure(canonical(response.run)===canonical(request.run)&&canonical(response.people)===canonical(request.people),'response_assignment_mismatch');
  ensure(response.responded_at_ms>=request.issued_at_ms&&response.responded_at_ms<=now&&now<request.expires_at_ms,'response_expired');
  ensure(response.decision==='CONFIRMO_ASSOCIACAO','operator_cancelled');return response;
}
export async function helperAlive(folder:string) {
  const channel=channelSchema.parse(await readJson(path.join(folder,'channel.json'))),heartbeat=await readJson(path.join(folder,'helper-ready.json'));
  ensure(heartbeat.channel_id===channel.channel_id&&Date.now()-heartbeat.updated_at_ms<2000&&heartbeat.updated_at_ms<=Date.now()&&
    ['AGUARDANDO_SOLICITACAO_DA_RUN','CONFIRMACAO_DURANTE_RUN','DECISAO_REGISTRADA'].includes(heartbeat.state),'helper_not_operational');
  const host=await readJson(path.join(folder,'console-host.json'));
  ensure(host.channel_id===channel.channel_id&&host.helper_pid===heartbeat.helper_pid&&host.own_console===true&&
    host.window_visible===true&&host.minimized===false&&host.selection_flags===0&&host.quick_edit_disabled===true&&
    Date.now()-host.updated_at_ms<2000&&host.updated_at_ms<=Date.now(),'visible_console_not_operational');
  process.kill(host.host_pid,0);process.kill(heartbeat.helper_pid,0);return heartbeat;
}
export async function consumeConsoleDecision(folder:string,capture:{run:unknown;people:unknown[];image:string}) {
  const request=await validateRequest(folder,await readJson(path.join(folder,'console-request.json')));
  const response=validateResponse(request,await readJson(path.join(folder,'console-response.json')));
  const heartbeat=await helperAlive(folder);
  ensure(heartbeat.helper_pid===response.helper_pid&&heartbeat.request_id===response.request_id&&heartbeat.state==='DECISAO_REGISTRADA','response_helper_mismatch');
  const snapshot=request.run as Record<string,unknown>,captured=capture.run as Record<string,unknown>;
  for(const key of ['run_id','camera_id','created_at'])ensure(snapshot[key]===captured[key],'capture_run_mismatch');
  const projected=(capture.people as {username:string;color:string;track_id:number}[]).map(p=>({username:p.username,color:p.color,track_id:p.track_id}));
  ensure(canonical(projected)===canonical(request.people)&&path.resolve(capture.image)===request.image,'capture_assignment_mismatch');
  await atomicJson(path.join(folder,'channel-consumed.json'),{request_id:request.request_id,request_hash:request.request_hash,consumed_at_ms:Date.now()},true);
  return response;
}
