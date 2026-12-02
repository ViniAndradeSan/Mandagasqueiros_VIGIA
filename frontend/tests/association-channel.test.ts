/** Isolated protocol fixtures only: no terminal input, real consent, login or provisioning. */
import { test } from 'node:test';
import assert from 'node:assert/strict';
import { randomUUID } from 'node:crypto';
import { mkdtemp, writeFile, rm } from 'node:fs/promises';
import path from 'node:path';
import { tmpdir } from 'node:os';
import { atomicJson, requestHash, sha, validateRequest, validateResponse, consumeConsoleDecision, helperAlive, retrySharing } from '../scripts/association-channel';

async function fixture(action:(f:any)=>Promise<void>) {
  const folder=await mkdtemp(path.join(tmpdir(),'vigia-channel-unit-'));
  try {
    const now=Date.now(),channel_id=randomUUID(),image=path.join(folder,'associacao.png'),bytes=Buffer.from('89504e470d0a1a0a5465737446697874757265','hex');
    await writeFile(image,bytes);await atomicJson(path.join(folder,'channel.json'),{version:1,channel_id,created_at_ms:now-1000},true);
    const payload={version:1 as const,channel_id,request_id:randomUUID(),issued_at_ms:now-500,expires_at_ms:now+15000,
      run:{run_id:randomUUID(),camera_id:'unit-only',created_at:'2026-12-02T00:00:00.123456Z'},state:'receiving' as const,frame_id:50,
      people:[{username:'worker-a' as const,color:'azul' as const,track_id:23},{username:'worker-b' as const,color:'vermelha' as const,track_id:41}],image,image_sha256:sha(bytes)};
    const request={...payload,request_hash:requestHash(payload)};
    const response={version:1,channel_id,request_id:request.request_id,request_hash:request.request_hash,image_sha256:request.image_sha256,image,
      run:request.run,people:request.people,decision:'CONFIRMO_ASSOCIACAO',responded_at_ms:now-100,source:'local_visible_console',stdin_tty:true,helper_pid:process.pid};
    await action({folder,request,response,now});
  }finally{assert.ok(path.basename(folder).startsWith('vigia-channel-unit-'));await rm(folder,{recursive:true,force:true});}
}
test('protocol validates fresh request/image and exact in-memory fixture; never records operator consent',async()=>fixture(async({folder,request,response,now})=>{
  const valid=await validateRequest(folder,request,now);assert.equal(validateResponse(valid,response,now).run.created_at,request.run.created_at);
}));
test('old channel, expired request, changed image and invalid tracks are rejected',async()=>fixture(async({folder,request,now})=>{
  await assert.rejects(()=>validateRequest(folder,{...request,channel_id:randomUUID()},now));
  await assert.rejects(()=>validateRequest(folder,request,request.expires_at_ms));
  await assert.rejects(()=>validateRequest(folder,{...request,people:[{...request.people[0],track_id:-1},request.people[1]]},now));
  await assert.rejects(()=>validateRequest(folder,{...request,people:[request.people[0],{...request.people[1],track_id:23}]},now));
  await writeFile(request.image,Buffer.from('changed image'));await assert.rejects(()=>validateRequest(folder,request,now));
}));
test('mismatched identifiers, assignment, hash, cancellation and late responses fail closed',async()=>fixture(async({request,response,now})=>{
  for(const changed of [{request_id:randomUUID()},{channel_id:randomUUID()},{request_hash:'wrong'},
    {run:{...response.run,camera_id:'other'}},{people:[response.people[1],response.people[0]]},{decision:'CANCELAR'},
    {source:'chat'},{responded_at_ms:now+1}])assert.throws(()=>validateResponse(request,{...response,...changed},now));
  assert.throws(()=>validateResponse(request,response,request.expires_at_ms));
}));
test('preexisting protocol artifacts cannot be overwritten',async()=>fixture(async({folder,request})=>{
  const target=path.join(folder,'console-request.json');await atomicJson(target,request,true);await assert.rejects(()=>atomicJson(target,{invalid:true},true));
}));
test('transient Windows sharing failures retry briefly, while existing files and persistent failures remain errors',async()=>{
  let tries=0;const pause=async()=>{};
  assert.equal(await retrySharing(async()=>{if(++tries<3)throw Object.assign(Error(),{code:'EACCES'});return 'written';},pause),'written');assert.equal(tries,3);
  tries=0;await assert.rejects(()=>retrySharing(async()=>{tries++;throw Object.assign(Error(),{code:'EEXIST'});},pause));assert.equal(tries,1);
  tries=0;await assert.rejects(()=>retrySharing(async()=>{tries++;throw Object.assign(Error(),{code:'EBUSY'});},pause));assert.equal(tries,10);
});
test('isolated fixture consumption is single-use and requires a live matching helper',async()=>fixture(async({folder,request,response})=>{
  await atomicJson(path.join(folder,'console-request.json'),request,true);await atomicJson(path.join(folder,'console-response.json'),response,true);
  await atomicJson(path.join(folder,'helper-ready.json'),{channel_id:request.channel_id,helper_pid:process.pid,request_id:request.request_id,state:'DECISAO_REGISTRADA',updated_at_ms:Date.now()});
  await atomicJson(path.join(folder,'console-host.json'),{channel_id:request.channel_id,helper_pid:process.pid,host_pid:process.pid,own_console:true,
    window_visible:true,minimized:false,selection_flags:0,quick_edit_disabled:true,updated_at_ms:Date.now()});
  const capture={run:request.run,people:request.people,image:request.image};await consumeConsoleDecision(folder,capture);
  await assert.rejects(()=>consumeConsoleDecision(folder,capture));
  await atomicJson(path.join(folder,'helper-ready.json'),{channel_id:request.channel_id,helper_pid:process.pid,state:'AGUARDANDO_SOLICITACAO_DA_RUN',updated_at_ms:Date.now()-3000});
  await assert.rejects(()=>helperAlive(folder));
}));
