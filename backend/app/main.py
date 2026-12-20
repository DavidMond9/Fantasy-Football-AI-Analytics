from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import auth, leagues, spaces
from app.storage.db import init


@asynccontextmanager
async def lifespan(app):
    init()
    yield


app = FastAPI(title="League IQ", lifespan=lifespan)
app.include_router(auth.router)
app.include_router(spaces.router)
app.include_router(leagues.router)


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


@app.get("/health")
def health():
    return {"status": "ok"}
