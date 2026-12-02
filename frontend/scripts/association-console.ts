/** Visible operator console only. Never imports authentication, passwords or provisioning. */
import { randomUUID } from 'node:crypto';
import { access, open } from 'node:fs/promises';
import path from 'node:path';
import readline from 'node:readline';
import { atomicJson, channelSchema, ensure, helperAlive, readJson, validateRequest, type ConsoleRequest } from './association-channel';

const mode=process.argv[2],folder=path.resolve(process.argv[3]??'');
const file=(name:string)=>path.join(folder,name);
async function exists(name:string){try{await access(file(name));return true;}catch{return false;}}
async function main() {
  if(mode==='prepare') {
    for(const name of ['channel.json','console-request.json','console-response.json','helper-ready.json','channel-consumed.json','console-refusal.json'])ensure(!await exists(name),'preexisting_channel_file');
    await atomicJson(file('channel.json'),{version:1,channel_id:randomUUID(),created_at_ms:Date.now()},true);
    process.stdout.write('CHANNEL_PREPARED\n');return;
  }
  ensure(mode==='listen'&&process.stdin.isTTY&&process.stdout.isTTY,'interactive_terminal_required');
  const channel=channelSchema.parse(await readJson(file('channel.json')));
  for(const name of ['console-request.json','console-response.json','helper-ready.json','channel-consumed.json','console-refusal.json'])ensure(!await exists(name),'preexisting_channel_file');
  const lock=await open(file('helper.lock'),'wx');
  let state='AGUARDANDO_SOLICITACAO_DA_RUN',request:ConsoleRequest|undefined,processing=false,decision=false,stopped=false;
  const rl=readline.createInterface({input:process.stdin,output:process.stdout,terminal:true});
  const refusal=async(reason:string)=>{state='RECUSA';request=undefined;await atomicJson(file('console-refusal.json'),{channel_id:channel.channel_id,reason,at_ms:Date.now()},true).catch(()=>{});};
  const heartbeat=()=>atomicJson(file('helper-ready.json'),{channel_id:channel.channel_id,helper_pid:process.pid,state,request_id:request?.request_id??null,updated_at_ms:Date.now()});
  process.stdout.write('\x1b]0;VIGIA - CONFIRMACAO HUMANA - '+channel.channel_id.slice(0,8)+'\x07');
  process.stdout.write('VIGIA | Janela exclusiva de decisao humana\nNao digite comandos. Nenhum segredo e exibido.\nAGUARDANDO_SOLICITACAO_DA_RUN\n');
  rl.on('line',async line=>{
    if(!request||decision||processing){process.stdout.write('Sem solicitacao atual para confirmar.\n');return;}
    if(line!=='CONFIRMO_ASSOCIACAO'&&line!=='CANCELAR'){process.stdout.write('Entrada invalida. Digite CONFIRMO_ASSOCIACAO ou CANCELAR.\n');return;}
    processing=true;
    try {
      const current=await validateRequest(folder,await readJson(file('console-request.json')));
      await helperAlive(folder);
      ensure(current.request_hash===request.request_hash,'request_changed');
      const live=await readJson(file('live-state.json'));
      ensure(Date.now()-live.observed_at_ms<2000&&live.state==='receiving'&&live.loss_or_change_since_capture===false,'run_no_longer_valid');
      decision=true;state='DECISAO_REGISTRADA';await heartbeat();
      await atomicJson(file('console-response.json'),{version:1,channel_id:current.channel_id,request_id:current.request_id,request_hash:current.request_hash,
        image_sha256:current.image_sha256,image:current.image,run:current.run,people:current.people,decision:line,responded_at_ms:Date.now(),
        source:'local_visible_console',stdin_tty:true,helper_pid:process.pid},true);
      process.stdout.write('DECISAO_REGISTRADA. Aguarde a revalidacao pelo agente.\n');
    }catch{await refusal('expired_changed_or_invalid_request');process.stdout.write('SOLICITACAO_INVALIDA_OU_EXPIRADA. Nenhuma autorizacao sera usada.\n');}
    finally {processing=false;}
  });
  rl.on('close',()=>{stopped=true;});
  process.on('SIGINT',()=>{stopped=true;rl.close();});
  try {
    while(!stopped) {
      if(!request&&!decision&&state==='AGUARDANDO_SOLICITACAO_DA_RUN'&&await exists('console-request.json')) {
        try {
          request=await validateRequest(folder,await readJson(file('console-request.json')));state='CONFIRMACAO_DURANTE_RUN';
          process.stdout.write('\nCONFIRMACAO_DURANTE_RUN\n');
          process.stdout.write('run_id: '+request.run.run_id+'\ncamera_id: '+request.run.camera_id+'\ncreated_at: '+request.run.created_at+'\n');
          for(const p of request.people)process.stdout.write(p.username+' (figura '+p.color+') -> track '+p.track_id+'\n');
          process.stdout.write('Captura: '+request.image+'\nSolicitacao: '+request.request_id+'\nValidade: '+new Date(request.expires_at_ms).toISOString()+'\n');
          process.stdout.write('Abra e confira a captura indicada acima.\nDigite CONFIRMO_ASSOCIACAO para autorizar ou CANCELAR para recusar:\n');
        }catch{await refusal('invalid_or_expired_request');process.stdout.write('SOLICITACAO_INVALIDA_OU_EXPIRADA\n');}
      }
      if(request&&!decision&&!processing&&Date.now()>=request.expires_at_ms){await refusal('timeout');process.stdout.write('TEMPO_ESGOTADO. Nenhuma autorizacao registrada.\n');}
      if(await exists('apply-result.json')&&state!=='CONCLUIDO') {
        const result=await readJson(file('apply-result.json'));state='CONCLUIDO';process.stdout.write('\nResultado: '+String(result.verdict).replace(/[^A-Z_]/g,'')+'\nEtapa 5 nao iniciada. Pode fechar esta janela.\n');
      }
      await heartbeat();await new Promise(resolve=>setTimeout(resolve,200));
    }
  }finally{if(!decision)await refusal('window_closed');await lock.close();}
}
main().catch(()=>{process.stderr.write('CONSOLE_BLOQUEADO_SEM_AUTORIZACAO\n');process.exitCode=1;});
