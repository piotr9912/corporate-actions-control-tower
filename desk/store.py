"""Append-only snapshots. The primary key arbitrates competing writers."""

import json
import os
import sqlite3
from contextlib import closing, contextmanager
from datetime import UTC, datetime

import psycopg


class Conflict(Exception):
    pass


@contextmanager
def connection():
    url = os.getenv("BEACON_DATABASE_URL")
    db = (
        psycopg.connect(url)
        if url
        else sqlite3.connect(os.getenv("BEACON_FILE", "beacon.sqlite3"), timeout=10)
    )
    try:
        with closing(db), db:
            yield lambda sql, args=(): db.execute(
                sql.replace("?", "%s") if url else sql, args
            )
    except (sqlite3.IntegrityError, psycopg.errors.UniqueViolation) as e:
        raise Conflict("Another reviewer changed this case. Refresh.") from e


def init():
    with connection() as run:
        run(
            "CREATE TABLE IF NOT EXISTS beacon_history (event TEXT, version INTEGER, snapshot TEXT NOT NULL, PRIMARY KEY(event,version))"
        )


def history(event):
    with connection() as run:
        return [
            json.loads(x[0])
            for x in run(
                "SELECT snapshot FROM beacon_history WHERE event=? ORDER BY version DESC",
                (event,),
            )
        ]


def latest():
    with connection() as run:
        rows = run(
            "SELECT snapshot FROM beacon_history JOIN (SELECT event,MAX(version) AS version FROM beacon_history GROUP BY event) AS current_rows USING(event,version)"
        )
        return sorted(
            [json.loads(r[0]) for r in rows],
            key=lambda r: (r["priority"], r["notice"]["cutoff"], r["notice"]["event"]),
        )


def append(row, version, actor, state, note):
    item = dict(
        row,
        version=version + 1,
        actor=actor,
        state=state,
        note=note,
        recorded=datetime.now(UTC).isoformat(),
    )
    with connection() as run:
        run(
            "INSERT INTO beacon_history VALUES(?,?,?)",
            (item["notice"]["event"], version + 1, json.dumps(item)),
        )
    return item


def ingest(row):
    n = row["notice"]
    records = history(n["event"])
    if not records:
        return append(row, 0, "Intake", "Pending", "New notice")
    last = records[0]
    old = last["notice"]
    if n == old:
        return last
    if n["revision"] <= old["revision"] or n["issuer"] != old["issuer"]:
        raise Conflict("Expected a newer revision for the same issuer.")
    return append(
        row,
        last["version"],
        "Intake",
        "Pending",
        f"Revision {old['revision']} replaced. Previous status ({last['state']}) no longer applies.",
    )


def decide(event, expected, state, note):
    records = history(event)
    if not records:
        raise KeyError(event)
    last = records[0]
    if last["state"] != "Pending" or expected != last["version"]:
        raise Conflict("Review is stale or already closed. Refresh.")
    if state not in ("Ready", "Escalated") or (state == "Ready" and last["blocked"]):
        raise Conflict("Resolve blockers with a newer notice or escalate.")
    return append(last, expected, "Reviewer", state, note)
