---
name: feature-loop
description: The six checkpoints of a Prumo change, step by step. Load it before starting any feature, bug fix or short-path change, and when picking up a branch that is already in the loop.
---

# Feature loop

`AGENTS.md` has the rules: the checkpoints, the limits, who writes where. This is how to run them.
Each step passes on the evidence in its table, and only on that. Keep three things in your notes from
start to end: the **contract**, the **failure count** per checkpoint, and the **rejected findings**
with their reasons.

**Bug:** run step 3 before step 2. The tester writes the failing test, then the builder fixes it,
then the tester runs everything. A test that fails because of the bug passes step 3 that first time:
commit it, and count no failure.

**Short path:** update `main` (1.1), create the branch (1.4), then steps 2, 4, 5 and 6, with the goal
wherever a step says contract. The PR says it was the short path and why behaviour is the same.

## 1. Contract

1. `git switch main && git pull --ff-only`, with a clean `git status --short`.
2. Read the code the change touches, so the contract names real files and endpoints. Search the tests
   for assertions the change will break, such as endpoint counts.
3. Write the contract so that every line can be checked by a command or by looking at a page.
   - Name the old assertions that may change, instead of limiting the lines of a diff.
   - For an endpoint, give the answer for each invalid input and for an empty result.
   - Before the contract promises how a framework or a tool behaves, try it in a scratch folder.
4. After Nuno's yes, `git switch -c type/short-name`.

**New pages** (needs a session of the Claude desktop app: in any other, stop and tell Nuno), before step 2
of their PR:

1. Start `designer` with what each screen must do and show, the words of the glossary, the canvas (a
   private link) and a scratch folder.
2. It cannot see what it drew. After every version, save its files from the canvas with `read_file`, open
   them in a browser, and send back what is cut off or broken before showing Nuno.
3. Nuno comments on the canvas or edits it. Send the comments to the same agent until Nuno approves.
4. Just before briefing `frontend`, save the approved artboards with `read_file` and name those files in
   the brief.

## 2. Build

1. Brief the specialist with the five parts from "Delegating", with the contract pasted in.
   An agent created in this session may not be on the list yet. Save the brief with the Write tool
   and run `env -u CLAUDECODE claude -p --agent <name> --permission-mode auto < <scratch folder>/brief.md`.
   Never put the brief in the command: the shell runs what is between backticks.
2. Read the report, then run `git status --short` yourself. A file outside the agent's row goes back
   to that agent.
3. If an endpoint or its schema changed, update the API table in `README.md` and run `pnpm types` from
   `frontend/` yourself: CI fails when the types are stale.
4. If a page changed, or an endpoint that a page uses, load the `try-app` skill: sign in with the test
   account and use the change at 375px and 1280px wide. Something that does not work, unwanted
   scroll, something cut off or a console error goes back to the specialist.
5. Once it passes, commit, so that the next agent starts from a clean status. Never put
   a commit in the same command as an edit or a commit of instruction files: if auto mode blocks that
   part, nothing in the command runs.

## 3. Test

1. Brief the tester with the contract, the files changed and the builder's open risks.
   In a refactor, ask for a comparison of the code on `origin/main` with the new code, not for new
   tests.
2. Check `git status --short` again.
3. Once it passes, commit.

## 4. Review

1. Save the whole change to a file outside the repo, numbered by round:

   ```bash
   git diff "$(git merge-base origin/main HEAD)" > <scratch folder>/review-1.diff
   ```

   It shows only tracked files, so commit first, and check that the file is not empty.
2. Start a **new** `reviewer` with the diff path, the contract and the rejected findings. If the PR has a
   migration, add its SQL: `uv run alembic upgrade <from>:<to> --sql`, from `backend/`.
3. Decide each **Must fix** and **Should fix**: send it back to step 2, or reject it with a reason
   that names the code or the contract line that makes it wrong. **Nice to have** is optional.
4. After any fix, run step 3 again, then a new round with a new diff. On the short path, or when the
   fix only touches docs, do not call the tester: run the fast checks, the tests and the contract's
   acceptance commands yourself. The agent's prompts in `backend/app/agent/prompts/` are not docs.

## 5. CI

1. Read `git diff origin/main...HEAD` once for anything personal. Push the branch and open the PR.
2. `gh pr checks <number> --watch`. A failure goes back to step 2, not to a re-run.

## 6. Done

The PR body has, in this order:

- **Contract**, as approved.
- **Evidence:** one line per checkpoint, with the command and its real result.
- **Review:** number of rounds, and each rejected finding with its reason.
- **Not tested or failed**, stated plainly. "Nothing" is a valid entry.
- **Explanation:** what `AGENTS.md` asks for.

Then hand Nuno the link. The merge is theirs.

## Counting failures

Add one each time a checkpoint does not pass, whoever caused it. A review round with an open finding
counts as one failure, however many findings it has. At the limit in `AGENTS.md`, stop, show Nuno
what each attempt changed and what failed, and propose the instruction line to fix.
