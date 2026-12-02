"""Valida o modo camera em tempo real, com falha de stream programavel.

Nao substitui teste com hardware: injeta um `capture_factory` que le um video
conhecido no ritmo de uma camera (ex.: 30 fps) e, opcionalmente, para de
entregar quadros por alguns segundos para exercitar o estado `sem_imagem`.

Uso (na raiz do projeto, com a calibracao copiada para <saida>/<nome>_calib.json):

  python scripts/valida_live_controlado.py --saida validacao/live --calib-nome live \
      --max-frames 130

  # simula queda de 6 s apos 120 quadros e publica na API
  python scripts/valida_live_controlado.py --saida validacao/live_falha --calib-nome live-falha \
      --max-frames 170 --falha-apos 120 --falha-s 6 --timeout-sem-imagem 3 \
      --api-url http://127.0.0.1:8000 --camera-id live-falha

O video e lido em sequencia; o consumidor continua descartando quadros antigos
(fila de 1 quadro), como em uma camera real mais rapida que o processamento.
"""
import argparse
import sys
import time

import cv2

import engine.pipeline as pipeline
from engine.source import FonteAoVivo


class _Estado:
    def __init__(self, falha_apos=None):
        self.n = 0
        self.falha_apos = falha_apos
        self.inicio_falha = None


_EST = _Estado()


class _CapturaPaced:
    """Camera simulada: entrega no ritmo de `fps` e pode ficar offline."""

    def __init__(self, caminho, fps, falha_s):
        self._cap = cv2.VideoCapture(caminho)
        self._dt = 1.0 / max(1.0, float(fps))
        self._falha_s = float(falha_s)

    def isOpened(self):
        return self._cap.isOpened()

    def set(self, *args):
        return self._cap.set(*args)

    def read(self):
        if _EST.falha_apos is not None and _EST.n >= _EST.falha_apos:
            if _EST.inicio_falha is None:
                _EST.inicio_falha = time.monotonic()
            if time.monotonic() - _EST.inicio_falha < self._falha_s:
                time.sleep(self._dt)
                return False, None
        ok, frame = self._cap.read()
        if ok:
            _EST.n += 1
        time.sleep(self._dt)
        return ok, frame

    def release(self):
        self._cap.release()


def main():
    global _EST
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--video", default="sintetico(1).mp4")
    ap.add_argument("--saida", required=True)
    ap.add_argument("--calib-nome", required=True)
    ap.add_argument("--fps", type=float, default=30.0, help="ritmo da camera simulada")
    ap.add_argument("--max-frames", type=int, required=True,
                    help="quadros processados antes de encerrar (o modo ao vivo nao acaba no EOF)")
    ap.add_argument("--falha-apos", type=int, default=None,
                    help="numero de quadros entregues antes de simular a queda")
    ap.add_argument("--falha-s", type=float, default=6.0)
    ap.add_argument("--timeout-sem-imagem", type=float, default=3.0)
    ap.add_argument("--api-url", default=None)
    ap.add_argument("--camera-id", default="live-simulado")
    a = ap.parse_args()

    _EST = _Estado(a.falha_apos)
    caminho = a.video

    def factory():
        return _CapturaPaced(caminho, a.fps, a.falha_s)

    def abrir_fonte_simulada(valor, modo="auto", **kwargs):
        return FonteAoVivo(valor, capture_factory=factory, **kwargs)

    # Injeção restrita a este processo de validacao.
    pipeline.abrir_fonte = abrir_fonte_simulada
    sys.argv = [
        "demo_integrada_v3.py",
        "--video", caminho,
        "--fonte", "camera",
        "--calib-nome", a.calib_nome,
        "--headless", "--reusar-calib", "--dump",
        "--saida", a.saida,
        "--fov", "75", "--fov-confirmado",
        "--device", "cpu",
        "--max-frames", str(a.max_frames),
        "--timeout-sem-imagem", str(a.timeout_sem_imagem),
    ]
    if a.api_url:
        sys.argv += ["--api-url", a.api_url, "--camera-id", a.camera_id]
    pipeline.main()


if __name__ == "__main__":
    main()
