# Beacon · Corporate Actions Control Tower

**What happens when a custodian moves a deadline after an analyst has already checked an election?** Beacon reopens review, retains the prior decision and flags the exact controls that now fail.

[Windows guide in Polish](START_PL.md) · [Initial feed](samples/notices.json) · [Amendment](samples/amendment.json) · [Control library](desk/book.json)

## Three-minute customer demo

Use a fresh database. The scenario clock is frozen at **14 December 2026, 10:00 UTC**. The six fictional events include four blocked cases. All decisions are internal. No instruction leaves the application.

1. Open **CA-4101**. The 12,000 elected units match the eligible balance. The deadline is 90 minutes away. Add a rationale and click **Mark ready**. Ask the customer who should own a late change.
2. Select **Import notice**, then **Analyze & import**. Revision 2 moves the cutoff to 09:30 UTC. The existing instruction still references revision 1. Readiness is now blocked by both EXPIRED and STALE. Open review history to show the superseded decision.
3. **Escalate** with a note. Import **Rev 3 · Reconfirmed**. A revised deadline and matching election remove both blockers. The event remains Pending until a reviewer acts.
4. Export JSON and inspect the evidence behind each decision. Try resending revision 2. A stale notice cannot overwrite revision 3.

**Pilot proposal.** Replay de-identified amendments with desk leads. Track the share of superseded reviews reopened, missed exceptions against dual-reviewed labels, time to re-review and false escalations. Establish a baseline before claiming time savings.

## Run locally

On Windows with Python 3.12–3.14 run `.\start_windows.bat` in PowerShell. On Linux use the following commands.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m unittest discover -v
python -m uvicorn desk.app:app --port 8010 --no-access-log
```

Open [the local desk](http://127.0.0.1:8010). SQLite stores snapshots in beacon.sqlite3. For an independent run set BEACON_FILE to a new path before startup. Start a single worker. The initial feed loads when the database is empty.

For PostgreSQL stop the standalone server and run `docker compose up --build` at the same address. The named database volume survives `docker compose down`. The two modes have independent data. Compose credentials are for isolated demos. To run unit tests against PostgreSQL set BEACON_TEST_URL to a **fresh disposable database**. The test suite writes snapshots and requires a new database for each run.

## Agent workflow and decision boundaries

LangGraph runs four specialized steps in sequence. Three are deterministic. Only the last can use a model.

| Node | Responsibility | Failure handling |
|---|---|---|
| positions | Compare option, revision and integer units with the notice | Missing, outdated, excessive or unsupported elections block readiness |
| deadlines | Normalize UTC and assign P1 within two hours or after cutoff, P2 for other blockers and P3 otherwise | At the cutoff the election is expired. Urgency alone allows review |
| controls | Retrieve the prescribed actions through a read-only MCP stdio server | Check returned content against the bundled control book and visibly fall back on mismatch or failure |
| focus | Select an additional follow-up from the allowed controls | Default to the first check if the model fails or returns an invalid index |

Run `python -m desk.tools` to connect a stdio MCP client. The lookup_controls tool receives only control codes. To exercise the optional model locally, start Ollama with an installed local model, set BEACON_MODEL to its name before launching Beacon, then tick the checkbox during import. The loopback request contains priority, flags and candidate checks. The model cannot change controls, state or eligibility. This integration is tested with mocks. No model or cloud key is required. Leave external tracing disabled.

Human review happens outside the graph. Every accepted change inserts a full snapshot keyed by event and version. Two concurrent writers cannot both append the same version. A losing writer receives HTTP 409. Notice revision tracks the source feed. Version tracks every internal transition. Replaying the exact current notice preserves the decision. Any newer revision for the same issuer invalidates the previous review even if the only change is the revision number.

## REST contract

| Method | Route | Purpose |
|---|---|---|
| GET | /api/cases | Current queue, scenario time and database |
| GET | /api/cases/CA-4101 | Snapshot history, newest first |
| POST | /api/notices | JSON with notice and optional use_model boolean |
| POST | /api/cases/CA-4101/review | JSON with current version, state (Ready or Escalated) and note of 5–400 characters |

Example review on a fresh instance, using a POSIX shell:

```sh
curl -H 'Content-Type: application/json' -d '{"version":1,"state":"Ready","note":"Reviewed position and terms"}' http://127.0.0.1:8010/api/cases/CA-4101/review
```

## Limitations

This simulator uses simplified election snapshots and a fixed business clock. The audit timestamp is real UTC. There is no live custodian feed, scheduling, authentication, tamper-proof ledger or outbound execution. Intake and Reviewer are labels. Partial quantities are allowed. The simulation assumes a new source revision for any correction. Use fictional data only and bind to loopback. A deployment needs identity-bound approvals, signed source records, real-time cutoff checks, calendars, retention controls and independent operational validation.
