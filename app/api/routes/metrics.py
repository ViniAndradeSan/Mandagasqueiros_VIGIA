from uuid import UUID
from fastapi import APIRouter
from app.api.dependencies import StateDep
from app.schemas.metrics import MetricsIn, MetricsRecord

router = APIRouter(tags=["Metrics"])


@router.post("/metrics", response_model=MetricsRecord)
def ingest(payload: MetricsIn, store: StateDep):
    return store.ingest_metrics(payload)


@router.get("/metrics", response_model=MetricsRecord)
def get_metrics(run_id: UUID, store: StateDep):
    return store.get_metrics(run_id)
