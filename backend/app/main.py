from contextlib import asynccontextmanager

import httpx
from fastapi import Depends, FastAPI, Path, Request
from fastapi.responses import JSONResponse

from . import auth, spaces
from .db import init
from .providers.sleeper import preview


@asynccontextmanager
async def lifespan(app):
    init()
    yield


app = FastAPI(title="League IQ", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(spaces.router)


@app.middleware("http")
async def protect(request: Request, call_next):
    if request.method in ("POST", "DELETE") and request.headers.get("x-league-iq") != "1":
        return JSONResponse({"detail": "Missing app header"}, status_code=403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(httpx.HTTPError)
async def upstream(request, exc):
    name = "Chat service" if request.url.path.endswith("/chat") else "Sleeper"
    return JSONResponse({"detail": name + " request failed. Check configuration and retry."}, status_code=502)


@app.exception_handler(ValueError)
@app.exception_handler(LookupError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Incomplete provider response. Check the league ID or question."}, status_code=502)


@app.get("/leagues/sleeper/user/{username}/{year}")
async def discover(username: str = Path(pattern=r"^[a-zA-Z0-9_]{1,40}$"),
                   year: int = Path(ge=2000, le=2100), user=Depends(auth.current)):
    from .providers.importer import get
    async with httpx.AsyncClient(base_url="https://api.sleeper.app", timeout=12) as client:
        profile = await get(client, f"user/{username}")
        if not profile:
            return []
        leagues = await get(client, f"user/{profile['user_id']}/leagues/nfl/{year}")
        return [{"id": item["league_id"], "name": item["name"]} for item in leagues or []]


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/leagues/sleeper/{league_id}")
async def lookup(league_id: str = Path(pattern=r"^[0-9]{1,24}$")):
    async with httpx.AsyncClient(base_url="https://api.sleeper.app", timeout=8) as client:
        return await preview(league_id, client)
