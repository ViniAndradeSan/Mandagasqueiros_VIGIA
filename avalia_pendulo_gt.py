# -*- coding: utf-8 -*-
"""Avaliacao HONESTA do modelo de zona contra o gabarito do video sintetico (sintetico_gt.json, versao com gancho alto).

Honesta = o estimador so recebe o que o demo recebe de verdade: o CENTRO da carga e o pixel do GANCHO (com ruido de
rastreamento) e a LARGURA FIXA da caixa (o tamanho aparente nao e usado). Compara:
  antigo : como o demo rodava (profundidade travada no 1o quadro, gancho = pivo, R = L*sin(20))
  novo   : altura pelo prumo + pendulo 3D (pivo no carrinho) + raio dinamico + margem de altura

  python avalia_pendulo_gt.py sintetico_gt.json
  python avalia_pendulo_gt.py sintetico_gt.json --fov 86.8 --ruido-centro 4 --ruido-gancho 4 --erro-altura 0.4
Requer: geo3d.py (versao com Pendulo3D) na mesma pasta; numpy, opencv, shapely.
"""
import argparse
import json
import math

import cv2
import numpy as np
from shapely.geometry import Point, Polygon

from engine import geo3d

ap = argparse.ArgumentParser()
ap.add_argument("gt")
ap.add_argument("--fov", type=float, default=75.0, help="FOV informado ao 3D (real do sintetico: 75)")
ap.add_argument("--ruido-centro", type=float, default=3.0, help="ruido (px) do centro da carga rastreada")
ap.add_argument("--ruido-gancho", type=float, default=3.0, help="ruido (px) do pixel do gancho rastreado")
ap.add_argument("--ruido-pe", type=float, default=3.0, help="ruido (px) do pe da pessoa")
ap.add_argument("--erro-altura", type=float, default=0.3, help="margem de altura da zona (m)")
ap.add_argument("--altura-ponte", type=float, default=None, help="altura do carrinho (m); sem isso L=4 m")
ap.add_argument("--sementes", type=int, default=5)
a = ap.parse_args()

gt = json.load(open(a.gt, encoding="utf-8"))
W, H = gt["meta"]["resolucao"]
fps = gt["meta"]["fps"]
cam = gt["meta"]["camera"]
Cc = np.array(cam["posicao_m"], float)
T = np.array(cam["alvo_m"], float)
LW = gt["meta"]["largura_carga_m"]
fr = gt["frames"]
fx = (W / 2) / np.tan(np.radians(cam["hfov_deg"] / 2))
K = np.array([[fx, 0, W / 2], [0, fx, H / 2], [0, 0, 1]])
f = T - Cc
f /= np.linalg.norm(f)
d = np.array([0, 0, 1.0]) - f * f[2]
d /= np.linalg.norm(d)
r = np.cross(d, f)
R = np.stack([r, d, f])
t = -R @ Cc
Hw2p = K @ np.column_stack([R[:, 0], R[:, 1], t])
Hp2w = np.linalg.inv(Hw2p)
chao = lambda px, py: (lambda v: v[:2] / v[2])(Hp2w @ np.array([px, py, 1.0]))
quad = cv2.perspectiveTransform(np.float32([[0, 0], [4, 0], [4, 6], [0, 6]]).reshape(-1, 1, 2), Hw2p).reshape(-1, 2)
deck = Polygon([(-5, -5), (9, -5), (9, 11), (-5, 11)])
bb0, hk0 = fr[0]["carga"]["bbox_px"], fr[0]["carga"]["gancho_px"]
lw0, lh0 = bb0[2] - bb0[0], bb0[3] - bb0[1]
z_cg0 = 0.5 * LW                                     # o demo assume carga ~cubica (0,5 x largura)
meia = 0.5 * math.hypot(LW, LW)
RAIO_PESSOA = 0.35


class Antigo:
    nome = "antigo (como rodou)"

    def __init__(self):
        self.g = geo3d.Geo3D(quad, (4.0, 6.0), W, H, fov_graus=a.fov)
        self.g.calibrar_tamanho(bb0)
        self.zc = self.g.zc_por_tamanho(lw0)            # caixa fixa -> profundidade constante
        self.L_ema, self.R = None, 0.0

    def passo(self, tt, cx, cy, hook, icada):
        g = self.g
        load = np.array(g.ponto(cx, cy, self.zc)[:2])
        L_px = (cy + lh0 / 2) - hook[1]
        L = max(0.5, L_px / g.px_por_metro(self.zc))
        self.L_ema = L if self.L_ema is None else 0.8 * self.L_ema + 0.2 * L
        pivo = np.array(g.ponto(hook[0], hook[1], self.zc)[:2])
        Ra = self.L_ema * math.sin(math.radians(20))
        self.R = Ra if Ra > self.R else 0.9 * self.R + 0.1 * Ra
        verm = Point(pivo).buffer(self.R + meia).union(Point(load).buffer(meia)).intersection(deck)
        return load, pivo, verm, None


class Novo:
    def __init__(self, Hp):
        self.Hp = Hp
        self.nome = "novo, L=4 m padrao" if Hp is None else f"novo, ponte {Hp:g} m"
        self.g = geo3d.Geo3D(quad, (4.0, 6.0), W, H, fov_graus=a.fov)
        self.pend = geo3d.Pendulo3D(self.g, bb0, hk0, z_cg0, altura_ponte=Hp, erro_altura=a.erro_altura)
        self.alt = geo3d.AlturaCarga(self.g, z_cg0)
        self.R, self.t_prev = 0.0, None

    def passo(self, tt, cx, cy, hook, icada):
        z = self.alt.atualizar(cx, cy, lw0, icada)
        st = self.pend.estado(tt, cx, cy, hook, z)
        if st is None or st.get("theta_deg") is None:
            X, Y, _ = self.g.ponto(cx, cy, self.g.zc_por_altura(cx, cy, z))
            return np.array([X, Y]), np.array([X, Y]), Point(X, Y).buffer(meia + 1.0).intersection(deck), None
        dt = 0.0 if self.t_prev is None else tt - self.t_prev
        self.t_prev = tt
        Ra = st["R"]
        self.R = Ra if Ra > self.R else Ra + (self.R - Ra) * math.exp(-dt / 2.0)      # sobe rapido, desce em ~2 s
        verm, _ = geo3d.zonas(deck, st["pivo"], st["carga_xy"], self.R, meia, ext=st["ext"])
        return np.array(st["carga_xy"]), np.array(st["pivo"]), verm, st


def avalia(est_cls, seed):
    rng = np.random.default_rng(seed)
    est = est_cls()
    E_load, E_piv, E_th, cob, req = [], [], [], [], []
    area_par, area_bal = [], []
    tp = fp = fn = 0
    for q in fr:
        c = q["carga"]
        b = c["bbox_px"]
        cx, cy = (b[0] + b[2]) / 2 + rng.normal(0, a.ruido_centro), (b[1] + b[3]) / 2 + rng.normal(0, a.ruido_centro)
        hk = (c["gancho_px"][0] + rng.normal(0, a.ruido_gancho), c["gancho_px"][1] + rng.normal(0, a.ruido_gancho))
        load, pivo, verm, st = est.passo(q["t"], cx, cy, hk, c["suspensa"])
        if not c["suspensa"]:
            continue
        real = np.array([c["x_m"], c["y_m"]])
        E_load.append(np.linalg.norm(load - real))
        E_piv.append(np.linalg.norm(pivo - np.array(c["pivo_m"][:2])))
        if st is not None:
            E_th.append(abs(st["theta_deg"] - c["angulo_balanco_deg"]))
        cob.append(verm.contains(Point(*real)))
        eq = math.sqrt(verm.area / math.pi)
        (area_par if c["angulo_balanco_deg"] < 1.0 else area_bal if c["angulo_balanco_deg"] > 5.0 else []).append(eq)
        for p in q["pessoas"].values():
            bp = p["bbox_px"]
            pe = chao((bp[0] + bp[2]) / 2 + rng.normal(0, a.ruido_pe), bp[3] + rng.normal(0, a.ruido_pe))
            pred = verm.intersects(Point(*pe).buffer(RAIO_PESSOA))
            tp += pred and p["sob_carga_suspensa"]
            fp += pred and not p["sob_carga_suspensa"]
            fn += (not pred) and p["sob_carga_suspensa"]
    E_load, E_piv = np.array(E_load), np.array(E_piv)
    return dict(e_load=E_load.mean(), e_load95=np.percentile(E_load, 95), e_piv=E_piv.mean(),
                e_th=np.mean(E_th) if E_th else float("nan"), cob=100 * np.mean(cob),
                r_par=np.mean(area_par) if area_par else float("nan"),
                r_bal=np.mean(area_bal) if area_bal else float("nan"), tp=tp, fn=fn, fp=fp)


n_real = sum(p["sob_carga_suspensa"] for q in fr for p in q["pessoas"].values())
n_susp = sum(q["carga"]["suspensa"] for q in fr)
print(f"{len(fr)} quadros ({n_susp} com carga suspensa) | FOV informado {a.fov:.0f} (real {cam['hfov_deg']:.0f}) | "
      f"ruido: centro {a.ruido_centro:.0f}px gancho {a.ruido_gancho:.0f}px pe {a.ruido_pe:.0f}px | margem altura {a.erro_altura} m")
print(f"{'estimador':26s} {'erro carga':>10s} {'p95':>6s} {'erro pivo':>9s} {'erro ang':>8s} {'carga real':>10s} "
      f"{'raio vermelha (m)':>19s} {'pessoas sob carga (n=%d)' % n_real:>26s}")
print(f"{'':26s} {'(m)':>10s} {'(m)':>6s} {'(m)':>9s} {'(graus)':>8s} {'na vermelha':>10s} {'parada':>9s} {'balancando':>9s}"
      f" {'acertos':>9s} {'perdidos':>9s} {'falsos':>7s}")
for cls in (Antigo, lambda: Novo(None), lambda: Novo(a.altura_ponte if a.altura_ponte else 5.5)):
    rs = [avalia(cls, s) for s in range(a.sementes)]
    m = {k: np.nanmean([x[k] for x in rs]) for k in rs[0]}
    nome = cls().nome if not callable(cls) or isinstance(cls, type) else cls().nome
    print(f"{nome:26s} {m['e_load']:10.2f} {m['e_load95']:6.2f} {m['e_piv']:9.2f} {m['e_th']:8.1f} {m['cob']:9.0f}% "
          f"{m['r_par']:9.2f} {m['r_bal']:9.2f} {m['tp']:9.0f} {m['fn']:9.0f} {m['fp']:7.0f}")
