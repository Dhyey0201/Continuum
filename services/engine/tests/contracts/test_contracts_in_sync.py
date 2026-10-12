from app.contracts_export import render_all


def test_committed_contracts_match_models() -> None:
    """packages/contracts is generated; edit the models and run scripts/export_contracts.py."""
    stale = [
        str(path)
        for path, content in render_all().items()
        if not path.exists() or path.read_text() != content
    ]
    assert not stale, f"Regenerate contracts (scripts/export_contracts.py): {stale}"
