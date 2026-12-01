"""Avaliacao da confianca no FOV (foco) da camera.

O erro de FOV e o maior limitador da precisao do prumo depois que a altura da carga e estimada (ver scripts/avalia_aproximacao.py):
~0,08 m de erro de posicao por grau. Aumentar a zona NAO corrige esse erro, so reduz a chance de deixar alguem de fora; por isso o
resultado daqui (a) alimenta a zona CONSERVADORA (faixa amarela) e (b) gera um AVISO permanente.
"""
import math
import cv2
import numpy as np
from . import geo3d
from .config import (FOV_FAIXA_TIPICA, FOV_INCERTEZA_GRAUS, FOCO_DIVERGE_MAX, FOV_INCERTEZA_FOCO_GRAUS)


def classificar_fonte(lente_fonte, tem_lente):
    """'arquivo' (lente.json do tabuleiro), 'geocalib' (estimada de 1 quadro), 'desconhecida' (calibracao antiga sem origem) ou 'manual'."""
    if not tem_lente:
        return "manual"
    f = str(lente_fonte or "").lower()
    if "geocalib" in f:
        return "geocalib"
    if f.startswith("arquivo"):
        return "arquivo"
    return "desconhecida"


def avaliar_fov(g3, ref_quad, ref_size_m, W, lente_fonte=None, tem_lente=False):
    """Retorna dict: graus, fonte, calibrado, incerteza_graus, aviso (texto ou None), motivos (lista), foco_homografia_px, foco_diverge_pct."""
    f = float(g3.f)
    hfov = math.degrees(2 * math.atan(W / (2.0 * f)))
    fonte = classificar_fonte(lente_fonte, tem_lente)
    inc = float(FOV_INCERTEZA_GRAUS[fonte])
    motivos = []
    lo, hi = FOV_FAIXA_TIPICA
    fora = max(lo - hfov, hfov - hi, 0.0)
    if fonte == "manual":
        motivos.append(f"FOV NAO CALIBRADO ({hfov:.0f} graus, valor informado/padrao; sem lente.json nem GeoCalib)")
        inc += fora                                       # fora da faixa tipica e sem calibracao: pode estar ainda mais longe
    elif fonte == "geocalib":
        motivos.append(f"FOV apenas ESTIMADO por GeoCalib ({hfov:.0f} graus, +-{inc:.0f}); nao e uma calibracao")
    elif fonte == "desconhecida":
        motivos.append(f"FOV de lente com origem desconhecida ({hfov:.0f} graus); recalibre para registrar a origem")
    if fora > 0:
        motivos.append(f"FOV {hfov:.0f} graus fora da faixa tipica de celular ({lo:.0f}-{hi:.0f})")
    # confere o foco da lente com o que a homografia dos 4 ArUco/cantos sugere (instavel sozinha; serve so de alarme)
    f_h, dif = None, None
    try:
        w, c = ref_size_m
        Hm = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, c], [0, c]]), np.float32(ref_quad))
        f_h = geo3d.foco_da_homografia(Hm, g3.cx, g3.cy)
        if f_h and f_h > 0:
            dif = abs(f_h - f) / f
            if dif > FOCO_DIVERGE_MAX:
                motivos.append(f"foco da lente ({f:.0f} px) difere {100 * dif:.0f}% do estimado pela homografia ({f_h:.0f} px)")
                inc = max(inc, FOV_INCERTEZA_FOCO_GRAUS)
    except Exception:                                     # noqa: BLE001  (a conferencia nunca derruba o ao vivo)
        f_h, dif = None, None
    aviso = None
    if motivos:
        aviso = ("; ".join(motivos) + ". Delimitacao aproximada e conservadora: pode gerar alarmes adicionais e NAO garante "
                 "cobertura integral da area de risco.")
    curto = None if not motivos else "AVISO FOV: " + motivos[0].split(" (")[0] + f" ({hfov:.0f} graus) | zona aproximada e conservadora"
    return {"graus": round(hfov, 1), "aviso_curto": curto, "fonte": fonte, "calibrado": fonte == "arquivo" and not motivos, "incerteza_graus": round(inc, 1),
            "aviso": aviso, "motivos": motivos, "foco_px": round(f, 1),
            "foco_homografia_px": None if not f_h else round(float(f_h), 1),
            "foco_diverge_pct": None if dif is None else round(100 * dif, 1)}
