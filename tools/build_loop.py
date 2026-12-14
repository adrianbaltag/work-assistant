"""build_loop.py - opens one `claude -p` session after another until the build is done or needs you.

Run by the build-loop front desk, in the background:

    .venv/bin/python tools/build_loop.py                 # uses handoffs/loop/
    .venv/bin/python tools/build_loop.py --loop-dir X    # a made-up loop folder, for a try

It finds its place only from its own state file (`state.md` in the loop folder). Every stop writes
`stop.md` there (why it stopped) and ends the script. Python 3.10, standard library only.
"""
import argparse
import json
import logging
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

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

# Agreed answer 9: who runs on which model, at which effort.
ROLES = {
    "foreman": ("fable", "high"),
    "checker": ("opus", "high"),
    "pacifier": ("fable", "high"),
    "reviewer": ("fable", "medium"),
}
# Sessions never merge or push: the script does that, after its own checks.
ALWAYS_DENIED = ["Bash(git push *)", "Bash(git merge *)"]


def session_command(role, test_command, goal_path, resume=None):
    """The `claude -p` command for one session. Every flag on every call: a resume forgets them.

    The prompt is not in it: run_claude sends it on stdin, so a text that starts with "-" is never read as a flag.
    """
    model, effort = ROLES[role]
    goal = Path(goal_path).as_posix()
    allowed = [f"Bash({test_command}*)", "Bash(ruff check *)", "Bash(git add *)", "Bash(git commit *)"]
    denied = [f"Edit({goal})", f"Write({goal})"] + ALWAYS_DENIED
    cmd = ["claude", "-p", "--model", model, "--effort", effort, "--permission-mode", "auto",
           "--output-format", "json", "--allowedTools", *allowed, "--disallowedTools", *denied]
    if resume:
        cmd += ["--resume", resume]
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
    """Start one real `claude -p` session, its prompt sent on stdin, and wait for it."""
    try:
        done = subprocess.run(cmd, cwd=cwd, input=prompt, capture_output=True, text=True, encoding="utf-8",
                              timeout=SESSION_TIMEOUT)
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


def plan_path(loop_dir, group):
    """Where a group's plan goes: plan-group-3.md for "Group 3: ..."."""
    slug = re.sub(r"[^a-z0-9]+", "-", group.name.split(":")[0].lower()).strip("-")
    return Path(loop_dir) / f"plan-{slug}.md"


def make_prompt(texts_dir, step, loop_dir, state_path):
    """The foreman's text, then the one step this session does."""
    text_file = Path(texts_dir) / "FOREMAN.md"
    try:
        text = text_file.read_text(encoding="utf-8")
    except OSError as error:
        log.error("Cannot read %s: %s", text_file, error)
        raise LoopStop("failed", f"Cannot read the foreman's text {text_file} ({error}). "
                                 "Put FOREMAN.md there, or fix `Texts:` in the state file.")
    lines = [text.rstrip(), "", "## Your step", f"Group: {step.group.name}",
             f"Branch: {step.group.fields.get('Branch', '')}", f"State file (read only): {state_path.as_posix()}",
             f"GOAL page (read only): {(Path(loop_dir) / 'GOAL.md').as_posix()}"]
    if step.kind == "plan":
        lines.append(f"Plan this group. Write the plan to {plan_path(loop_dir, step.group).as_posix()}")
    else:
        lines += [f"Group plan: {step.group.fields.get('Plan', '')}",
                  f"Build milestone {step.milestone.id} {step.milestone.title}, then commit it."]
    return "\n".join(lines) + "\n"


# --- 6. The run --------------------------------------------------------------------------------

def write_stop(loop_dir, reason, detail):
    """stop.md: why the script stopped. The front desk reads it when the script ends."""
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    text = f"# The build loop stopped\n\nReason: {reason}\nWhen: {stamp}\n\n{detail}\n"
    try:
        (Path(loop_dir) / "stop.md").write_text(text, encoding="utf-8")
    except OSError as error:
        log.error("Could not write stop.md (%s). Reason was %s: %s", error, reason, detail)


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


def do_step(step, state, state_path, loop_dir, claude, sleep, now):
    """Run the session for one plan or build step and write down what it left behind."""
    header = state.header
    repo = Path(needed(header, "Repo", "the top")).expanduser()
    test_command = needed(header, "Test command", "the top")
    texts = Path(needed(header, "Texts", "the top")).expanduser()
    branch = needed(step.group.fields, "Branch", step.group.name)
    if not repo.is_dir():
        raise LoopStop("failed", f"The repo folder {repo} does not exist. "
                                 "Fix `Repo:` in the state file, then start the loop again.")
    switch_to(repo, branch, header.get("Main branch", "main"))
    prompt = make_prompt(texts, step, loop_dir, state_path)
    before = git(repo, "rev-parse", "HEAD")
    cmd = session_command("foreman", test_command, Path(loop_dir) / "GOAL.md")
    result = run_session(cmd, repo, prompt, claude, sleep, now)
    log.info("Session %s ended, cost $%.2f", result.session_id, result.cost)
    if step.kind == "plan":
        plan = plan_path(loop_dir, step.group)
        if not plan.exists():
            raise LoopStop("stuck", f"The plan session for {step.group.name} wrote no plan at {plan}. "
                                    f"It said: {result.text[:300]}")
        step.group.fields["Plan"] = plan.as_posix()
        return
    milestone = step.milestone
    if result.denials:
        milestone.status, milestone.note = "waiting", "refused: " + "; ".join(result.denials)
    elif git(repo, "rev-parse", "HEAD") != before:
        milestone.status, milestone.note = "done", git(repo, "log", "-1", "--format=%h %s")
    else:
        milestone.status, milestone.note = "waiting", "the session made no commit"
    log.info("Milestone %s: %s (%s)", milestone.id, milestone.status, milestone.note)


def main(loop_dir, claude=run_claude, sleep=time.sleep, now=time.monotonic):
    """Open one session after another until something stops the loop. Returns the stop reason."""
    loop_dir = Path(loop_dir)
    state_path = loop_dir / "state.md"
    try:
        loop_dir.mkdir(parents=True, exist_ok=True)
        if not state_path.exists():
            raise LoopStop("failed", f"There is no state file at {state_path}. "
                                     "Write the state file first, then start the loop again.")
        while True:
            state = read_state(state_path)
            step = next_step(state)
            log.info("Next step: %s %s", step.kind, step.group.name if step.group else "")
            if step.kind == "all done":
                raise LoopStop("all done", "Every group in the state file is merged.")
            if step.kind in ("review", "merge"):
                raise LoopStop("stuck", f"{step.group.name} is ready for its {step.kind}, "
                                        "but the loop cannot do that step yet (milestone L3).")
            do_step(step, state, state_path, loop_dir, claude, sleep, now)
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
    return parser.parse_args(argv)


if __name__ == "__main__":
    from job_kit import JobKit   # tools/ is on the path when this file is run as a script

    args = parse_args(sys.argv[1:])
    kit = JobKit("build_loop", email_on_error=False, log_dir=args.loop_dir / "logs")   # answer 28: no email
    kit.run(lambda: main(args.loop_dir))
