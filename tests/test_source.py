"""Testes da camada de fonte (Fase 1): arquivo, ao vivo e selecao."""
import time

import cv2
import numpy as np
import pytest

from engine.source import (
    ErroFonte,
    FonteAoVivo,
    FonteArquivo,
    QuadroRecente,
    abrir_fonte,
    nome_calibracao,
    normalizar_video,
)


def _frame(valor, tamanho=(48, 64)):
    h, w = tamanho
    return np.full((h, w, 3), valor, dtype=np.uint8)


class CapturaFalsa:
    """Substitui cv2.VideoCapture nos testes, sem camera real."""

    def __init__(self, valores, *, falhar_apos=None, repetir_ultimo=False, atraso=0.0):
        self.valores = list(valores)
        self.falhar_apos = falhar_apos
        self.repetir_ultimo = repetir_ultimo
        self.atraso = atraso
        self.lidos = 0
        self.released = False

    def isOpened(self):
        return True

    def set(self, *_args):
        return True

    def release(self):
        self.released = True

    def read(self):
        if self.atraso:
            time.sleep(self.atraso)
        if self.falhar_apos is not None and self.lidos >= self.falhar_apos:
            return False, None
        if self.lidos < len(self.valores):
            valor = self.valores[self.lidos]
            self.lidos += 1
            return True, _frame(valor)
        if self.repetir_ultimo and self.valores:
            return True, _frame(self.valores[-1])
        return False, None


def _escrever_video(caminho, n=10, fps=10, tamanho=(64, 48)):
    w, h = tamanho
    writer = cv2.VideoWriter(
        str(caminho), cv2.VideoWriter_fourcc(*"MJPG"), float(fps), (w, h),
    )
    assert writer.isOpened(), "VideoWriter nao abriu"
    for i in range(n):
        writer.write(_frame(i * 20, (h, w)))
    writer.release()


# ---------------------------------------------------------------------------
# Selecao/normalizacao
# ---------------------------------------------------------------------------
def test_normalizar_indice_url_e_caminho(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    assert normalizar_video("0") == 0
    assert normalizar_video("12") == 12
    assert normalizar_video(2) == 2
    assert normalizar_video("ine.mp4") == "ine.mp4"
    assert normalizar_video("rtsp://192.168.0.20:8554/live") == "rtsp://192.168.0.20:8554/live"
    assert normalizar_video("https://exemplo/cam.mjpg") == "https://exemplo/cam.mjpg"


def test_arquivo_homonimo_tem_prioridade_sobre_indice(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "0").write_bytes(b"nao e video, mas existe")
    assert normalizar_video("0") == "0"
    fonte = abrir_fonte("0")
    assert isinstance(fonte, FonteArquivo)
    assert fonte.caminho == "0"


def test_abrir_fonte_auto_e_forcado(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "video.mp4").write_bytes(b"x")

    assert isinstance(abrir_fonte("video.mp4"), FonteArquivo)
    assert isinstance(abrir_fonte("0"), FonteAoVivo)
    assert isinstance(abrir_fonte("rtsp://cam/live"), FonteAoVivo)

    assert isinstance(abrir_fonte("video.mp4", modo="camera"), FonteAoVivo)
    assert isinstance(abrir_fonte("0", modo="arquivo"), FonteArquivo)

    with pytest.raises(ValueError):
        abrir_fonte("video.mp4", modo="invalido")


def test_fonte_ao_vivo_valida_resolucao_e_backend():
    assert isinstance(FonteAoVivo(0, resolucao="1280x720"), FonteAoVivo)
    assert isinstance(FonteAoVivo(0, resolucao=(640, 480)), FonteAoVivo)
    with pytest.raises(ValueError):
        FonteAoVivo(0, resolucao="720p")
    with pytest.raises(ValueError):
        FonteAoVivo(0, backend="inexistente")


def test_nome_calibracao_preserva_video_e_gera_nome_seguro(tmp_path):
    assert nome_calibracao("sintetico(1).mp4", ao_vivo=False) == "sintetico(1)"
    assert nome_calibracao(0, ao_vivo=True) == "camera_0"
    assert nome_calibracao("rtsp://192.168.0.20:8554/live", ao_vivo=True).startswith("camera_")
    assert nome_calibracao(0, "celular-hotel", ao_vivo=True) == "celular-hotel"
    assert nome_calibracao(0, "../segredo/celular-hotel.json", ao_vivo=True) == "celular-hotel"
    assert nome_calibracao(1, "com espacos e barras/", ao_vivo=True) == "com_espacos_e_barras"


# ---------------------------------------------------------------------------
# Fonte de arquivo
# ---------------------------------------------------------------------------
def test_fonte_arquivo_rebobina_termina_e_t_em_segundos(tmp_path):
    caminho = tmp_path / "v.avi"
    _escrever_video(caminho, n=10, fps=10)

    fonte = FonteArquivo(caminho)
    try:
        primeiro = fonte.abrir()
        assert primeiro is not None
        assert fonte.ao_vivo is False
        assert fonte.fps == pytest.approx(10.0, abs=0.5)

        fonte.rebobinar()
        tempos = []
        while True:
            ok, frame, t = fonte.ler()
            if not ok:
                break
            assert frame is not None
            tempos.append(t)

        assert len(tempos) == 10
        assert tempos[0] == pytest.approx(0.0)
        assert tempos == sorted(tempos)
        for i, t in enumerate(tempos):
            assert t == pytest.approx(i / 10.0)
    finally:
        fonte.fechar()
        assert fonte._cap is None


def test_fonte_arquivo_t_consistente_sem_rebobinar(tmp_path):
    caminho = tmp_path / "v.avi"
    _escrever_video(caminho, n=5, fps=10)

    fonte = FonteArquivo(caminho)
    try:
        fonte.abrir()                 # consome o quadro 0
        ok, frame, t = fonte.ler()    # primeiro devolvido deve ser o quadro 1
        assert ok and frame is not None
        assert t == pytest.approx(0.1)
    finally:
        fonte.fechar()


def test_fonte_arquivo_erro_claro_quando_nao_abre(tmp_path):
    fonte = FonteArquivo(tmp_path / "nao_existe.mp4")
    with pytest.raises(ErroFonte):
        fonte.abrir()


# ---------------------------------------------------------------------------
# Fila de 1 quadro
# ---------------------------------------------------------------------------
def test_fila_de_um_quadro_descarta_antigos():
    fila = QuadroRecente()
    for i in range(10):
        fila.publicar(_frame(i), ts=float(i))

    assert fila.sem_imagem is False
    item = fila.obter(0, timeout=0.05)
    assert item is not None
    seq, frame, ts = item
    assert seq == 10
    assert int(frame[0, 0, 0]) == 9     # apenas o mais recente
    assert ts == 9.0

    assert fila.obter(seq, timeout=0.02) is None   # nao repete o mesmo quadro

    fila.marcar_sem_imagem()
    assert fila.sem_imagem is True

    fila.publicar(_frame(99), ts=10.0)
    assert fila.sem_imagem is False
    item = fila.obter(seq, timeout=0.05)
    assert item is not None and int(item[1][0, 0, 0]) == 99

    fila.fechar()
    assert fila.obter(11, timeout=0.05) is None


# ---------------------------------------------------------------------------
# Fonte ao vivo (com captura falsa)
# ---------------------------------------------------------------------------
def test_ao_vivo_le_quadros_novos_com_t_monotonico_e_fps_medido():
    def fabrica():
        return CapturaFalsa(range(5), repetir_ultimo=True, atraso=0.002)

    fonte = FonteAoVivo(0, capture_factory=fabrica, timeout_abertura=2.0,
                        timeout_ler=1.0)
    try:
        fonte.abrir()
        assert fonte.ao_vivo is True
        tempos, valores = [], []
        for _ in range(4):
            ok, frame, t = fonte.ler()
            assert ok and frame is not None
            tempos.append(t)
            valores.append(int(frame[0, 0, 0]))

        assert tempos == sorted(tempos)
        assert valores == sorted(valores)
        assert fonte.fps > 0
        assert fonte.sem_imagem is False
        fonte.rebobinar()            # no-op ao vivo
    finally:
        fonte.fechar()
        assert fonte.sem_imagem is True


def test_ao_vivo_reconecta_apos_falha_de_leitura():
    criadas = []

    def fabrica():
        if not criadas:
            cap = CapturaFalsa([0, 1], falhar_apos=2)
        else:
            cap = CapturaFalsa([100, 101], repetir_ultimo=True, atraso=0.002)
        criadas.append(cap)
        return cap

    fonte = FonteAoVivo(0, capture_factory=fabrica, timeout_abertura=2.0,
                        timeout_ler=0.2, backoff=(0.01,))
    try:
        fonte.abrir()
        valores = []
        prazo = time.monotonic() + 3.0
        while time.monotonic() < prazo and not any(v >= 100 for v in valores):
            ok, frame, _t = fonte.ler()
            if ok:
                valores.append(int(frame[0, 0, 0]))

        assert len(criadas) >= 2, "a fonte nao tentou reabrir a captura"
        assert any(v >= 100 for v in valores), f"stream nao voltou: {valores}"
        assert fonte.sem_imagem is False
    finally:
        fonte.fechar()


def test_ao_vivo_timeout_de_abertura():
    def fabrica():
        return CapturaFalsa([])

    fonte = FonteAoVivo(0, capture_factory=fabrica, timeout_abertura=0.15,
                        backoff=(0.01,))
    with pytest.raises(ErroFonte):
        fonte.abrir()
    fonte.fechar()


def test_stream_url_ignora_backend_dshow(monkeypatch):
    chamada = {}

    class CapturaURL:
        def isOpened(self):
            return True

        def set(self, *_):
            return True

        def release(self):
            pass

    def fake_video_capture(valor, *args):
        chamada["valor"] = valor
        chamada["args"] = args
        return CapturaURL()

    monkeypatch.setattr("engine.source.cv2.VideoCapture", fake_video_capture)
    fonte = FonteAoVivo("http://192.168.1.12:8080/video", backend="dshow")

    assert fonte._nova_captura().isOpened()
    assert chamada == {"valor": "http://192.168.1.12:8080/video", "args": ()}
