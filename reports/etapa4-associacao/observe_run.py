"""Read-only live observer + unmodified CUDA engine launch; never provisions accounts/grants."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from urllib.request import urlopen
from urllib.error import HTTPError
from uuid import uuid4
import cv2

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from calib_auto import Lente

OUT = Path(__file__).resolve().parent
BASE = 'http://127.0.0.1:8014/api/v1/'
def get(resource):
    with urlopen(BASE + resource, timeout=3) as response:
        return json.load(response)

assert get('health')['status'] == 'ok'
identifier = uuid4().hex[:10]
camera = 'etapa4-assoc-' + identifier
directory = OUT / ('run-' + identifier)
directory.mkdir(exist_ok=False)
calibration = ROOT / 'saida/sintetico(1)_calib.json'
shutil.copy2(calibration, directory / calibration.name)
command = [str(ROOT / '.venv-engine/Scripts/python.exe'), 'demo_integrada_v3.py', '--video', 'sintetico(1).mp4',
           '--modelo', 'yolo26n.pt', '--device', 'cuda', '--reusar-calib', '--headless', '--largura-carga', '0.6',
           '--saida', str(directory.relative_to(ROOT)), '--dump', '--api-url', BASE.removesuffix('/api/v1/'), '--camera-id', camera]
log = (directory / 'engine.log').open('w', encoding='utf8')
engine = subprocess.Popen(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
                          env={**os.environ, 'PYTHONIOENCODING':'utf-8'}, creationflags=subprocess.CREATE_NO_WINDOW)
(OUT / 'current-run-directory.txt').write_text(directory.name, encoding='utf8')
request = None
run = None
previous = set()
pair = None
stable_start = None
last_frame = -1
timeline = []
start = time.monotonic()
while engine.poll() is None:
    if time.monotonic() - start > 300:
        raise RuntimeError('Observer exceeded controlled duration; inspect own engine process before any next run')
    try:
        if run is None:
            run = next((r for r in get('runs') if r['camera_id'] == camera), None)
            if run is None:
                time.sleep(.25)
                continue
        latest = get('telemetry/latest?run_id=' + run['run_id'])
        frame = latest['telemetry']['frame']
        fid = frame['frame_id']
        if fid != last_frame:
            ids = set(p['id'] for p in frame['vision']['people'])
            row = {'observed_at_utc':time.strftime('%Y-%m-%dT%H:%M:%SZ',time.gmtime()), 'frame_id':fid,
                   'timestamp_ms':frame['timestamp_ms'], 'track_ids':sorted(ids), 'lost_since_sample':sorted(previous-ids)}
            timeline.append(row)
            with (directory / 'observed-timeline.jsonl').open('a',encoding='utf8') as stream:
                stream.write(json.dumps(row)+'\n')
            current = tuple(sorted(ids))
            if current != pair:
                pair, stable_start = current, fid
            if request is None and len(ids) == 2 and fid >= 500 and fid-stable_start >= 45:
                status = get('status?run_id=' + run['run_id'])
                if status['state'] != 'receiving' or latest['stale'] or latest['run_finished']:
                    continue
                cap=cv2.VideoCapture(str(ROOT/'sintetico(1).mp4'))
                # Pipeline consumes source frame zero for calibration before its frame_id zero.
                cap.set(cv2.CAP_PROP_POS_FRAMES,fid+1)
                ok,image=cap.read();cap.release();assert ok
                calibration_data=json.loads(calibration.read_text(encoding='utf8'))
                if calibration_data.get('lente'):
                    image=Lente.de_dict(calibration_data['lente']).ajustar_para(image.shape[1],image.shape[0]).aplicar(image)
                people=sorted(frame['vision']['people'],key=lambda p:p['bbox'][0])
                display=[]
                for name,person,color in zip(['A','B'],people,[(0,230,255),(255,220,0)]):
                    x1,y1,x2,y2=person['bbox']
                    cv2.rectangle(image,(x1,y1),(x2,y2),color,4)
                    cv2.putText(image,f'Visual {name} | track {person["id"]}',(max(0,x1-30),max(100,y1-20)),cv2.FONT_HERSHEY_SIMPLEX,.8,color,2,cv2.LINE_AA)
                    display.append({'visual':name,'track_id':person['id'],'bbox':person['bbox']})
                cv2.rectangle(image,(0,0),(image.shape[1],90),(0,0,0),-1)
                cv2.putText(image,'VIDEO SINTETICO GRAVADO | YOLO CUDA REAL | ASSOCIACAO AINDA NAO CONFIRMADA',(25,35),cv2.FONT_HERSHEY_SIMPLEX,.75,(255,255,255),2)
                cv2.putText(image,f'{camera} | frame {fid} | sem identidade fisica permanente',(25,70),cv2.FONT_HERSHEY_SIMPLEX,.7,(255,255,255),2)
                image_path=directory/'associacao.png';assert cv2.imwrite(str(image_path),image)
                request={'run':run,'state_at_capture':status['state'],'frame_id':fid,'source_frame_index':fid+1,
                         'stable_observed_window_start_frame':stable_start,'stable_observed_window_end_frame':fid,
                         'people':display,'image':str(image_path.relative_to(ROOT)), 'confirmation':'PENDING',
                         'engine_command':command,'kind':'recorded synthetic video; real YOLO CUDA; not live camera'}
                (directory/'confirmation-request.json').write_text(json.dumps(request,indent=2),encoding='utf8')
                (directory/'capture-status.json').write_text(json.dumps(status,indent=2),encoding='utf8')
                (directory/'capture-telemetry.json').write_text(json.dumps(latest,indent=2),encoding='utf8')
                print('EVIDENCE_READY '+json.dumps(request),flush=True)
            previous,last_frame=ids,fid
    except HTTPError as error:
        if error.code != 404:
            raise
    time.sleep(.25)
log.close()
result={'engine_exit':engine.returncode,'wall_seconds':round(time.monotonic()-start,2),'camera_id':camera,
        'run':run,'confirmation':'PENDING','grants_created':False,'capture_available':request is not None,
        'status':get('status?run_id='+run['run_id']) if run else None,
        'distinct_observed_ids':sorted({i for row in timeline for i in row['track_ids']}),
        'observed_loss_samples':[row for row in timeline if row['lost_since_sample']]}
(directory/'run-end.json').write_text(json.dumps(result,indent=2),encoding='utf8')
print('RUN_ENDED '+json.dumps({'run_id':run['run_id'] if run else None,'state':result['status']['state'] if run else None,'engine_exit':engine.returncode}),flush=True)
