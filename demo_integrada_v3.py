#!/usr/bin/env python3
"""
Hack IA++ - Desafio 06 | Demo integrada v3 (Homografia Planar, Pivo Dinamico & Cooldown)

  - Homografia Planar (4 pontos no chao, retangulo de medidas conhecidas): pixel do chao <-> metros.
  - Prumo: a profundidade da carga fica TRAVADA na linha do chao marcada abaixo dela (icar e vertical),
    so o deslocamento LATERAL da carga/gancho move o pivo. A zona nao "sobe" junto com a carga.
  - Tamanho da carga fixo (o da marcacao) + largura real em metros (nao depende da caixa do rastreador).
  - Cooldown de alertas por ID e filtro de movimento da carga.
  - Escala LOCAL (reta altura_px x y do pe, ajustada com as pessoas) em vez de uma mediana unica.
  - Zona direcional: avanca na direcao do movimento da carga (capsula), disco inteiro atras.

Dependencias:
    pip install ultralytics opencv-contrib-python shapely numpy

Uso:
    python demo_integrada_v3.py --video ine.mp4 --modelo yolo26s.pt --imgsz 640
    python demo_integrada_v3.py --video ine.mp4 --reusar-calib --grade

Alerta: carga SUSPENSA (base acima da linha do prumo) + pessoa com ID na vermelha por T_ALERTA_S; movimento
        so e exigido com --alerta-so-em-movimento. Pe fora da area calibrada = 'nao avaliado' (cinza), nunca verde.

Teclas:  Q sair | ESPACO pausar | R remarcar carga/gancho/prumo | 1/2/3 carga baixa/media/alta
         G liga/desliga GRADE DE 2 m no chao (use para validar a homografia)
Obs.: textos na tela sem acento de proposito (o cv2.putText nao renderiza acentos).
"""
import argparse
import json
import math
import statistics
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np
from shapely.affinity import translate as shp_translate
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from ultralytics import YOLO

import calib_auto


def resolver_dispositivo(pref):
    """Escolhe onde o YOLO roda. pref: 'auto' | 'cuda' | 'cpu' (ou indice/'cuda:N').
    Retorna (device_para_ultralytics, descricao_legivel)."""
    pref = str(pref).strip().lower()
    try:
        import torch
        tem_cuda = torch.cuda.is_available()
        nome = torch.cuda.get_device_name(0) if tem_cuda else None
        torch_cpu_only = torch.version.cuda is None
    except Exception:
        tem_cuda, nome, torch_cpu_only = False, None, True

    if pref == "cpu":
        return "cpu", "CPU (forcado)"
    if tem_cuda:
        dev = "0" if pref in ("auto", "cuda", "gpu") else pref.replace("cuda:", "")
        return dev, f"GPU NVIDIA: {nome}"
    if pref in ("cuda", "gpu") or pref.replace("cuda:", "").isdigit():
        motivo = ("o PyTorch instalado e a versao so-CPU (instale a build CUDA em pytorch.org/get-started/locally)"
                  if torch_cpu_only else "nenhuma GPU NVIDIA/driver detectado")
        print(f"AVISO: GPU pedida, mas {motivo}. Usando CPU.")
    return "cpu", "CPU"

# ======================= PARAMETROS DO PROJETO =======================
ANGULO_MAX_GRAUS = 20.0                 # pior caso assumido de balanco
SIN_MAX = math.sin(math.radians(ANGULO_MAX_GRAUS))
ALTURA_PESSOA_M = 1.75                  # regua humana para escala vertical
MARGEM_AMARELA_M = 2.0                  # margem da zona amarela (metros reais)
RAIO_PESSOA_M = 0.35                    # "pegada" da pessoa no chao
T_ANTECIPA_S = 1.0                      # zona avanca na direcao do movimento: velocidade x este tempo
D_ANTECIPA_MAX_M = 2.0                  # ... limitado a esta distancia (m)
LIM_CHAO_M = 300.0                      # limite de distancia no chao (evita infinitos da homografia)

# Regras temporais de alerta (dwell time, graca, cooldown e movimento)
T_ALERTA_S = 1.0                        # tempo continuo na zona vermelha para disparar
T_GRACA_S = 0.4                         # tolerancia a falhas rapidas de deteccao
T_COOLDOWN_S = 10.0                     # tempo minimo entre alertas para o mesmo ID
VEL_MIN_MOVIMENTO_MS = 0.12             # velocidade minima (m/s) para considerar a carga em movimento

ICADA_LIGA_FRAC = 0.10                  # liga a zona: base da carga acima do prumo (ou deslocada) > 10% da altura dela
ICADA_DESLIGA_FRAC = 0.05               # desliga so abaixo disto (histerese)
CLIP_ANTES_S, CLIP_DEPOIS_S = 3.0, 3.0
TOL_PERDA_CARGA = 8
TOL_PERDA_GANCHO = 4
HOOK_BOX_PX = 28
JANELA_BALANCO_S = 2.0
FATOR_CARGA_ALTURA = {1: 2.0, 2: 4.0, 3: 7.0}   # L ~ fator x altura da carga (so sem gancho)
ANGULO_SWAY_FORTE = 12.0
VEL_SWAY_MS = 1.5
VEL_DESCIDA_RAPIDA_MS = 1.0
DIST_AGLOMERADO_M = 1.5
FONT = cv2.FONT_HERSHEY_SIMPLEX
JANELA = "Hack IA++ - Desafio 06"

# Cores BGR
C_VERDE, C_AMARELO, C_VERMELHO = (80, 200, 80), (0, 220, 255), (40, 40, 240)
C_LARANJA, C_AZUL, C_CIANO, C_BRANCO = (0, 150, 255), (255, 150, 40), (255, 255, 0), (255, 255, 255)
C_CINZA = (150, 150, 150)                # pessoa fora da area calibrada: risco NAO avaliado


# ============================ UTILITARIOS ============================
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


def poligonos(g):
    if g is None or g.is_empty:
        return []
    if isinstance(g, Polygon):
        return [g]
    return [p for p in getattr(g, "geoms", []) if isinstance(p, Polygon) and not p.is_empty]


def linhas(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "LineString":
        return [g]
    return [l for l in getattr(g, "geoms", []) if l.geom_type == "LineString" and not l.is_empty]


def coords_int(arrs):
    return [[[int(x), int(y)] for x, y in a] for a in arrs]


def criar_tracker():
    """CSRT (melhor) > KCF > MIL."""
    legacy = getattr(cv2, "legacy", None)
    for nome in ("TrackerCSRT_create", "TrackerKCF_create"):
        for mod in (cv2, legacy):
            if mod is not None and hasattr(mod, nome):
                return getattr(mod, nome)()
    print("AVISO: CSRT/KCF indisponiveis. Usando MIL.")
    for mod in (cv2, legacy):
        if mod is not None and hasattr(mod, "TrackerMIL_create"):
            return mod.TrackerMIL_create()
    raise SystemExit("Nenhum rastreador OpenCV disponivel. Rode: pip install opencv-contrib-python")


# ====================== HOMOGRAFIA & ESCALA ======================
class PlanoHomografia:
    """Mapeia pixels do chao <-> metros reais via 4 pontos e estima a escala vertical via pessoas."""

    def __init__(self, pts_pixel, largura_m=4.0, comprimento_m=6.0):
        src = np.array(pts_pixel, dtype=np.float32)
        dst = np.array([[0.0, 0.0], [largura_m, 0.0],
                        [largura_m, comprimento_m], [0.0, comprimento_m]], dtype=np.float32)
        self.M = cv2.getPerspectiveTransform(src, dst)       # Pixel -> Metros
        self.M_inv = cv2.getPerspectiveTransform(dst, src)   # Metros -> Pixel
        cxq, cyq = src.mean(axis=0)
        w0 = self.M[2, 0] * cxq + self.M[2, 1] * cyq + self.M[2, 2]
        self.sg = 1.0 if w0 >= 0 else -1.0                   # sinal valido do denominador (lado do chao)
        self.centro_m = (largura_m / 2.0, comprimento_m / 2.0)
        self.amostras_escala = deque(maxlen=150)
        self.amostras_fit = deque(maxlen=300)                # (y do pe, altura em px)
        self.fit, self.n_calls = None, 0

    @staticmethod
    def _aplicar(M, x, y, sg, lim=None):
        w = M[2, 0] * x + M[2, 1] * y + M[2, 2]
        if w * sg < 1e-4:                                    # alem do horizonte: joga para longe
            w = sg * 1e-4
        X = (M[0, 0] * x + M[0, 1] * y + M[0, 2]) / w
        Y = (M[1, 0] * x + M[1, 1] * y + M[1, 2]) / w
        if lim:
            X, Y = max(-lim, min(lim, X)), max(-lim, min(lim, Y))
        return float(X), float(Y)

    def chao(self, px, py):
        """Pixel (px, py) do plano do chao -> (X, Y) em metros."""
        return self._aplicar(self.M, px, py, self.sg, LIM_CHAO_M)

    def pixel(self, X, Y):
        """Coordenada real (X, Y) em metros -> pixel (px, py)."""
        sg = 1.0 if self.M_inv[2, 2] >= 0 else -1.0
        return self._aplicar(self.M_inv, X, Y, sg, 1e6)

    def y_horizonte(self, x):
        """Linha y (pixels) onde a homografia 'explode' (denominador = 0), na coluna x. None se for vertical."""
        if abs(self.M[2, 1]) < 1e-12:
            return None
        return float(-(self.M[2, 0] * x + self.M[2, 2]) / self.M[2, 1])

    def semiplano_valido(self, margem=0.08, L=2000.0):
        """Poligono (metros) do lado do chao que fica ANTES do horizonte da homografia. Tudo que cruza o
        horizonte projeta lixo (faixa gigante); recortamos por aqui. margem = fracao do denominador no centro."""
        a, b, c = self.M_inv[2, 0], self.M_inv[2, 1], self.M_inv[2, 2]
        cx, cy = self.centro_m
        d0 = a * cx + b * cy + c
        s_ = 1.0 if d0 >= 0 else -1.0
        n = np.array([s_ * a, s_ * b])
        nn = float(np.hypot(*n))
        if nn < 1e-12:
            return Polygon([(-L, -L), (L, -L), (L, L), (-L, L)])
        k = margem * abs(d0)
        p0 = n * (k - s_ * c) / (nn * nn)
        u, t = n / nn, np.array([-n[1], n[0]]) / nn
        return Polygon([tuple(p0 + t * L), tuple(p0 - t * L), tuple(p0 - t * L + u * 2 * L), tuple(p0 + t * L + u * 2 * L)])

    def atualizar_escala(self, pessoas):
        """Altura em pixels de pessoas em pe (1,75 m) -> pixels/metro vertical."""
        for p in pessoas:
            if p["h"] > 18 and (p["h"] / max(p["w"], 1)) > 1.7 and p["conf"] >= 0.45:
                self.amostras_escala.append(p["h"] / ALTURA_PESSOA_M)
                self.amostras_fit.append((p["foot"][1], p["h"]))
        self.n_calls += 1
        if self.n_calls % 5 == 0:
            self._ajustar_linha()

    def _ajustar_linha(self):
        """Altura da pessoa em px e proporcional a distancia abaixo do horizonte: h = k*y + b.
        Reta robusta (descarta outliers) -> escala px/m LOCAL, em vez de uma mediana unica para a cena."""
        if len(self.amostras_fit) < 8:
            return
        A = np.array(self.amostras_fit, float)
        y, h = A[:, 0], A[:, 1]
        if np.ptp(y) < 30:                                   # todas na mesma profundidade: nao da para ajustar
            return
        keep = np.ones(len(y), bool)
        for _ in range(3):
            if keep.sum() < 6:
                return
            k, b = np.polyfit(y[keep], h[keep], 1)
            res = np.abs(h - (k * y + b))
            keep = res <= max(4.0, 2.5 * 1.4826 * float(np.median(res[keep])))
        if k > 0:
            self.fit = (float(k), float(b))

    def px_por_metro_em(self, y):
        """Pixels por metro (vertical) na linha y da imagem; cai na mediana global sem ajuste confiavel."""
        base = self.px_por_metro
        if self.fit is None:
            return base
        v = (self.fit[0] * y + self.fit[1]) / ALTURA_PESSOA_M
        return float(min(max(v, 0.25 * base), 4.0 * base))

    @property
    def px_por_metro(self):
        return float(statistics.median(self.amostras_escala)) if len(self.amostras_escala) >= 3 else 45.0

    @property
    def fonte(self):
        if self.fit is not None:
            return "homography_local_scale"
        return "homography_human_scale" if len(self.amostras_escala) >= 3 else "homography_default"


# =========================== CALIBRACAO ===========================
def clicar_pontos(frame, titulo, instrucao, max_pts=None, poligono=False):
    pts = []

    def cb(ev, x, y, *_):
        if ev == cv2.EVENT_LBUTTONDOWN:
            pts.append((x, y))
        elif ev == cv2.EVENT_RBUTTONDOWN and pts:
            pts.pop()

    cv2.namedWindow(titulo, cv2.WINDOW_NORMAL)
    cv2.setMouseCallback(titulo, cb)
    while True:
        vis = frame.copy()
        if len(pts) >= 2:
            cv2.polylines(vis, [np.array(pts, np.int32)], poligono, C_CIANO, 2, cv2.LINE_AA)
        for i, p in enumerate(pts):
            cv2.circle(vis, p, 6, C_AMARELO, -1, cv2.LINE_AA)
            texto(vis, str(i + 1), (p[0] + 8, p[1] - 8), C_AMARELO, 0.6, 2)
        caixa_translucida(vis, (0, 0), (vis.shape[1], 42))
        texto(vis, instrucao, (12, 28), esc=0.55)
        cv2.imshow(titulo, vis)
        k = cv2.waitKey(20) & 0xFF
        if k in (13, 10) or (max_pts and len(pts) >= max_pts):
            break
        if k == 27:
            pts = []
            break
    cv2.destroyWindow(titulo)
    return pts


def marcar_carga_gancho(frame):
    t = "1. CARGA: desenhe a caixa e aperte ENTER"
    cv2.namedWindow(t, cv2.WINDOW_NORMAL)
    roi = cv2.selectROI(t, frame, False, True)
    cv2.destroyWindow(t)
    if roi[2] == 0 or roi[3] == 0:
        raise SystemExit("Carga nao marcada.")
    x, y, w, h = map(int, roi)
    g = clicar_pontos(frame, "2. GANCHO", "GANCHO: clique no centro do gancho (ESC = nao visivel)", max_pts=1)
    pr = clicar_pontos(frame, "3. PRUMO",
                       "PRUMO: clique no ponto do CHAO exatamente ABAIXO da carga (ESC = carga esta no chao)",
                       max_pts=1)
    return [x, y, x + w, y + h], (list(g[0]) if g else None), (list(pr[0]) if pr else None)


def calibrar(frame, largura_cli, auto=None):
    load_bbox, hook, prumo = marcar_carga_gancho(frame)

    if auto:                                  # chao em metros vindo dos marcadores ArUco: sem clicar nos 4 cantos
        ref_quad = [tuple(pt) for pt in auto["ref_quad"]]
        ref_w, ref_h = auto["ref_size_m"]
    else:
        ref_quad = clicar_pontos(
            frame, "4. HOMOGRAFIA (4 CANTOS NO CHAO)",
            "Clique nos 4 cantos de um retangulo conhecido no chao (Horario: Sup-Esq -> Sup-Dir -> Inf-Dir -> Inf-Esq)",
            max_pts=4, poligono=True)
        if len(ref_quad) < 4:
            raise SystemExit("Calibracao cancelada: marque os 4 pontos de referencia no chao.")

        try:
            s_w = input("Largura REAL desse retangulo em metros (lado 1->2) [Enter = 4.0]: ").strip()
            ref_w = float(s_w.replace(",", ".")) if s_w else 4.0
            s_h = input("Comprimento REAL desse retangulo em metros (lado 2->3) [Enter = 6.0]: ").strip()
            ref_h = float(s_h.replace(",", ".")) if s_h else 6.0
        except ValueError:
            ref_w, ref_h = 4.0, 6.0

    deck = clicar_pontos(frame, "5. AREA DO CONVES / PISO",
                         "Clique nos limites da area de circulacao | ENTER fecha | ESC = tela toda",
                         poligono=True)
    h, w = frame.shape[:2]
    if len(deck) < 3:
        deck = [(0, 0), (w, 0), (w, h), (0, h)]

    largura = largura_cli
    if largura is None:
        try:
            s = input("Largura REAL da carga em metros [Enter = 1.5]: ").strip()
            largura = float(s.replace(",", ".")) if s else 1.5
        except ValueError:
            largura = 1.5

    return {"calibration": {
        "load_bbox": load_bbox,
        "hook_point": hook,
        "plumb_point": prumo,
        "ref_quad": [list(p) for p in ref_quad],
        "ref_size_m": [ref_w, ref_h],
        "deck_polygon": [list(p) for p in deck],
        "load_width_m": largura}}


# ============================ RASTREADOR ============================
class Alvo:
    """Rastreador CSRT com suavizacao, tamanho fixo e validacao de escala."""

    def __init__(self, alpha=0.6):
        self.tracker, self.box, self.ref_wh, self.perdido, self.alpha = None, None, None, 0, alpha

    def iniciar(self, frame, xyxy):
        x1, y1, x2, y2 = xyxy
        self.tracker = criar_tracker()
        self.tracker.init(frame, (int(x1), int(y1), int(x2 - x1), int(y2 - y1)))
        self.box = np.array([x1, y1, x2, y2], float)
        self.ref_wh = (x2 - x1, y2 - y1)
        self.perdido = 0

    def atualizar(self, frame):
        if self.tracker is None:
            return False
        ok, b = self.tracker.update(frame)
        if ok:
            x, y, w, h = b
            H, W = frame.shape[:2]
            ok = (0.6 * self.ref_wh[0] <= w <= 1.6 * self.ref_wh[0]
                  and 0.6 * self.ref_wh[1] <= h <= 1.6 * self.ref_wh[1]
                  and 0 <= x + w / 2 < W and 0 <= y + h / 2 < H)
        if ok:
            # so o CENTRO vem do rastreador; o tamanho e o da marcacao (CSRT incha/encolhe e deriva)
            rw, rh = self.ref_wh
            ccx, ccy = x + w / 2, y + h / 2
            novo = np.array([ccx - rw / 2, ccy - rh / 2, ccx + rw / 2, ccy + rh / 2], float)
            self.box = self.alpha * novo + (1 - self.alpha) * self.box
            self.perdido = 0
        else:
            self.perdido += 1
        return ok


# ============================== PESSOAS ==============================
def detectar_pessoas(model, frame, rect, args):
    rx1, ry1, rx2, ry2 = rect
    res = model.track(frame[ry1:ry2, rx1:rx2], persist=True, classes=[0], imgsz=args.imgsz,
                      conf=args.conf, verbose=False, tracker="bytetrack.yaml",
                      device=args.device, half=args.half)[0]
    pessoas = []
    if res.boxes is None or len(res.boxes) == 0:
        return pessoas
    xyxy = res.boxes.xyxy.cpu().numpy()
    ids = res.boxes.id.int().cpu().tolist() if res.boxes.id is not None else [-1] * len(xyxy)
    confs = res.boxes.conf.cpu().tolist()
    for b, pid, c in zip(xyxy, ids, confs):
        x1, y1, x2, y2 = b[0] + rx1, b[1] + ry1, b[2] + rx1, b[3] + ry1
        w, h = x2 - x1, y2 - y1
        if h < 16 or (h / max(w, 1e-5)) < 1.15:
            continue
        pessoas.append({"id": pid, "bbox": [x1, y1, x2, y2], "w": w, "h": h,
                        "foot": ((x1 + x2) / 2.0, y2), "conf": c, "ground": None})
    return pessoas


# ================================ ZONAS ================================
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


# ============================== EVIDENCIA ==============================
class GestorEvidencias:
    def __init__(self, fps, tam, pasta):
        self.fps, self.tam, self.pasta = fps, tam, Path(pasta)
        self.buf = deque(maxlen=max(1, int(CLIP_ANTES_S * fps)))
        self.writer, self.restante, self.atual, self.alertas, self.exp = None, 0, None, [], {}
        self.n_clipes = 0

    @property
    def gravando(self):
        return self.writer is not None

    def exposicao(self, t, ids_vermelho, ids_fora=(), liberada=True):
        """ids_vermelho: pessoas COM ID na zona vermelha. ids_fora: pessoas com ID detectadas FORA dela
        (saiu da zona: reinicia a contagem). Pessoa nao detectada no quadro so segue pela graca."""
        ativos, novos, dur = set(), [], {}
        for pid in ids_fora:
            self.exp.pop(pid, None)
        if not liberada:
            self.exp.clear()
            return ativos, novos, dur
        for pid in ids_vermelho:
            e = self.exp.setdefault(pid, {"ini": t, "ult": t, "ultimo_alerta": -999.0})
            if t - e["ult"] > T_GRACA_S:
                e["ini"] = t
            e["ult"] = t
            dur[pid] = t - e["ini"]
            if dur[pid] >= T_ALERTA_S:
                ativos.add(pid)
                if (t - e["ultimo_alerta"]) >= T_COOLDOWN_S:
                    e["ultimo_alerta"] = t
                    novos.append(pid)
        return ativos, novos, dur

    def disparar(self, alerta):
        if self.writer is not None:
            self.atual["person_ids"] = sorted(set(self.atual["person_ids"]) | set(alerta["person_ids"]))
            self.restante = int(CLIP_DEPOIS_S * self.fps)
            alerta["clip"] = self.atual["clip"]           # evento proprio, no mesmo clipe
            self.alertas.append(alerta)
            return
        self.n_clipes += 1
        nome = f"alerta_{self.n_clipes:02d}_t{alerta['timestamp_ms'] / 1000:.1f}s.mp4"
        self.writer = cv2.VideoWriter(str(self.pasta / nome), cv2.VideoWriter_fourcc(*"mp4v"), self.fps, self.tam)
        for f in self.buf:
            self.writer.write(f)
        self.buf.clear()
        self.restante = int(CLIP_DEPOIS_S * self.fps)
        alerta["clip"] = str(self.pasta / nome)
        self.atual = alerta
        self.alertas.append(alerta)

    def push(self, frame):
        if self.writer is None:
            self.buf.append(frame.copy())
            return
        self.writer.write(frame)
        self.restante -= 1
        if self.restante <= 0:
            self.fechar()

    def fechar(self):
        if self.writer is not None:
            self.writer.release()
        self.writer, self.atual = None, None


# ============================== DESENHO ==============================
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


def desenhar_carga_cabo(frame, box, hook, angulo, aprox, trilha, chao_px, tecnico=True):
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


def desenhar_hud(frame, estado, cor_estado, info, sinais, fps, gravando, n_alertas, tecnico=True):
    H, W = frame.shape[:2]
    caixa_translucida(frame, (0, 0), (W, 50), alpha=0.65)
    cv2.rectangle(frame, (0, 0), (8, 50), cor_estado, -1)
    texto(frame, estado, (20, 33), cor_estado, 0.8, 2)
    texto(frame, f"FPS {fps:4.1f}", (W - 130, 33), C_VERDE if fps >= 12 else C_VERMELHO, 0.65, 2)
    if tecnico:
        if gravando:
            cv2.circle(frame, (W - 160, 25), 8, C_VERMELHO, -1, cv2.LINE_AA)
            texto(frame, "REC", (W - 215, 33), C_VERMELHO, 0.6, 2)
        linhas_ = info + [f"Alertas: {n_alertas}"]
        caixa_translucida(frame, (10, 60), (430, 70 + 22 * len(linhas_)))
        for i, l in enumerate(linhas_):
            texto(frame, l, (18, 82 + 22 * i), C_BRANCO, 0.5, 1)
        y0 = 80 + 22 * len(linhas_)
        caixa_translucida(frame, (10, y0), (430, y0 + 28 + 22 * max(1, len(sinais))))
        texto(frame, "SINAIS DE OPERACAO INSEGURA", (18, y0 + 20), C_BRANCO, 0.45, 1)
        if sinais:
            for i, s in enumerate(sinais):
                texto(frame, "! " + SINAIS_TXT[s], (18, y0 + 42 + 22 * i), C_LARANJA, 0.5, 2)
        else:
            texto(frame, "nenhum", (18, y0 + 42), C_VERDE, 0.5, 1)
    for i, (c, n) in enumerate(((C_VERMELHO, "Zona vermelha (alerta)"), (C_AMARELO, "Zona amarela (aviso)"),
                                (C_AZUL, "Conves"))):
        cv2.rectangle(frame, (12, H - 70 + 22 * i), (28, H - 56 + 22 * i), c, -1)
        texto(frame, n, (36, H - 58 + 22 * i), C_BRANCO, 0.45, 1)


# ================================ MAIN ================================
def parse():
    ap = argparse.ArgumentParser()
    ap.add_argument("--video", default="ine.mp4")
    ap.add_argument("--modelo", default="yolo26x.pt")
    ap.add_argument("--imgsz", type=int, default=928)
    ap.add_argument("--conf", type=float, default=0.20)
    ap.add_argument("--device", default="auto",
                    help="auto (usa GPU NVIDIA se houver) | cuda | cpu | indice da GPU")
    ap.add_argument("--pular", type=int, default=2, help="detectar pessoas a cada N quadros")
    ap.add_argument("--saida", default="saida")
    ap.add_argument("--reusar-calib", action="store_true")
    ap.add_argument("--ja-icada", action="store_true", help="assume carga ja icada")
    ap.add_argument("--dump", action="store_true", help="grava frames.jsonl (contrato de dados)")
    ap.add_argument("--largura-carga", type=float, default=None, help="largura real da carga em metros")
    ap.add_argument("--alerta-so-em-movimento", action="store_true",
                    help="so alerta com a carga em movimento (padrao: carga suspensa parada tambem alerta)")
    ap.add_argument("--cliente", action="store_true", help="inicia no modo cliente (sem informacoes tecnicas)")
    ap.add_argument("--grade", action="store_true", help="mostra grade de 2 m no chao (validacao)")
    ap.add_argument("--calib-auto", action="store_true",
                    help="chao em metros pelos 4 marcadores ArUco (ids 0-3, ver gerar_marcadores.py), sem clicar nos 4 cantos")
    ap.add_argument("--aruco-larg", type=float, default=4.0,
                    help="largura TOTAL (m) do retangulo, de borda externa a borda externa dos marcadores 0->1")
    ap.add_argument("--aruco-comp", type=float, default=6.0,
                    help="comprimento TOTAL (m), de borda externa a borda externa dos marcadores 1->2")
    ap.add_argument("--aruco-lado", type=float, default=0.15, help="lado do quadrado preto impresso (m), MEDIDO com regua")
    ap.add_argument("--lente", default=None,
                    help="'geocalib' (estima FOV/distorcao de 1 quadro) ou lente.json (calibrar_lente.py): corrige a distorcao")
    return ap.parse_args()


def main():
    args = parse()
    out = Path(args.saida)
    (out / "clipes").mkdir(parents=True, exist_ok=True)
    cap = cv2.VideoCapture(args.video)
    ok, first = cap.read()
    if not ok:
        raise SystemExit(f"ERRO: nao consegui abrir '{args.video}'.")
    H, W = first.shape[:2]
    fps_video = cap.get(cv2.CAP_PROP_FPS) or 30.0

    # ---- calibracao ----
    lente = None
    calib_path = out / f"{Path(args.video).stem}_calib.json"
    if args.reusar_calib and calib_path.exists():
        calib = json.loads(calib_path.read_text())
        if "ref_quad" not in calib["calibration"]:
            raise SystemExit("Calibracao antiga (sem homografia). Rode sem --reusar-calib.")
        if calib.get("lente"):                                   # a lente foi calibrada junto: reaplica sem GeoCalib/torch
            lente = calib_auto.Lente.de_dict(calib["lente"]).ajustar_para(W, H)
            first = lente.aplicar(first)
            print("[lente] correcao de distorcao reaplicada da calibracao salva")
    else:
        info_lente, auto = {}, None
        if args.lente:
            lente, info_lente = calib_auto.preparar_lente(args.lente, first)
            first = lente.aplicar(first)
            extra = f" | FOV horizontal {info_lente['hfov_graus']:.0f} graus" if "hfov_graus" in info_lente else ""
            print(f"[lente] {info_lente.get('fonte')}: distorcao k1={lente.dist[0]:+.3f}{extra}")
        if args.calib_auto:
            auto = calib_auto.calibrar_aruco(
                first, args.aruco_larg, args.aruco_comp, args.aruco_lado,
                K=lente.K if lente else None, gravidade=info_lente.get("gravidade"),
                debug_path=out / "aruco_check.jpg")
            print(f"[aruco] {auto['n_marcadores']}/4 marcadores | erro de ajuste {auto['erro_rms_cm']:.1f} cm (rms), "
                  f"{auto['erro_max_cm']:.1f} cm (max) | confira {out / 'aruco_check.jpg'} e aperte G para ver a grade")
            if "desvio_chao_vs_gravidade_graus" in auto:
                print(f"[aruco] chao do ArUco vs gravidade do GeoCalib: {auto['desvio_chao_vs_gravidade_graus']:.1f} graus de diferenca")
        calib = calibrar(first, args.largura_carga, auto)
        calib["video"] = Path(args.video).name
        if lente:
            calib["lente"] = lente.para_dict()
        if auto:
            calib["aruco"] = {k: auto[k] for k in ("n_marcadores", "erro_rms_cm", "erro_max_cm")}
        calib_path.write_text(json.dumps(calib, indent=2))
    c = calib["calibration"]
    _bb = c["load_bbox"]
    prumo_chk = c.get("plumb_point") or [(_bb[0] + _bb[2]) / 2.0, float(_bb[3])]
    largura_m = args.largura_carga or c.get("load_width_m") or 1.5

    q = c["ref_quad"]
    cr = [(q[(i + 1) % 4][0] - q[i][0]) * (q[(i + 2) % 4][1] - q[(i + 1) % 4][1])
          - (q[(i + 1) % 4][1] - q[i][1]) * (q[(i + 2) % 4][0] - q[(i + 1) % 4][0]) for i in range(4)]
    if not (all(v > 0 for v in cr) or all(v < 0 for v in cr)):
        raise SystemExit("Os 4 cantos do chao estao CRUZADOS (ordem errada). Clique em sequencia ao redor do "
                         "retangulo: Sup-Esq -> Sup-Dir -> Inf-Dir -> Inf-Esq. Rode de novo sem --reusar-calib.")
    plano = PlanoHomografia(c["ref_quad"], *c["ref_size_m"])
    deck_px = Polygon(c["deck_polygon"]).buffer(0)
    deck_w = Polygon([plano.chao(x, y) for x, y in c["deck_polygon"]]).buffer(0)     # conves em metros
    if deck_w.is_empty:
        raise SystemExit("Poligono do conves invalido apos a homografia. Refaca a calibracao.")
    deck_w = deck_w.intersection(plano.semiplano_valido()).buffer(0)         # nunca alem do horizonte
    if deck_w.is_empty:
        raise SystemExit("Conves fica todo alem do horizonte da homografia. Refaca os 4 cantos do chao.")
    yh = plano.y_horizonte(W / 2.0)
    print(f"[calibracao] horizonte da homografia em y={yh:.0f}px (imagem {H}px); prumo y={prumo_chk[1]:.0f}px; "
          f"conves y de {min(p[1] for p in c['deck_polygon']):.0f} a {max(p[1] for p in c['deck_polygon']):.0f}")
    if yh is not None and yh > min(prumo_chk[1], min(p[1] for p in c["deck_polygon"])) - 0.1 * H:
        print("[calibracao] ATENCAO: horizonte muito perto da carga/conves -> zonas distorcidas. Marque os 4 cantos "
              "num retangulo MAIOR, em torno da area da carga, e confira as medidas reais (largura x comprimento).")
    deck_ok = deck_w.buffer(0.5)                    # area de piso confiavel (pe fora dela = nao avaliado)
    minx, miny, maxx, maxy = deck_px.bounds
    rect = (max(0, int(minx)), max(0, int(miny)), min(W, int(maxx)), min(H, int(maxy)))

    # ---- carga, gancho, prumo ----
    carga, gancho = Alvo(alpha=0.6), Alvo(alpha=0.7)
    carga.iniciar(first, c["load_bbox"])
    if c.get("hook_point"):
        hx0, hy0 = c["hook_point"]
        gancho.iniciar(first, [hx0 - HOOK_BOX_PX / 2, hy0 - HOOK_BOX_PX / 2,
                               hx0 + HOOK_BOX_PX / 2, hy0 + HOOK_BOX_PX / 2])
    cap.set(cv2.CAP_PROP_POS_FRAMES, 0)

    bb0 = c["load_bbox"]
    c0 = ((bb0[0] + bb0[2]) / 2.0, (bb0[1] + bb0[3]) / 2.0)
    tem_prumo = bool(c.get("plumb_point"))                       # sem clique: so da p/ detectar por deslocamento
    prumo_px = c.get("plumb_point") or [c0[0], float(bb0[3])]   # sem clique: carga apoiada no chao

    def no_chao(px):
        """Posicao no chao (m) de um ponto a x=px: linha do prumo (profundidade travada) + deslocamento lateral."""
        return plano.chao(prumo_px[0] + (px - c0[0]), prumo_px[1])

    args.device, desc_dev = resolver_dispositivo(args.device)
    args.half = args.device != "cpu"                 # FP16 so na GPU: ~2x mais rapido
    print(f"[processamento] {desc_dev}" + (" | FP16" if args.half else ""))
    model = YOLO(args.modelo)
    if args.half:                                    # aquecimento: a 1a inferencia na GPU e lenta
        model.predict(np.zeros((args.imgsz, args.imgsz, 3), np.uint8), imgsz=args.imgsz,
                      device=args.device, half=True, verbose=False)
    gestor = GestorEvidencias(fps_video, (W, H), out / "clipes")
    dump = open(out / "frames.jsonl", "w") if args.dump else None

    icada = args.ja_icada
    hist = deque()
    off_cabo = None                                 # (dx, dy) px da carga em relacao ao gancho (quadros bons)
    trilha = deque(maxlen=int(fps_video * 2))
    L_ema, R_atual = None, 0.0                      # metros
    vel_g = (0.0, 0.0)                              # velocidade da carga no chao (m/s), suavizada
    fator_carga = 2
    mostrar_grade = args.grade
    pessoas, frame_id = [], 0
    fps_ema, t_prev = fps_video, time.time()
    m = {"frames": 0, "indeterminado": 0, "aproximado": 0, "com_gancho": 0, "angulos": [], "fps": []}

    cv2.namedWindow(JANELA, cv2.WINDOW_NORMAL | cv2.WINDOW_KEEPRATIO)
    tecnico, tela_cheia = not args.cliente, False
    print("Rodando. Q sai | ESPACO pausa | R remarca | 1/2/3 altura da carga | G grade 2 m | H oculta/mostra info tecnica | F tela cheia")

    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            if lente is not None:
                frame = lente.aplicar(frame)
            t = frame_id / fps_video

            carga.atualizar(frame)
            gancho.atualizar(frame)
            carga_ok = carga.tracker is not None and carga.perdido <= TOL_PERDA_CARGA
            gancho_ok = gancho.tracker is not None and gancho.perdido <= TOL_PERDA_GANCHO

            # ---- coerencia fisica: a carga pende ABAIXO do gancho, com no maximo ~35 graus ----
            if carga_ok and gancho_ok:
                hb, lb = gancho.box, carga.box
                dxc = (lb[0] + lb[2]) / 2 - (hb[0] + hb[2]) / 2
                dyc = (lb[1] + lb[3]) / 2 - (hb[1] + hb[3]) / 2
                if dyc > 0.5 * carga.ref_wh[1] and abs(dxc) <= 0.7 * dyc:
                    if abs(dxc) <= 0.4 * dyc:                        # quadro bom: aprende o deslocamento
                        off_cabo = (dxc, dyc) if off_cabo is None else (0.8 * off_cabo[0] + 0.2 * dxc,
                                                                        0.8 * off_cabo[1] + 0.2 * dyc)
                elif off_cabo is not None:                           # rastreador derivou: reancora no cabo
                    rw, rh = carga.ref_wh
                    ncx, ncy = (hb[0] + hb[2]) / 2 + off_cabo[0], (hb[1] + hb[3]) / 2 + off_cabo[1]
                    carga.iniciar(frame, [ncx - rw / 2, ncy - rh / 2, ncx + rw / 2, ncy + rh / 2])
                    hist.clear()
                    trilha.clear()

            if frame_id % max(1, args.pular) == 0:
                pessoas = detectar_pessoas(model, frame, rect, args)
                plano.atualizar_escala(pessoas)
            px_m = plano.px_por_metro_em(prumo_px[1])      # escala LOCAL na linha do chao da carga
            m_px = 1.0 / px_m

            estado, cor_estado, status, nivel_geral = "MONITORANDO", C_VERDE, "monitoring", "green"
            info, sinais, vermelha, amarela = [], [], Polygon(), Polygon()
            verm_px, amar_px = [], []
            ids_vermelho, niveis, ativos, dur = [], {}, set(), {}
            nao_avaliados = []
            angulo, aprox, vel = None, False, (0.0, 0.0)
            risk_assessment, esc_px = "homography_2d", ALTURA_PESSOA_M * px_m

            if carga_ok:
                bx1, by1, bx2, by2 = carga.box
                lw, lh = bx2 - bx1, by2 - by1
                cx, cy = (bx1 + bx2) / 2.0, (by1 + by2) / 2.0
                hist.append((t, cx, cy))
                trilha.append((int(cx), int(cy)))
                while hist and t - hist[0][0] > JANELA_BALANCO_S:
                    hist.popleft()

                ref = next((h for h in hist if t - h[0] <= 0.5), hist[0])
                if t - ref[0] > 1e-3:
                    vel = ((cx - ref[1]) / (t - ref[0]), (cy - ref[2]) / (t - ref[0]))
                vel_ms = (vel[0] * m_px, vel[1] * m_px)

                # carga SUSPENSA:
                #  - com prumo clicado: base da caixa acima da linha do chao sob ela (histerese; apoiar desliga)
                #  - sem prumo (ESC): a elevacao nao existe como medida -> liga ao deslocar >25% da altura (trava)
                elev = prumo_px[1] - by2
                desloc = math.hypot(cx - c0[0], cy - c0[1])
                if args.ja_icada:
                    icada = True
                elif tem_prumo:
                    if not icada and (elev > ICADA_LIGA_FRAC * lh or desloc > 0.60 * lh):
                        icada = True
                    elif icada and elev < ICADA_DESLIGA_FRAC * lh and desloc < 0.30 * lh:
                        icada = False
                elif not icada and desloc > ICADA_LIGA_FRAC * lh:
                    icada = True

                # ---- pivo e carga no chao (metros, via homografia) ----
                load_g = no_chao(cx)
                ref_dt = t - ref[0]
                if ref_dt > 1e-3:
                    g_ref = no_chao(ref[1])
                    vg = ((load_g[0] - g_ref[0]) / ref_dt, (load_g[1] - g_ref[1]) / ref_dt)
                    vel_g = (0.7 * vel_g[0] + 0.3 * vg[0], 0.7 * vel_g[1] + 0.3 * vg[1])
                carga_movendo = (math.hypot(*vel_g) > VEL_MIN_MOVIMENTO_MS                # lateral, no chao
                                 or abs(vel_ms[1]) > VEL_MIN_MOVIMENTO_MS)                # subida/descida (vertical)
                pivo, hook_pt, com_gancho = load_g, None, False
                if gancho_ok:
                    gb = gancho.box
                    hook_pt = ((gb[0] + gb[2]) / 2.0, (gb[1] + gb[3]) / 2.0)
                    L_px = by1 - hook_pt[1]
                    com_gancho = L_px > 5
                if com_gancho:
                    L = max(0.5, L_px * m_px)                        # cabo em metros (escala humana)
                    L_ema = L if L_ema is None else 0.8 * L_ema + 0.2 * L
                    angulo = math.degrees(math.atan2(abs(cx - hook_pt[0]), L_px))
                    pivo = no_chao(hook_pt[0])                       # pendulo gira em torno do gancho
                    m["com_gancho"] += 1
                    m["angulos"].append(angulo)
                    R_alvo = L_ema * SIN_MAX
                else:
                    aprox = True
                    L_fb = L_ema if L_ema is not None else FATOR_CARGA_ALTURA[fator_carga] * max(lh * m_px, 0.5)
                    xs = [h[1] for h in hist]
                    R_obs = (max(xs) - min(xs)) / 2 * m_px if len(xs) > 3 else 0.0
                    R_alvo = max(L_fb * SIN_MAX, R_obs)
                R_atual = R_alvo if R_alvo > R_atual else 0.9 * R_atual + 0.1 * R_alvo

                meia_carga = 0.5 * math.hypot(largura_m, largura_m)
                chao_px = plano.pixel(*load_g)

                if icada:
                    vermelha, amarela = calcular_zonas(deck_w, pivo, load_g, R_atual, meia_carga, vel_g)
                    verm_px, amar_px = projetar(plano, vermelha), projetar(plano, amarela)
                    for p in pessoas:
                        niveis[id(p)] = nivel_pessoa(plano, p, vermelha, amarela, deck_ok)
                    ids_vermelho = [p["id"] for p in pessoas if niveis[id(p)] == "red"]
                    nao_avaliados = [p["id"] for p in pessoas if niveis[id(p)] == "unknown"]
                    ids_timer = [i for i in ids_vermelho if i >= 0]          # sem ID nao ha contagem individual
                    ids_fora = [p["id"] for p in pessoas if p["id"] >= 0 and niveis[id(p)] != "red"]
                    ativos, novos, dur = gestor.exposicao(
                        t, ids_timer, ids_fora, liberada=(carga_movendo or not args.alerta_so_em_movimento))
                    em_zona = [p for p in pessoas if niveis[id(p)] in ("red", "yellow")]
                    sinais = calcular_sinais(angulo, vel_ms, em_zona)

                    if any(v == "yellow" for v in niveis.values()):
                        estado, cor_estado, nivel_geral = "AVISO: PESSOA NA ZONA AMARELA", C_AMARELO, "yellow"
                    if ids_vermelho:
                        estado, cor_estado, nivel_geral = "PESSOA NA ZONA VERMELHA", C_VERMELHO, "red"
                    if ativos:
                        estado, cor_estado, status = "ALERTA CRITICO: PESSOA NA ZONA VERMELHA!", C_VERMELHO, "intrusion_detected"
                    if novos:
                        gestor.disparar({
                            "frame_id": frame_id, "timestamp_ms": int(t * 1000), "person_ids": sorted(novos),
                            "level": "red", "assessment": risk_assessment, "approximate": aprox,
                            "scale": {"person_height_px": round(esc_px, 1), "source": plano.fonte},
                            "swing_radius_m": round(R_atual, 2), "load_moving": bool(carga_movendo),
                            "unassessed_people": len(nao_avaliados), "signals": sinais})
                        (out / "alertas.json").write_text(json.dumps(gestor.alertas, indent=2))
                else:
                    estado, cor_estado = ("AGUARDANDO ICAMENTO (carga apoiada)" if tem_prumo
                                      else "AGUARDANDO MOVIMENTO (sem prumo: mexa a carga ou use --ja-icada)"), C_AZUL

                # ---- desenho ----
                cv2.polylines(frame, [np.array(c["deck_polygon"], np.int32)], True, C_AZUL, 2, cv2.LINE_AA)
                if mostrar_grade:
                    desenhar_grade(frame, plano, deck_w)
                if icada:
                    desenhar_zonas(frame, verm_px, amar_px)
                desenhar_carga_cabo(frame, carga.box, hook_pt if com_gancho else None, angulo, aprox,
                                    list(trilha), chao_px, tecnico)
                for p in pessoas:
                    desenhar_pessoa(frame, p, niveis.get(id(p), "green"), dur.get(p["id"], 0.0), tecnico)

                info = [f"Carga: {'SUSPENSA' if icada else 'APOIADA'} | gancho: {'ok' if com_gancho else 'FORA/aprox.'}"
                        f" | elev {elev / max(lh, 1):+.2f}h desl {desloc / max(lh, 1):.2f}h"
                        f"{'' if tem_prumo else ' (sem prumo)'}",
                        f"Cabo L: {L_ema:.1f} m | raio de balanco R: {R_atual:.1f} m" if L_ema is not None
                        else f"Cabo L: n/d | raio de balanco R: {R_atual:.1f} m (aprox.)",
                        f"Angulo observado: {angulo:.1f} deg (max {ANGULO_MAX_GRAUS:.0f})" if angulo is not None
                        else "Angulo observado: n/d (aproximado)",
                        f"Escala local: {px_m:.1f} px/m [{plano.fonte}] | largura carga: {largura_m:.1f} m",
                        f"Pessoas: {len(pessoas)} | fator carga: {'baixa media alta'.split()[fator_carga - 1]}"]
                n_sem_id = sum(1 for p in pessoas if p["id"] < 0)
                if nao_avaliados:
                    info.append(f"Fora da area calibrada: {len(nao_avaliados)} (risco NAO avaliado)")
                if n_sem_id:
                    info.append(f"Pessoas sem ID: {n_sem_id} (sem contagem de tempo)")
                if aprox:
                    m["aproximado"] += 1
            else:
                status, nivel_geral, risk_assessment = "indeterminate", "none", "unavailable"
                estado, cor_estado = "INDETERMINADO: CARGA PERDIDA (aperte R p/ remarcar)", C_LARANJA
                m["indeterminado"] += 1
                cv2.polylines(frame, [np.array(c["deck_polygon"], np.int32)], True, C_AZUL, 2, cv2.LINE_AA)
                if mostrar_grade:
                    desenhar_grade(frame, plano, deck_w)
                for p in pessoas:
                    desenhar_pessoa(frame, p, "green", 0.0, tecnico)
                info = ["Carga: PERDIDA", f"Pessoas: {len(pessoas)}"]

            now = time.time()
            fps_ema = 0.9 * fps_ema + 0.1 / max(now - t_prev, 1e-6)
            t_prev = now
            m["fps"].append(fps_ema)
            if ativos and (frame_id // 6) % 2 == 0:
                cv2.rectangle(frame, (0, 0), (W - 1, H - 1), C_VERMELHO, 10)
            est_h, cor_h = estado, cor_estado
            if not tecnico:                                  # texto limpo para o cliente
                if estado.startswith("AGUARDANDO"):
                    est_h, cor_h = "MONITORANDO", C_VERDE
                elif estado.startswith("INDETERMINADO"):
                    est_h = "NAO CONSIGO AVALIAR"
            desenhar_hud(frame, est_h, cor_h, info, sinais, fps_ema, gestor.gravando, len(gestor.alertas), tecnico)

            gestor.push(frame)
            if dump:
                hp = None
                if gancho.box is not None:
                    hp = [int((gancho.box[0] + gancho.box[2]) / 2), int((gancho.box[1] + gancho.box[3]) / 2)]
                dump.write(json.dumps({
                    "frame_id": frame_id, "timestamp_ms": int(t * 1000),
                    "vision": {
                        "load": {"bbox": [int(v) for v in carga.box], "status": "tracking" if carga_ok else "lost",
                                 "velocity_px_s": [round(v, 1) for v in vel]},
                        "hook": {"point": hp, "status": "tracking" if gancho_ok else "lost"},
                        "people": [{"id": p["id"], "bbox": [int(v) for v in p["bbox"]],
                                    "foot_point": [int(p["foot"][0]), int(p["foot"][1])]} for p in pessoas]},
                    "risk": {
                        "scale": {"person_height_px": round(esc_px, 1), "source": plano.fonte},
                        "zones": [{"level": "red", "polygon": coords_int(verm_px)},
                                  {"level": "yellow", "polygon": coords_int(amar_px)}],
                        "risk": {"status": status, "level": nivel_geral, "person_ids": sorted(ativos),
                                 "assessment": risk_assessment},
                        "signals": sinais, "unassessed_person_ids": nao_avaliados}}) + "\n")
            m["frames"] += 1

            cv2.imshow(JANELA, frame)
            k = cv2.waitKey(1) & 0xFF
            if k == ord("q"):
                break
            if k == ord(" "):
                while cv2.waitKey(50) & 0xFF not in (ord(" "), ord("q")):
                    pass
            if k in (ord("1"), ord("2"), ord("3")):
                fator_carga = int(chr(k))
            if k == ord("g"):
                mostrar_grade = not mostrar_grade
            if k == ord("h"):
                tecnico = not tecnico
            if k == ord("f"):
                tela_cheia = not tela_cheia
                cv2.setWindowProperty(JANELA, cv2.WND_PROP_FULLSCREEN,
                                      cv2.WINDOW_FULLSCREEN if tela_cheia else cv2.WINDOW_NORMAL)
            if k == ord("r"):
                bb, hk, pp = marcar_carga_gancho(frame)
                carga.iniciar(frame, bb)
                if hk:
                    gancho.iniciar(frame, [hk[0] - HOOK_BOX_PX / 2, hk[1] - HOOK_BOX_PX / 2,
                                           hk[0] + HOOK_BOX_PX / 2, hk[1] + HOOK_BOX_PX / 2])
                c0 = ((bb[0] + bb[2]) / 2.0, (bb[1] + bb[3]) / 2.0)
                tem_prumo = bool(pp)
                prumo_px = pp or [c0[0], float(bb[3])]
                hist.clear()
                trilha.clear()
                L_ema = None
                off_cabo = None
                vel_g = (0.0, 0.0)
                if not hk:                                   # sem gancho novo: descarta o rastreador antigo
                    gancho.tracker, gancho.box = None, None
                icada = args.ja_icada
                R_atual = 0.0
                gestor.exp.clear()
            frame_id += 1
    finally:
        gestor.fechar()
        cap.release()
        if dump:
            dump.close()
        cv2.destroyAllWindows()
        (out / "alertas.json").write_text(json.dumps(gestor.alertas, indent=2))
        n = max(1, m["frames"])
        ang = m["angulos"]
        resumo = {
            "video": Path(args.video).name, "frames": m["frames"], "alertas_criticos": len(gestor.alertas),
            "fps_medio": round(statistics.mean(m["fps"]), 1) if m["fps"] else None,
            "pct_indeterminado": round(100 * m["indeterminado"] / n, 1),
            "pct_aproximado": round(100 * m["aproximado"] / n, 1),
            "angulo_max_observado_deg": round(max(ang), 1) if ang else None,
            "cobertura_balanco_pct": round(100 * sum(a <= ANGULO_MAX_GRAUS for a in ang) / len(ang), 1) if ang else None,
            "escala_px_por_m": round(plano.px_por_metro_em(prumo_px[1]), 1), "escala_fonte": plano.fonte,
            "modelo": args.modelo, "imgsz": args.imgsz, "largura_carga_m": largura_m}
        (out / "resumo.json").write_text(json.dumps(resumo, indent=2))
        print("\n=== RESUMO ===")
        print(json.dumps(resumo, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()