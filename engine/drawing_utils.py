import math
import cv2
import numpy as np
from .config import FONT, C_BRANCO

def texto(img, s, org, cor=C_BRANCO, esc=0.55, esp=1):
    cv2.putText(img, s, org, FONT, esc, (0, 0, 0), esp + 2, cv2.LINE_AA)
    cv2.putText(img, s, org, FONT, esc, cor, esp, cv2.LINE_AA)


def caixa_translucida(img, p1, p2, cor=(20, 20, 20), alpha=0.6):
    h, w = img.shape[:2]
    x1, y1 = max(0, p1[0]), max(0, p1[1])
    x2, y2 = min(w, p2[0]), min(h, p2[1])
    if x2 <= x1 or y2 <= y1:
        return
    sub = img[y1:y2, x1:x2]
    cv2.addWeighted(np.full_like(sub, cor), alpha, sub, 1 - alpha, 0, sub)


def linha_tracejada(img, p1, p2, cor, esp=1, passo=10):
    d = math.hypot(p2[0] - p1[0], p2[1] - p1[1])
    if d < 1:
        return
    n = max(1, int(d // passo))
    for i in range(0, n, 2):
        a = (int(p1[0] + (p2[0] - p1[0]) * i / n), int(p1[1] + (p2[1] - p1[1]) * i / n))
        b = (int(p1[0] + (p2[0] - p1[0]) * (i + 1) / n), int(p1[1] + (p2[1] - p1[1]) * (i + 1) / n))
        cv2.line(img, a, b, cor, esp, cv2.LINE_AA)

