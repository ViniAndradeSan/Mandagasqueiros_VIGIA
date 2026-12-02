"""Real engine/telemetry observer for an explicitly authorized automatic synthetic TEST.
No human decision is generated, no credentials/grants are written, and production code is unchanged.
"""
import json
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

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from calib_auto import Lente
FOLDER=Path(sys.argv[1]).resolve()
assert FOLDER.is_relative_to(ROOT/'reports/etapa4-associacao') and FOLDER.is_dir()
BASE='http://127.0.0.1:8014/api/v1/'
def save(name,value):
    target=FOLDER/name;temp=FOLDER/(name+'.tmp')
    temp.write_text(json.dumps(value,indent=2),encoding='utf8')
    for attempt in range(10):
        try:os.replace(temp,target);break
        except PermissionError:
            if attempt==9:raise
            time.sleep(.02)
def get(resource):
    with urlopen(BASE+resource,timeout=3) as response:return json.load(response)
def classify(image,people):
    if len(people)!=2 or any(not isinstance(p['id'],int) or p['id']<0 for p in people):return []
    result=[]
    for p in people:
        x1,y1,x2,y2=p['bbox'];height=y2-y1
        crop=image[max(0,int(y1+.2*height)):min(image.shape[0],int(y1+.8*height)),max(0,x1):min(image.shape[1],x2)]
        if not crop.size:return []
        hsv=cv2.cvtColor(crop,cv2.COLOR_BGR2HSV)
        blue=cv2.countNonZero(cv2.inRange(hsv,(95,70,35),(135,255,255)))
        red=cv2.countNonZero(cv2.inRange(hsv,(0,70,35),(9,255,255)))+cv2.countNonZero(cv2.inRange(hsv,(170,70,35),(179,255,255)))
        threshold=max(40,.07*crop.shape[0]*crop.shape[1])
        if blue>threshold and blue>2*red:user,color='worker-a','azul'
        elif red>threshold and red>2*blue:user,color='worker-b','vermelha'
        else:return []
        result.append({'username':user,'color':color,'track_id':p['id'],'bbox':p['bbox']})
    return sorted(result,key=lambda p:p['username']) if len({p['username'] for p in result})==2 and len({p['track_id'] for p in result})==2 else []

authorization=json.loads((FOLDER/'auto-authorization.json').read_text(encoding='utf8'))
assert authorization['scope']=='synthetic_test_only' and authorization['no_per_run_human_confirmation'] is True
assert get('health')['status']=='ok'
video=FOLDER/'media/sintetico.mp4';assert video.exists()
output=FOLDER/'engine-output';output.mkdir(exist_ok=False)
calibration=ROOT/'saida/sintetico(1)_calib.json'
shutil.copy2(calibration,output/'sintetico_calib.json')
data=json.loads(calibration.read_text(encoding='utf8'))
lens=Lente.de_dict(data['lente']).ajustar_para(1920,1080) if data.get('lente') else None
cap=cv2.VideoCapture(str(video));assert cap.isOpened()
camera='etapa4-auto-'+uuid4().hex[:10]
command=[str(ROOT/'.venv-engine/Scripts/python.exe'),'demo_integrada_v3.py','--video',str(video),'--modelo','yolo26n.pt','--device','cuda',
    '--reusar-calib','--headless','--largura-carga','0.6','--saida',str(output),'--dump','--api-url',BASE.removesuffix('/api/v1/'),'--camera-id',camera]
save('engine-command.json',{'command':command,'camera_id':camera,'kind':'new recorded synthetic video, real YOLO CUDA, automatic test only'})
log=(output/'engine.log').open('w',encoding='utf8')
engine=subprocess.Popen(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,env={**os.environ,'PYTHONIOENCODING':'utf-8'},creationflags=subprocess.CREATE_NO_WINDOW)
run=None;assignment=None;last=-1;key=None;first=None;samples=0;sticky=False;started=time.monotonic()
try:
    while engine.poll() is None:
        if time.monotonic()-started>1200:raise RuntimeError('controlled_test_deadline')
        try:
            if run is None:
                run=next((r for r in get('runs') if r['camera_id']==camera),None)
                if run is None:time.sleep(.15);continue
                save('run-metadata.json',run);print('RUN_STARTED '+json.dumps(run),flush=True)
            status=get('status?run_id='+run['run_id']);latest=get('telemetry/latest?run_id='+run['run_id']);frame=latest['telemetry']['frame'];fid=frame['frame_id']
            if fid==last:time.sleep(.15);continue
            cap.set(cv2.CAP_PROP_POS_FRAMES,fid);ok,image=cap.read()
            if not ok:sticky=True;save('auto-invalidated.json',{'reason':'source_frame_unavailable','frame_id':fid});last=fid;continue
            if lens:image=lens.aplicar(image)
            people=classify(image,frame['vision']['people']);current=tuple((p['username'],p['track_id']) for p in people)
            if not people or current!=key:key=current;first=fid;samples=0
            samples+=1
            if assignment and (current!=tuple((p['username'],p['track_id']) for p in assignment['people']) or fid<last or latest['stale']):
                sticky=True
                if not (FOLDER/'auto-invalidated.json').exists():save('auto-invalidated.json',{'reason':'lost_changed_ambiguous_or_stale','frame_id':fid,'observed_tracks':[p['id'] for p in frame['vision']['people']]})
            live={'observed_at_ms':int(time.time()*1000),'state':status['state'],'frame_id':fid,'track_ids':[p['id'] for p in frame['vision']['people']],
                'people':people,'stable_samples':samples,'stable_start_frame':first,'loss_or_change_since_assignment':sticky}
            save('auto-live.json',live)
            with (FOLDER/'auto-timeline.jsonl').open('a',encoding='utf8') as stream:stream.write(json.dumps(live)+'\n')
            if assignment is None and not sticky and people and samples>=15 and fid-first>=30 and status['state']=='receiving' and not latest['stale'] and not latest['run_finished']:
                for p in people:
                    x1,y1,x2,y2=p['bbox'];cv2.rectangle(image,(x1,y1),(x2,y2),(0,255,255),3)
                cv2.rectangle(image,(0,0),(1920,145),(0,0,0),-1)
                labels=['TESTE SINTETICO AUTOMATIZADO | YOLO CUDA REAL | SEM CONFIRMACAO HUMANA', 'run: '+run['run_id']+' | frame '+str(fid),
                    'camera: '+camera]+[p['username']+' / '+p['color']+' -> track '+str(p['track_id']) for p in people]
                for i,label in enumerate(labels):cv2.putText(image,label,(20,25+i*27),cv2.FONT_HERSHEY_SIMPLEX,.7,(255,255,255),2)
                assert cv2.imwrite(str(FOLDER/'auto-assignment.png'),image)
                assignment={'scope':'synthetic_test_only','method':'preauthorized_synthetic_color_rule','human_confirmation':False,'run':run,'frame_id':fid,
                    'stability':{'start':first,'end':fid,'samples':samples},'people':people,'assigned_at_ms':int(time.time()*1000)}
                save('auto-assignment.json',assignment);save('status-at-assignment.json',status)
                print('AUTO_ASSIGNMENT_READY '+json.dumps({'run_id':run['run_id'],'frame':fid,'people':people}),flush=True)
            last=fid
        except HTTPError as error:
            if error.code!=404:raise
        time.sleep(.15)
finally:
    cap.release();log.close()
    save('observer-final.json',{'run':run,'engine_exit':engine.poll(),'elapsed_s':round(time.monotonic()-started,2),
        'status':get('status?run_id='+run['run_id']) if run else None,'loss_or_change_after_assignment':sticky,'assignment_created':assignment is not None})
print('RUN_ENDED',flush=True)
