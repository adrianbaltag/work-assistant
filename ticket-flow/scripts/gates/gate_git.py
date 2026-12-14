"""The git guards (milestone 17a): no force-push, no `git add .`, and the `Git:` line in the project's CLAUDE.md.

Skips (each guard leaves these alone):
- a command that is not `git` (`echo git push -f`), and git words inside quotes or a heredoc
  (`git commit -m "no git push -f here"`);
- the user's own typed commands: only Claude's Bash calls reach a hook;
- a CLAUDE.md that is not the one at the project's top (the Git-line guard);
- an edit of the top CLAUDE.md that leaves its `Git:` line as it was.

Each finding refuses where gates.json has "new_guards": "on", else it logs WOULD-BLOCK (gate_core.guard).
The `Git:` line: `Git: main, no push` or `Git: branch, push`, any case, spaces free. Another shape counts as missing.
"""

import re
import shlex
from pathlib import Path

import gate_core
import gate_edit
import gate_proof

CLAUDE_MD = "CLAUDE.md"
LINES = ("Git: main, no push", "Git: branch, push")
GIT_LINE = re.compile(r"^\s*git\s*:(.*)$", re.I | re.M)
GIT_SHAPE = re.compile(r"^\s*(main|branch)\s*,\s*(no\s*push|push)\s*$", re.I)
# The proofs gate_proof saves for a typed pick (its PICK_WORDS).
PICKED = {"git-pick-main": ("main", False), "git-pick-branch": ("branch", True)}
FORCE_FLAGS = ("--force", "--force-with-lease", "--force-if-includes")
ADD_ALL = {".", "./", "-A", "--all", "*"}
GIT_VALUE_OPTIONS = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env"}
COMMIT_VALUE_LETTERS = "mFcCt"  # a short commit flag whose value follows: -m <msg>, -F <file>, ...
COMMIT_VALUE_OPTIONS = {"--message", "--file", "--reuse-message", "--reedit-message", "--template", "--author",
                        "--date", "--fixup", "--squash", "--trailer", "--cleanup"}
PREFIX_WORDS = {"sudo", "command", "exec", "time", "env", "nohup"}
HEREDOC = re.compile(r"<<-?\s*(['\"]?)([\w-]+)\1")
ASSIGNMENT = re.compile(r"^\w+=")
NO_LINE_TEXT = ("This repo's CLAUDE.md has no Git: line. Ask the user: `Git: main, no push` or "
                "`Git: branch, push`? Add only the line they pick.")


# ---------- reading a command ----------

def without_heredocs(command):
    """The command with each heredoc's body taken out: its lines are text, not commands."""
    lines, kept, ending = command.split("\n"), [], None
    for line in lines:
        if ending is not None:
            if line.strip() == ending:
                ending = None
            continue
        kept.append(line)
        found = HEREDOC.search(line)
        if found:
            ending = found.group(2)
    return "\n".join(kept)


def words_of(part):
    """The words of one command, quotes taken off. A quote left open: split at spaces."""
    try:
        return shlex.split(part)
    except ValueError:
        return part.split()


def git_call(part):
    """(subcommand, its arguments) if this one command runs git, else None. `git -C x push` is a push."""
    words = words_of(part)
    while words and (words[0] in PREFIX_WORDS or ASSIGNMENT.match(words[0])):
        words = words[1:]
    if not words or Path(words[0]).name.lower() not in ("git", "git.exe"):
        return None
    rest = words[1:]
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        if option in GIT_VALUE_OPTIONS and rest:
            rest.pop(0)
    return (rest[0], rest[1:]) if rest else None


def git_calls(command):
    """Every git call in a command line: each command of a chain on its own, heredoc bodies left out."""
    calls = (git_call(part) for part in gate_edit.split_commands(without_heredocs(command)))
    return [call for call in calls if call]


def is_short_flag(word):
    return word.startswith("-") and not word.startswith("--") and len(word) > 1


def is_force_push(args):
    for word in args:
        if word.split("=", 1)[0] in FORCE_FLAGS or (is_short_flag(word) and "f" in word[1:]):
            return True
        if word.startswith("+"):
            return True
    return False


def adds_all(args):
    return any(word in ADD_ALL or (is_short_flag(word) and "A" in word[1:]) for word in args)


def commits_all(args):
    """`git commit -a`, `--all` or `-am`. The value after -m (the message) is never read as a flag."""
    skip = False
    for word in args:
        if skip:
            skip = False
            continue
        if word == "--all":
            return True
        if word.split("=", 1)[0] in COMMIT_VALUE_OPTIONS:
            skip = "=" not in word
            continue
        if is_short_flag(word):
            for position, letter in enumerate(word[1:], start=1):
                if letter == "a":
                    return True
                if letter in COMMIT_VALUE_LETTERS:
                    skip = position == len(word) - 1
                    break
    return False


# ---------- the Git: line ----------

def read_git_line_in(text):
    """(main or branch, may push) from the first `Git:` line, or None if it's missing or of another shape."""
    found = GIT_LINE.search(text or "")
    shape = GIT_SHAPE.match(found.group(1)) if found else None
    if not shape:
        return None
    return shape.group(1).lower(), not shape.group(2).lower().startswith("no")


def read_git_line(root):
    """The project's `Git:` line, read from the CLAUDE.md at its top. None = missing."""
    try:
        return read_git_line_in((Path(root) / CLAUDE_MD).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return None


def raw_git_lines(text):
    return [line.strip() for line in GIT_LINE.findall(text or "")]


def newest_pick(root, session_id):
    """(main or branch, may push) the user typed last in this session, or None."""
    gate_proof.settle_waiting(root)
    picks = [(gate_core.read_proof(root, word), word) for word in PICKED]
    picks = [(proof.get("when", 0), word) for proof, word in picks if proof.get("session") == session_id]
    return PICKED[max(picks)[1]] if picks else None


# ---------- the guards ----------

def check_shell(root, session_id, event):
    """Before Claude's Bash: force-push, add everything, and push under `no push` or no Git line."""
    command = (event.get("tool_input") or {}).get("command") or ""
    for sub, args in git_calls(command):
        if sub == "push":
            check_push(root, session_id, args)
        elif sub == "add" and adds_all(args):
            gate_core.guard(root, session_id, "add-all", "git add of every file: name the files one by one")
        elif sub == "commit" and commits_all(args):
            gate_core.guard(root, session_id, "add-all", "git commit -a adds every changed file")


def check_push(root, session_id, args):
    if is_force_push(args):
        gate_core.guard(root, session_id, "force-push", "a force-push rewrites history: never, in any repo")
        return
    line = read_git_line(root)
    if line is None:
        gate_core.guard(root, session_id, "git-push",
                        f"this repo's CLAUDE.md has no Git: line ({LINES[0]} or {LINES[1]}), so no push")
    elif not line[1]:
        gate_core.guard(root, session_id, "git-push", f"this repo's CLAUDE.md says {LINES[0]}")


def check_claude_md(root, session_id, path, event):
    """Before an edit of the top CLAUDE.md: a new or changed `Git:` line needs the user's typed pick, matching."""
    if path != CLAUDE_MD:
        return
    after = gate_milestones_text_after(root, event)
    if after is None:
        return
    before = (Path(root) / CLAUDE_MD).read_text(encoding="utf-8", errors="replace") \
        if (Path(root) / CLAUDE_MD).is_file() else ""
    if raw_git_lines(before) == raw_git_lines(after):
        return
    pick = newest_pick(root, session_id)
    if pick is None:
        gate_core.guard(root, session_id, "git-line", "the Git: line changes, but the user typed no pick this session")
    elif read_git_line_in(after) != pick:
        gate_core.guard(root, session_id, "git-line", "the Git: line differs from the pick the user typed")


def gate_milestones_text_after(root, event):
    import gate_milestones  # it reads this module's Git line, so it loads here, not at the top
    return gate_milestones.text_after(root, event, CLAUDE_MD)


def start_texts(root, session_id):
    """What Claude is told at session start about Git. Switched: off = logged as 'would hand' only."""
    if read_git_line(root) is not None:
        return []
    if gate_core.new_guards_on(root):
        return [NO_LINE_TEXT]
    gate_core.finding(root, session_id, "NOTED", "git-line", "would hand: no Git: line, ask the user for one")
    return []
