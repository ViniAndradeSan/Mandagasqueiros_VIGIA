import math
import numpy as np
from shapely.affinity import translate as shp_translate
from shapely.geometry import Point
from shapely.ops import unary_union
from .geometry import poligonos
from .config import (VEL_MIN_MOVIMENTO_MS, T_ANTECIPA_S, D_ANTECIPA_MAX_M, MARGEM_AMARELA_M, LIM_CHAO_M, RAIO_PESSOA_M, ANGULO_SWAY_FORTE, VEL_SWAY_MS, DIST_AGLOMERADO_M, VEL_DESCIDA_RAPIDA_MS)

def calcular_zonas(deck_w, pivo, load_g, R, meia_carga, vel_g=(0.0, 0.0)):
    """Zonas vermelha e amarela em METROS no plano do chao.
    Disco do balanco (raio R + meia carga) em torno do pivo. Com a carga em movimento, a zona AVANCA na
    direcao da velocidade (capsula: v x T_ANTECIPA_S, ate D_ANTECIPA_MAX_M). Atras fica o disco inteiro,
    porque o pendulo volta. Amarela = vermelha + margem."""
    disco = Point(pivo).buffer(R + meia_carga, resolution=24)
    partes = [disco, Point(load_g).buffer(meia_carga, resolution=12)]
    v = math.hypot(*vel_g)
    if v > VEL_MIN_MOVIMENTO_MS:
        d = min(v * T_ANTECIPA_S, D_ANTECIPA_MAX_M)
        frente = shp_translate(disco, vel_g[0] / v * d, vel_g[1] / v * d)
        partes.append(unary_union([disco, frente]).convex_hull)
    area = unary_union(partes)
    vermelha = area.intersection(deck_w)       # deck_w ja vem recortado antes do horizonte
    amarela = area.buffer(MARGEM_AMARELA_M, resolution=24).intersection(deck_w).difference(vermelha)
    return vermelha, amarela


def projetar(plano, g):
    """Projeta poligonos do chao (metros) para a imagem (pixels) via homografia."""
    out = []
    for p in poligonos(g):
        pts = [plano.pixel(x, y) for x, y in p.exterior.coords]
        if len(pts) >= 3:
            out.append(np.clip(np.array(pts, float), -20000, 20000))
    return out


def nivel_pessoa(plano, p, vermelha, amarela, deck_ok):
    """red / yellow / green, ou 'unknown' quando o pe cai fora da area calibrada (risco nao avaliado)."""
    g = plano.chao(p["foot"][0], p["foot"][1])
    p["ground"] = g
    if max(abs(g[0]), abs(g[1])) >= 0.9 * LIM_CHAO_M or not deck_ok.contains(Point(g)):
        return "unknown"
    pe = Point(g).buffer(RAIO_PESSOA_M)
    if not vermelha.is_empty and pe.intersects(vermelha):
        return "red"
    if not amarela.is_empty and pe.intersects(amarela):
        return "yellow"
    return "green"


def calcular_sinais(angulo, vel_ms, em_zona):
    s = []
    vx, vy = vel_ms
    if (angulo is not None and angulo > ANGULO_SWAY_FORTE) or (angulo is None and abs(vx) > VEL_SWAY_MS):
        s.append("strong_sway")
    gs = [p["ground"] for p in em_zona if p.get("ground") is not None]
    if len(gs) >= 2:
        d = min(math.dist(a, b) for i, a in enumerate(gs) for b in gs[i + 1:])
        if d < DIST_AGLOMERADO_M:
            s.append("people_grouped")
    if em_zona and vy > VEL_DESCIDA_RAPIDA_MS:
        s.append("load_descending_fast")
    return s


SINAIS_TXT = {"strong_sway": "BALANCO FORTE", "people_grouped": "PESSOAS AGLOMERADAS",
              "load_descending_fast": "CARGA DESCENDO RAPIDO C/ PESSOAS"}

