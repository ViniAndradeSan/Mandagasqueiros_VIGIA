/** Single authorized run coordinator. Consent is read only from the visible-console channel. */
import { readFile, access } from 'node:fs/promises';
import { createWriteStream } from 'node:fs';
import { spawn } from 'node:child_process';
import path from 'node:path';
import { atomicJson, channelSchema, ensure, helperAlive, readJson, validateRequest, validateResponse } from './association-channel';

const folder=path.resolve(process.argv[2]??''),root=path.resolve('..');
const at=(name:string)=>path.join(folder,name);
async function exists(name:string){try{await access(at(name));return true;}catch{return false;}}
async function main() {
  ensure(folder.startsWith(path.join(root,'reports/etapa4-associacao')+path.sep),'invalid_report_folder');
  const channel=channelSchema.parse(await readJson(at('channel.json'))),start=await readJson(at('start-authorization.json'));
  ensure(start.phrase==='INICIAR_RUN_AGORA'&&start.channel_id===channel.channel_id&&Date.now()-start.authorized_at_ms<120000&&start.authorized_at_ms<=Date.now(),'fresh_start_authorization_required');
  ensure(!await exists('engine-started.json')&&!await exists('console-request.json')&&!await exists('console-response.json')&&!await exists('apply-result.json'),'single_run_only');
  const ready=await helperAlive(folder);ensure(ready.state==='AGUARDANDO_SOLICITACAO_DA_RUN','helper_not_waiting');
  const logfile=createWriteStream(at('observer.log'));
  const observer=spawn(path.join(root,'.venv-engine/Scripts/python.exe'),[path.join(root,'reports/etapa4-associacao/nova_run.py'),'run-console',folder],
    {cwd:root,windowsHide:true,stdio:['ignore','pipe','pipe']});
  observer.stdout.pipe(logfile);observer.stderr.pipe(logfile);
  let decided=false;let observerError=false;let observerDone=false;
  observer.once('error',()=>{observerError=true;});
  observer.once('exit',()=>{observerDone=true;});
  const result=async(verdict:string,reason:string)=>{await atomicJson(at('apply-result.json'),{verdict,reason,at_ms:Date.now()},true);process.stdout.write(JSON.stringify({verdict,reason})+'\n');};
  const started=Date.now();
  while(!observerDone&&!observerError) {
    if(Date.now()-started>330000)throw Error('observer_deadline');
    if(!decided) {
      try {
        await helperAlive(folder);
        if(await exists('console-refusal.json'))throw Error('console_refusal_or_timeout');
        if(await exists('channel-aborted.json'))throw Error('observer_channel_health_failed');
        if(await exists('console-request.json')) {
          const request=await validateRequest(folder,await readJson(at('console-request.json')));
          const live=await readJson(at('live-state.json'));
          ensure(live.state==='receiving'&&live.loss_or_change_since_capture===false&&Date.now()-live.observed_at_ms<2000,'run_no_longer_valid');
          if(await exists('console-response.json')) {
            const response=validateResponse(request,await readJson(at('console-response.json')));
            const heartbeat=await helperAlive(folder);ensure(heartbeat.helper_pid===response.helper_pid&&heartbeat.state==='DECISAO_REGISTRADA','response_helper_mismatch');
            decided=true;
            const log=createWriteStream(at('apply.log'));
            const apply=spawn(process.execPath,['--conditions=react-server','--import',import.meta.resolve('tsx'),'tests/live-association.ts','apply-console',folder],
              {cwd:process.cwd(),windowsHide:true,stdio:['ignore','pipe','pipe']});
            apply.stdout.pipe(log);apply.stderr.pipe(log);
            const code=await new Promise<number|null>(resolve=>{apply.once('error',()=>resolve(-1));apply.once('exit',resolve);});log.end();
            if(code===0) {
              const quick=await readJson(at('quick-tests.json'));await result(quick.status==='PASS'?'ASSOCIACAO_VALIDADA_LOCALMENTE':'ASSOCIACAO_VALIDADA_COM_JANELA_PARCIAL','console_confirmed_revalidated_applied');
            }else await result(await exists('provision-summary.json')?'PARTIAL':'ASSOCIACAO_REQUER_NOVA_RUN','apply_rejected_or_failed_sanitized');
          }
        }
      }catch(e){
        decided=true;const reason=e instanceof Error&&/^[a-zA-Z0-9_]+$/.test(e.message)?e.message:'sanitized_channel_failure';
        await result('ASSOCIACAO_REQUER_NOVA_RUN',reason);
      }
    }
    await new Promise(resolve=>setTimeout(resolve,100));
  }
  await atomicJson(at('observer-exit.json'),{exit_code:observer.exitCode,signal:observer.signalCode,observed_error:observerError,at_ms:Date.now()},true);
  if(!decided)await result('ASSOCIACAO_REQUER_NOVA_RUN','run_ended_without_valid_decision');
  logfile.end();
}
main().catch(()=>{process.stdout.write(JSON.stringify({verdict:'ASSOCIACAO_BLOQUEADA',reason:'sanitized_coordinator_failure'})+'\n');process.exitCode=1;});
