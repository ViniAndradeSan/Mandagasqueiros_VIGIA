# -*- coding: utf-8 -*-
"""Gera os 4 marcadores ArUco (ids 0-3) da V.I.G.I.A. para imprimir em TAMANHO REAL.

  python gerar_marcadores.py                       # A4, marcador de 15 cm
  python gerar_marcadores.py --papel A3 --lado-cm 22

IMPRESSAO: 100% / "tamanho real" (NAO use "ajustar a pagina"). Depois MEÇA com regua o lado do quadrado PRETO
e use esse valor real em --aruco-lado (em metros). Cole em superficie plana (papelao rigido), fosco, sem dobras.

COMO POSICIONAR NO CHAO (vista de cima), todos com a seta "TOPO" apontando para o MESMO lado (o lado 0-1):
      TOPO ->  0 ------------ 1
               |              |      --aruco-larg = distancia total (borda externa a borda externa), 0 -> 1
               3 ------------ 2      --aruco-comp = distancia total, 1 -> 2
Cubra a area onde as pessoas circulam; quanto maior o retangulo, melhor a escala ao longo de todo o chao.
"""
import argparse
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

DICIONARIO = cv2.aruco.DICT_4X4_50
DPI = 300
PAPEL_CM = {"A4": (21.0, 29.7), "A3": (29.7, 42.0)}


def pagina(id_, lado_cm, papel):
    larg_cm, alt_cm = PAPEL_CM[papel]
    W, H = round(larg_cm / 2.54 * DPI), round(alt_cm / 2.54 * DPI)
    lado_px = round(lado_cm / 2.54 * DPI)
    mk = cv2.aruco.generateImageMarker(cv2.aruco.getPredefinedDictionary(DICIONARIO), id_, lado_px)
    pg = np.full((H, W), 255, np.uint8)
    x0, y0 = (W - lado_px) // 2, (H - lado_px) // 2
    pg[y0:y0 + lado_px, x0:x0 + lado_px] = mk
    cv2.putText(pg, f"V.I.G.I.A.  marcador ID {id_}  |  lado = {lado_cm:g} cm  |  imprimir a 100%",
                (60, 90), cv2.FONT_HERSHEY_SIMPLEX, 1.4, 0, 3)
    cv2.putText(pg, "^ TOPO (apontar todos para o mesmo lado)", (60, y0 - 60), cv2.FONT_HERSHEY_SIMPLEX, 1.3, 0, 3)
    return pg


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--papel", choices=list(PAPEL_CM), default="A4")
    ap.add_argument("--lado-cm", type=float, default=15.0)
    ap.add_argument("--saida", default="marcadores_vigia")
    a = ap.parse_args()
    curto = min(PAPEL_CM[a.papel])
    maximo = curto * 0.75                       # o marcador precisa de uma margem branca >= 1 celula (lado/6) em volta
    if a.lado_cm > maximo:
        raise SystemExit(f"Em {a.papel} o maior marcador com margem branca suficiente e {maximo:.1f} cm. "
                         "Use --lado-cm menor ou --papel A3.")
    out = Path(a.saida)
    out.mkdir(parents=True, exist_ok=True)
    paginas = []
    for i in range(4):
        pg = pagina(i, a.lado_cm, a.papel)
        cv2.imwrite(str(out / f"marcador_{i}.png"), pg)
        paginas.append(Image.fromarray(pg).convert("L"))
    pdf = out / "marcadores_vigia.pdf"
    paginas[0].save(pdf, save_all=True, append_images=paginas[1:], resolution=DPI)
    print(f"Gerado: {pdf}  (4 paginas, {a.papel}, marcador de {a.lado_cm:g} cm)")
    print("Imprima a 100%, meça o lado do quadrado preto e use --aruco-lado <metros>.")


if __name__ == "__main__":
    main()
