# -*- coding: utf-8 -*-
"""Gerador de video SINTETICO para testar a V.I.G.I.A.

Cena: piso de carpete com os 4 marcadores ArUco (ids 0-3, DICT_4X4_50) nos cantos de um retangulo
4 m x 6 m, ponte rolante em miniatura (carga laranja + gancho magenta pendurados por corda) e dois
"trabalhadores". A carga e icada, transladada, balanca como pendulo amortecido e e baixada.

V2: o carrinho fica a H_TROLLEY (m) do piso; dele desce um CABO DE ACO ate o BLOCO DO GANCHO (magenta), e do gancho
saem 4 ESLINGAS ate os cantos de cima da carga (SLING_M acima dela). O pendulo tem comprimento variavel (encurta ao
icar) e o gancho esta SEMPRE na reta carrinho->carga. A camera enquadra o gancho no ponto mais alto.

Saidas (em --saida):
  sintetico.mp4            video (H.264 se houver ffmpeg)
  sintetico_gt.json        verdade-terreno por quadro (metros e pixels) + eventos esperados
  preview_*.png            quadros de exemplo

Uso:  python gerar_video_sintetico.py [--saida pasta] [--res 1920x1080] [--fps 30] [--seed 7]
Teste: python demo_integrada_v3.py --video sintetico.mp4 --calib-auto --aruco-larg 4 --aruco-comp 6 --aruco-lado 0.30 --largura-carga 0.6
"""
import argparse
import json
import shutil
import subprocess
from pathlib import Path

import cv2
import numpy as np

LARG, COMP, LADO = 4.0, 6.0, 0.30         # retangulo de calibracao e lado do quadrado preto (m)
DICIONARIO = cv2.aruco.DICT_4X4_50
CAIXA = (0.60, 0.60, 0.50)                # carga: larg x prof x alt (m)
H_TROLLEY = 5.5                           # altura do carrinho / ponto de fixacao do cabo (m)
SLING_M = 1.7                             # distancia do bloco do gancho ao TOPO da carga (m)
GANCHO_BLOCO = (0.20, 0.30)               # bloco do gancho: largura, altura (m)
CAM_POS = (2.0, 11.0, -7.5)               # Z para baixo: 7,5 m de altura
CAM_ALVO = (2.0, 2.6, -1.3)
G = 9.81
DURACAO = 32.0

# --- cores (BGR). Carga/gancho vibrantes, como no plano da maquete -----------------------------------------------
LARANJA = (0, 120, 255)
MAGENTA = (200, 40, 255)
LIMAO = (40, 235, 170)


def smooth(t, t0, t1):
    u = np.clip((t - t0) / max(t1 - t0, 1e-6), 0, 1)
    return u * u * (3 - 2 * u)


# --- trajetorias --------------------------------------------------------------------------------------------------
def trolley_xy(t):
    """Posicao (x, y) do carrinho no piso."""
    a, b, c = np.array([1.2, 4.4]), np.array([2.6, 2.3]), np.array([1.4, 4.2])
    p = a + (b - a) * smooth(t, 6.0, 11.0)
    p = p + (c - b) * smooth(t, 20.5, 24.5)
    return p


def carga_zbase(t):
    """Altura da base da carga acima do piso (m)."""
    return 2.2 * smooth(t, 2.5, 6.0) * (1 - smooth(t, 23.0, 27.0))


def _pontos(lista):
    ts = [p[0] for p in lista]
    return ts, [p[1] for p in lista], [p[2] for p in lista]


PESSOAS = {
    # id: (nome, camisa, capacete, calca, waypoints (t, x, y))
    "A": ("trabalhador_A", (200, 90, 20), (240, 240, 240), (80, 70, 60), [
        (0, -1.6, 3.6), (8.5, -1.6, 3.6), (14.0, 2.1, 2.9), (15.0, 2.6, 2.4), (18.5, 2.6, 2.4),
        (21.5, 0.3, 1.2), (27.0, 0.3, 1.2), (28.0, 0.5, 2.5), (30.8, 0.95, 4.2), (32.0, 0.95, 4.2)]),
    "B": ("trabalhador_B", (40, 60, 220), (0, 220, 255), (60, 60, 60), [
        (0, 3.9, 5.1), (13.0, 3.9, 0.5), (27.0, 3.9, 5.1), (32.0, 3.9, 5.1)]),
}


def pessoa_xy(wp, t):
    ts, xs, ys = _pontos(wp)
    # suaviza cada trecho (ease) para nao parecer robo
    return np.array([np.interp(t, ts, xs), np.interp(t, ts, ys)])


# --- camera -------------------------------------------------------------------------------------------------------
def montar_camera(W, H, hfov_deg=75.0, C=CAM_POS, T=CAM_ALVO):
    fx = (W / 2) / np.tan(np.radians(hfov_deg / 2))
    K = np.array([[fx, 0, W / 2], [0, fx, H / 2], [0, 0, 1]], np.float64)
    C = np.array(C, float)
    f = np.array(T, float) - C
    f /= np.linalg.norm(f)
    d = np.array([0, 0, 1.0]) - f * f[2]            # "baixo" = +Z (mundo com Z para dentro do piso)
    d /= np.linalg.norm(d)
    r = np.cross(d, f)
    R = np.stack([r, d, f])
    tvec = -R @ C
    rvec, _ = cv2.Rodrigues(R)
    return K, R, tvec.reshape(3, 1), rvec, C


class Cena:
    def __init__(self, W, H, seed):
        self.W, self.H = W, H
        self.rng = np.random.default_rng(seed)
        self.K, self.R, self.t, self.rvec, self.C = montar_camera(W, H)
        self.fx = self.K[0, 0]
        self.fundo = self._fundo()

    # projecao ---------------------------------------------------------------------------------------------------
    def proj(self, P):
        P = np.asarray(P, np.float64).reshape(-1, 1, 3)
        p, _ = cv2.projectPoints(P, self.rvec, self.t, self.K, None)
        return p.reshape(-1, 2)

    def prof(self, P):
        return float((self.R @ (np.asarray(P, float) - self.C))[2])

    def escala(self, P):
        return self.fx / max(self.prof(P), 0.1)         # pixels por metro naquele ponto

    def chao(self, x, y):
        return np.array([x, y, 0.0])

    # fundo: parede + carpete + marcadores ---------------------------------------------------------------------
    def _fundo(self):
        W, H = self.W, self.H
        S = 260                                         # px/m da textura
        X0, X1, Y0, Y1 = -3.0, 7.0, -3.5, 9.5
        tw, th = int((X1 - X0) * S), int((Y1 - Y0) * S)
        base = np.array([168, 186, 198], np.float32)    # carpete bege (BGR)
        tex = np.empty((th, tw, 3), np.float32)
        tex[:] = base
        # ruido multiescala (fibra do carpete)
        for sc, amp in ((1, 7), (4, 6), (16, 5), (64, 4)):
            n = self.rng.normal(0, amp, (th // sc + 1, tw // sc + 1)).astype(np.float32)
            n = cv2.resize(n, (tw, th), interpolation=cv2.INTER_LINEAR if sc > 1 else cv2.INTER_NEAREST)
            tex += n[..., None]
        # juntas de placas de carpete 0,5 m, bem suaves (ajuda a conferir a homografia)
        for gx in np.arange(np.ceil(X0 * 2) / 2, X1, 0.5):
            u = int((gx - X0) * S)
            tex[:, max(u - 1, 0):u + 1] *= 0.93
        for gy in np.arange(np.ceil(Y0 * 2) / 2, Y1, 0.5):
            v = int((gy - Y0) * S)
            tex[max(v - 1, 0):v + 1, :] *= 0.93
        tex = np.clip(tex, 0, 255).astype(np.uint8)

        # marcadores impressos em folha branca
        dic = cv2.aruco.getPredefinedDictionary(DICIONARIO)
        pos = {0: (0.0, 0.0), 1: (LARG - LADO, 0.0), 2: (LARG - LADO, COMP - LADO), 3: (0.0, COMP - LADO)}
        lado_px = int(LADO * S)
        marg = int(0.09 * S)
        for i, (x0, y0) in pos.items():
            u0, v0 = int((x0 - X0) * S), int((y0 - Y0) * S)
            tex[v0 - marg:v0 + lado_px + marg, u0 - marg:u0 + lado_px + marg] = (245, 245, 245)
            mk = cv2.aruco.generateImageMarker(dic, i, lado_px)
            tex[v0:v0 + lado_px, u0:u0 + lado_px] = cv2.cvtColor(mk, cv2.COLOR_GRAY2BGR)

        # homografia piso(z=0) -> imagem
        Hg = self.K @ np.column_stack([self.R[:, 0], self.R[:, 1], self.t.ravel()])
        Tm = np.array([[S, 0, -X0 * S], [0, S, -Y0 * S], [0, 0, 1.0]])
        M = Hg @ np.linalg.inv(Tm)
        piso = cv2.warpPerspective(tex, M, (W, H), flags=cv2.INTER_AREA)
        mask = cv2.warpPerspective(np.full((th, tw), 255, np.uint8), M, (W, H), flags=cv2.INTER_NEAREST)
        # parede: degrade lavanda/cinza com leve textura
        yy = np.linspace(0, 1, H, dtype=np.float32)[:, None, None]
        parede = (np.array([196, 180, 178], np.float32) * (1 - yy) + np.array([214, 200, 196], np.float32) * yy)
        parede = np.repeat(parede, W, axis=1)
        bg = np.where(mask[..., None] > 0, piso, parede.astype(np.uint8))
        self.mask_piso = mask
        self.M_piso = Hg
        return bg

    # desenho de objetos ---------------------------------------------------------------------------------------------
    def sombra(self, layer, cx, cy, rx, ry):
        ang = np.linspace(0, 2 * np.pi, 40, endpoint=False)
        pts = np.stack([cx + rx * np.cos(ang), cy + ry * np.sin(ang), np.zeros_like(ang)], 1)
        cv2.fillConvexPoly(layer, np.round(self.proj(pts)).astype(np.int32), 255, cv2.LINE_AA)

    def desenhar_carga(self, img, cx, cy, zb, pivo):
        """Desenha carga, eslingas, bloco do gancho e cabo. Retorna (bbox_carga, centro_gancho_px, gancho_3d)."""
        w, d, h = CAIXA
        zt = zb + h
        xs, ys = (-w / 2, w / 2), (-d / 2, d / 2)
        V = np.array([[cx + x, cy + y, -z] for z in (zb, zt) for y in ys for x in xs])  # Z para baixo
        faces = {
            "topo": ([4, 5, 7, 6], 1.00), "base": ([0, 1, 3, 2], 0.45),
            "frente": ([2, 3, 7, 6], 0.82), "tras": ([0, 1, 5, 4], 0.70),
            "esq": ([0, 2, 6, 4], 0.62), "dir": ([1, 3, 7, 5], 0.90),
        }
        p2 = self.proj(V)
        ordem = sorted(faces, key=lambda k: -np.mean([self.prof(V[i]) for i in faces[k][0]]))
        for k in ordem:
            idx, sh = faces[k]
            cor = tuple(int(c * sh) for c in LARANJA)
            poly = np.round(p2[idx]).astype(np.int32)
            cv2.fillConvexPoly(img, poly, cor, cv2.LINE_AA)
            cv2.polylines(img, [poly], True, (20, 40, 90), 1, cv2.LINE_AA)
        zm = zb + h * 0.5
        for (a, b) in (((-w / 2, d / 2), (w / 2, d / 2)), ((w / 2, d / 2), (w / 2, -d / 2))):
            pa = self.proj([[cx + a[0], cy + a[1], -zm]])[0]
            pb = self.proj([[cx + b[0], cy + b[1], -zm]])[0]
            cv2.line(img, tuple(np.round(pa).astype(int)), tuple(np.round(pb).astype(int)), LIMAO,
                     max(2, int(0.06 * self.escala([cx, cy, -zm]))), cv2.LINE_AA)
        ex, ey = p2[:, 0], p2[:, 1]
        bbox = [float(ex.min()), float(ey.min()), float(ex.max()), float(ey.max())]

        # gancho: na reta carrinho -> centro do topo, SLING_M acima do topo
        topo = np.array([cx, cy, -zt])
        u = np.asarray(pivo, float) - topo
        u /= np.linalg.norm(u)
        gancho = topo + u * SLING_M                                  # centro do bloco (Z para baixo)
        # cabo de aco: pivo -> topo do bloco
        bw, bh = GANCHO_BLOCO
        gtopo = gancho + u * (bh / 2)
        pp, pg = self.proj([pivo, gtopo])
        esc_g = self.escala(gancho)
        cv2.line(img, tuple(np.round(pp).astype(int)), tuple(np.round(pg).astype(int)), (45, 45, 45),
                 max(2, int(0.035 * esc_g)), cv2.LINE_AA)
        # eslingas: gancho (base do bloco) -> 4 cantos do topo da carga
        base_g = gancho - u * (bh / 2)
        for i in (4, 5, 6, 7):
            a, b = self.proj([base_g, V[i]])
            cv2.line(img, tuple(np.round(a).astype(int)), tuple(np.round(b).astype(int)), (40, 200, 230),
                     max(1, int(0.022 * esc_g)), cv2.LINE_AA)
        # bloco do gancho magenta (retangulo arredondado) + argola e gancho
        pc = self.proj([gancho])[0]
        c = tuple(np.round(pc).astype(int))
        rw, rh = max(5, int(bw * esc_g / 2)), max(6, int(bh * esc_g / 2))
        cv2.rectangle(img, (c[0] - rw, c[1] - rh), (c[0] + rw, c[1] + rh), MAGENTA, -1, cv2.LINE_AA)
        cv2.rectangle(img, (c[0] - rw, c[1] - rh), (c[0] + rw, c[1] + rh), (90, 10, 120), 1, cv2.LINE_AA)
        cv2.circle(img, (c[0], c[1]), max(2, int(rw * 0.45)), (255, 255, 255), -1, cv2.LINE_AA)       # roldana
        cv2.ellipse(img, (c[0], c[1] + rh), (max(3, int(rw * 0.9)), max(3, int(rw * 0.9))), 0, 0, 180, MAGENTA,
                    max(2, int(rw * 0.5)), cv2.LINE_AA)                                             # bico
        g3 = [float(gancho[0]), float(gancho[1]), float(-gancho[2])]
        return bbox, [float(pc[0]), float(pc[1])], g3

    def desenhar_pessoa(self, img, xy, vel, fase, cores, altura=1.75):
        camisa, capacete, calca = cores
        x, y = xy
        hd = vel / (np.linalg.norm(vel) + 1e-9)
        lat = np.array([-hd[1], hd[0]])                     # perpendicular no piso
        passo = 0.30 * np.sin(fase)
        ev = 0.12 * max(0.0, np.cos(fase)), 0.12 * max(0.0, -np.cos(fase))

        def P(dx_f, dx_l, z):                               # frente/lateral/altura -> mundo (Z para baixo)
            q = np.array([x, y]) + hd * dx_f + lat * dx_l
            return np.array([q[0], q[1], -z])

        quadril, ombro = 0.90 * altura / 1.75, 1.46 * altura / 1.75
        juntas = {
            "pe_e": P(passo, -0.09, ev[0]), "pe_d": P(-passo, 0.09, ev[1]),
            "jo_e": P(passo * 0.5, -0.09, 0.48), "jo_d": P(-passo * 0.5, 0.09, 0.48),
            "q_e": P(0, -0.09, quadril), "q_d": P(0, 0.09, quadril),
            "o_e": P(0, -0.19, ombro), "o_d": P(0, 0.19, ombro),
            "m_e": P(-passo * 0.9, -0.21, ombro - 0.50), "m_d": P(passo * 0.9, 0.21, ombro - 0.50),
            "cabeca": P(0.0, 0.0, altura - 0.12), "pesc": P(0, 0, ombro + 0.03), "cintura": P(0, 0, quadril + 0.05),
        }
        keys = list(juntas)
        p2 = dict(zip(keys, self.proj(np.array([juntas[k] for k in keys]))))
        esc = self.escala(P(0, 0, 0.9))

        def seg(a, b, larg, cor):
            cv2.line(img, tuple(np.round(p2[a]).astype(int)), tuple(np.round(p2[b]).astype(int)), cor,
                     max(2, int(larg * esc)), cv2.LINE_AA)

        sapato, pele = (25, 25, 25), (140, 175, 215)
        seg("q_e", "jo_e", 0.13, calca); seg("jo_e", "pe_e", 0.11, calca)
        seg("q_d", "jo_d", 0.13, calca); seg("jo_d", "pe_d", 0.11, calca)
        for pe in ("pe_e", "pe_d"):
            c = tuple(np.round(p2[pe]).astype(int))
            cv2.circle(img, c, max(2, int(0.07 * esc)), sapato, -1, cv2.LINE_AA)
        seg("o_e", "m_e", 0.09, camisa); seg("o_d", "m_d", 0.09, camisa)
        seg("cintura", "pesc", 0.36, camisa)
        seg("o_e", "o_d", 0.13, camisa)
        for m in ("m_e", "m_d"):
            cv2.circle(img, tuple(np.round(p2[m]).astype(int)), max(2, int(0.05 * esc)), pele, -1, cv2.LINE_AA)
        ch = tuple(np.round(p2["cabeca"]).astype(int))
        rr = max(3, int(0.115 * esc))
        cv2.circle(img, ch, rr, pele, -1, cv2.LINE_AA)
        cv2.ellipse(img, (ch[0], ch[1] - int(rr * 0.25)), (int(rr * 1.15), int(rr * 1.0)), 0, 180, 360, capacete, -1, cv2.LINE_AA)
        cv2.line(img, (ch[0] - int(rr * 1.3), ch[1] - int(rr * 0.2)), (ch[0] + int(rr * 1.3), ch[1] - int(rr * 0.2)),
                 capacete, max(2, int(rr * 0.35)), cv2.LINE_AA)
        pts = np.array([p2[k] for k in keys])
        m = 0.09 * esc
        return [float(pts[:, 0].min() - m), float(pts[:, 1].min() - rr * 1.2), float(pts[:, 0].max() + m),
                float(pts[:, 1].max() + m)]


def simular_balanco(n, fps, rng):
    """Pendulo 2D de COMPRIMENTO VARIAVEL (L = H_TROLLEY - altura do centro da carga), excitado pela aceleracao do
    carrinho e por um empurrao. theta'' = -2 (L'/L) theta' - (g/L) theta - a/L  (angulos pequenos, vetorial).
    Retorna, por quadro, (deslocamento horizontal da carga em relacao ao carrinho [m], theta [rad vetor], L [m])."""
    dt = 1.0 / fps
    sub = 10
    h = dt / sub
    th, om = np.zeros(2), np.zeros(2)
    out = []
    prev_p = trolley_xy(0.0)
    prev_v = np.zeros(2)
    prev_L = H_TROLLEY - CAIXA[2] / 2
    kick_feito = False
    for i in range(n):
        t = i * dt
        for k in range(sub):
            tt = t + k * h
            p = trolley_xy(tt)
            vv = (p - prev_p) / h
            a = np.clip((vv - prev_v) / h, -2.5, 2.5)
            prev_p, prev_v = p, vv
            zb = float(carga_zbase(tt))
            L = H_TROLLEY - (zb + CAIXA[2] / 2)
            Ld = (L - prev_L) / h
            prev_L = L
            if zb < 0.02:                                   # apoiada: nao balanca
                th[:], om[:] = 0.0, 0.0
                continue
            if not kick_feito and tt >= 12.5:
                om += np.array([0.9, 0.5]) / L              # empurrao: ~1 m/s lateral
                kick_feito = True
            acc = -2.0 * (Ld / L) * om - (G / L) * th - a / L - 0.10 * om
            om += acc * h
            th += om * h
        zb = float(carga_zbase(t))
        L = H_TROLLEY - (zb + CAIXA[2] / 2)
        mag = float(np.linalg.norm(th))
        s = (th / mag) * L * np.sin(mag) if mag > 1e-9 else np.zeros(2)
        out.append((s.copy(), th.copy(), L))
    return out


def ffmpeg_h264(src: Path, dst: Path, fps):
    if not shutil.which("ffmpeg"):
        return False
    r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(src), "-c:v", "libx264", "-pix_fmt", "yuv420p",
                        "-crf", "18", "-preset", "medium", "-movflags", "+faststart", str(dst)])
    return r.returncode == 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--saida", default="saida_sintetico")
    ap.add_argument("--res", default="1920x1080")
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--lado", type=float, default=LADO, help="lado do quadrado preto do marcador (m)")
    ap.add_argument("--duracao", type=float, default=DURACAO, help="segundos (use menos so para testes rapidos)")
    a = ap.parse_args()
    globals()['LADO'] = a.lado
    W, H = (int(v) for v in a.res.lower().split("x"))
    out = Path(a.saida)
    out.mkdir(parents=True, exist_ok=True)
    fps = a.fps
    n = int(a.duracao * fps)

    cena = Cena(W, H, a.seed)
    swing = simular_balanco(n, fps, cena.rng)

    bruto = out / "_bruto.mp4"
    vw = cv2.VideoWriter(str(bruto), cv2.VideoWriter_fourcc(*"mp4v"), fps, (W, H))
    gt = []
    fase = {k: 0.0 for k in PESSOAS}
    headings = {k: np.array([1.0, 0.0]) for k in PESSOAS}
    prev_pos = {k: pessoa_xy(v[4], 0.0) for k, v in PESSOAS.items()}
    previews = {int(fps * s) for s in (1.0, 9.0, 16.5, 22.0, 30.5)}
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    vig = 1.0 - 0.18 * (((xx - W / 2) / (W / 2)) ** 2 + ((yy - H / 2) / (H / 2)) ** 2)

    for i in range(n):
        t = i / fps
        img = cena.fundo.copy()
        tp = trolley_xy(t)
        s, th_vec, L_pen = swing[i]
        cx, cy = tp[0] + s[0], tp[1] + s[1]
        zb = float(carga_zbase(t))
        pivo = np.array([tp[0], tp[1], -H_TROLLEY])

        # sombras
        lay = np.zeros((H, W), np.uint8)
        sw = 0.38 + 0.12 * min(zb / 2.2, 1)
        cena.sombra(lay, cx, cy, sw, sw * 0.9)
        pessoas_estado = {}
        for k, (nome, camisa, cap, calca, wp) in PESSOAS.items():
            pos = pessoa_xy(wp, t)
            v = (pos - prev_pos[k]) * fps
            vel = np.linalg.norm(v)
            if vel > 0.08:
                headings[k] = v / vel
                fase[k] += (vel / 0.75) * (2 * np.pi / fps) * 0.5 * 2   # ~1 ciclo a cada 1,5 m
            pessoas_estado[k] = (pos, headings[k], fase[k] if vel > 0.08 else 0.0, vel)
            prev_pos[k] = pos
            cena.sombra(lay, pos[0], pos[1], 0.30, 0.22)
        lay = cv2.GaussianBlur(lay, (0, 0), 6)
        img = (img * (1 - 0.38 * (lay.astype(np.float32) / 255))[..., None]).astype(np.uint8)

        # itens ordenados por profundidade (longe -> perto)
        itens = [("carga", cena.prof([cx, cy, -zb - 0.25]))]
        for k, (pos, hd, fs, vel) in pessoas_estado.items():
            itens.append((k, cena.prof([pos[0], pos[1], 0.0])))
        itens.sort(key=lambda z: -z[1])
        quadro = {"frame": i, "t": round(t, 3)}
        for nome_item, _ in itens:
            if nome_item == "carga":
                bbox, gancho, g3 = cena.desenhar_carga(img, cx, cy, zb, pivo)
                ang = float(np.degrees(np.linalg.norm(th_vec)))
                quadro["carga"] = {"x_m": round(float(cx), 3), "y_m": round(float(cy), 3), "z_base_m": round(zb, 3),
                                   "z_cg_m": round(zb + CAIXA[2] / 2, 3),
                                   "suspensa": bool(zb > 0.10), "angulo_balanco_deg": round(ang, 2),
                                   "L_pendulo_m": round(float(L_pen), 3),
                                   "pivo_m": [round(float(tp[0]), 3), round(float(tp[1]), 3), H_TROLLEY],
                                   "gancho_3d_m": [round(v, 3) for v in g3],
                                   "bbox_px": [round(b, 1) for b in bbox], "gancho_px": [round(g, 1) for g in gancho]}
            else:
                pos, hd, fs, vel = pessoas_estado[nome_item]
                nome, camisa, cap, calca, _ = PESSOAS[nome_item]
                bb = cena.desenhar_pessoa(img, pos, hd * max(vel, 1e-3) if vel > 0.08 else hd, fs, (camisa, cap, calca))
                quadro.setdefault("pessoas", {})[nome] = {
                    "x_m": round(float(pos[0]), 3), "y_m": round(float(pos[1]), 3),
                    "bbox_px": [round(b, 1) for b in bb], "andando": bool(vel > 0.08)}
        # distancia horizontal pessoa-carga (m) e flag "sob a carga"
        for nome, pdat in quadro["pessoas"].items():
            d = float(np.hypot(pdat["x_m"] - quadro["carga"]["x_m"], pdat["y_m"] - quadro["carga"]["y_m"]))
            pdat["dist_carga_m"] = round(d, 3)
            pdat["sob_carga_suspensa"] = bool(d < 0.9 and quadro["carga"]["suspensa"])
        gt.append(quadro)

        # pos-processamento: vinheta, desfoque leve, ruido de sensor
        f = img.astype(np.float32) * vig[..., None]
        f = cv2.GaussianBlur(f, (0, 0), 0.7)
        f += cena.rng.normal(0, 2.2, f.shape).astype(np.float32)
        img = np.clip(f, 0, 255).astype(np.uint8)
        vw.write(img)
        if i in previews:
            cv2.imwrite(str(out / f"preview_{t:04.1f}s.png"), img)
        if i % 120 == 0:
            print(f"  quadro {i}/{n}")
    vw.release()

    final = out / "sintetico.mp4"
    if not ffmpeg_h264(bruto, final, fps):
        bruto.replace(final)
    else:
        bruto.unlink()

    # eventos esperados: intervalos continuos de "sob_carga_suspensa" por pessoa
    eventos = []
    for nome in ("trabalhador_A", "trabalhador_B"):
        ini = None
        for q in gt + [None]:
            on = q is not None and q["pessoas"][nome]["sob_carga_suspensa"]
            if on and ini is None:
                ini = q["t"]
            if not on and ini is not None:
                fim = gt[-1]["t"] if q is None else q["t"]
                eventos.append({"pessoa": nome, "inicio_s": ini, "fim_s": fim, "duracao_s": round(fim - ini, 2)})
                ini = None
    dist_min = {n_: round(min(q["pessoas"][n_]["dist_carga_m"] for q in gt if q["carga"]["suspensa"]), 2)
                for n_ in ("trabalhador_A", "trabalhador_B")}
    meta = {"resolucao": [W, H], "fps": fps, "duracao_s": a.duracao, "retangulo_m": [LARG, COMP],
            "lado_marcador_m": LADO, "largura_carga_m": CAIXA[0],
            "camera": {"posicao_m": [float(v) for v in cena.C], "alvo_m": list(CAM_ALVO), "hfov_deg": 75.0},
            "pendulo": {"altura_pivo_m": H_TROLLEY, "eslinga_m": SLING_M, "gancho_bloco_m": list(GANCHO_BLOCO)},
            "criterio_sob_carga": "distancia horizontal centro-pessoa x centro-carga < 0.9 m e base da carga > 0.10 m",
            "eventos_esperados_de_alerta": eventos,
            "dist_min_pessoa_carga_suspensa_m": dist_min}
    (out / "sintetico_gt.json").write_text(json.dumps({"meta": meta, "frames": gt}, ensure_ascii=False))
    print("OK:", final)
    print(json.dumps(meta["eventos_esperados_de_alerta"], ensure_ascii=False))


if __name__ == "__main__":
    main()
