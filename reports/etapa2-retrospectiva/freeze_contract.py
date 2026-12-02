"""Freeze current contracts and exercise a separate in-process FastAPI store only."""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
from uuid import uuid4
from urllib.request import urlopen

ROOT=Path(__file__).resolve().parents[2]
OUT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from fastapi.testclient import TestClient
from app.main import create_app
from app.services.state import StateService
from app.core.config import Settings

def dump(name,data): (OUT/name).write_text(json.dumps(data,indent=2,ensure_ascii=False),encoding='utf-8')
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()
files=[*ROOT.glob('frontend/lib/*.ts'),*ROOT.glob('frontend/app/**/*.tsx'),*ROOT.glob('frontend/app/**/route.ts'),
       *ROOT.glob('frontend/tests/*.ts'),*ROOT.glob('app/**/*.py'),ROOT/'docs/VIGIA_OpenAPI_0.4.0.json',
       *ROOT.glob('reports/etapa1-local/**/*'),*ROOT.glob('reports/etapa3-local/**/*')]
files=[p for p in files if p.is_file() and '__pycache__' not in p.parts]
dump('preservation-before.json',[{'path':str(p.relative_to(ROOT)),'sha256':sha(p)} for p in sorted(files)])

app=create_app()
spec=app.openapi()
dump('openapi-current.json',spec)
sources={'generated_current':spec}
for label,path in [('docs',ROOT/'docs/VIGIA_OpenAPI_0.4.0.json'),('stage1',ROOT/'reports/etapa1-local/openapi.json')]:
    sources[label]=json.loads(path.read_text(encoding='utf-8'))
try:
    with urlopen('http://127.0.0.1:8000/openapi.json',timeout=5) as r: sources['live']=json.load(r)
    dump('openapi-live.json',sources['live'])
except Exception as e: print('Live OpenAPI unavailable:',type(e).__name__)
def diff(a,b,p=''):
    if type(a)!=type(b): return [p]
    if isinstance(a,dict):
        result=[]
        for k in sorted(set(a)|set(b)):
            result+= [p+'/'+k] if k not in a or k not in b else diff(a[k],b[k],p+'/'+k)
        return result
    if isinstance(a,list):
        return [] if a==b else [p]
    return [] if a==b else [p]
comparison={label:{'canonical_sha256':hashlib.sha256(json.dumps(s,sort_keys=True).encode()).hexdigest(),'differences_vs_current':diff(spec,s)} for label,s in sources.items()}
dump('source-comparison.json',comparison)
print('SOURCE COMPARISON',json.dumps(comparison,ensure_ascii=False))

clock=[100.0]
store=StateService(Settings(max_runs=3,max_alerts_per_run=2),clock=lambda:clock[0])
client=TestClient(create_app(store))
cases=[]
def case(name,method,path,expected,body=None,headers=None,binary=False):
    r=client.request(method,'/api/v1'+path,json=body,headers=headers)
    assert r.status_code==expected,(name,r.status_code,r.text[:300])
    content=({'bytes':len(r.content),'sha256':hashlib.sha256(r.content).hexdigest()} if binary else r.json() if r.headers.get('content-type','').startswith('application/json') else r.text)
    cases.append({'name':name,'method':method,'path':path,'status':r.status_code,'headers':dict(r.headers),'body':content})
    print(name,r.status_code)
    return r
case('health','GET','/health',200)
case('runs_empty_array','GET','/runs',200)
rid=case('create_run','POST','/runs',201,{'camera_id':'contract-a','source_mode':'simulation'}).json()['run_id']; q='?run_id='+rid
case('waiting','GET','/status'+q,200)
case('initial_telemetry_404','GET','/telemetry/latest'+q,404)
case('initial_metrics_404','GET','/metrics'+q,404)
case('no_get_telemetry','GET','/telemetry'+q,405)
case('missing_uuid_422','GET','/status',422)
case('bad_uuid_422','GET','/status?run_id=bad',422)
case('unknown_run_404','GET','/status?run_id='+str(uuid4()),404)
case('bad_offset_422','GET','/alerts'+q+'&offset=-1',422)
case('bad_limit_422','GET','/alerts'+q+'&limit=101',422)
frame=json.loads((ROOT/'examples/frame.json').read_text());frame.pop('depth',None)
case('legacy_telemetry_without_depth','POST','/telemetry',200,{'run_id':rid,'frame':frame})
case('latest_legacy_depth_null','GET','/telemetry/latest'+q,200)
case('receiving','GET','/status'+q,200)
clock[0]+=5
case('stale_at_5s','GET','/status'+q,200)
case('retry_frame_does_not_refresh','POST','/telemetry',200,{'run_id':rid,'frame':frame})
case('still_stale','GET','/status'+q,200)
bad=copy.deepcopy(frame);bad['timestamp_ms']+=1
case('conflicting_frame_409','POST','/telemetry',409,{'run_id':rid,'frame':bad})
frame3d=json.loads((ROOT/'reports/etapa1-local/real-synthetic/frames.jsonl').read_text().splitlines()[877])
frame3d['frame_id']=1000;frame3d['timestamp_ms']=33333
case('telemetry_depth_present','POST','/telemetry',200,{'run_id':rid,'frame':frame3d})
case('latest_with_depth','GET','/telemetry/latest'+q,200)
alert=json.loads((ROOT/'examples/alert.json').read_text());alert['frame_id']=200
event=case('new_alert','POST','/alerts',201,{'run_id':rid,'event':alert}).json()
repeated=case('idempotent_alert','POST','/alerts',200,{'run_id':rid,'event':alert}).json()
assert repeated['event_id']==event['event_id']
eid=event['event_id']
bad_alert=copy.deepcopy(alert);bad_alert['timestamp_ms']+=1
case('conflicting_alert_409','POST','/alerts',409,{'run_id':rid,'event':bad_alert})
case('clip_missing_404','GET','/alerts/'+eid+'/clip'+q,404)
alert2=copy.deepcopy(alert);alert2['frame_id']=2
case('out_of_order_alert_inserted','POST','/alerts',201,{'run_id':rid,'event':alert2})
page=case('page_insertion_order','GET','/alerts'+q+'&offset=0&limit=1',200).json();assert page[0]['event']['frame_id']==200
page=case('page_second','GET','/alerts'+q+'&offset=1&limit=1',200).json();assert page[0]['event']['frame_id']==2
case('page_exhausted','GET','/alerts'+q+'&offset=2&limit=100',200)
alert3=copy.deepcopy(alert);alert3['frame_id']=300
case('capacity_alert_503','POST','/alerts',503,{'run_id':rid,'event':alert3})
case('event_detail','GET','/alerts/'+eid+q,200)
rid2=case('create_second_run','POST','/runs',201,{'camera_id':'contract-b','source_mode':'video'}).json()['run_id']
case('wrong_event_run_404','GET','/alerts/'+eid+'?run_id='+rid2,404)
metrics=json.loads((ROOT/'examples/metrics.json').read_text());metrics.pop('profundidade',None);metrics.pop('video_processado',None)
case('legacy_metrics','POST','/metrics',200,{'run_id':rid,'metrics':metrics})
case('metrics_null_optionals','GET','/metrics'+q,200)
case('finish','POST','/runs/'+rid+'/finish',200)
case('finish_idempotent','POST','/runs/'+rid+'/finish',200)
case('finished','GET','/status'+q,200)
case('finished_latest_is_stale','GET','/telemetry/latest'+q,200)
case('finished_telemetry_409','POST','/telemetry',409,{'run_id':rid,'frame':frame3d})
case('finished_identical_alert_retry_200','POST','/alerts',200,{'run_id':rid,'event':alert})
case('finished_metrics_retry_409','POST','/metrics',409,{'run_id':rid,'metrics':metrics})
case('create_third_run','POST','/runs',201,{'camera_id':'contract-c','source_mode':'camera'})
case('run_capacity_503','POST','/runs',503,{'camera_id':'contract-d','source_mode':'simulation'})

# Binary checks use a separate app/store and a new evidence directory; originals stay untouched.
binary_store=StateService()
client=TestClient(create_app(binary_store))
br=client.post('/api/v1/runs',json={'camera_id':'clip-contract','source_mode':'video'}).json()['run_id']
clip_source=next((ROOT/'reports/etapa1-local/real-synthetic/clipes').glob('*.mp4'))
dest=OUT/'isolated-clips'/br;dest.mkdir(parents=True,exist_ok=False)
shutil.copy2(clip_source,dest/'contract.mp4')
payload=copy.deepcopy(alert);payload['clip']='contract.mp4'
be=client.post('/api/v1/alerts',json={'run_id':br,'event':payload}).json()['event_id']
old=os.environ.get('VIGIA_EVIDENCE_ROOT');os.environ['VIGIA_EVIDENCE_ROOT']=str(OUT/'isolated-clips')
try:
    bp='/alerts/'+be+'/clip?run_id='+br
    case('clip_200','GET',bp,200,binary=True)
    case('clip_range_206','GET',bp,206,headers={'Range':'bytes=0-99'},binary=True)
    case('clip_suffix_206','GET',bp,206,headers={'Range':'bytes=-100'},binary=True)
    case('clip_range_416','GET',bp,416,headers={'Range':'bytes=999999999-'})
finally:
    if old is None: os.environ.pop('VIGIA_EVIDENCE_ROOT',None)
    else: os.environ['VIGIA_EVIDENCE_ROOT']=old
dump('backend-cases.json',cases)
print('ISOLATED HTTP CASES',len(cases))
