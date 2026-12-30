import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.main import app


def test_config_url():
    db_url = settings.database_url
    assert db_url.startswith("postgresql")


@pytest.mark.parametrize(
    ("url", "key"),
    [("https://exemplo.supabase.co", "sb_publishable_exemplo"), (None, None)],
    ids=["set", "missing"],
)
def test_public_config_has_exactly_two_keys(monkeypatch, url, key):
    monkeypatch.setattr(settings, "supabase_url", url)
    monkeypatch.setattr(settings, "supabase_publishable_key", key)

    response = TestClient(app).get("/config")

    assert response.status_code == 200
    assert response.json() == {"supabase_url": url, "supabase_publishable_key": key}
