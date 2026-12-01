"""Espelha a estrutura produzida em frames.jsonl."""
from typing import Literal
from datetime import datetime
from uuid import UUID
from pydantic import field_validator, model_validator
from app.schemas.common import (
    Contract, NonNegative, TrackId, PixelPoint, PixelBox, Polygon,
    TrackingStatus, RiskLevel, RiskStatus, Assessment, Scale, Signal, Depth, FovInfo,
    validate_box,
)


class LoadDetection(Contract):
    bbox: PixelBox
    status: TrackingStatus
    velocity_px_s: tuple[float, float]

    _box = field_validator("bbox")(validate_box)


class HookDetection(Contract):
    point: PixelPoint | None
    status: TrackingStatus

    @model_validator(mode="after")
    def tracking_requires_point(self):
        if self.status == TrackingStatus.TRACKING and self.point is None:
            raise ValueError("gancho rastreado precisa de coordenada")
        return self


class PersonDetection(Contract):
    id: TrackId
    bbox: PixelBox
    foot_point: PixelPoint

    _box = field_validator("bbox")(validate_box)


class Vision(Contract):
    load: LoadDetection
    hook: HookDetection
    people: list[PersonDetection]


class Zone(Contract):
    level: Literal["red", "yellow"]
    polygon: list[Polygon]


class RiskAssessment(Contract):
    status: RiskStatus
    level: RiskLevel
    person_ids: list[NonNegative]
    assessment: Assessment

    @model_validator(mode="after")
    def consistent_risk(self):
        if self.status == RiskStatus.INDETERMINATE:
            if self.level != RiskLevel.NONE or self.assessment != Assessment.UNAVAILABLE or self.person_ids:
                raise ValueError("indeterminate exige none, unavailable e nenhum ID ativo")
        elif self.level == RiskLevel.NONE or self.assessment == Assessment.UNAVAILABLE:
            raise ValueError("avaliação disponível exige nível e método válidos")
        if self.status == RiskStatus.INTRUSION:
            if self.level != RiskLevel.RED or not self.person_ids:
                raise ValueError("intrusion_detected exige red e IDs ativos")
        elif self.person_ids:
            raise ValueError("IDs ativos só existem em intrusion_detected")
        return self


class Risk(Contract):
    scale: Scale
    zones: list[Zone]
    risk: RiskAssessment
    signals: list[Signal]
    unassessed_person_ids: list[TrackId]

    @model_validator(mode="after")
    def unique_zones(self):
        if sorted(zone.level for zone in self.zones) != ["red", "yellow"]:
            raise ValueError("esperadas exatamente uma zona red e uma yellow")
        return self


class FrameTelemetry(Contract):
    frame_id: NonNegative
    timestamp_ms: NonNegative
    vision: Vision
    risk: Risk
    depth: Depth | None = None       # opcional: motores sem 3D continuam no contrato antigo
    fov: FovInfo | None = None
    margem_conservadora_m: float | None = None   # largura da faixa amarela imposta pela incerteza (nao corrige o erro)

    @model_validator(mode="after")
    def lost_load_is_indeterminate(self):
        lost = self.vision.load.status == TrackingStatus.LOST
        unknown = self.risk.risk.status == RiskStatus.INDETERMINATE
        if lost != unknown:
            raise ValueError("carga perdida deve corresponder a risco indeterminate")
        if unknown and any(zone.polygon for zone in self.risk.zones):
            raise ValueError("sem avaliação não há polígonos de risco válidos")
        return self


class TelemetryIn(Contract):
    run_id: UUID
    frame: FrameTelemetry


class TelemetryRecord(TelemetryIn):
    received_at: datetime


class LatestTelemetry(Contract):
    telemetry: TelemetryRecord
    stale: bool
    run_finished: bool
