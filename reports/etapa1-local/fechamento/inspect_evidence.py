"""Read complete original evidence and extract diagnostic video frames without changing inputs."""
import collections
import hashlib
import json
from pathlib import Path
import cv2
from shapely.geometry import Point, Polygon

ROOT = Path(__file__).resolve().parents[3]
OUT = Path(__file__).resolve().parent
original = ROOT/'reports/etapa1-local/real-synthetic'
gt = json.loads((ROOT/'sintetico_gt(1).json').read_text(encoding='utf-8'))
frames = [json.loads(x) for x in (original/'frames.jsonl').read_text().splitlines() if x.strip()]
api = json.loads((ROOT/'reports/etapa1-local/api-evidence.json').read_text())
log = (ROOT/'reports/etapa1-local/engine-real.log').read_text(encoding='utf-8')
alerts = json.loads((original/'alertas.json').read_text())
summary = json.loads((original/'resumo.json').read_text())
print('COMPLETE READ:',len(frames),'pipeline frames;',len(gt['frames']),'GT frames;',len(log),'log chars;',len(api['runs']),'API runs')
print('Log lines collapsed:',collections.Counter(log.splitlines()).most_common(4))
print('GT meta:',json.dumps(gt['meta'],ensure_ascii=False))
print('GT frame 877:',json.dumps(gt['frames'][877],ensure_ascii=False))
print('Pipeline frame 877:',json.dumps(frames[877],ensure_ascii=False))
print('Original summary:',json.dumps(summary))
print('API runs:',[(r['run']['camera_id'],r.get('status',{}).get('state'),r.get('clip_checks')) for r in api['runs']])

windows=[]
for alert in alerts:
    end=alert['frame_id']; start=max(0,end-60)
    rows=[]
    for f,g in zip(frames[start:end+16],gt['frames'][start:end+16]):
        red=f['risk']['zones'][0]['polygon']
        people=[]
        for p in f['vision']['people']:
            box=p['bbox']; candidates=[]
            for name,truth in g['pessoas'].items():
                b=truth['bbox_px']; ix=max(0,min(box[2],b[2])-max(box[0],b[0])); iy=max(0,min(box[3],b[3])-max(box[1],b[1]))
                union=(box[2]-box[0])*(box[3]-box[1])+(b[2]-b[0])*(b[3]-b[1])-ix*iy
                candidates.append((ix*iy/union if union else 0,name))
            best=max(candidates)
            people.append({**p,'best_gt_iou':best,'foot_inside_red_px':any(Polygon(poly).covers(Point(p['foot_point'])) for poly in red if len(poly)>2)})
        rows.append({'frame':f['frame_id'],'time_ms':f['timestamp_ms'],'depth':f['depth'],'load':f['vision']['load'],
            'risk':f['risk']['risk'],'people':people,'gt':g})
    windows.append({'alert':alert,'rows':rows})
    for i in [start,end-30,end,end+10]:
        if i>=len(frames): continue
        print('WINDOW',end,'sample',i, json.dumps(next(r for r in rows if r['frame']==i),ensure_ascii=False))
    clip=ROOT/alert['clip']; cap=cv2.VideoCapture(str(clip))
    n=int(cap.get(cv2.CAP_PROP_FRAME_COUNT)); fps=cap.get(cv2.CAP_PROP_FPS)
    print('CLIP',clip.name,'frames',n,'fps',fps,'fourcc',int(cap.get(cv2.CAP_PROP_FOURCC)))
    for i in [0,min(n-1,60),min(n-1,90),n-1]:
        cap.set(cv2.CAP_PROP_POS_FRAMES,i); ok,img=cap.read()
        if ok: cv2.imwrite(str(OUT/f'clip_alert{end}_local{i:03d}.png'),img)
    cap.release()

cap=cv2.VideoCapture(str(ROOT/'sintetico(1).mp4'))
for i in [393,423,489,519,817,847,877,887]:
    cap.set(cv2.CAP_PROP_POS_FRAMES,i); ok,img=cap.read()
    if not ok: raise RuntimeError(i)
    cv2.imwrite(str(OUT/f'source_frame{i}.png'),img)
cap.release()
(OUT/'analysis-windows.json').write_text(json.dumps({'meta':gt['meta'],'windows':windows},indent=2),encoding='utf-8')
(OUT/'read-manifest.json').write_text(json.dumps([{'file':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in [ROOT/'sintetico_gt(1).json',original/'frames.jsonl',ROOT/'reports/etapa1-local/api-evidence.json',ROOT/'reports/etapa1-local/engine-real.log']],indent=2))
