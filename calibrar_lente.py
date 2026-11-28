# -*- coding: utf-8 -*-
"""Calibra a LENTE da camera uma unica vez (por camera, nao por cena) e grava lente.json.

Imprima um tabuleiro de xadrez (padrao OpenCV), cole numa superficie plana e rigida e filme/fotografe
em 15+ posicoes e angulos diferentes (perto, longe, inclinado, nos cantos do quadro).
Use a MESMA lente, zoom e resolucao do video final, com a estabilizacao de video DESLIGADA.

  python calibrar_lente.py --video tabuleiro.mp4 --colunas 9 --linhas 6 --quadrado-mm 25 --saida lente_celular.json
  python calibrar_lente.py --fotos pasta_das_fotos --colunas 9 --linhas 6 --quadrado-mm 25

--colunas/--linhas = cantos INTERNOS (um tabuleiro de 10x7 quadrados tem 9x6 cantos internos).
Depois: python demo_integrada_v3.py --lente lente_celular.json ...
(Para lentes olho-de-peixe extremas, como GoPro em modo largo, prefira o modo "linear" da propria camera.)
"""
import argparse
import json
from pathlib import Path

import cv2
import numpy as np

EXT = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def achar_cantos(gray, tam):
    ok, c = cv2.findChessboardCornersSB(gray, tam, cv2.CALIB_CB_EXHAUSTIVE | cv2.CALIB_CB_ACCURACY)
    if ok:
        return c
    ok, c = cv2.findChessboardCorners(gray, tam, cv2.CALIB_CB_ADAPTIVE_THRESH | cv2.CALIB_CB_NORMALIZE_IMAGE)
    if not ok:
        return None
    crit = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.001)
    return cv2.cornerSubPix(gray, c, (11, 11), (-1, -1), crit)


def quadros_do_video(caminho, max_quadros=60):
    cap = cv2.VideoCapture(str(caminho))
    n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT)) or 0
    passo = max(1, n // max_quadros) if n else 5
    i = 0
    while True:
        ok, f = cap.read()
        if not ok:
            break
        if i % passo == 0:
            yield f
        i += 1
    cap.release()


def quadros_das_fotos(pasta):
    for p in sorted(Path(pasta).iterdir()):
        if p.suffix.lower() in EXT:
            f = cv2.imread(str(p))
            if f is not None:
                yield f


def calibrar(quadros, colunas, linhas, quadrado_m, minimo=10):
    tam = (colunas, linhas)
    objp = np.zeros((colunas * linhas, 3), np.float32)
    objp[:, :2] = np.mgrid[0:colunas, 0:linhas].T.reshape(-1, 2) * quadrado_m
    obj, img, size, lidos = [], [], None, 0
    for f in quadros:
        lidos += 1
        gray = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        if size is None:
            size = (gray.shape[1], gray.shape[0])
        elif (gray.shape[1], gray.shape[0]) != size:
            continue                                                  # ignora quadros de outra resolucao
        c = achar_cantos(gray, tam)
        if c is not None:
            obj.append(objp)
            img.append(c)
    if len(obj) < minimo:
        raise SystemExit(f"So {len(obj)} de {lidos} quadros tinham o tabuleiro inteiro visivel (preciso de {minimo}+). "
                         "Confira colunas/linhas (cantos INTERNOS), iluminacao e se o tabuleiro aparece inteiro.")
    # K1, K2 livres; K3 fixo em 0 (evita sobreajuste com poucas fotos)
    rms, K, dist, _, _ = cv2.calibrateCamera(obj, img, size, None, None, flags=cv2.CALIB_FIX_K3)
    return {"camera_matrix": K.tolist(), "dist_coeffs": dist.ravel().tolist(), "image_size": list(size),
            "rms_px": float(rms), "n_imagens": len(obj)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--video")
    g.add_argument("--fotos")
    ap.add_argument("--colunas", type=int, default=9)
    ap.add_argument("--linhas", type=int, default=6)
    ap.add_argument("--quadrado-mm", type=float, default=25.0)
    ap.add_argument("--saida", default="lente.json")
    a = ap.parse_args()
    q = quadros_do_video(a.video) if a.video else quadros_das_fotos(a.fotos)
    r = calibrar(q, a.colunas, a.linhas, a.quadrado_mm / 1000.0)
    Path(a.saida).write_text(json.dumps(r, indent=2), encoding="utf-8")
    qualidade = "boa" if r["rms_px"] < 0.8 else ("aceitavel" if r["rms_px"] < 1.5 else "RUIM: refaca com mais angulos")
    print(f"Lente salva em {a.saida} | {r['n_imagens']} imagens | erro de reprojecao {r['rms_px']:.2f} px ({qualidade})")
    print(f"dist (k1,k2,p1,p2,k3) = {[round(v, 4) for v in r['dist_coeffs']]}")


if __name__ == "__main__":
    main()
