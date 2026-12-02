import test from 'node:test';
import assert from 'node:assert/strict';
import {AlertLedger,evaluation,poll,clock,type AlertView,type Status,type Telemetry} from '../lib/monitoring';
import {makeLatest,makeStatus,event} from './demo-fixture';
const status=()=>makeStatus() as Status,data=()=>makeLatest() as Telemetry;
const alert=(id:string)=>({...event(),event_id:id}) as AlertView;
test('non-current states never present a green or current evaluation',()=>{
  for(const state of ['waiting','stale','finished'] as const)assert.equal(evaluation({...status(),state},data(),null).tone,'neutral');
  for(const problem of ['offline','error','denied','missing','unavailable'] as const)assert.equal(evaluation(status(),data(),problem).tone,'neutral');
  assert.equal(evaluation(status(),data(),null,true).title,'Dados desatualizados');
  assert.equal(evaluation(status(),null,null).title,'Aguardando telemetria');
});
test('indeterminate, red and personal states keep their distinct semantics',()=>{
  const t=data();t.telemetry!.frame.risk.risk.status='indeterminate';assert.equal(evaluation(status(),t,null).tone,'neutral');
  assert.equal(evaluation(status(),data(),null).tone,'red');
  assert.equal(evaluation(status(),{personal_assessment:'critical'},null).tone,'red');
  assert.equal(evaluation(status(),{personal_assessment:'not_evaluable'},null).tone,'neutral');
  assert.match(evaluation(status(),{personal_assessment:'no_personal_alert_confirmed'},null).detail,/não garante segurança/);
});
test('initial paginated history stays silent, including a projected empty raw page',()=>{
  const ledger=new AlertLedger();
  assert.equal(ledger.accept({items:[alert('a')],nextOffset:100,hasMore:true},true).length,0);
  assert.equal(ledger.baseline,false);
  ledger.accept({items:[],nextOffset:200,hasMore:true},true);assert.equal(ledger.cursor,200);
  assert.equal(ledger.accept({items:[alert('b')],nextOffset:201,hasMore:false},true).length,0);
  assert.equal(ledger.baseline,true);
  assert.equal(ledger.accept({items:[alert('c')],nextOffset:202,hasMore:false},true).length,1);
});
test('deduplicates both repeated pages and duplicates within one page',()=>{
  const ledger=new AlertLedger();ledger.accept({items:[],nextOffset:0,hasMore:false},true);
  assert.equal(ledger.accept({items:[alert('a'),alert('a')],nextOffset:2,hasMore:false},true).length,1);
  assert.equal(ledger.accept({items:[alert('a')],nextOffset:3,hasMore:false},true).length,0);
  assert.equal(ledger.items.length,1);
});
test('uncertain recovery baselines new history silently before fresh notifications',()=>{
  const ledger=new AlertLedger();ledger.accept({items:[alert('a')],nextOffset:1,hasMore:false},true);ledger.uncertain();
  assert.equal(ledger.accept({items:[alert('b')],nextOffset:2,hasMore:false},true).length,0);
  assert.equal(ledger.accept({items:[alert('c')],nextOffset:3,hasMore:false},true).length,1);
});
test('run reset discards IDs, cursor, baseline and prior history',()=>{
  const ledger=new AlertLedger();ledger.accept({items:[alert('a')],nextOffset:40,hasMore:false},true);ledger.reset();
  assert.equal(ledger.cursor,0);assert.equal(ledger.items.length,0);assert.equal(ledger.seen.size,0);assert.equal(ledger.baseline,false);
  assert.equal(ledger.accept({items:[alert('a')],nextOffset:1,hasMore:false},true).length,0);
});
test('stale and finished event deliveries are historical even with an established baseline',()=>{
  const ledger=new AlertLedger();ledger.accept({items:[],nextOffset:0,hasMore:false},true);
  assert.equal(ledger.accept({items:[alert('a')],nextOffset:1,hasMore:false},false).length,0);assert.equal(ledger.baseline,false);
});
test('polling cannot overlap an unresolved request; cleanup aborts and stops scheduling',async()=>{
  let release!:()=>void,active=0,max=0,calls=0,signal:AbortSignal|undefined;
  const stop=poll(async s=>{signal=s;calls++;active++;max=Math.max(max,active);await new Promise<void>(r=>{release=r;});active--;},5);
  await new Promise(r=>setTimeout(r,25));assert.equal(calls,1);assert.equal(max,1);stop();assert.equal(signal!.aborted,true);release();
  await new Promise(r=>setTimeout(r,20));assert.equal(calls,1);
});
test('polling recovers after a rejected request and remains sequential',async()=>{
  let calls=0;const stop=poll(async()=>{calls++;throw Error('fixture');},5);
  await new Promise(r=>setTimeout(r,30));stop();assert.ok(calls>=2);
});
test('absolute timestamps use Brasilia explicitly rather than execution host timezone',()=>{assert.match(clock('2026-12-02T18:36:25Z'),/15:36:25/);});
