"""Verificação de disponibilidade do servidor HTTP."""

from fastapi import APIRouter

router = APIRouter(tags=["Health"])


@router.get("/health", summary="Verificar disponibilidade da API")
async def health_check() -> dict[str, str]:
    """Confirma que a API responde; não verifica câmera ou motor de IA."""
    return {"status": "ok", "service": "vigia-api"}
