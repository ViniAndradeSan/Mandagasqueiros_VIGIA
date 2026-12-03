"""Repositório/serviço em memória. Nenhuma dependência de FastAPI ou YOLO."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from threading import RLock
from time import monotonic
from uuid import UUID, uuid4
from app.core.config import Settings
from app.schemas.alerts import AlertIn, AlertRecord
from app.schemas.metrics import MetricsIn, MetricsRecord
from app.schemas.runs import RunCreate, RunInfo, RunStatus, MonitorState
from app.schemas.telemetry import TelemetryIn, TelemetryRecord, LatestTelemetry


class NotFound(Exception):
    pass


class Conflict(Exception):
    pass


class CapacityExceeded(Exception):
    pass


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class RunState:
    info: RunInfo
    latest: TelemetryRecord | None = None
    latest_snapshot: bytes | None = None
    latest_monotonic: float | None = None
    alerts: dict[UUID, AlertRecord] = field(default_factory=dict)
    alert_by_frame: dict[int, UUID] = field(default_factory=dict)
    metrics: MetricsRecord | None = None


class StateService:
    def __init__(self, settings: Settings | None = None, clock=monotonic):
        self.settings = settings or Settings()
        self._clock = clock
        self._lock = RLock()
        self._runs: dict[UUID, RunState] = {}

    def _get(self, run_id: UUID) -> RunState:
        try:
            return self._runs[run_id]
        except KeyError:
            raise NotFound("execução não encontrada") from None

    @staticmethod
    def _require_open(run: RunState):
        if run.info.finished_at is not None:
            raise Conflict("execução encerrada")

    def create_run(self, payload: RunCreate) -> RunInfo:
        with self._lock:
            if len(self._runs) >= self.settings.max_runs:
                raise CapacityExceeded("limite de execuções em memória atingido")
            info = RunInfo(**payload.model_dump(), run_id=uuid4(), created_at=utc_now())
            self._runs[info.run_id] = RunState(info)
            return info

    def list_runs(self) -> list[RunInfo]:
        with self._lock:
            return [run.info for run in self._runs.values()]

    def finish_run(self, run_id: UUID) -> RunInfo:
        with self._lock:
            run = self._get(run_id)
            if run.info.finished_at is None:
                run.info = run.info.model_copy(update={"finished_at": utc_now()})
            return run.info

    def _age(self, run: RunState) -> float | None:
        if run.latest_monotonic is None:
            return None
        return max(0.0, self._clock() - run.latest_monotonic)

    def status(self, run_id: UUID) -> RunStatus:
        with self._lock:
            run = self._get(run_id)
            age = self._age(run)
            if run.info.finished_at is not None:
                state = MonitorState.FINISHED
            elif age is None:
                state = MonitorState.WAITING
            elif age >= self.settings.stale_after_s:
                state = MonitorState.STALE
            else:
                state = MonitorState.RECEIVING
            return RunStatus(run=run.info, state=state,
                latest_frame_id=run.latest.frame.frame_id if run.latest else None,
                last_telemetry_at=run.latest.received_at if run.latest else None,
                telemetry_age_s=age, stale_after_s=self.settings.stale_after_s,
                alerts_count=len(run.alerts), metrics_available=run.metrics is not None)

    def ingest_telemetry(self, payload: TelemetryIn) -> TelemetryRecord:
        with self._lock:
            run = self._get(payload.run_id)
            self._require_open(run)
            old = run.latest
            if old is not None:
                if payload.frame.frame_id < old.frame.frame_id:
                    raise Conflict("frame anterior ao último recebido")
                if payload.frame.frame_id == old.frame.frame_id:
                    if payload.frame == old.frame:
                        return old.model_copy(deep=True)  # retry não renova frescor
                    raise Conflict("frame_id já registrado com outros dados")
                if payload.frame.timestamp_ms < old.frame.timestamp_ms:
                    raise Conflict("timestamp do vídeo retrocedeu")
            record = TelemetryRecord(run_id=payload.run_id, frame=payload.frame, received_at=utc_now())
            run.latest = record.model_copy(deep=True)
            run.latest_monotonic = self._clock()
            return record

    def ingest_snapshot(self, run_id: UUID, data: bytes) -> None:
        with self._lock:
            run = self._get(run_id)
            self._require_open(run)
            run.latest_snapshot = data

    def get_snapshot(self, run_id: UUID) -> bytes:
        with self._lock:
            run = self._get(run_id)
            if not run.latest_snapshot:
                raise NotFound("nenhum snapshot recebido")
            return run.latest_snapshot

    def latest(self, run_id: UUID) -> LatestTelemetry:
        with self._lock:
            run = self._get(run_id)
            if run.latest is None:
                raise NotFound("nenhuma telemetria recebida")
            finished = run.info.finished_at is not None
            age = self._age(run)
            return LatestTelemetry(telemetry=run.latest.model_copy(deep=True),
                stale=finished or age >= self.settings.stale_after_s, run_finished=finished)

    def ingest_alert(self, payload: AlertIn) -> tuple[AlertRecord, bool]:
        with self._lock:
            run = self._get(payload.run_id)
            # Motor atual produz no máximo um evento por frame. Retry idempotente.
            existing_id = run.alert_by_frame.get(payload.event.frame_id)
            if existing_id is not None:
                existing = run.alerts[existing_id]
                if existing.event != payload.event:
                    raise Conflict("alerta deste frame já existe com dados diferentes")
                return existing.model_copy(deep=True), False
            self._require_open(run)
            if len(run.alerts) >= self.settings.max_alerts_per_run:
                raise CapacityExceeded("limite de alertas atingido; evento não armazenado")
            record = AlertRecord(run_id=payload.run_id, event=payload.event, event_id=uuid4(), received_at=utc_now())
            run.alerts[record.event_id] = record.model_copy(deep=True)
            run.alert_by_frame[record.event.frame_id] = record.event_id
            return record, True

    def list_alerts(self, run_id: UUID, offset: int, limit: int) -> list[AlertRecord]:
        with self._lock:
            run = self._get(run_id)
            return [a.model_copy(deep=True) for a in list(run.alerts.values())[offset:offset+limit]]

    def get_alert(self, run_id: UUID, event_id: UUID) -> AlertRecord:
        with self._lock:
            run = self._get(run_id)
            if event_id not in run.alerts:
                raise NotFound("alerta não encontrado nesta execução")
            return run.alerts[event_id].model_copy(deep=True)

    def ingest_metrics(self, payload: MetricsIn) -> MetricsRecord:
        with self._lock:
            run = self._get(payload.run_id)
            self._require_open(run)
            if run.metrics and run.metrics.metrics == payload.metrics:
                return run.metrics.model_copy(deep=True)
            record = MetricsRecord(run_id=payload.run_id, metrics=payload.metrics, received_at=utc_now())
            run.metrics = record.model_copy(deep=True)
            return record

    def get_metrics(self, run_id: UUID) -> MetricsRecord:
        with self._lock:
            run = self._get(run_id)
            if run.metrics is None:
                raise NotFound("métricas ainda não recebidas")
            return run.metrics.model_copy(deep=True)
