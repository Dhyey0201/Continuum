"""Measure engine latency against a running deployment and print p50/p95 per operation.

Operations (each repeated --runs times, sequentially, one warm keep-alive connection):
  healthz            GET /healthz: HTTP + framework floor
  extract            POST /decisions/extract (deterministic_demo extraction, no Bedrock)
  confirm            POST /decisions (new idempotency key each time)
  change_to_review   POST /events that conflicts, then GET /alerts until it is listed:
                     the engine's share of "event submission -> review rendered"
  unrelated_change   POST /events that must not alert (and is checked not to)
  mcp_initialize     new MCP session over Streamable HTTP (initialize handshake)
  mcp_tools_list     tools/list in an open session
  mcp_read_call      tools/call continuum.list_pending_reviews
  mcp_write_call     tools/call continuum.record_change (new event each time)

Every iteration of the event steps starts from the reset family-trip scenario (reset is not
timed), so later runs do not get slower by matching ever more decisions. This writes and
wipes demo data: point it only at a DEMO_MODE engine with DEMO_RESET_KEY set. Drafts count
against EXTRACT_RATE_PER_MINUTE; start the engine with EXTRACT_RATE_PER_MINUTE=0 to
benchmark extraction above the limit. Bedrock latency is not measured here.

Usage (repo root, engine running):
    services/engine/.venv/bin/python scripts/benchmark.py [--url URL] [--runs 50] [--json]
"""

import argparse
import asyncio
import json
import statistics
import sys
import time
import uuid
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "engine"))

import httpx2  # noqa: E402
from mcp import Client  # noqa: E402
from mcp.client.streamable_http import streamable_http_client  # noqa: E402

from app.config import Settings  # noqa: E402
from app.contracts_export import CONTRACTS_DIR  # noqa: E402


def _steps(name: str) -> dict[str, dict]:
    steps = json.loads((CONTRACTS_DIR / "fixtures" / f"{name}.json").read_text())["steps"]
    return {s["id"]: s["request"]["body"] for s in steps}


FAMILY = _steps("family-trip")
UNRELATED = _steps("negative-unrelated-event")["change"]


class Timer:
    def __init__(self) -> None:
        self.samples: dict[str, list[float]] = {}
        self.failures: dict[str, int] = {}

    def measure(self, name: str, fn: Callable[[], bool]) -> None:
        started = time.perf_counter()
        try:
            ok = fn()
        except (httpx2.HTTPError, KeyError, ValueError):
            ok = False  # an error envelope or a dropped connection counts as a failure
        self.record(name, (time.perf_counter() - started) * 1000, ok)

    def record(self, name: str, ms: float, ok: bool) -> None:
        self.samples.setdefault(name, [])
        self.failures.setdefault(name, 0)
        if ok:
            self.samples[name].append(ms)
        else:
            self.failures[name] += 1

    def summary(self) -> list[dict]:
        rows = []
        for name, samples in self.samples.items():
            ordered = sorted(samples)
            rows.append(
                {
                    "operation": name,
                    "ok": len(samples),
                    "failed": self.failures[name],
                    "p50_ms": _pct(ordered, 50),
                    "p95_ms": _pct(ordered, 95),
                    "max_ms": round(ordered[-1], 1) if ordered else None,
                    "mean_ms": round(statistics.fmean(ordered), 1) if ordered else None,
                }
            )
        return rows


def _pct(ordered: list[float], pct: int) -> float | None:
    """Nearest-rank percentile."""
    if not ordered:
        return None
    rank = max(1, round(pct / 100 * len(ordered) + 0.4999))
    return round(ordered[min(rank, len(ordered)) - 1], 1)


def _event(body: dict, n: int, run_id: str) -> dict:
    return body | {
        "source_event_id": f"bench-{run_id}-{n}",
        "idempotency_key": f"bench-{run_id}-{n:04d}",
        "event_time": datetime.now(UTC).isoformat(),
    }


def rest(base: str, token: str, reset_key: str | None, runs: int, timer: Timer, run_id: str):
    headers = {"Authorization": f"Bearer {token}"}
    with httpx2.Client(base_url=f"{base}/api/v1", headers=headers, timeout=30) as http:
        http.get("/healthz")  # open the connection before timing

        for _ in range(runs):
            timer.measure("healthz", lambda: http.get("/healthz").status_code == 200)
        for _ in range(runs):
            timer.measure(
                "extract",
                lambda: http.post("/decisions/extract", json=FAMILY["extract"]).status_code == 200,
            )
        for n in range(runs):
            body = FAMILY["confirm"] | {"idempotency_key": f"bench-{run_id}-confirm-{n:04d}"}
            timer.measure(
                "confirm",
                lambda b=body: http.post("/decisions", json=b).status_code == 201,
            )

        if not reset_key:
            print(json.dumps({"skipped": "event steps", "reason": "DEMO_RESET_KEY not set"}))
            return
        reset = {"X-Demo-Key": reset_key}
        for n in range(runs):
            http.post("/demo/reset", json={"scenario": "family-trip"}, headers=reset)
            change = _event(FAMILY["change"], n, run_id)

            def to_review(change=change) -> bool:
                result = http.post("/events", json=change).json()
                wanted = set(result["impact"]["alert_ids"])
                listed = {a["id"] for a in http.get("/alerts?state=open").json()["items"]}
                return len(wanted) == 1 and wanted <= listed

            timer.measure("change_to_review", to_review)

            unrelated = _event(UNRELATED, n, f"{run_id}-neg")

            def no_alert(unrelated=unrelated) -> bool:
                result = http.post("/events", json=unrelated).json()
                return result["impact"]["alert_ids"] == []

            timer.measure("unrelated_change", no_alert)


async def mcp(url: str, token: str, runs: int, timer: Timer, run_id: str) -> None:
    for _ in range(runs):
        http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30)
        started = time.perf_counter()
        async with (
            http,
            Client(streamable_http_client(url, http_client=http), mode="legacy"),
        ):
            timer.record("mcp_initialize", (time.perf_counter() - started) * 1000, True)

    http = httpx2.AsyncClient(headers={"Authorization": f"Bearer {token}"}, timeout=30)
    async with (
        http,
        Client(streamable_http_client(url, http_client=http), mode="legacy") as client,
    ):

        async def timed(name: str, call) -> None:
            started = time.perf_counter()
            result = await call()
            ok = not getattr(result, "is_error", False)
            timer.record(name, (time.perf_counter() - started) * 1000, ok)

        for _ in range(runs):
            await timed("mcp_tools_list", client.list_tools)
        for _ in range(runs):
            await timed(
                "mcp_read_call",
                lambda: client.call_tool("continuum.list_pending_reviews", {}),
            )
        for n in range(runs):
            args = {
                "source": "user_conversation",
                "source_event_id": f"bench-mcp-{run_id}-{n}",
                "changes": UNRELATED["facts"],
                "excerpt": UNRELATED["excerpt"],
                "idempotency_key": f"bench-mcp-{run_id}-{n:04d}",
            }
            await timed(
                "mcp_write_call",
                lambda a=args: client.call_tool("continuum.record_change", a),
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--url", default="http://localhost:8000", help="engine base URL")
    parser.add_argument("--runs", type=int, default=50)
    parser.add_argument("--json", action="store_true", help="print JSON instead of a table")
    args = parser.parse_args()
    settings = Settings()
    timer, run_id = Timer(), uuid.uuid4().hex[:8]

    rest(
        args.url,
        settings.demo_api_token,
        settings.demo_reset_key,
        args.runs,
        timer,
        run_id,
    )
    asyncio.run(mcp(f"{args.url}/mcp", settings.demo_api_token, args.runs, timer, run_id))

    rows = timer.summary()
    if args.json:
        print(json.dumps({"runs": args.runs, "results": rows}, indent=2))
    else:
        print("| Operation | OK | Failed | p50 ms | p95 ms | max ms |")
        print("|---|---:|---:|---:|---:|---:|")
        for r in rows:
            print(
                f"| `{r['operation']}` | {r['ok']} | {r['failed']} | {r['p50_ms']} "
                f"| {r['p95_ms']} | {r['max_ms']} |"
            )
    return 0 if all(r["failed"] == 0 for r in rows) else 1


if __name__ == "__main__":
    raise SystemExit(main())
