---
name: try-app
description: Sign in to Prumo with a test account and use it in the browser, on this machine only. Load it to check a page that changed, take a screenshot, reproduce a bug a person would see, or answer "does it work?" about the app.
---

# Try the app

`backend/scripts/dev_login.py` runs the real app on port 8001 with a stand-in for Supabase's login.
It works only on this machine and only on the `prumo_dev` database, so the accounts below open
nothing else.

| | |
|---|---|
| Email | `teste@example.com`. Any other `@example.com` address is another person, for shared spaces |
| Password | `prumo-dev` |

## Steps

1. Start the server with `preview_start`, name `prumo-test`. Without that tool, run this from
   `backend/`, in the background:

   ```bash
   uv run uvicorn scripts.dev_login:app --reload --port 8001
   ```

   - Port taken: someone else's server is on it. Ask before stopping it.
   - No connection to the database: start Postgres with `docker compose up -d` from `backend/`.
   - Missing table or column: `prumo_dev` is behind. Migrate it as `backend/AGENTS.md` says.
2. For the new frontend, also start `prumo-frontend` (`pnpm dev` from `frontend/`, port 3000).
3. Open the page by the name `localhost`, never `127.0.0.1`: the login accepts only that origin.
   - Current page: <http://localhost:8001>
   - New frontend: <http://localhost:3000>
4. **Before typing anything**, open `/config` on port 8001, or `/api/config` on port 3000.
   `supabase_url` must be `http://localhost:8001`. Any other value means this is a server with the
   real login: stop.
5. Sign in, then do what a person would do to use the thing you changed: create it, edit it, reload
   the page and see that it stayed, delete it.
6. Look at it 375px and 1280px wide (`resize_window`): no unwanted scroll, nothing cut off. Read the
   console: no errors. Put the size back to `desktop` at the end.
7. Delete what you created and stop the servers you started, and no others.

## Limits

- **Invented data only**, in Portuguese and with no real person in it: screenshots can end up in a PR.
- **Never use these accounts, or type any password, on port 8000, the ngrok address or Vercel.** That
  is the live app. There, only look at what shows without signing in, and ask Nuno for the rest.
- The chat answers "Agente por configurar": this server turns it off, so that no message costs money.
- This is not a test. What must keep working gets one in `backend/tests/` or `frontend/tests/`.
- It shows nothing about the real Supabase login: invites, "esqueci-me da password", sign-ups.

## Report

What you did, what you saw, and each thing that failed with the step that shows it. Say which page
and which widths.
