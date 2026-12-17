"""Shared parts of the checks: project lookup, config, log, refusals, session notes, Git helpers.

A project's gates.json picks its mode. In watch mode every check only writes to the log. In block mode a WOULD-BLOCK
finding refuses the event, but only while gate_run says this event can be refused (step 8 of SETUP-PLAN.md).
"""

import fnmatch
import hashlib
import json
import logging
import os
import re
import shutil
import subprocess
import sys
import tempfile
from logging.handlers import RotatingFileHandler
from pathlib import Path

from setup_logging import setup_logging

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))  # run_hook.py, the door's folder finder
from run_hook import claude_folder  # noqa: E402

GATES_FILE = Path(".claude") / "gates.json"
STATE_FOLDER = Path(".claude") / "state"
LOG_NAME = "gates.log"
WAITING_NAME = "typed-waiting.json"
ERROR_LOG = claude_folder(os.environ) / "state" / "gates-errors.log"
SKILL_FOLDER = claude_folder(os.environ) / "state" / "gates-skills"
GIT_TIMEOUT = 10
DEFAULTS = {
    "test_command": "",
    "source_globs": ["*.py"],
    "test_globs": ["tests/*", "test_*.py", "*/test_*.py"],
    "exempt": [],
    "tokens_file": "",
    "base_branch": "",
    "mode": "watch",
    "new_guards": "",
}
LIST_FIELDS = ("source_globs", "test_globs", "exempt")
TEXT_FIELDS = ("test_command", "tokens_file", "base_branch", "mode", "new_guards")
MODES = ("watch", "block")
NEW_GUARDS = ("", "on", "off")  # "" = not in gates.json = on (milestone 31: the new guards run everywhere)
GUARDS_EVERYWHERE = True  # milestone 31: a git repo with no gates.json gets the session-start texts too
HUNK = re.compile(r"^@@ -\S+ \+(\d+)(?:,(\d+))? @@", re.M)

logger = logging.getLogger("gates")


class ConfigError(Exception):
    """gates.json can't be read. The message says which file and why."""


class GitError(Exception):
    """Git couldn't answer. The message says why, in Git's own words where it gave any."""

    def __init__(self, message, exit_code=None):
        super().__init__(message)
        self.exit_code = exit_code


# ---------- finding the project ----------

def find_project(start, home=None):
    """The folder at or above start that holds .claude/gates.json, or None.

    Stops at the home folder, and never counts ~/.claude itself: the plan exempts it.
    """
    home = Path(home or Path.home()).resolve()
    start = Path(start).resolve()
    for folder in [start, *start.parents]:
        if folder in (home, home / ".claude"):
            return None
        if (folder / GATES_FILE).is_file():
            return folder
    return None


def start_folder(event):
    """The folder the session started in. An event's cwd follows Claude's `cd`, CLAUDE_PROJECT_DIR stays put."""
    return os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd")


def stand_in():
    """With no project (no gates.json at or above), Claude's own folder stands in: the defaults, the new guards on,
    its log in <Claude folder>/state/. Only the new guards run there: the old checks need a gates.json."""
    return claude_folder(os.environ)


def is_stand_in(root):
    return Path(root).resolve() == stand_in().resolve()


# ---------- a folder with no gates.json (milestone 31, group 7 rulings d1 and d2) ----------

lent = {}  # folder with no gates.json -> the project whose switch and log it uses. One hook event is one process.


def lend(folder, owner):
    """Judge folder's files with the defaults, but owner's switch and log. owner = the project the session started
    in, else the stand-in (ruling d2: the start project's switch wins for every outside file). folder's session
    notes and proofs go in a folder of their own inside owner's state, never in folder itself."""
    if Path(folder).resolve() != Path(owner).resolve():
        lent[Path(folder).resolve()] = Path(owner)


def is_lent(root):
    return Path(root).resolve() in lent


def owner_of(root):
    """The project whose switch and log root uses: itself, unless it was lent."""
    return lent.get(Path(root).resolve(), Path(root))


def own_state(root):
    """A project's own state folder. The stand-in keeps it in its own state/ folder."""
    return Path(root) / "state" if is_stand_in(root) else Path(root) / STATE_FOLDER


def state_folder(root):
    """Where a project keeps its session notes and proofs. A lent folder: a folder named after it in its owner's."""
    if not is_lent(root):
        return own_state(root)
    resolved = Path(root).resolve()
    key = hashlib.sha256(resolved.as_posix().encode("utf-8")).hexdigest()[:12]
    return own_state(owner_of(root)) / "outside" / f"{resolved.name}-{key}"


def load_config(root):
    """The project's gates.json with defaults filled in. Raises ConfigError if it can't be used.
    The stand-in and a lent folder have no gates.json: the defaults."""
    if is_stand_in(root) or is_lent(root):
        return dict(DEFAULTS)
    path = Path(root) / GATES_FILE
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise ConfigError(f"{path} can't be read: {err}") from err
    if not isinstance(data, dict):
        raise ConfigError(f"{path} must hold one JSON object")
    config = {**DEFAULTS, **data}
    for field in LIST_FIELDS:
        if not isinstance(config[field], list) or not all(isinstance(glob, str) for glob in config[field]):
            raise ConfigError(f"{path}: {field} must be a list of text values")
    for field in TEXT_FIELDS:
        if not isinstance(config[field], str):
            raise ConfigError(f"{path}: {field} must be text")
    if config["mode"] not in MODES:
        raise ConfigError(f"{path}: mode must be watch or block, not {config['mode']!r}")
    if config["new_guards"] not in NEW_GUARDS:
        raise ConfigError(f"{path}: new_guards must be on or off, not {config['new_guards']!r}")
    return config


def new_guards_on(root):
    """May the new guards refuse in this project? Yes, unless its gates.json says "new_guards": "off"
    (milestone 31: on everywhere, the stand-in too).

    Every new guard asks this. Off = the guard only logs that it would refuse. A gates.json that can't be used
    keeps them off: a broken file must never start refusals.
    A lent folder asks its owner (lend). A folder with no gates.json (every work ticket: ticket_start.py makes none)
    asks the project above it, else Claude's folder stands in: on (final review must-fix 1).
    """
    owner = owner_of(root)
    if not is_stand_in(owner) and not (Path(owner) / GATES_FILE).exists():
        owner = find_project(owner) or stand_in()
    try:
        return load_config(owner)["new_guards"] != "off"
    except ConfigError:
        return False


def matches(path, globs):
    """Does this project-relative path match any glob? In these globs * also crosses folders."""
    return any(fnmatch.fnmatch(path, glob) for glob in globs)


def relative(root, path):
    """The path relative to the project, with / separators, or None if it's outside the project."""
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except ValueError:
        return None


# ---------- the log ----------

def open_log(path):
    """Send log lines to this file only. A hook's terminal output could reach Claude, so that handler goes."""
    setup_logging(path)
    root_logger = logging.getLogger()
    for handler in root_logger.handlers[:]:
        if not isinstance(handler, RotatingFileHandler):
            root_logger.removeHandler(handler)


def project_log(root):
    """The project's log. A lent folder writes to its owner's."""
    return own_state(owner_of(root)) / LOG_NAME


def record(root, level, rule, detail):
    """Write one line to the project's log. A lent folder's line names the folder."""
    open_log(project_log(root))
    if is_lent(root):
        detail = f"{detail} (in {Path(root).resolve().as_posix()})"
    logger.info("%s %s %s", level, rule, detail)


# ---------- refusals ----------

refusals = None  # A list while this event can be refused, else None. One hook event is one process.
old_checks_refuse = False  # Block mode: the checks from before the new setup may refuse too, not only log.


def start_refusing(old_checks=True):
    """This event can be refused. old_checks = may the old checks refuse it (block mode)? New guards ask
    new_guards_on instead, so they can refuse in watch mode too."""
    global refusals, old_checks_refuse
    refusals, old_checks_refuse = [], old_checks


def stop_refusing():
    """The refusals this event collected, and back to logging only."""
    global refusals
    taken, refusals = refusals or [], None
    return taken


def level_of(level, rule, detail, may_refuse=None):
    """BLOCKED, with the refusal kept, if this WOULD-BLOCK can refuse the event. Else the level as it was.

    may_refuse: a new guard's own answer (new_guards_on). None = an old check, which refuses only in block mode.
    """
    if level != "WOULD-BLOCK" or refusals is None:
        return level
    if not (old_checks_refuse if may_refuse is None else may_refuse):
        return level
    refusals.append((rule, detail))
    return "BLOCKED"


def finding(root, session_id, level, rule, detail, may_refuse=None):
    """Log one finding. A repeat in the same session adds no line, it only counts up in the session notes.

    A repeat still refuses, as the session is trying the same thing again. Its first refusal gets a BLOCKED line,
    even if the same finding was logged earlier as WOULD-BLOCK, when it couldn't refuse.
    """
    level = level_of(level, rule, detail, may_refuse)
    notes = read_notes(root, session_id)
    key = f"{rule} {detail}"
    notes["seen"][key] = notes["seen"].get(key, 0) + 1
    first = notes["seen"][key] == 1
    if level == "BLOCKED" and key not in notes["blocked"]:
        notes["blocked"].append(key)
        first = True
    save_notes(root, session_id, notes)
    if first:
        record(root, level, rule, detail)


def guard(root, session_id, rule, detail):
    """A new guard found something to refuse. It refuses unless gates.json says "new_guards": "off" (or can't be
    used), in watch mode too, on events that can be refused. Anywhere else it only logs WOULD-BLOCK."""
    finding(root, session_id, "WOULD-BLOCK", rule, detail, may_refuse=new_guards_on(root))


# ---------- texts for Claude ----------

texts = []  # What this event hands Claude (the session brief, a rule text). gate_run prints them as one answer.


def add_text(text):
    texts.append(text)


def take_texts():
    """The texts this event collected, and an empty list for the next one."""
    global texts
    taken, texts = texts, []
    return taken


def log_problem(root, message, *args):
    """Log something that went wrong in the checks, as opposed to a finding about the project."""
    open_log(project_log(root))
    logger.error(message, *args)


def record_failure(root, where):
    """Log the current exception. No project known = the shared error log."""
    open_log(project_log(root) if root else ERROR_LOG)
    logger.exception("%s failed", where)


# ---------- session notes ----------

def safe_id(session_id):
    """A session id that's safe in a file name. An odd one can't reach a path outside the state folder."""
    name = str(session_id or "")
    return name if re.fullmatch(r"[\w-]+", name) else "unknown"


def notes_file(root, session_id):
    return state_folder(root) / f"session-{safe_id(session_id)}.json"


def read_json(root, file, fresh):
    """A saved JSON object laid over its fresh copy. Missing or damaged = fresh, and damage is logged."""
    if not file.is_file():
        return fresh
    try:
        return {**fresh, **json.loads(file.read_text(encoding="utf-8"))}
    except (OSError, ValueError, TypeError) as err:
        log_problem(root, "%s can't be read, starting again: %s", file.name, err)
        return fresh


def write_json(file, data):
    """Write through a temporary file, so a crash can't leave half a file."""
    file.parent.mkdir(parents=True, exist_ok=True)
    temporary = file.with_name(f"{file.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(data), encoding="utf-8")
    os.replace(temporary, file)


def read_notes(root, session_id):
    """This session's notes."""
    return read_json(root, notes_file(root, session_id),
                     {"seen": {}, "reported": {}, "reviewing": {}, "reviewed": [], "blocked": []})


def save_notes(root, session_id, notes):
    write_json(notes_file(root, session_id), notes)


# ---------- proofs ----------

def proof_file(root, name):
    """Each proof has its own file, so a hook saving one can't overwrite another."""
    return state_folder(root) / f"proof-{name}.json"


def read_proof(root, name):
    """A saved proof, or {} if there's none."""
    return read_json(root, proof_file(root, name), {})


def save_proof(root, name, proof):
    write_json(proof_file(root, name), proof)


def waiting_file(root):
    return state_folder(root) / WAITING_NAME


def read_waiting(root):
    """Typed words not checked yet. They live with the project: a commit doesn't know its session."""
    return read_json(root, waiting_file(root), {"typed": []})["typed"]


def save_waiting(root, typed):
    write_json(waiting_file(root), {"typed": typed})


# ---------- Git helpers ----------

def git_strict(root, *args, env=None):
    """Git's stdout. Raises GitError with the reason if it failed."""
    command = ["git", "--no-optional-locks", "-C", str(root), *args]
    try:
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=GIT_TIMEOUT, env=env)
    except (OSError, subprocess.TimeoutExpired) as err:
        raise GitError(f"git {' '.join(args)} failed: {err}") from err
    if done.returncode != 0:
        raise GitError(f"git {' '.join(args)} failed: {done.stderr.strip()}", done.returncode)
    return done.stdout


def git_output(root, *args):
    """Git's stdout, or None if it failed, with the reason logged."""
    try:
        return git_strict(root, *args)
    except GitError as err:
        log_problem(root, "%s", err)
        return None


def git_yes(root, *args):
    """For a Git command that answers yes or no: exit code 1 is a plain no. Anything else raises GitError."""
    try:
        git_strict(root, *args)
    except GitError as err:
        if err.exit_code == 1:
            return False
        raise
    return True


def branch(root):
    """The current branch name, or None outside Git."""
    output = git_output(root, "branch", "--show-current")
    return output.strip() if output else None


def base_branch(root, config):
    """gates.json's base_branch, else main, else master, else None."""
    if config["base_branch"]:
        return config["base_branch"]
    for name in ("main", "master"):
        if git_yes(root, "rev-parse", "--verify", "--quiet", f"refs/heads/{name}"):
            return name
    return None


def fork_point(root, config):
    """The commit this branch split off from. Raises GitError saying why if Git can't say."""
    git_strict(root, "rev-parse", "--git-dir")
    base = base_branch(root, config)
    if base is None:
        raise GitError("there's no main or master branch, so set base_branch in gates.json")
    return git_strict(root, "merge-base", base, "HEAD").strip()


def branch_files(root, config):
    """Every file this branch touched: committed, changed or new. Raises GitError saying why if Git can't say."""
    changed = git_strict(root, "diff", "--name-only", "--relative", "--diff-filter=d", fork_point(root, config))
    new = git_strict(root, "ls-files", "--others", "--exclude-standard")
    return set(changed.split("\n") + new.split("\n")) - {""}


def new_files(root, config, fork=None):
    """Every file new since the branch split off: committed, staged or untracked. The checks' own files don't count."""
    added = git_strict(root, "diff", "--name-only", "-z", "--relative", "--no-renames", "--diff-filter=A",
                       fork or fork_point(root, config))
    untracked = git_strict(root, "ls-files", "-z", "--others", "--exclude-standard")
    state = f"{STATE_FOLDER.as_posix()}/"
    return sorted({path for path in (added + untracked).split("\0") if path and not path.startswith(state)})


def deleted_files(root, config, fork=None):
    """Every file deleted since the branch split off, committed or not."""
    deleted = git_strict(root, "diff", "--name-only", "-z", "--relative", "--no-renames", "--diff-filter=D",
                         fork or fork_point(root, config))
    return sorted(path for path in deleted.split("\0") if path)


def branch_diff(root, config, included, left_out, fork=None):
    """The diff since the branch split off, with the included new files and without the left_out ones.

    `git add -N` is how the review rule gets new files into a diff. A copy of Git's index keeps that out of your
    real one. The checks' own files stay out even in a project that doesn't ignore them. It covers only the
    project's folder, the same files the left_out list was made from.
    """
    fork = fork or fork_point(root, config)
    index = Path(root) / git_strict(root, "rev-parse", "--git-path", "index").strip()
    with tempfile.TemporaryDirectory() as folder:
        copy = Path(folder) / "index"
        if index.is_file():
            shutil.copy(index, copy)
        env = {**os.environ, "GIT_INDEX_FILE": str(copy)}
        if included:
            git_strict(root, "add", "-N", "--", *included, env=env)
        skip = [f":(exclude,literal){path}" for path in left_out]
        return git_strict(root, "diff", fork, "--", ".", f":(exclude){STATE_FOLDER.as_posix()}", *skip, env=env)


def changed_lines(root, path):
    """Line numbers in this file that differ from the last commit. A new file = all its lines.

    If Git fails, nothing counts as new: old lines reported as new would be a false finding.
    """
    try:
        tracked = git_yes(root, "ls-files", "--error-unmatch", "--", path)
    except GitError as err:
        log_problem(root, "%s", err)
        return set()
    if not tracked:
        file = Path(root) / path
        lines = file.read_text(encoding="utf-8", errors="replace").splitlines() if file.is_file() else []
        return set(range(1, len(lines) + 1))
    diff = git_output(root, "diff", "--unified=0", "HEAD", "--", path) or ""
    found = set()
    for start, count in HUNK.findall(diff):
        found.update(range(int(start), int(start) + int(count or 1)))
    return found
