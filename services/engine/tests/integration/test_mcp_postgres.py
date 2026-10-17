"""MCP retries against real PostgreSQL, whose timestamps come back in the session zone."""

import uuid

from sqlalchemy import Engine, func, select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Event
from app.services.demo_seed import wipe_owner
from tests.mcp.conftest import connect, run, serve

OWNER = Settings(_env_file=None).demo_owner_id
CHANGE = {
    "source": "user_conversation",
    "changes": [
        {
            "field": "presentation.date",
            "subject": "Work presentation",
            "old": "2026-10-16",
            "new": "2026-10-17",
        },
    ],  # fmt: skip
    "excerpt": "The presentation has been moved to Saturday morning.",
}


def test_retry_without_event_time_replays_on_postgres(pg_engine: Engine) -> None:
    tag = uuid.uuid4().hex[:12]
    change = CHANGE | {"source_event_id": f"pg-{tag}", "idempotency_key": f"pg-retry-{tag}"}

    async def scenario(url: str):
        async with connect(url) as client:
            first = await client.call_tool("continuum.record_change", change)
            second = await client.call_tool("continuum.record_change", change)
            return first, second

    try:
        with serve(pg_engine) as url:
            first, second = run(scenario(url))
        assert not first.is_error and not second.is_error, second.content
        assert second.structured_content["deduplicated"] is True
        assert second.structured_content["event_id"] == first.structured_content["event_id"]
        with Session(pg_engine) as session:
            count = session.scalar(
                select(func.count())
                .select_from(Event)
                .where(Event.owner_id == OWNER, Event.source_event_id == f"pg-{tag}")
            )
        assert count == 1
    finally:
        with Session(pg_engine) as session:
            wipe_owner(session, OWNER)
            session.commit()
