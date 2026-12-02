"""Diagnostic replay from rounded dump polygons; never replaces original engine output."""
import collections
import json
import math
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[3]
sys.path.insert(0,str(ROOT))
from engine.geometry import PlanoHomografia
from engine.evidence import GestorEvidencias
from engine.config import RAIO_PESSOA_M
from shapely.geometry import Polygon,Point
from shapely.ops import unary_union

out=Path(__file__).resolve().parent
frames=[json.loads(l) for l in (ROOT/'reports/etapa1-local/real-synthetic/frames.jsonl').read_text().splitlines()]
gt=json.loads((ROOT/'sintetico_gt(1).json').read_text())['frames']
c=json.loads((ROOT/'saida/sintetico(1)_calib.json').read_text())['calibration']
plano=PlanoHomografia(c['ref_quad'],*c['ref_size_m'])
gestor=GestorEvidencias(30,(1920,1080),out)
red_history=collections.defaultdict(list); approximate_triggers=[]
for f in frames:
    polygons=[Polygon([plano.chao(x,y) for x,y in poly]).buffer(0) for poly in f['risk']['zones'][0]['polygon'] if len(poly)>2]
    zone=unary_union(polygons)
    red=[]; outside=[]
    for p in f['vision']['people']:
        inside=Point(plano.chao(*p['foot_point'])).buffer(RAIO_PESSOA_M).intersects(zone)
        (red if inside else outside).append(p['id'])
        if inside: red_history[p['id']].append(f['frame_id'])
    active,new,dur=gestor.exposicao(f['frame_id']/30,red,outside)
    if new: approximate_triggers.append({'frame':f['frame_id'],'ids':new,'duration':dur})

windows=json.loads((out/'analysis-windows.json').read_text())['windows']
report={'rounded_polygon_replay_triggers':approximate_triggers,'events':[]}
for window in windows:
    event=window['alert']; end=event['frame_id']; pid=event['person_ids'][0]
    indices=[i for i in red_history[pid] if end-60<=i<=end]
    matches=collections.Counter((p['id'],p['best_gt_iou'][1]) for row in window['rows'] for p in row['people'])
    record={'alert':event,'red_frames_in_previous_2s':indices,'iou_mappings_counts':{str(k):v for k,v in matches.items()},
        'GT_suspended_during_previous_2s':sum(gt[i]['carga']['suspensa'] for i in range(end-60,end+1)),
        'all_gt_positive_during_previous_2s':sum(any(p['sob_carga_suspensa'] for p in gt[i]['pessoas'].values()) for i in range(end-60,end+1))}
    f=frames[end]; b=f['vision']['load']['bbox']; first=c['load_bbox']
    displacement=math.hypot((b[0]+b[2]-first[0]-first[2])/2,(b[1]+b[3]-first[1]-first[3])/2)
    record['support_hysteresis_from_rounded_bbox']={'elev_px':c['plumb_point'][1]-b[3],
        'displacement_px':displacement,'height_px':b[3]-b[1],
        'required_displacement_to_turn_off_less_than':.3*(b[3]-b[1])}
    report['events'].append(record)
print(json.dumps(report,indent=2,ensure_ascii=False))
(out/'temporal-analysis.json').write_text(json.dumps(report,indent=2,ensure_ascii=False),encoding='utf-8')
