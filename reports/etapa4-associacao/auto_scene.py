"""New recorded synthetic fixture for automatic auth QA; never changes engine or calibration."""
import importlib.util
import json
from pathlib import Path
import sys
import cv2
import numpy as np

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
FOLDER=Path(sys.argv[2]).resolve()
assert FOLDER.is_relative_to(ROOT/'reports/etapa4-associacao') and FOLDER.is_dir()
spec=importlib.util.spec_from_file_location('existing_scene_generator',ROOT/'gerar_video_sintetico(1).py')
scene=importlib.util.module_from_spec(spec);spec.loader.exec_module(scene)
original_people=scene.PESSOAS
# Different test input, not retiming, repetition or a patch to the production tracker.
positions={'A':(.5,4.3),'B':(3.5,4.3)}
scene.PESSOAS={key:(*values[:4],[(0,*positions[key]),(.1,positions[key][0],positions[key][1]+.02),(120,positions[key][0],positions[key][1]+.02)])
    for key,values in original_people.items()}
policy={'kind':'synthetic automatic auth test; no per-run human confirmation','duration_s':120,'fps':15,'resolution':[1920,1080],
    'mapping':{'worker-a':'blue rendered figure','worker-b':'red rendered figure'},'positions_m':positions,
    'standing_figures':True,'camera_and_load_generator_unchanged':True,'engine_unchanged':True,'tracking_not_guaranteed_before_real_run':True,
    'credential_policy':'ephemeral child-process configuration; operational .env.local preserved','probe_ids_must_not_be_used_for_run_grants':True}
(FOLDER/'scene-policy.json').write_text(json.dumps(policy,indent=2),encoding='utf8')
if sys.argv[1]=='preview':
    from calib_auto import Lente
    from engine.vision import detectar_pessoas
    from types import SimpleNamespace
    from ultralytics import YOLO
    import torch
    assert torch.cuda.is_available()
    canvas=scene.Cena(1920,1080,7);image=canvas.fundo.copy()
    scene_t=.2;trolley=scene.trolley_xy(scene_t)
    scene.Cena.desenhar_carga(canvas,image,float(trolley[0]),float(trolley[1]),float(scene.carga_zbase(scene_t)),np.array([*trolley,-scene.H_TROLLEY]))
    for key,value in scene.PESSOAS.items():
        xy=scene.pessoa_xy(value[4],scene_t)
        canvas.desenhar_pessoa(image,xy,np.array([0.,1.]),0.,value[1:4])
    calibration=json.loads((ROOT/'saida/sintetico(1)_calib.json').read_text(encoding='utf8'))
    if calibration.get('lente'):image=Lente.de_dict(calibration['lente']).ajustar_para(1920,1080).aplicar(image)
    deck=calibration['calibration']['deck_polygon'];xs=[p[0] for p in deck];ys=[p[1] for p in deck]
    args=SimpleNamespace(half=True,imgsz=928,conf=.20,device='cuda')
    people=detectar_pessoas(YOLO(str(ROOT/'yolo26n.pt')),image,(min(xs),min(ys),max(xs),max(ys)),args)
    result=[]
    for p in people:
        box=[int(v) for v in p['bbox']];cv2.rectangle(image,tuple(box[:2]),tuple(box[2:]),(0,255,255),3)
        result.append({'probe_id':int(p['id']),'bbox':box,'confidence':float(p['conf'])})
    assert cv2.imwrite(str(FOLDER/'scene-preview.png'),image)
    (FOLDER/'preview-probe.json').write_text(json.dumps({'kind':'single image YOLO CUDA probe, not the run','people':result,'count':len(result),'probe_ids_not_for_grants':True},indent=2),encoding='utf8')
    assert len(result)==2,'Preview did not detect two figures; no run started'
    print(json.dumps({'preview':'PASS','detected_figures':len(result),'cuda':True}),flush=True)
elif sys.argv[1]=='render':
    out=FOLDER/'media';out.mkdir(exist_ok=False)
    sys.argv=[str(ROOT/'gerar_video_sintetico(1).py'),'--saida',str(out),'--res','1920x1080','--fps','15','--duracao','120','--seed','7']
    scene.main()
else:raise SystemExit('invalid_mode')
