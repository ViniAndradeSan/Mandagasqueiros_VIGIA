import json
import math
from pathlib import Path

import cv2
import numpy as np

raiz = Path(__file__).resolve().parent.parent
gt = json.loads((raiz / "sintetico_gt_5.json").read_text(encoding="utf-8"))
W, H = gt["meta"]["resolucao"]
C = np.array(gt["meta"]["camera"]["posicao_m"], dtype=float)
T = np.array(gt["meta"]["camera"]["alvo_m"], dtype=float)
up = np.array([0.0, 0.0, 1.0])

z = (C - T)
z /= np.linalg.norm(z)
x = np.cross(up, z) * -1.0
x /= np.linalg.norm(x)
y = np.cross(z, x)
R = np.stack([x, y, z])
t = -R @ C
rvec, _ = cv2.Rodrigues(R)

hfov = float(gt["meta"]["camera"]["hfov_deg"])
fx = (W / 2) / math.tan(math.radians(hfov / 2))
fy = fx
K = np.array([[fx, 0, W / 2], [0, fy, H / 2], [0, 0, 1]], dtype=float)


def project(points):
    arr = np.array(points, dtype=np.float32).reshape(-1, 1, 3)
    pixels, _ = cv2.projectPoints(arr, rvec, t, K, None)
    return pixels.reshape(-1, 2)


frame0 = gt["frames"][0]
load_bbox = frame0["carga"]["bbox_px"]
hook_point = frame0["carga"]["gancho_px"]
plumb = project([[3.0, 1.75, 0.0]])[0]

# Retângulo conhecido do ground truth: 6 x 3,5 m.
# A ordem segue: Sup-Esq, Sup-Dir, Inf-Dir, Inf-Esq.
ref_points = np.array([
    [0.0, 3.5, 0.0],
    [6.0, 3.5, 0.0],
    [6.0, 0.0, 0.0],
    [0.0, 0.0, 0.0],
], dtype=float)
projected_ref = project(ref_points); ref_sorted = sorted(projected_ref.tolist(), key=lambda v: v[1]); top = sorted(ref_sorted[:2], key=lambda v: v[0]); bottom = sorted(ref_sorted[2:], key=lambda v: v[0]); ref_quad = [top[0], top[1], bottom[1], bottom[0]]

deck_points = np.array([
    [-1.0, 4.5, 0.0],
    [7.0, 4.5, 0.0],
    [7.0, -1.0, 0.0],
    [-1.0, -1.0, 0.0],
], dtype=float)
projected_deck = project(deck_points); deck_sorted = sorted(projected_deck.tolist(), key=lambda v: v[1]); deck_top = sorted(deck_sorted[:2], key=lambda v: v[0]); deck_bottom = sorted(deck_sorted[2:], key=lambda v: v[0]); deck_polygon = [deck_top[0], deck_top[1], deck_bottom[1], deck_bottom[0]]

calib = {
    "calibration": {
        "load_bbox": [float(v) for v in load_bbox],
        "hook_point": [float(v) for v in hook_point],
        "plumb_point": [float(plumb[0]), float(plumb[1])],
        "ref_quad": [[float(v[0]), float(v[1])] for v in ref_quad],
        "ref_size_m": [6.0, 3.5],
        "deck_polygon": [[float(v[0]), float(v[1])] for v in deck_polygon],
        "load_width_m": float(gt["meta"]["largura_carga_m"]),
    },
    "video": "sintetico_5.mp4",
    "lente": {
        "camera_matrix": K.tolist(),
        "dist_coeffs": [0.0, 0.0, 0.0, 0.0, 0.0],
        "image_size": [W, H],
    },
    "lente_fonte": "tabuleiro",
}

out = raiz / "saida_sint5"
out.mkdir(parents=True, exist_ok=True)
(out / "sintetico_5_calib.json").write_text(json.dumps(calib, indent=2), encoding="utf-8")
print(json.dumps(calib, indent=2, ensure_ascii=False))
