"""Espelha os eventos produzidos pelo GestorEvidencias."""
from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID
from pathlib import PureWindowsPath
from pydantic import Field, field_validator
from app.schemas.common import Contract, NonNegative, NonNegativeFloat, Scale, Signal


class AlertEvent(Contract):
    frame_id: NonNegative
    timestamp_ms: NonNegative
    person_ids: Annotated[list[NonNegative], Field(min_length=1)]
    level: Literal["red"]
    assessment: Literal["homography_2d"]
    approximate: bool
    scale: Scale
    swing_radius_m: NonNegativeFloat
    load_moving: bool
    unassessed_people: NonNegative
    signals: list[Signal]
    clip: str | None = None

    @field_validator("clip")
    @classmethod
    def clip_filename(cls, value):
        # Não propaga caminhos absolutos do computador do operador.
        if value is None:
            return None
        name = PureWindowsPath(value).name
        if not name or name in {".", ".."}:
            raise ValueError("referência de clipe inválida")
        return name

    @field_validator("person_ids")
    @classmethod
    def unique_ids(cls, value):
        if len(value) != len(set(value)):
            raise ValueError("IDs duplicados")
        return sorted(value)


class AlertIn(Contract):
    run_id: UUID
    event: AlertEvent


class AlertRecord(AlertIn):
    event_id: UUID
    received_at: datetime
