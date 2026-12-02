"""Avaliacao da confianca no FOV (foco) da camera.

O FOV e o maior limitador de precisao do prumo (~0,1 m de erro de posicao por grau; scripts/prova_correcoes.py). Aumentar a zona NAO
corrige esse erro, so reduz a chance de deixar alguem de fora; por isso o resultado daqui (a) dimensiona a zona CONSERVADORA (faixa
amarela) e (b) gera um AVISO permanente quando o FOV nao e confiavel.

Estados (origem do FOV -> incerteza, config.FOV_INCERTEZA_GRAUS):
  tabuleiro   lente.json do calibrar_lente.py ................ calibrado (1,5 graus), sem aviso
  confirmado  --fov-confirmado: quem conhece a camera garante . calibrado (2,0 graus), sem aviso
  geocalib / arquivo (origem nao comprovada) / desconhecida / manual .... NAO calibrado (10 graus), aviso permanente
FOV fora da faixa tipica (70-85) gera so uma NOTA quando confirmado/tabuleiro: nao pune uma calibracao boa.
O foco estimado pela homografia dos ArUco e apenas DIAGNOSTICO (nao entra na incerteza): marcou 5% com o foco 22% errado.
"""
import math
import cv2
import numpy as np
from . import geo3d
from .config import FOV_FAIXA_TIPICA, FOV_INCERTEZA_GRAUS, FOCO_DIVERGE_MAX

CALIBRADOS = ("tabuleiro", "confirmado")


def classificar_fonte(lente_fonte, tem_lente, confirmado=False):
    if confirmado:
        return "confirmado"
    if not tem_lente:
        return "manual"
    f = str(lente_fonte or "").lower()
    if f.startswith("tabuleiro"):
        return "tabuleiro"
    if "geocalib" in f:
        return "geocalib"
    if f.startswith("arquivo"):
        return "arquivo"
    return "desconhecida"


def avaliar_fov(g3, ref_quad, ref_size_m, W, lente_fonte=None, tem_lente=False, confirmado=False):
    """dict: graus, fonte, calibrado, incerteza_graus, aviso (texto ou None), aviso_curto, nota, motivos, foco_px,
    foco_homografia_px, foco_diverge_pct (diagnostico)."""
    f = float(g3.f)
    hfov = math.degrees(2 * math.atan(W / (2.0 * f)))
    fonte = classificar_fonte(lente_fonte, tem_lente, confirmado)
    inc = float(FOV_INCERTEZA_GRAUS[fonte])
    lo, hi = FOV_FAIXA_TIPICA
    fora = hfov < lo or hfov > hi
    calibrado = fonte in CALIBRADOS
    motivos, nota = [], None
    if not calibrado:
        if fonte == "manual":
            motivos.append(f"FOV NAO CALIBRADO ({hfov:.0f} graus, valor informado/padrao; sem tabuleiro nem confirmacao)")
        elif fonte == "geocalib":
            motivos.append(f"FOV apenas ESTIMADO por GeoCalib ({hfov:.0f} graus); ja errou 11 graus em teste, nao e calibracao")
        else:
            motivos.append(f"FOV NAO CALIBRADO ({hfov:.0f} graus; lente de origem nao comprovada)")
        if fora:
            motivos.append(f"FOV {hfov:.0f} graus fora da faixa tipica de celular ({lo:.0f}-{hi:.0f})")
    elif fora:
        nota = f"FOV {hfov:.0f} graus fora da faixa tipica de celular ({lo:.0f}-{hi:.0f}); {fonte} informado, mantido"
    f_h, dif = None, None                                  # so diagnostico
    try:
        w, c = ref_size_m
        Hm = cv2.getPerspectiveTransform(np.float32([[0, 0], [w, 0], [w, c], [0, c]]), np.float32(ref_quad))
        f_h = geo3d.foco_da_homografia(Hm, g3.cx, g3.cy)
        if f_h and f_h > 0:
            dif = abs(f_h - f) / f
    except Exception:                                      # noqa: BLE001
        f_h, dif = None, None
    aviso = None
    if motivos:
        aviso = ("; ".join(motivos) + ". Delimitacao aproximada e conservadora: pode gerar alarmes adicionais e NAO garante "
                 "cobertura integral da area de risco.")
    curto = None if not motivos else "AVISO FOV: " + motivos[0].split(" (")[0] + f" ({hfov:.0f} graus) | zona aproximada e conservadora"
    return {"graus": round(hfov, 1), "aviso_curto": curto, "fonte": fonte, "calibrado": calibrado, "incerteza_graus": round(inc, 1),
            "aviso": aviso, "nota": nota, "motivos": motivos, "foco_px": round(f, 1),
            "foco_homografia_px": None if not f_h else round(float(f_h), 1),
            "foco_diverge_pct": None if dif is None else round(100 * dif, 1),
            "foco_diverge_alto": bool(dif is not None and dif > FOCO_DIVERGE_MAX)}
