# -*- coding: utf-8 -*-
"""Calibracao automatica da V.I.G.I.A.: lente + chao em metros, sem clicar nos 4 cantos.

1) LENTE  : GeoCalib (1 quadro: estima FOV, distorcao e gravidade) OU lente.json (tabuleiro, calibrar_lente.py).
            Vira um mapa de undistort: durante o video so existe 1 cv2.remap por quadro (sem torch).
2) CHAO   : 4 marcadores ArUco impressos (ids 0..3) em posicoes conhecidas -> homografia pixel <-> metros.
            Usa 16 pontos (4 por marcador) em vez de 4 cliques e informa o erro em centimetros.

Layout dos marcadores (vista de cima; o TOPO impresso de todos aponta para o MESMO lado, o lado 0-1):
    0 ---------- 1
    |            |        larg = distancia total (borda externa a borda externa), eixo 0->1
    3 ---------- 2        comp = distancia total, eixo 1->2
"""
import math
from pathlib import Path

import cv2
import numpy as np

DICIONARIO = cv2.aruco.DICT_4X4_50
IDS_CANTOS = (0, 1, 2, 3)


# ============================ LENTE ============================
class Lente:
    """Corrige a distorcao do primeiro ao ultimo quadro com mapas pre-calculados."""

    def __init__(self, K, dist, size):
        self.K = np.array(K, dtype=np.float64).reshape(3, 3)
        self.dist = np.array(dist, dtype=np.float64).ravel()
        self.size = (int(size[0]), int(size[1]))                     # (largura, altura)
        self._montar_mapas()

    def _montar_mapas(self):
        self.map1, self.map2 = cv2.initUndistortRectifyMap(
            self.K, self.dist, None, self.K, self.size, cv2.CV_32FC1)

    def ajustar_para(self, w, h):
        """Reescala K se o video tiver outra resolucao com a MESMA proporcao da calibracao."""
        if (w, h) == self.size:
            return self
        if abs(w / h - self.size[0] / self.size[1]) > 0.01:
            raise SystemExit(
                f"A lente foi calibrada em {self.size[0]}x{self.size[1]} e o video tem {w}x{h} "
                "(outra proporcao). Recalibre a lente na mesma resolucao/modo do video.")
        s = w / self.size[0]
        K = self.K.copy()
        K[0, :] *= s
        K[1, :] *= s
        return Lente(K, self.dist, (w, h))

    def aplicar(self, frame):
        return cv2.remap(frame, self.map1, self.map2, cv2.INTER_LINEAR)

    def para_dict(self):
        return {"camera_matrix": self.K.tolist(), "dist_coeffs": self.dist.tolist(),
                "image_size": list(self.size)}

    @classmethod
    def de_dict(cls, d):
        return cls(d["camera_matrix"], d["dist_coeffs"], d["image_size"])


def lente_de_arquivo(caminho):
    import json
    d = json.loads(Path(caminho).read_text(encoding="utf-8"))
    return Lente.de_dict(d)


def lente_geocalib(frame_bgr, modelo="simple_radial"):
    """Estima FOV + distorcao + gravidade de UM quadro com o GeoCalib (ETH Zurich).
    Retorna (Lente, info). 'simple_radial' = distorcao pequena/moderada de celular; ele e identico ao
    k1 do OpenCV (x_d = x * (1 + k1 r^2) em coordenadas normalizadas por f)."""
    try:
        import torch
        from geocalib import GeoCalib
    except Exception as e:                                           # noqa: BLE001
        raise SystemExit(
            "GeoCalib nao esta instalado. Instale com:\n"
            "  python -m pip install https://github.com/cvg/GeoCalib/archive/refs/heads/main.zip\n"
            f"(detalhe: {e})")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    modelo_nn = GeoCalib(weights="distorted").to(dev)
    rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
    img = torch.from_numpy(rgb).permute(2, 0, 1).float().div(255.0).to(dev)
    with torch.no_grad():
        res = modelo_nn.calibrate(img, camera_model=modelo)
    cam = res["camera"]
    h, w = frame_bgr.shape[:2]
    fx, fy = [float(v) for v in cam.f.flatten().tolist()[:2]]
    cx, cy = [float(v) for v in cam.c.flatten().tolist()[:2]]
    k1 = float(cam.k1.flatten()[0]) if hasattr(cam, "k1") else 0.0
    cw, ch = [float(v) for v in cam.size.flatten().tolist()[:2]]
    if abs(cw - w) > 1 or abs(ch - h) > 1:                           # camera em outra escala: reescala K
        s = w / cw
        fx, fy, cx, cy = fx * s, fy * s, cx * s, cy * s
    K = [[fx, 0.0, cx], [0.0, fy, cy], [0.0, 0.0, 1.0]]
    g = res["gravity"].vec3d.detach().cpu().numpy().reshape(-1)[:3]
    info = {"fonte": "geocalib", "k1": k1,
            "hfov_graus": math.degrees(2 * math.atan(w / (2 * fx))),
            "gravidade": g.tolist()}
    return Lente(K, [k1, 0.0, 0.0, 0.0], (w, h)), info


def preparar_lente(spec, frame):
    """spec: 'geocalib' ou caminho de um lente.json. Retorna (Lente, info)."""
    if str(spec).lower() == "geocalib":
        return lente_geocalib(frame)
    if not Path(spec).exists():
        raise SystemExit(f"Arquivo de lente nao encontrado: {spec}  (gere com calibrar_lente.py)")
    h, w = frame.shape[:2]
    import json
    d = json.loads(Path(spec).read_text(encoding="utf-8"))
    # calibrar_lente.py (tabuleiro) grava rms_px/n_imagens; um json sem isso tem origem nao comprovada (ex.: salvo de um GeoCalib)
    origem = "tabuleiro" if "rms_px" in d else "arquivo"
    return lente_de_arquivo(spec).ajustar_para(w, h), {"fonte": f"{origem} {spec}", "rms_px": d.get("rms_px")}


# ============================ CHAO (ArUco) ============================
def posicoes_marcadores(larg, comp, lado):
    """Canto sup-esq de cada marcador, em metros, no sistema do chao."""
    return {0: (0.0, 0.0), 1: (larg - lado, 0.0),
            2: (larg - lado, comp - lado), 3: (0.0, comp - lado)}


def detectar_marcadores(img):
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY) if img.ndim == 3 else img
    prm = cv2.aruco.DetectorParameters()
    prm.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    det = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(DICIONARIO), prm)
    corners, ids, _ = det.detectMarkers(gray)
    if ids is None:
        return {}
    return {int(i): c.reshape(4, 2) for c, i in zip(corners, ids.ravel())}


def normal_do_plano(H_mundo2pix, K):
    """Normal do plano do chao no referencial da camera, a partir de H = K [r1 r2 t]."""
    Ki = np.linalg.inv(K)
    h1, h2 = Ki @ H_mundo2pix[:, 0], Ki @ H_mundo2pix[:, 1]
    lam = 1.0 / np.linalg.norm(h1)
    n = np.cross(lam * h1, lam * h2)
    return n / np.linalg.norm(n)


def calibrar_aruco(frame, larg_m, comp_m, lado_m, K=None, gravidade=None, minimo=3, debug_path=None):
    """Acha os marcadores e devolve ref_quad (4 cantos do retangulo em pixels) e ref_size_m,
    no mesmo formato que o calibrar() manual ja grava. 'frame' deve ser o quadro JA sem distorcao."""
    achados = {i: c for i, c in detectar_marcadores(frame).items() if i in IDS_CANTOS}
    if len(achados) < minimo:
        raise SystemExit(
            f"ArUco: achei so os marcadores {sorted(achados) or 'nenhum'} (preciso de pelo menos {minimo} dos 4: "
            "ids 0,1,2,3). Confira: marcadores inteiros no quadro, bem iluminados, sem brilho/dobra, e grandes "
            "o bastante (imprima maiores se a camera estiver longe).")
    pos = posicoes_marcadores(larg_m, comp_m, lado_m)
    mundo, pix = [], []
    for i, c in achados.items():
        x0, y0 = pos[i]
        mundo += [(x0, y0), (x0 + lado_m, y0), (x0 + lado_m, y0 + lado_m), (x0, y0 + lado_m)]
        pix += c.tolist()
    mundo, pix = np.float32(mundo), np.float32(pix)
    H, _ = cv2.findHomography(mundo, pix, 0)                         # minimos quadrados com todos os pontos
    if H is None:
        raise SystemExit("ArUco: nao consegui calcular a homografia (marcadores alinhados demais?).")
    volta = cv2.perspectiveTransform(pix.reshape(-1, 1, 2), np.linalg.inv(H)).reshape(-1, 2)
    err_cm = np.linalg.norm(volta - mundo, axis=1) * 100.0
    quad_mundo = np.float32([[0, 0], [larg_m, 0], [larg_m, comp_m], [0, comp_m]])
    ref_quad = cv2.perspectiveTransform(quad_mundo.reshape(-1, 1, 2), H).reshape(-1, 2)
    res = {"ref_quad": [[float(x), float(y)] for x, y in ref_quad],
           "ref_size_m": [float(larg_m), float(comp_m)],
           "n_marcadores": len(achados),
           "erro_rms_cm": float(np.sqrt(np.mean(err_cm ** 2))),
           "erro_max_cm": float(err_cm.max())}
    if K is not None and gravidade is not None:
        n = normal_do_plano(H, np.array(K, dtype=np.float64))
        g = np.array(gravidade, dtype=np.float64)
        g /= np.linalg.norm(g)
        res["desvio_chao_vs_gravidade_graus"] = float(math.degrees(math.acos(min(1.0, abs(float(n @ g))))))
    if debug_path:
        vis = frame.copy()
        for i, c in achados.items():
            cv2.polylines(vis, [c.astype(np.int32)], True, (0, 255, 0), 2)
            cv2.putText(vis, f"id {i}", tuple(int(v) for v in c[0]), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
        cv2.polylines(vis, [ref_quad.astype(np.int32)], True, (0, 165, 255), 2)
        cv2.putText(vis, f"ArUco: {len(achados)}/4 marcadores | erro {res['erro_rms_cm']:.1f} cm (rms)",
                    (20, 40), cv2.FONT_HERSHEY_SIMPLEX, 0.9, (0, 165, 255), 2)
        cv2.imwrite(str(debug_path), vis)
    return res
