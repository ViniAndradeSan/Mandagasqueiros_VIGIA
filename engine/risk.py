import math
import numpy as np
from shapely.geometry import Point
from . import geo3d
from .geometry import poligonos
from .config import (VEL_MIN_MOVIMENTO_MS, T_ANTECIPA_S, D_ANTECIPA_MAX_M, AMARELA_FRAC, AMARELA_MIN_M,
                     LIM_CHAO_M, RAIO_PESSOA_M, ANGULO_SWAY_FORTE, VEL_SWAY_MS, DIST_AGLOMERADO_M,
                     VEL_DESCIDA_RAPIDA_MS, FOV_M_POR_GRAU, MARGEM_CONSERVADORA_MAX_M)


def calcular_zonas(deck_w, pivo, load_g, R, meia_carga, vel_g=(0.0, 0.0), ext=None, margem_conservadora_m=0.0):
    """Zona vermelha = disco do balanco (R + meia carga) no pivo + pegada da carga, alongada pelo erro de altura
    (ext, ao longo do raio da camera) e pela velocidade. Amarela = faixa de 50% do raio da vermelha (min 0,5 m), que vira a zona
    CONSERVADORA quando a incerteza geometrica pede mais (margem_conservadora_m). A vermelha NAO muda: e a estimativa do modelo."""
    return geo3d.zonas(deck_w, pivo, load_g, R, meia_carga, vel_g, ext, T_ANTECIPA_S, D_ANTECIPA_MAX_M,
                       VEL_MIN_MOVIMENTO_MS, AMARELA_FRAC, AMARELA_MIN_M, margem_conservadora_m)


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


def margem_conservadora_m(fov_incerteza_graus, divergencia_altura_m, tan_el):
    """Largura (m) que a zona conservadora precisa ter para cobrir a incerteza: FOV (erro de posicao por grau) e divergencia entre as
    estimativas de altura (erro de altura / tan da elevacao = erro no chao ao longo do raio da camera). Soma em quadratura; com teto."""
    m_fov = FOV_M_POR_GRAU * max(fov_incerteza_graus, 0.0)
    m_div = max(divergencia_altura_m, 0.0) / max(tan_el, 0.15)
    return float(min(MARGEM_CONSERVADORA_MAX_M, math.hypot(m_fov, m_div)))
