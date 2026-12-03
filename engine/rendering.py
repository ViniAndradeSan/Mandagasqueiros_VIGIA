import math
import cv2
import numpy as np
from shapely.geometry import LineString
from .geometry import linhas
from .drawing_utils import texto, caixa_translucida, linha_tracejada
from .risk import SINAIS_TXT
from .config import (C_AMARELO, C_VERMELHO, C_VERDE, C_CINZA, C_LARANJA, C_CIANO, C_BRANCO, C_AZUL, T_ALERTA_S, ANGULO_SWAY_FORTE)

def desenhar_zonas(frame, verm_px, amar_px):
    ov = frame.copy()
    for a in amar_px:
        cv2.fillPoly(ov, [a.astype(np.int32)], C_AMARELO)
    for a in verm_px:
        cv2.fillPoly(ov, [a.astype(np.int32)], C_VERMELHO)
    cv2.addWeighted(ov, 0.28, frame, 0.72, 0, frame)
    for arrs, cor in ((amar_px, C_AMARELO), (verm_px, C_VERMELHO)):
        for a in arrs:
            cv2.polylines(frame, [a.astype(np.int32)], True, cor, 2, cv2.LINE_AA)


def desenhar_grade(frame, plano, deck_w, passo=2.0):
    """Grade de 2 m projetada no chao para validar visualmente a homografia."""
    minx, miny, maxx, maxy = deck_w.bounds
    minx, maxx = max(minx, -50.0), min(maxx, 50.0)
    miny, maxy = max(miny, -50.0), min(maxy, 50.0)
    if maxx <= minx or maxy <= miny:
        return
    ov = frame.copy()
    segs = [LineString([(x, miny), (x, maxy)]) for x in np.arange(math.floor(minx / passo) * passo, maxx + passo, passo)]
    segs += [LineString([(minx, y), (maxx, y)]) for y in np.arange(math.floor(miny / passo) * passo, maxy + passo, passo)]
    for ln in segs:
        for seg in linhas(ln.intersection(deck_w)):
            pts = [plano.pixel(x, y) for x, y in seg.coords]
            if len(pts) >= 2:
                cv2.line(ov, (int(pts[0][0]), int(pts[0][1])), (int(pts[-1][0]), int(pts[-1][1])),
                         (255, 255, 255), 1, cv2.LINE_AA)
    cv2.addWeighted(ov, 0.45, frame, 0.55, 0, frame)


def desenhar_pessoa(frame, p, nivel, dur, tecnico=True):
    cor = {"red": C_VERMELHO, "yellow": C_AMARELO, "green": C_VERDE, "unknown": C_CINZA}[nivel]
    x1, y1, x2, y2 = map(int, p["bbox"])
    cv2.rectangle(frame, (x1, y1), (x2, y2), cor, 3 if nivel == "red" else 2, cv2.LINE_AA)
    fx, fy = int(p["foot"][0]), int(p["foot"][1])
    cv2.ellipse(frame, (fx, fy), (max(8, (x2 - x1) // 3), 5), 0, 0, 360, cor, 2, cv2.LINE_AA)
    lab = f"ID {p['id']}" if p["id"] >= 0 else "Pessoa s/ ID"
    if nivel == "unknown" and tecnico:
        lab += " | fora da area"
    if nivel == "red":
        lab += f" | {dur:.1f}s"
    texto(frame, lab, (x1, max(15, y1 - 8)), cor, 0.5, 1)
    if nivel == "red":
        frac = min(1.0, dur / T_ALERTA_S)
        cv2.rectangle(frame, (x1, y1 - 6), (x2, y1 - 2), (50, 50, 50), -1)
        cv2.rectangle(frame, (x1, y1 - 6), (x1 + int((x2 - x1) * frac), y1 - 2), C_VERMELHO, -1)


def desenhar_carga_cabo(frame, box, hook, angulo, aprox, trilha, chao_px, tecnico=True, prumo_px=None):
    x1, y1, x2, y2 = map(int, box)
    cx = (x1 + x2) // 2
    if tecnico and len(trilha) > 1:
        cv2.polylines(frame, [np.array(trilha, np.int32)], False, C_LARANJA, 1, cv2.LINE_AA)
    cv2.rectangle(frame, (x1, y1), (x2, y2), C_LARANJA, 2, cv2.LINE_AA)
    texto(frame, "CARGA", (x1, y1 - 8), C_LARANJA, 0.55, 2)
    if not tecnico:
        return
    if chao_px is not None:                                    # prumo ate o ponto do chao sob a carga
        gx, gy = int(chao_px[0]), int(chao_px[1])
        linha_tracejada(frame, (cx, y2), (gx, gy), (230, 230, 230))
        cv2.ellipse(frame, (gx, gy), (14, 6), 0, 0, 360, C_LARANJA, 2, cv2.LINE_AA)
    if hook is not None and not aprox:
        hx, hy = int(hook[0]), int(hook[1])
        linha_tracejada(frame, (hx, hy), (hx, y1), (180, 180, 180))
        cv2.line(frame, (hx, hy), (cx, y1), C_CIANO, 2, cv2.LINE_AA)
        cv2.circle(frame, (hx, hy), 6, C_CIANO, -1, cv2.LINE_AA)
        texto(frame, "GANCHO", (hx + 8, hy - 6), C_CIANO, 0.5, 1)
        if angulo is not None:
            cor = C_VERMELHO if angulo > ANGULO_SWAY_FORTE else C_BRANCO
            texto(frame, f"{angulo:.1f} deg", (hx + 8, hy + 18), cor, 0.5, 1)
    elif aprox:
        texto(frame, "GANCHO FORA - APROXIMADO", (x1, y2 + 18), C_AMARELO, 0.5, 1)
    if prumo_px is not None:
        px, py = int(prumo_px[0]), int(prumo_px[1])
        linha_tracejada(frame, (cx, y2), (px, py), C_CIANO)
        cv2.circle(frame, (px, py), 9, C_VERMELHO, 2, cv2.LINE_AA)
        cv2.circle(frame, (px, py), 3, C_VERDE, -1, cv2.LINE_AA)
        texto(frame, f"PRUMO {px},{py}", (px + 12, py - 10), C_VERDE, 0.5, 2)


def desenhar_hud(frame, estado, cor_estado, info, sinais, fps, gravando, n_alertas, tecnico=True, aviso=None):
    H, W = frame.shape[:2]
    caixa_translucida(frame, (0, 0), (W, 50), alpha=0.65)
    cv2.rectangle(frame, (0, 0), (8, 50), cor_estado, -1)
    texto(frame, estado, (20, 33), cor_estado, 0.8, 2)
    texto(frame, f"FPS {fps:4.1f}", (W - 130, 33), C_VERDE if fps >= 12 else C_VERMELHO, 0.65, 2)
    if aviso:                                              # aviso PERMANENTE (tambem no modo cliente): a zona e aproximada
        caixa_translucida(frame, (0, 50), (W, 78), alpha=0.65)
        texto(frame, aviso, (14, 70), C_LARANJA, 0.5, 1)
    if tecnico:
        if gravando:
            cv2.circle(frame, (W - 160, 25), 8, C_VERMELHO, -1, cv2.LINE_AA)
            texto(frame, "REC", (W - 215, 33), C_VERMELHO, 0.6, 2)
        dy = 28 if aviso else 0                            # desloca o painel para nao cobrir o aviso
        linhas_ = info + [f"Alertas: {n_alertas}"]
        caixa_translucida(frame, (10, 60 + dy), (430, 70 + dy + 22 * len(linhas_)))
        for i, l in enumerate(linhas_):
            texto(frame, l, (18, 82 + dy + 22 * i), C_BRANCO, 0.5, 1)
        y0 = 80 + dy + 22 * len(linhas_)
        caixa_translucida(frame, (10, y0), (430, y0 + 28 + 22 * max(1, len(sinais))))
        texto(frame, "SINAIS DE OPERACAO INSEGURA", (18, y0 + 20), C_BRANCO, 0.45, 1)
        if sinais:
            for i, s in enumerate(sinais):
                texto(frame, "! " + SINAIS_TXT[s], (18, y0 + 42 + 22 * i), C_LARANJA, 0.5, 2)
        else:
            texto(frame, "nenhum", (18, y0 + 42), C_VERDE, 0.5, 1)
    for i, (c, n) in enumerate(((C_VERMELHO, "Zona vermelha (alerta)"), (C_AMARELO, "Zona amarela (aviso / conservadora)"),
                                (C_AZUL, "Conves"))):
        cv2.rectangle(frame, (12, H - 70 + 22 * i), (28, H - 56 + 22 * i), c, -1)
        texto(frame, n, (36, H - 58 + 22 * i), C_BRANCO, 0.45, 1)


