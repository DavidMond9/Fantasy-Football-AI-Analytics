"""Aggregate stored answer structure across this installation without printing chat content."""
from collections import Counter
import json
import os
from pathlib import Path
import sqlite3
from contextlib import closing

from dotenv import load_dotenv

from app.api.presentation import present


def measure(rows):
    counts = Counter(dict(saved=0, unrenderable=0, with_rows_or_tables=0, with_method=0,
                          with_multiple_tables=0, hidden_breakdown=0, with_verified_sum=0,
                          with_query_results=0))
    for (raw,) in rows:
        counts["saved"] += 1
        try:
            answer = json.loads(raw)
            view = present(dict(answer, question=""))
            tables = [t for t in view.get("tables", []) if t.get("rows")]
            flags = dict(
                with_rows_or_tables=bool(tables or view.get("rows") or view.get("trade_details")),
                with_method=bool(view.get("explanation")),
                with_multiple_tables=len(tables) > 1,
                hidden_breakdown=bool(view.get("validation_note")),
                with_verified_sum=any(t.get("verified") is not None for t in tables),
                with_query_results=any(e.get("rows") for e in answer.get("evidence", [])),
            )
        except (TypeError, ValueError, KeyError, IndexError, AttributeError):
            counts["unrenderable"] += 1
            continue
        counts.update(flags)
    return dict(counts)


def main():
    load_dotenv(".env", interpolate=False)
    url = os.getenv("DATABASE_URL")
    if url:
        from app.storage.pg import connect
        with connect(url) as db:
            db.execute("set transaction read only")
            size = db.execute("select pg_database_size(current_database())").fetchone()[0]
            with db.cursor(name="answer_metrics") as cursor:
                cursor.execute("select answer from league_iq.messages")
                result = measure(cursor)
            result["database_bytes"] = size
    else:
        path = Path(os.getenv("SQLITE_PATH") or "league.sqlite3")
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            result = measure(db.execute("select answer from messages"))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
