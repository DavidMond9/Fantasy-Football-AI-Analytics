"""Sleeper league discovery and preview routes."""
import httpx
from fastapi import APIRouter, Depends, Path

from app.api import auth
from app.providers.importer import get
from app.providers.sleeper import preview

router = APIRouter()


@router.get("/leagues/sleeper/user/{username}/{year}")
async def discover(username: str = Path(pattern=r"^[a-zA-Z0-9_]{1,40}$"),
                   year: int = Path(ge=2000, le=2100), user=Depends(auth.current)):
    async with httpx.AsyncClient(base_url="https://api.sleeper.app", timeout=12) as client:
        profile = await get(client, f"user/{username}")
        if not profile:
            return []
        leagues = await get(client, f"user/{profile['user_id']}/leagues/nfl/{year}")
        return [{"id": item["league_id"], "name": item["name"]} for item in leagues or []]


@router.get("/leagues/sleeper/{league_id}")
async def lookup(league_id: str = Path(pattern=r"^[0-9]{1,24}$")):
    async with httpx.AsyncClient(base_url="https://api.sleeper.app", timeout=8) as client:
        return await preview(league_id, client)
