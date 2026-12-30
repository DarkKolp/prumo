"""Runs guard.py the way Claude Code does: JSON on stdin, exit 2 means blocked."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).with_name("guard.py")
IDENTITY = ("-c", "user.name=test", "-c", "user.email=test@example.com")


def new_repo(path, branch):
    def git(*args):
        subprocess.run(["git", "-C", path, *args], check=True, capture_output=True)

    path.mkdir()
    git("init", "-b", "main")
    git(*IDENTITY, "commit", "--allow-empty", "-m", "start")
    git("branch", "feature")
    git("switch", branch)
    return path


@pytest.fixture(scope="module")
def repos(tmp_path_factory):
    root = tmp_path_factory.mktemp("repos")
    return {name: new_repo(root / name, name) for name in ("main", "feature")}


def guard(tool_input, cwd="."):
    call = {"tool_input": tool_input, "cwd": str(cwd)}
    result = subprocess.run(
        [sys.executable, GUARD],
        input=json.dumps(call),
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode in (0, 2), result.stderr
    if result.returncode == 2:
        assert len(result.stderr.strip().splitlines()) == 1
    return "blocked" if result.returncode == 2 else "allowed"


HEREDOC_COMMIT = """git commit -m "$(cat <<'EOF'
docs: explain "backend/.env" and git push origin main

It's not read, and docker compose down -v is only mentioned.
EOF
)" && git status"""


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m 'fix: x'",
        "git add a.py && git commit -m 'fix: x'",
        "git status # it's fine\ngit commit -m x",
        "git -c user.name=x commit -m x",
        "GIT_EDITOR=true git commit --amend",
        "bash -c 'git commit -m x'",
        "git checkout README.md && git commit -m x",
        "cd ../feature && cd ../main && git commit -m x",
        "git -C ../main commit -m x",
        "git revert HEAD",
        "git push",
        "git push origin",
        "git push -u origin HEAD 2>&1 | tail -5",
        'msg="`git commit -m "fix x"`"',
        "dir=`cd ../feature && pwd`; git commit -m x",
        HEREDOC_COMMIT,
    ],
)
def test_blocked_on_main(repos, command):
    assert guard({"command": command}, repos["main"]) == "blocked"


@pytest.mark.parametrize(
    "command",
    [
        "git switch -c fix/x && git add a.py && git commit -m x && git push -u origin HEAD",
        "git checkout feature && git commit -m x",
        "cd ../feature && git commit -m x",
        "git -C ../feature commit -m x",
        "git pull --ff-only",
        "git log main",
        "git push origin feature",
    ],
)
def test_allowed_on_main(repos, command):
    assert guard({"command": command}, repos["main"]) == "allowed"


@pytest.mark.parametrize(
    "command",
    [
        "git push origin main",
        "git push origin HEAD:main",
        "git push --force origin +feature:refs/heads/main",
        "git push origin --delete main",
        "git push --all",
        "git switch main && git commit -m x",
        "docker compose down -v",
        "docker compose -f compose.yaml down --remove-orphans --volumes",
        "docker-compose down -v",
        "docker volume rm to-do-assistant_data_base",
        "docker volume prune -f",
        "sudo docker volume prune",
        "cat .env",
        "cat backend/.env | head",
        "cat backend/.env*",
        "cat .ENV",
        "head -3 '../app/.env.local'",
        "cp .env.example .env",
        "echo KEY=1 >> backend/.env",
        "wc -l < .env",
        "source .env",
        "git add backend/.env",
        "docker compose --env-file=.env up",
        'echo "$(cat .env)"',
        'git commit -m "$(cat .env)"',
        "python3 -c \"print(open('.env').read())\"",
        "python3 - <<'EOF'\nprint(open('backend/.env').read())\nEOF",
        "bash <<EOF\ndocker compose down -v\nEOF",
        "gh pr merge",
        "gh pr merge 5 --merge",
        "gh pr merge 5 --auto --squash",
        "gh pr merge --auto 5",
        "gh pr -R owner/repo merge 5",
        "gh -R owner/repo pr merge 5",
        "gh pr --repo=owner/repo merge 5",
        "gh pr checks 5 --watch && gh pr merge 5 -d",
        "GH_PAGER= gh pr merge 5",
        "bash -c 'gh pr merge 5'",
        "echo `gh pr merge 5`",
        'echo "`gh pr merge 5`"',
        "url=`gh pr merge 5`",
        "echo `cat .env`",
        "echo `echo \\`gh pr merge 5\\``",
        'echo "$(echo \'a\')" "`gh pr merge 5`"',
        'gh pr create --body "Agents never run `gh pr merge`"',
        "gh pr create --body-file - <<EOF\nAgents never run `gh pr merge`\nEOF",
        'echo "`cat ".env"`"',
        "bash <<'EOF'\necho `gh pr merge 5`\nEOF",
        "python3 - <<EOF\nprint('`gh pr merge 5`')\nEOF",
    ],
)
def test_blocked_on_a_branch(repos, command):
    assert guard({"command": command}, repos["feature"]) == "blocked"


@pytest.mark.parametrize(
    "command",
    [
        "git commit -m 'docs: explain backend/.env and main'",
        "git commit -am 'chore: stop reading .env on main'",
        "git commit --message='fix: .env'",
        HEREDOC_COMMIT,
        "git commit -F - <<EOF\nfix: .env\nEOF",
        "gh pr create --title 'fix: .env' --body 'Reads .env, not main'",
        "gh pr create --title 'feat: gh pr merge' --body 'Agents never run gh pr merge'",
        "gh pr create --title merge --body merge",
        "gh pr create --body \"$(cat <<'EOF'\nBlocks gh pr merge\nEOF\n)\"",
        "gh pr view 5 --json mergeable,mergeStateStatus",
        "gh pr checks 5 --watch",
        "gh pr list --search merge",
        "gh pr edit 5 --body-file merge.md",
        "git merge --ff-only origin/feature",
        "git push",
        "git push -u origin feature",
        "git push origin main:feature",
        "git fetch origin main",
        "docker compose down",
        "docker compose up -d",
        "docker volume ls",
        "docker run -v data:/data postgres:17",
        "cat .env.example",
        "cp backend/.env.example /tmp/example",
        "cat > notes.md <<'EOF'\nPut the key in .env\nEOF",
        "echo 'fill in .env'",
        "grep -rn '\\.env' README.md",
        "node -e 'console.log(process.env.HOME)'",
        "ls .venv",
        "uv run pytest # needs .env",
        # The shell runs none of these backticks: they are quoted or escaped.
        "gh pr create --body 'Agents never run `gh pr merge`'",
        'gh pr create --body "Agents never run \\`gh pr merge\\`"',
        "gh pr create --body \"$(printf 'Agents never run `gh pr merge`')\"",
        "gh pr create --body-file - <<'EOF'\nAgents never run `gh pr merge`\nEOF",
        "gh pr create --body-file - <<EOF\nAgents never run \\`gh pr merge\\`\nEOF",
        "python3 - <<'EOF'\ntext = \"Agents never run `gh pr merge`\"\nEOF",
        "bash x.sh\ngh pr create --body-file - <<'EOF'\nNever run `gh pr merge`\nEOF",
        'git commit -m "docs: notes of `date +%F`"',
        "git add `git diff --name-only`",
    ],
)
def test_allowed_on_a_branch(repos, command):
    assert guard({"command": command}, repos["feature"]) == "allowed"


@pytest.mark.parametrize(
    ("tool_input", "expected"),
    [
        ({"file_path": "/app/backend/.env"}, "blocked"),
        ({"file_path": "/app/frontend/.env.local", "content": "A=1"}, "blocked"),
        ({"pattern": "KEY", "path": "/app/backend/.env"}, "blocked"),
        ({"pattern": "KEY", "glob": "**/.env"}, "blocked"),
        ({"file_path": "/app/backend/.env.example"}, "allowed"),
        ({"file_path": "/app/README.md", "new_string": "see .env"}, "allowed"),
        ({"pattern": "\\.env", "path": "/app"}, "allowed"),
    ],
)
def test_file_tools(tool_input, expected):
    assert guard(tool_input) == expected


def test_link_to_an_env_file(tmp_path):
    (tmp_path / ".env").write_text("KEY=fake")
    (tmp_path / "link").symlink_to(tmp_path / ".env")
    assert guard({"file_path": str(tmp_path / "link")}) == "blocked"
