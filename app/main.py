"""Ponto de entrada ASGI; fábrica permite isolar estado nos testes."""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, FileResponse
from pathlib import Path
from app.api.routes import health, runs, telemetry, alerts, metrics, evidence, snapshot
from app.services.state import StateService, NotFound, Conflict, CapacityExceeded


def create_app(store: StateService | None = None) -> FastAPI:
    application = FastAPI(title="V.I.G.I.A. API",
        description="Camada REST de comunicação do V.I.G.I.A. — MVP local",
        version="0.4.0")
    application.state.store = store if store is not None else StateService()
    for module in (health, runs, telemetry, alerts, metrics, evidence, snapshot):
        application.include_router(module.router, prefix="/api/v1")

    @application.exception_handler(NotFound)
    async def not_found(request: Request, exc: NotFound):
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @application.exception_handler(Conflict)
    async def conflict(request: Request, exc: Conflict):
        return JSONResponse(status_code=409, content={"detail": str(exc)})

    @application.exception_handler(CapacityExceeded)
    async def capacity(request: Request, exc: CapacityExceeded):
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @application.get("/", include_in_schema=False)
    def dashboard():
        return FileResponse(Path(__file__).parent / "static" / "index.html", media_type="text/html")

    return application


app = create_app()
