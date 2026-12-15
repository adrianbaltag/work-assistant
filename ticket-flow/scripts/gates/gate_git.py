"""The git guards (milestone 17a): no force-push, no `git add .`, and the `Git:` line in the project's CLAUDE.md.
The test guards (17b): e2e tests before Claude's commit, no deleted test file, and set_test_command.py.

Skips (each guard leaves these alone):
- a command that is not `git` (`echo git push -f`), and git words inside quotes or a heredoc
  (`git commit -m "no git push -f here"`);
- the user's own typed commands: only Claude's Bash calls reach a hook;
- a CLAUDE.md that is not the one at the project's top (the Git-line guard);
- an edit of the top CLAUDE.md that leaves its `Git:` line as it was;
- e2e: a commit with no staged code, a project with no tests/e2e folder. The hook fires before the
  command runs, so what an earlier `git add` / `git rm` in it names counts as staged;
- delete guard: files not matching test_globs, `mv` and `git mv` (a moved test is kept);
- set_test_command.py: reading or testing it (`cat`, `grep`, `pytest`), only running it counts.

Each finding refuses unless gates.json says "new_guards": "off", else it logs WOULD-BLOCK (gate_core.guard).
A folder with no gates.json gets them too (milestone 31, group 7 ruling d1): judged from its git top with the defaults,
the switch of the project the session started in, else Claude's folder (gate_run.outside).
The `Git:` line: `Git: main, no push` or `Git: branch, push`, any case, spaces free. Another shape counts as missing.
"""

import os
import re
import shlex
import subprocess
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
DELETE_WORDS = {"rm", "del", "erase", "remove-item", "ri"}
WINDOWS_DELETES = {"del", "erase", "remove-item", "ri"}  # their paths may use backslashes
PYTHONS = {"python", "python3", "py", "python.exe", "python3.exe", "py.exe"}
SET_SCRIPT = gate_edit.PLUGIN_ROOT / "scripts" / "set_test_command.py"
E2E_FOLDER = "tests/e2e"
MAX_FAILED_NAMES = 5
NO_TEST_COMMAND_TEXT = ("This project has no test command. Read the repo for it, then give the user ONE command "
                        f'to type: `python {SET_SCRIPT} "<command>"`.')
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


def command_words(part):
    """The words of one command, from the program it runs: `sudo`, `env` and `NAME=value` in front are dropped."""
    words = words_of(part)
    while words and (words[0] in PREFIX_WORDS or ASSIGNMENT.match(words[0])):
        words = words[1:]
    return words


def git_call(part):
    """(subcommand, its arguments) if this one command runs git, else None. `git -C x push` is a push."""
    words = command_words(part)
    if not words or Path(words[0]).name.lower() not in ("git", "git.exe"):
        return None
    rest = words[1:]
    while rest and rest[0].startswith("-"):
        option = rest.pop(0)
        if option in GIT_VALUE_OPTIONS and rest:
            rest.pop(0)
    return (rest[0], rest[1:]) if rest else None


def git_folder(part, folder):
    """The folder a git command works in: the folder it starts in, moved by each `-C <path>` before the subcommand."""
    words = command_words(part)[1:]
    while words and words[0].startswith("-"):
        option = words.pop(0)
        if option in GIT_VALUE_OPTIONS and words:
            value = words.pop(0)
            if option == "-C":
                folder = folder / value
    return folder


def chain_calls(command, folder):
    """Every git call in a command line, in order, as (its folder, subcommand, arguments).
    Heredoc bodies are left out; a `cd` earlier in the chain moves the start folder."""
    calls = []
    for part in gate_edit.split_commands(without_heredocs(command)):
        words = command_words(part)
        if words and words[0] == "cd" and len(words) > 1:
            folder = folder / words[1]
            continue
        call = git_call(part)
        if call:
            calls.append((git_folder(part, folder), *call))
    return calls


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
    """Before Claude's Bash: force-push, add everything, push under `no push` or no Git line, a deleted test
    file, and a commit's e2e tests and staged test deletions."""
    command = (event.get("tool_input") or {}).get("command") or ""
    check_deletes(root, session_id, event, command)
    adds, removes = [], []  # what an earlier `git add` / `git rm` in this chain will stage: none ran yet
    for folder, sub, args in chain_calls(command, Path(event.get("cwd") or root)):
        if sub == "push":
            check_push(root, session_id, args)
        elif sub == "add":
            if adds_all(args):
                gate_core.guard(root, session_id, "add-all", "git add of every file: name the files one by one")
            adds += pathspecs(root, folder, args)
        elif sub == "rm":
            removes += pathspecs(root, folder, args)
        elif sub == "commit":
            if commits_all(args):
                gate_core.guard(root, session_id, "add-all", "git commit -a adds every changed file")
            check_commit(root, session_id, adds + commit_pathspecs(root, folder, args), removes)


def check_push(root, session_id, args):
    if is_force_push(args):
        gate_core.guard(root, session_id, "force-push", "a force-push rewrites history: never, in any repo")
        return
    line = read_git_line(root)
    if line is None:
        gate_core.guard(root, session_id, "git-line",  # its fix line: ask the user for the pick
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
    """What Claude is told at session start: no Git: line, no test command. Switched: off = 'would hand' logged."""
    texts = []
    if read_git_line(root) is None:
        texts.append(("git-line", "no Git: line, ask the user for one", NO_LINE_TEXT))
    if not gate_core.load_config(root)["test_command"].strip():
        texts.append(("test-command", "no test command, give the user the one command", NO_TEST_COMMAND_TEXT))
    if gate_core.new_guards_on(root):
        return [text for _, _, text in texts]
    for rule, what, _ in texts:
        gate_core.finding(root, session_id, "NOTED", rule, f"would hand: {what}")
    return []


def in_git_repo(folder):
    """Is this folder inside a Git work tree? Git's failure or absence = no."""
    try:
        return gate_core.git_strict(folder, "rev-parse", "--is-inside-work-tree").strip() == "true"
    except gate_core.GitError:
        return False


def start_texts_outside(folder):
    """A git repo with no gates.json, once GUARDS_EVERYWHERE is on (31): the test command text, and the Git: line
    ask when its top CLAUDE.md has none (the push guard runs there too). Any other folder: []."""
    if not (gate_core.GUARDS_EVERYWHERE and folder and in_git_repo(folder)):
        return []
    top = gate_core.git_strict(folder, "rev-parse", "--show-toplevel").strip()
    texts = [NO_LINE_TEXT] if read_git_line(top) is None else []
    return texts + [NO_TEST_COMMAND_TEXT]


# ---------- the test guards (17b) ----------

def runs_set_test_command(command):
    """Does this command line run set_test_command.py (not read or test it)? Heredoc bodies are text."""
    for part in gate_edit.split_commands(without_heredocs(command)):
        words = command_words(part.replace("\\", "/"))
        if not words:
            continue
        program = Path(words[0]).name.lower()
        script = words[1] if program in PYTHONS and len(words) > 1 else words[0]
        if Path(script).name.lower() == SET_SCRIPT.name:
            return True
    return False


def delete_targets(part):
    """The paths a delete command names (rm, git rm, del, erase, Remove-Item, ri), else []. Flags are left out."""
    words = command_words(part)
    if not words:
        return []
    program = words[0].lower()
    if program in WINDOWS_DELETES:
        words = command_words(part.replace("\\", "/"))
        program = words[0].lower()
    if program in DELETE_WORDS:
        args = words[1:]
    else:
        call = git_call(part)
        args = call[1] if call and call[0] == "rm" else []
    return [word for word in args if not word.startswith("-")]


def holds_a_test(root, config, path):
    """Is this path a test file, or a folder holding one? Paths outside the project hold none."""
    relative = gate_core.relative(root, path)
    if relative is None:
        return False
    if gate_core.matches(relative, config["test_globs"]):
        return True
    if path.is_dir():
        for file in path.rglob("*"):
            inside = gate_core.relative(root, file)
            if file.is_file() and inside and gate_core.matches(inside, config["test_globs"]):
                return True
    return False


def check_deletes(root, session_id, event, command):
    """A shell delete of a test file, or of a folder holding one. A `cd` earlier in the chain moves the start."""
    config = gate_core.load_config(root)
    folder = Path(event.get("cwd") or root)
    for part in gate_edit.split_commands(without_heredocs(command)):
        words = command_words(part)
        if words and words[0] == "cd" and len(words) > 1:
            folder = folder / words[1]
            continue
        start = git_folder(part, folder) if git_call(part) else folder
        for target in delete_targets(part):
            if holds_a_test(root, config, (start / target).resolve()):
                gate_core.guard(root, session_id, "test-delete", f"{target}: a test file is deleted")
                return


def staged(root, *filters):
    return [path for path in gate_core.git_strict(root, "diff", "--cached", "--name-only", "-z", "--relative",
                                                  *filters).split("\0") if path]


def pathspecs(root, folder, args):
    """The paths a `git add` / `git rm` names, relative to the project. No path (`git add -u`) = its whole folder.
    Paths outside the project are left out."""
    words = [word for word in args if not word.startswith("-")] or ["."]
    specs = (gate_core.relative(root, folder / word) for word in words)
    return [spec for spec in specs if spec]


def commit_words(args):
    """The paths a `git commit` names (`git commit -m "save" app.py`). The value after -m, -F and the like is
    skipped; every word after `--` is a path."""
    words, skip, paths_only = [], False, False
    for word in args:
        if skip:
            skip = False
        elif paths_only or not word.startswith("-"):
            words.append(word)
        elif word == "--":
            paths_only = True
        elif word.split("=", 1)[0] in COMMIT_VALUE_OPTIONS:
            skip = "=" not in word
        elif is_short_flag(word):
            for position, letter in enumerate(word[1:], start=1):
                if letter in COMMIT_VALUE_LETTERS:
                    skip = position == len(word) - 1
                    break
    return words


def commit_pathspecs(root, folder, args):
    """The paths a `git commit` names, relative to the project: git commits them as they are on disk.
    No path = none (unlike `git add`). Paths outside the project are left out."""
    specs = (gate_core.relative(root, folder / word) for word in commit_words(args))
    return [spec for spec in specs if spec]


def to_be_added(root, specs, *filters):
    """What `git add <specs>` will stage: changed or deleted tracked files, and new files not ignored."""
    if not specs:
        return []
    changed = gate_core.git_strict(root, "diff", "--name-only", "-z", "--relative", *filters, "--", *specs)
    new = "" if filters else gate_core.git_strict(root, "ls-files", "--others", "--exclude-standard", "-z",
                                                  "--", *specs)
    return [path for path in (changed + new).split("\0") if path]


def to_be_removed(root, specs):
    """What `git rm <specs>` will stage as deleted: the tracked files those paths name."""
    if not specs:
        return []
    return [path for path in gate_core.git_strict(root, "ls-files", "-z", "--", *specs).split("\0") if path]


def staged_test_deletes(root, config, adds=(), removes=()):
    """Staged test deletions, plus those an earlier `git add` / `git rm` in the same command will stage."""
    paths = staged(root, "--diff-filter=D") + to_be_added(root, list(adds), "--diff-filter=D") \
        + to_be_removed(root, list(removes))
    return [path for path in dict.fromkeys(paths) if gate_core.matches(path, config["test_globs"])]


def check_commit(root, session_id, adds=(), removes=()):
    """Claude's `git commit`: a staged test deletion, and the e2e tests when code is staged.
    The hook fires before any of the command runs, so an earlier `git add` / `git rm` in it counts as staged."""
    config = gate_core.load_config(root)
    for path in staged_test_deletes(root, config, adds, removes):
        gate_core.guard(root, session_id, "test-delete", f"{path}: the commit deletes a test file")
    check_e2e(root, config, session_id, to_be_added(root, list(adds)))


def log_staged_test_deletes(root):
    """Git's pre-commit: a staged test deletion is only logged, so the user's own commit still goes through."""
    for path in staged_test_deletes(root, gate_core.load_config(root)):
        gate_core.record(root, "WOULD-BLOCK", "test-delete", f"{path}: the commit deletes a test file")


def failed_summary(output):
    """The failing tests' names and the last summary line, from the test run's output. Never the rest of it."""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    names = [line.split()[1].split(" - ")[0] for line in lines
             if line.startswith(("FAILED ", "ERROR ")) and len(line.split()) > 1]
    shown = names[:MAX_FAILED_NAMES] + (["..."] if len(names) > MAX_FAILED_NAMES else [])
    return "; ".join(shown + lines[-1:])


def run_e2e(root, config):
    """Run the test command on tests/e2e. Returns (result, what to say): green, red, timed-out or not-run.

    Git's own variables stay out: during a commit they would point tests that use Git at this repo.
    """
    limit = gate_proof.TEST_TIMEOUT
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        done = subprocess.run(gate_proof.command_for(config["test_command"], [E2E_FOLDER]), cwd=root,
                              stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=limit, env=env)
    except subprocess.TimeoutExpired:
        return "timed-out", (f"the {E2E_FOLDER} tests ran over {limit}s and were stopped: run them yourself, "
                             "fix what is slow or stuck, then commit")
    except (OSError, ValueError) as err:
        return "not-run", f"the {E2E_FOLDER} tests could not start: {err}"
    if done.returncode == 0:
        return "green", ""
    return "red", f"{E2E_FOLDER} is red: {failed_summary(done.stdout + chr(10) + done.stderr)}"


def check_e2e(root, config, session_id, adding=()):
    """e2e before Claude's commit, when code is staged (or `adding`: about to be). A green run for this exact
    code is not run again."""
    if not (Path(root) / E2E_FOLDER).is_dir():
        return
    if not any(gate_core.matches(path, config["source_globs"]) for path in staged(root) + list(adding)):
        return
    if not config["test_command"].strip():
        gate_core.finding(root, session_id, "FLAG", "e2e", "no test_command in gates.json, e2e not run")
        return
    code = gate_proof.code_id(root, config)
    proof = gate_core.read_proof(root, "e2e")
    if code and proof.get("code") == code and proof.get("command") == config["test_command"] \
            and proof.get("result") == "green":
        return
    result, why = run_e2e(root, config)
    if result == "green":
        gate_core.save_proof(root, "e2e", {"code": code, "command": config["test_command"], "result": "green"})
        gate_core.finding(root, session_id, "NOTED", "e2e", f"green, code {gate_proof.short(code)}")
        return
    gate_core.guard(root, session_id, "e2e", why)
