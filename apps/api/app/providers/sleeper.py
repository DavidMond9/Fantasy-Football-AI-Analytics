import httpx


async def preview(league_id: str, client: httpx.AsyncClient) -> list[dict]:
    seasons = []
    seen = set()
    while league_id and league_id != "0":
        if not league_id.isdecimal() or league_id in seen or len(seen) >= 30:
            raise ValueError("Invalid season history")
        seen.add(league_id)
        response = await client.get(f"/v1/league/{league_id}")
        response.raise_for_status()
        league = response.json()
        if league is None and not seasons:
            raise LookupError("Unknown league")
        if not isinstance(league, dict) or league.get("league_id") != league_id:
            raise ValueError("Invalid league response")
        seasons.append({
            "id": league_id,
            "name": league["name"],
            "season": league["season"],
            "teams": league["total_rosters"],
        })
        league_id = str(league.get("previous_league_id") or "")
    return seasons
