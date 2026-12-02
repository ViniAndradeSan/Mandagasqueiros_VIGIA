# -*- coding: utf-8 -*-
"""Provas das correcoes (guardas do gancho, recalibracao de S, confianca no FOV, cooldown e icada) com falhas INJETADAS.
Sem video: trajetoria do gerador sintetico + classes REAIS do engine/. Sai com codigo 1 se algum criterio falhar.
  python scripts/prova_correcoes.py [--sementes 1] [--passo 3]
'antes' = as mesmas classes com as guardas desligadas (s_max infinito, sem recalibrar, sem rejeicao/histerese/limite de saida).
"""
import argparse, math, sys
from pathlib import Path
import numpy as np
from shapely.geometry import Point

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ)); sys.path.insert(0, str(RAIZ / "scripts"))
sys.argv, _argv = [sys.argv[0]], sys.argv[1:]
import avalia_aproximacao as av                                                     # noqa: E402
from engine import geo3d                                                            # noqa: E402
from engine.fov import avaliar_fov                                                  # noqa: E402
from engine.icada import Icada                                                      # noqa: E402
from engine.evidence import GestorEvidencias                                        # noqa: E402
from engine.risk import calcular_zonas, margem_conservadora_m                       # noqa: E402
from engine import config as C                                                      # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--sementes", type=int, default=1)
ap.add_argument("--passo", type=int, default=3)
ap.add_argument("--ruido", type=float, default=3.0)
A = ap.parse_args(_argv)
W, H, Z0, LW, MEIA, DECK = av.W, av.H, av.Z0, av.LW, av.MEIA, av.DECK
CEN = {"afasta_e_devolve": ((2.6, 2.3), (1.4, 4.2)), "aproxima": ((2.0, 5.8), (2.2, 5.6)), "deposita_longe": ((2.6, 2.3), (3.4, 1.6))}
CACHE = {}
def cena(nome):
    if nome not in CACHE:
        CACHE[nome] = av.cenario(*CEN[nome])
    return CACHE[nome]

def hook_em(q, S):                  # pixel do gancho a S acima do centro da carga (verdade do gabarito)
    return av.proj([[q["x"], q["y"], -(q["zcg"] + S)]])[0]

def simular(fr, fov=75.0, seed=0, hook_fn=None, hook0=None, guardas=True, recal=True, gancho=True, fonte_lente=None,
            tem_lente=False, confirmado=False, passo=3, zonas=False, troca_id=None, forcar=False, n_hist=None):
    rng = np.random.default_rng(seed); nz = A.ruido
    b0 = fr[0]["bbox"]; h0 = hook0 if hook0 is not None else fr[0]["hook"]
    g = geo3d.Geo3D(av.QUAD, (4.0, 6.0), W, H, fov_graus=fov)
    pend = geo3d.Pendulo3D(g, b0, h0, Z0, erro_altura=0.2)
    alt = geo3d.AlturaCarga(g, Z0)
    altg = fus = None
    if gancho:
        if guardas:
            altg = geo3d.AlturaGancho(g, pend.S, Z0, hmax=C.ALTURA_MAX_GANCHO_M, tau=C.TAU_ALTURA_GANCHO_S, vmax=C.V_ICAMENTO_MAX_MS,
                                      resid_max=C.GANCHO_RESIDUO_MAX_PX, s_min=C.S_MIN_M, s_max=C.S_MAX_M, recal=recal,
                                      recal_z_extra=C.S_RECAL_Z_EXTRA_M, recal_desvio=C.S_RECAL_DESVIO_MAX_M, recal_min=C.S_RECAL_MIN_AMOSTRAS)
            fus = geo3d.FusaoAltura(C.LIM_DIVERGENCIA_ALTURA_M, C.GANCHO_DIVERGENCIA_REJEITA_M, C.PESO_GANCHO_CONSENSO, n_hist or C.GANCHO_HISTERESE_N, C.V_SAIDA_ALTURA_MS)
        else:                                                              # 'antes': sem guardas
            altg = geo3d.AlturaGancho(g, pend.S, Z0, hmax=C.ALTURA_MAX_GANCHO_M, tau=C.TAU_ALTURA_GANCHO_S, vmax=C.V_ICAMENTO_MAX_MS,
                                      resid_max=C.GANCHO_RESIDUO_MAX_PX, s_max=1e9, recal=False)
            fus = geo3d.FusaoAltura(C.LIM_DIVERGENCIA_ALTURA_M, 1e9, C.PESO_GANCHO_CONSENSO, 1, 1e9)
    fi = avaliar_fov(g, av.QUAD, (4.0, 6.0), W, fonte_lente, tem_lente, confirmado)
    c0 = ((b0[0] + b0[2]) / 2, (b0[1] + b0[3]) / 2)
    ic = Icada(fr[0]["base"], c0, b0[3], LW)
    ativo = bool(fi["calibrado"] or forcar)                       # politica: gancho so com FOV calibrado/confirmado (senao, sombra)
    ges = GestorEvidencias(30, (10, 10), "/tmp")
    lw0 = b0[2] - b0[0]
    out = dict(t=[], zf=[], zp=[], zt=[], err=[], fonte=[], rej=[], ic=[], susp=[], marg=[], alertas=[], on_gancho=[], area=[], Sv=[])
    hist, Rm, tp = [], 0.0, None
    for q in fr[::passo]:
        b = q["bbox"]; t = q["t"]
        cx, cy = (b[0] + b[2]) / 2 + rng.normal(0, nz), (b[1] + b[3]) / 2 + rng.normal(0, nz); by2 = b[3] + rng.normal(0, nz)
        hk = (q["hook"][0] + rng.normal(0, nz), q["hook"][1] + rng.normal(0, nz))
        if hook_fn is not None:
            hk = hook_fn(q, hk)
        icada = ic.on
        zp = alt.atualizar(cx, cy, lw0, icada); pok = alt.ok
        z, div, fonte, rej, zg, zsomb = zp, 0.0, "prumo", False, None, None
        if altg is not None:
            if not icada:
                altg.reset(); fus.reset()
            else:
                gok = False
                if hk is not None:
                    zg_, gok, _ = altg.atualizar(t, cx, cy, hk, icada, zp, pok); zg = zg_ if gok else None
                zf, divf, fontef, rejf = fus.atualizar(t, zp, pok, zg, gok, altg.versao)
                zsomb, div = zf, divf
                if ativo:
                    z, fonte, rej = zf, fontef, rejf
                else:
                    fonte = "prumo(fov nao calibrado)"
        zc = g.zc_por_altura(cx, cy, z); X, Y, _ = g.ponto(cx, cy, zc)
        hist.append((t, X, Y)); hist[:] = [h_ for h_ in hist if t - h_[0] <= 2.0]
        ref = next((h_ for h_ in hist if t - h_[0] <= 0.5), hist[0])
        vg = ((X - ref[1]) / (t - ref[0]), (Y - ref[2]) / (t - ref[0])) if t - ref[0] > 1e-3 else (0.0, 0.0)
        icada, reanc = ic.atualizar(t, cx, cy, by2, b[3] - b[1], zsomb if zsomb is not None else z, (X, Y))
        if reanc:
            g.definir_prumo(b, Z0); alt = geo3d.AlturaCarga(g, Z0)
            if altg is not None:
                altg.reset(); fus.reset()
            Rm = 0.0
        tan_el = g.elevacao_tan(X, Y, z)
        marg = margem_conservadora_m(fi["incerteza_graus"], div, tan_el)
        verm = amar = None
        if icada and zonas:
            st = pend.estado(t, cx, cy, hk, z, erro_h=0.2)
            pivo, Ra, ext = ((X, Y), 1.0, None) if st is None or st.get("theta_deg") is None else (st["pivo"], st["R"], st["ext"])
            dt = 0.0 if tp is None else t - tp
            Rm = Ra if Ra > Rm else Ra + (Rm - Ra) * math.exp(-dt / C.TAU_DECAI_R_S)
            verm, amar = calcular_zonas(DECK, pivo, (X, Y), Rm, MEIA, vg, ext, marg)
        tp = t
        if zonas:
            ids_red, ids_fora = [], []
            for k, (pxl, sob) in enumerate(q["pessoas"]):
                pid = k + 1
                if troca_id and troca_id[0] <= t and pid == troca_id[1]:
                    pid = 100 + k                                             # rastreador trocou o ID dessa pessoa
                pe = Point(*av.chao(pxl[0] + rng.normal(0, nz), pxl[1] + rng.normal(0, nz))).buffer(C.RAIO_PESSOA_M)
                (ids_red if (icada and verm is not None and pe.intersects(verm)) else ids_fora).append(pid)
            _, novos, _ = ges.exposicao(t, ids_red, ids_fora, True)
            if novos:
                out["alertas"].append((round(t, 2), sorted(novos)))
        out["t"].append(t); out["zf"].append(z); out["zp"].append(zp); out["zt"].append(q["zcg"])
        out["err"].append(math.hypot(X - q["x"], Y - q["y"])); out["fonte"].append(fonte); out["rej"].append(rej)
        out["ic"].append(icada); out["susp"].append(bool(q["susp"])); out["marg"].append(marg)
        out["on_gancho"].append(fus.usando if fus is not None else False)
        out["Sv"].append(float(altg.S) if (altg is not None and altg.S is not None and icada) else float('nan'))
    sv = np.array(out["Sv"], float)
    out["fi"], out["S"] = fi, (float(sv[~np.isnan(sv)][-1]) if (~np.isnan(sv)).any() else None)      # S em USO durante o voo (nao apos o reset do pouso)
    return {k: (np.array(v) if k not in ("fi", "S", "alertas") else v) for k, v in out.items()}


def saltos(o):
    """Maior variacao de z entre quadros CONSECUTIVOS com icada ligado (o instante em que o icada liga nao conta: z sai do repouso)."""
    k = o["ic"][1:] & o["ic"][:-1]
    d = np.abs(np.diff(o["zf"]))[k]
    return float(d.max()) if d.size else 0.0

def transporte(o):
    k = (o["t"] >= 12) & (o["t"] <= 20) & o["susp"]
    return float(o["err"][k].mean()) if k.any() else float("nan")

res = []
def crit(nome, ok, det):
    res.append((ok, nome, det)); print(("PASS  " if ok else "FAIL  ") + nome + " :: " + det)

def main():
    def lim(txt):
        print("LIMITE " + txt)

    ok_fov = dict(confirmado=True)                                 # FOV confirmado: o gancho entra na geometria
    print("=== 2.1 GUARDA DO GANCHO (falhas INJETADAS; gancho ativo = FOV confirmado) ===")
    fr = cena("afasta_e_devolve")
    pisca = lambda q: 10 <= q["t"] <= 13 and int(round(q["t"] * 10)) % 2 == 0
    rapida = lambda q, hk: None if pisca(q) else (hk[0], hk[1] - 111 * min(max((q["t"] - 3.0) / 1.0, 0), 1))     # desliza 111 px DURANTE o icamento
    lenta = lambda q, hk: None if pisca(q) else (hk[0], hk[1] - 111 * min(max((q["t"] - 8.0) / 8.0, 0), 1))      # deriva lenta DEPOIS do prumo congelar
    ant = dep = None
    for nome, kw in (("antes (sem guardas)", dict(guardas=False)), ("depois (guardas)", dict(guardas=True))):
        o = simular(fr, hook_fn=rapida, passo=A.passo, **ok_fov, **kw)
        d = np.abs(o["zf"] - o["zp"])
        print(f"  gancho desliza 111 px no icamento e pisca | {nome:20s}: max |final-prumo| {d.max():5.2f} m | maior salto {saltos(o):5.2f} m | erro transporte {transporte(o):.2f} m")
        if "depois" in nome:
            dep = o
        else:
            ant = o
    crit("2.1a falha detectavel (prumo valido): final a <= 1,0 m do prumo", float(np.abs(dep["zf"] - dep["zp"]).max()) <= 1.0, f"{np.abs(dep['zf'] - dep['zp']).max():.2f} m (antes {np.abs(ant['zf'] - ant['zp']).max():.2f} m)")
    crit("2.1a falha detectavel: nenhum salto > 1 m entre quadros", float(saltos(dep)) <= 1.0, f"{np.abs(np.diff(dep['zf'])).max():.2f} m (antes {np.abs(np.diff(ant['zf'])).max():.2f} m)")
    for nome, kw in (("antes", dict(guardas=False)), ("depois", dict(guardas=True))):
        o = simular(fr, hook_fn=lenta, passo=A.passo, **ok_fov, **kw)
        lim(f"deriva lenta do rastreador DEPOIS do prumo congelar ({nome}): max |final-prumo| {np.abs(o['zf'] - o['zp']).max():.2f} m, erro transporte {transporte(o):.2f} m "
            "-> sem prumo valido nao ha juiz independente; so S plausivel/residuo/histerese/velocidade protegem")
    q0 = fr[0]
    h6 = lambda q, hk: tuple(hook_em(q, 6.0) + np.random.default_rng(int(q["t"] * 100)).normal(0, A.ruido, 2))
    o = simular(fr, hook_fn=h6, hook0=hook_em(q0, 6.0), passo=A.passo, **ok_fov)
    crit("2.1b S aparente de 6 m persistente (caso ine.mp4): gancho desligado, final a <= 0,5 m do prumo", float(np.abs(o["zf"] - o["zp"]).max()) <= 0.5 and o["S"] is None,
         f"S ativo {o['S']}, max |final-prumo| {np.abs(o['zf'] - o['zp']).max():.2f} m, maior salto {saltos(o):.2f} m")
    o = simular(fr, hook0=hook_em(q0, 6.0), passo=A.passo, **ok_fov)
    crit("2.1b S da calibracao implausivel mas gancho depois consistente: recalibra (S ~ 1,95) e o erro fica <= 0,20 m", o["S"] is not None and abs(o["S"] - 1.95) < 0.25 and transporte(o) <= 0.20,
         f"S recalibrado {('%.2f' % o['S']) if o['S'] else 'NAO recalibrou'} m, erro transporte {transporte(o):.2f} m")
    flick = lambda q, hk: None if pisca(q) else hk
    flick = lambda q, hk: None if (10 <= q["t"] <= 16 and int(round(q["t"] * 10)) % 2 == 0) else hk
    o = simular(fr, hook_fn=flick, passo=A.passo, **ok_fov)
    trocas = int(np.sum(np.diff(o["on_gancho"][(o["t"] >= 9) & (o["t"] <= 18)].astype(int)) != 0))
    crit("2.1c histerese: medicao piscando (50% dos quadros) nao alterna a fonte nem salta", trocas <= 2 and saltos(o) <= 0.35,
         f"{trocas} trocas de fonte, maior salto {saltos(o):.2f} m")

    print("\n=== FOV: erro do prumo no chao no transporte (m). atual = so prumo (codigo antes das correcoes) ===")
    tab = {}
    for cn in ("afasta_e_devolve", "aproxima"):
        fr = cena(cn)
        r = {}
        r["atual75"] = np.mean([transporte(simular(fr, 75.0, s, gancho=False, passo=A.passo)) for s in range(A.sementes)])
        r["atual86"] = np.mean([transporte(simular(fr, 86.6, s, gancho=False, passo=A.passo)) for s in range(A.sementes)])
        r["novo75conf"] = np.mean([transporte(simular(fr, 75.0, s, confirmado=True, passo=A.passo)) for s in range(A.sementes)])
        r["novo86geo"] = np.mean([transporte(simular(fr, 86.6, s, fonte_lente="geocalib", tem_lente=True, passo=A.passo)) for s in range(A.sementes)])
        r["novo86conf"] = np.mean([transporte(simular(fr, 86.6, s, confirmado=True, passo=A.passo)) for s in range(A.sementes)])
        tab[cn] = r
        print(f"  {cn:17s} atual FOV75 {r['atual75']:.2f} | FOV86,6 {r['atual86']:.2f}  ||  novo: FOV75 confirmado {r['novo75conf']:.2f} | FOV86,6 GeoCalib {r['novo86geo']:.2f} | FOV86,6 'confirmado' errado {r['novo86conf']:.2f}")
    for cn, r in tab.items():
        crit(f"2.3 {cn}: FOV 75 confirmado, erro <= 0,15 m", r["novo75conf"] <= 0.15, f"{r['novo75conf']:.2f} m (atual {r['atual75']:.2f})")
        crit(f"2.1 {cn}: FOV 86,6 nao confirmado, erro nao pior que o atual", r["novo86geo"] <= r["atual86"] + 0.03, f"{r['novo86geo']:.2f} m contra atual {r['atual86']:.2f} m")
        lim(f"{cn}: se o operador CONFIRMA um FOV errado (86,6 em vez de 75), o erro sobe para {r['novo86conf']:.2f} m (atual {r['atual86']:.2f} m): --fov-confirmado e responsabilidade de quem usa")
    print("  (histerese n_hist, FOV certo, aproxima):", " | ".join(f"n={n}: {np.mean([transporte(simular(cena('aproxima'), 75.0, s, confirmado=True, n_hist=n, passo=A.passo)) for s in range(A.sementes)]):.3f} m" for n in (1, 3, 5)))

    print("\n=== 2.2 RECALIBRAR S: cabo frouxo na calibracao (S medido 0,8 m, verdadeiro 1,95 m), FOV 75 confirmado ===")
    fr = cena("aproxima"); hf = hook_em(fr[0], 0.8)
    e_off = np.mean([transporte(simular(fr, 75.0, s, hook0=hf, recal=False, passo=A.passo, **ok_fov)) for s in range(A.sementes)])
    ons = [simular(fr, 75.0, s, hook0=hf, recal=True, passo=A.passo, **ok_fov) for s in range(A.sementes)]
    e_on = np.mean([transporte(x) for x in ons])
    crit("2.2 FOV verdadeiro: recalibrar S conserta o cabo frouxo (<= 0,20 m e melhor que sem recalibrar)", e_on <= 0.20 and e_on <= e_off + 0.03,
         f"sem recal {e_off:.2f} m | com recal {e_on:.2f} m (S usado {('%.2f' % ons[0]['S']) if ons[0]['S'] else 'nenhum'} m)")
    for fov in (86.6,):
        e0 = np.mean([transporte(simular(fr, fov, s, hook0=hf, recal=False, passo=A.passo, **ok_fov)) for s in range(A.sementes)])
        e1 = np.mean([transporte(simular(fr, fov, s, hook0=hf, recal=True, passo=A.passo, **ok_fov)) for s in range(A.sementes)])
        crit(f"2.2 FOV errado ({fov}, confirmado): recalibrar S nao piora", e1 <= e0 + 0.03, f"sem recal {e0:.2f} m | com recal {e1:.2f} m")

    print("\n=== 2.3 CONFIANCA NO FOV ===")
    g75 = geo3d.Geo3D(av.QUAD, (4.0, 6.0), W, H, fov_graus=75.0); g86 = geo3d.Geo3D(av.QUAD, (4.0, 6.0), W, H, fov_graus=86.1)
    a1 = avaliar_fov(g75, av.QUAD, (4.0, 6.0), W, None, False, confirmado=True)
    crit("2.3 75 graus confirmado: sem aviso/banner, approximate=false, incerteza <= 2", a1["aviso"] is None and a1["aviso_curto"] is None and a1["incerteza_graus"] <= 2.0, f"{a1['fonte']} +-{a1['incerteza_graus']}")
    a2 = avaliar_fov(g86, av.QUAD, (4.0, 6.0), W, "geocalib", True)
    m2 = margem_conservadora_m(a2["incerteza_graus"], 0.0, g86.elevacao_tan(2.0, 3.5, 2.0))
    crit("2.3 86,1 graus GeoCalib nao confirmado: banner e margem >= 0,9 m", a2["aviso"] is not None and bool(a2["aviso_curto"]) and m2 >= 0.9, f"+-{a2['incerteza_graus']}, margem {m2:.2f} m")
    a3 = avaliar_fov(g86, av.QUAD, (4.0, 6.0), W, None, False, confirmado=True)
    crit("2.3 86,1 graus CONFIRMADO: so nota (fora da faixa), sem aviso, approximate=false", a3["aviso"] is None and bool(a3["nota"]), f"nota: {a3['nota']}")
    a4 = avaliar_fov(g75, av.QUAD, (4.0, 6.0), W, None, False)
    crit("2.3 75 graus manual NAO confirmado: aviso e incerteza 10", a4["aviso"] is not None and a4["incerteza_graus"] == 10.0, f"+-{a4['incerteza_graus']}")
    a5 = avaliar_fov(g75, av.QUAD, (4.0, 6.0), W, "tabuleiro lente.json", True)
    crit("2.3 lente de tabuleiro: calibrado, sem aviso", a5["calibrado"] and a5["aviso"] is None, f"{a5['fonte']} +-{a5['incerteza_graus']}")
    a6 = avaliar_fov(g75, av.QUAD, (4.0, 6.0), W, "arquivo lente_camera.json", True)
    crit("2.3 json de lente de origem nao comprovada: NAO e calibrado (10 graus)", (not a6["calibrado"]) and a6["incerteza_graus"] == 10.0, f"{a6['fonte']}")
    crit("2.3 foco x homografia e so diagnostico (incerteza segue so a origem)", all(x["incerteza_graus"] == C.FOV_INCERTEZA_GRAUS[x["fonte"]] for x in (a1, a2, a3, a4, a5, a6)),
         f"diverge {a1['foco_diverge_pct']}% / {a2['foco_diverge_pct']}% sem alterar a incerteza")

    print("\n=== 2.4 COOLDOWN e ICADA (alertas pelo GestorEvidencias real; pessoas do gabarito) ===")
    def janela(fr):
        ts = [q["t"] for q in fr if any(sob for _, sob in q["pessoas"])]
        return (min(ts), max(ts)) if ts else (None, None)
    for rot, kw in (("FOV confirmado (gancho ativo)", dict(confirmado=True)), ("FOV NAO calibrado (gancho em sombra)", dict(fonte_lente="geocalib", tem_lente=True))):
        for cn in ("afasta_e_devolve", "deposita_longe"):
            fr = cena(cn); w0, w1 = janela(fr)
            o = simular(fr, passo=A.passo, zonas=True, **kw)
            pos = [a_ for a_ in o["alertas"] if a_[0] > 28.0]; dentro = [a_ for a_ in o["alertas"] if (w0 - 0.5) <= a_[0] <= (w1 + 1.0)]
            ic_apos = int(np.sum(o["ic"][o["t"] > 28.6])); ic_tr = float(np.mean(o["ic"][(o["t"] >= 4) & (o["t"] <= 24)]))
            print(f"  [{rot}] {cn:17s} evento real {w0:.1f}-{w1:.1f} s | alertas {o['alertas']}")
            crit(f"2.4 {rot} / {cn}: 1 alerta no evento, nenhum depois de 28 s", len(dentro) == 1 and len(pos) == 0, f"no evento {len(dentro)}, depois de 28 s {len(pos)}")
            crit(f"2.4 {rot} / {cn}: icada desliga ao apoiar e nao desliga em voo", ic_apos == 0 and ic_tr >= 0.99, f"ligado apos 28,6 s: {ic_apos} quadros | em voo (4-24 s): {100 * ic_tr:.1f}%")
    fr = cena("afasta_e_devolve"); w0, w1 = janela(fr)
    o = simular(fr, passo=A.passo, zonas=True, troca_id=(w0 + 2.0, 1), **ok_fov)
    crit("2.4 ID trocando no meio do evento (1 -> 101): continua 1 alerta", len([a_ for a_ in o["alertas"] if a_[0] < 28]) == 1, f"alertas {o['alertas']}")
    fr = cena("deposita_longe")
    o = simular(fr, passo=A.passo, zonas=True, gancho=False)
    lim(f"deposita_longe SO COM PRUMO (sem gancho, nem em sombra): icada ligado apos 28,6 s em {int(np.sum(o['ic'][o['t'] > 28.6]))} quadros; alertas {o['alertas']} "
        "-> o apoio precisa de uma altura (gancho ou cabo); so o prumo congela e a zona fantasma continua")

    n_ok = sum(1 for r in res if r[0]); print(f"\n{n_ok} criterios passaram, {len(res) - n_ok} falharam")
    sys.exit(0 if n_ok == len(res) else 1)


if __name__ == "__main__":
    main()
