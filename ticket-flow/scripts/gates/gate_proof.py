"""The checks that tie proof to exact code: tests, reviewer diff and result, your OK, commit check.

Each proof is saved against a hash of the code, so any later edit cancels it.
Each one logs, and in block mode a WOULD-BLOCK refuses.
"""

import hashlib
import json
import os
import re
import shlex
import subprocess
import time
from functools import partial
from pathlib import Path

import gate_core
import gate_edit

TEST_TIMEOUT = 300
COMMIT_TEST_TIMEOUT = 60  # Claude's Bash call gives up after 2 minutes, which would stop the commit.
WAIT_SECONDS = 60 * 60  # A typed word whose message isn't in the transcript after this is dropped.
FINISHED = ("green", "red")
REVIEWERS = ("code-reviewer", "ticket-flow:code-reviewer")  # the plugin's own, by its full name
REVIEW_DIFF = "reviewer.diff"
MAX_DIFF_FILE_BYTES = 1_000_000
CACHE_FILES = ("__pycache__/*", "*/__pycache__/*", "*.pyc")  # Running the tests rewrites these.
SECRET_NAMES = (".env*", "*.env", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*", "*secret*", "*credential*",
                "*token*", "*password*", "*passwd*")
VERDICTS = {"VERDICT: PASS": "PASS", "VERDICT: FIX": "FIX"}
OK_WORDS = {"tested ok": "tested-ok", "quick fix": "quick-fix", "another round": "another-round"}
# The Git: line pick (17a): only these whole messages, any case, spaces free. gate_git reads the proofs.
PICK_WORDS = {"main,nopush": "git-pick-main", "branch,push": "git-pick-branch"}
LEADING_REMINDERS = re.compile(r"\s*(?:<system-reminder>.*?</system-reminder>\s*)+", re.S)


# ---------- the hash of the code ----------

def is_code(config, path):
    """Source, tests and front-end files count as code. Paperwork, exempt files and caches don't."""
    listed = gate_core.matches(path, config["source_globs"] + config["test_globs"])
    left_out = gate_edit.is_exempt(config, path) or gate_core.matches(path, CACHE_FILES)
    return (listed or Path(path).suffix.lower() in gate_edit.FRONT_END_FILES) and not left_out


def listed_code(root, config, *args):
    """The code files in a Git command's list of names, which it must end with NUL characters."""
    return sorted({path for path in gate_core.git_strict(root, *args).split("\0") if path and is_code(config, path)})


def code_files(root, config):
    """{path: hash of its contents} for every code file. None if Git can't list them, with the reason logged."""
    try:
        paths = listed_code(root, config, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
    except gate_core.GitError as err:
        gate_core.log_problem(root, "%s", err)
        return None
    files = {}
    for path in paths:
        file = Path(root) / path
        if file.is_file():
            files[path] = hashlib.sha256(file.read_bytes()).hexdigest()
    return files


def id_of(files):
    """One hash for a set of code files, or None if there's no set."""
    if files is None:
        return None
    digest = hashlib.sha256()
    for path, contents in sorted(files.items()):
        digest.update(f"{path}\0{contents}\0".encode())
    return digest.hexdigest()


def code_id(root, config):
    """A hash of every code file's name and contents. None if Git can't list them, with the reason logged."""
    return id_of(code_files(root, config))


def short(code):
    return str(code)[:8]


# ---------- tests ----------

def command_for(test_command, names, windows=os.name == "nt"):
    """The test command with the test names on the end, ready for subprocess.

    On Windows it stays one line: Windows splits it itself, so backslashes and quoted paths with spaces
    ("C:\\Users\\Jo Ann\\...") survive. Mac-style splitting (shlex) would eat them. On a Mac: a list of words.
    """
    if windows:
        shlex.split(test_command, posix=False)   # only a check: an unclosed quote raises ValueError = "not-run"
        return " ".join([test_command, *(subprocess.list2cmdline([name]) for name in names)])
    return [*shlex.split(test_command), *names]


def run_tests(root, config, limit, names=()):
    """Run the test command, with any test names added on the end. Returns (result, why).

    Its output stays out of the log, as it can hold anything.
    Git's own variables stay out too: during a commit they would point tests that use Git at this repo.
    """
    env = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    try:
        done = subprocess.run(command_for(config["test_command"], names), cwd=root, stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=limit, env=env)
    except subprocess.TimeoutExpired:
        return "timed-out", f"stopped after {limit}s"
    except (OSError, ValueError) as err:
        return "not-run", f"failed to start: {err}"
    return ("green", "") if done.returncode == 0 else ("red", f"exit {done.returncode}")


def check_tests(root, config, log, limit):
    """Run the tests unless a finished run covers this code and this command. `log` takes level, rule and detail.

    Returns the code's id as the tests left it, so a commit doesn't read every file again. None if Git can't say.
    A run that rewrites code files cancels its own proof every time, so it says which files to exempt.
    """
    before = code_files(root, config)
    code = id_of(before)
    proof = gate_core.read_proof(root, "tests")
    finished = proof.get("command") == config["test_command"] and proof.get("result") in FINISHED
    if code is None or (finished and proof.get("code") == code):
        return code
    if not config["test_command"].strip():
        log("FLAG", "tests", "no test_command in gates.json")
        return code
    result, why = run_tests(root, config, limit)
    gate_core.save_proof(root, "tests", {"code": code, "command": config["test_command"], "result": result})
    level = "NOTED" if result == "green" else "FLAG"
    detail = f"{result}, {why}, code {short(code)}" if why else f"{result}, code {short(code)}"
    log(level, "tests", detail)
    after = code_files(root, config)  # None: Git's failure is logged, and nothing is known to have changed.
    changed = [] if after is None else sorted(path for path in before.keys() | after.keys()
                                              if before.get(path) != after.get(path))
    if changed:
        them = "it" if len(changed) == 1 else "them"
        log("FLAG", "tests", f"the run changed {', '.join(changed)}, so its proof can't match: "
                             f"add {them} to exempt in gates.json")
    return id_of(after)


def report_repeats(root, session_id):
    """Repeats add no line while a session runs, so sum them up here. A count is reported once."""
    notes = gate_core.read_notes(root, session_id)
    grown = {key: count for key, count in notes["seen"].items() if count > max(1, notes["reported"].get(key, 1))}
    for key, count in grown.items():
        gate_core.record(root, "NOTED", "repeats", f"{key}: seen {count} times this session")
    if grown:
        notes["reported"].update(grown)
        gate_core.save_notes(root, session_id, notes)


# ---------- reviewer ----------

def is_reviewer(event):
    return event.get("agent_type") in REVIEWERS


def why_left_out(root, config, path):
    """Why a new file stays out of the diff, or None if it goes in. A name is only a guess, so it's logged.

    Code always goes in, whatever its name: a reviewer must see password_reset.py most of all.
    """
    parts = Path(path.lower()).parts
    named_like_a_secret = any(gate_core.matches(part, SECRET_NAMES) for part in parts)
    if named_like_a_secret and path != config["tokens_file"] and not is_code(config, path):
        return "looks like a secret"
    file = Path(root) / path
    return "over 1 MB" if file.is_file() and file.stat().st_size > MAX_DIFF_FILE_BYTES else None


def save_reviewer_diff(root, config, session_id, code):
    """Save the diff a reviewer should get: every change, and every new file except secrets and big data.

    A deleted secret stays out too, or its old lines would show as removed ones. Step 7 doesn't hand it over yet.
    """
    try:
        fork = gate_core.fork_point(root, config)
        new = gate_core.new_files(root, config, fork)
        reasons = {path: why_left_out(root, config, path) for path in new + gate_core.deleted_files(root, config, fork)}
        left_out = {path: why for path, why in reasons.items() if why}
        diff = gate_core.branch_diff(root, config, [path for path in new if path not in left_out], left_out, fork)
    except gate_core.GitError as err:
        gate_core.finding(root, session_id, "FLAG", "reviewer-diff", f"can't save the diff: {err}")
        return
    for path, why in left_out.items():
        gate_core.finding(root, session_id, "FLAG", "reviewer-diff", f"left out {path}: {why}")
    file = Path(root) / gate_core.STATE_FOLDER / REVIEW_DIFF
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(diff, encoding="utf-8")
    gate_core.finding(root, session_id, "NOTED", "reviewer-diff",
                      f"saved, {diff.count(chr(10))} lines, code {short(code)}")


def on_reviewer_start(root, config, event):
    """Remember the code this reviewer starts on: an edit during the review must cancel its PASS."""
    session, code = event.get("session_id"), code_id(root, config)
    notes = gate_core.read_notes(root, session)
    notes["reviewing"][str(event.get("agent_id"))] = code
    gate_core.save_notes(root, session, notes)
    save_reviewer_diff(root, config, session, code)


def verdict_in(report):
    """PASS or FIX if the report's last line is exactly a verdict, else None."""
    lines = (report or "").strip().splitlines()
    return VERDICTS.get(lines[-1].strip()) if lines else None


def save_review(root, event, report):
    """Save a report's verdict against the code the reviewer started on. False if it has no verdict.

    With no record of that code it saves nothing: the code as it is now may not be what was reviewed.
    """
    verdict = verdict_in(report)
    if verdict is None:
        return False
    session, agent = event.get("session_id"), str(event.get("agent_id"))
    notes = gate_core.read_notes(root, session)
    code = notes["reviewing"].pop(agent, None)
    notes["reviewed"].append(agent)
    gate_core.save_notes(root, session, notes)
    if code is None:
        gate_core.finding(root, session, "FLAG", "reviewer-result",
                          f"{agent}: {verdict} not counted, no record of the code it started on")
        return True
    gate_core.save_proof(root, "review", {"code": code, "verdict": verdict})
    gate_core.finding(root, session, "NOTED", "reviewer-result", f"{verdict}, code {short(code)}")
    return True


def on_reviewer_handback(root, event):
    """A reviewer in the background hands its report back through a tool, before it stops."""
    agent = str(event.get("agent_id"))
    if agent not in gate_core.read_notes(root, event.get("session_id"))["reviewed"]:
        save_review(root, event, event["tool_input"].get("message"))


def on_reviewer_stop(root, event):
    """A reviewer in the foreground reports here. One that handed back only leaves closing text here."""
    session, agent = event.get("session_id"), str(event.get("agent_id"))
    if agent in gate_core.read_notes(root, session)["reviewed"]:
        return
    if not save_review(root, event, event.get("last_assistant_message")):
        gate_core.finding(root, session, "FLAG", "reviewer-result", f"{agent}: no verdict line in the report")


# ---------- your OK ----------

def typed_text(prompt):
    """The message without the reminder blocks the app can put in front of it."""
    match = LEADING_REMINDERS.match(prompt)
    return (prompt[match.end():] if match else prompt).strip()


def ok_word(prompt):
    """tested-ok, quick-fix or another-round if the whole message is exactly those words, a git-pick word if it is
    only a Git: line pick (`main, no push`, `branch, push`), else None."""
    text = typed_text(prompt)
    return OK_WORDS.get(text) or PICK_WORDS.get(re.sub(r"\s+", "", text.lower()))


def note_typed(root, config, event):
    """The transcript has no row for this message yet, so remember it and check who sent it later."""
    word = ok_word(event.get("prompt") or "")
    if word is None:
        return
    typed = {"word": word, "prompt_id": event.get("prompt_id"), "code": code_id(root, config),
             "session": event.get("session_id"), "transcript": event.get("transcript_path"), "when": time.time()}
    gate_core.save_waiting(root, [*gate_core.read_waiting(root), typed])


def transcript_rows(path):
    """The usable rows of a transcript. A bad line is skipped: the last one can be half written."""
    with open(path, encoding="utf-8", errors="replace") as file:
        for line in file:
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if isinstance(row, dict):
                yield row


def is_human(row):
    """The mark isn't documented, so any other shape of it counts as no mark."""
    origin = row.get("origin")
    return isinstance(origin, dict) and origin.get("kind") == "human"


def sender_of(root, typed):
    """'human', 'other', or None if the message's row can't be found.

    A transcript that can't be read says why, once a session: words are settled on every edit.
    """
    path, prompt_id = typed["transcript"], typed["prompt_id"]
    if prompt_id is None:
        return None
    try:
        rows = [row for row in transcript_rows(path) if row.get("promptId") == prompt_id]
    except (OSError, TypeError) as err:
        gate_core.finding(root, typed["session"], "FLAG", "transcript", f"{Path(str(path)).name} can't be read: {err}")
        return None
    if not rows:
        return None
    return "human" if any(is_human(row) for row in rows) else "other"


def settle_typed(root, typed):
    """Save a typed word if a person sent it. Returns True once it's settled, False to try again later.

    A word whose row never reaches the transcript is dropped after an hour. One saved before words had a time is too.
    """
    session, word, code = typed["session"], typed["word"], typed["code"]
    sender = sender_of(root, typed)
    if sender == "human":
        gate_core.save_proof(root, word, {"code": code, "session": session, "when": typed.get("when", 0),
                                          "prompt": typed["prompt_id"]})
        gate_core.finding(root, session, "NOTED", word, f"typed by you, saved against code {short(code)}")
    elif sender == "other":
        gate_core.finding(root, session, "FLAG", word, "not counted, the transcript doesn't mark it as typed by a person")
    elif time.time() - typed.get("when", 0) > WAIT_SECONDS:
        gate_core.finding(root, session, "FLAG", word, "dropped, its message never reached the transcript within an hour")
        return True
    else:
        gate_core.finding(root, session, "FLAG", word, "not counted yet, its message isn't in the transcript")
    return sender is not None


def settle_waiting(root):
    """Check the typed words still waiting. A commit does this too, as it can come before the turn ends."""
    typed = gate_core.read_waiting(root)
    if typed:
        gate_core.save_waiting(root, [item for item in typed if not settle_typed(root, item)])


def on_stop(root, config, event):
    session = event.get("session_id")
    settle_waiting(root)
    check_tests(root, config, partial(gate_core.finding, root, session), TEST_TIMEOUT)
    report_repeats(root, session)


# ---------- commit check ----------

def proof_is_for(root, name, code, **wanted):
    """Does a saved proof cover this code? With no code to compare, nothing does."""
    if code is None:
        return False
    proof = gate_core.read_proof(root, name)
    return proof.get("code") == code and all(proof.get(key) == value for key, value in wanted.items())


def missing_proofs(root, config, code, paths):
    missing = []
    if not proof_is_for(root, "tests", code, result="green", command=config["test_command"]):
        timed_out = proof_is_for(root, "tests", code, result="timed-out", command=config["test_command"])
        missing.append(f"tests green (they timed out at commit after {COMMIT_TEST_TIMEOUT}s: end your turn so the "
                       f"Stop check runs them with more time, then commit)" if timed_out else "tests green")
    if not proof_is_for(root, "review", code, verdict="PASS"):
        missing.append("reviewer PASS")
    on_screen = any(Path(path).suffix.lower() in gate_edit.FRONT_END_FILES for path in paths)
    if on_screen and not proof_is_for(root, "tested-ok", code):
        missing.append("your tested ok")
    return missing


def would_block(root, rule, detail):
    """A commit is its own event, so its WOULD-BLOCK lines skip the session's repeat count."""
    gate_core.record(root, gate_core.level_of("WOULD-BLOCK", rule, detail), rule, detail)


def commit_check(root):
    """Log which proofs are missing for the code in this commit. A commit is its own event, so nothing dedupes.

    It gets the proofs a turn would save at its end, because Claude usually commits before the turn ends.
    """
    config = gate_core.load_config(root)
    paths = listed_code(root, config, "diff", "--cached", "--name-only", "-z", "--relative")
    if not paths:
        return
    settle_waiting(root)
    code = check_tests(root, config, partial(gate_core.record, root), COMMIT_TEST_TIMEOUT)
    missing = missing_proofs(root, config, code, paths)
    if missing:
        would_block(root, "commit-check", f"missing: {', '.join(missing)}")
    else:
        gate_core.record(root, "NOTED", "commit-check", f"proofs complete, code {short(code)}")
    sources = [path for path in paths if gate_core.matches(path, config["source_globs"])]
    kept = listed_code(root, config, "diff", "--cached", "--name-only", "-z", "--relative", "--diff-filter=d")
    tests = [path for path in kept if gate_core.matches(path, config["test_globs"])]  # A deleted test isn't one.
    if sources and not tests:
        would_block(root, "commit-check", "source change with no test change")
    if listed_code(root, config, "ls-files", "-z", "--modified", "--others", "--exclude-standard"):
        gate_core.record(root, "FLAG", "commit-check", "unstaged code changes, and the proofs cover the whole folder")
