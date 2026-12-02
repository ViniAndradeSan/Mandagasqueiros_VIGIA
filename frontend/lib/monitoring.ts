/** Public read models only. No auth configuration or server imports in the browser. */
export type Role='supervisor'|'worker';
export type Run={run_id:string;camera_id:string;source_mode:'simulation'|'video'|'camera';created_at:string;finished_at:string|null};
export type Status={run:Run;state:'waiting'|'receiving'|'stale'|'finished';telemetry_age_s:number|null;last_telemetry_at:string|null;stale_after_s:number;metrics_available?:boolean};
export type Telemetry={run_id?:string;frame_id?:number;timestamp_ms?:number;state?:string;personal_assessment?:'not_evaluable'|'critical'|'no_personal_alert_confirmed';stale?:boolean;run_finished?:boolean;telemetry?:{received_at:string;frame:{frame_id:number;timestamp_ms:number;vision:{people:{id:number}[]};risk:{risk:{status:string;level:string;assessment:string};unassessed_person_ids:number[]}}}};
export type AlertView={run_id:string;event_id:string;received_at?:string;event:{frame_id:number;timestamp_ms:number;person_ids:number[];level:string;assessment:string;approximate:boolean;clip_available?:boolean}};
export type AlertPage={items:AlertView[];nextOffset:number;hasMore:boolean};
export type Metrics={metrics:{frames:number;alertas_criticos:number;fps_medio:number|null;pct_indeterminado:number;pct_aproximado:number;angulo_max_observado_deg:number|null;cobertura_balanco_pct:number|null}};
export type Problem='offline'|'error'|'denied'|'missing'|'unavailable'|null;
export type Evaluation={title:string;detail:string;tone:'neutral'|'red'|'amber'|'green'};
export function evaluation(status:Status|null,data:Telemetry|null,problem:Problem,expired=false):Evaluation {
  if(problem==='denied')return {title:'Acesso negado',detail:'Seu vínculo não permite consultar estes dados. Solicite revisão ao responsável.',tone:'neutral'};
  if(problem==='missing')return {title:'Execução não encontrada',detail:'O recurso não está disponível. Selecione outra execução autorizada.',tone:'neutral'};
  if(problem==='offline')return {title:'Sem comunicação',detail:'Não há confirmação de avaliação atual. O histórico pode estar desatualizado.',tone:'neutral'};
  if(status?.state==='finished'||status?.run.finished_at)return {title:'Execução encerrada',detail:'Os dados exibidos são históricos. Não há avaliação de risco atual.',tone:'neutral'};
  if(status?.state==='stale'||expired||data?.stale)return {title:'Dados desatualizados',detail:'A última avaliação não representa a situação atual.',tone:'neutral'};
  if(problem==='unavailable')return {title:'Avaliação indisponível',detail:'A fonte ou a associação não pôde ser validada. Não há avaliação pessoal atual.',tone:'neutral'};
  if(problem==='error')return {title:'Falha na consulta',detail:'Não há confirmação de risco atual. Nova consulta será feita automaticamente.',tone:'neutral'};
  if(!status||status.state==='waiting'||!data)return {title:'Aguardando telemetria',detail:'Nenhuma avaliação atual recebida para esta execução.',tone:'neutral'};
  if(data.run_finished)return {title:'Execução encerrada',detail:'Não há avaliação atual.',tone:'neutral'};
  if(data.personal_assessment){
    if(data.personal_assessment==='critical')return {title:'Alerta pessoal indicado',detail:'O algoritmo registrou exposição crítica associada ao seu vínculo.',tone:'red'};
    if(data.personal_assessment==='not_evaluable')return {title:'Não é possível avaliar',detail:'A avaliação pessoal está indeterminada. Ausência de alerta não confirma segurança.',tone:'neutral'};
    return {title:'Sem alerta pessoal confirmado',detail:'Nenhum alerta pessoal indicado nesta avaliação. Isso não garante segurança.',tone:'green'};
  }
  const risk=data.telemetry?.frame.risk.risk;
  if(!risk||risk.status==='indeterminate'||risk.level==='none')return {title:'Não é possível avaliar',detail:'O algoritmo não dispõe de uma avaliação determinada. Não interpretar como ausência de risco.',tone:'neutral'};
  if(risk.level==='red')return {title:'Exposição crítica indicada',detail:'Há indicação de ocupação da zona crítica. Consulte os eventos registrados.',tone:'red'};
  if(risk.level==='yellow')return {title:'Atenção indicada',detail:'Há indicação de ocupação da zona de atenção.',tone:'amber'};
  return {title:'Sem intrusão indicada',detail:'Resultado atual do algoritmo. Verde não garante segurança da área.',tone:'green'};
}

/** Cursor follows the RAW server page, even when a worker's projection is empty. */
export class AlertLedger {
  cursor=0;baseline=false;seen=new Set<string>();items:AlertView[]=[];
  reset(){this.cursor=0;this.baseline=false;this.seen.clear();this.items=[];}
  uncertain(){this.baseline=false;}
  accept(page:AlertPage,current:boolean){
    const fresh:AlertView[]=[];
    for(const event of page.items)if(!this.seen.has(event.event_id)){this.seen.add(event.event_id);fresh.push(event);}
    const notify=this.baseline&&current?fresh:[];
    this.items.push(...fresh);
    this.cursor=page.nextOffset;
    if(!current)this.baseline=false;else if(!page.hasMore)this.baseline=true;
    return notify;
  }
}

/** A single sequential chain; scheduling happens only after the task settles. */
export function poll(task:(signal:AbortSignal)=>Promise<void>,interval:number){
  const controller=new AbortController();let timer:ReturnType<typeof setTimeout>|undefined;
  async function tick(){try{await task(controller.signal);}catch{}finally{if(!controller.signal.aborted)timer=setTimeout(tick,interval);}}
  void tick();return()=>{controller.abort();clearTimeout(timer);};
}
export const sourceLabel=(source:Run['source_mode'])=>({simulation:'Simulação',video:'Vídeo gravado',camera:'Câmera (contrato; integração não validada)'}[source]);
export const clock=(value:string)=>new Intl.DateTimeFormat('pt-BR',{timeZone:'America/Sao_Paulo',dateStyle:'short',timeStyle:'medium'}).format(new Date(value));
export const videoTime=(ms:number)=>`${(ms/1000).toFixed(2).replace('.',',')} s`;
