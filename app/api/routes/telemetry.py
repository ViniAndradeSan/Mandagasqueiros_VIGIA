from uuid import UUID
from fastapi import APIRouter
from app.api.dependencies import StateDep
from app.schemas.telemetry import TelemetryIn, TelemetryRecord, LatestTelemetry

router = APIRouter(tags=["Telemetry"])


@router.post("/telemetry", response_model=TelemetryRecord)
def ingest(payload: TelemetryIn, store: StateDep):
    return store.ingest_telemetry(payload)


@router.get("/telemetry/latest", response_model=LatestTelemetry)
def latest(run_id: UUID, store: StateDep):
    return store.latest(run_id)
