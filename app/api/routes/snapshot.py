from uuid import UUID

from fastapi import APIRouter, Request
from fastapi.responses import Response

from app.api.dependencies import StateDep

router = APIRouter(tags=["Snapshot"])


@router.post("/snapshot", status_code=204)
async def ingest_snapshot(run_id: UUID, request: Request, store: StateDep) -> Response:
    data = await request.body()
    if not data:
        return Response(status_code=400)
    if len(data) > 1_500_000:
        return Response(status_code=413)
    store.ingest_snapshot(run_id, data)
    return Response(status_code=204)


@router.get("/snapshot")
def get_snapshot(run_id: UUID, store: StateDep) -> Response:
    data = store.get_snapshot(run_id)
    return Response(content=data, media_type="image/jpeg", headers={
        "Cache-Control": "no-store, max-age=0",
    })
