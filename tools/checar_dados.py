#!/usr/bin/env python3
"""checar_dados.py - gate de qualidade do site (roda ANTES de todo deploy).

Verifica o contrato compacto gerado por tools/exportar_web.py:
  - JSON valido, <= 600 KB, frames com t crescente e t0 == 0;
  - meta.w/h coerentes com o espaco de coordenadas;
  - nenhum poligono absurdo (|coord| > 20000);
  - midias existem, nao estao vazias e respeitam os limites de tamanho;
  - clipe de cada alerta existe;
  - cam-patio: exatamente 1 alerta em 13,9-19,6 s e nenhum depois de 28 s;
  - linha do tempo bem formada e cobrindo a duracao.

Uso: python tools/checar_dados.py [--raiz web/public]
"""
import argparse
import json
import sys
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raiz", default="web/public")
    a = ap.parse_args()

    raiz = Path(a.raiz)
    erros = []

    def falha(m):
        erros.append(m)
        print("FALHA:", m)

    arquivos = sorted((raiz / "data").glob("cam-*.json"))
    if not arquivos:
        falha(f"nenhum data/cam-*.json em {raiz}")

    for f in arquivos:
        try:
            d = json.loads(f.read_text(encoding="utf8"))
        except Exception as exc:  # noqa: BLE001
            falha(f"{f.name}: JSON invalido ({exc})")
            continue

        cam = d.get("meta", {}).get("id", f.stem)
        frames, alertas = d.get("frames") or [], d.get("alertas") or []

        # --- frames ---
        ts = [x.get("t") for x in frames]
        if not frames:
            falha(f"{cam}: sem frames")
        if ts != sorted(ts):
            falha(f"{cam}: t nao crescente")
        if ts and ts[0] != 0:
            falha(f"{cam}: frames[0].t != 0 ({ts[0]})")
        if len(set(ts)) != len(ts):
            falha(f"{cam}: timestamps duplicados")

        # --- dimensoes ---
        w, h = d.get("meta", {}).get("w"), d.get("meta", {}).get("h")
        if not (isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0):
            falha(f"{cam}: meta.w/h ausente ou invalido ({w}x{h})")

        # --- poligonos ---
        for fr in frames:
            for z in fr.get("z", []):
                for poly in z.get("poly", []):
                    if len(poly) < 3:
                        falha(f"{cam}: poligono com <3 pontos t={fr.get('t')}")
                    if any(abs(c) > 20000 for pt in poly for c in pt):
                        falha(f"{cam}: poligono absurdo t={fr.get('t')}")

        # --- midias ---
        meta = d.get("meta", {})
        midias = [(meta.get("video"), 12_000_000), (meta.get("thumb"), 1_000_000)]
        for al in alertas:
            if al.get("clip"):
                midias.append((al["clip"], 3_000_000))
        for rel, limite in midias:
            if not rel:
                falha(f"{cam}: referencia de midia ausente")
                continue
            p = raiz / rel
            if not p.is_file() or p.stat().st_size == 0:
                falha(f"{cam}: {rel} ausente/vazio")
            elif p.stat().st_size > limite:
                falha(f"{cam}: {rel} > {limite // 1_000_000} MB")

        # --- tamanho do json ---
        if f.stat().st_size > 600_000:
            falha(f"{cam}: json > 600 KB ({f.stat().st_size} bytes)")

        # --- linha do tempo ---
        lt = d.get("linha_tempo") or []
        if not lt:
            falha(f"{cam}: linha_tempo vazia")
        else:
            if lt[0][0] != 0:
                falha(f"{cam}: linha_tempo nao comeca em 0")
            if lt[-1][1] < (frames[-1]["t"] if frames else 0):
                falha(f"{cam}: linha_tempo nao cobre o ultimo frame")
            for i, seg in enumerate(lt):
                if len(seg) != 3 or seg[0] >= seg[1]:
                    falha(f"{cam}: segmento invalido na linha_tempo: {seg}")
                if i and lt[i - 1][1] != seg[0]:
                    falha(f"{cam}: buraco/sobreposicao na linha_tempo em {seg[0]}")
                if seg[2] not in ("ok", "yellow", "red", "apoiada"):
                    falha(f"{cam}: estado desconhecido na linha_tempo: {seg[2]}")

        # --- alertas esperados do patio ---
        if cam == "cam-patio":
            a_ts = [x["t"] for x in alertas]
            if sum(13900 <= t <= 19600 for t in a_ts) != 1:
                falha("cam-patio: esperado 1 alerta em 13,9-19,6 s")
            if any(t > 28000 for t in a_ts):
                falha("cam-patio: alerta depois de 28 s")

    print("OK" if not erros else f"{len(erros)} falha(s)")
    sys.exit(1 if erros else 0)


if __name__ == "__main__":
    main()
