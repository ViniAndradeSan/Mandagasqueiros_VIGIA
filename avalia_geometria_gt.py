# -*- coding: utf-8 -*-
"""Confere a geometria contra o gabarito do video sintetico (sintetico_gt.json).

  python avalia_geometria_gt.py sintetico_gt.json --fov 75
  python avalia_geometria_gt.py sintetico_gt.json --fov 70 --ruido-largura 0.03 --ruido-centro 3

Compara, para a posicao da carga NO CHAO ao longo dos quadros:
  - logica antiga (profundidade travada no prumo)
  - 3D (geo3d.py): pose do chao + tamanho aparente auto-calibrado
e conta, com a distancia pessoa-carga < 0,9 m (aproximacao simples, nao e o criterio completo do programa),
quantos quadros 'sob carga' reais foram acertados. Pre-requisito: geo3d.py na mesma pasta; numpy e opencv.
"""
import argparse
import json

import cv2
import numpy as np

from engine import geo3d

ap = argparse.ArgumentParser()
ap.add_argument("gt")
ap.add_argument("--fov", type=float, default=75.0, help="FOV informado ao 3D (o real do sintetico e 75)")
ap.add_argument("--ruido-largura", type=float, default=0.0, help="ruido relativo na largura da caixa (ex.: 0.03)")
ap.add_argument("--ruido-centro", type=float, default=0.0, help="ruido em pixels no centro da caixa")
ap.add_argument("--sementes", type=int, default=5)
a = ap.parse_args()

gt = json.load(open(a.gt, encoding="utf-8"))
W, H = gt["meta"]["resolucao"]
fov_real = gt["meta"]["camera"]["hfov_deg"]
C = np.array(gt["meta"]["camera"]["posicao_m"], float)
T = np.array(gt["meta"]["camera"].get("alvo_m", [2.0, 2.8, 0.0]), float)      # alvo do gerador sintetico
LW = gt["meta"]["largura_carga_m"]
fr = gt["frames"]
fx = (W / 2) / np.tan(np.radians(fov_real / 2))
K = np.array([[fx, 0, W / 2], [0, fx, H / 2], [0, 0, 1]])
f = T - C
f /= np.linalg.norm(f)
d = np.array([0, 0, 1.0]) - f * f[2]
d /= np.linalg.norm(d)
r = np.cross(d, f)
R = np.stack([r, d, f])
t = -R @ C
Hw2p = K @ np.column_stack([R[:, 0], R[:, 1], t])
Hp2w = np.linalg.inv(Hw2p)


def chao(px, py):
    v = Hp2w @ np.array([px, py, 1.0])
    return v[:2] / v[2]


quad = cv2.perspectiveTransform(np.float32([[0, 0], [4, 0], [4, 6], [0, 6]]).reshape(-1, 1, 2), Hw2p).reshape(-1, 2)
bb0 = fr[0]["carga"]["bbox_px"]
c0x, prumo_y = (bb0[0] + bb0[2]) / 2, bb0[3]


def avalia(estimador, seed):
    rng = np.random.default_rng(seed)

    def ruido(bb):
        w = bb[2] - bb[0]
        dw = rng.normal(0, a.ruido_largura) * w
        dc = rng.normal(0, a.ruido_centro, 2)
        return [bb[0] - dw / 2 + dc[0], bb[1] + dc[1], bb[2] + dw / 2 + dc[0], bb[3] + dc[1]]
    estimador.reset(ruido(fr[0]["carga"]["bbox_px"]))
    erros, tp, fp, fn = [], 0, 0, 0
    for q in fr:
        c = q["carga"]
        est = estimador.pos(ruido(c["bbox_px"]))
        erros.append(np.linalg.norm(est - np.array([c["x_m"], c["y_m"]])))
        for p in q["pessoas"].values():
            b = p["bbox_px"]
            pe = chao((b[0] + b[2]) / 2, b[3])
            real = p["sob_carga_suspensa"]
            pred = bool(np.linalg.norm(pe - est) < 0.9 and c["suspensa"])
            tp += pred and real
            fp += pred and not real
            fn += (not pred) and real
    e = np.array(erros)
    return e.mean(), np.percentile(e, 95), tp, fn, fp


class Antigo:
    def reset(self, bb):
        pass

    def pos(self, bb):
        cx = (bb[0] + bb[2]) / 2
        return chao(c0x + (cx - c0x), prumo_y)               # profundidade travada no prumo


class Novo:
    def __init__(self):
        self.g = geo3d.Geo3D(quad, (4.0, 6.0), W, H, fov_graus=a.fov)

    def reset(self, bb):
        self.g.k_tam, self.g.w_ema = None, None
        self.g.calibrar_tamanho(bb)

    def pos(self, bb):
        cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        X, Y, _ = self.g.ponto(cx, cy, self.g.zc_por_tamanho(bb[2] - bb[0]))
        return np.array([X, Y])


print(f"{len(fr)} quadros | FOV real {fov_real:.0f} graus, informado {a.fov:.0f} | ruido largura {a.ruido_largura*100:.0f}% centro {a.ruido_centro:.0f}px")
print(Novo().g.resumo())
n_real = sum(p["sob_carga_suspensa"] for q in fr for p in q["pessoas"].values())
for nome, cls in (("antigo (profundidade travada)", Antigo), ("3D (tamanho aparente)", Novo)):
    rs = np.mean([avalia(cls(), s) for s in range(a.sementes)], axis=0)
    print(f"{nome:30s} erro medio {rs[0]:.2f} m | p95 {rs[1]:.2f} m | acertos {rs[2]:.0f}/{n_real} | perdidos {rs[3]:.0f} | falsos {rs[4]:.0f}")
