import os
import uuid
from collections.abc import Iterator

import pytest
from sqlalchemy import create_engine, inspect
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.models import AppUser

TABLES = {
    "app_user",
    "consent",
    "decision",
    "assumption",
    "commitment",
    "event",
    "evidence",
    "node_evidence",
    "edge",
    "review_alert",
    "revision",
    "decision_proposal",
    "extraction_run",
    "idempotency_record",
}


@pytest.fixture(scope="session")
def pg_engine():
    url = os.environ.get("DATABASE_URL", "")
    if not url.startswith("postgresql"):
        pytest.skip("DATABASE_URL is not PostgreSQL; run `make migrate` against Postgres first")
    engine = create_engine(url)
    try:
        with engine.connect():
            pass
    except OperationalError:
        pytest.skip("PostgreSQL is not reachable")
    missing = TABLES - set(inspect(engine).get_table_names())
    if missing:
        pytest.fail(f"migrations not applied, missing tables: {sorted(missing)}")
    yield engine
    engine.dispose()


@pytest.fixture
def session(pg_engine) -> Iterator[Session]:
    """Each test runs in a transaction that is rolled back, leaving the database clean."""
    with pg_engine.connect() as conn:
        outer = conn.begin()
        with Session(bind=conn, join_transaction_mode="create_savepoint") as s:
            yield s
        outer.rollback()


@pytest.fixture
def owner(session: Session) -> AppUser:
    user = AppUser(id=uuid.uuid4(), display_name="Synthetic test owner")
    session.add(user)
    session.flush()
    return user
