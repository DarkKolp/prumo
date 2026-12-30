"""PreToolUse hook: blocks a few commands that are easy to run by mistake.

Reads the tool call as JSON on stdin. Exit 2 blocks it and shows stderr to the agent.
It catches mistakes, not a determined bypass: branch protection and the separate
development database are the real protection.
"""

import json
import os
import re
import subprocess
import sys

ENV_REASON = "Blocked: .env files hold secrets. Use .env.example, or ask Nuno."
COMMIT_REASON = "Blocked: no commits on main. Create a branch first."
PUSH_REASON = "Blocked: no pushes to main. Push a branch and open a PR."
MERGE_REASON = "Blocked: merging is Nuno's. Open the PR and leave the merge to him."
VOLUME_REASON = "Blocked: this deletes Docker volumes, where the databases live."

# .env and .env.local, but not .env.example, process.env or the regex "\.env".
ENV_FILE = re.compile(r"(?<![\w.\\-])\.env(?!\.example\b)(?![\w-])", re.IGNORECASE)

INTERPRETER = re.compile(r"(?<![\w.-])(python[\d.]*|node|(?P<shell>(ba|z)?sh))\b")
HEREDOC = re.compile(
    r"^(?P<before>.*?)(?<!<)<<-?[ \t]*(?P<quote>['\"]?)(?P<end>\w+)(?P=quote)"
    r"(?P<after>[^\n]*)(?P<body>\n.*?)??\n[ \t]*(?P=end)\b",
    re.MULTILINE | re.DOTALL,
)
BACKTICKS = r"`(?:\\.|[^`\\])*`"
QUOTED = rf"""'[^']*'|"(?:\\.|{BACKTICKS}|[^"\\`])*\""""
SUBSTITUTION = re.compile(r"\$\((.*)\)", re.DOTALL)
TOKEN = re.compile(
    rf"""(?P<comment>(?<![^\s;&|()])\#[^\n]*)
    |(?P<redirect>\d*[<>]+&?)
    |(?P<separator>[;&|()\n])
    |(?P<word>(?:\\.|{QUOTED}|{BACKTICKS}|[^\s;&|()<>'"\\])+)""",
    re.VERBOSE | re.DOTALL,
)
# Words that only come before the real command.
PREFIXES = {"sudo", "env", "command", "exec", "time", "nohup", "timeout", "xargs"}
PREFIXES |= {"if", "then", "elif", "else", "while", "until", "do", "!", "{"}
# Options whose value is text for people, such as a commit message.
TEXT_OPTION = re.compile(
    r"(-\w*m|-[tbn]|--(message|title|body|notes|subject|grep|exclude))"
)
TEXT_JOINED = re.compile(r"(-\w*m.|--(message|title|body|notes|subject|grep|exclude)=)")


class Blocked(Exception):
    pass


def git(directory, *args):
    result = subprocess.run(
        ["git", "-C", directory, *args], capture_output=True, text=True, check=False
    )
    return result.stdout.strip()


def unquote(word):
    """The word as the program receives it, and the parts where the shell runs commands."""
    live = []

    def plain(match):
        if match[0][0] == "\\":
            return match[0][1]
        if match[0][0] == "`":
            live.append(match[0])
            return match[0]
        if match[0][0] == '"':
            live.append(match[0][1:-1])
        return match[0][1:-1]

    text = re.sub(rf"\\.|{QUOTED}|{BACKTICKS}", plain, word, flags=re.DOTALL)
    return text, " ".join(live)


def in_backticks(text):
    """Each command between backticks, except where the backtick is escaped."""
    found = re.findall(rf"\\.|({BACKTICKS})", text, re.DOTALL)
    return [command for command in found if command]


def drop_heredoc(match):
    """A heredoc body is text, unless the same line hands it to an interpreter."""
    before, body = match["before"], match["body"] or ""
    # Without quotes around its end word, the shell runs the backticks in any body.
    live = [] if match["quote"] else in_backticks(body)
    interpreter = INTERPRETER.search(before.rpartition("\n")[2] + match["after"])
    if not interpreter:
        text = before + match["after"]
    elif interpreter["shell"]:
        text = match[0]
    else:
        # Python and Node do not run backticks.
        text = match[0].replace(body, body.replace("`", "^"))
    return "\n".join([*live, text])


class Shell:
    """Follows `cd` and branch changes through one command line."""

    def __init__(self, directory):
        self.directory = directory
        self.new_branch = None

    def branch(self, directory):
        return self.new_branch or git(directory, "branch", "--show-current")

    def check(self, command):
        command = HEREDOC.sub(drop_heredoc, command.replace("\\\n", " "))
        words, after_redirect = [], False
        for token in TOKEN.finditer(command):
            if token["separator"]:
                self.run(words)
                words = []
            elif token["redirect"]:
                after_redirect = True
                continue
            elif token["word"]:
                text, live = unquote(token["word"])
                directory = self.directory
                for inner in SUBSTITUTION.findall(live):
                    self.check(inner)
                for inner in in_backticks(SUBSTITUTION.sub("", live)):
                    self.check(re.sub(r"\\([`\\$])", r"\1", inner[1:-1]))
                # A `cd` in there does not move the main command.
                self.directory = directory
                if after_redirect:
                    self.check_file(text)
                else:
                    words.append(text)
            after_redirect = False
        self.run(words)

    def check_file(self, text):
        if ENV_FILE.search(text):
            raise Blocked(ENV_REASON)

    def run(self, words):
        while words and (words[0] in PREFIXES or re.match(r"-|\d|\w+=", words[0])):
            self.check_file(words[0])
            words = words[1:]
        if not words:
            return
        program, args = os.path.basename(words[0]), words[1:]
        if program in ("echo", "printf"):
            return

        previous = ""
        for word in words:
            is_text = program in ("git", "gh", "grep", "rg", "rsync", "tar") and (
                TEXT_OPTION.fullmatch(previous) or TEXT_JOINED.match(word)
            )
            if not is_text:
                self.check_file(word)
            previous = word

        if program == "cd" and args:
            target = os.path.join(self.directory, os.path.expanduser(args[-1]))
            if os.path.isdir(target):
                self.directory = target
        elif program in ("sh", "bash", "zsh"):
            for flag, script in zip(args, args[1:]):
                if re.fullmatch(r"-\w*c", flag):
                    self.check(script)
        elif program == "eval":
            self.check(" ".join(args))
        elif program in ("docker", "docker-compose"):
            self.run_docker(program, args)
        elif program == "git":
            self.run_git(args)
        elif program == "gh":
            self.run_gh(args)

    def run_docker(self, program, args):
        if program == "docker-compose" or "compose" in args:
            volumes = any(re.match(r"-\w*v|--volumes", arg) for arg in args)
            if "down" in args and volumes:
                raise Blocked(VOLUME_REASON)
        elif "volume" in args and {"rm", "remove", "prune"} & set(args):
            raise Blocked(VOLUME_REASON)

    def run_gh(self, args):
        names, previous = [], ""
        for arg in args:
            if not arg.startswith("-") and previous not in ("-R", "--repo"):
                names.append(arg)
            previous = arg
        if names[:2] == ["pr", "merge"]:
            raise Blocked(MERGE_REASON)

    def run_git(self, args):
        directory = self.directory
        while args and args[0].startswith("-"):
            if args[0] == "-C" and len(args) > 1:
                directory = os.path.join(directory, os.path.expanduser(args[1]))
            args = args[2 if args[0] in ("-C", "-c") else 1 :]
        if not args:
            return
        action, args = args[0], args[1:]

        if action in ("commit", "cherry-pick", "revert"):
            if self.branch(directory) == "main":
                raise Blocked(COMMIT_REASON)
        elif action in ("checkout", "switch"):
            self.change_branch(directory, args)
        elif action == "push":
            self.push(directory, args)

    def change_branch(self, directory, args):
        for flag, name in zip(args, args[1:]):
            if flag in ("-b", "-B", "-c", "-C", "--create"):
                self.new_branch = name
                return
        names = [arg for arg in args if not arg.startswith("-")]
        if len(names) == 1 and "--" not in args:
            # `git checkout README.md` restores a file: only a branch name counts.
            refs = f"refs/heads/{names[0]}", f"refs/remotes/origin/{names[0]}"
            if git(directory, "for-each-ref", *refs):
                self.new_branch = names[0]

    def push(self, directory, args):
        if {"--all", "--branches", "--mirror"} & set(args):
            raise Blocked(PUSH_REASON)
        names, skip = [], False
        for arg in args:
            if not skip and not arg.startswith("-"):
                names.append(arg)
            skip = arg in ("-o", "--push-option")
        # names[0] is the remote. Without a refspec, git pushes the current branch.
        for refspec in names[1:] or ["HEAD"]:
            target = refspec.lstrip("+").split(":")[-1]
            if target in ("HEAD", "@"):
                target = self.branch(directory)
            if target in ("main", "refs/heads/main"):
                raise Blocked(PUSH_REASON)


def check(call):
    tool_input = call["tool_input"]
    if "command" in tool_input:
        Shell(call.get("cwd") or os.getcwd()).check(tool_input["command"])
        return
    for key in ("file_path", "path"):
        path = tool_input.get(key) or ""
        # The real path too: a link with another name can point to a .env.
        for name in (path, os.path.realpath(path)):
            if ENV_FILE.match(os.path.basename(name)):
                raise Blocked(ENV_REASON)
    if ENV_FILE.match(os.path.basename(tool_input.get("glob") or "")):
        raise Blocked(ENV_REASON)


if __name__ == "__main__":
    try:
        check(json.load(sys.stdin))
    except Blocked as reason:
        print(reason, file=sys.stderr)
        sys.exit(2)
