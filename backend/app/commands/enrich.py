"""Add new metadata to existing snapshots without replacing scores, rosters or chats."""
import asyncio
import json
import sys

from app.storage.db import database
from app.providers.importer import download


async def enrich(league_id):
    snapshots = {s["id"]: s for s in await download(league_id)}
    with database() as q:
        rows = q("""select seasons.* from seasons join spaces on spaces.id=seasons.space
                    where spaces.source='sleeper' and spaces.external_id=?""", league_id).fetchall()
        for row in rows:
            fresh = snapshots.get(row["external_id"])
            if not fresh:
                continue
            old = json.loads(row["payload"])
            old.setdefault("player_positions", {}).update({
                k: v for k, v in fresh["player_positions"].items() if v})
            slots = {(g["week"], g["team"], p["player"]): p["slot"]
                     for g in fresh["games"] for p in g["starters"] if p.get("slot")}
            for game in old["games"]:
                for player in game["starters"]:
                    slot = slots.get((game["week"], game["team"], player["player"]))
                    if slot:
                        player.setdefault("slot", slot)
            bids = {t["id"]: t["bid"] for t in fresh["transactions"] if t.get("bid") is not None}
            for tx in old["transactions"]:
                if tx["id"] in bids:
                    tx.setdefault("bid", bids[tx["id"]])
            changed = q("""update seasons set payload=? where space=? and year=? and payload=?""",
                        json.dumps(old), row["space"], row["year"], row["payload"]).rowcount
            print(row["year"], "updated" if changed else "skipped concurrent change",
                  len(old["player_positions"]), "positions", len(bids), "bids available")


if __name__ == "__main__":
    from dotenv import load_dotenv
    load_dotenv(".env")
    if len(sys.argv) != 2 or not sys.argv[1].isdecimal():
        sys.exit("Usage: python -m app.commands.enrich LEAGUE_ID")
    asyncio.run(enrich(sys.argv[1]))
