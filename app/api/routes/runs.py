from uuid import UUID
from fastapi import APIRouter
from app.api.dependencies import StateDep
from app.schemas.runs import RunCreate, RunInfo, RunStatus

router = APIRouter(tags=["Runs"])


@router.post("/runs", status_code=201, response_model=RunInfo)
def create_run(payload: RunCreate, store: StateDep):
    return store.create_run(payload)


@router.get("/runs", response_model=list[RunInfo])
def list_runs(store: StateDep):
    return store.list_runs()


@router.post("/runs/{run_id}/finish", response_model=RunInfo)
def finish_run(run_id: UUID, store: StateDep):
    return store.finish_run(run_id)


@router.get("/status", response_model=RunStatus)
def status(run_id: UUID, store: StateDep):
    return store.status(run_id)
