"""Prepared, single recorded CUDA run; read-only observer. No provisioning or automatic confirmation."""
import json
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from uuid import uuid4
from urllib.request import urlopen
from urllib.error import HTTPError
import cv2

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from calib_auto import Lente
BASE = 'http://127.0.0.1:8014/api/v1/'
CONSOLE_MODE = sys.argv[1] == 'run-console'
FOLDER = Path(sys.argv[2]).resolve()
assert FOLDER.is_relative_to(ROOT/'reports/etapa4-associacao') and FOLDER.is_dir()

def save(name, value):
    target = FOLDER/name
    temporary = target.with_suffix(target.suffix+'.new')
    temporary.write_text(json.dumps(value, indent=2), encoding='utf8')
    for attempt in range(10):
        try:os.replace(temporary,target);break
        except PermissionError:
            if attempt==9:raise
            time.sleep(.02)

def get(resource):
    with urlopen(BASE+resource, timeout=2) as response:
        return json.load(response)

def helper_ready():
    snapshots={}
    def require(ok,code):
        if not ok:
            error=RuntimeError(code);error.public_snapshot=snapshots.copy();raise error
    def read(name):
        for attempt in range(10):
            try:return json.loads((FOLDER/name).read_text(encoding='utf8'))
            except PermissionError:
                if attempt==9:raise
                time.sleep(.02)
    channel=read('channel.json');ready=read('helper-ready.json')
    snapshots.update({'helper_state':ready.get('state'),'helper_age_ms':int(time.time()*1000)-ready['updated_at_ms']})
    require(channel['channel_id']==ready['channel_id'],'helper_channel_mismatch')
    require(0<=snapshots['helper_age_ms']<2000,'helper_heartbeat_not_current')
    require(ready['state'] in ('AGUARDANDO_SOLICITACAO_DA_RUN','CONFIRMACAO_DURANTE_RUN','DECISAO_REGISTRADA'),'helper_state_not_eligible')
    host=read('console-host.json')
    snapshots.update({'window_visible':host.get('window_visible'),'minimized':host.get('minimized'),
        'selection_flags':host.get('selection_flags'),'quick_edit_disabled':host.get('quick_edit_disabled'),
        'host_age_ms':int(time.time()*1000)-host['updated_at_ms']})
    require(host['channel_id']==channel['channel_id'] and host['helper_pid']==ready['helper_pid'],'host_identity_mismatch')
    require(host['window_visible'],'console_not_visible')
    require(not host['minimized'],'console_minimized')
    require(host['selection_flags']==0,'console_selection_active')
    require(host['quick_edit_disabled'],'console_quick_edit_enabled')
    require(0<=snapshots['host_age_ms']<2000,'host_heartbeat_not_current')
    return channel

def publish_console_request(request):
    channel=helper_ready()
    image=Path(request['image']).resolve()
    now=int(time.time()*1000)
    payload={'version':1,'channel_id':channel['channel_id'],'request_id':str(uuid4()),'issued_at_ms':now,'expires_at_ms':now+20000,
        'run':{k:request['run'][k] for k in ('run_id','camera_id','created_at')},'state':'receiving','frame_id':request['frame_id'],
        'people':[{k:p[k] for k in ('username','color','track_id')} for p in request['people']],
        'image':str(image),'image_sha256':hashlib.sha256(image.read_bytes()).hexdigest()}
    payload['request_hash']=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':'),ensure_ascii=False).encode('utf8')).hexdigest()
    target=FOLDER/'console-request.json';temp=FOLDER/'console-request.pending'
    temp.write_text(json.dumps(payload,indent=2),encoding='utf8')
    try:os.link(temp,target)
    finally:temp.unlink()

def prepare():
    import torch
    assert torch.cuda.is_available()
    torch.ones(1, device='cuda');torch.cuda.synchronize()
    assert get('health')['status'] == 'ok'
    assert not (FOLDER/'prepared-run.json').exists()
    output=FOLDER/'engine-output';output.mkdir(exist_ok=False)
    source=ROOT/'saida/sintetico(1)_calib.json'
    shutil.copy2(source, output/source.name)
    camera='etapa4-assoc-'+uuid4().hex[:10]
    command=[str(ROOT/'.venv-engine/Scripts/python.exe'),'demo_integrada_v3.py','--video','sintetico(1).mp4',
        '--modelo','yolo26n.pt','--device','cuda','--reusar-calib','--headless','--largura-carga','0.6',
        '--saida',str(output.relative_to(ROOT)),'--dump','--api-url',BASE.removesuffix('/api/v1/'),'--camera-id',camera]
    save('prepared-run.json',{'camera_id':camera,'output':str(output),'command':command,'cuda':True,
        'gpu':torch.cuda.get_device_name(0),'kind':'recorded synthetic video; real YOLO CUDA; not live camera',
        'provision_template':'RUN CAMERA CREATED_AT worker-a BLUE_TRACK worker-b RED_TRACK; dry-run then real only after exact confirmation'})
    print(json.dumps({'prepared':True,'camera_id':camera,'cuda':True}),flush=True)

def classify(frame, people):
    result=[]
    if len(people)!=2 or any(p['id']<0 for p in people):return []
    for person in people:
        x1,y1,x2,y2=person['bbox'];height=y2-y1
        crop=frame[max(0,int(y1+.2*height)):min(frame.shape[0],int(y1+.8*height)),max(0,x1):min(frame.shape[1],x2)]
        if not crop.size:return []
        hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
        blue=cv2.countNonZero(cv2.inRange(hsv,(95,70,35),(135,255,255)))
        red=cv2.countNonZero(cv2.inRange(hsv,(0,70,35),(9,255,255)))+cv2.countNonZero(cv2.inRange(hsv,(170,70,35),(179,255,255)))
        minimum=max(40,.07*crop.shape[0]*crop.shape[1])
        if blue>minimum and blue>2*red:username,color='worker-a','azul'
        elif red>minimum and red>2*blue:username,color='worker-b','vermelha'
        else:return []
        result.append({'username':username,'color':color,'track_id':person['id'],'bbox':person['bbox']})
    if len({p['username'] for p in result})!=2 or len({p['track_id'] for p in result})!=2:return []
    return sorted(result,key=lambda p:p['username'])

def run():
    prepared=json.loads((FOLDER/'prepared-run.json').read_text(encoding='utf8'))
    assert get('health')['status']=='ok'
    assert not (FOLDER/'engine-started.json').exists()
    if CONSOLE_MODE:
        helper_ready()
        assert not (FOLDER/'console-request.json').exists() and not (FOLDER/'console-response.json').exists()
    output=Path(prepared['output'])
    assert not (output/'frames.jsonl').exists()
    save('engine-started.json',{'started_at_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()),'camera_id':prepared['camera_id']})
    log=(output/'engine.log').open('w',encoding='utf8')
    engine=subprocess.Popen(prepared['command'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,
        env={**os.environ,'PYTHONIOENCODING':'utf-8'},creationflags=subprocess.CREATE_NO_WINDOW)
    save('engine-process.json',{'pid':engine.pid,'observer_pid':os.getpid()})
    calibration=json.loads((output/'sintetico(1)_calib.json').read_text(encoding='utf8'))
    lens=Lente.de_dict(calibration['lente']).ajustar_para(1920,1080) if calibration.get('lente') else None
    video=cv2.VideoCapture(str(ROOT/'sintetico(1).mp4'))
    request=None;run=None;key=None;start_frame=None;samples=0;previous=set();last=-1;sticky=False;console_aborted=False
    started=time.monotonic()
    while engine.poll() is None:
        if time.monotonic()-started>300:raise RuntimeError('controlled_deadline_exceeded')
        try:
            if CONSOLE_MODE and not console_aborted:
                try:helper_ready()
                except Exception as error:
                    console_aborted=True;sticky=True;save('channel-aborted.json',{'reason':'helper_not_operational',
                        'guard':str(error) if isinstance(error,RuntimeError) else type(error).__name__,
                        'snapshot':getattr(error,'public_snapshot',{}),'at_ms':int(time.time()*1000)})
            if run is None:
                run=next((r for r in get('runs') if r['camera_id']==prepared['camera_id']),None)
                if run is None:time.sleep(.15);continue
                save('run-metadata.json',run)
                print('RUN_STARTED '+json.dumps(run),flush=True)
            status=get('status?run_id='+run['run_id'])
            latest=get('telemetry/latest?run_id='+run['run_id']);frame=latest['telemetry']['frame'];fid=frame['frame_id']
            if fid==last:time.sleep(.15);continue
            ids={p['id'] for p in frame['vision']['people']}
            # The engine resets VideoCapture to zero after calibration (pipeline.py:169).
            video.set(cv2.CAP_PROP_POS_FRAMES,fid);ok,image=video.read()
            if not ok:
                console_aborted=True;sticky=True
                save('channel-aborted.json',{'reason':'source_frame_unavailable','frame_id':fid,'at_ms':int(time.time()*1000)})
                last=fid;time.sleep(.15);continue
            if lens:image=lens.aplicar(image)
            people=classify(image,frame['vision']['people'])
            current=tuple((p['username'],p['track_id']) for p in people)
            if current!=key or not people:key=current;start_frame=fid;samples=0
            samples+=1
            if request and (current!=tuple((p['username'],p['track_id']) for p in request['people']) or fid<last or status['state']!='receiving' or latest['stale']):sticky=True
            live={'observed_at_ms':int(time.time()*1000),'frame_id':fid,'state':status['state'],'people':people,
                'track_ids':sorted(ids),'lost_since_sample':sorted(previous-ids),'loss_or_change_since_capture':sticky,
                'stable_start_frame':start_frame,'consecutive_samples':samples}
            save('live-state.json',live)
            with (FOLDER/'observed-timeline.jsonl').open('a',encoding='utf8') as stream:stream.write(json.dumps(live)+'\n')
            if request is None and not console_aborted and people and samples>=15 and fid-start_frame>=30 and status['state']=='receiving' and not latest['stale'] and not latest['run_finished']:
                # Reconsult immediately before publishing the one-shot confirmation request.
                if CONSOLE_MODE:
                    fresh_status=get('status?run_id='+run['run_id']);fresh=get('telemetry/latest?run_id='+run['run_id'])
                    fresh_ids={p['id'] for p in fresh['telemetry']['frame']['vision']['people']}
                    if fresh_status['state']!='receiving' or fresh['stale'] or fresh['run_finished'] or fresh_ids!=ids:
                        key=None;samples=0;time.sleep(.15);continue
                    helper_ready()
                cv2.rectangle(image,(0,0),(1920,155),(0,0,0),-1)
                labels=['VIDEO SINTETICO GRAVADO | YOLO CUDA REAL | SEM IDENTIDADE FISICA PERMANENTE',
                    'run_id: '+run['run_id'],'camera_id: '+run['camera_id']+' | frame '+str(fid)]
                for p in people:labels.append(p['username']+' / figura '+p['color']+' -> track '+str(p['track_id']))
                for i,label in enumerate(labels):cv2.putText(image,label,(20,27+i*29),cv2.FONT_HERSHEY_SIMPLEX,.7,(255,255,255),2,cv2.LINE_AA)
                for p in people:
                    x1,y1,x2,y2=p['bbox'];cv2.rectangle(image,(x1,y1),(x2,y2),(255,220,0) if p['username']=='worker-a' else (0,220,255),4)
                assert cv2.imwrite(str(FOLDER/'associacao.png'),image)
                request={'run':run,'state':'receiving','telemetry_age_s':status['telemetry_age_s'],'frame_id':fid,
                    'stability':{'start_frame':start_frame,'end_frame':fid,'consecutive_samples':samples},'people':people,
                    'image':str(FOLDER/'associacao.png'),'confirmation':'PENDING'}
                save('confirmation-request.json',request);save('capture-status.json',status);save('capture-telemetry.json',latest)
                if CONSOLE_MODE:publish_console_request(request)
                print('EVIDENCE_READY '+json.dumps(request),flush=True)
            previous,last=ids,fid
        except HTTPError as error:
            if error.code!=404:raise
        time.sleep(.15)
    video.release();log.close()
    final={'engine_exit':engine.returncode,'wall_seconds':round(time.monotonic()-started,2),'run':run,
        'status':get('status?run_id='+run['run_id']) if run else None,'loss_or_change_since_capture':sticky}
    save('run-end.json',final)
    print('RUN_ENDED '+json.dumps({'run_id':run['run_id'] if run else None,'state':final['status']['state'] if run else None}),flush=True)

def check_classifier():
    # Historical frame is a unit fixture only; never used for a new run's grants or track numbers.
    old=ROOT/'reports/etapa4-associacao/run-247a78faaa'
    frame=json.loads((old/'capture-telemetry.json').read_text(encoding='utf8'))['telemetry']['frame']
    cap=cv2.VideoCapture(str(ROOT/'sintetico(1).mp4'));cap.set(cv2.CAP_PROP_POS_FRAMES,frame['frame_id'])
    ok,image=cap.read();cap.release();assert ok
    data=json.loads((ROOT/'saida/sintetico(1)_calib.json').read_text(encoding='utf8'))
    if data.get('lente'):image=Lente.de_dict(data['lente']).ajustar_para(1920,1080).aplicar(image)
    people=classify(image,frame['vision']['people'])
    assert [p['username'] for p in people]==['worker-a','worker-b']
    assert [p['color'] for p in people]==['azul','vermelha']
    invalid=[dict(p) for p in frame['vision']['people']];invalid[0]['id']=-1
    assert classify(image,invalid)==[]
    invalid=[dict(p) for p in frame['vision']['people']];invalid[1]['id']=invalid[0]['id']
    assert classify(image,invalid)==[]
    assert classify(image*0,frame['vision']['people'])==[]
    cap=cv2.VideoCapture(str(ROOT/'sintetico(1).mp4'))
    total=int(cap.get(cv2.CAP_PROP_FRAME_COUNT));cap.set(cv2.CAP_PROP_POS_FRAMES,total-1)
    last_ok,_=cap.read();cap.release();assert total==960 and last_ok
    print(json.dumps({'classifier_fixture':'PASS','not_current_association':True}),flush=True)

if sys.argv[1]=='prepare':prepare()
elif sys.argv[1]=='check':check_classifier()
elif sys.argv[1]=='health':
    for sample in range(32):helper_ready();time.sleep(.03)
    print(json.dumps({'python_helper_health':'PASS','samples':32}),flush=True)
elif sys.argv[1] in ('run','run-console'):run()
else:raise SystemExit('invalid_mode')
