"""build_loop.py - opens one `claude -p` session after another until the build is done or needs you.

Run by the build-loop front desk, in the background:

    .venv/bin/python tools/build_loop.py                 # uses handoffs/loop/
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
        allowed = [f"Bash({test_command}*)", "Bash(ruff check *)", "Bash(git add *)", "Bash(git commit *)"]
    elif role == "pacifier":
        allowed = [f"Bash({test_command}*)"]   # it may run what exists (answer 17), nothing else on the list
    else:
        allowed = []
    cmd = ["claude", "-p", "--model", model, "--effort", effort, "--permission-mode", "auto",
           "--output-format", "json"]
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
    denials: list = field(default_factory=list)   # "Tool: what it tried", one per refused call
    cost: float = 0.0


def read_result(stdout):
    """Read the one JSON object `--output-format json` prints. Anything else counts as an error."""
    try:
        data = json.loads(stdout)
    except (json.JSONDecodeError, TypeError):
        return Result(text=(stdout or "").strip()[:500])
    if not isinstance(data, dict):
        return Result(text=str(data)[:500])
    denials = []
    for item in data.get("permission_denials") or []:
        tool_input = item.get("tool_input") or {}
        what = tool_input.get("command") or tool_input.get("file_path") or json.dumps(tool_input)
        denials.append(f"{item.get('tool_name', '?')}: {what}")
    return Result(data.get("session_id", ""), bool(data.get("is_error")), str(data.get("result", "")),
                  denials, float(data.get("total_cost_usd") or 0))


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
    lines = [agent_text(texts_dir, "FOREMAN.md"), "", "## Your step", f"Group: {step.group.name}",
             f"Branch: {step.group.fields.get('Branch', '')}", f"State file (read only): {state_path.as_posix()}",
             f"GOAL page (read only): {(loop_dir / 'GOAL.md').as_posix()}",
             f"Your answers so far (read only): {(loop_dir / 'answers.md').as_posix()}",
             f"Your questions folder: {Path(folder).as_posix()}",
             "A question you cannot settle from the pages: write <folder>/<id>/question.md and foreman.md, "
             "then end the session.",
             f"Something only he can judge by eye: add one line to {look_later_path(loop_dir, step.group).as_posix()}"]
    if step.kind == "plan":
        lines.append(f"Plan this group. Write the plan to {plan_path(loop_dir, step.group).as_posix()}")
    elif step.kind == "review":
        lines += [f"Group plan: {step.group.fields.get('Plan', '')}",
                  "Fix these review findings, test first, then commit. The findings, word for word:", "",
                  step.findings]
    else:
        lines += [f"Group plan: {step.group.fields.get('Plan', '')}",
                  f"Build milestone {step.milestone.id} {step.milestone.title}, then commit it."]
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

    def __init__(self, state, state_path, loop_dir, claude, sleep, now, lock):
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
        self.denials = []

    def session(self, role, prompt, resume, session_id=None):
        """One session of any role, then the GOAL check. The foreman's refused calls are kept for the milestone."""
        cmd = session_command(role, self.test_command, self.loop_dir, resume, session_id)
        result = run_session(cmd, self.repo, prompt, self.claude, self.sleep, self.now)
        log.info("%s session %s ended, cost $%.2f", role, result.session_id, result.cost)
        if result.denials:
            log.warning("%s session was refused: %s", role, "; ".join(result.denials))
        if role == "foreman":
            self.denials.extend(result.denials)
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


def do_step(step, run):
    """One plan or build step: the session, its questions, and what it left behind."""
    result, before = run_foreman(step, run)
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
    if milestone.status == "waiting" and git(run.repo, "rev-parse", "HEAD") != before:
        milestone.note += f" (its work is kept on {put_aside(run.repo, step, before)})"
    log.info("Milestone %s: %s (%s)", milestone.id, milestone.status, milestone.note)


def put_aside(repo, step, before):
    """A waiting milestone's commits: kept on their own branch, then undone on the group's branch.

    Nothing is deleted: `git revert` adds one commit that takes the work out, so the merge carries
    only finished milestones (agreed: a waiting milestone holds back only what builds on it).
    """
    name = f"waiting/{group_slug(step.group)}-m{step.milestone.id}"
    n = 2
    while git(repo, "branch", "--list", name):
        name = f"waiting/{group_slug(step.group)}-m{step.milestone.id}-{n}"
        n += 1
    git(repo, "branch", name)
    git(repo, "revert", "--no-edit", "--no-commit", f"{before}..HEAD")
    git(repo, "commit", "-q", "-m", f"Put milestone {step.milestone.id} aside (waiting), kept on {name}")
    log.info("Milestone %s put aside on %s", step.milestone.id, name)
    return name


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

def leak_problems(run, base, branch, settings):
    """Logins or real work names in the diff, as plain sentences. Never the secret itself."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    import second_brain                       # noqa: E402 - the repo's own checks, loaded only here
    from tests import test_public_repo        # noqa: E402

    problems = []
    # Every commit, not only the end result: the merge publishes the whole history of the branch.
    history = git(run.repo, "log", "-p", "--format=", f"{base}..{branch}")
    added = "\n".join(line[1:] for line in history.splitlines() if line.startswith("+") and not line.startswith("+++"))
    kind = second_brain.find_secret(added)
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


def write_report(run, group, merged):
    """report-group-3.md: each milestone, every ruling with your answer, the look-later list (answer 24)."""
    slug = group_slug(group)
    lines = [f"# Run report: {group.name}", "", f"Merged: {merged}", "", "## Milestones"]
    lines += [f"{m.id} | {m.status} | {m.title}" + (f" | {m.note}" if m.note else "") for m in group.milestones]
    lines += ["", "## Rulings"]
    known = read_answers(run.loop_dir)
    decisions = run.loop_dir / "decisions"
    for folder in sorted(decisions.glob(f"{slug}-*")) if decisions.is_dir() else []:
        for d in sorted(p for p in folder.iterdir() if (p / "ruling.md").exists()):
            ruling = (d / "ruling.md").read_text(encoding="utf-8").strip().replace("\n", " ")
            answer = known.get(answer_key(d), "")
            lines.append(f"- {answer_key(d)}: {ruling}" + (f" | your answer: {answer}" if answer else ""))
    lines += ["", "## Look later"]
    later = look_later_path(run.loop_dir, group)
    lines += later.read_text(encoding="utf-8").strip().splitlines() if later.exists() else ["(nothing)"]
    write_file(run.loop_dir / f"report-{slug}.md", "\n".join(lines) + "\n")


def main(loop_dir, claude=run_claude, sleep=time.sleep, now=time.monotonic):
    """Open one session after another until something stops the loop. Returns the stop reason."""
    loop_dir = Path(loop_dir)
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
                raise LoopStop("all done", "Every group in the state file is merged.")
            run = Run(state, state_path, loop_dir, claude, sleep, now, lock)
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
    default = Path(__file__).resolve().parent.parent / "handoffs" / "loop"
    parser.add_argument("--loop-dir", type=Path, default=default, help="the loop's own folder")
    parser.add_argument("--lock-goal", action="store_true",
                        help="save GOAL.md's fingerprint (after your yes on the page), then exit")
    return parser.parse_args(argv)


if __name__ == "__main__":
    from job_kit import JobKit   # tools/ is on the path when this file is run as a script

    args = parse_args(sys.argv[1:])
    kit = JobKit("build_loop", email_on_error=False, log_dir=args.loop_dir / "logs")   # answer 28: no email
    if args.lock_goal:
        kit.run(lambda: lock_goal(args.loop_dir))
    else:
        kit.run(lambda: main(args.loop_dir))
