# Frontend

Next.js 16 (App Router), React 19 and TypeScript on Node 24, managed with `pnpm`. It will replace the
static page in `backend/app/static/`, which is still the app in use. Run every command from
`frontend/`.

## Commands

| When | Command |
|---|---|
| Install | `pnpm install --frozen-lockfile` |
| Browser for the tests, once | `pnpm exec playwright install --only-shell chromium` |
| Fast checks, after every change | `pnpm check` (Biome for lint and format, then types) |
| Fix what Biome can | `pnpm fix` |
| Tests, before calling anything done | `pnpm test` (builds first, then opens the browser) |
| Run the app | `pnpm dev`, on port 3000 |

Port 8000 and the folder `prumo-live/` belong to the live app: leave both alone.

## Where code goes

| File | Holds |
|---|---|
| `app/layout.tsx` | The frame of every page: language, title, global styles |
| `app/<route>/page.tsx` | One page |
| `app/globals.css` | The colours, as variables, and the base styles. Nothing about one component |
| `<name>.module.css` | The styles of one page or component, next to it |
| `tests/` | Browser tests |

## Rules

- **Before writing Next.js code**, read the page about it in the docs of the installed version:
  `node_modules/next/dist/docs/`. It differs from older versions you may remember.
- Components run on the server by default. Add `"use client"` only to the small part that needs state
  or events.
- Rules and permissions live in the backend. The frontend shows data and sends requests: hiding a
  button is not access control.
- Text on the page is in Portuguese from Portugal. The code is in English.
- Every page works at phone width (375px) and on a desktop. Use the colour variables, which have a
  light and a dark value.
- A new package needs a yes in the contract. The React skill names some (`swr`, `better-all`): that
  is not a yes.
- TypeScript stays on 6 until the tools that read types support 7.

**Configuration**
- Anything in a `NEXT_PUBLIC_` variable is sent to the browser: never a secret.
- The real `.env.local` is off limits, to read or edit. When it needs a new value, ask Nuno to add it.

## Tests

- Playwright opens the production build in Chromium, on its own port. Find things the way a person
  does: by role, label or text, not by CSS class.
- No unit tests until there is logic worth one.
