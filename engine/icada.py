"""Carga suspensa (icada): regra de pixels + deteccao de carga APOIADA de fato.

A regra de pixels sozinha nunca desliga quando a carga e depositada em outro ponto (compara com a posicao INICIAL): a zona vermelha
ficava ligada em volta de uma carga ja no chao (zona fantasma, reproduzida de ponta a ponta no sintetico: alerta em 30-31 s).
Aqui, alem da regra de pixels, o icada DESLIGA quando a altura medida e baixa e a carga esta parada por ~1 s, e o ponto de repouso
(c0 e prumo) passa a ser o NOVO, para o proximo icamento poder ligar de novo.
"""
import math
import numpy as np
from .config import (ICADA_LIGA_FRAC, ICADA_DESLIGA_FRAC, APOIO_Z_EXTRA_M, APOIO_VEL_MS, APOIO_TEMPO_S)


class Icada:
    def __init__(self, prumo_px, c0, bbox_base_y, largura_m, tem_prumo=True, ja_icada=False):
        self.prumo_px, self.c0, self.tem_prumo, self.ja, self.largura_m = list(prumo_px), tuple(c0), tem_prumo, ja_icada, largura_m
        self.off_y = float(prumo_px[1]) - float(bbox_base_y)    # distancia clique-do-prumo x base da caixa (preservada ao reancorar)
        self.on = bool(ja_icada)
        self.hist = []

    def _janela(self, t, pos, z):
        """Velocidade 3D (m/s) por JANELA de ~APOIO_TEMPO_S: media das 3 primeiras x 3 ultimas amostras. A velocidade instantanea de
        um pixel com 3 px de ruido da 0,2-0,5 m/s com a carga PARADA (0,03-0,04 m/s na janela), acima do limite de apoio."""
        self.hist.append((t, pos[0], pos[1], z))
        while self.hist and t - self.hist[0][0] > 1.5 * APOIO_TEMPO_S:
            self.hist.pop(0)
        if len(self.hist) < 6 or t - self.hist[0][0] < APOIO_TEMPO_S:
            return None
        h = np.array(self.hist)
        a, b = h[:3, 1:3].mean(0), h[-3:, 1:3].mean(0)
        dt = h[-3:, 0].mean() - h[:3, 0].mean()
        return float(np.linalg.norm(b - a) / max(dt, 1e-6))

    def atualizar(self, t, cx, cy, by2, lh, z_cg=None, pos_chao=None):
        """Retorna (icada, reancorou). z_cg (m) e pos_chao (X, Y em m) so existem com o 3D ligado."""
        if self.ja:
            self.on = True
            return True, False
        elev = self.prumo_px[1] - by2
        desloc = math.hypot(cx - self.c0[0], cy - self.c0[1])
        if self.tem_prumo:
            if not self.on and (elev > ICADA_LIGA_FRAC * lh or desloc > 0.60 * lh):
                self.on = True
            elif self.on and elev < ICADA_DESLIGA_FRAC * lh and desloc < 0.30 * lh:
                self.on = False
        elif not self.on and desloc > ICADA_LIGA_FRAC * lh:
            self.on = True
        if not self.on or z_cg is None or pos_chao is None:
            self.hist = []
            return self.on, False
        v3 = self._janela(t, pos_chao, z_cg)
        if v3 is not None and v3 < APOIO_VEL_MS and z_cg < APOIO_Z_EXTRA_M + 0.5 * self.largura_m:
            self.on, self.hist = False, []                      # a janela ja garante APOIO_TEMPO_S de carga parada e baixa
            self.c0 = (cx, cy)                                  # novo ponto de repouso lateral
            if not self.tem_prumo:
                self.prumo_px = [cx, by2 + self.off_y]          # fallback antigo: sem clique, acompanha a carga
            # Com clique manual, prumo_px/F permanecem fixos em [x, y] e nao mudam ao apoiar a carga.
            return False, True
        return self.on, False
