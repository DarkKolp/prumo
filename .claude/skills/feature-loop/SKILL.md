---
name: feature-loop
description: The six checkpoints of a Prumo change, step by step. Load it before starting any feature, bug fix or short-path change, and when picking up a branch that is already in the loop.
---

# Feature loop

`AGENTS.md` has the rules: the checkpoints, the evidence, the limits, who writes where. This is how
to run them. Keep three things in your notes from start to end: the **contract**, the **failure
count** per checkpoint, and the **rejected findings** with their reasons.

**Bug:** run step 3 before step 2. The tester writes the failing test, then the builder fixes it,
then the tester runs everything. A test that fails because of the bug passes step 3 that first time:
commit it, and count no failure.

**Short path:** update `main` (1.1), create the branch (1.4), then steps 2, 4, 5 and 6, with the goal
wherever a step says contract. The PR says it was the short path and why behaviour is the same.

## 1. Contract

1. `git switch main && git pull --ff-only`, with a clean `git status --short`.
2. Read the code the change touches, so the contract names real files and endpoints.
3. Write the contract: goal, acceptance commands with the expected result of each, out of scope,
   stop condition. Every line must be checkable by a command or by looking at a page.
4. Passes when Nuno says yes. Then `git switch -c type/short-name`.

## 2. Build

1. Brief the specialist with the five parts from "Delegating", with the contract pasted in.
2. Read the report, then run `git status --short` yourself. A file outside the agent's row goes back
   to that agent.
3. Passes when the report has a passing result line for each check. Commit, so that the next
   agent starts from a clean status.

## 3. Test

1. Brief the tester with the contract, the files changed and the builder's open risks.
2. Check `git status --short` again.
3. Passes when the suite and every acceptance command match the expected result. Commit.

## 4. Review

1. Save the whole change to a file outside the repo, numbered by round:

   ```bash
   git diff "$(git merge-base origin/main HEAD)" > <scratch folder>/review-1.diff
   ```

   It shows only tracked files, so commit first, and check that the file is not empty.
2. Start a **new** `reviewer` with the diff path, the contract and the rejected findings.
3. Decide each **Must fix** and **Should fix**: send it back to step 2, or reject it with a reason
   that names the code or the contract line that makes it wrong. **Nice to have** is optional.
4. After any fix, run step 3 again, then a new round with a new diff.
5. Passes when a round leaves no open "must fix" or "should fix".

## 5. CI

1. Read `git diff origin/main...HEAD` once for anything personal. Push the branch and open the PR.
2. `gh pr checks <number> --watch`. Passes on exit 0. A failure goes back to step 2, not to a re-run.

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
