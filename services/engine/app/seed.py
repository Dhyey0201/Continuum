"""Load a demo scenario into the configured database (demo/test environments only).

python -m app.seed family-trip
"""

import sys

from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_engine
from app.services.demo_seed import EMPTY, SCENARIOS, reset_scenario


def main(argv: list[str]) -> int:
    settings = get_settings()
    if settings.app_env == "production":
        print("Refusing to seed demo data when APP_ENV=production.")
        return 2
    names = [*SCENARIOS, EMPTY]
    if len(argv) != 1 or argv[0] not in names:
        print(f"usage: python -m app.seed {{{','.join(names)}}}")
        return 2
    with Session(get_engine()) as session:
        decision_id = reset_scenario(session, settings.demo_owner_id, argv[0])
    print(f"seeded {argv[0]}: " + (f"decision {decision_id}" if decision_id else "no decisions"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
