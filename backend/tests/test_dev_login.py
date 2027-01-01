"""scripts/dev_login.py: o login inventado que só existe na máquina de quem desenvolve."""

import os
import runpy
import subprocess
import sys
from pathlib import Path

import jwt
import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import get_session
from app.main import app

TOKEN = "/auth/v1/token?grant_type="


def test_refuses_a_database_other_than_prumo_dev():
    # Noutro processo: vê-se o que sai mesmo no terminal, e nada fica neste.
    url = "postgresql+psycopg://prumo:segredo-inventado@localhost:5432/prumo"
    run = subprocess.run(
        [sys.executable, "-c", "import scripts.dev_login"],
        cwd=Path(__file__).parents[1],
        env=os.environ | {"DATABASE_URL": url},
        capture_output=True,
        text=True,
        check=False,
    )

    assert run.returncode == 1
    assert "O login de desenvolvimento só arranca com a base prumo_dev." in run.stderr
    assert "segredo-inventado" not in run.stdout + run.stderr


@pytest.fixture
def api(session, monkeypatch):
    # Carregar o módulo mexe em `settings` e nas rotas da app: o monkeypatch repõe tudo.
    monkeypatch.setattr(
        settings, "database_url", "postgresql+psycopg://u:p@localhost/prumo_dev"
    )
    monkeypatch.setattr(settings, "supabase_url", settings.supabase_url)
    monkeypatch.setattr(settings, "supabase_publishable_key", None)
    monkeypatch.setattr(settings, "openrouter_api_key", "sk-or-test")
    monkeypatch.setattr(app.router, "routes", list(app.router.routes))
    # run_module e não import: corre de novo em cada teste e não fica em sys.modules.
    runpy.run_module("scripts.dev_login")
    client = TestClient(app)
    # O signing_key verdadeiro, mas o JWKS vem do próprio módulo, sem rede.
    monkeypatch.setattr(
        jwt.PyJWKClient, "fetch_data", lambda self: client.get(self.uri).json()
    )
    app.dependency_overrides[get_session] = lambda: session
    yield client
    app.dependency_overrides.clear()


def sign_in(api, email="teste@example.com"):
    body = {"email": email, "password": "prumo-dev"}
    response = api.post(TOKEN + "password", json=body)
    assert response.status_code == 200
    return response.json()


def spaces(api, grant):
    headers = {"Authorization": f"Bearer {grant['access_token']}"}
    response = api.get("/spaces", headers=headers)
    assert response.status_code == 200
    return response.json()


def test_sign_in_gives_a_token_the_app_accepts(api):
    mine = spaces(api, sign_in(api))
    other = spaces(api, sign_in(api, "outra@example.com"))

    assert [space["name"] for space in mine] == ["Pessoal"]
    assert [space["name"] for space in other] == ["Pessoal"]
    assert mine[0]["id"] != other[0]["id"]


@pytest.mark.parametrize(
    ("grant_type", "body"),
    [
        ("password", {"email": "teste@example.com", "password": "errada"}),
        ("password", {"email": "teste@example.org", "password": "prumo-dev"}),
        ("password", {"email": "teste@example.com"}),
        ("magia", {"email": "teste@example.com", "password": "prumo-dev"}),
        ("refresh_token", {"refresh_token": "teste@example.org"}),
    ],
    ids=["password", "domain", "no-password", "grant-type", "refresh-domain"],
)
def test_refused_sign_in_is_400(api, grant_type, body):
    response = api.post(TOKEN + grant_type, json=body)

    assert response.status_code == 400
    assert response.json()["error_code"] == "invalid_credentials"


def test_refresh_keeps_the_same_person(api):
    first = sign_in(api)
    body = {"refresh_token": first["refresh_token"]}
    response = api.post(TOKEN + "refresh_token", json=body)

    assert response.status_code == 200
    renewed = response.json()
    assert renewed["user"] == first["user"]
    assert spaces(api, renewed) == spaces(api, first)


def test_the_chat_is_off(api):
    assert settings.openrouter_api_key is None
