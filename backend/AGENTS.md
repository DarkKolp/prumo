# Backend

Python 3.13 managed with `uv`: FastAPI, SQLAlchemy 2, Alembic, Postgres 17 in Docker, and an agent on
LangGraph. Run every command from `backend/`, through `uv run`.

## Commands

| When | Command |
|---|---|
| Start Postgres | `docker compose up -d` |
| Fast checks, after every change | `uv run ruff check . && uv run ruff format --check . && uv run ty check app` |
| Fix what ruff can | `uv run ruff check --fix . && uv run ruff format .` |
| Tests, before calling anything done | `uv run pytest` |
| Run the app | `uv run uvicorn app.main:app --reload --port 8001` |
| Run the app with a test account, no Supabase needed | `uv run uvicorn scripts.dev_login:app --reload --port 8001` |
| Save the API schema, after changing an endpoint or a schema | `uv run python -m scripts.openapi` |
| Test the guard hook | `uv run pytest ../.claude/hooks` |

Port 8000 and the folder `prumo-live/` belong to the live app: leave both alone.

## Where code goes

| File | Holds |
|---|---|
| `app/main.py` | App setup and error handlers. A new router is included here, with the others |
| `app/routers/<domain>.py` | Endpoints. Thin: validate, call one service, map the result to HTTP. `found` is in `common.py` |
| `app/services/<domain>.py` | Business rules and permissions. Shared helpers in `common.py`; add a new public function to `__init__.py` too |
| `app/models.py`, `app/schemas.py` | SQLAlchemy tables; Pydantic requests and responses |
| `app/auth.py` | `current_user`, which verifies the Supabase JWT |
| `app/config.py` | Settings, read from environment variables |
| `app/agent/` | The agent. `agents.toml` sets model and tools, `prompts/<name>.md` the system prompt. Paused: do not change it, nor the signature of a service function it calls |
| `app/static/` | The current page: plain HTML, CSS and JavaScript. Frozen: fixes only, and the API keeps every endpoint and field it uses |

## Rules

**Access**
- Every service function that touches a space's data goes through `require_member`, directly or
  through a loader that calls it (`_task_for`, `_routine_for`, `_in_space`).
- Every such function has a test where a non-member is refused (`tests/test_access.py` has the
  pattern). A non-member gets 404, never 403: they must not learn that the thing exists.
- The user id comes from the verified token, never from the request body.

**Services**
- Rules live in services only. Endpoints and agent tools call the same functions.
- Refuse invalid input with `ValueError` and a message for the user (the API answers 422). Return
  `None` or `False` for "does not exist" (the endpoint turns it into 404).
- Tags live in `tasks.py`; shopping, recipes and meal plan in `home.py`. Of the other service files,
  a domain file imports only `common.py`; `routines.py` also uses `tasks.py`,
  `today.py` joins the two, and `memory.py` reads its limit through `app.services`. What a second
  domain needs moves to `common.py`.

**API schema**
- The frontend's types come from `openapi.json`: every endpoint that answers with a
  body declares it with `response_model`, and a test fails when the file is stale.

**Agent**
- Tools call services. The agent never opens a query or a table itself, so it has exactly the
  permissions of the person talking to it.
- An agent gets only the tools listed in `agents.toml`. A tool that deletes needs the person's
  confirmation in code, not in the prompt.
- It is built on **LangGraph**, not Deep Agents. Check the docs before using an API you are not sure
  of: <https://docs.langchain.com/oss/python/langgraph/overview>.

**Configuration**
- Settings and keys come from environment variables, never from code. A new one goes in
  `app/config.py` and, with a fake value, in `.env.example`.
- The real `.env` is off limits, to read or edit. When it needs a new value, ask Nuno to add it.
- What belongs to a person (name, spaces, members) is set inside the app, not in the environment.

## Migrations

- Schema changes go in `app/models.py` plus a new Alembic migration:
  `uv run alembic revision --autogenerate -m "add x"`. Read the generated file before applying it.
  Migrations already on `main` are never rewritten.
- **Only add.** The `upgrade()` of a migration drops or renames no table and no column, and a new column
  on an existing table is nullable or has a server default: the previous version of the code must run on
  the new database. A `CHECK` may be dropped and recreated to accept more values, never fewer.
- One migration per PR. The reviewer's brief includes its SQL
  (`uv run alembic upgrade <from>:<to> --sql`).
- Apply migrations **only to `prumo_dev`**. This prints the database name and nothing secret; anything
  other than `prumo_dev` means stop and ask:

  ```bash
  uv run python -c "from app.config import settings; print(settings.database_url.rsplit('/', 1)[-1])"
  ```

- Then `uv run alembic upgrade head`, and `uv run alembic check` must find nothing left to do.
- The live database is migrated by `scripts/update-live.sh`, after the merge. It first runs
  `scripts/rehearse_migration.py` on a fresh backup, and stops if any old column changed.

## Tests

- They run on real Postgres, in a database of their own (`<name>_test`) rebuilt from the models on
  every run. No SQLite and no mocked database.
- Use the fixtures in `tests/conftest.py`: `session`, `client`, `alice`, `space_id`, and `use_model`
  with a fake from `tests/fakes.py`. Tests never call the real model.
- Two runs at the same time break each other: they share that database.

## Reference

Before writing or changing endpoints, dependencies or Pydantic models, read the FastAPI skill that
ships with the installed version: `.venv/lib/python3.13/site-packages/fastapi/.agents/skills/fastapi/SKILL.md`.
Where it differs from the code around you, follow the code.
