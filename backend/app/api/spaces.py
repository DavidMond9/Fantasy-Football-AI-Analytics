import json
import os
import secrets
import time

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from app.providers.nfl import refresh
from app.providers.draft_scores import refresh_scores
from pydantic import BaseModel, Field

from app.api.auth import current
from app.validation.review import review
from app.api.presentation import present
from app.analytics.scenarios import scenario
from app.analytics.simulation import PROMPT as SIMULATION_PROMPT
from app.analytics.trades import restore, saved_trade
from app.ai.chat import PROMPTS, answer
from app.ai.analyst import model_name
from app.storage.db import access, database
from app.fixtures.demo import sample
from app.providers.importer import download

router = APIRouter()


@router.get("/session")
def session(user=Depends(current)):
    with database() as q:
        rows = q("""select s.id,s.name,s.external_id,s.source,s.updated,s.owner from spaces s
                    join members m on m.space=s.id where m.account=? order by s.updated desc""", user)
        spaces = [dict(id=r["id"], name=r["name"], admin=r["owner"] == user, source=r["source"],
                       updated=r["updated"], external=r["external_id"]) for r in rows]
        return dict(username=q("select username from accounts where id=?", user).fetchone()["username"],
                    spaces=spaces, model=model_name(), prompts=[*PROMPTS, SIMULATION_PROMPT], ai=bool(os.getenv("OPENAI_API_KEY")))


class Import(BaseModel):
    league_id: str = Field(pattern=r"^(demo|[0-9]{1,24})$")


@router.post("/imports")
async def load(body: Import, background: BackgroundTasks, user=Depends(current)):
    key = body.league_id
    source = "demo" if key == "demo" else "sleeper"
    seasons = sample() if source == "demo" else await download(key)
    with database() as q:
        space = q("""insert into spaces values(?,?,?,?,?,?)
            on conflict(owner,source,external_id) do update set updated=excluded.updated,name=excluded.name
            returning id""", secrets.token_hex(12), user, source, key, seasons[0]["name"], int(time.time())).fetchone()["id"]
        q("insert into members values(?,?) on conflict do nothing", space, user)
        q("delete from seasons where space=?", space)
        for s in seasons:
            q("insert into seasons values(?,?,?,?)", space, s["year"], s["id"], json.dumps(s))
    if source == "sleeper":
        background.add_task(refresh, [s["year"] for s in seasons])
        for snapshot in seasons:
            background.add_task(refresh_scores, snapshot)
    return {"id": space}


def read(q, user, space, year):
    access(q, user, space)
    row = q("select payload from seasons where space=? and year=?", space, year).fetchone()
    if not row:
        raise HTTPException(404, "Season unavailable")
    return json.loads(row["payload"])


def history(q, user, space):
    rows = q("""select question,answer from messages where account=? and space=?
                order by created desc limit 100""", user, space)
    items = [dict(question=r["question"], **json.loads(r["answer"])) for r in rows]
    return items[::-1]


@router.get("/spaces/{space}")
def details(space: str, year: int | None = None, user=Depends(current)):
    with database() as q:
        access(q, user, space)
        years = [r["year"] for r in q("select year from seasons where space=? order by year desc", space)]
        year = year or years[0]
        data = read(q, user, space, year)
        messages = history(q, user, space)
        legacy = [m for m in messages if saved_trade(m)]
        refreshable = [m for m in messages if not m.get("replay") and m.get("evidence")
                       and len(m.get("years") or [m.get("year")]) == 1 and
                       any(k in m["question"].lower() for k in ("draft", "injur"))]
        if legacy or refreshable:
            seasons = [json.loads(row["payload"]) for row in q(
                "select payload from seasons where space=?", space)]
    cache = {}
    for m in refreshable:
        key = m["question"], (m.get("years") or [m.get("year")])[0]
        if key not in cache:
            subset = [s for s in seasons if s["year"] == key[1]]
            cache[key] = scenario(m["question"], subset) if subset else None
        if cache[key] and cache[key].get("replay"):
            m.update(review(cache[key], seasons), evidence=[], refreshed=True)
    for m in legacy:
        restore(m, seasons, cache)
        if m.get("trade_details"):
            checked = review(m, seasons)
            checked.setdefault("question", m["question"])
            m.clear()
            m.update(checked)
    return dict(data=data, years=years, messages=[present(m) for m in messages])


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=600)
    deep: bool = False


@router.post("/spaces/{space}/chat")
async def ask(space: str, body: Question, user=Depends(current)):
    with database() as q:
        access(q, user, space)
        context = history(q, user, space)
        seasons = [json.loads(r["payload"]) for r in q(
            "select payload from seasons where space=? order by year desc", space)]
    if not seasons:
        raise HTTPException(404, "Import a league first.")
    recent = [dict(question=m["question"], answer=m["summary"][:800], calculation=m.get("calculation"),
                   years=m.get("years") or ("all" if m.get("all_seasons") else [m.get("year")]),
                   method=m.get("explanation", "")[:800]) for m in context[-3:]]
    question = body.question.strip()
    shortcut = question in PROMPTS and not body.deep
    result = await answer(seasons[0], question, recent, None if shortcut else seasons, body.deep)
    if shortcut:
        result["years"] = [seasons[0]["year"]]
    with database() as q:
        q("insert into messages values(?,?,?,?,?,?)", secrets.token_hex(12), space, user,
          time.time_ns(), body.question, json.dumps(result))
    return present({"question": body.question, **result})
