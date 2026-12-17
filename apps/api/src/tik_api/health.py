from fastapi import APIRouter, Request, Response, status
from sqlalchemy import text

from tik_api.services.providers import available_checks
from tik_api.settings import get_settings

router = APIRouter(include_in_schema=False)


@router.get("/verification-availability")
async def verification_availability(request: Request, response: Response) -> dict[str, list[str]]:
    """Operational signal for the web application, independent of wallet readiness."""
    response.headers["Cache-Control"] = "no-store"
    async with request.app.state.sessionmaker() as session:
        return {"checks": sorted(await available_checks(session, get_settings()))}


@router.get("/livez")
async def livez() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz")
async def readyz(request: Request, response: Response) -> dict[str, str]:
    if getattr(request.app.state, "shutting_down", False):
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "draining"}
    try:
        async with request.app.state.sessionmaker() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return {"status": "unavailable"}
    return {"status": "ok"}
