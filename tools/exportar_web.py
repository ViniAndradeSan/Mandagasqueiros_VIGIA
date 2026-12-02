#!/usr/bin/env python3
"""exportar_web.py - frames.jsonl + alertas.json + resumo.json -> data/<cam>.json

Uso (plano v2, B3):
  python tools/exportar_web.py --entrada web_saida/patio --cam cam-patio \
      --video "sintetico(1).mp4" --thumb-ini 9
  python tools/exportar_web.py --entrada web_saida/offshore --cam cam-offshore \
      --video ine.mp4 --thumb-ini 6

Opcoes relevantes:
  --eventos  caminho do eventos.json (default: <entrada>/eventos.json, se existir)
  --saida    raiz do site (default: web/public)

Nao corrige lente: se o calib tiver "lente", o motor processou o quadro
corrigido e o --video precisa ser o video ja corrigido (plano B3.3). O script
avisa, mas nao tenta adivinhar.
"""
import argparse
import json
import subprocess
from pathlib import Path

# Poligonos do motor podem ter centenas de pontos (envelope de balanco). A 720p,
# 2.5 px e invisivel e derruba o JSON de ~2.3 MB para ~0.5 MB (gate do B3).
EPS_SIMPLIFICAR = 3.0


def dentro(pt, polys):
    """Point-in-polygon (ray casting) para uma lista de poligonos."""
    x, y = pt
    for poly in polys:
        ok, n = False, len(poly)
        for i in range(n):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1:
                ok = not ok
        if ok:
            return True
    return False


def r(v):
    return None if v is None else round(v, 2)


def simplificar(poly, eps=EPS_SIMPLIFICAR):
    """Reduz o numero de pontos do poligono sem mudar a forma visivel."""
    pts = [[float(x), float(y)] for x, y in poly]
    if len(pts) < 4:
        return [[int(round(x)), int(round(y))] for x, y in pts]
    try:
        import cv2  # type: ignore
        import numpy as np  # type: ignore

        a = np.asarray(pts, dtype=np.float32)
        if len(a) > 2 and bool((a[0] == a[-1]).all()):
            a = a[:-1]
        if len(a) < 3:
            return a.astype(int).tolist()
        out = cv2.approxPolyDP(a.reshape(-1, 1, 2), eps, True).reshape(-1, 2)
        if len(out) < 3:                 # poligono degenerado: nao simplifica
            out = a
        return [[int(round(x)), int(round(y))] for x, y in out]
    except Exception:
        return [[int(round(x)), int(round(y))] for x, y in pts]


def compactar(fr):
    vis, risk = fr.get("vision", {}), fr.get("risk", {})
    dep, rr = fr.get("depth") or {}, risk.get("risk", {})
    vermelhos = set(rr.get("person_ids", [])) if rr.get("level") == "red" else set()
    nao_aval = set(risk.get("unassessed_person_ids", []))
    zonas = [
        {
            "l": "r" if z["level"] == "red" else "y",
            "poly": [[[round(x), round(y)] for x, y in p] for p in z["polygon"]],
        }
        for z in risk.get("zones", [])
    ]
    amarelas = [p for z in zonas if z["l"] == "y" for p in z["poly"]]
    pessoas = []
    for p in vis.get("people", []):
        pid = p["id"]
        x1, y1, x2, y2 = p["bbox"]
        fx, fy = p["foot_point"]
        if pid in nao_aval:
            n = "u"
        elif pid in vermelhos:
            n = "r"
        elif dentro((fx, fy), amarelas):
            n = "y"
        else:
            n = "g"
        pessoas.append(
            [pid, round(x1), round(y1), round(x2), round(y2), round(fx), round(fy), n]
        )
    # Classificacao acima usa o poligono ORIGINAL; so a saida e simplificada.
    zonas_out = [{"l": z["l"], "poly": [simplificar(p) for p in z["poly"]]} for z in zonas]
    load, hook = vis.get("load") or {}, vis.get("hook") or {}
    return {
        "t": int(fr["timestamp_ms"]),
        "p": pessoas,
        "z": zonas_out,
        "L": [round(v) for v in load["bbox"]] if load.get("status") == "tracking" else None,
        "H": [round(v) for v in hook["point"]]
        if hook.get("status") == "tracking" and hook.get("point")
        else None,
        "st": rr.get("status"),
        "lv": rr.get("level"),
        "ids": rr.get("person_ids", []),
        "sg": risk.get("signals", []),
        "d": {
            "z": r(dep.get("final_m")),
            "zp": r(dep.get("prumo_m")),
            "zg": r(dep.get("gancho_m")),
            "src": dep.get("fonte_altura"),
            "S": r(dep.get("S_gancho_m")),
        },
        "m": r(fr.get("margem_conservadora_m")),
    }


def _estado(f):
    if f["lv"] == "red" and f["st"] == "intrusion_detected":
        return "red"
    if any(p[7] == "y" for p in f["p"]):
        return "yellow"
    return "ok"


def _consolidar(seg, gap_ms=1000, min_ms=300):
    """Estabiliza o semaforo: funde buracos curtos entre estados iguais e descarta blips."""
    seg = [list(s) for s in seg]
    i = 1
    while i < len(seg) - 1:
        if seg[i][1] - seg[i][0] < gap_ms and seg[i - 1][2] == seg[i + 1][2]:
            seg[i - 1][1] = seg[i + 1][1]
            del seg[i : i + 2]
            i = max(1, i - 1)
        else:
            i += 1
    mudou = True
    while mudou and len(seg) > 1:
        mudou = False
        for i, s in enumerate(seg):
            if s[1] - s[0] >= min_ms:
                continue
            cand = []
            if i > 0:
                cand.append((seg[i - 1][1] - seg[i - 1][0], i - 1))
            if i + 1 < len(seg):
                cand.append((seg[i + 1][1] - seg[i + 1][0], i + 1))
            if not cand:
                continue
            _, j = max(cand)
            if j < i:
                seg[j][1] = s[1]
            else:
                seg[j][0] = s[0]
            seg.pop(i)
            mudou = True
            break
    out = []
    for s in seg:
        if out and out[-1][2] == s[2]:
            out[-1][1] = s[1]
        else:
            out.append(s)
    return out


def linha_tempo(frames, eventos=()):
    """Verde/amarelo/vermelho derivados dos frames + trechos curados (ex. apoiada)."""
    seg, atual, ini = [], None, 0
    for f in frames:
        e = _estado(f)
        if e != atual:
            if atual is not None:
                seg.append([ini, f["t"], atual])
            atual, ini = e, f["t"]
    if atual is not None:
        seg.append([ini, frames[-1]["t"], atual])
    seg = _consolidar(seg)
    if not eventos:
        return seg

    fim = frames[-1]["t"]
    evs = [(int(e[0]), int(e[1]), str(e[2])) for e in eventos if len(e) >= 3]
    bounds = {0, fim}
    for s in seg:
        bounds.update((int(s[0]), int(s[1])))
    for a, b, _ in evs:
        bounds.update((a, b))
    bounds = sorted(x for x in bounds if 0 <= x <= fim)

    out = []
    for a, b in zip(bounds, bounds[1:]):
        if b <= a:
            continue
        estado = next((lbl for ia, ib, lbl in evs if ia <= a < ib), None)
        if estado is None:
            estado = next((s[2] for s in seg if s[0] <= a < s[1]), None)
        if estado is None:
            estado = seg[-1][2] if seg else "ok"
        if out and out[-1][2] == estado:
            out[-1][1] = b
        else:
            out.append([a, b, estado])
    return out


def dimensoes(video, calib):
    """Dimensoes do espaco de coordenadas do motor; nunca confiar no nome da chave."""
    for k in ("w", "largura", "width", "W"):
        if isinstance(calib.get(k), (int, float)):
            return int(calib[k])
    c = calib.get("calibration") or {}
    for k in ("w", "largura", "width", "image_width"):
        if isinstance(c.get(k), (int, float)):
            return int(c[k])
    try:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(str(video))
        w, h = int(cap.get(3)), int(cap.get(4))
        cap.release()
        if w and h:
            return w, h
    except Exception:
        pass
    raise SystemExit(f"nao consegui descobrir w/h de {video}; informe no calib")


def fps_video(video, default=30.0):
    try:
        import cv2  # type: ignore

        cap = cv2.VideoCapture(str(video))
        fps = float(cap.get(5) or 0)
        cap.release()
        return fps or default
    except Exception:
        return default


def achar_clip(ent, clip):
    """O alertas.json pode trazer caminho relativo a raiz, absoluto ou so o nome."""
    if not clip:
        return None
    p = Path(str(clip).replace("\\", "/"))
    candidatos = [p, ent / p, ent / "clipes" / p.name, Path.cwd() / p, ent / p.name]
    for c in candidatos:
        try:
            if c.is_file() and c.stat().st_size > 0:
                return c
        except OSError:
            continue
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--entrada", required=True)
    ap.add_argument("--cam", required=True)
    ap.add_argument("--video", required=True)
    ap.add_argument("--saida", default="web/public")
    ap.add_argument("--thumb-ini", type=float, default=0)
    ap.add_argument("--eventos", default=None)
    a = ap.parse_args()

    ent, out = Path(a.entrada), Path(a.saida)
    (out / "data").mkdir(parents=True, exist_ok=True)
    (out / "media" / "clipes").mkdir(parents=True, exist_ok=True)
    video = Path(a.video)

    # ---- frames ----
    frames = [
        compactar(json.loads(l))
        for l in (ent / "frames.jsonl").open(encoding="utf8")
        if l.strip()
    ]
    frames.sort(key=lambda f: f["t"])
    if not frames:
        raise SystemExit("frames.jsonl vazio")

    resumo = json.loads((ent / "resumo.json").read_text(encoding="utf8"))
    alertas_raw = json.loads((ent / "alertas.json").read_text(encoding="utf8"))
    calib_path = next(iter(sorted(ent.glob("*_calib.json"))), None)
    calib = json.loads(calib_path.read_text(encoding="utf8")) if calib_path else {}
    if calib.get("lente"):
        raise SystemExit(
            "calib tem 'lente': o motor processou o quadro corrigido. Passe o video "
            "corrigido em --video (plano B3.3); nao vou exportar um overlay desalinhado."
        )

    w, h = dimensoes(video, calib)
    fps = fps_video(video, 30.0)
    fov = next(
        (
            json.loads(l).get("fov")
            for l in (ent / "frames.jsonl").open(encoding="utf8")
            if l.strip()
        ),
        None,
    )

    # ---- eventos curados (ex.: apoiada) ----
    ev_path = Path(a.eventos) if a.eventos else ent / "eventos.json"
    eventos = []
    if ev_path.is_file():
        ev = json.loads(ev_path.read_text(encoding="utf8"))
        eventos = ev.get("eventos", ev) if isinstance(ev, dict) else ev

    # ---- midia (720p, faststart, sem audio) ----
    dst = out / "media" / f"{a.cam}.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-i", str(video),
            "-vf", "scale=-2:720", "-c:v", "libx264", "-crf", "26",
            "-preset", "slow", "-pix_fmt", "yuv420p", "-movflags", "+faststart",
            "-an", str(dst),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error", "-ss", str(a.thumb_ini), "-t", "9",
            "-i", str(video), "-vf", "scale=-2:360", "-c:v", "libx264", "-crf", "30",
            "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
            str(out / "media" / f"{a.cam}.thumb.mp4"),
        ],
        check=True,
    )

    alertas = []
    for i, al in enumerate(
        alertas_raw if isinstance(alertas_raw, list) else alertas_raw.get("alertas", []), 1
    ):
        ev = al.get("event", al)
        clip_src = achar_clip(ent, ev.get("clip"))
        clip_rel = None
        if clip_src:
            clip_rel = f"media/clipes/{a.cam}_alerta_{i:02d}.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-loglevel", "error", "-i", str(clip_src),
                    "-vf", "scale=-2:480", "-c:v", "libx264", "-crf", "28",
                    "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an",
                    str(out / clip_rel),
                ],
                check=True,
            )
        alertas.append(
            {
                "id": f"alerta_{i:02d}",
                "t": ev["timestamp_ms"],
                "pessoas": ev["person_ids"],
                "nivel": ev["level"],
                "sinais": ev.get("signals", []),
                "raio_balanco_m": ev.get("swing_radius_m"),
                "assessment": ev.get("assessment"),
                "clip": clip_rel,
            }
        )

    doc = {
        "meta": {
            "id": a.cam,
            "video": f"media/{a.cam}.mp4",
            "thumb": f"media/{a.cam}.thumb.mp4",
            "thumb_ini": a.thumb_ini,
            "w": w,
            "h": h,
            "fps": round(fps, 3),
            "duracao_s": round(frames[-1]["t"] / 1000, 1),
            "fov": {
                k: (fov or {}).get(k)
                for k in ("graus", "fonte", "calibrado", "incerteza_graus", "aviso")
            },
            "motor": {
                "fps_medio": resumo.get("fps_medio"),
                "modelo": resumo.get("modelo"),
                "imgsz": resumo.get("imgsz"),
            },
        },
        "frames": frames,
        "alertas": alertas,
        "resumo": {
            "frames": resumo.get("frames"),
            "alertas_criticos": resumo.get("alertas_criticos"),
            "fps_medio": resumo.get("fps_medio"),
            "pct_indeterminado": resumo.get("pct_indeterminado"),
            "angulo_max_deg": resumo.get("angulo_max_observado_deg"),
        },
        "linha_tempo": linha_tempo(frames, eventos),
    }
    (out / "data" / f"{a.cam}.json").write_text(
        json.dumps(doc, separators=(",", ":"), ensure_ascii=False), encoding="utf8"
    )
    print(
        "ok",
        a.cam,
        len(frames),
        "frames",
        len(alertas),
        "alertas",
        f"{w}x{h}",
        f"{fps:.1f}fps",
    )


if __name__ == "__main__":
    main()
