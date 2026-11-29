"""Entrega apenas clipes concluídos e associados a eventos registrados."""
from pathlib import Path
import os
from uuid import UUID
from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse
from app.api.dependencies import StateDep

router = APIRouter(tags=['Evidence'])
DEFAULT_ROOT = Path(__file__).resolve().parents[3] / 'data' / 'evidence'


@router.get('/alerts/{event_id}/clip', response_class=FileResponse,
            responses={404: {'description': 'Clipe indisponível ou ainda em gravação'}})
def get_clip(event_id: UUID, run_id: UUID, store: StateDep):
    event = store.get_alert(run_id, event_id).event
    root = Path(os.getenv('VIGIA_EVIDENCE_ROOT') or DEFAULT_ROOT).resolve()
    directory = (root / str(run_id)).resolve()
    if not event.clip or Path(event.clip).suffix.lower() != '.mp4':
        raise HTTPException(404, 'clipe indisponível')
    path = (directory / event.clip).resolve()
    if not directory.is_relative_to(root) or path.parent != directory or not path.is_file() or path.stat().st_size == 0:
        raise HTTPException(404, 'clipe indisponível ou ainda em gravação')
    return FileResponse(path, media_type='video/mp4', filename=path.name, content_disposition_type='inline')
