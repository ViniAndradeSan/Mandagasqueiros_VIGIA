"""Ponto de entrada ASGI da API do V.I.G.I.A."""

from fastapi import FastAPI

from app.api.routes.health import router as health_router

app = FastAPI(
    title="V.I.G.I.A. API",
    description="Camada REST de comunicação do V.I.G.I.A.",
    version="0.1.0",
)

app.include_router(health_router, prefix="/api/v1")
