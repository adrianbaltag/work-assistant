"""tools/build_loop.py: the script that opens one `claude -p` session after another.

Tests never start a real session or wait a real minute: `claude` is a fake function, the clock
and the sleep are fakes. Git runs for real, in a made-up repo inside a temp folder (no network).
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

from tools import build_loop as bl

STATE = """# Build loop state

Repo: {repo}
Main branch: main
Test command: .venv/bin/python -m pytest
Texts: {texts}

## Group 3: handoff and session flow
Plan: none
Branch: feat/group3-handoff
10 | open | the new handoff
11 | open | start and close in a repo
"""


def write_state(folder, repo="~/repo", texts="~/texts", body=STATE):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "state.md"
    path.write_text(body.format(repo=repo, texts=texts), encoding="utf-8")
    return path


# --- 1. The state file: read and write ---------------------------------------------------------

def test_state_file_reads_header_groups_and_milestones(tmp_path):
    state = bl.read_state(write_state(tmp_path))
    assert state.header["Main branch"] == "main"
    assert state.header["Test command"] == ".venv/bin/python -m pytest"
    group = state.groups[0]
    assert group.name == "Group 3: handoff and session flow"
    assert group.fields["Branch"] == "feat/group3-handoff"
    assert [(m.id, m.status, m.title) for m in group.milestones] == [
        ("10", "open", "the new handoff"),
        ("11", "open", "start and close in a repo"),
    ]


def test_state_file_written_back_reads_the_same(tmp_path):
    path = write_state(tmp_path)
    state = bl.read_state(path)
    state.groups[0].milestones[0].status = "done"
    state.groups[0].milestones[0].note = "abc1234 the new handoff"
    bl.write_state(state, path)
    again = bl.read_state(path)
    first = again.groups[0].milestones[0]
    assert (first.status, first.note) == ("done", "abc1234 the new handoff")
    assert again.header == state.header
    assert "10 | done | the new handoff | abc1234 the new handoff" in path.read_text(encoding="utf-8")


# --- 2. The next step ---------------------------------------------------------------------------

def state_with(plan="none", statuses=("open", "open"), review=None, merge=None):
    group = bl.Group("Group 3: x", {"Plan": plan, "Branch": "feat/g3"})
    if review:
        group.fields["Review"] = review
    if merge:
        group.fields["Merge"] = merge
    group.milestones = [bl.Milestone(str(10 + i), s, f"m{i}") for i, s in enumerate(statuses)]
    return bl.State("Build loop state", {"Repo": "~/r"}, [group])


def test_a_group_with_no_plan_is_planned_first():
    step = bl.next_step(state_with())
    assert (step.kind, step.milestone) == ("plan", None)


def test_the_first_open_milestone_is_built_next():
    step = bl.next_step(state_with(plan="p.md", statuses=("done", "open")))
    assert (step.kind, step.milestone.id) == ("build", "11")


def test_a_waiting_milestone_is_passed_over():
    step = bl.next_step(state_with(plan="p.md", statuses=("waiting", "open")))
    assert (step.kind, step.milestone.id) == ("build", "11")


def test_no_open_milestone_means_review_then_merge():
    assert bl.next_step(state_with(plan="p.md", statuses=("done", "done"))).kind == "review"
    assert bl.next_step(state_with(plan="p.md", statuses=("done", "done"), review="done")).kind == "merge"


def test_a_merged_group_is_skipped_and_the_end_is_all_done():
    state = state_with(plan="p.md", statuses=("done", "done"), review="done", merge="done")
    assert bl.next_step(state).kind == "all done"


# --- 3. The session command and its result ------------------------------------------------------

def flag_values(cmd, flag):
    """The words after one flag, up to the next flag."""
    start = cmd.index(flag) + 1
    end = next((i for i in range(start, len(cmd)) if cmd[i].startswith("--")), len(cmd))
    return cmd[start:end]


def test_foreman_command_has_its_model_mode_and_tools(tmp_path):
    cmd = bl.session_command("foreman", ".venv/bin/python -m pytest", tmp_path / "GOAL.md")
    assert cmd[:2] == ["claude", "-p"]
    assert flag_values(cmd, "--model") == ["fable"]
    assert flag_values(cmd, "--effort") == ["high"]
    assert flag_values(cmd, "--permission-mode") == ["auto"]
    assert flag_values(cmd, "--output-format") == ["json"]
    allowed = flag_values(cmd, "--allowedTools")
    assert "Bash(.venv/bin/python -m pytest*)" in allowed
    assert "Bash(git commit *)" in allowed
    denied = flag_values(cmd, "--disallowedTools")
    goal = (tmp_path / "GOAL.md").as_posix()
    assert f"Edit({goal})" in denied and f"Write({goal})" in denied
    assert "Bash(git push *)" in denied and "Bash(git merge *)" in denied


def test_a_resumed_session_gets_every_flag_again(tmp_path):
    fresh = bl.session_command("foreman", "pytest", tmp_path / "GOAL.md")
    resumed = bl.session_command("foreman", "pytest", tmp_path / "GOAL.md", resume="abc-123")
    assert flag_values(resumed, "--resume") == ["abc-123"]
    assert [w for w in resumed if w not in ("--resume", "abc-123")] == fresh


def test_checker_runs_on_opus():
    cmd = bl.session_command("checker", "pytest", Path("GOAL.md"))
    assert (flag_values(cmd, "--model"), flag_values(cmd, "--effort")) == (["opus"], ["high"])


def test_result_reads_id_error_and_refusals():
    out = json.dumps({"session_id": "s1", "is_error": False, "result": "ok", "total_cost_usd": 0.5,
                      "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "rm x"}}]})
    result = bl.read_result(out)
    assert (result.session_id, result.is_error, result.text) == ("s1", False, "ok")
    assert result.denials == ["Bash: rm x"]


def test_output_that_is_not_json_reads_as_an_error():
    result = bl.read_result("Error: not logged in")
    assert result.is_error and "not logged in" in result.text


# --- 4. The retry -------------------------------------------------------------------------------

class FakeClock:
    """A clock that moves only when the script sleeps."""

    def __init__(self):
        self.t, self.sleeps = 0.0, []

    def now(self):
        return self.t

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.t += seconds


OK = json.dumps({"session_id": "s1", "is_error": False, "result": "done"})
LIMIT = json.dumps({"session_id": "s0", "is_error": True, "result": "usage limit reached"})


def test_a_failed_session_is_tried_again_after_30_minutes():
    answers = iter([(1, ""), (0, LIMIT), (0, OK)])
    clock = FakeClock()
    result = bl.run_session(["claude"], Path("."), "go", lambda cmd, cwd, prompt: next(answers), clock.sleep, clock.now)
    assert result.text == "done"
    assert clock.sleeps == [1800, 1800]


def test_after_6_hours_of_failures_it_gives_up():
    clock = FakeClock()
    with pytest.raises(bl.LoopStop) as stop:
        bl.run_session(["claude"], Path("."), "go", lambda cmd, cwd, prompt: (0, LIMIT), clock.sleep, clock.now)
    assert len(clock.sleeps) == 12            # 6 hours / 30 minutes
    assert stop.value.reason == "failed"
    assert "usage limit reached" in stop.value.detail


def test_no_claude_program_stops_at_once_and_says_what_to_do():
    def missing(cmd, cwd, prompt):
        raise FileNotFoundError("claude")
    clock = FakeClock()
    with pytest.raises(bl.LoopStop) as stop:
        bl.run_session(["claude"], Path("."), "go", missing, clock.sleep, clock.now)
    assert clock.sleeps == []
    assert "Install Claude Code" in stop.value.detail


# --- 5. The whole run: main() -------------------------------------------------------------------

ONE_MILESTONE = """# Build loop state

Repo: {repo}
Main branch: main
Test command: pytest
Texts: {texts}

## Group 3: handoff
Plan: {plan}
Branch: feat/g3
10 | open | the new handoff
"""


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout.strip()


@pytest.fixture
def setup(tmp_path):
    """A made-up repo with one commit on main, a texts folder and a loop folder."""
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    git(repo, "config", "user.email", "loop@example.com")
    git(repo, "config", "user.name", "Loop Test")
    (repo / "a.txt").write_text("a\n", encoding="utf-8")
    git(repo, "add", "a.txt")
    git(repo, "commit", "-q", "-m", "start")
    texts = tmp_path / "texts"
    texts.mkdir()
    (texts / "FOREMAN.md").write_text("You are the foreman.\n", encoding="utf-8")
    loop = tmp_path / "loop"
    return repo, texts, loop


def make_state(setup, plan="plan.md"):
    repo, texts, loop = setup
    loop.mkdir(exist_ok=True)
    body = ONE_MILESTONE.format(repo=repo.as_posix(), texts=texts.as_posix(), plan=plan)
    (loop / "state.md").write_text(body, encoding="utf-8")
    return loop / "state.md"


def committing_claude(repo, seen):
    """A fake session that makes one commit, like a real build session would."""
    def claude(cmd, cwd, prompt):
        seen.append({"prompt": prompt, "branch": git(repo, "branch", "--show-current")})
        (repo / "b.txt").write_text("b\n", encoding="utf-8")
        git(repo, "add", "b.txt")
        git(repo, "commit", "-q", "-m", "add b")
        return 0, OK
    return claude


def run_main(loop, claude):
    clock = FakeClock()
    return bl.main(loop, claude=claude, sleep=clock.sleep, now=clock.now)


def stop_text(loop):
    return (loop / "stop.md").read_text(encoding="utf-8")


def test_a_build_session_that_commits_marks_its_line_done(setup):
    repo, _, loop = setup
    make_state(setup)
    seen = []
    run_main(loop, committing_claude(repo, seen))
    milestone = bl.read_state(loop / "state.md").groups[0].milestones[0]
    head = git(repo, "rev-parse", "--short", "HEAD")
    assert (milestone.status, milestone.note) == ("done", f"{head} add b")
    assert seen[0]["branch"] == "feat/g3"
    assert "You are the foreman." in seen[0]["prompt"] and "10 the new handoff" in seen[0]["prompt"]


def test_the_review_step_is_not_built_yet_so_the_loop_stops_there(setup):
    repo, _, loop = setup
    make_state(setup)
    reason = run_main(loop, committing_claude(repo, []))
    assert reason == "stuck"
    assert "Reason: stuck" in stop_text(loop) and "review" in stop_text(loop)


def test_a_refused_command_makes_the_milestone_wait(setup):
    _, _, loop = setup
    make_state(setup)
    refused = json.dumps({"session_id": "s1", "is_error": False, "result": "could not",
                          "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "rm -rf x"}}]})
    run_main(loop, lambda cmd, cwd, prompt: (0, refused))
    milestone = bl.read_state(loop / "state.md").groups[0].milestones[0]
    assert milestone.status == "waiting"
    assert "refused" in milestone.note and "rm -rf x" in milestone.note


def test_a_session_with_no_commit_makes_the_milestone_wait(setup):
    _, _, loop = setup
    make_state(setup)
    run_main(loop, lambda cmd, cwd, prompt: (0, OK))
    milestone = bl.read_state(loop / "state.md").groups[0].milestones[0]
    assert (milestone.status, milestone.note) == ("waiting", "the session made no commit")


def test_a_plan_session_that_writes_the_plan_fills_the_plan_line(setup):
    repo, _, loop = setup
    make_state(setup, plan="none")
    calls = []

    def claude(cmd, cwd, prompt):
        calls.append(prompt)
        if len(calls) == 1:
            (loop / "plan-group-3.md").write_text("the plan\n", encoding="utf-8")
            return 0, OK
        return committing_claude(repo, [])(cmd, cwd, prompt)
    run_main(loop, claude)
    assert (loop / "plan-group-3.md").as_posix() in calls[0]
    group = bl.read_state(loop / "state.md").groups[0]
    assert group.fields["Plan"] == (loop / "plan-group-3.md").as_posix()


def test_a_plan_session_that_writes_no_plan_stops_the_loop(setup):
    _, _, loop = setup
    make_state(setup, plan="none")
    assert run_main(loop, lambda cmd, cwd, prompt: (0, OK)) == "stuck"
    assert "no plan" in stop_text(loop)


def test_a_missing_loop_folder_is_made_and_stop_says_to_write_the_state_file(setup):
    _, _, loop = setup
    assert not loop.exists()
    assert run_main(loop, lambda cmd, cwd, prompt: (0, OK)) == "failed"
    assert "Reason: failed" in stop_text(loop)
    assert "Write the state file" in stop_text(loop)


def test_a_locked_state_file_stops_the_loop_with_advice(setup, monkeypatch):
    repo, _, loop = setup
    make_state(setup)

    def locked(src, dst):
        raise PermissionError("locked")
    monkeypatch.setattr(bl.os, "replace", locked)
    assert run_main(loop, committing_claude(repo, [])) == "failed"
    assert "Close any program" in stop_text(loop)


def test_a_missing_foreman_text_stops_the_loop(setup):
    _, texts, loop = setup
    make_state(setup)
    (texts / "FOREMAN.md").unlink()
    assert run_main(loop, lambda cmd, cwd, prompt: (0, OK)) == "failed"
    assert "FOREMAN.md" in stop_text(loop)


def test_nothing_left_to_do_stops_with_all_done(setup):
    _, _, loop = setup
    path = make_state(setup)
    state = bl.read_state(path)
    state.groups[0].fields["Merge"] = "done"
    bl.write_state(state, path)
    assert run_main(loop, lambda cmd, cwd, prompt: (0, OK)) == "all done"
    assert "Reason: all done" in stop_text(loop)


def test_an_unexpected_crash_still_writes_stop_md(setup):
    _, _, loop = setup
    make_state(setup)

    def broken(cmd, cwd, prompt):
        raise RuntimeError("something odd")
    with pytest.raises(RuntimeError):
        run_main(loop, broken)
    assert "Reason: failed" in stop_text(loop) and "something odd" in stop_text(loop)
    assert "build_loop.log" in stop_text(loop)



# --- 6. Review round 1: one test per finding ----------------------------------------------------

def test_job_kit_tests_run_with_the_suite():
    """Finding 1: pytest.ini looked only in tests/, so tools/test_job_kit.py never ran."""
    root = Path(bl.__file__).resolve().parent.parent
    done = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q"], cwd=root,
                          capture_output=True, text=True)
    assert "tools/test_job_kit.py" in done.stdout


def test_a_note_with_line_breaks_stays_on_its_own_line(tmp_path):
    """Finding 2: a refused command over several lines broke state.md."""
    path = write_state(tmp_path)
    state = bl.read_state(path)
    state.groups[0].milestones[0].status = "waiting"
    state.groups[0].milestones[0].note = "refused: Bash: cat <<EOF\nPlan: x\n12 | open | y\nEOF"
    bl.write_state(state, path)
    again = bl.read_state(path)
    assert "Plan" not in again.header and again.groups[0].fields["Plan"] == "none"
    assert [m.id for m in again.groups[0].milestones] == ["10", "11"]
    assert again.groups[0].milestones[0].status == "waiting"


@pytest.mark.parametrize("line", ["Test command: pytest", "Texts: {texts}", "Branch: feat/g3"])
def test_a_missing_state_line_stops_with_what_to_add(setup, line):
    """Finding 3: no `Test command:` made the allow rule Bash(*)."""
    repo, texts, loop = setup
    path = make_state(setup)
    text = path.read_text(encoding="utf-8").replace(line.format(texts=texts.as_posix()) + "\n", "")
    path.write_text(text, encoding="utf-8")
    calls = []
    assert run_main(loop, lambda cmd, cwd, prompt: calls.append(cmd) or (0, OK)) == "failed"
    assert calls == []
    assert f"Add `{line.split(':')[0]}:`" in stop_text(loop)


def test_a_repo_folder_that_does_not_exist_stops_with_advice(setup):
    """Finding 4: a wrong `Repo:` ended in a crash with no advice."""
    _, _, loop = setup
    path = make_state(setup)
    state = bl.read_state(path)
    state.header["Repo"] = (loop / "no-such-repo").as_posix()
    bl.write_state(state, path)
    assert run_main(loop, lambda cmd, cwd, prompt: (0, OK)) == "failed"
    assert "no-such-repo" in stop_text(loop) and "Fix `Repo:`" in stop_text(loop)


def test_the_prompt_is_never_on_the_command_line(tmp_path):
    """Finding 5: a FOREMAN.md that starts with --- would be read as a flag."""
    cmd = bl.session_command("foreman", "pytest", tmp_path / "GOAL.md")
    assert not any(word.startswith("---") for word in cmd)


def test_a_bad_flag_stops_at_once_instead_of_waiting_6_hours():
    """Finding 5: the same bad-flag failure was tried again 12 times."""
    clock = FakeClock()
    with pytest.raises(bl.LoopStop) as stop:
        bl.run_session(["claude"], Path("."), "go",
                       lambda cmd, cwd, prompt: (1, "error: unknown option '--bogus'"), clock.sleep, clock.now)
    assert clock.sleeps == []
    assert "unknown option" in stop.value.detail


def test_run_claude_sends_the_prompt_on_stdin(monkeypatch):
    seen = {}

    def fake_run(cmd, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(cmd, 0, stdout=OK, stderr="")
    monkeypatch.setattr(bl.subprocess, "run", fake_run)
    assert bl.run_claude(["claude", "-p"], Path("."), "---\nhi") == (0, OK)
    assert seen["input"] == "---\nhi"


def test_a_session_that_hangs_3_hours_counts_as_dead(monkeypatch):
    """Finding 6: the timeout path had no test."""
    def fake_run(cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, kwargs["timeout"])
    monkeypatch.setattr(bl.subprocess, "run", fake_run)
    code, text = bl.run_claude(["claude", "-p"], Path("."), "go")
    assert code != 0 and "3 hours" in text


def test_a_non_zero_exit_is_logged_with_what_claude_said(monkeypatch, caplog):
    """Finding 6: the non-zero exit logging had no test."""
    monkeypatch.setattr(bl.subprocess, "run", lambda cmd, **kw: subprocess.CompletedProcess(
        cmd, 2, stdout="", stderr="network down"))
    with caplog.at_level("ERROR", logger="build_loop"):
        assert bl.run_claude(["claude", "-p"], Path("."), "go") == (2, "network down")
    assert "network down" in caplog.text


def test_open_changes_on_the_repo_stop_the_loop_with_gits_words(setup):
    """Finding 6: git()'s stop had no test."""
    repo, _, loop = setup
    make_state(setup)
    git(repo, "switch", "-q", "-c", "feat/g3")
    (repo / "a.txt").write_text("changed on the branch\n", encoding="utf-8")
    git(repo, "commit", "-qam", "branch change")
    git(repo, "switch", "-q", "main")
    (repo / "a.txt").write_text("open change on main\n", encoding="utf-8")
    assert run_main(loop, lambda cmd, cwd, prompt: (0, OK)) == "failed"
    assert "git switch" in stop_text(loop) and "a.txt" in stop_text(loop)
    assert "start the loop again" in stop_text(loop)


# --- 7. Review round 2 --------------------------------------------------------------------------

def test_two_spaces_in_a_value_are_kept_when_the_state_is_saved(tmp_path):
    """Round 2: one_line squeezed "My  Work" to "My Work", so the repo folder was lost."""
    path = write_state(tmp_path, repo="C:/Users/x/My  Work/repo")
    state = bl.read_state(path)
    state.groups[0].milestones[0].note = "refused: Bash: echo  a\nb"
    bl.write_state(state, path)
    again = bl.read_state(path)
    assert again.header["Repo"] == "C:/Users/x/My  Work/repo"
    assert again.groups[0].milestones[0].note == "refused: Bash: echo  a b"
