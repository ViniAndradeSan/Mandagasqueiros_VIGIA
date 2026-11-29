from typing import Annotated
from uuid import UUID
from fastapi import APIRouter, Query, Response
from app.api.dependencies import StateDep
from app.schemas.alerts import AlertIn, AlertRecord

router = APIRouter(tags=["Alerts"])


@router.post("/alerts", status_code=201, response_model=AlertRecord,
             responses={200: {"description": "Evento já registrado (retry)"}})
def ingest(payload: AlertIn, store: StateDep, response: Response):
    record, created = store.ingest_alert(payload)
    if not created:
        response.status_code = 200
    return record


@router.get("/alerts", response_model=list[AlertRecord])
def list_alerts(run_id: UUID, store: StateDep,
                offset: Annotated[int, Query(ge=0)] = 0,
                limit: Annotated[int, Query(ge=1, le=100)] = 50):
    return store.list_alerts(run_id, offset, limit)


@router.get("/alerts/{event_id}", response_model=AlertRecord)
def get_alert(event_id: UUID, run_id: UUID, store: StateDep):
    return store.get_alert(run_id, event_id)
