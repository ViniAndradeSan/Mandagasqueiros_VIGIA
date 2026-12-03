# -*- coding: utf-8 -*-
"""Geometria 3D da V.I.G.I.A.: onde, no CHAO, esta uma carga que esta NO AR.

Problema que isto resolve: uma homografia so mapeia pontos que estao NO PLANO DO CHAO. A carga suspensa esta no ar,
entao o pixel dela, passado pela homografia, cai no lugar errado e nao acompanha o movimento em profundidade.

Solucao: com o chao calibrado (4 cantos, em metros) e o foco da camera, recupera-se a POSE da camera (R, t). Cada
pixel vira um RAIO 3D; a posicao da carga e o ponto desse raio na PROFUNDIDADE certa; o ponto do chao embaixo dela
e simplesmente (X, Y) desse ponto. A profundidade vem de uma de duas fontes:
  1) tamanho aparente da carga, auto-calibrado no inicio (carga apoiada no chao): zc = k * f / largura_px
  2) altura do centro da carga acima do piso, medida (raio x plano horizontal naquela altura)
Pessoas continuam pela homografia (os pes estao no chao).
"""
import math

import cv2
import numpy as np


def foco_da_homografia(H, cx, cy):
    """Foco (px) a partir de UMA homografia chao->imagem, supondo pixel quadrado e centro optico no meio da imagem.
    Usa r1.r2 = 0 e |r1| = |r2|. Retorna None se o chao estiver quase de frente (mal condicionado)."""
    h1, h2 = H[:, 0].astype(float), H[:, 1].astype(float)
    s1 = np.array([h1[0] - cx * h1[2], h1[1] - cy * h1[2]])
    s2 = np.array([h2[0] - cx * h2[2], h2[1] - cy * h2[2]])
    cand = []
    d = h1[2] * h2[2]
    if abs(d) > 1e-12:
        cand.append(-(s1 @ s2) / d)
    dd = h1[2] ** 2 - h2[2] ** 2
    if abs(dd) > 1e-12:
        cand.append((s2 @ s2 - s1 @ s1) / dd)
    cand = [c for c in cand if c > 0]
    return math.sqrt(float(np.mean(cand))) if cand else None


class Geo3D:
    def __init__(self, ref_quad, ref_size_m, W, H, K=None, fov_graus=70.0):
        self.W, self.H = W, H
        w, c = ref_size_m
        mundo = np.float32([[0, 0], [w, 0], [w, c], [0, c]])
        Hm = cv2.getPerspectiveTransform(mundo, np.float32(ref_quad))      # metros (chao) -> pixel
        cx, cy = W / 2.0, H / 2.0
        if K is not None:
            K = np.array(K, dtype=np.float64)
            f_ = float(K[0, 0])
            cx, cy = float(K[0, 2]), float(K[1, 2])
            self.f_origem = "lente"
        else:
            # NAO estimamos o foco so pelo chao (instavel: +-40% com 0.3 px de ruido nos cantos). Um FOV aproximado serve:
            # erro de ate ~10% no foco quase nao muda o resultado, porque o fator de tamanho se auto-calibra.
            f_ = (W / 2.0) / math.tan(math.radians(fov_graus) / 2.0)
            self.f_origem = f"FOV {fov_graus:.0f} graus informado/padrao"
        self.f, self.cx, self.cy = f_, cx, cy
        self.K = np.array([[f_, 0, cx], [0, f_, cy], [0, 0, 1.0]])
        self.Ki = np.linalg.inv(self.K)
        h1, h2, h3 = (self.Ki @ Hm[:, i] for i in range(3))
        lam = 2.0 / (np.linalg.norm(h1) + np.linalg.norm(h2))
        if (lam * h3)[2] < 0:
            lam = -lam
        r1, r2 = lam * h1, lam * h2
        U, _, Vt = np.linalg.svd(np.column_stack([r1, r2, np.cross(r1, r2)]))
        self.R = U @ Vt
        self.t = lam * h3
        self.C = -self.R.T @ self.t                                          # centro da camera no mundo do chao
        self.s = 1.0 if self.C[2] > 0 else -1.0                              # sinal: "para cima" no mundo do chao
        self.altura_camera_m = abs(self.C[2])
        self.k_tam, self.w_ema = None, None

    # ---------- geometria basica ----------
    def raio_mundo(self, px, py):
        return self.R.T @ (self.Ki @ np.array([px, py, 1.0]))

    def ponto(self, px, py, zc):
        """Ponto 3D (X, Y, altura) no mundo do chao para o pixel (px, py) na profundidade zc (m ao longo do eixo da camera)."""
        Pc = zc * (self.Ki @ np.array([px, py, 1.0]))
        Pw = self.R.T @ (Pc - self.t)
        return float(Pw[0]), float(Pw[1]), float(self.s * Pw[2])

    def zc_por_altura(self, px, py, altura_m):
        """Profundidade em que o raio do pixel cruza o plano horizontal a 'altura_m' acima do piso."""
        d = self.raio_mundo(px, py)
        return float((self.s * altura_m - self.C[2]) / d[2]) if abs(d[2]) > 1e-9 else None

    def px_por_metro(self, zc):
        return self.f / max(zc, 0.2)

    # ---------- profundidade pelo tamanho aparente ----------
    def calibrar_tamanho(self, bbox, prof_carga_m=0.0):
        """Carga APOIADA no chao: a base (meio da borda de baixo) toca o piso -> profundidade conhecida."""
        x, y = (bbox[0] + bbox[2]) / 2.0, bbox[3]
        zc_frente = self.zc_por_altura(x, y, 0.0)
        if not zc_frente or zc_frente <= 0:
            return False
        d = self.raio_mundo(x, y)
        horiz = math.sqrt(max(1e-6, 1 - (d[2] / np.linalg.norm(d)) ** 2))
        zc_centro = zc_frente + 0.5 * prof_carga_m * horiz                  # 0 por padrao: o fator k absorve o vies do bbox oblíquo
        self.k_tam = (bbox[2] - bbox[0]) * zc_centro / self.f
        self.w_ema = float(bbox[2] - bbox[0])
        return True

    def zc_por_tamanho(self, largura_px, alpha=0.3):
        if self.k_tam is None:
            return None
        self.w_ema = largura_px if self.w_ema is None else (1 - alpha) * self.w_ema + alpha * largura_px
        return self.k_tam * self.f / max(self.w_ema, 1.0)

    def resumo(self):
        return (f"foco {self.f:.0f}px ({self.f_origem}) | camera a {self.altura_camera_m:.1f} m do piso | "
                f"FOV horizontal {math.degrees(2 * math.atan(self.W / (2 * self.f))):.0f} graus")


# =====================================================================================================================
# V2: altura da carga pelo PRUMO + pendulo 3D (pivo no carrinho) + raio dinamico + zonas
# Antes a caixa do rastreador era FIXA e nao carregava profundidade. Agora a escala suavizada do CSRT e a SEGUNDA
# estimativa de altura, fundida com o prumo/pendulo pelo demo (peso conforme a confianca). O que carrega:
#  - o pixel do centro da carga, que se move sobre a LINHA DO PRUMO (reta vertical 3D que sai do chao) quando a carga sobe;
#  - o pixel do gancho, que fica ACIMA da carga numa distancia S conhecida (auto-calibrada com a carga em repouso).
# =====================================================================================================================
G_GRAV = 9.81


def _proj_h(self, X, Y, h):
    """Pixel de um ponto (X, Y, altura h acima do piso) no mundo do chao."""
    Pc = self.R @ np.array([X, Y, self.s * h]) + self.t
    return float(self.K[0, 0] * Pc[0] / Pc[2] + self.cx), float(self.K[1, 1] * Pc[1] / Pc[2] + self.cy)


def _definir_prumo(self, bbox0, z_cg0, F=None):
    """Carga em repouso no quadro de calibracao: guarda o ponto do chao sob o centro dela.

    Quando F for fornecido em metros, ele vem do ponto manual ou da homografia clicada pelo usuario
    e tem prioridade. Derivar F da caixa da carga funciona apenas como fallback.
    """
    cx, cy = (bbox0[0] + bbox0[2]) / 2.0, (bbox0[1] + bbox0[3]) / 2.0
    if F is not None:
        self.F, self.z_cg0 = (float(F[0]), float(F[1])), float(z_cg0)
        return True
    zc = self.zc_por_altura(cx, cy, z_cg0)
    if not zc or zc <= 0:
        return False
    X, Y, _ = self.ponto(cx, cy, zc)
    self.F, self.z_cg0 = (X, Y), float(z_cg0)
    return True


def _altura_no_prumo(self, px, py, hmax=12.0):
    """Altura h tal que o ponto F + h*(vertical) projeta mais perto do pixel (px, py). Retorna (h, residuo_px)."""
    hs = np.arange(0.0, hmax, 0.02)
    Pw = np.stack([np.full_like(hs, self.F[0]), np.full_like(hs, self.F[1]), self.s * hs], 1)
    Pc = Pw @ self.R.T + self.t
    z = np.maximum(Pc[:, 2], 1e-6)
    u = self.K[0, 0] * Pc[:, 0] / z + self.cx
    v = self.K[1, 1] * Pc[:, 1] / z + self.cy
    d = np.hypot(u - px, v - py)
    i = int(np.argmin(d))
    return float(hs[i]), float(d[i])


def _ponto_na_esfera(self, px, py, centro, r):
    """Ponto (X, Y, altura) do raio do pixel a distancia r de 'centro' (X, Y, altura): o MAIS ALTO dos dois cruzamentos.
    Serve para achar o gancho 3D: ele fica a distancia S conhecida do centro da carga, acima dela."""
    d = self.raio_mundo(px, py)
    d = d / np.linalg.norm(d)
    cen = np.array([centro[0], centro[1], self.s * centro[2]])
    oc = self.C - cen
    b = float(d @ oc)
    disc = b * b - (float(oc @ oc) - r * r)
    lams = [-b] if disc < 0 else [-b - math.sqrt(disc), -b + math.sqrt(disc)]
    cands = [self.C + l * d for l in lams if l > 0]
    if not cands:
        return None
    P = max(cands, key=lambda p: self.s * p[2])
    return float(P[0]), float(P[1]), float(self.s * P[2])


def _elevacao_tan(self, X, Y, h):
    """tan do angulo (abaixo da horizontal) com que a camera ve o ponto: usado para converter erro de altura em erro no chao."""
    dxy = math.hypot(X - self.C[0], Y - self.C[1])
    return max((self.altura_camera_m - h) / max(dxy, 1e-3), 0.15)


def _gancho_regularizado(self, px, py, centro, S, sig_s=0.15, sig_h=0.45):
    """Gancho 3D (X, Y, altura) no raio do pixel: minimiza (|P - centro| - S)^2/sig_s^2 + (deslocamento horizontal)^2/sig_h^2.
    Mais robusto que a esfera pura: nao explode com ruido nem com foco um pouco errado (o cabo e quase vertical)."""
    d = self.raio_mundo(px, py)
    d = d / np.linalg.norm(d)
    cen = np.array([centro[0], centro[1], self.s * centro[2]])
    lam0 = float(d @ (cen - self.C))
    lams = lam0 + np.linspace(-3.0 * S, 3.0 * S, 601)
    P = self.C[None, :] + lams[:, None] * d[None, :]
    dist = np.linalg.norm(P - cen[None, :], axis=1)
    hor = np.hypot(P[:, 0] - cen[0], P[:, 1] - cen[1])
    alt = self.s * (P[:, 2] - cen[2])
    custo = ((dist - S) / sig_s) ** 2 + (hor / sig_h) ** 2 + np.where(alt < 0.25 * S, 1e4, 0.0)
    i = int(np.argmin(custo))
    return float(P[i, 0]), float(P[i, 1]), float(self.s * P[i, 2])


Geo3D.gancho_regularizado = _gancho_regularizado
Geo3D.proj_h = _proj_h
Geo3D.definir_prumo = _definir_prumo
Geo3D.altura_no_prumo = _altura_no_prumo
Geo3D.ponto_na_esfera = _ponto_na_esfera
Geo3D.elevacao_tan = _elevacao_tan


def _pontos_em_alturas(self, px, py, hs):
    """Vetorizado: (X, Y, zc) do ponto do chao sob o pixel supondo o objeto a CADA altura de hs (a 'quadrilizacao': uma
    homografia por altura). A altura certa vem de fora (prumo, gancho ou cabo); o pixel sozinho nao a determina."""
    d = self.raio_mundo(px, py)
    zc = (self.s * hs - self.C[2]) / d[2]
    Pc = zc[:, None] * (self.Ki @ np.array([px, py, 1.0]))[None, :]
    Pw = (Pc - self.t) @ self.R
    return Pw[:, 0], Pw[:, 1], zc


def _proj_hs(self, X, Y, hs):
    """Vetorizado: pixels (u, v) de pontos (X, Y, altura hs)."""
    Pc = np.stack([X, Y, self.s * hs], 1) @ self.R.T + self.t
    z = np.where(Pc[:, 2] > 1e-6, Pc[:, 2], np.nan)
    return self.K[0, 0] * Pc[:, 0] / z + self.cx, self.K[1, 1] * Pc[:, 1] / z + self.cy


Geo3D.pontos_em_alturas = _pontos_em_alturas
Geo3D.proj_hs = _proj_hs


class AlturaCarga:
    """Altura do centro da carga sem usar o tamanho da caixa.
    Subindo na vertical, o pixel anda sobre a linha do prumo -> a altura sai da posicao nela.
    Se o pixel SAI da linha (carga andando de lado/BALANCANDO), a altura FICA CONGELADA: o ponto mais proximo
    da linha muda por perspectiva quando a carga balanca, e segui-lo como altura errou ~1 m no benchmark com ruido."""

    def __init__(self, g3, z0, tol_frac=0.35, alpha=0.5):
        self.g3, self.z0, self.z, self.tol_frac, self.alpha, self.ok = g3, float(z0), float(z0), tol_frac, alpha, True

    def atualizar(self, px, py, lw, icada):
        if not icada:
            self.z, self.ok = self.z0, True
            return self.z
        h, res = self.g3.altura_no_prumo(px, py)
        if res <= self.tol_frac * lw:
            self.z = (1 - self.alpha) * self.z + self.alpha * max(self.z0, h)
            self.ok = True
        else:
            self.ok = False                                    # congela (balanco nao e mudanca de altura)
        return self.z


def s_plausivel(S, altura_ponte=None, z_cg0=0.0, s_min=0.3, s_max=4.0, folga=0.3):
    """S = gancho acima do CENTRO da carga. Sem altura da ponte: s_min <= S <= s_max. Com ela: S <= ponte - z_cg0 - folga."""
    if S is None or not math.isfinite(S) or S < s_min:
        return False
    return S <= (altura_ponte - z_cg0 - folga if altura_ponte else s_max)


class AlturaGancho:
    """Altura do centro da carga pelo GANCHO. O gancho pende S acima do centro da carga. Para cada altura candidata z, o pixel da carga
    da o ponto do chao; o gancho previsto fica S acima dele; vence o z em que ele cai no pixel do gancho observado. Diferente do prumo
    fixo, aproximar da camera NAO e confundido com descer.

    S (comprimento do cabo) vem de DOIS lugares:
      - S0, medido com a carga parada na calibracao (so vale se plausivel: o cabo pode estar frouxo ou o rastreador no lugar errado);
      - recalibracao no INICIO do icamento (cabo esticado, prumo valido, z baixo): S_i = altura do gancho - altura do prumo; aceita a
        mediana se estavel e plausivel, e congela ate a carga pousar.
    Sem S plausivel o gancho fica DESLIGADO (ok=False) e vale o prumo.
    Limites: o balanco desloca o gancho na horizontal (~100 px) sem enviesar z; um FOV errado enviesa (ver FOV_M_POR_GRAU)."""

    def __init__(self, g3, S0, z0, altura_ponte=None, hmax=8.0, passo=0.02, tau=0.4, vmax=1.0, resid_max=80.0, sigma_px=3.0,
                 s_min=0.3, s_max=4.0, folga_ponte=0.3, recal=True, recal_z_extra=0.5, recal_desvio=0.1, recal_min=3, recal_tol=0.3):
        self.g3, self.z0, self.vmax, self.tau, self.resid_max, self.sigma_px = g3, float(z0), vmax, tau, resid_max, sigma_px
        self.Hp, self.s_lim, self.folga, self.recal = altura_ponte, (s_min, s_max), folga_ponte, recal
        self.recal_z, self.recal_dev, self.recal_n, self.recal_tol = recal_z_extra, recal_desvio, recal_min, recal_tol
        self.versao = 0                                       # sobe quando S muda (a fusao solta a trava de 'suspeito')
        self.S0 = float(S0) if S0 is not None else None
        self.hs = np.arange(z0, hmax, passo)
        self.passo = passo
        self.reset()

    def plausivel(self, S):
        return s_plausivel(S, self.Hp, self.z0, self.s_lim[0], self.s_lim[1], self.folga)

    def reset(self):
        """Carga apoiada: volta ao S da calibracao (se plausivel) e libera nova recalibracao no proximo icamento."""
        self.z, self.vz, self.ok, self.sig, self.t_prev = self.z0, 0.0, True, 0.0, None
        self.S = self.S0 if self.plausivel(self.S0) else None
        self.S_origem = "calibracao" if self.S is not None else None
        self.travado, self._amostras = False, []

    def _recalibrar(self, cx, cy, hook_px, z_prumo, prumo_ok):
        """S_i = altura do gancho - altura do CENTRO DA CARGA, as duas pelo mesmo prumo e SEM filtro: o atraso do z_prumo suavizado
        (que enviesava S durante o icamento) some. So vale com o prumo valido (carga nao andou de lado) e o cabo vertical."""
        if self.travado or not self.recal or not prumo_ok or z_prumo is None:
            return
        if z_prumo > self.z0 + self.recal_z:                 # passou do inicio do icamento sem aceitar: mantem o que tem
            self._amostras = []
            self.travado = True
            return
        tol = 0.04 * max(self.g3.W, self.g3.H)
        hh, res_h = self.g3.altura_no_prumo(hook_px[0], hook_px[1])
        hl, res_l = self.g3.altura_no_prumo(cx, cy)
        if res_h > tol or res_l > tol:                       # gancho/carga fora do prumo (cabo inclinado, rastreador longe): amostra ruim
            return
        self._amostras.append(hh - hl)
        a = np.array(self._amostras[-12:])
        if len(a) >= self.recal_n and float(a.std()) < self.recal_dev:
            S = float(np.median(a))
            if self.plausivel(S):
                self.travado = True
                # S medido em repouso e mais exato com o cabo vertical; so troca se ele esta comprovadamente errado (ausente, implausivel
                # ou diferente > recal_tol: cabo frouxo na calibracao). Trocar sempre piorou o caso de FOV certo (0,16 -> 0,21 m).
                if self.S is None or abs(S - self.S) > self.recal_tol:
                    self.S, self.S_origem = S, "icamento"
                    self.versao += 1

    def atualizar(self, t, cx, cy, hook_px, icada, z_prumo=None, prumo_ok=False):
        """Retorna (z, ok, incerteza_m). ok=False: sem medida valida neste quadro (gancho desligado ou residuo alto)."""
        if not icada:
            self.reset()
            return self.z, True, 0.0
        self._recalibrar(cx, cy, hook_px, z_prumo, prumo_ok)
        if self.S is None:
            self.ok = False
            return self.z, False, 0.0
        g3, hs = self.g3, self.hs
        X, Y, zc = g3.pontos_em_alturas(cx, cy, hs)
        u, v = g3.proj_hs(X, Y, hs + self.S)
        d = np.hypot(u - hook_px[0], v - hook_px[1])
        d = np.where((zc > 0.3) & np.isfinite(d), d, np.inf)
        i = int(np.argmin(d))
        if not np.isfinite(d[i]) or d[i] > self.resid_max:
            self.ok = False
            return self.z, False, self.sig
        z_med = float(hs[i])
        if 0 < i < len(hs) - 1 and np.isfinite(d[i - 1]) and np.isfinite(d[i + 1]):     # refina entre pontos da grade
            a, b, c = d[i - 1] ** 2, d[i] ** 2, d[i + 1] ** 2
            den = a - 2 * b + c
            if den > 1e-9:
                z_med += 0.5 * (a - c) / den * self.passo
        k = max(1, int(0.1 / self.passo))
        lo, hi = max(0, i - k), min(len(hs) - 1, i + k)
        incl = (abs(d[hi] - d[i]) + abs(d[lo] - d[i])) / max((hi - lo) * self.passo, 1e-6) / 2 if np.isfinite(d[lo]) and np.isfinite(d[hi]) else 0.0
        self.sig = float(min(1.0, max(0.05, self.sigma_px / max(incl, 1.0))))              # px de ruido / (px por metro de z)
        dt = 0.0 if self.t_prev is None else max(t - self.t_prev, 0.0)
        self.t_prev = t
        if dt <= 0:                                            # primeira medida apos ligar: assume
            self.z, self.vz = z_med, 0.0
        else:
            # filtro alfa-beta criticamente amortecido: acompanha a rampa do icamento SEM atraso (uma media movel atrasava ~0,4 s x v)
            lam = math.exp(-dt / self.tau)
            alfa, beta = 1.0 - lam * lam, (1.0 - lam) ** 2
            z_pred = self.z + self.vz * dt
            r = z_med - z_pred
            self.vz = float(min(max(self.vz + beta * r / dt, -self.vmax), self.vmax))     # icamento real tem velocidade maxima
            self.z = float(z_pred + alfa * r)
        self.ok = True
        return self.z, True, self.sig


class FusaoAltura:
    """Funde a altura do prumo (AlturaCarga) com a do gancho (AlturaGancho). Estado: histerese e limite de variacao.
    Retorna (z, divergencia_m, fonte, gancho_rejeitado).
      - com o prumo valido, gancho que discorda > lim_rejeita e REJEITADO (rastreador/geometria falhando, nao 'o prumo errou'):
        volta ao prumo IMEDIATAMENTE, exige n_hist quadros validos para voltar e devolve a divergencia (que alarga a zona conservadora).
        Medicao que apenas PISCA (ausente/residuo alto) segue a histerese de n_hist invalidos, que segura o ultimo valor sem saltar;
      - TRAVA: rejeitado em n_suspeito quadros seguidos, o gancho fica 'suspeito' ate reset() (carga pousar). Sem isso, quando o
        prumo congela (carga andou de lado) o gancho defeituoso voltava a parecer valido e a altura saltava;
      - so passa a usar o gancho apos n_hist quadros validos seguidos e so larga apos n_hist invalidos seguidos (medicao que pisca
        nao causa saltos);
      - com o prumo congelado (carga andou de lado) nao ha como julgar o gancho contra ele; valem S plausivel, residuo, velocidade
        maxima do filtro e esta histerese;
      - a altura fundida nunca varia mais que vmax_saida m/s."""

    def __init__(self, lim_consenso=0.30, lim_rejeita=1.0, peso_gancho=0.5, n_hist=5, vmax_saida=1.5, n_suspeito=3):
        self.lim_consenso, self.lim_rejeita, self.peso, self.n_hist, self.vmax = lim_consenso, lim_rejeita, peso_gancho, n_hist, vmax_saida
        self.n_suspeito = n_suspeito
        self.reset()

    def reset(self):
        self.usando, self.n_val, self.n_inv, self.z_prev, self.t_prev = False, 0, 0, None, None
        self.n_rej, self.suspeito, self.versao_S = 0, False, 0

    def atualizar(self, t, z_prumo, prumo_ok, z_gancho, gancho_ok, versao_S=0):
        if versao_S != self.versao_S:                          # S foi recalibrado: a hipotese que causou a rejeicao mudou
            self.versao_S, self.n_rej, self.suspeito = versao_S, 0, False
        div, rejeitado, valido = 0.0, False, False
        if gancho_ok and z_gancho is not None:
            div = abs(z_gancho - z_prumo)
            if prumo_ok and div > self.lim_rejeita:
                rejeitado = True
                self.usando, self.n_val = False, 0   # divergencia extrema com o prumo valido: volta ao prumo NA HORA e exige n_hist validos
                self.n_rej += 1
                if self.n_rej >= self.n_suspeito:
                    self.suspeito = True        # discordou do prumo VALIDO em quadros seguidos: nao confia mais ate a carga pousar
            else:
                self.n_rej = 0
                valido = not self.suspeito
        if self.suspeito:
            rejeitado, div = True, (div if (gancho_ok and z_gancho is not None) else 0.0)
        if valido:
            self.n_val, self.n_inv = self.n_val + 1, 0
        else:
            self.n_val, self.n_inv = 0, self.n_inv + 1
        if not self.usando and self.n_val >= self.n_hist:
            self.usando = True
        elif self.usando and self.n_inv >= self.n_hist:
            self.usando = False
        if self.usando and valido:
            if prumo_ok and div <= self.lim_consenso:
                z, fonte = (1.0 - self.peso) * z_prumo + self.peso * z_gancho, "prumo+gancho"
            elif prumo_ok:
                z, fonte = z_gancho, "gancho"
            else:                                              # prumo congelado: a divergencia e so informativa (nao ha juiz)
                z, fonte = z_gancho, "gancho(prumo congelado)"
        elif self.usando:                                      # medicao piscou dentro da histerese: segura o ultimo valor
            z, fonte = (self.z_prev if self.z_prev is not None else z_prumo), "gancho(retido)"
        else:
            z, fonte = z_prumo, "prumo"
        dt = 0.0 if (self.t_prev is None) else max(t - self.t_prev, 0.0)
        if self.z_prev is not None and dt > 0:
            z = min(max(z, self.z_prev - self.vmax * dt), self.z_prev + self.vmax * dt)
        self.z_prev, self.t_prev = z, t
        return z, (div if (rejeitado or (self.usando and valido)) else 0.0), fonte, rejeitado


class Pendulo3D:
    """Estado do pendulo da carga em 3D. Pivo = ponto de fixacao do cabo (carrinho), NAO o gancho.
    theta = inclinacao do cabo (gancho -> carga) em relacao a vertical; amplitude por energia: a^2 = th^2 + (th'/w)^2.
    Raio de balanco R = L sin(a): so cresce se ela esta de fato balancando."""

    def __init__(self, g3, bbox0, hook0, z_cg0, altura_ponte=None, L_padrao=4.0, erro_altura=0.3,
                 theta_max_deg=20.0, theta_piso_deg=2.0, janela_s=0.6, tau_theta=0.15, tau_pivo=0.6, tau_vies=4.0,
                 prumo_m=None):
        self.g3, self.Hp, self.L_padrao, self.erro_h = g3, altura_ponte, L_padrao, erro_altura
        self.th_max, self.th_piso, self.janela = math.radians(theta_max_deg), math.radians(theta_piso_deg), janela_s
        self.pronto = g3.definir_prumo(bbox0, z_cg0, F=prumo_m)
        self.S = None
        if self.pronto and hook0 is not None:
            hh, _ = g3.altura_no_prumo(hook0[0], hook0[1])
            if hh - z_cg0 > 0.3:
                self.S = hh - z_cg0                            # gancho acima do CENTRO da carga (m)
        # No quadro de calibracao o cabo esta VERTICAL (carga em repouso). Qualquer inclinacao que o modelo ache ali e
        # vies (foco/FOV errado, clique do gancho fora do centro) e e subtraida depois.
        self.th0 = np.zeros(2)
        if self.S:
            P0 = g3.gancho_regularizado(hook0[0], hook0[1], (g3.F[0], g3.F[1], z_cg0), self.S)
            if P0 is not None and P0[2] - z_cg0 > 0.25 * self.S:
                self.th0 = np.array([(P0[0] - g3.F[0]) / (P0[2] - z_cg0), (P0[1] - g3.F[1]) / (P0[2] - z_cg0)])
        self.tau_th, self.tau_pv, self.tau_vies = tau_theta, tau_pivo, tau_vies
        self.th, self.hist, self.t_prev, self.pivo_s, self.th_lento = None, [], None, None, None

    def resetar(self):
        self.th, self.hist, self.t_prev, self.pivo_s, self.th_lento = None, [], None, None, None

    def estado(self, t, cx, cy, hook_px, z_cg, erro_h=None):
        """Retorna dict ou None (sem gancho / geometria ruim -> o chamador usa o plano B).
        erro_h: incerteza de altura em metros; o chamador pode aumenta-la quando o prumo congela."""
        g3 = self.g3
        zc = g3.zc_por_altura(cx, cy, z_cg)
        if not zc or zc <= 0.3:
            return None
        X, Y, Z = g3.ponto(cx, cy, zc)
        out = {"carga_xy": (X, Y), "z_cg": z_cg, "theta_deg": None}
        dt = 1.0 if self.t_prev is None else max(t - self.t_prev, 0.0)
        a_th = 1.0 - math.exp(-dt / self.tau_th) if self.t_prev is not None and dt < 1.0 else 1.0
        self.t_prev = t
        a_pv = 1.0 - math.exp(-dt / self.tau_pv) if dt < 1.0 else 1.0
        L = max((self.Hp - z_cg) if self.Hp else self.L_padrao, 1.0)
        out["L"] = L
        if hook_px is not None and self.S:
            PH = g3.gancho_regularizado(hook_px[0], hook_px[1], (X, Y, Z), self.S)
            if PH is not None and PH[2] - Z > 0.25 * self.S:
                uz = PH[2] - Z
                th = np.array([(PH[0] - X) / uz, (PH[1] - Y) / uz]) - self.th0
                th = np.clip(th, -0.6, 0.6)
                self.th = th if self.th is None else (1 - a_th) * self.th + a_th * th
                self.hist.append((t, self.th[0], self.th[1]))
                while self.hist and t - self.hist[0][0] > self.janela:
                    self.hist.pop(0)
        if self.th is None:
            return None
        # Passa-alta: um pendulo oscila em torno de zero; o que fica PARADO por varios segundos e vies (foco/FOV errado, geometria
        # que muda com a altura) e e removido. Um empurrao aparece na hora (a media lenta demora a acompanhar).
        a_lento = 1.0 - math.exp(-dt / self.tau_vies) if dt < 1.0 else 1.0
        self.th_lento = self.th.copy() if self.th_lento is None else (1 - a_lento) * self.th_lento + a_lento * self.th
        th_ef = self.th - self.th_lento
        thdot = np.zeros(2)
        if len(self.hist) >= 4:
            a = np.array(self.hist)
            tt = a[:, 0] - a[:, 0].mean()
            den = float((tt ** 2).sum())
            if den > 1e-9:
                thdot = np.array([(tt * (a[:, 1] - a[:, 1].mean())).sum() / den,
                                  (tt * (a[:, 2] - a[:, 2].mean())).sum() / den])
        w = math.sqrt(G_GRAV / L)
        mag = float(np.linalg.norm(th_ef))
        amp = math.hypot(math.atan(mag), float(np.linalg.norm(thdot)) / w)
        amp = min(max(amp, self.th_piso), self.th_max)
        R = L * math.sin(amp)
        pv = np.array([X + th_ef[0] * L, Y + th_ef[1] * L])   # ponto do chao sob o carrinho
        self.pivo_s = pv if self.pivo_s is None else (1 - a_pv) * self.pivo_s + a_pv * pv
        pivo = (float(self.pivo_s[0]), float(self.pivo_s[1]))
        tan_el = g3.elevacao_tan(X, Y, z_cg)
        e = (self.erro_h if erro_h is None else erro_h) / tan_el   # erro de altura vira erro no chao ao longo do raio da camera
        d = np.array([X - g3.C[0], Y - g3.C[1]])
        d = d / max(np.linalg.norm(d), 1e-6)
        out.update({"theta_deg": math.degrees(math.atan(mag)), "pivo": pivo, "R": R, "amp_deg": math.degrees(amp),
                    "ext": (float(d[0] * e), float(d[1] * e)), "ext_m": float(e)})
        return out


def zonas(deck_w, pivo, load_g, R, meia_carga, vel_g=(0.0, 0.0), ext=None, t_antecipa=1.0, d_max=2.0, vel_min=0.12,
          amarela_frac=0.5, amarela_min=0.5, amarela_extra=0.0):
    """Zona vermelha = disco do balanco (R + meia carga) em torno do pivo + pegada da carga, alongada pelo erro de altura
    (ao longo do raio da camera) e pela velocidade. Amarela = faixa de largura 50% do raio da vermelha (minimo 0,5 m)."""
    import math as _m
    from shapely.affinity import translate as _tr
    from shapely.geometry import Point
    from shapely.ops import unary_union
    disco = Point(pivo).buffer(R + meia_carga, resolution=24)
    partes = [disco, Point(load_g).buffer(meia_carga, resolution=12)]
    v = _m.hypot(*vel_g)
    if v > vel_min:
        d = min(v * t_antecipa, d_max)
        partes.append(unary_union([disco, _tr(disco, vel_g[0] / v * d, vel_g[1] / v * d)]).convex_hull)
    area = unary_union(partes)
    if ext is not None and (abs(ext[0]) + abs(ext[1])) > 1e-6:
        area = unary_union([area, _tr(area, ext[0], ext[1]), _tr(area, -ext[0], -ext[1])]).convex_hull
    vermelha = area.intersection(deck_w)
    r_eq = _m.sqrt(max(area.area, 1e-9) / _m.pi)
    marg = max(amarela_frac * r_eq, amarela_min, amarela_extra)   # extra = margem de incerteza (zona conservadora)
    amarela = area.buffer(marg, resolution=24).intersection(deck_w).difference(vermelha)
    return vermelha, amarela
