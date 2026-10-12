"""Regenerate packages/contracts from the engine's contract models.

Usage (from the repo root):
    services/engine/.venv/bin/python scripts/export_contracts.py          # write files
    services/engine/.venv/bin/python scripts/export_contracts.py --check  # fail on drift
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "services" / "engine"))

from app.contracts_export import render_all  # noqa: E402


def main() -> int:
    check = "--check" in sys.argv[1:]
    stale = []
    for path, content in render_all().items():
        current = path.read_text() if path.exists() else None
        if current == content:
            continue
        stale.append(path)
        if not check:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content)
    for path in stale:
        print(("out of date: " if check else "wrote: ") + str(path))
    if check and stale:
        print("Run scripts/export_contracts.py and commit the result.")
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
