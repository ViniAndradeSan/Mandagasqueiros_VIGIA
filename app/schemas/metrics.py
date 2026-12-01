"""Contrato do resumo.json; não confunde FPS e latência HTTP."""
from datetime import datetime
from pathlib import PureWindowsPath
from uuid import UUID
from pydantic import Field, field_validator
from app.schemas.common import (
    Contract, NonNegative, NonNegativeFloat, PositiveFloat, Percent, ScaleSource, DepthSummary, FovInfo, ZonaConservadora,
)


class Metrics(Contract):
    video: str
    frames: NonNegative
    alertas_criticos: NonNegative
    fps_medio: NonNegativeFloat | None
    pct_indeterminado: Percent
    pct_aproximado: Percent
    angulo_max_observado_deg: NonNegativeFloat | None
    cobertura_balanco_pct: Percent | None
    escala_px_por_m: PositiveFloat
    escala_fonte: ScaleSource
    modelo: str
    imgsz: int = Field(gt=0, strict=True)
    largura_carga_m: PositiveFloat
    video_processado: str | None = None
    profundidade: DepthSummary | None = None
    fov: FovInfo | None = None
    zona_conservadora: ZonaConservadora | None = None

    @field_validator("video", "video_processado", "modelo")
    @classmethod
    def filename(cls, value):
        return PureWindowsPath(value).name if value is not None else None


class MetricsIn(Contract):
    run_id: UUID
    metrics: Metrics


class MetricsRecord(MetricsIn):
    received_at: datetime
