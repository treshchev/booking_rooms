from fastapi import APIRouter

from src.schemas import HealthResponse

router = APIRouter(tags=["system"])


@router.get("/health", operation_id="healthCheck")
async def health_check() -> HealthResponse:
    return HealthResponse()
