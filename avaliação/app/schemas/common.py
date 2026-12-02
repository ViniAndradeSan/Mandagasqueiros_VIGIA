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
    GEO3D_ALTURA_MEDIDA = "geo3d_altura_medida"
    GEO3D_PENDULUM = "geo3d_pendulum"
    GEO3D_PENDULUM_ESCALA = "geo3d_pendulum+scale"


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


class Depth(Contract):
    """Estimativas de profundidade/altura da carga por quadro (motor geo3d)."""
    prumo_m: float | None = None
    escala_m: float | None = None
    final_m: float | None = None
    peso_escala: float
    erro_h_m: float
    prumo_ok: bool
    largura_px: float
    metodo: Assessment
    gancho_m: float | None = None             # altura pelo gancho (cabo de comprimento conhecido)
    divergencia_gancho_m: NonNegativeFloat | None = None
    fonte_altura: str | None = None           # prumo | gancho | prumo+gancho | gancho(retido)
    gancho_rejeitado: bool | None = None      # gancho descartado por discordar > 1 m do prumo valido
    S_gancho_m: PositiveFloat | None = None   # gancho acima do centro da carga em uso (calibracao ou recalibrado no icamento)


class DepthSummary(Contract):
    """Metricas de profundidade do resumo.json."""
    metodo: str
    pct_fusao_escala: float
    pct_prumo_congelado: float
    pct_escala_descartada: float
    erro_altura_admitido_m: float
    erro_altura_medio_m: float | None = None
    pct_altura_por_gancho: Percent | None = None


class FovInfo(Contract):
    """Confianca no FOV da camera: o maior limitador de precisao do prumo depois da altura."""
    graus: PositiveFloat
    fonte: str                                # arquivo | geocalib | desconhecida | manual
    calibrado: bool
    incerteza_graus: NonNegativeFloat
    aviso: str | None = None
    nota: str | None = None                   # ex.: FOV confirmado/tabuleiro fora da faixa tipica (nao e aviso)
    foco_diverge_pct: NonNegativeFloat | None = None


class ZonaConservadora(Contract):
    margem_media_m: NonNegativeFloat | None = None
    margem_max_m: NonNegativeFloat | None = None


def validate_box(box: PixelBox) -> PixelBox:
    x1, y1, x2, y2 = box
    if x2 < x1 or y2 < y1:
        raise ValueError("bbox deve estar no formato x1,y1,x2,y2, em ordem")
    return box
