import cv2
import numpy as np
from .config import C_CIANO, C_AMARELO
from .drawing_utils import texto, caixa_translucida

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


