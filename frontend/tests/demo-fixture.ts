/** TEST FIXTURES ONLY. Redis model below is NOT production persistence or a Redis compatibility proof. */
export const RID='11111111-1111-4111-8111-111111111111',OTHER='22222222-2222-4222-8222-222222222222',EID='33333333-3333-4333-8333-333333333333';
export const run={run_id:RID,camera_id:'demo-test',source_mode:'simulation',created_at:'2026-11-29T00:00:00Z',finished_at:null};
export const assignment=(track:number)=>({run_id:RID,camera_id:run.camera_id,track_id:track,
  binding_id:track===3?'44444444-4444-4444-8444-444444444444':'77777777-7777-4777-8777-777777777777',run_created_at:run.created_at});
export const assignments=()=>({sup:{role:'supervisor',grants:[{run_id:RID,camera_id:run.camera_id}]},
  worker3:{role:'worker',grants:[assignment(3)]},worker7:{role:'worker',grants:[assignment(7)]}});
export const event=(ids=[3,7])=>({run_id:RID,event_id:EID,received_at:run.created_at,event:{frame_id:30,timestamp_ms:1000,person_ids:ids,level:'red',assessment:'homography_2d',approximate:true,scale:{person_height_px:100,source:'homography_local_scale'},swing_radius_m:1,load_moving:false,unassessed_people:0,signals:[],clip:'private.mp4'}});
export const makeStatus=()=>({run:{...run},state:'receiving',latest_frame_id:30,last_telemetry_at:run.created_at,telemetry_age_s:0,stale_after_s:5,alerts_count:3,metrics_available:false});
export const makeLatest=()=>({stale:false,run_finished:false,telemetry:{run_id:RID,received_at:run.created_at,frame:{frame_id:30,timestamp_ms:1000,
  vision:{load:{bbox:[0,0,10,10],status:'tracking',velocity_px_s:[0,0]},hook:{point:[0,0],status:'tracking'},people:[3,7].map(id=>({id,bbox:[0,0,1,1],foot_point:[0,1]}))},
  risk:{scale:{person_height_px:100,source:'homography_local_scale'},zones:[],risk:{status:'intrusion_detected',level:'red',person_ids:[3],assessment:'homography_2d'},signals:[],unassessed_person_ids:[]}}}});
export function redisModel() {
  const state=new Map<string,string>(),expires=new Map<string,number>();let now=0;
  return {state,advance:(seconds:number)=>{now+=seconds;},command:(args:(string|number)[])=>{
    for(const [key,until] of expires)if(until<=now){state.delete(key);expires.delete(key);}
    if(args[0]==='GET')return state.get(String(args[1]))??null;
    if(args[0]==='SET'){state.set(String(args[1]),String(args[2]));expires.set(String(args[1]),now+Number(args[4]));return 'OK';}
    if(args[0]!=='EVAL')throw Error('unexpected test command');
    if(args[2]===2){const values=[String(args[3]),String(args[4])].map(k=>{const n=Number(state.get(k)??0)+1;state.set(k,String(n));if(n===1)expires.set(k,now+900);return n;});return values[0]>5||values[1]>120?0:1;}
    const key=String(args[3]),old=state.get(key),frame=Number(args[4]);
    if(old==='revoked')return 0;
    if(args[5]==='1'||(old!==undefined&&frame<Number(old))){state.set(key,'revoked');return 0;}
    state.set(key,String(frame));return 1;
  }};
}
