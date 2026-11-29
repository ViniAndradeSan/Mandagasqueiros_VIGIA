import cv2
import numpy as np
from .config import ESCALA_BETA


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


class Alvo:
    """Rastreador CSRT com centro suavizado e ESCALA suavizada (a escala carrega profundidade)."""

    def __init__(self, alpha=0.6, escala_beta=ESCALA_BETA):
        self.tracker, self.box, self.ref_wh, self.perdido, self.alpha = None, None, None, 0, alpha
        self.wh, self.escala_beta, self.escala_ok = None, escala_beta, True

    def iniciar(self, frame, xyxy):
        x1, y1, x2, y2 = xyxy
        self.tracker = criar_tracker()
        self.tracker.init(frame, (int(x1), int(y1), int(x2 - x1), int(y2 - y1)))
        self.box = np.array([x1, y1, x2, y2], float)
        self.ref_wh = (x2 - x1, y2 - y1)
        self.wh = np.array(self.ref_wh, float)
        self.escala_ok, self.perdido = True, 0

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
            rw, rh = self.ref_wh
            ccx, ccy = x + w / 2, y + h / 2
            # CSRT incha/encolhe: filtra a escala com EMA forte em vez de descarta-la.
            medido = np.clip(np.array([w, h], float), 0.6 * rw, 1.6 * rh)
            self.wh = (1 - self.escala_beta) * self.wh + self.escala_beta * medido
            novo = np.array([ccx - self.wh[0] / 2, ccy - self.wh[1] / 2,
                             ccx + self.wh[0] / 2, ccy + self.wh[1] / 2], float)
            self.box = self.alpha * novo + (1 - self.alpha) * self.box
            self.perdido = 0
            self.escala_ok = True
        else:
            self.perdido += 1
            self.escala_ok = False
        return ok


# ============================== PESSOAS ==============================
def detectar_pessoas(model, frame, rect, args):
    rx1, ry1, rx2, ry2 = rect
    extra = {"half": True} if args.half else {}       # ultralytics avisa se receber half=False
    res = model.track(frame[ry1:ry2, rx1:rx2], persist=True, classes=[0], imgsz=args.imgsz,
                      conf=args.conf, verbose=False, tracker="bytetrack.yaml",
                      device=args.device, **extra)[0]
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
