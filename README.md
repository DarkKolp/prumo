# Prumo

**Plan tomorrow tonight.** A personal planner for tasks, routines, habits and a shared home
(shopping list, recipes, weekly menu), with an AI agent you can ask to add tasks and
shopping for you.

> *Prumo* is Portuguese for a plumb line; *ter prumo* means to be balanced and steady.

This is a learning project: the goal is to build a backend and an AI agent end to end,
and to understand every piece of it. It is a work in progress.

## Status

| | Phase | What it delivers |
|---|---|---|
| ✅ | API + Postgres | Tasks per day, tags, repeat by weekday, edit/delete one or following |
| ✅ | Planning page | Today's view, week strip and calendar, served by the API |
| ✅ | Accounts and spaces | Login, a private personal space and shared spaces such as a home |
| ✅ | Routines and habits | Step-by-step routines, daily habits with counts, progress rings |
| ✅ | Home | Shopping list, recipes, weekly menu, "ingredient still to buy" alert |
| ✅ | AI agent | Chat in the site, tools, lasting memory, conversations kept in Postgres |
| ⏳ | Agent evals | A test set of real requests, scored against the real model |
| ⏳ | Deploy | VPS, Docker Compose, HTTPS |

## What works today

**Tasks**
- Tasks belong to a day. Mark them done, or move them to tomorrow.
- Repeat a task on chosen weekdays until a date, then edit or delete just one or that one
  and the later ones.
- Tags, unique per space.

**Routines and habits**
- Routines are a list of steps for the day or the week.
- Habits have a daily target and a `+` / `−` count.

**Home**
- A shared shopping list that does not repeat a product still to be bought.
- Recipes with ingredients, and a weekly menu for lunch and dinner.
- An alert for ingredients this week's menu needs that are still unbought on the list.

**Spaces**
- Every person has a private "Pessoal" space and can create shared spaces (such as
  "Casa") and add people by email from their profile.
- Login with Supabase Auth (invite only). The API verifies the JWT with the project's
  public key.

**AI agent**
- It can list, create and complete tasks, add products to the shopping list, and save
  lasting facts or preferences ("Não como carne").
- It decides whether "buy..." is a shopping item or a task, and is told to ask when it
  cannot tell.
- It cannot yet edit, move or delete tasks, or see routines, habits, recipes or the menu.

## Stack

- **Python 3.13**, managed with [uv](https://docs.astral.sh/uv/)
- **FastAPI** + **Pydantic**
- **SQLAlchemy 2** + **Alembic** migrations
- **PostgreSQL 17** in Docker Compose (development and tests)
- **pytest**, running against a real Postgres database
- Frontend in use: plain HTML, CSS and JavaScript, no build step
- New frontend, just started in `frontend/`: **Next.js 16**, **React 19** and **TypeScript**, checked
  with **Biome** and tested in a real browser with **Playwright**
- **LangGraph** for the agent, with its Postgres checkpointer for conversations
- **OpenRouter** for the LLM; model, temperature and tools are set in `backend/app/agent/agents.toml`
- **Langfuse** for agent traces (optional)
- **ruff** (lint and formatting) and **ty** (types)
- **GitHub Actions** running the checks and the tests

Planned: agent evals, a Hetzner VPS with Caddy, Supabase Postgres in production.

## Getting started

You need [uv](https://docs.astral.sh/uv/) and Docker. Run every command in this list from `backend/`.

1. Create your `.env` from the example and fill in the values. `DATABASE_URL` must use
   the same user, password and database as the `POSTGRES_*` variables:

   ```bash
   cd backend
   cp .env.example .env
   ```

2. Start Postgres:

   ```bash
   docker compose up -d
   ```

3. Set up login. In a [Supabase](https://supabase.com) project: turn off new sign-ups,
   set the Site URL to `http://localhost:8000` and invite the users. Then put
   `SUPABASE_URL` and `SUPABASE_PUBLISHABLE_KEY` in `.env`. Keep sign-ups off: people
   are added to shared spaces by the email in their token.

4. To use the agent, put an [OpenRouter](https://openrouter.ai) key in
   `OPENROUTER_API_KEY`. Without it, the rest of the app works and the chat answers 503.
   The `LANGFUSE_*` keys are optional: without them, tracing is off, so remove the
   example values.

5. Install the dependencies and create the tables:

   ```bash
   uv sync
   uv run alembic upgrade head
   ```

6. Run the app:

   ```bash
   uv run uvicorn app.main:app --reload
   ```

   - Page: <http://localhost:8000>
   - API docs: <http://localhost:8000/docs>

### The new frontend

It is one placeholder page for now, and does not talk to the API yet. You need Node 24 and
[pnpm](https://pnpm.io). From `frontend/`:

```bash
pnpm install --frozen-lockfile
pnpm dev
```

Then open <http://localhost:3000>.

### Keeping real data apart from development

To use the app every day while changing it, keep two copies side by side:

| Folder | Branch | Database | Port |
|---|---|---|---|
| `prumo/` | any | `prumo_dev` | 8001 |
| `prumo-live/` | always `main` | your real one | 8000 |

1. Clone the repo again as `prumo-live`, next to this folder, with its own `backend/.env`.
   There, set `BACKUP_DIR` to an existing folder for the database backups.
2. In this folder, create the development database, change the database name in
   `DATABASE_URL` to `prumo_dev`, and create its tables:

   ```bash
   docker compose exec db sh -c 'createdb -U "$POSTGRES_USER" prumo_dev'
   uv run alembic upgrade head
   uv run uvicorn app.main:app --reload --port 8001
   ```

3. After each merge, update the live copy (macOS). It backs up the database, pulls `main`,
   installs, migrates and restarts the app, and stops at the first error:

   ```bash
   scripts/update-live.sh
   ```

## Checks and tests

From `backend/`, the fast checks (lint, formatting and types):

```bash
uv run ruff check . && uv run ruff format --check .
uv run ty check app
```

`uv run ruff check --fix . && uv run ruff format .` fixes most of what ruff reports.

Then the tests:

```bash
uv run pytest
```

The tests need Postgres running (step 2). They use their own database, `<your db>_test`,
which is created automatically and rebuilt from the models on every run, so they never
touch your real data. The model is replaced by a fake one, so no API key is needed.

From `frontend/`, the fast checks, then the browser test. It needs its browser installed once:

```bash
pnpm check
pnpm exec playwright install --only-shell chromium
pnpm test
```

## API

Everything except `/health` and `/config` needs `Authorization: Bearer <token>`.
A space or task you are not a member of answers 404.

| Method | Path | What it does |
|---|---|---|
| `GET` | `/config` | Public settings the page needs to log in |
| `GET` | `/spaces` | Your spaces (creates your account on first use) |
| `POST` | `/spaces` | Create a shared space |
| `GET` / `POST` | `/spaces/{id}/members` | List members, or add one by email |
| `DELETE` | `/spaces/{id}/members/{user_id}` | Remove a member, or leave |
| `GET` | `/health` | Health check |
| `POST` | `/tasks` | Create a task in a space (`space_id`) for a day |
| `POST` | `/tasks/repeat` | Create one copy per chosen weekday until a date |
| `GET` | `/tasks?space_id=&day=` or `&start=&end=` | List tasks for a day or a date range (max 400 days) |
| `PATCH` | `/tasks/{id}?scope=one\|following` | Edit a task, or it and the later ones in its series |
| `DELETE` | `/tasks/{id}?scope=one\|following` | Delete a task, or it and the later ones in its series |
| `POST` | `/tasks/{id}/complete` | Mark as done |
| `POST` | `/tasks/{id}/move-to-tomorrow` | Move to the next day |
| `GET` | `/tags?space_id=` | List the tags of a space |
| `POST` | `/tags` | Create a tag (or return the existing one) |
| `GET` / `POST` | `/routines` | List or create routines and habits |
| `PATCH` / `DELETE` | `/routines/{id}` | Edit or delete a routine |
| `POST` | `/routines/{id}/steps` | Add a step to a routine |
| `POST` | `/routines/{id}/count` | Change a habit's count |
| `GET` / `POST` | `/shopping` | List or add shopping items |
| `PATCH` / `DELETE` | `/shopping/{id}` | Update or delete an item |
| `POST` | `/shopping/clear-bought` | Clear the items already bought |
| `GET` / `POST` | `/recipes` | List or create recipes |
| `PUT` / `DELETE` | `/recipes/{id}` | Replace or delete a recipe |
| `GET` / `PUT` | `/meal-plan` | Read the menu, or set a meal |
| `DELETE` | `/meal-plan/{id}` | Remove a meal |
| `GET` | `/meal-plan/missing` | Menu ingredients still unbought on the shopping list |
| `POST` | `/agent/{name}/messages` | Send a message to an agent (today: `personal`) |
| `GET` | `/agent/{name}/conversations/{conversation_id}` | Read back one of your saved conversations |

## Project layout

```
backend/
  app/
    main.py       app setup and error handlers
    routers/      endpoints, one file per domain (thin: validate, call the service, map to HTTP)
    auth.py       verifies the Supabase JWT (`current_user`)
    services/     business rules and permissions, one file per domain, shared by the endpoints and the agent
    models.py     SQLAlchemy models
    schemas.py    Pydantic request/response models
    config.py     settings from environment variables
    db.py         engine and one session per request
    agent/        the AI agent
      agents.toml   model, temperature and allowed tools per agent
      prompts/      one system prompt per agent
      graph.py      the LangGraph graph: model -> tools -> model
      tools.py      what the agent can do, on top of the services
      checkpoint.py conversations kept in Postgres
      loop.py       the first, hand-written version of the tool-calling loop
    static/       the web page
  alembic/        database migrations
  scripts/        update-live.sh: updates the live copy after a merge
  tests/          pytest suite (real Postgres, separate test database)
  compose.yaml    Postgres for development and tests
frontend/
  app/            pages, styles and the icon
  tests/          browser tests
.github/        GitHub Actions: runs the checks and the tests
AGENTS.md       how AI agents build this app: the loop, its limits and who merges
.claude/        settings and the guard hook that stops agents from risky commands
```

## Design notes

- **Rules live in one place.** Endpoints and the AI agent's tools call the same service
  functions, so the agent has exactly the permissions of the person talking to it.
- **The agent only gets the tools its config lists.** Tool errors go back to the model, so
  it can correct itself or say what failed.
- **Conversations are tied to the login.** The conversation key includes the user id from
  the token, so knowing a conversation's id is not enough to open it.
- **Repetition by copies.** Repeating a task creates one row per day instead of computing
  occurrences on the fly. Each day keeps its own "done" state, and `series_id` links the
  copies for "edit/delete following".
- **Tests on real Postgres.** No SQLite stand-in, so the tests exercise the same database
  the app uses.
- **Config from the environment.** No secrets in the code; `.env` stays out of git.
