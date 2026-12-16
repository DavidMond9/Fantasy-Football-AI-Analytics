import httpx
from fastapi import FastAPI, HTTPException, Path

from .providers.sleeper import preview

app = FastAPI(title="League IQ")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/leagues/sleeper/{league_id}")
async def lookup(league_id: str = Path(pattern=r"^[0-9]{1,24}$")):
    try:
        async with httpx.AsyncClient(base_url="https://api.sleeper.app", timeout=8) as client:
            return await preview(league_id, client)
    except LookupError as exc:
        if isinstance(exc, KeyError):
            raise HTTPException(502, "Incomplete Sleeper response") from exc
        raise HTTPException(404, "League not found") from exc
    except (ValueError, httpx.HTTPError) as exc:
        raise HTTPException(502, "Could not load Sleeper history") from exc
