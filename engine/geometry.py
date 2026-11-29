import statistics
from collections import deque
import cv2
import numpy as np
from shapely.geometry import Polygon
from .config import ALTURA_PESSOA_M, LIM_CHAO_M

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


