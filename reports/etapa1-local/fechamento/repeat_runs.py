"""Two sequential, isolated complete repetitions. Never changes engine/calibration parameters."""
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from urllib.request import urlopen
import cv2
import torch

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
def get(path):
    with urlopen('http://127.0.0.1:8000'+path, timeout=20) as response:
        return json.load(response)

assert shutil.disk_usage(ROOT).free > 2*1024**3
assert get('/api/v1/health')['status']=='ok'
assert torch.cuda.is_available()
x=torch.ones(1,device='cuda'); torch.cuda.synchronize()
print('CUDA',torch.__version__,torch.version.cuda,torch.cuda.get_device_name(0),x,flush=True)
result=[]
for i in (1,2):
    directory=OUT/f'repeat-{i}'
    directory.mkdir(exist_ok=False)
    shutil.copy2(ROOT/'saida/sintetico(1)_calib.json',directory/'sintetico(1)_calib.json')
    command=[sys.executable,'demo_integrada_v3.py','--video','sintetico(1).mp4','--modelo','yolo26n.pt',
        '--device','cuda','--reusar-calib','--headless','--largura-carga','0.6','--saida',str(directory.relative_to(ROOT)),
        '--dump','--api-url','http://127.0.0.1:8000','--camera-id',f'etapa1-repeat-{i}']
    print('START',i,command,flush=True)
    t=time.perf_counter()
    with (directory/'engine.log').open('w',encoding='utf-8') as logfile:
        proc=subprocess.run(command,cwd=ROOT,stdout=logfile,stderr=subprocess.STDOUT,env={**os.environ,'PYTHONIOENCODING':'utf-8'})
    assert proc.returncode==0, f'Repetition {i} failed; preserve log, no automatic retry'
    log=(directory/'engine.log').read_text(encoding='utf-8')
    rid=re.search(r'RUN_ID=([0-9a-f-]+)',log).group(1)
    q='?run_id='+rid
    snapshot={p:get('/api/v1/'+p+q) for p in ['status','telemetry/latest','alerts','metrics']}
    assert snapshot['status']['state']=='finished'
    assert snapshot['status']['metrics_available']
    clips=[]
    for alert in snapshot['alerts']:
        path='/api/v1/alerts/'+alert['event_id']+'/clip'+q
        with urlopen('http://127.0.0.1:8000'+path,timeout=20) as r:
            data=r.read(); content_type=r.headers.get('Content-Type')
        assert data and b'ftyp' in data[:32]
        local=ROOT/alert['event']['clip']
        # API clip paths are relative to evidence storage, so use engine's recorded clip path instead.
        engine_event=next(a for a in json.loads((directory/'alertas.json').read_text()) if a['frame_id']==alert['event']['frame_id'])
        local=ROOT/engine_event['clip']; cap=cv2.VideoCapture(str(local))
        ok,_=cap.read(); count=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); cap.release()
        assert ok and count>0 and hashlib.sha256(local.read_bytes()).digest()==hashlib.sha256(data).digest()
        clips.append({'event_id':alert['event_id'],'bytes':len(data),'content_type':content_type,'frames':count,
            'sha256':hashlib.sha256(data).hexdigest(),'file':str(local.relative_to(ROOT))})
    summary=json.loads((directory/'resumo.json').read_text())
    assert summary['frames']==960
    item={'repetition':i,'run_id':rid,'command':command,'wall_seconds':round(time.perf_counter()-t,3),
        'summary':summary,'alerts':json.loads((directory/'alertas.json').read_text()),'api':snapshot,'clips':clips,
        'publisher_line':log.strip().splitlines()[-1], 'cuda_line':next(l for l in log.splitlines() if '[processamento]' in l)}
    (directory/'verification.json').write_text(json.dumps(item,indent=2),encoding='utf-8')
    result.append(item)
    print('DONE',i,rid,summary,'clips',len(clips),item['publisher_line'],flush=True)
(OUT/'repetitions.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
