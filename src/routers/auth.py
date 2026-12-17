from fastapi import APIRouter

from src.dependencies import AuthServiceDep
from src.schemas import TokenRequest, TokenResponse

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/token", operation_id="issueToken")
async def issue_token(body: TokenRequest, service: AuthServiceDep) -> TokenResponse:
    token = await service.issue_token(body.username, body.password)
    return TokenResponse(access_token=token)
