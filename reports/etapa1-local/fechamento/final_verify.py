"""Verify immutable inputs, cross-run results and final artifact hashes."""
import hashlib
import json
from pathlib import Path
from urllib.request import urlopen
ROOT=Path(__file__).resolve().parents[3]
OUT=Path(__file__).resolve().parent
def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()
original=ROOT/'reports/etapa1-local/real-synthetic'
expected=json.loads((OUT/'read-manifest.json').read_text())
assert all(digest(ROOT/r['file'])==r['sha256'] for r in expected),'Original evidence changed'
repeats=json.loads((OUT/'repetitions.json').read_text())
baseline=json.loads((original/'alertas.json').read_text())
def normalized(alerts): return [{k:v for k,v in a.items() if k!='clip'} for a in alerts]
base_summary=json.loads((original/'resumo.json').read_text())
comparison=[]
for repeat in repeats:
    folder=OUT/f"repeat-{repeat['repetition']}"
    rid=repeat['run_id']
    with urlopen('http://127.0.0.1:8000/api/v1/status?run_id='+rid,timeout=10) as r: status=json.load(r)
    assert status['state']=='finished' and status['metrics_available'] and status['latest_frame_id']==959
    assert len(repeat['clips'])==3
    assert all(c['bytes']>0 and c['content_type']=='video/mp4' for c in repeat['clips'])
    assert digest(folder/'sintetico(1)_calib.json')==digest(original/'sintetico(1)_calib.json')
    stable=normalized(repeat['alerts'])==normalized(baseline)
    assert stable
    comparison.append({'repeat':repeat['repetition'],'run_id':rid,'same_alert_payloads_except_clip_path':stable,
        'same_frame_dump_bytes':digest(folder/'frames.jsonl')==digest(original/'frames.jsonl'),
        'same_metrics_except_fps':{k:v for k,v in repeat['summary'].items() if k!='fps_medio'}=={k:v for k,v in base_summary.items() if k!='fps_medio'},
        'final_status':status,'wall_seconds':repeat['wall_seconds']})
result={'original_preserved':True,'comparison':comparison,
    'fps':[base_summary['fps_medio']]+[r['summary']['fps_medio'] for r in repeats]}
(OUT/'comparison.json').write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result,indent=2))
files=sorted(p for p in OUT.rglob('*') if p.is_file() and p.name not in ['manifest-sha256.json','verification-final.log'])
files += [ROOT/'reports/etapa1-local/RESULTADO.md',ROOT/'sintetico(1).mp4',ROOT/'yolo26n.pt',ROOT/'saida/sintetico(1)_calib.json']
manifest=[{'file':str(p.relative_to(ROOT)),'bytes':p.stat().st_size,'sha256':digest(p)} for p in files]
(OUT/'manifest-sha256.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
print('MANIFEST',len(manifest),'files; excludes itself and active stdout log')
