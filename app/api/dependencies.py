from typing import Annotated
from fastapi import Depends, Request
from app.services.state import StateService


def get_state(request: Request) -> StateService:
    return request.app.state.store


StateDep = Annotated[StateService, Depends(get_state)]
