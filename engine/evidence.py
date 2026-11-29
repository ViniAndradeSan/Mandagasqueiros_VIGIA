from pathlib import Path
from collections import deque
import cv2
from .config import CLIP_ANTES_S, CLIP_DEPOIS_S, T_GRACA_S, T_ALERTA_S, T_COOLDOWN_S


class GestorEvidencias:
    def __init__(self, fps, tam, pasta):
        self.fps, self.tam, self.pasta = fps, tam, Path(pasta)
        self.buf = deque(maxlen=max(1, int(CLIP_ANTES_S * fps)))
        self.writer, self.restante, self.atual, self.alertas, self.exp = None, 0, None, [], {}
        self.n_clipes = 0
        self.on_clip_closed = None       # hook da integracao com a API (publisher.clip)

    @property
    def gravando(self):
        return self.writer is not None

    def exposicao(self, t, ids_vermelho, ids_fora=(), liberada=True):
        """ids_vermelho: pessoas COM ID na zona vermelha. ids_fora: pessoas com ID detectadas FORA dela
        (saiu da zona: reinicia a contagem). Pessoa nao detectada no quadro so segue pela graca."""
        ativos, novos, dur = set(), [], {}
        for pid in ids_fora:
            if pid in self.exp:
                self.exp[pid]["ult"] = -999.0   # reinicia a permanencia, mas lembra o ultimo alerta
        if not liberada:
            self.exp.clear()
            return ativos, novos, dur
        for pid in ids_vermelho:
            e = self.exp.setdefault(pid, {"ini": t, "ult": t, "ultimo_alerta": -999.0})
            if t - e["ult"] > T_GRACA_S:
                e["ini"] = t
            e["ult"] = t
            dur[pid] = t - e["ini"]
            if dur[pid] >= T_ALERTA_S:
                ativos.add(pid)
                if (t - e["ultimo_alerta"]) >= T_COOLDOWN_S:
                    e["ultimo_alerta"] = t
                    novos.append(pid)
        return ativos, novos, dur

    def disparar(self, alerta):
        if self.writer is not None:
            self.atual["person_ids"] = sorted(set(self.atual["person_ids"]) | set(alerta["person_ids"]))
            self.restante = int(CLIP_DEPOIS_S * self.fps)
            alerta["clip"] = self.atual["clip"]           # evento proprio, no mesmo clipe
            self.alertas.append(alerta)
            return
        self.n_clipes += 1
        nome = f"alerta_{self.n_clipes:02d}_t{alerta['timestamp_ms'] / 1000:.1f}s.mp4"
        self.writer = cv2.VideoWriter(str(self.pasta / nome), cv2.VideoWriter_fourcc(*"mp4v"), self.fps, self.tam)
        for f in self.buf:
            frame_preview = cv2.resize(f, self.tam, interpolation=cv2.INTER_LINEAR)
            self.writer.write(frame_preview)
        self.buf.clear()
        self.restante = int(CLIP_DEPOIS_S * self.fps)
        alerta["clip"] = str(self.pasta / nome)
        self.atual = alerta
        self.alertas.append(alerta)

    def push(self, frame):
        if self.writer is None:
            h, w = frame.shape[:2]
            prev_w = min(640, w)
            prev_h = max(1, int(h * prev_w / w))
            preview = cv2.resize(frame, (prev_w, prev_h), interpolation=cv2.INTER_AREA)
            self.buf.append(preview)
            return
        self.writer.write(frame)
        self.restante -= 1
        if self.restante <= 0:
            self.fechar()

    def fechar(self):
        if self.writer is not None:
            path = self.atual["clip"]
            self.writer.release()
            if self.on_clip_closed:
                self.on_clip_closed(path)
        self.writer, self.atual = None, None
