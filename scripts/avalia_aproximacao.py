# -*- coding: utf-8 -*-
"""Criterio de aceite da altura da carga / zona conservadora. NAO processa video: monta a trajetoria do gerador sintetico e projeta
na camera (segundos). Usa as classes REAIS do engine/ (Geo3D, AlturaCarga, AlturaGancho, fundir_altura, Pendulo3D, calcular_zonas, fov).

  python scripts/avalia_aproximacao.py                 # tabela completa + PASS/FAIL (codigo de saida 1 se falhar)
  python scripts/avalia_aproximacao.py --sementes 3 --passo 2

Metodos: legado (profundidade travada) | atual (AlturaCarga, como estava) | novo (prumo + gancho + zona conservadora) | oraculo (altura exata).
'icada' e o do gabarito: o objetivo aqui e isolar a ALTURA (o icada de pixels tem um problema proprio, fora deste escopo).
A escala da caixa nao entra: no demo o rastreador mantem a caixa de tamanho fixo (peso 0,15 so quando concorda), e o gabarito teria
o tamanho verdadeiro, o que seria trapaca.
"""
import argparse, collections, importlib.util, math, sys, time
from pathlib import Path
import cv2
import numpy as np
from shapely.geometry import Point, Polygon

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
from engine import geo3d, fov as fovmod                      # noqa: E402
from engine.risk import calcular_zonas, margem_conservadora_m  # noqa: E402
from engine.config import (RAIO_PESSOA_M, TAU_DECAI_R_S, LIM_DIVERGENCIA_ALTURA_M,  # noqa: E402
                           V_ICAMENTO_MAX_MS, TAU_ALTURA_GANCHO_S, GANCHO_RESIDUO_MAX_PX, ALTURA_MAX_GANCHO_M,
                           GANCHO_DIVERGENCIA_REJEITA_M, GANCHO_HISTERESE_N, V_SAIDA_ALTURA_MS)

ap = argparse.ArgumentParser()
ap.add_argument("--sementes", type=int, default=2)
ap.add_argument("--passo", type=int, default=3, help="usa 1 de cada N quadros (o demo roda ~6 fps)")
ap.add_argument("--ruido", type=float, default=3.0, help="ruido (px) de centro, gancho e pe")
ap.add_argument("--peso-gancho", type=float, default=None, help="peso do gancho quando prumo e gancho concordam (padrao: config)")
ap.add_argument("--erro-altura", type=float, default=0.2)
a = ap.parse_args()
from engine.config import PESO_GANCHO_CONSENSO  # noqa: E402
PESO = PESO_GANCHO_CONSENSO if a.peso_gancho is None else a.peso_gancho

# ---------------- gerador sintetico (nome com parenteses) ----------------
cands = list(RAIZ.glob("gerar_video_sintetico*.py"))
if not cands:
    raise SystemExit("gerar_video_sintetico*.py nao encontrado na raiz do projeto")
spec = importlib.util.spec_from_file_location("gen", cands[0])
gen = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gen)
W, H, FPS = 1920, 1080, 30
N = int(gen.DURACAO * FPS)
K, R_, tv, rvec, C_ = gen.montar_camera(W, H)
proj = lambda P: cv2.projectPoints(np.float64(P).reshape(-1, 1, 3), rvec, tv, K, None)[0].reshape(-1, 2)
QUAD = proj([[0, 0, 0], [4, 0, 0], [4, 6, 0], [0, 6, 0]])
HOM = cv2.getPerspectiveTransform(np.float32(QUAD), np.float32([[0, 0], [4, 0], [4, 6], [0, 6]]))
chao = lambda px, py: (lambda v: v[:2] / v[2])(HOM @ np.array([px, py, 1.0]))
DECK = Polygon([(-5, -5), (9, -5), (9, 11), (-5, 11)])
LW = 0.6
MEIA = 0.5 * math.hypot(LW, LW)
Z0 = 0.5 * LW


def cenario(b, final):
    """Carga icada em (1,2; 4,4), levada ate b, mantida e depositada em 'final'. Retorna lista de quadros (gabarito + pixels)."""
    orig = gen.trolley_xy
    a0 = np.array([1.2, 4.4])
    gen.trolley_xy = lambda t: a0 + (np.array(b) - a0) * gen.smooth(t, 6, 11) + (np.array(final) - np.array(b)) * gen.smooth(t, 20.5, 24.5)
    tx = gen.trolley_xy
    sw = gen.simular_balanco(N, FPS, np.random.default_rng(7))
    out = []
    for i in range(N):
        t = i / FPS
        tp = tx(t)
        s, th, L = sw[i]
        cx, cy = tp[0] + s[0], tp[1] + s[1]
        zb = float(gen.carga_zbase(t))
        w, d, h = gen.CAIXA
        V = np.array([[cx + x, cy + y, -z] for z in (zb, zb + h) for y in (-d / 2, d / 2) for x in (-w / 2, w / 2)])
        p2 = proj(V)
        topo = np.array([cx, cy, -(zb + h)])
        piv = np.array([tp[0], tp[1], -gen.H_TROLLEY])
        u = piv - topo
        u /= np.linalg.norm(u)
        q = dict(t=t, x=cx, y=cy, zcg=zb + h / 2, susp=zb > 0.1,
                 bbox=[p2[:, 0].min(), p2[:, 1].min(), p2[:, 0].max(), p2[:, 1].max()],
                 hook=proj([topo + u * gen.SLING_M])[0], base=proj([[cx, cy, 0.0]])[0], pessoas=[])
        for nm, (_, _, _, _, wp) in ((k, v) for k, v in gen.PESSOAS.items()):
            pos = gen.pessoa_xy(wp, t)
            q["pessoas"].append((proj([[pos[0], pos[1], 0.0]])[0], bool(np.hypot(pos[0] - cx, pos[1] - cy) < 0.9 and zb > 0.1)))
        out.append(q)
    gen.trolley_xy = orig
    return out


def rodar(fr, metodo, fov_graus, seed):
    rng = np.random.default_rng(seed)
    nz = a.ruido
    b0, h0 = fr[0]["bbox"], fr[0]["hook"]
    g = geo3d.Geo3D(QUAD, (4.0, 6.0), W, H, fov_graus=fov_graus)
    pend = geo3d.Pendulo3D(g, b0, h0, Z0, erro_altura=a.erro_altura)
    alt = geo3d.AlturaCarga(g, Z0)
    altg = geo3d.AlturaGancho(g, pend.S, Z0, hmax=ALTURA_MAX_GANCHO_M, tau=TAU_ALTURA_GANCHO_S, vmax=V_ICAMENTO_MAX_MS,
                              resid_max=GANCHO_RESIDUO_MAX_PX) if pend.S else None
    fi = fovmod.avaliar_fov(g, QUAD, (4.0, 6.0), W, None, False)          # FOV informado a mao: 'manual' (incerteza 10 graus)
    fus = geo3d.FusaoAltura(LIM_DIVERGENCIA_ALTURA_M, GANCHO_DIVERGENCIA_REJEITA_M, PESO, GANCHO_HISTERESE_N, V_SAIDA_ALTURA_MS)
    c0 = ((b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2)
    prumo, lw0 = fr[0]["base"], b0[2] - b0[0]
    hist, Rm, tp, rows, custo = collections.deque(), 0.0, None, [], []
    for q in fr[::a.passo]:
        b = q["bbox"]
        cx, cy = (b[0] + b[2]) / 2 + rng.normal(0, nz), (b[1] + b[3]) / 2 + rng.normal(0, nz)
        hk = (q["hook"][0] + rng.normal(0, nz), q["hook"][1] + rng.normal(0, nz))
        icada = bool(q["susp"])
        div = 0.0
        if metodo == "legado":
            X, Y = chao(prumo[0] + (cx - c0[0]), prumo[1])
            z = float("nan")
        else:
            if metodo == "oraculo":
                z = q["zcg"]
            else:
                z = alt.atualizar(cx, cy, lw0, icada)
                if metodo == "novo" and altg is not None:
                    if not icada:
                        altg.reset()
                        fus.reset()
                    else:
                        t0 = time.perf_counter()
                        zg, gok, _ = altg.atualizar(q["t"], cx, cy, hk, icada, z, alt.ok)
                        custo.append(time.perf_counter() - t0)
                        z, div, _f, _r = fus.atualizar(q["t"], z, alt.ok, zg if gok else None, gok, altg.versao)
            zc = g.zc_por_altura(cx, cy, z)
            X, Y, _ = g.ponto(cx, cy, zc)
        err = math.hypot(X - q["x"], Y - q["y"])
        verm = amar = None
        if icada and metodo != "legado":
            st = pend.estado(q["t"], cx, cy, hk, z, erro_h=a.erro_altura)
            pivo, Ra, ext = ((X, Y), 1.0, None) if st is None or st.get("theta_deg") is None else (st["pivo"], st["R"], st["ext"])
            dt = 0.0 if tp is None else q["t"] - tp
            Rm = Ra if Ra > Rm else Ra + (Rm - Ra) * math.exp(-dt / TAU_DECAI_R_S)
            hist.append((q["t"], X, Y))
            while hist and q["t"] - hist[0][0] > 2.0:
                hist.popleft()
            ref = next((h_ for h_ in hist if q["t"] - h_[0] <= 0.5), hist[0])
            vg = ((X - ref[1]) / (q["t"] - ref[0]), (Y - ref[2]) / (q["t"] - ref[0])) if q["t"] - ref[0] > 1e-3 else (0.0, 0.0)
            marg = margem_conservadora_m(fi["incerteza_graus"], div, g.elevacao_tan(X, Y, z)) if metodo in ("novo", "oraculo") else 0.0
            verm, amar = calcular_zonas(DECK, pivo, (X, Y), Rm, MEIA, vg, ext, marg)
        tp = q["t"]
        if icada:
            real = Point(q["x"], q["y"])
            cons = verm.union(amar) if verm is not None else None
            perd_v = perd_c = n_real = 0
            for (pxl, sob) in q["pessoas"]:
                pe = Point(*chao(pxl[0] + rng.normal(0, nz), pxl[1] + rng.normal(0, nz))).buffer(RAIO_PESSOA_M)
                if sob and cons is not None:
                    n_real += 1
                    perd_v += not pe.intersects(verm)
                    perd_c += not pe.intersects(cons)
            rows.append((q["t"], err, Y - q["y"], q["zcg"], z, cons is not None and cons.contains(real), verm is not None and verm.contains(real),
                         n_real, perd_v, perd_c, None if verm is None else verm.area, None if cons is None else cons.area))
    return np.array(rows, dtype=object), custo


def resumo(rows):
    t = rows[:, 0].astype(float)
    ja = (t >= 12) & (t <= 20)
    f = lambda k: rows[:, k].astype(float)
    ar = [r for r in rows[:, 10] if r is not None]
    ac = [r for r in rows[:, 11] if r is not None]
    return dict(err=f(1).mean(), err_tr=f(1)[ja].mean(), vies=f(2)[ja].mean(), cob_c=100 * f(5).mean(), cob_v=100 * f(6).mean(),
                n_real=f(7).sum(), perd_v=f(8).sum(), perd_c=f(9).sum(), a_v=np.mean(ar) if ar else float("nan"), a_c=np.mean(ac) if ac else float("nan"))


def media(lst):
    return {k: float(np.nanmean([x[k] for x in lst])) for k in lst[0]}


CEN = {"afasta_e_devolve": ((2.6, 2.3), (1.4, 4.2)), "aproxima": ((2.0, 5.8), (2.2, 5.6))}
FOVS = {"-7": 68.0, "-3": 72.0, "0": 75.0, "+3": 78.0, "+7": 82.0}
METODOS = ("legado", "atual", "novo", "oraculo")


def main():
    R = {}
    custos = []
    for cn, (b, fin) in CEN.items():
        fr = cenario(b, fin)
        for fk, fv in FOVS.items():
            for m in METODOS:
                rs = []
                for sd in range(a.sementes):
                    rows, cu = rodar(fr, m, fv, sd)
                    rs.append(resumo(rows))
                    custos += cu
                R[(cn, fk, m)] = media(rs)

    print("\nErro do prumo no chao (m): medio nos quadros suspensos | durante o transporte (12-20 s) | vies em Y (<0 = mais LONGE da camera)")
    print(f"{'cenario':18s} {'dFOV':>5s} | " + " | ".join(f"{m:>22s}" for m in METODOS))
    for cn in CEN:
        for fk in FOVS:
            cel = []
            for m in METODOS:
                r = R[(cn, fk, m)]
                cel.append(f"{r['err']:5.2f} {r['err_tr']:5.2f} {r['vies']:+6.2f}   ")
            print(f"{cn:18s} {fk:>5s} | " + " | ".join(f"{c:>22s}" for c in cel))

    print("\nSEGURANCA (zona vermelha U amarela/conservadora): carga real dentro % | pessoas sob carga perdidas | area vermelha / conservadora (m2)")
    print(f"{'cenario':18s} {'dFOV':>5s} | {'atual (sem margem)':>34s} | {'novo (margem conservadora)':>40s}")
    for cn in CEN:
        for fk in FOVS:
            at, nv = R[(cn, fk, "atual")], R[(cn, fk, "novo")]
            print(f"{cn:18s} {fk:>5s} | {at['cob_c']:5.1f}% perdidos {at['perd_c']:3.0f}/{at['n_real']:3.0f} A {at['a_v']:4.1f}/{at['a_c']:4.1f} | "
                  f"{nv['cob_c']:5.1f}% perdidos {nv['perd_c']:3.0f}/{nv['n_real']:3.0f} A {nv['a_v']:4.1f}/{nv['a_c']:4.1f} (so vermelha: {nv['perd_v']:.0f})")

    # ---------------- coeficiente FOV (m/grau) a partir do oraculo ----------------
    xs, ys = [], []
    for fk, fv in FOVS.items():
        xs.append(abs(fv - 75.0))
        ys.append(R[("aproxima", fk, "oraculo")]["err_tr"])
    coef = float(np.polyfit(xs, ys, 1)[0])
    print(f"\nCoeficiente medido (altura EXATA, so efeito do FOV): {coef:.3f} m por grau de FOV errado | config FOV_M_POR_GRAU = {__import__('engine.config', fromlist=['x']).FOV_M_POR_GRAU}")

    # ---------------- criterios ----------------
    falhas, ok = [], []
    def crit(nome, cond, detalhe):
        (ok if cond else falhas).append(f"{nome}: {detalhe}")

    n0 = R[("aproxima", "0", "novo")]
    crit("A. aproxima, FOV certo: erro transporte <= 0,15 m", n0["err_tr"] <= 0.15, f"{n0['err_tr']:.2f} m (atual {R[('aproxima','0','atual')]['err_tr']:.2f}, legado {R[('aproxima','0','legado')]['err_tr']:.2f})")
    crit("A. aproxima, FOV certo: |vies Y| <= 0,07 m", abs(n0["vies"]) <= 0.07, f"{n0['vies']:+.2f} m")
    for cn in CEN:
        n, at = R[(cn, "0", "novo")], R[(cn, "0", "atual")]
        crit(f"B. {cn}, FOV certo: erro medio nao pior que o atual (+0,03)", n["err"] <= at["err"] + 0.03, f"{n['err']:.2f} m (atual {at['err']:.2f})")
    for fk in ("-3", "+3"):
        n, at = R[("aproxima", fk, "novo")], R[("aproxima", fk, "atual")]
        crit(f"C. aproxima, FOV {fk} graus: erro transporte nao pior que o atual (+0,03)", n["err_tr"] <= at["err_tr"] + 0.03, f"{n['err_tr']:.2f} m (atual {at['err_tr']:.2f})")
    for cn in CEN:
        for fk in FOVS:
            n = R[(cn, fk, "novo")]
            crit(f"D. {cn}, FOV {fk}: carga real na zona conservadora >= 98% e 0 pessoas perdidas", n["cob_c"] >= 98.0 and n["perd_c"] == 0,
                 f"{n['cob_c']:.1f}% | perdidas {n['perd_c']:.0f}/{n['n_real']:.0f}")
    ms = 1000 * float(np.mean(custos)) if custos else float("nan")
    crit("E. custo da altura por gancho < 3 ms/quadro", ms < 3.0, f"{ms:.2f} ms (media)")
    print("\n=== CRITERIOS DE ACEITE ===")
    for x in ok:
        print("PASS ", x)
    for x in falhas:
        print("FAIL ", x)
    print(f"\n{len(ok)} passaram, {len(falhas)} falharam")
    sys.exit(1 if falhas else 0)


if __name__ == "__main__":
    main()
