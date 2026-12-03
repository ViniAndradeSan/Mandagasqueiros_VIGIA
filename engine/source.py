"""Camada de fonte de video do V.I.G.I.A.

Uma fonte entrega quadros e tempo (`t` em segundos) por uma interface comum,
independente de ser um arquivo gravado ou uma camera/stream ao vivo.

Portabilidade: este modulo nao depende de CUDA/GPU. A inferencia continua sendo
escolhida por `engine.device.resolver_dispositivo`; aqui so ha captura, relogio
monotonico e threads, que funcionam igual em CPU ou GPU e em Windows/Linux.

Semantica de `ler()`:
    ok, frame, t = fonte.ler()

- `t` em segundos desde o inicio da fonte (arquivo: quadro/fps; ao vivo: relogio).
- Ao vivo, `ler()` espera por um quadro NOVO e devolve o mais recente; quadros
  antigos que chegaram enquanto o consumidor processava sao descartados.
- Quando nao ha imagem nova dentro do timeout, retorna `(False, None, t)` e a
  fonte expoe `sem_imagem=True`. Nunca retorna o mesmo quadro duas vezes.
"""
from __future__ import annotations

import re
import threading
import time
from pathlib import Path
from typing import Callable, Iterable

import cv2
import numpy as np

FPS_PADRAO = 30.0

_URL_RE = re.compile(r"^(?:rtsp|rtsps|rtmp|http|https|udp|tcp)://", re.IGNORECASE)
_RESOLUCAO_RE = re.compile(r"^\s*(\d+)\s*[xX]\s*(\d+)\s*$")


class ErroFonte(RuntimeError):
    """Falha ao abrir ou ler de uma fonte de video."""


# ---------------------------------------------------------------------------
# Interface comum
# ---------------------------------------------------------------------------
class Fonte:
    """Interface de uma fonte de quadros."""

    ao_vivo: bool = False

    @property
    def fps(self) -> float:
        """FPS declarado (arquivo) ou medido (ao vivo)."""
        raise NotImplementedError

    def abrir(self) -> np.ndarray:
        """Abre a fonte e devolve o primeiro quadro (usado na calibracao)."""
        raise NotImplementedError

    def ler(self) -> tuple[bool, np.ndarray | None, float]:
        """Le um quadro novo. Retorna (ok, frame, t_seg)."""
        raise NotImplementedError

    def rebobinar(self) -> None:
        """Volta ao inicio quando aplicavel (no-op ao vivo)."""
        raise NotImplementedError

    def fechar(self) -> None:
        """Libera a fonte e encerra threads."""
        raise NotImplementedError

    def __enter__(self) -> "Fonte":
        self.abrir()
        return self

    def __exit__(self, *exc) -> None:
        self.fechar()


# ---------------------------------------------------------------------------
# Fonte de arquivo
# ---------------------------------------------------------------------------
class FonteArquivo(Fonte):
    """Comportamento atual do motor: rebobina no quadro 0 e termina no fim."""

    ao_vivo = False

    def __init__(self, caminho: str | Path):
        self.caminho = str(caminho)
        self._cap: cv2.VideoCapture | None = None
        self._fps = FPS_PADRAO
        self._prox = 0

    @property
    def fps(self) -> float:
        return self._fps

    def abrir(self) -> np.ndarray:
        if self._cap is not None:
            self.fechar()
        cap = cv2.VideoCapture(self.caminho)
        ok, frame = cap.read()
        if not ok:
            cap.release()
            raise ErroFonte(f"nao consegui abrir/ler o arquivo '{self.caminho}'.")
        fps = float(cap.get(cv2.CAP_PROP_FPS) or 0.0)
        self._fps = fps if fps > 0 else FPS_PADRAO
        self._cap = cap
        self._prox = 1                 # o quadro 0 foi consumido no abrir()
        return frame

    def ler(self) -> tuple[bool, np.ndarray | None, float]:
        if self._cap is None:
            raise ErroFonte("fonte de arquivo nao aberta.")
        t = self._prox / self._fps
        ok, frame = self._cap.read()
        if not ok:
            return False, None, t
        self._prox += 1
        return True, frame, t

    def rebobinar(self) -> None:
        if self._cap is None:
            raise ErroFonte("fonte de arquivo nao aberta.")
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
        self._prox = 0

    def fechar(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None


# ---------------------------------------------------------------------------
# Fila de 1 quadro (ao vivo)
# ---------------------------------------------------------------------------
class QuadroRecente:
    """Guarda somente o quadro mais recente e notifica o consumidor.

    O produtor sobrescreve o quadro antigo: o consumidor nunca recebe uma fila
    acumulada, apenas o ultimo quadro disponivel. `obter()` devolve `None` se
    nao houver quadro novo dentro do timeout.
    """

    def __init__(self) -> None:
        self._cond = threading.Condition()
        self._frame: np.ndarray | None = None
        self._ts: float | None = None
        self._seq = 0
        self._sem_imagem = True
        self._fechado = False

    def publicar(self, frame: np.ndarray, ts: float) -> None:
        with self._cond:
            if self._fechado:
                return
            self._frame = frame
            self._ts = ts
            self._seq += 1
            self._sem_imagem = False
            self._cond.notify_all()

    def marcar_sem_imagem(self) -> None:
        with self._cond:
            self._sem_imagem = True
            self._cond.notify_all()

    def obter(self, ultima_seq: int, timeout: float):
        """Retorna (seq, frame, ts) de um quadro novo ou None no timeout."""
        prazo = time.monotonic() + max(0.0, timeout)
        with self._cond:
            while self._seq == ultima_seq and not self._fechado:
                restante = prazo - time.monotonic()
                if restante <= 0:
                    return None
                self._cond.wait(restante)
            if self._seq == ultima_seq:
                return None
            return self._seq, self._frame, self._ts

    def esperar_primeiro(self, timeout: float):
        """Espera o primeiro quadro. Retorna (ok, frame)."""
        with self._cond:
            ok = self._cond.wait_for(lambda: self._seq > 0, timeout=max(0.0, timeout))
            return ok, self._frame

    @property
    def sem_imagem(self) -> bool:
        with self._cond:
            return self._sem_imagem

    def fechar(self) -> None:
        with self._cond:
            self._fechado = True
            self._sem_imagem = True
            self._cond.notify_all()


# ---------------------------------------------------------------------------
# Fonte ao vivo
# ---------------------------------------------------------------------------
_BACKENDS = {
    "auto": cv2.CAP_ANY,
    "any": cv2.CAP_ANY,
    "dshow": getattr(cv2, "CAP_DSHOW", cv2.CAP_ANY),
    "msmf": getattr(cv2, "CAP_MSMF", cv2.CAP_ANY),
    "v4l2": getattr(cv2, "CAP_V4L2", cv2.CAP_ANY),
}


def _parse_resolucao(resolucao) -> tuple[int, int] | None:
    if resolucao is None:
        return None
    if isinstance(resolucao, (tuple, list)) and len(resolucao) == 2:
        return int(resolucao[0]), int(resolucao[1])
    m = _RESOLUCAO_RE.match(str(resolucao))
    if not m:
        raise ValueError(f"resolucao invalida: {resolucao!r} (use LxA, ex.: 1280x720).")
    return int(m.group(1)), int(m.group(2))


class FonteAoVivo(Fonte):
    """Camera/stream com thread de captura e fila de 1 quadro.

    - relogio real (`time.monotonic()`) para `t`, independente do fps declarado;
    - fps medido por media movel (EMA) do intervalo entre quadros entregues;
    - reconexao com espera progressiva quando `read()` falha;
    - `sem_imagem=True` enquanto nao houver quadro disponivel.
    """

    ao_vivo = True

    def __init__(
        self,
        valor: int | str,
        *,
        resolucao: str | tuple[int, int] | None = None,
        fps_alvo: float | None = None,
        timeout_abertura: float = 5.0,
        timeout_ler: float = 0.5,
        backoff: Iterable[float] = (0.25, 0.5, 1.0, 2.0, 5.0),
        backend: str | None = None,
        capture_factory: Callable[[], object] | None = None,
        alpha_fps: float = 0.2,
    ):
        self.valor = valor
        self._resolucao = _parse_resolucao(resolucao)
        self._fps_alvo = float(fps_alvo) if fps_alvo else None
        self.timeout_abertura = float(timeout_abertura)
        self._timeout_ler = float(timeout_ler)
        self._backoff = tuple(float(b) for b in backoff) or (0.25,)
        self._backend = (backend or "auto").lower()
        if self._backend not in _BACKENDS:
            raise ValueError(
                f"backend de camera invalido: {backend!r} "
                f"(opcoes: {', '.join(sorted(_BACKENDS))})."
            )
        self._capture_factory = capture_factory
        self._alpha = float(alpha_fps)

        self._cap: object | None = None
        self._thread: threading.Thread | None = None
        self._parar = threading.Event()
        self._rodando = False
        self._quadros = QuadroRecente()
        self._t0 = time.monotonic()

        self._fps = float(fps_alvo) if fps_alvo else FPS_PADRAO
        self._fps_inicial = self._fps
        self._ultima_seq = 0
        self._ultimo_ts_entregue: float | None = None

    # -- propriedades -------------------------------------------------------
    @property
    def fps(self) -> float:
        return self._fps

    @property
    def sem_imagem(self) -> bool:
        return self._quadros.sem_imagem

    # -- abertura/captura ---------------------------------------------------
    def _nova_captura(self):
        if self._capture_factory is not None:
            cap = self._capture_factory()
        else:
            # DSHOW/MSMF/V4L2 são backends de dispositivos locais. Uma URL HTTP/RTSP
            # precisa de CAP_ANY (FFmpeg/GStreamer); forçar DSHOW tenta interpretar
            # a URL como nome de dispositivo e falha antes de conectar ao stream.
            valor_url = isinstance(self.valor, str) and bool(_URL_RE.match(self.valor))
            api = cv2.CAP_ANY if valor_url else _BACKENDS[self._backend]
            cap = (cv2.VideoCapture(self.valor) if api == cv2.CAP_ANY
                   else cv2.VideoCapture(self.valor, api))
        if not cap.isOpened():
            cap.release()
            raise ErroFonte(f"nao consegui abrir a camera/stream '{self.valor}'.")
        if self._resolucao:
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, self._resolucao[0])
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self._resolucao[1])
        if self._fps_alvo:
            cap.set(cv2.CAP_PROP_FPS, self._fps_alvo)
        return cap

    def abrir(self) -> np.ndarray:
        self.fechar()                  # idempotente: libera estado de abertura anterior
        self._quadros = QuadroRecente()
        self._ultima_seq = 0
        self._ultimo_ts_entregue = None
        self._fps = self._fps_inicial
        self._t0 = time.monotonic()
        self._cap = self._nova_captura()
        self._parar.clear()
        self._rodando = True
        self._thread = threading.Thread(
            target=self._capturar, name="vigia-captura", daemon=True,
        )
        self._thread.start()

        ok, primeiro = self._quadros.esperar_primeiro(self.timeout_abertura)
        if not ok or primeiro is None:
            self.fechar()
            raise ErroFonte(
                f"sem imagem de '{self.valor}' em {self.timeout_abertura:.1f}s "
                "(verifique camera, cabo, URL e permissao de acesso)."
            )
        return primeiro

    def _capturar(self) -> None:
        cap = self._cap
        falhas = 0
        while self._rodando:
            if cap is None:
                atraso = self._backoff[min(falhas, len(self._backoff) - 1)]
                if self._parar.wait(atraso):
                    return
                try:
                    cap = self._nova_captura()
                    self._cap = cap
                    falhas = 0
                except ErroFonte:
                    falhas += 1
                    continue
            try:
                ok, frame = cap.read()
            except Exception:
                ok, frame = False, None
            if not ok:
                self._quadros.marcar_sem_imagem()
                try:
                    cap.release()
                except Exception:
                    pass
                cap = None
                falhas = 0
                continue
            if not self._rodando:
                break
            self._quadros.publicar(frame, time.monotonic())

    # -- leitura ------------------------------------------------------------
    def ler(self) -> tuple[bool, np.ndarray | None, float]:
        if not self._rodando:
            raise ErroFonte("fonte ao vivo nao aberta.")
        item = self._quadros.obter(self._ultima_seq, self._timeout_ler)
        if item is None:
            return False, None, self._t()
        seq, frame, ts = item
        self._ultima_seq = seq
        if ts is not None:
            if self._ultimo_ts_entregue is not None:
                dt = ts - self._ultimo_ts_entregue
                if dt > 1e-4:
                    inst = min(max(1.0 / dt, 0.1), 240.0)
                    self._fps = (1.0 - self._alpha) * self._fps + self._alpha * inst
            self._ultimo_ts_entregue = ts
            return True, frame, ts - self._t0
        return True, frame, self._t()

    def _t(self) -> float:
        return time.monotonic() - self._t0

    def rebobinar(self) -> None:
        """Stream ao vivo nao rebobina."""
        return None

    def fechar(self) -> None:
        self._rodando = False
        self._parar.set()
        self._quadros.fechar()
        thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2.0)
        cap, self._cap = self._cap, None
        if cap is not None:
            try:
                cap.release()
            except Exception:
                pass
        self._thread = None


# ---------------------------------------------------------------------------
# Selecao/normalizacao da fonte
# ---------------------------------------------------------------------------
def normalizar_video(valor: int | str) -> int | str:
    """Converte '0'/'1' em indice de camera, preservando arquivos homonimos.

    Um arquivo existente tem prioridade sobre o indice: se existir um arquivo
    chamado `0`, ele sera tratado como arquivo. URLs permanecem strings.
    """
    if isinstance(valor, int):
        return valor
    s = str(valor).strip()
    if not s:
        raise ValueError("--video vazio.")
    if Path(s).exists():
        return s
    if re.fullmatch(r"\d+", s):
        return int(s)
    return s


def _decisao_auto(valor: int | str) -> str:
    if isinstance(valor, int):
        return "camera"
    if _URL_RE.match(valor):
        return "camera"
    return "arquivo"


def abrir_fonte(valor: int | str, modo: str = "auto", **kwargs) -> Fonte:
    """Cria a fonte adequada, sem abri-la ainda.

    `modo`: 'auto' decide pelo valor de `--video`; 'arquivo' e 'camera' forcam.
    `kwargs` (resolucao, fps_alvo, timeout_ler, backend, ...) valem para camera.
    """
    modo = (modo or "auto").strip().lower()
    if modo not in ("auto", "arquivo", "camera"):
        raise ValueError(f"modo de fonte invalido: {modo!r} (use auto, arquivo ou camera).")
    valor = normalizar_video(valor)
    if modo == "auto":
        modo = _decisao_auto(valor)
    if modo == "camera":
        return FonteAoVivo(valor, **kwargs)
    return FonteArquivo(valor)


def _slug(texto: str, limite: int = 40) -> str:
    seguro = re.sub(r"[^A-Za-z0-9._-]+", "_", str(texto)).strip("._-")
    return seguro[:limite] or "camera"


def nome_calibracao(video: int | str, calib_nome: str | None = None,
                    ao_vivo: bool = False) -> str:
    """Nome base do arquivo `<nome>_calib.json`.

    Mantem exatamente o stem do video no modo arquivo (compatibilidade com
    calibracoes existentes). Para camera/URL gera um nome seguro, evitando
    sobrescrever calibracoes e nomes invalidos como `0_calib.json`.
    """
    if calib_nome:
        base = Path(str(calib_nome)).name
        if base.lower().endswith(".json"):
            base = base[:-5]
        return _slug(base)
    if not ao_vivo:
        return Path(str(video)).stem
    if isinstance(video, int):
        return f"camera_{video}"
    return "camera_" + _slug(str(video))
