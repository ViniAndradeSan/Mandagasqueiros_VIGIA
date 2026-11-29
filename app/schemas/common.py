"""Tipos comuns do contrato HTTP, sem dependências do motor."""
from enum import StrEnum
from typing import Annotated
from pydantic import BaseModel, ConfigDict, Field


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False, frozen=True)


NonNegative = Annotated[int, Field(ge=0, strict=True)]
TrackId = Annotated[int, Field(ge=-1, strict=True)]
PositiveFloat = Annotated[float, Field(gt=0)]
NonNegativeFloat = Annotated[float, Field(ge=0)]
Percent = Annotated[float, Field(ge=0, le=100)]
PixelPoint = tuple[int, int]
PixelBox = tuple[int, int, int, int]
Polygon = Annotated[list[PixelPoint], Field(min_length=3)]


class TrackingStatus(StrEnum):
    TRACKING = "tracking"
    LOST = "lost"


class RiskLevel(StrEnum):
    GREEN = "green"
    YELLOW = "yellow"
    RED = "red"
    NONE = "none"


class RiskStatus(StrEnum):
    MONITORING = "monitoring"
    INTRUSION = "intrusion_detected"
    INDETERMINATE = "indeterminate"


class Assessment(StrEnum):
    HOMOGRAPHY = "homography_2d"
    UNAVAILABLE = "unavailable"


class Signal(StrEnum):
    STRONG_SWAY = "strong_sway"
    PEOPLE_GROUPED = "people_grouped"
    LOAD_DESCENDING_FAST = "load_descending_fast"


class ScaleSource(StrEnum):
    LOCAL = "homography_local_scale"
    HUMAN = "homography_human_scale"
    DEFAULT = "homography_default"


class Scale(Contract):
    person_height_px: PositiveFloat
    source: ScaleSource


def validate_box(box: PixelBox) -> PixelBox:
    x1, y1, x2, y2 = box
    if x2 < x1 or y2 < y1:
        raise ValueError("bbox deve estar no formato x1,y1,x2,y2, em ordem")
    return box
