import asyncio
import json
import os
import sys
from datetime import UTC, datetime
from typing import Literal, TypedDict

import httpx
from langgraph.graph import END, START, StateGraph
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from .tools import BOOK

AS_OF = datetime(2026, 12, 14, 10, tzinfo=UTC)
Option = Literal["CASH", "STOCK", "DECLINE"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Election(Strict):
    revision: int = Field(strict=True, ge=1, le=9999)
    units: int = Field(strict=True, gt=0, le=10**9)
    option: Option


class Notice(Strict):
    event: str = Field(pattern=r"^CA-[0-9]{4}$")
    issuer: str = Field(min_length=2, max_length=55)
    revision: int = Field(strict=True, ge=1, le=9999)
    cutoff: AwareDatetime
    eligible: int = Field(strict=True, gt=0, le=10**9)
    options: list[Option] = Field(min_length=1, max_length=3)
    election: Election | None

    @model_validator(mode="after")
    def consistent(self):
        if len(set(self.options)) != len(self.options) or (
            self.election and self.election.revision > self.revision
        ):
            raise ValueError("Duplicate option or future election")
        if not 2000 <= self.cutoff.year <= 2100:
            raise ValueError("Unsupported date")
        self.cutoff = self.cutoff.astimezone(UTC)
        return self


async def retrieve(codes):
    params = StdioServerParameters(command=sys.executable, args=["-m", "desk.tools"])
    async with (
        stdio_client(params) as (read, write),
        ClientSession(read, write) as client,
    ):
        await client.initialize()
        result = await client.call_tool("lookup_controls", {"codes": codes})
        if result.isError:
            raise ValueError("Tool error")
        return json.loads(result.content[0].text)


class State(TypedDict, total=False):
    items: list[Notice]
    rows: list[dict]
    use_model: bool


def positions(s):
    rows = []
    for n in s["items"]:
        e = n.election
        flags = []
        if e is None:
            flags.append("NO_INSTRUCTION")
        else:
            if e.revision != n.revision:
                flags.append("STALE")
            if e.units > n.eligible:
                flags.append("QUANTITY")
            if e.option not in n.options:
                flags.append("OPTION")
        rows.append({"notice": n.model_dump(mode="json"), "flags": flags})
    return {"rows": rows}


def deadlines(s):
    rows = []
    for n, r in zip(s["items"], s["rows"]):
        seconds = (n.cutoff - AS_OF).total_seconds()
        flags = list(r["flags"])
        if seconds <= 0:
            flags.insert(0, "EXPIRED")
        elif seconds <= 7200:
            flags.append("URGENT")
        blocked = any(c != "URGENT" for c in flags)
        rows.append(
            dict(
                r,
                flags=flags or ["CLEAR"],
                blocked=blocked,
                priority="P1" if seconds <= 7200 else "P2" if blocked else "P3",
            )
        )
    return {"rows": rows}


async def controls(s):
    codes = sorted({c for r in s["rows"] for c in r["flags"]})
    expected = {c: BOOK[c] for c in codes}
    try:
        book = await asyncio.wait_for(retrieve(codes), timeout=18)
        if book != expected:
            raise ValueError("Control mismatch")
        source = "MCP stdio"
    except Exception:
        book, source = expected, "Local fallback"
    return {
        "rows": [
            dict(r, source=source, controls=[book[c] for c in r["flags"]])
            for r in s["rows"]
        ]
    }


async def focus(s):
    rows = []
    async with httpx.AsyncClient(trust_env=False, timeout=25) as client:
        for r in s["rows"]:
            choices = [x[2] for x in r["controls"]]
            index = 0
            origin = "Rules"
            if s.get("use_model") and os.getenv("BEACON_MODEL"):
                origin = "Model unavailable · rules"
                try:
                    response = await client.post(
                        "http://127.0.0.1:11434/api/generate",
                        json={
                            "model": os.environ["BEACON_MODEL"],
                            "stream": False,
                            "format": "json",
                            "prompt": 'Choose one follow-up to clarify this exception. Return JSON {"index":0} using a zero-based index. '
                            + json.dumps(
                                {
                                    "priority": r["priority"],
                                    "flags": r["flags"],
                                    "choices": choices,
                                }
                            ),
                        },
                    )
                    response.raise_for_status()
                    i = json.loads(response.json()["response"])["index"]
                    if type(i) is int and 0 <= i < len(choices):
                        index, origin = i, "Ollama"
                except (httpx.HTTPError, ValueError, TypeError, KeyError):
                    pass
            rows.append(dict(r, followup=choices[index], origin=origin))
    return {"rows": rows}


builder = StateGraph(State)
builder.add_sequence([positions, deadlines, controls, focus])
builder.add_edge(START, "positions")
builder.add_edge("focus", END)
graph = builder.compile()


async def analyze(items, use_model=False):
    return (await graph.ainvoke({"items": items, "use_model": use_model}))["rows"]
