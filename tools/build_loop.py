"""build_loop.py - opens one `claude -p` session after another until the build is done or needs you.

Run by the build-loop front desk, in the background:

    .venv/bin/python tools/build_loop.py                 # uses ~/Desktop/build-loop/ (never inside handoffs/)
    .venv/bin/python tools/build_loop.py --loop-dir X    # a made-up loop folder, for a try

It finds its place only from its own state file (`state.md` in the loop folder). Every stop writes
`stop.md` there (why it stopped) and ends the script. Python 3.10, standard library only.
"""
import argparse
import hashlib
import json
import logging
import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent   # the work-assistant repo: its secret and real-name checks
log = logging.getLogger("build_loop")   # job_kit gives this logger its file when run as a script

MILESTONE_LINE = re.compile(r"^(\S+)\s*\|\s*(\w+)\s*\|\s*(.*?)\s*(?:\|\s*(.*?)\s*)?$")
FIELD_LINE = re.compile(r"^([A-Z][\w ]*):\s*(.*)$")


# --- 1. The state file -------------------------------------------------------------------------

@dataclass
class Milestone:
    id: str
    status: str          # open | done | waiting
    title: str
    note: str = ""       # done: the commit; waiting: why


@dataclass
class Group:
    name: str
    fields: dict = field(default_factory=dict)       # Plan, Branch, Review, Merge
    milestones: list = field(default_factory=list)


@dataclass
class State:
    title: str
    header: dict
    groups: list


def read_state(path):
    """Read state.md into a State. Lines it does not know are skipped."""
    title, header, groups = "", {}, []
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if line.startswith("## "):
            groups.append(Group(line[3:].strip()))
        elif line.startswith("# "):
            title = line[2:].strip()
        elif groups and MILESTONE_LINE.match(line):
            ident, status, name, note = MILESTONE_LINE.match(line).groups()
            groups[-1].milestones.append(Milestone(ident, status, name, note or ""))
        elif FIELD_LINE.match(line):
            key, value = FIELD_LINE.match(line).groups()
            (groups[-1].fields if groups else header)[key] = value
    return State(title, header, groups)


def one_line(text):
    """Each line break becomes a space, so a value never spills onto a new line. Other spaces stay as written.

    splitlines() breaks on the same characters read_state splits the file on.
    """
    return " ".join(str(text).splitlines())


def render_state(state):
    """The state as the text of state.md."""
    lines = [f"# {state.title}", ""]
    lines += [f"{key}: {one_line(value)}" for key, value in state.header.items()]
    for group in state.groups:
        lines += ["", f"## {group.name}"]
        lines += [f"{key}: {one_line(value)}" for key, value in group.fields.items()]
        for m in group.milestones:
            lines.append(f"{m.id} | {m.status} | {one_line(m.title)}" + (f" | {one_line(m.note)}" if m.note else ""))
    return "\n".join(lines) + "\n"


def write_state(state, path):
    """Write state.md whole: a new file first, then one rename, so a crash never leaves half a file."""
    path = Path(path)
    temp = path.with_name(path.name + ".new")
    temp.write_text(render_state(state), encoding="utf-8")
    os.replace(temp, path)


# --- 2. The next step --------------------------------------------------------------------------

@dataclass
class Step:
    kind: str                  # plan | build | review | merge | all done
    group: Group = None
    milestone: Milestone = None
    findings: str = ""         # review: the findings a fix session gets


def next_step(state):
    """What comes next, from the state file alone (agreed answer 23)."""
    for group in state.groups:
        if group.fields.get("Merge") == "done":
            continue
        if group.fields.get("Plan", "none").strip().lower() in ("", "none"):
            return Step("plan", group)
        for m in group.milestones:
            if m.status == "open":
                return Step("build", group, m)
        if group.fields.get("Review") != "done":
            return Step("review", group)
        return Step("merge", group)
    return Step("all done")


# --- 3. The session command and its result -----------------------------------------------------

# Agreed answer 9: who runs at which effort. Model: Opus 5.5 for every role (your call 2026-12-13, was Fable).
ROLES = {
    "foreman": ("opus", "high"),
    "checker": ("opus", "high"),
    "pacifier": ("opus", "high"),
    "reviewer": ("opus", "medium"),
}
# Sessions never merge or push: the script does that, after its own checks.
ALWAYS_DENIED = ["Bash(git push *)", "Bash(git merge *)"]
# The loop's own files: no session may change them (the GOAL lock, answer 29; your answers count as written).
LOCKED_FILES = ["GOAL.md", "GOAL.sha256", "state.md", "answers.md", "needs-you.md"]
LOCKED_DECISION_FILES = ["checker.md", "ruling.md", "handed.md"]   # only the script writes these
# Built-in tools per role. None = every tool. The checker only reads (the wall, answer 25).
ROLE_TOOLS = {"checker": "Read,Grep,Glob", "pacifier": "Read,Grep,Glob,Bash", "reviewer": "Read,Grep,Glob"}


def path_rule(tool, path):
    """A permission rule for one full path: `Edit(//Users/...)`.

    Two slashes = from the root of the disk. One slash means "from the project folder": a live try
    (2026-12-13) showed `Edit(/Users/.../GOAL.md)` did not protect the file at all.
    """
    return f"{tool}(/{Path(path).resolve().as_posix()})"


def session_command(role, test_command, loop_dir, resume=None, session_id=None):
    """The `claude -p` command for one session. Every flag on every call: a resume forgets them.

    The prompt is not in it: run_claude sends it on stdin, so a text that starts with "-" is never read as a flag.
    """
    model, effort = ROLES[role]
    loop_dir = Path(loop_dir)
    locked = [loop_dir / name for name in LOCKED_FILES]
    locked += [loop_dir / "decisions" / "**" / name for name in LOCKED_DECISION_FILES]
    denied = [path_rule(tool, path) for path in locked for tool in ("Edit", "Write")] + ALWAYS_DENIED
    if role == "checker":
        denied.append(path_rule("Read", loop_dir / "decisions" / "**" / "foreman.md"))
    if role == "foreman":
        allowed = [f"Bash({test_command}*)", "Bash(ruff check *)", "Bash(git add *)", "Bash(git commit *)",
                   "Bash(git cherry-pick *)", "Bash(git revert *)"]   # bring a kept milestone back (local only)
    elif role == "pacifier":
        allowed = [f"Bash({test_command}*)"]   # it may run what exists (answer 17), nothing else on the list
    else:
        allowed = []
    cmd = ["claude", "-p", "--model", model, "--effort", effort, "--permission-mode", "auto",
           "--output-format", "json",
           "--add-dir", loop_dir.resolve().as_posix()]   # the loop's folder may sit outside the repo
    if role in ROLE_TOOLS:
        cmd += ["--tools", ROLE_TOOLS[role]]
    if allowed:
        cmd += ["--allowedTools", *allowed]
    cmd += ["--disallowedTools", *denied]
    if resume:
        cmd += ["--resume", resume]
    elif session_id:
        cmd += ["--session-id", session_id]   # tried 2026-12-13: the result and a resume keep this id
    return cmd


@dataclass
class Result:
    session_id: str = ""
    is_error: bool = True
    text: str = ""
    denials: list = field(default_factory=list)   # "Tool: what it tried", one per call that got a "no"
    cost: float = 0.0
    denied: list = field(default_factory=list)    # the same calls, raw: (tool name, tool input)


def read_result(stdout):
    """Read the one JSON object `--output-format json` prints. Anything else counts as an error."""
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return Result(text=(stdout or "").strip()[:500])
    if not isinstance(data, dict):
        return Result(text=str(data)[:500])
    denials, denied = [], []
    for item in data.get("permission_denials") or []:
        tool_input = item.get("tool_input") or {}
        what = tool_input.get("command") or tool_input.get("file_path") or json.dumps(tool_input)
        denials.append(f"{item.get('tool_name', '?')}: {what}")
        denied.append((item.get("tool_name", "?"), tool_input))
    return Result(data.get("session_id", ""), bool(data.get("is_error")), str(data.get("result", "")),
                  denials, float(data.get("total_cost_usd") or 0), denied)


# --- 3b. Which "no" was a real one ----------------------------------------------------------------
# `permission_denials` lists every call that came back with a "no". In auto mode a call can come back
# once with "did not run yet ... a routine re-check": the session sends it again and it works. Only the
# session's own record shows that. Its layout is not in the Claude Code docs (read from real records,
# 2026-12-14), so anything this code cannot read counts as refused: the safe side.

def session_record(session_id, records_dir):
    """The record file Claude Code keeps for one session: <records_dir>/<a project folder>/<id>.jsonl, or None."""
    if not session_id:
        return None
    found = sorted(Path(records_dir).glob(f"*/{session_id}.jsonl"))
    return found[0] if found else None


def result_text(part):
    """A tool result's words, whether the record holds them as one text or as a list of text parts."""
    content = part.get("content")
    if isinstance(content, list):
        content = "\n".join(str(p.get("text", "")) for p in content if isinstance(p, dict))
    return content if isinstance(content, str) else ""


def record_calls(record):
    """Every tool call in a session record, in order: (tool, input, worked, who said no, the result's words).

    "Who said no" is the row's own mark (`hook` = one of our guards). A row with two results has one mark
    for both, so there it is left empty: nobody can say which result it belongs to.
    """
    uses, calls = {}, []
    with open(record, encoding="utf-8") as lines:
        for line in lines:
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue   # a half-written last line: the rows before it still count
            if not isinstance(row, dict):
                continue
            message = row.get("message")
            content = message.get("content") if isinstance(message, dict) else None
            parts = [part for part in content if isinstance(part, dict)] if isinstance(content, list) else []
            decision = row.get("permissionDecision")
            one_result = sum(part.get("type") == "tool_result" for part in parts) == 1
            source = decision.get("source") if one_result and isinstance(decision, dict) else None
            for part in parts:
                if part.get("type") == "tool_use" and isinstance(part.get("id"), str):
                    uses[part["id"]] = (part.get("name"), part.get("input"))
                elif part.get("type") == "tool_result" and isinstance(part.get("tool_use_id"), str) \
                        and part["tool_use_id"] in uses:
                    tool, tool_input = uses[part["tool_use_id"]]
                    calls.append((tool, tool_input, not part.get("is_error"), source, result_text(part)))
    return calls


def guard_reason(words):
    """The guard's own reason, one line: the first "- name: why" line of its message, else its first line."""
    lines = [line.strip() for line in words.splitlines() if line.strip()]
    named = [line[2:] for line in lines if line.startswith("- ")]
    return ((named or lines or ["a guard"])[0])[:120]


def sort_denials(result, records_dir):
    """Split a session's "no" calls into three lists of texts: refused, re-checks that worked on the repeat,
    and a "no" from one of our own guards (a hook: it tells the session what to do instead)."""
    if not result.denied:
        return [], [], []
    record = session_record(result.session_id, records_dir)
    try:
        calls = record_calls(record) if record else []
    except (OSError, UnicodeDecodeError) as error:
        log.warning("Cannot read the session record %s (%s): every refused call counts as refused", record, error)
        calls = []
    if not record:
        log.warning("No session record for %s in %s: every refused call counts as refused",
                    result.session_id or "(no id)", records_dir)
    refused, rechecks, guards = [], [], []
    for text, (tool, tool_input) in zip(result.denials, result.denied):
        same = [call for call in calls if call[:2] == (tool, tool_input)]
        noes = [call for call in same if not call[2]]
        if noes and same[-1][2]:   # it got its "no" and, the last time it was sent, ran: a re-check
            rechecks.append(text)
        elif noes and all(call[3] == "hook" for call in noes):
            guards.append(f"{guard_reason(noes[-1][4])} ({text[:80]})")
        else:
            refused.append(text)
    return refused, rechecks, guards


def guard_path(loop_dir, group):
    """Each "no" a guard gave in a group's sessions, one line each: guard-no-group-3.md."""
    return Path(loop_dir) / f"guard-no-{group_slug(group)}.md"


def note_guards(loop_dir, group, part, guards):
    """Add the guards' "no" lines of one session ("<milestone or step> | <the line>"). The report shows them.

    A note that cannot be written is logged and the run goes on: the session's work is not lost for it.
    """
    path = guard_path(loop_dir, group)
    try:
        old = path.read_text(encoding="utf-8") if path.exists() else ""
        path.write_text(old + "".join(f"{part} | {one_line(guard)}\n" for guard in guards), encoding="utf-8")
    except OSError as error:
        log.error("Could not write %s (%s). The guard lines were: %s", path, error, "; ".join(guards))


# --- 4. The retry ------------------------------------------------------------------------------

RETRY_EVERY = 30 * 60          # agreed answer 26: try again every 30 minutes,
GIVE_UP_AFTER = 6 * 60 * 60    # up to 6 hours


class LoopStop(Exception):
    """The script must stop. reason: needs you | stuck | failed | GOAL changed | all done."""

    def __init__(self, reason, detail):
        super().__init__(f"{reason}: {detail}")
        self.reason, self.detail = reason, detail


def run_session(cmd, cwd, prompt, claude, sleep, now):
    """Run one session. A session that will not start or dies is tried again later (answer 26).

    claude(cmd, cwd, prompt) -> (exit code, printed text). Tests pass a fake; the script passes run_claude.
    """
    started = now()
    while True:
        try:
            code, stdout = claude(cmd, cwd, prompt)
        except FileNotFoundError:
            log.error("The claude program was not found")
            raise LoopStop("failed", "The claude program was not found. Install Claude Code, "
                                     "check that `claude --version` works in a terminal, then start the loop again.")
        result = read_result(stdout)
        if code == 0 and not result.is_error:
            return result
        if "unknown option" in result.text:   # the same every time: waiting would not help
            log.error("claude refused the command line: %s", result.text[:200])
            raise LoopStop("failed", f"claude refused the command line: {result.text[:300]}. "
                                     "This claude version may not know a flag the script uses: "
                                     "update Claude Code or fix the flag in tools/build_loop.py.")
        log.warning("Session failed (exit %s): %s", code, result.text[:200])
        if now() - started + RETRY_EVERY > GIVE_UP_AFTER:
            raise LoopStop("failed", "Sessions kept failing for 6 hours. The last one said: "
                                     f"{result.text[:300] or '(nothing)'}. Check the network and your usage "
                                     "limit, then start the loop again.")
        log.info("Trying again in 30 minutes")
        sleep(RETRY_EVERY)


# --- 5. Git, the prompt, and what a session leaves behind ---------------------------------------

SESSION_TIMEOUT = 3 * 60 * 60   # a session still running after 3 hours counts as dead


def run_claude(cmd, cwd, prompt):
    """Start one real `claude -p` session, its prompt sent on stdin, and wait for it.

    The claude.ai connectors are off: a live try (2026-12-13) showed them load mid-session, and a role with a
    fixed tool list (no tool search) took in all 410 of their tools, about $9 a session.
    """
    env = {**os.environ, "ENABLE_CLAUDEAI_MCP_SERVERS": "false"}
    try:
        done = subprocess.run(cmd, cwd=cwd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                              timeout=SESSION_TIMEOUT, env=env)
    except subprocess.TimeoutExpired:
        log.error("Session still running after 3 hours: stopped")
        return 1, "the session ran for 3 hours and was stopped"
    if done.returncode != 0:
        log.error("claude exited with %s: %s", done.returncode, done.stderr.strip()[:300])
    return done.returncode, done.stdout or done.stderr


def git(repo, *args):
    """Run one git command in the repo. A failure stops the loop with git's own words."""
    try:
        done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8")
    except OSError as error:
        log.error("git %s could not start in %s: %s", " ".join(args), repo, error)
        raise LoopStop("failed", f"git could not run in {repo} ({error}). "
                                 "Fix `Repo:` in the state file, or install git, then start the loop again.")
    if done.returncode != 0:
        log.error("git %s failed: %s", " ".join(args), done.stderr.strip())
        raise LoopStop("failed", f"`git {' '.join(args)}` failed in {repo}: {done.stderr.strip()}. "
                                 "Fix the repo by hand (for example commit or put away open changes), "
                                 "then start the loop again.")
    return done.stdout.strip()


def switch_to(repo, branch, main_branch):
    """Put the repo on the group's branch; make it from the main branch the first time."""
    if git(repo, "branch", "--list", branch):
        git(repo, "switch", "-q", branch)
    else:
        git(repo, "switch", "-q", "-c", branch, main_branch)


def group_slug(group):
    """"Group 3: handoff" -> "group-3": the name of every file the loop keeps for a group."""
    return re.sub(r"[^a-z0-9]+", "-", group.name.split(":")[0].lower()).strip("-")


def plan_path(loop_dir, group):
    """Where a group's plan goes: plan-group-3.md for "Group 3: ..."."""
    return Path(loop_dir) / f"plan-{group_slug(group)}.md"


def look_later_path(loop_dir, group):
    """Things only you can judge by eye, one line each, written by the sessions: look-later-group-3.md."""
    return Path(loop_dir) / f"look-later-{group_slug(group)}.md"


def agent_text(texts_dir, name):
    """One agent's text (FOREMAN.md, CHECKER.md, PACIFIER.md). Missing: stop and say where it goes."""
    text_file = Path(texts_dir) / name
    try:
        return text_file.read_text(encoding="utf-8").rstrip()
    except OSError as error:
        log.error("Cannot read %s: %s", text_file, error)
        raise LoopStop("failed", f"Cannot read the agent text {text_file} ({error}). "
                                 f"Put {name} there, or fix `Texts:` in the state file.")


def step_part(step):
    """"plan", "m10", or "fix1": the step's part of a questions folder name."""
    if step.kind == "review":
        return f"fix{step.group.fields.get('Fix rounds', '1')}"
    return "plan" if step.milestone is None else "m" + re.sub(r"[^A-Za-z0-9]+", "-", step.milestone.id)


def question_folder(loop_dir, step, session_id):
    """One foreman session's own questions folder: decisions/group-3-m10-1a2b3c4d.

    Named by the script from the step and the session id, so a new session never meets an old
    session's `d1`, and your answer to one `d1` is never read as the answer to another.
    """
    return Path(loop_dir) / "decisions" / f"{group_slug(step.group)}-{step_part(step)}-{session_id[:8]}"


def make_prompt(texts_dir, step, loop_dir, state_path, folder):
    """The foreman's text, then the one step this session does."""
    loop_dir = Path(loop_dir)
    mark = step.milestone.id if step.milestone else "<milestone>"
    lines = [agent_text(texts_dir, "FOREMAN.md"), "", "## Your step", f"Group: {step.group.name}",
             f"Branch: {step.group.fields.get('Branch', '')}", f"State file (read only): {state_path.as_posix()}",
             f"GOAL page (read only): {(loop_dir / 'GOAL.md').as_posix()}",
             f"Your answers so far (read only): {(loop_dir / 'answers.md').as_posix()}",
             f"Your questions folder: {Path(folder).as_posix()}",
             "A question you cannot settle from the pages: write <folder>/<id>/question.md and foreman.md, "
             "then end the session.",
             f"Something only he can judge by eye: add one line to {look_later_path(loop_dir, step.group).as_posix()}"
             f" and start it with `- {mark}:` (the milestone it belongs to).",
             f"A live try folder goes in /tmp/m{mark}try-<anything> (the loop removes its memory folder after)."]
    if step.kind == "plan":
        lines.append(f"Plan this group. Write the plan to {plan_path(loop_dir, step.group).as_posix()}")
    elif step.kind == "review":
        lines += [f"Group plan: {step.group.fields.get('Plan', '')}",
                  "Fix these review findings, test first, then commit. The findings, word for word:", "",
                  step.findings]
    else:
        lines += [f"Group plan: {step.group.fields.get('Plan', '')}",
                  f"Build milestone {step.milestone.id} {step.milestone.title}, then commit it."]
        if step.milestone.note:
            lines.append(f"Note: {step.milestone.note}")
    return "\n".join(lines) + "\n"


# --- 6. The GOAL lock (answer 29) --------------------------------------------------------------

def fingerprint(path):
    """The page's sha256: any change to it, even one letter, gives a different value."""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def lock_goal(loop_dir):
    """Save GOAL.md's fingerprint in GOAL.sha256. Run once, after your yes on the page (--lock-goal)."""
    loop_dir = Path(loop_dir)
    (loop_dir / "GOAL.sha256").write_text(fingerprint(loop_dir / "GOAL.md") + "\n", encoding="utf-8")


class GoalLock:
    """Holds the locked page in memory, so a changed page can be put back word for word."""

    def __init__(self, loop_dir):
        self.page = Path(loop_dir) / "GOAL.md"
        saved = Path(loop_dir) / "GOAL.sha256"
        lock_line = (f"Read the page, then lock it: `.venv/bin/python tools/build_loop.py --lock-goal "
                     f"--loop-dir {Path(loop_dir).as_posix()}`, and start the loop again.")
        if not self.page.exists() or not saved.exists():
            raise LoopStop("failed", f"The GOAL page is not locked ({self.page} or {saved} is missing). {lock_line}")
        self.content = self.page.read_bytes()
        if hashlib.sha256(self.content).hexdigest() != saved.read_text(encoding="utf-8").strip():
            raise LoopStop("GOAL changed", f"{self.page} is not the page that was locked. If you changed it "
                                           f"yourself: {lock_line} If not, put your page back first.")

    def check(self, who):
        """After every session: changed or deleted = put back, then stop."""
        try:
            if self.page.read_bytes() == self.content:
                return
        except OSError as error:
            log.error("GOAL.md could not be read after the %s session: %s", who, error)
        try:
            self.page.parent.mkdir(parents=True, exist_ok=True)
            self.page.write_bytes(self.content)
        except OSError as error:
            log.error("Could not put GOAL.md back: %s", error)
            raise LoopStop("GOAL changed", f"The {who} session changed or deleted the GOAL page, and it could not "
                                           f"be put back ({error}). Put your locked page back at {self.page} "
                                           "by hand, then start the loop again.")
        log.error("The %s session changed GOAL.md: put back", who)
        raise LoopStop("GOAL changed", f"The {who} session changed the GOAL page. It was put back as you locked it. "
                                       "Look at the log to see what that session did, then start the loop again.")


# --- 7. The judgment round (answers 15 to 18, 25) ----------------------------------------------

RULINGS = ("written", "test", "ask")
MAX_ROUNDS = 5   # one session asking again after 5 rounds of rulings = stuck


def sections(text):
    """Split a text by its `## <id>` headings: {id: the lines under it}. Text before the first heading is dropped."""
    found, current = {}, None
    for line in text.splitlines():
        if line.startswith("## "):
            current = line[3:].strip()
            found[current] = []
        elif current is not None:
            found[current].append(line)
    return {key: "\n".join(lines).strip() for key, lines in found.items()}


def answer_key(d):
    """A question's name in needs-you.md and answers.md: <session folder>/<id>, never the bare id."""
    return f"{d.parent.name}/{d.name}"


def read_answers(loop_dir):
    """Your phone answers, by answer_key. answers.md is added to by the front desk only."""
    path = Path(loop_dir) / "answers.md"
    return sections(path.read_text(encoding="utf-8")) if path.exists() else {}


def open_decisions(folder):
    """This session's questions it has not yet been handed a ruling for, oldest name first."""
    folder = Path(folder)
    if not folder.is_dir():
        return []
    found = []
    for d in sorted(p for p in folder.iterdir() if p.is_dir() and not (p / "handed.md").exists()):
        for name in ("question.md", "foreman.md"):
            if not (d / name).exists():
                raise LoopStop("stuck", f"The question {d.name} has no {name}. The foreman must write both "
                                        f"question.md and foreman.md in {d}. Fix or remove that folder, "
                                        "then start the loop again.")
        found.append(d)
    return found


def first_word(text):
    words = text.split()
    return words[0].lower() if words else ""


def write_replies(folder_by_id, reply, file_name, who):
    """Save one agent's reply, one section per question. A question it skipped = stuck."""
    parts = sections(reply)
    for ident, folder in folder_by_id.items():
        if not parts.get(ident):
            raise LoopStop("stuck", f"The {who} gave no answer under `## {ident}`. It said: {reply[:300]}")
        if who == "pacifier" and first_word(parts[ident]) not in RULINGS:
            raise LoopStop("stuck", f"The pacifier's ruling on {ident} does not start with written, test or ask. "
                                    f"It said: {parts[ident][:300]}")
        (folder / file_name).write_text(parts[ident] + "\n", encoding="utf-8")


def judge(decisions, ctx):
    """Checker, then pacifier, for every question still missing their answer. Returns the questions that need you."""
    loop_dir, texts = ctx["loop_dir"], ctx["texts"]
    goal = (loop_dir / "GOAL.md").as_posix()
    answers = (loop_dir / "answers.md").as_posix()
    need = {d.name: d for d in decisions if not (d / "checker.md").exists()}
    if need:   # the wall: the prompt names only the question files, the command denies every foreman.md
        lines = [agent_text(texts, "CHECKER.md"), "", "## Your questions",
                 f"GOAL page: {goal}", f"His answers so far: {answers}"]
        lines += [f"- {ident}: {(d / 'question.md').as_posix()}" for ident, d in need.items()]
        lines.append("Answer each one under its own heading: `## <id>`.")
        result = ctx["session"]("checker", "\n".join(lines) + "\n", None)
        write_replies(need, result.text, "checker.md", "checker")
    need = {d.name: d for d in decisions if not (d / "ruling.md").exists()}
    if need:
        lines = [agent_text(texts, "PACIFIER.md"), "", "## Your questions",
                 f"GOAL page: {goal}", f"His answers so far: {answers}"]
        for ident, d in need.items():
            lines.append(f"- {ident}: " + ", ".join((d / n).as_posix() for n in ("question.md", "foreman.md",
                                                                                 "checker.md")))
        lines.append("Rule on each one under its own heading: `## <id>`. The first word is written, test or ask.")
        result = ctx["session"]("pacifier", "\n".join(lines) + "\n", None)
        write_replies(need, result.text, "ruling.md", "pacifier")
    known = read_answers(loop_dir)
    return [d for d in decisions
            if first_word((d / "ruling.md").read_text(encoding="utf-8")) == "ask" and not known.get(answer_key(d))]


def write_needs_you(loop_dir, asks):
    """needs-you.md: the pacifier's questions, without the word ask. The front desk sends them to your phone."""
    parts = ["# Questions for you", ""]
    for d in asks:
        ruling = (d / "ruling.md").read_text(encoding="utf-8").strip()
        parts += [f"## {answer_key(d)}", ruling.split(None, 1)[1] if len(ruling.split(None, 1)) > 1 else "", ""]
    (Path(loop_dir) / "needs-you.md").write_text("\n".join(parts), encoding="utf-8")


def rulings_prompt(decisions, loop_dir):
    """What the resumed foreman is told: each ruling, and your answer where you gave one."""
    known = read_answers(loop_dir)
    lines = ["The rulings on your questions are below. Follow them and go on with your step.", ""]
    for d in decisions:
        lines += [f"## {d.name}", "Ruling: " + (d / "ruling.md").read_text(encoding="utf-8").strip()]
        if known.get(answer_key(d)):
            lines.append("His answer: " + known[answer_key(d)])
        lines.append("")
    return "\n".join(lines)


def settle(step, state, state_path, result, ctx):
    """While the foreman's session left questions: judge them, then resume that same session with the rulings."""
    group, loop_dir, folder = step.group, ctx["loop_dir"], ctx["folder"]
    for round_no in range(MAX_ROUNDS + 1):
        decisions = open_decisions(folder)
        if not decisions:
            group.fields.pop("Session", None)
            (loop_dir / "needs-you.md").unlink(missing_ok=True)
            return result
        if round_no == MAX_ROUNDS:
            break
        group.fields["Session"] = ctx["session_id"]   # saved, so a restart resumes the same session
        if ctx["denials"]:                            # and its refused calls, so they are not forgotten
            group.fields["Refused"] = "; ".join(ctx["denials"])
        save(state, state_path)
        asks = judge(decisions, ctx)
        if asks:
            write_needs_you(loop_dir, asks)
            raise LoopStop("needs you", f"{len(asks)} question(s) for you in {loop_dir / 'needs-you.md'}. "
                                        "Add each answer under the same `## <folder>/<id>` heading in "
                                        f"{loop_dir / 'answers.md'}, then start the loop again.")
        result = ctx["session"]("foreman", rulings_prompt(decisions, loop_dir), group.fields["Session"])
        for d in decisions:
            (d / "handed.md").write_text(f"Handed to session {group.fields['Session']}\n", encoding="utf-8")
    raise LoopStop("stuck", f"The foreman kept asking new questions after {MAX_ROUNDS} rounds of rulings "
                            f"in {group.name}. Look at {folder}, then start the loop again.")


# --- 8. The run --------------------------------------------------------------------------------

def write_stop(loop_dir, reason, detail):
    """stop.md: why the script stopped. The front desk reads it when the script ends."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    text = f"# The build loop stopped\n\nReason: {reason}\nWhen: {stamp}\n\n{detail}\n"
    try:
        (Path(loop_dir) / "stop.md").write_text(text, encoding="utf-8")
    except OSError as error:
        log.error("Could not write stop.md (%s). Reason was %s: %s", error, reason, detail)


def write_file(path, text):
    """Write one of the loop's own files. A locked or missing place stops the loop and says what to do."""
    try:
        Path(path).write_text(text, encoding="utf-8")
    except OSError as error:
        log.error("Could not write %s: %s", path, error)
        raise LoopStop("failed", f"Could not write {path} ({error}). Close any program that has it open, "
                                 "check the folder exists, then start the loop again.")


def save(state, path):
    try:
        write_state(state, path)
    except OSError as error:
        log.error("Could not save %s: %s", path, error)
        raise LoopStop("failed", f"Could not save the state file {path} ({error}). "
                                 "Close any program that has it open, then start the loop again.")


def needed(fields, key, where):
    """A line the state file must have. Missing or empty: stop and say what to add."""
    value = fields.get(key, "").strip()
    if not value:
        raise LoopStop("failed", f"Add `{key}:` to {where} in the state file, then start the loop again.")
    return value


class Run:
    """What every step needs: the repo, the test command, the texts, and one way to open a session."""

    def __init__(self, state, state_path, loop_dir, claude, sleep, now, lock, records_dir):
        header = state.header
        self.state, self.state_path, self.loop_dir = state, Path(state_path), Path(loop_dir)
        self.claude, self.sleep, self.now, self.lock = claude, sleep, now, lock
        self.repo = Path(needed(header, "Repo", "the top")).expanduser()
        self.test_command = needed(header, "Test command", "the top")
        self.texts = Path(needed(header, "Texts", "the top")).expanduser()
        self.main_branch = header.get("Main branch", "main").strip() or "main"
        if not self.repo.is_dir():
            raise LoopStop("failed", f"The repo folder {self.repo} does not exist. "
                                     "Fix `Repo:` in the state file, then start the loop again.")
        self.records_dir = records_dir
        self.denials = []
        self.group, self.part = None, ""   # the foreman's step: where a guard's "no" is noted

    def session(self, role, prompt, resume, session_id=None):
        """One session of any role, then the GOAL check. The foreman's refused calls are kept for the milestone."""
        cmd = session_command(role, self.test_command, self.loop_dir, resume, session_id)
        result = run_session(cmd, self.repo, prompt, self.claude, self.sleep, self.now)
        log.info("%s session %s ended, cost $%.2f", role, result.session_id, result.cost)
        refused, rechecks, guards = sort_denials(result, self.records_dir)
        if rechecks:
            log.info("%s session: re-check, worked on the repeat: %s", role, "; ".join(rechecks))
        if guards:
            log.info('%s session: guard "no": %s', role, "; ".join(guards))
        if refused:
            log.warning("%s session was refused: %s", role, "; ".join(refused))
        if role == "foreman":
            self.denials.extend(refused)
            if guards and self.group:
                note_guards(self.loop_dir, self.group, self.part, guards)
        self.lock.check(role)
        return result

    def save(self):
        save(self.state, self.state_path)


def run_foreman(step, run):
    """A foreman session for one step, its questions settled. Returns (result, the commit before it)."""
    fields = step.group.fields
    switch_to(run.repo, needed(fields, "Branch", step.group.name), run.main_branch)
    refused_before = fields.get("Refused", "").strip()
    run.denials = [refused_before] if refused_before else []
    run.group, run.part = step.group, step.milestone.id if step.milestone else step_part(step)
    waiting = fields.get("Session", "").strip()   # a session that waits for rulings or your answer
    session_id = waiting or str(uuid.uuid4())
    folder = question_folder(run.loop_dir, step, session_id)
    ctx = {"loop_dir": run.loop_dir, "texts": run.texts, "session": run.session, "session_id": session_id,
           "folder": folder, "denials": run.denials}
    try:
        if waiting:
            before = fields.get("Start commit") or git(run.repo, "rev-parse", "HEAD")
            result = settle(step, run.state, run.state_path, Result(waiting, False), ctx)
        else:
            before = git(run.repo, "rev-parse", "HEAD")
            fields["Start commit"] = before
            prompt = make_prompt(run.texts, step, run.loop_dir, run.state_path, folder)
            result = settle(step, run.state, run.state_path, run.session("foreman", prompt, None, session_id), ctx)
    except LoopStop as stop:
        if stop.reason == "GOAL changed":   # never resume the session that changed the page
            for key in ("Session", "Refused", "Start commit"):
                fields.pop(key, None)
            if step.milestone:
                step.milestone.status, step.milestone.note = "waiting", "the session changed the GOAL page (put back)"
            run.save()
        raise
    for key in ("Start commit", "Refused"):
        fields.pop(key, None)
    return result, before


BRING_IN = re.compile(r"^bring in (waiting/\S+)$")


def bring_in_note(repo, main_branch, milestone, group_branch=None):
    """A reopened milestone's note "bring in <branch>" gets the one git command that brings its work back.

    Its work is in git's history, taken out by the loop's "Put milestone N aside" commit: undo that commit.
    The kept branch can't be picked from the main branch: it also holds the group's earlier milestones.
    No such commit (work kept by hand): pick the branch's commits the main branch does not have.
    """
    found = BRING_IN.match(milestone.note)
    if not found:
        return milestone.note
    branch = found.group(1)
    if not git(repo, "branch", "--list", branch):
        raise LoopStop("stuck", f"Milestone {milestone.id} should bring in {branch}, but that branch is gone. "
                                "Take the note off its line in the state file (it is then built from the plan), "
                                "then start the loop again.")
    subject = f"Put milestone {milestone.id} aside (waiting), kept on {branch}"
    aside = [line.split(" ", 1)[0] for line in git(repo, "log", "--all", "--format=%h %s").splitlines()
             if line.split(" ", 1)[-1] == subject]
    # Leftovers only from commits the main and group branches lack: a copy already brought back by an earlier
    # reopen sits on the group branch and comes back with the revert.
    held = [main_branch] + ([group_branch] if group_branch and git(repo, "branch", "--list", group_branch) else [])
    left = [line.split(" ", 1)[0] for line in
            git(repo, "log", "--reverse", "--format=%h %s", branch, "--not", *held).splitlines()
            if line.split(" ", 1)[-1].startswith(f"Leftovers of milestone {milestone.id}:")]
    if aside:
        then = f", then git cherry-pick {' '.join(left)}" if left else ""
        return f"bring in {branch}: git revert {aside[0]}{then}"
    if left:   # only leftovers kept: the branch also holds the group's earlier milestones, pick these alone
        return f"bring in {branch}: git cherry-pick {' '.join(left)}"
    picks = git(repo, "rev-list", "--reverse", "--abbrev-commit", f"{main_branch}..{branch}").split()
    if not picks:
        raise LoopStop("stuck", f"Milestone {milestone.id} should bring in {branch}, but that branch has no "
                                f"work the main branch lacks, and no \"Put milestone {milestone.id} aside\" commit "
                                "was found. Take the note off its line in the state file, then start the loop again.")
    return f"bring in {branch}: git cherry-pick {' '.join(picks)}"


def do_step(step, run):
    """One plan or build step: the session, its questions, and what it left behind."""
    if step.milestone:
        step.milestone.note = bring_in_note(run.repo, run.main_branch, step.milestone,
                                            step.group.fields.get("Branch"))
    tries_before = try_folders(run.records_dir)
    try:
        result, before = run_foreman(step, run)
    finally:   # also when the session stops the loop (a question for him): a resume can't tell it is new
        remove_new_try_folders(run.records_dir, tries_before)
    if step.kind == "plan":
        plan = plan_path(run.loop_dir, step.group)
        if not plan.exists():
            raise LoopStop("stuck", f"The plan session for {step.group.name} wrote no plan at {plan}. "
                                    f"It said: {result.text[:300]}")
        step.group.fields["Plan"] = plan.as_posix()
        return
    milestone = step.milestone
    if run.denials:
        milestone.status, milestone.note = "waiting", "refused: " + "; ".join(run.denials)
    elif git(run.repo, "rev-parse", "HEAD") != before:
        milestone.status, milestone.note = "done", git(run.repo, "log", "-1", "--format=%h %s")
    else:
        milestone.status, milestone.note = "waiting", "the session made no commit"
    branch = step.group.fields["Branch"]
    left = leftovers(run.repo)
    if milestone.status == "waiting":
        committed = git(run.repo, "rev-parse", "HEAD") != before
        if committed or left:
            name = waiting_name(run.repo, step)
            if left:
                keep_leftovers(run.repo, branch, name, milestone)
            if committed:
                put_aside(run.repo, step, before, name)
            milestone.note += f" (its work is kept on {name})"
    elif left:
        name = waiting_name(run.repo, step, "-leftovers")
        keep_leftovers(run.repo, branch, name, milestone)
        files = "1 file" if len(left) == 1 else f"{len(left)} files"
        milestone.note += f" ({files} left uncommitted, kept on {name})"
    log.info("Milestone %s: %s (%s)", milestone.id, milestone.status, milestone.note)


TRY_FOLDER = re.compile(r"-tmp-m[0-9]+[a-z]?try-")   # /tmp/m26try-x -> memory folder -private-tmp-m26try-x


def try_folders(records_dir):
    """The memory folders of live tries (`/tmp/m<milestone>try-...`) in the records folder now."""
    if not records_dir or not Path(records_dir).is_dir():
        return set()
    return {p.name for p in Path(records_dir).iterdir() if p.is_dir() and TRY_FOLDER.search(p.name)}


def remove_new_try_folders(records_dir, before):
    """Remove the try memory folders a session made. Older ones, and any other folder, are left alone.

    A folder that can't be removed is one warning in the log: the loop goes on.
    """
    for name in sorted(try_folders(records_dir) - before):
        try:
            shutil.rmtree(Path(records_dir) / name)
            log.info("Removed the try memory folder %s", name)
        except OSError as error:
            log.warning("Could not remove the try memory folder %s: %s. Remove it by hand.", name, error)


def leftovers(repo):
    """Files a session changed but never committed (staged or not, new or not). Ignored files don't count."""
    return [line for line in git(repo, "status", "--porcelain").splitlines() if line.strip()]


def waiting_name(repo, step, end=""):
    """A free branch name for a milestone's kept work: waiting/group-3-m10, else ...-m10-2, -3 and on."""
    stem = f"waiting/{group_slug(step.group)}-m{step.milestone.id}{end}"
    name, n = stem, 2
    while git(repo, "branch", "--list", name):
        name, n = f"{stem}-{n}", n + 1
    return name


def keep_leftovers(repo, group_branch, name, milestone):
    """A session's uncommitted files: one commit on a new branch `name`, then back to the group's branch.

    Switching back takes them off the working folder, so the next session (and the merge) never carries them.
    """
    git(repo, "switch", "-q", "-c", name)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", f"Leftovers of milestone {milestone.id}: files its session never committed")
    git(repo, "switch", "-q", group_branch)
    log.warning("Milestone %s left uncommitted files; kept on %s", milestone.id, name)


def put_aside(repo, step, before, name=None):
    """A waiting milestone's commits: kept on their own branch, then undone on the group's branch.

    Nothing is deleted: `git revert` adds one commit that takes the work out, so the merge carries
    only finished milestones (agreed: a waiting milestone holds back only what builds on it).
    `name` already made (it holds the session's leftovers too): used as it is.
    """
    if name is None:
        name = waiting_name(repo, step)
    if not git(repo, "branch", "--list", name):
        git(repo, "branch", name)
    git(repo, "revert", "--no-edit", "--no-commit", f"{before}..HEAD")
    git(repo, "commit", "-q", "-m", f"Put milestone {step.milestone.id} aside (waiting), kept on {name}")
    log.info("Milestone %s put aside on %s", step.milestone.id, name)
    return name


KEPT_ON = re.compile(r"kept on (waiting/\S+?)\)?$")
REOPENED_GROUP_FIELDS = ("Review", "Merge", "Fix rounds", "Fix base")


def reopen(state):
    """Every waiting milestone becomes open again; its group's review and merge are open again too.

    A milestone whose work was kept on a `waiting/` branch gets the note "bring in <branch>": the build
    session brings that work in instead of building it again. Returns one line per milestone reopened.
    """
    reopened = []
    for group in state.groups:
        waiting = [m for m in group.milestones if m.status == "waiting"]
        for m in waiting:
            kept = KEPT_ON.search(m.note)
            m.status, m.note = "open", f"bring in {kept.group(1)}" if kept else ""
            reopened.append(f"{group.name}: {m.id} {m.title}" + (f" ({m.note})" if m.note else ""))
        if waiting:
            for key in REOPENED_GROUP_FIELDS:
                group.fields.pop(key, None)
    return reopened


def reopen_command(loop_dir):
    """--reopen: send every waiting milestone again (after his yes). Says what it did in the log."""
    state_path = Path(loop_dir) / "state.md"
    if not state_path.exists():
        log.error("There is no state file at %s. Write the state file first, then run --reopen again.", state_path)
        return
    state = read_state(state_path)
    reopened = reopen(state)
    if not reopened:
        log.info("Nothing is waiting in %s: nothing changed.", state_path)
        return
    try:
        write_state(state, state_path)
    except OSError as error:
        log.error("Could not save the state file %s (%s). Close any program that has it open, "
                  "then run --reopen again. Nothing was changed.", state_path, error)
        return
    for line in reopened:
        log.info("Reopened: %s", line)


AFTER = re.compile(r"\(after ([^)]*)\)\s*$")


def hold_back(state):
    """An open milestone whose title ends "(after 10)" waits while milestone 10 waits. True when one changed."""
    changed = False
    for group in state.groups:
        status = {m.id: m.status for m in group.milestones}
        for m in group.milestones:
            found = AFTER.search(m.title)
            if m.status != "open" or not found:
                continue
            blocked = [i.strip() for i in found.group(1).split(",") if status.get(i.strip()) == "waiting"]
            if blocked:
                m.status, m.note = "waiting", f"held back: builds on {', '.join(blocked)}"
                status[m.id] = "waiting"
                changed = True
    return changed


# --- 9. The review (Fable/Opus reviewer session, the user's 2 fix rounds) -----------------------

MAX_FIX_ROUNDS = 2   # ~/.claude/rules/code-work.md: findings left after 2 rounds = ask him
VERDICT = re.compile(r"^VERDICT:\s*(PASS|FIX)\s*$")


def reviewer_text(state):
    """The reviewer's instructions: the global code-reviewer.md, without its frontmatter."""
    path = Path(state.header.get("Reviewer text", "").strip() or "~/.claude/agents/code-reviewer.md").expanduser()
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        log.error("Cannot read the reviewer text %s: %s", path, error)
        raise LoopStop("failed", f"Cannot read the reviewer text {path} ({error}). Put it there, or set "
                                 "`Reviewer text:` at the top of the state file, then start the loop again.")
    if text.startswith("---"):
        text = text.split("---", 2)[2] if text.count("---") >= 2 else text
    return text.strip()


def do_review(step, run):
    """Review the group's diff. PASS = review done. FIX = a fix session, then only the repairs are checked again."""
    group, fields = step.group, step.group.fields
    branch = needed(fields, "Branch", group.name)
    switch_to(run.repo, branch, run.main_branch)
    rounds = int(fields.get("Fix rounds", "0") or 0)
    slug = group_slug(group)
    if fields.get("Session", "").strip():   # a fix session stopped for rulings or your answer: finish it first
        finish_fix(group, run, earlier_findings(run, slug, rounds))
        return
    base = fields.get("Fix base") if rounds else git(run.repo, "merge-base", run.main_branch, "HEAD")
    diff = git(run.repo, "diff", base, "HEAD")
    if not diff and not rounds:
        fields["Review"] = "done"
        return
    diff_file = run.loop_dir / f"review-{slug}-{rounds}.patch"
    write_file(diff_file, diff + "\n")
    lines = [reviewer_text(run.state), "", "## Your task", f"Diff: {diff_file.as_posix()}",
             f"Plan: {fields.get('Plan', '')}", f"Repo: {run.repo.as_posix()}"]
    if rounds:
        lines += ["", "This is a repair check. The findings these repairs answer, word for word:", "",
                  earlier_findings(run, slug, rounds)]
    result = run.session("reviewer", "\n".join(lines) + "\n", None)
    last = [line.strip() for line in result.text.splitlines() if line.strip()][-1:] or [""]
    verdict = VERDICT.match(last[0])
    if not verdict:
        raise LoopStop("stuck", f"The reviewer's answer for {group.name} has no VERDICT line at the end. "
                                f"It said: {result.text[:300]}")
    if verdict.group(1) == "PASS":
        fields["Review"] = "done"
        fields.pop("Fix rounds", None)
        fields.pop("Fix base", None)
        log.info("Review of %s: PASS", group.name)
        return
    findings = run.loop_dir / f"review-{slug}-{rounds}.md"
    write_file(findings, result.text.strip() + "\n")
    if rounds >= MAX_FIX_ROUNDS:
        raise LoopStop("stuck", f"Review findings remain in {group.name} after 2 fix rounds. "
                                f"They are in {findings}. Read them, then tell the loop what to do.")
    fields["Fix rounds"] = str(rounds + 1)
    fields["Fix base"] = git(run.repo, "rev-parse", "HEAD")
    run.save()
    finish_fix(group, run, result.text.strip())


def earlier_findings(run, slug, rounds):
    """The findings the latest fix round answers: review-group-3-<rounds - 1>.md."""
    path = run.loop_dir / f"review-{slug}-{rounds - 1}.md"
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError as error:
        log.error("Cannot read the earlier findings %s: %s", path, error)
        raise LoopStop("stuck", f"The review findings file {path} is missing ({error}). Put it back, or take "
                                "the `Fix rounds:` and `Fix base:` lines out of the group in the state file, "
                                "then start the loop again.")


def finish_fix(group, run, findings):
    """Run (or resume) the fix session for the latest findings. It must commit, and nothing may be refused."""
    fix = Step("review", group, findings=findings)
    _, before = run_foreman(fix, run)
    if run.denials:
        raise LoopStop("stuck", f"The fix session for {group.name} was refused: {'; '.join(run.denials)}. "
                                "Look at the log, then start the loop again.")
    if git(run.repo, "rev-parse", "HEAD") == before:
        raise LoopStop("stuck", f"The fix session for {group.name} made no commit. The findings were:\n"
                                f"{findings[:500]}")


# --- 10. The merge checks, the merge, the report (answer 11) ------------------------------------

DIFF_FILE = re.compile(r'^diff --git "?a/.*? "?b/(.*?)"?$')


def added_lines(history):
    """The added lines of a `git log -p`, in two lists: files outside `tests/`, and files inside it."""
    added, in_tests, path = [], [], ""
    for line in history.splitlines():
        found = DIFF_FILE.match(line)
        if found:
            path = found.group(1)
        elif line.startswith("+") and not line.startswith("+++"):
            (in_tests if path.startswith("tests/") else added).append(line[1:])
    return added, in_tests


def leak_problems(run, base, branch, settings):
    """Logins or real work names in the diff, as plain sentences. Never the secret itself."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import second_brain                       # noqa: E402 - the repo's own checks, loaded only here
    from tests import test_public_repo        # noqa: E402

    problems = []
    # Every commit, not only the end result: the merge publishes the whole history of the branch.
    history = git(run.repo, "log", "-p", "--format=", f"{base}..{branch}")
    added, in_tests = added_lines(history)
    # A made-up password in a test is normal (group 4 stopped on one); a token or a key shape is not.
    kind = second_brain.find_secret("\n".join(added)) or next(
        (kind for kind, shape in second_brain.SECRETS
         if kind != "a password" and shape.search("\n".join(in_tests))), "")
    added = "\n".join(added + in_tests)
    if kind:
        problems.append(f"A commit on {branch} holds what looks like {kind}, even if a later commit took it out. "
                        f"Find it with `git log -p {base[:7]}..{branch}`. Clean the history by hand (the loop "
                        "never rewrites it), and keep logins in environment variables only.")
    names = test_public_repo.real_names(settings)
    if not names:
        problems.append(f"The work terms could not be checked: no project folders are reachable from {settings}. "
                        "Check `Settings:` in the state file (and the VPN).")
    else:
        # -z: paths come through as they are, split on NUL (spaces and accents kept; plain output codes accents)
        listed = git(run.repo, "log", "-z", "--name-only", "--format=", f"{base}..{branch}").split("\0")
        touched = sorted({path.strip("\n") for path in listed if path.strip()})
        found = test_public_repo.hits(names, touched, run.repo)
        with tempfile.TemporaryDirectory() as folder:   # the added lines of every commit, as one text file
            (Path(folder) / "added-lines").write_text(added, encoding="utf-8")
            for name in test_public_repo.hits(names, ["added-lines"], folder):
                found.setdefault(name, []).append(f"a commit on {branch}")
        for name, files in sorted(found.items()):
            problems.append(f"The real folder name {name!r} is in {', '.join(files)}. Replace it with a made-up "
                            "name (in every commit: the merge publishes them all).")
    return problems


def split_command(command, windows=None):
    """The test command as a list. On Windows a backslash is part of a path, not an escape.

    shlex's Windows mode keeps the quote marks ("C:\\Program Files\\...", --x="a b", 'a or b'), so the program
    or its arguments come out wrong. Instead: the normal quote rules, with the backslash as a plain letter.
    """
    windows = os.name == "nt" if windows is None else windows
    if not windows:
        return shlex.split(command)
    lexer = shlex.shlex(command, posix=True)
    lexer.whitespace_split = True
    lexer.escape = ""          # a backslash is part of a path, never an escape
    lexer.commenters = ""      # a # is a plain letter, as in shlex.split
    return list(lexer)


def test_problem(run):
    """The test command, run by the script. A red run is a sentence; green is ""."""
    try:
        done = subprocess.run(split_command(run.test_command), cwd=run.repo, capture_output=True, text=True,
                              encoding="utf-8", timeout=60 * 60)
    except (OSError, subprocess.TimeoutExpired, ValueError) as error:   # ValueError: an unclosed quote
        log.error("The tests could not run: %s", error)
        return f"The tests could not run ({error}). Check `Test command:` in the state file."
    if done.returncode != 0:
        tail = "\n".join((done.stdout + done.stderr).strip().splitlines()[-5:])
        log.error("Tests red (exit %s): %s", done.returncode, tail)
        return f"The tests are red (exit {done.returncode}). The last lines:\n{tail}"
    return ""


def do_merge(step, run):
    """The three checks, then merge, push and branch delete as separate commands. Any problem = no merge."""
    group, fields = step.group, step.group.fields
    branch = needed(fields, "Branch", group.name)
    switch_to(run.repo, branch, run.main_branch)
    base = git(run.repo, "merge-base", run.main_branch, branch)
    settings = Path(run.state.header.get("Settings", "").strip() or ROOT / "settings.ini").expanduser()
    red = test_problem(run)
    problems = [red] if red else []
    if fields.get("Review") != "done":
        problems.append("The review is not done.")
    problems += leak_problems(run, base, branch, settings)
    if problems:
        raise LoopStop("stuck", f"{group.name} was not merged:\n- " + "\n- ".join(problems))
    remote = run.state.header.get("Remote", "").strip() or "origin"
    git(run.repo, "switch", "-q", run.main_branch)
    try:
        git(run.repo, "merge", "-q", "--no-ff", "-m", f"Merge {branch}: {group.name}", branch)
    except LoopStop as stop:   # a clash: leave the repo as it was, not half merged
        started = subprocess.run(["git", "rev-parse", "-q", "--verify", "MERGE_HEAD"], cwd=run.repo,
                                 capture_output=True, text=True, encoding="utf-8").returncode == 0
        if not started:        # git refused before it began: nothing to undo, git's own words say why
            raise
        undo = subprocess.run(["git", "merge", "--abort"], cwd=run.repo, capture_output=True, text=True,
                              encoding="utf-8")
        if undo.returncode != 0:
            log.error("git merge --abort failed, the repo may be half merged: %s", undo.stderr.strip())
            raise LoopStop("failed", f"{stop.detail} Then `git merge --abort` failed too ({undo.stderr.strip()}): "
                                     f"the repo {run.repo} may be half merged. Run `git status` there and finish "
                                     "or undo the merge by hand.") from stop
        raise
    git(run.repo, "push", "-q", remote, run.main_branch)
    git(run.repo, "branch", "-d", branch)
    fields["Merge"] = "done"
    write_report(run, group, git(run.repo, "log", "-1", "--format=%h %s"))
    log.info("%s merged and pushed", group.name)


LOOK_LATER_MARK = re.compile(r"^-\s*M?([0-9]+[a-z]?)\s*[:,]", re.IGNORECASE)


def look_later_milestone(line):
    """The milestone a look-later line starts with ("- 31:", "- 31,", "- M12a:"), lower case; "" for none."""
    found = LOOK_LATER_MARK.match(line)
    return found.group(1).casefold() if found else ""


def write_report(run, group, merged):
    """report-group-3.md: each milestone, every ruling with your answer, the look-later list (answer 24)."""
    slug = group_slug(group)
    lines = [f"# Run report: {group.name}", "", f"Merged: {merged}", "", "## Milestones"]
    noted = guard_path(run.loop_dir, group)
    guards = [line.split(" | ", 1) for line in noted.read_text(encoding="utf-8").splitlines()
              if " | " in line] if noted.exists() else []
    for m in group.milestones:
        lines.append(f"{m.id} | {m.status} | {m.title}" + (f" | {m.note}" if m.note else ""))
        lines += [f'  guard "no": {guard}' for part, guard in guards if part == m.id]
    known_ids = {m.id for m in group.milestones}   # a "no" in a plan or fix session: listed after the milestones
    lines += [f'  guard "no" ({part}): {guard}' for part, guard in guards if part not in known_ids]
    lines += ["", "## Rulings"]
    known = read_answers(run.loop_dir)
    decisions = run.loop_dir / "decisions"
    for folder in sorted(decisions.glob(f"{slug}-*")) if decisions.is_dir() else []:
        for d in sorted(p for p in folder.iterdir() if (p / "ruling.md").exists()):
            ruling = (d / "ruling.md").read_text(encoding="utf-8").strip().replace("\n", " ")
            answer = known.get(answer_key(d), "")
            lines.append(f"- {answer_key(d)}: {ruling}" + (f" | your answer: {answer}" if answer else ""))
    later = look_later_path(run.loop_dir, group)
    rows = [line for line in later.read_text(encoding="utf-8").splitlines()      # every line but the file's
            if line.strip() and not line.startswith("# ")] if later.exists() else []   # own heading
    waiting = {m.id.casefold() for m in group.milestones if m.status == "waiting"}
    not_yet = [line for line in rows if look_later_milestone(line) in waiting]
    if not_yet:   # a waiting milestone's work was put aside: what its lines describe is not on main
        lines += ["", "## Not on main yet"] + not_yet
    lines += ["", "## Look later"] + ([line for line in rows if line not in not_yet] or ["(nothing)"])
    write_file(run.loop_dir / f"report-{slug}.md", "\n".join(lines) + "\n")


def still_waiting(state):
    """"2 milestones still wait: 11, 12." or "None wait.": "all done" alone hid 19 waiting milestones."""
    ids = [m.id for g in state.groups for m in g.milestones if m.status == "waiting"]
    if not ids:
        return "None wait."
    return f"{len(ids)} milestone{'s' if len(ids) > 1 else ''} still wait{'' if len(ids) > 1 else 's'}: " \
           f"{', '.join(ids)}."


RECORDS_DIR = Path.home() / ".claude" / "projects"   # where Claude Code keeps each session's record


def main(loop_dir, claude=run_claude, sleep=time.sleep, now=time.monotonic, records_dir=None):
    """Open one session after another until something stops the loop. Returns the stop reason."""
    loop_dir = Path(loop_dir)
    records_dir = Path(records_dir) if records_dir else RECORDS_DIR
    state_path = loop_dir / "state.md"
    try:
        loop_dir.mkdir(parents=True, exist_ok=True)
        if not state_path.exists():
            raise LoopStop("failed", f"There is no state file at {state_path}. "
                                     "Write the state file first, then start the loop again.")
        lock = GoalLock(loop_dir)
        while True:
            state = read_state(state_path)
            if hold_back(state):
                save(state, state_path)
            step = next_step(state)
            log.info("Next step: %s %s", step.kind, step.group.name if step.group else "")
            if step.kind == "all done":
                raise LoopStop("all done", "Every group in the state file is merged. " + still_waiting(state))
            run = Run(state, state_path, loop_dir, claude, sleep, now, lock, records_dir)
            {"plan": do_step, "build": do_step, "review": do_review, "merge": do_merge}[step.kind](step, run)
            save(state, state_path)
    except LoopStop as stop:
        log.info("Loop stopped: %s", stop)
        write_stop(loop_dir, stop.reason, stop.detail)
        return stop.reason
    except Exception as error:   # a bug in the script: stop.md still says so, then job_kit logs it
        write_stop(loop_dir, "failed", f"The script crashed: {type(error).__name__}: {error}. "
                                       f"The details are in {loop_dir / 'logs' / 'build_loop.log'}.")
        raise


def parse_args(argv):
    parser = argparse.ArgumentParser(description="Open one claude -p session after another.")
    # Outside the repo: the handoff guard keeps handoffs/ for the handoff alone (his ruling 2026-12-15).
    default = Path.home() / "Desktop" / "build-loop"
    parser.add_argument("--loop-dir", type=Path, default=default, help="the loop's own folder")
    parser.add_argument("--lock-goal", action="store_true",
                        help="save GOAL.md's fingerprint (after your yes on the page), then exit")
    parser.add_argument("--reopen", action="store_true",
                        help="make every waiting milestone open again (after your yes), then exit")
    args = parser.parse_args(argv)
    handoffs = Path(__file__).resolve().parent.parent / "handoffs"
    if args.loop_dir.resolve().is_relative_to(handoffs):
        parser.error(f"the loop folder {args.loop_dir} is inside {handoffs}, where the handoff guard refuses "
                     f"every file but the handoff. Give a folder outside the repo with --loop-dir, "
                     f"for example --loop-dir {default}")
    return args


if __name__ == "__main__":
    from job_kit import JobKit   # tools/ is on the path when this file is run as a script

    args = parse_args(sys.argv[1:])
    kit = JobKit("build_loop", email_on_error=False, log_dir=args.loop_dir / "logs")   # answer 28: no email
    if args.lock_goal:
        kit.run(lambda: lock_goal(args.loop_dir))
    elif args.reopen:
        kit.run(lambda: reopen_command(args.loop_dir))
    else:
        kit.run(lambda: main(args.loop_dir))
