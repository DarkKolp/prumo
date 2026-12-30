import json
from pathlib import Path

from app.main import app

SAVED = Path(__file__).resolve().parents[1] / "openapi.json"


def test_saved_schema_matches_the_api():
    # Sem importar scripts.openapi: importá-lo regravava o ficheiro e escondia a diferença.
    saved = json.loads(SAVED.read_text(encoding="utf-8"))

    assert saved == app.openapi(), (
        "openapi.json está desatualizado: corre `uv run python -m scripts.openapi`"
    )


def test_every_success_answer_has_a_schema():
    missing = [
        f"{method.upper()} {path} {status}"
        for path, operations in app.openapi()["paths"].items()
        for method, operation in operations.items()
        for status, answer in operation["responses"].items()
        if status.startswith("2")
        and status != "204"
        and not answer.get("content", {}).get("application/json", {}).get("schema")
    ]

    assert missing == []
