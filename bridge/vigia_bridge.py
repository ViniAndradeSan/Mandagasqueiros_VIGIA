#!/usr/bin/env python3
"""Bridge V.I.G.I.A. — PC da mesa -> Vercel.

Lê a API local (127.0.0.1:8000) e publica um FrameView compacto + alertas em
POST /api/ingest. O vídeo nunca sai do notebook: só telemetria (IDs, caixas,
zonas e leituras). Se a internet cair, a ponte apenas registra e tenta de novo.

Uso (PowerShell):
  $env:VIGIA_INGEST_URL="https://vigia-demo.vercel.app/api/ingest"
  $env:VIGIA_INGEST_TOKEN="<token>"
  python bridge/vigia_bridge.py --cam mesa-ao-vivo --w 640 --h 480

O upload opcional de clipes (B11) usa o mesmo Bearer e o Blob da Vercel.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from pathlib import Path

API = "http://127.0.0.1:8000/api/v1"


def get_json(path: str, **params):
    url = f"{API}/{path}"
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(req, timeout=2.0) as r:
        return json.loads(r.read().decode("utf8"))


def post_json(url: str, token: str, corpo: dict) -> tuple[int, str]:
    raw = json.dumps(corpo, separators=(",", ":")).encode("utf8")
    req = urllib.request.Request(
        url,
        data=raw,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "Content-Length": str(len(raw)),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=5.0) as r:
            return r.status, r.read(200).decode("utf8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(200).decode("utf8", "replace")


def get_bytes(url: str, token: str | None = None) -> tuple[int, bytes]:
    hdr = {"Authorization": f"Bearer {token}"} if token else {}
    req = urllib.request.Request(url, headers=hdr)
    try:
        with urllib.request.urlopen(req, timeout=3.0) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read(200)


def post_bytes(url: str, token: str, dados: bytes) -> tuple[int, str]:
    req = urllib.request.Request(
        url,
        data=dados,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "video/mp4",
            "Content-Length": str(len(dados)),
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15.0) as r:
            return r.status, r.read(300).decode("utf8", "replace")
    except urllib.error.HTTPError as e:
        return e.code, e.read(300).decode("utf8", "replace")


def run_ativo(cam: str):
    runs = get_json("runs")
    if isinstance(runs, dict):
        runs = runs.get("runs", runs.get("items", []))
    cand = [
        r
        for r in runs
        if r.get("camera_id") == cam and not r.get("finished_at")
    ]
    return max(cand, key=lambda r: r.get("created_at", "")) if cand else None


def dentro(pt, polys) -> bool:
    x, y = pt
    for poly in polys:
        ok, n = False, len(poly)
        for i in range(n):
            x1, y1 = poly[i]
            x2, y2 = poly[(i + 1) % n]
            if (y1 > y) != (y2 > y) and x < (
                (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-9) + x1
            ):
                ok = not ok
        if ok:
            return True
    return False


def para_view(fr: dict, w: int, h: int) -> dict:
    v = fr.get("vision") or {}
    rk = fr.get("risk") or {}
    rr = rk.get("risk") or {}
    dep = fr.get("depth") or {}
    verm = set(rr.get("person_ids") or []) if rr.get("level") == "red" else set()
    nao = set(rk.get("unassessed_person_ids") or [])
    zonas = [
        {
            "l": "r" if z.get("level") == "red" else "y",
            "poly": [[[round(x), round(y)] for x, y in p] for p in (z.get("polygon") or [])],
        }
        for z in (rk.get("zones") or [])
    ]
    amar = [p for z in zonas if z["l"] == "y" for p in z["poly"]]
    pes = []
    for p in v.get("people") or []:
        n = (
            "u"
            if p["id"] in nao
            else "r"
            if p["id"] in verm
            else "y"
            if dentro(p.get("foot_point") or [0, 0], amar)
            else "g"
        )
        pes.append(
            {
                "id": p["id"],
                "bbox": [round(c) for c in p.get("bbox") or [0, 0, 0, 0]],
                "pe": [round(c) for c in p.get("foot_point") or [0, 0]],
                "nivel": n,
            }
        )
    ld = v.get("load") or {}
    hk = v.get("hook") or {}
    fov = fr.get("fov") or {}
    return {
        "t": fr.get("timestamp_ms", 0),
        "w": w,
        "h": h,
        "pessoas": pes,
        "zonas": zonas,
        "carga": ld.get("bbox") if ld.get("status") == "tracking" else None,
        "gancho": hk.get("point") if hk.get("status") == "tracking" else None,
        "estado": rr.get("status", "indeterminate"),
        "nivel": rr.get("level", "none"),
        "sinais": rk.get("signals") or [],
        "tec": {
            "z": dep.get("final_m"),
            "zp": dep.get("prumo_m"),
            "zg": dep.get("gancho_m"),
            "src": dep.get("fonte_altura"),
            "S": dep.get("S_gancho_m"),
            "m": fr.get("margem_conservadora_m"),
        },
        "fov": {
            k: fov.get(k)
            for k in ("graus", "fonte", "calibrado", "incerteza_graus", "aviso")
        },
        "semImagem": False,
    }


def recodificar_480(origem: Path, destino: Path) -> bool:
    """Reencoda para 480p se o clipe local for grande demais para a Vercel."""
    import subprocess

    try:
        subprocess.run(
            [
                "ffmpeg", "-y", "-loglevel", "error", "-i", str(origem),
                "-vf", "scale=-2:480", "-c:v", "libx264", "-crf", "28",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-an", str(destino),
            ],
            check=True,
            timeout=30,
        )
        return destino.is_file()
    except Exception as e:  # noqa: BLE001
        print("ponte: ffmpeg falhou:", e)
        return False


class Clipes:
    """Fila de uploads em background; não segura a telemetria."""

    def __init__(self, token: str, clip_url: str):
        self.token = token
        self.clip_url = clip_url
        self.lock = threading.Lock()
        self.fila: deque[tuple[str, str, int]] = deque()
        self.em_andamento: set[str] = set()
        self.vistas: set[str] = set()
        self.thread = threading.Thread(target=self._loop, daemon=True)
        self.thread.start()

    def agendar(self, event_id: str, run_id: str) -> None:
        with self.lock:
            if event_id in self.vistas:
                return
            self.vistas.add(event_id)
            self.fila.append((event_id, run_id, 0))

    def _loop(self) -> None:
        while True:
            try:
                with self.lock:
                    item = self.fila.popleft() if self.fila else None
                if not item:
                    time.sleep(0.5)
                    continue
                event_id, run_id, tentativa = item
                self._tentar(event_id, run_id, tentativa)
            except Exception as e:  # noqa: BLE001
                print("ponte: fila de clipe:", type(e).__name__, e)

    def _tentar(self, event_id: str, run_id: str, tentativa: int) -> None:
        url = (
            f"{API}/alerts/{urllib.parse.quote(event_id)}/clip?"
            + urllib.parse.urlencode({"run_id": run_id})
        )
        try:
            status, dados = get_bytes(url)
        except Exception as e:  # noqa: BLE001
            status, dados = 0, str(e).encode()
        if status == 200 and dados:
            if len(dados) > 4_000_000:
                tmp = Path(f".vigia-clip-{event_id[:12]}.mp4")
                tmp.write_bytes(dados)
                menor = tmp.with_suffix(".480.mp4")
                if recodificar_480(tmp, menor):
                    dados = menor.read_bytes()
                tmp.unlink(missing_ok=True)
                menor.unlink(missing_ok=True)
                if len(dados) > 4_000_000:
                    print("ponte: clipe grande demais, mantendo na mesa:", event_id[:8])
                    return
            st, resp = post_bytes(
                f"{self.clip_url}?id={urllib.parse.quote(event_id)}",
                self.token,
                dados,
            )
            print("ponte: clipe", event_id[:8], st, resp[:120])
            return
        if tentativa < 10:
            time.sleep(2.0)
            with self.lock:
                self.fila.append((event_id, run_id, tentativa + 1))
        else:
            print("ponte: clipe indisponível após 10 tentativas:", event_id[:8])


class Snapshots:
    """Publica a imagem processada da execução local no Blob da Vercel."""

    def __init__(self, token: str, snapshot_url: str):
        self.token = token
        self.snapshot_url = snapshot_url
        self.url_publica: str | None = None
        self.ultima = b""

    def atualizar(self, run_id: str) -> str | None:
        status, dados = get_bytes(
            f"{API}/snapshot?" + urllib.parse.urlencode({"run_id": run_id}),
        )
        if status != 200 or not dados or dados == self.ultima:
            return self.url_publica
        self.ultima = dados
        upload_id = f"live-{run_id[:12]}"
        st, resp = post_bytes(
            f"{self.snapshot_url}?id={urllib.parse.quote(upload_id)}",
            self.token,
            dados,
        )
        if st != 200:
            print("ponte: snapshot", st, resp[:120])
            return self.url_publica
        try:
            body = json.loads(resp)
            self.url_publica = body.get("url")
        except Exception:
            self.url_publica = None
        return self.url_publica


def main() -> None:
    global API
    ap = argparse.ArgumentParser()
    ap.add_argument("--cam", default="mesa-ao-vivo")
    ap.add_argument("--w", type=int, required=True)
    ap.add_argument("--h", type=int, required=True)
    ap.add_argument("--hz", type=float, default=2.0)
    ap.add_argument("--snapshot-url", default=os.environ.get("VIGIA_SNAPSHOT_URL", ""))
    ap.add_argument("--api", default=API)
    a = ap.parse_args()

    API = a.api.rstrip("/")

    url = os.environ.get("VIGIA_INGEST_URL", "").strip()
    token = os.environ.get("VIGIA_INGEST_TOKEN", "").strip()
    if not url or not token:
        print("defina VIGIA_INGEST_URL e VIGIA_INGEST_TOKEN", file=sys.stderr)
        raise SystemExit(2)

    clip_url = os.environ.get("VIGIA_CLIP_URL", "").strip()
    if not clip_url:
        clip_url = url.replace("/ingest", "/clip") if "/ingest" in url else ""
    clipes = Clipes(token, clip_url) if clip_url else None
    if not clipes:
        print("ponte: sem URL de clipe; alertas ficam sem botão de clipe")

    snap_url = a.snapshot_url.strip() or os.environ.get("VIGIA_SNAPSHOT_URL", "").strip()
    snapshots = Snapshots(token, snap_url) if snap_url else None

    vistos: set[str] = set()
    run = None
    print(f"ponte: {API} -> {url} · cam={a.cam} · {a.w}x{a.h} · {a.hz} Hz")
    while True:
        t0 = time.time()
        try:
            if not run:
                run = run_ativo(a.cam)
            if run:
                rid = run["run_id"]
                lt = get_json("telemetry/latest", run_id=rid)
                snapshot_url_publica = snapshots.atualizar(rid) if snapshots else None
                corpo: dict = {"run_id": rid, "cam": a.cam, "alertas": []}
                if not lt.get("stale") and not lt.get("run_finished"):
                    tele = lt.get("telemetry") or {}
                    if tele.get("frame"):
                        view = para_view(tele["frame"], a.w, a.h)
                        if snapshot_url_publica:
                            view["snapshot_url"] = snapshot_url_publica
                        corpo["frame"] = view

                for rec in get_json("alerts", run_id=rid, limit=20):
                    eid = rec.get("event_id")
                    if not eid or eid in vistos:
                        continue
                    vistos.add(eid)
                    e = rec.get("event") or {}
                    alerta = {
                        "id": eid,
                        "t": e.get("timestamp_ms", 0),
                        "pessoas": e.get("person_ids") or [],
                        "nivel": e.get("level", "red"),
                        "sinais": e.get("signals") or [],
                        "clip": None,
                    }
                    corpo["alertas"].append(alerta)
                    if clipes:
                        clipes.agendar(eid, rid)

                if "frame" in corpo or corpo["alertas"]:
                    status, resp = post_json(url, token, corpo)
                    if status != 200:
                        print("ponte: ingest", status, resp[:160])

                if snapshots and not lt.get("stale"):
                    snapshots.atualizar(rid)

                if lt.get("run_finished"):
                    run = None
            else:
                print("ponte: aguardando run ativo de", a.cam)
        except Exception as e:  # noqa: BLE001
            print("ponte:", type(e).__name__, e)
            run = None
        time.sleep(max(0.0, 1.0 / max(a.hz, 0.2) - (time.time() - t0)))


if __name__ == "__main__":
    main()
