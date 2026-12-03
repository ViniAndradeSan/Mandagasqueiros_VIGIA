"""Produtor HTTP independente do FastAPI e do ambiente de inferência."""
import copy
import json
import logging
import os
import shutil
import threading
import time
from collections import deque
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

LOG = logging.getLogger(__name__)
DEFAULT_EVIDENCE = Path(__file__).resolve().parents[1] / 'data' / 'evidence'


class Publisher:
    def __init__(self, base_url, camera_id='camera-01', *, timeout=1.0,
                 evidence_root=None, max_pending=128, retries=3, transport=None, source_mode="video"):
        self.base_url = base_url.rstrip('/')
        self.camera_id = camera_id
        self.source_mode = source_mode
        self.timeout = timeout
        self.root = Path(evidence_root or os.getenv('VIGIA_EVIDENCE_ROOT') or DEFAULT_EVIDENCE)
        self.max_pending = max_pending
        self.retries = retries
        self.transport = transport or self._http
        self.cv = threading.Condition()
        self.pending = deque()
        self.latest = None
        self.closing = False
        self.metrics = None
        self.run_id = None
        self.errors = 0
        self.dropped_frames = 0
        self.delivered_alerts = 0
        self.finished = False
        self.thread = threading.Thread(target=self._work, name='vigia-http', daemon=True)
        self.thread.start()

    def _http(self, path, payload):
        data = json.dumps(payload, allow_nan=False).encode('utf-8')
        req = Request(self.base_url + '/api/v1/' + path, data=data,
                      headers={'Content-Type': 'application/json'}, method='POST')
        with urlopen(req, timeout=self.timeout) as response:
            return json.load(response)

    def _error(self, message):
        with self.cv:
            self.errors += 1
        LOG.error('VIGIA API: %s', message)

    def _send(self, path, payload, attempts=None):
        for i in range(attempts or self.retries):
            try:
                return self.transport(path, payload)
            except HTTPError as exc:
                retry = exc.code in (429, 502, 503, 504)
                detail = exc.read(500).decode('utf-8', 'replace')
                failure = f'HTTP {exc.code}: {detail}'
            except (OSError, URLError, TimeoutError) as exc:
                retry, failure = True, str(exc)
            except Exception as exc:
                retry, failure = False, str(exc)
            if not retry or i + 1 >= (attempts or self.retries):
                raise RuntimeError(f'{path}: {failure}')
            time.sleep(0.15 * (2 ** i))

    def snapshot(self, data: bytes):
        return self._enqueue('snapshot', data)

    def frame(self, payload):
        with self.cv:
            if self.closing:
                return False
            if self.latest is not None:
                self.dropped_frames += 1
            self.latest = copy.deepcopy(payload)
            self.cv.notify()
            return True

    def _enqueue(self, kind, payload):
        with self.cv:
            if self.closing or len(self.pending) >= self.max_pending:
                self._error(f'fila indisponível: {kind}; confira os arquivos locais')
                return False
            self.pending.append((kind, copy.deepcopy(payload)))
            self.cv.notify()
            return True

    def alert(self, payload):
        return self._enqueue('alerts', payload)

    def clip(self, path):
        return self._enqueue('clip', str(path))

    def close(self, metrics=None, timeout=12):
        with self.cv:
            if not self.closing:
                # Reserva exclusiva para o resumo; não passa na frente da telemetria.
                self.metrics = copy.deepcopy(metrics)
                self.closing = True
                self.cv.notify_all()
        self.thread.join(timeout)
        if self.thread.is_alive():
            LOG.error('VIGIA API: publicação não finalizada antes do limite; confira arquivos locais')
            return False
        return self.finished and self.errors == 0

    def _send_snapshot(self, data):
        req = Request(
            self.base_url + '/api/v1/snapshot?run_id=' + str(self.run_id),
            data=data,
            headers={'Content-Type': 'image/jpeg'},
            method='POST',
        )
        with urlopen(req, timeout=self.timeout) as response:
            return response.status

    def _copy_clip(self, path):
        source = Path(path)
        target = self.root / self.run_id / source.name
        if source.suffix.lower() != ".mp4" or not source.is_file() or source.stat().st_size == 0:
            raise ValueError('clipe ausente ou vazio')
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_suffix('.part')
        try:
            shutil.copyfile(source, temporary)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)

    def _work(self):
        try:
            # POST runs não é idempotente: não repetir automaticamente uma criação ambígua.
            response = self._send('runs', {'camera_id': self.camera_id, 'source_mode': self.source_mode}, attempts=1)
            self.run_id = str(UUID(response['run_id']))
            print(f'[api] RUN_ID={self.run_id}', flush=True)
        except Exception as exc:
            self._error(str(exc))
            with self.cv:
                self.closing = True
            return
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.pending or self.latest is not None or self.closing)
                if self.pending:
                    kind, payload = self.pending.popleft()
                elif self.latest is not None:
                    kind, payload = 'telemetry', self.latest
                    self.latest = None
                elif self.closing:
                    break
            try:
                if kind == 'clip':
                    self._copy_clip(payload)
                elif kind == 'snapshot':
                    self._send_snapshot(payload)
                else:
                    key = 'event' if kind == 'alerts' else 'frame'
                    self._send(kind, {'run_id': self.run_id, key: payload}, attempts=1 if kind == 'telemetry' else None)
                    if kind == 'alerts':
                        self.delivered_alerts += 1
            except Exception as exc:
                self._error(str(exc))
        try:
            if self.metrics is not None:
                self._send('metrics', {'run_id': self.run_id, 'metrics': self.metrics})
        except Exception as exc:
            self._error(str(exc))
        try:
            self._send(f'runs/{self.run_id}/finish', {})
            self.finished = True
        except Exception as exc:
            self._error(str(exc))
        print(f'[api] alertas entregues={self.delivered_alerts}; frames substituidos={self.dropped_frames}; erros={self.errors}', flush=True)
