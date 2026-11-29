"""Metadados da camada de comunicação (novos, não calculados pelo motor)."""
from datetime import datetime
from enum import StrEnum
from uuid import UUID
from typing import Annotated
from pydantic import Field
from app.schemas.common import Contract, NonNegative


class SourceMode(StrEnum):
    SIMULATION = "simulation"
    VIDEO = "video"
    CAMERA = "camera"


class RunCreate(Contract):
    camera_id: Annotated[str, Field(min_length=1, max_length=80, pattern=r"^[a-zA-Z0-9_-]+$")]
    source_mode: SourceMode


class RunInfo(RunCreate):
    run_id: UUID
    created_at: datetime
    finished_at: datetime | None = None


class MonitorState(StrEnum):
    WAITING = "waiting"
    RECEIVING = "receiving"
    STALE = "stale"
    FINISHED = "finished"


class RunStatus(Contract):
    run: RunInfo
    state: MonitorState
    latest_frame_id: NonNegative | None
    last_telemetry_at: datetime | None
    telemetry_age_s: float | None
    stale_after_s: float
    alerts_count: NonNegative
    metrics_available: bool
