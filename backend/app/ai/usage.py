"""Server-side per-call accounting. No prompts, answers, credentials or account identifiers."""
import argparse
import asyncio
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
from pathlib import Path
import secrets
from time import monotonic

from dotenv import load_dotenv
from fastapi import HTTPException

from app.storage.db import database

DDL = Path(__file__).resolve().parents[3] / "database/migrations/0005_model_usage.sql"


def today():
    return datetime.now(timezone.utc).date().isoformat()


def rates(model):
    try:
        config = json.loads(os.getenv("AI_RATES_PER_MILLION") or "{}")
        if not isinstance(config, dict):
            raise ValueError
        if model not in config:
            return None
        values = config[model]
        if not isinstance(values, list) or len(values) != 3:
            raise ValueError
        prices = tuple(Decimal(str(v)) for v in values)
        if any(not v.is_finite() or v < 0 for v in prices):
            raise ValueError
        return prices
    except (ValueError, InvalidOperation, TypeError):
        raise HTTPException(503, "Check the server's model pricing configuration.") from None


def reserve(request_id, model):
    try:
        value = os.getenv("AI_DAILY_CALL_LIMIT", "").strip()
        limit = int(value) if value else None
        if limit is not None and limit < 0:
            raise ValueError
    except ValueError:
        raise HTTPException(503, "Check the server's daily model call limit.") from None
    key = secrets.token_hex(16)
    with database() as q:
        if os.getenv("DATABASE_URL"):
            q("select pg_advisory_xact_lock(7281, 1)")
        else:
            q("begin immediate")
        day = today()
        if limit is not None and q("select count(*) as n from model_usage where day_utc=?", day).fetchone()["n"] >= limit:
            raise HTTPException(429, "Daily AI call limit reached. Try a built-in ranking or wait until midnight UTC.")
        q("insert into model_usage(id,request_id,day_utc,model,status) values(?,?,?,?,?)",
          key, request_id, day, model, "pending")
    return key


def finish(key, status, elapsed, usage, prices):
    inp, out = usage.get("input_tokens"), usage.get("output_tokens")
    cached = (usage.get("input_tokens_details") or {}).get("cached_tokens", 0)
    cost = None
    if not (all(type(n) is int and n >= 0 for n in (inp, out, cached)) and cached <= inp):
        inp = out = cached = None
    elif prices is not None:
        regular, discounted, generated = prices
        cost = round(((inp - cached) * regular + cached * discounted + out * generated) * 1000)
    with database() as q:
        q("""update model_usage set status=?, latency_ms=?, input_tokens=?, cached_tokens=?,
             output_tokens=?, cost_nano_usd=? where id=?""", status, elapsed, inp, cached, out, cost, key)


async def post(client, model, request_id, **kwargs):
    prices = rates(model)
    key = await asyncio.to_thread(reserve, request_id, model)
    start = monotonic()
    status, usage = "failed", {}
    try:
        response = await client.post("https://api.openai.com/v1/responses", **kwargs)
        response.raise_for_status()
        body = response.json()
        usage = body.get("usage") or {}
        status = "completed" if body.get("status") == "completed" else "incomplete"
        return body
    finally:
        elapsed = round((monotonic() - start) * 1000)
        await asyncio.shield(asyncio.to_thread(finish, key, status, elapsed, usage, prices))


def report(day):
    with database() as q:
        rows = q("""select model, count(*) as calls, count(distinct request_id) as questions,
            sum(case when status='completed' then 1 else 0 end) as completed,
            sum(case when status='pending' then 1 else 0 end) as pending,
            count(input_tokens) as metered_calls, sum(input_tokens) as input_tokens,
            sum(cached_tokens) as cached_tokens, sum(output_tokens) as output_tokens,
            count(cost_nano_usd) as priced_calls, sum(cost_nano_usd) as nanos,
            avg(latency_ms) as mean_ms
            from model_usage where day_utc=? group by model order by model""", day)
        data = [dict(r) for r in rows]
    for row in data:
        nanos = row.pop("nanos")
        row["estimated_usd_priced_calls_only"] = float(nanos) / 1e9 if nanos is not None else None
        if row["mean_ms"] is not None:
            row["mean_ms"] = round(row["mean_ms"])
    return dict(day_utc=day, models=data)


def main():
    load_dotenv(".env", interpolate=False)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--day", default=today())
    parser.add_argument("--install", action="store_true")
    args = parser.parse_args()
    if args.install:
        if os.getenv("DATABASE_URL"):
            from app.storage.pg import connect
            with connect(os.environ["DATABASE_URL"]) as pg:
                pg.execute(DDL.read_text(encoding="utf8"))
        else:
            from app.storage.db import init
            init()
    print(json.dumps(report(args.day), indent=2))


if __name__ == "__main__":
    main()
