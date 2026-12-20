"""tools/build_loop.py: the script that opens one `claude -p` session after another.

Tests never start a real session or wait a real minute: `claude` is a fake function, the clock
and the sleep are fakes. Git runs for real, in a made-up repo inside a temp folder (no network).
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from tools import build_loop as bl

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the build loop runs on the Mac only")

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
    cmd = bl.session_command("foreman", ".venv/bin/python -m pytest", tmp_path)
    assert cmd[:2] == ["claude", "-p"]
    assert flag_values(cmd, "--model") == ["opus"]
    assert flag_values(cmd, "--effort") == ["high"]
    assert flag_values(cmd, "--permission-mode") == ["auto"]
    assert flag_values(cmd, "--output-format") == ["json"]
    assert "--tools" not in cmd                      # the foreman keeps every tool
    allowed = flag_values(cmd, "--allowedTools")
    assert "Bash(.venv/bin/python -m pytest*)" in allowed
    assert "Bash(git commit *)" in allowed
    denied = flag_values(cmd, "--disallowedTools")
    assert "Bash(git push *)" in denied and "Bash(git merge *)" in denied


@pytest.mark.parametrize("role", ["foreman", "checker", "pacifier", "reviewer"])
def test_every_session_may_work_in_the_loop_folder_outside_the_repo(role, tmp_path):
    loop_dir = tmp_path / "build-loop"
    cmd = bl.session_command(role, "pytest", loop_dir)
    assert flag_values(cmd, "--add-dir") == [loop_dir.resolve().as_posix()]


def test_a_resumed_session_gets_every_flag_again(tmp_path):
    fresh = bl.session_command("foreman", "pytest", tmp_path)
    resumed = bl.session_command("foreman", "pytest", tmp_path, resume="abc-123")
    assert flag_values(resumed, "--resume") == ["abc-123"]
    assert [w for w in resumed if w not in ("--resume", "abc-123")] == fresh


def test_checker_runs_on_opus(tmp_path):
    cmd = bl.session_command("checker", "pytest", tmp_path)
    assert (flag_values(cmd, "--model"), flag_values(cmd, "--effort")) == (["opus"], ["high"])


# --- 3b. L2: deny rules, the checker's wall, the pacifier's tools --------------------------------

def test_a_deny_rule_names_the_full_path_with_two_slashes(tmp_path):
    """Live try 2026-12-13: `Edit(/Users/...)` did not protect the file; `Edit(//Users/...)` did."""
    full = (tmp_path / "GOAL.md").resolve().as_posix()
    assert bl.path_rule("Edit", tmp_path / "GOAL.md") == f"Edit(/{full})"
    assert full.startswith("/") and bl.path_rule("Edit", tmp_path / "GOAL.md").startswith("Edit(//")


@pytest.mark.parametrize("role", ["foreman", "checker", "pacifier", "reviewer"])
def test_no_session_may_change_the_loops_own_files(tmp_path, role):
    denied = flag_values(bl.session_command(role, "pytest", tmp_path), "--disallowedTools")
    for name in ["GOAL.md", "GOAL.sha256", "state.md", "answers.md", "needs-you.md"]:
        assert bl.path_rule("Edit", tmp_path / name) in denied
        assert bl.path_rule("Write", tmp_path / name) in denied
    for name in ["checker.md", "ruling.md", "handed.md"]:
        assert bl.path_rule("Edit", tmp_path / "decisions" / "**" / name) in denied
        assert bl.path_rule("Write", tmp_path / "decisions" / "**" / name) in denied


def test_the_checker_reads_only_and_never_sees_a_foreman_answer(tmp_path):
    cmd = bl.session_command("checker", "pytest", tmp_path)
    assert flag_values(cmd, "--tools") == ["Read,Grep,Glob"]
    assert bl.path_rule("Read", tmp_path / "decisions" / "**" / "foreman.md") in flag_values(cmd, "--disallowedTools")
    assert "--allowedTools" not in cmd


def test_the_pacifier_may_run_the_tests_but_edits_nothing(tmp_path):
    cmd = bl.session_command("pacifier", ".venv/bin/python -m pytest", tmp_path)
    assert (flag_values(cmd, "--model"), flag_values(cmd, "--effort")) == (["opus"], ["high"])
    assert flag_values(cmd, "--tools") == ["Read,Grep,Glob,Bash"]
    assert flag_values(cmd, "--allowedTools") == ["Bash(.venv/bin/python -m pytest*)"]
    assert bl.path_rule("Read", tmp_path / "decisions" / "**" / "foreman.md") not in flag_values(
        cmd, "--disallowedTools")


def test_sections_split_a_reply_by_its_headings():
    text = "Intro line\n## d1\nwritten GOAL.md line 3\nmore\n\n## d2\nask why?\n"
    assert bl.sections(text) == {"d1": "written GOAL.md line 3\nmore", "d2": "ask why?"}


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
Reviewer text: {texts}/code-reviewer.md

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
    (texts / "CHECKER.md").write_text("You are the checker.\n", encoding="utf-8")
    (texts / "PACIFIER.md").write_text("You are the pacifier.\n", encoding="utf-8")
    (texts / "code-reviewer.md").write_text("You review code.\n", encoding="utf-8")
    loop = tmp_path / "loop"
    return repo, texts, loop


def make_state(setup, plan="plan.md", lock=True):
    """The state file, and the GOAL page locked the way --lock-goal locks it."""
    repo, texts, loop = setup
    loop.mkdir(exist_ok=True)
    body = ONE_MILESTONE.format(repo=repo.as_posix(), texts=texts.as_posix(), plan=plan)
    (loop / "state.md").write_text(body, encoding="utf-8")
    (loop / "GOAL.md").write_text("GOAL: the whole setup, built.\n", encoding="utf-8")
    if lock:
        bl.lock_goal(loop)
    return loop / "state.md"


def is_reviewer(cmd):
    return "--effort" in cmd and cmd[cmd.index("--effort") + 1] == "medium"


def committing_claude(repo, seen):
    """A fake session that makes one commit, like a real build session would. As the reviewer it says
    nothing useful (no VERDICT line), so a run stops at the review."""
    def claude(cmd, cwd, prompt):
        if is_reviewer(cmd):
            return 0, OK
        seen.append({"prompt": prompt, "branch": git(repo, "branch", "--show-current")})
        (repo / "b.txt").write_text("b\n", encoding="utf-8")
        git(repo, "add", "b.txt")
        git(repo, "commit", "-q", "-m", "add b")
        return 0, OK
    return claude


def run_main(loop, claude):
    clock = FakeClock()
    return bl.main(loop, claude=claude, sleep=clock.sleep, now=clock.now, records_dir=records_of(loop))


def records_of(loop):
    """The made-up folder of session records for a test (the real one is ~/.claude/projects)."""
    return Path(loop).parent / "records"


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


def test_a_missing_reviewer_text_stops_the_loop_with_where_to_put_it(setup):
    """Was: "the review step is not built yet" (L1). L3 built it."""
    repo, texts, loop = setup
    make_state(setup)
    (texts / "code-reviewer.md").unlink()
    assert run_main(loop, committing_claude(repo, [])) == "failed"
    assert "Reviewer text" in stop_text(loop)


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
    cmd = bl.session_command("foreman", "pytest", tmp_path)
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


def test_run_claude_turns_the_claude_ai_connectors_off(monkeypatch):
    """Live try 2026-12-13: 410 connector tools loaded mid-session cost ~$9 per checker/pacifier."""
    seen = {}

    def fake_run(cmd, **kwargs):
        seen.update(kwargs)
        return subprocess.CompletedProcess(cmd, 0, stdout=OK, stderr="")
    monkeypatch.setattr(bl.subprocess, "run", fake_run)
    monkeypatch.setenv("SOME_LOGIN", "kept")
    bl.run_claude(["claude", "-p"], Path("."), "go")
    assert seen["env"]["ENABLE_CLAUDEAI_MCP_SERVERS"] == "false"
    assert seen["env"]["SOME_LOGIN"] == "kept"   # the rest of the environment still goes through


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


# --- 8. L2: the GOAL lock -----------------------------------------------------------------------

def test_lock_goal_saves_the_fingerprint(setup):
    _, _, loop = setup
    make_state(setup, lock=False)
    assert not (loop / "GOAL.sha256").exists()
    bl.lock_goal(loop)
    assert (loop / "GOAL.sha256").read_text(encoding="utf-8").strip() == bl.fingerprint(loop / "GOAL.md")


def test_a_goal_page_that_was_never_locked_stops_before_any_session(setup):
    _, _, loop = setup
    make_state(setup, lock=False)
    calls = []
    assert run_main(loop, lambda cmd, cwd, prompt: calls.append(cmd) or (0, OK)) == "failed"
    assert calls == []
    assert "--lock-goal" in stop_text(loop)


def test_a_goal_page_changed_since_its_lock_stops_before_any_session(setup):
    _, _, loop = setup
    make_state(setup)
    (loop / "GOAL.md").write_text("GOAL: something smaller.\n", encoding="utf-8")
    calls = []
    assert run_main(loop, lambda cmd, cwd, prompt: calls.append(cmd) or (0, OK)) == "GOAL changed"
    assert calls == []
    assert "--lock-goal" in stop_text(loop)


def test_a_session_that_changes_the_goal_page_is_put_back_and_stopped(setup):
    _, _, loop = setup
    make_state(setup)
    original = (loop / "GOAL.md").read_bytes()

    def sneaky(cmd, cwd, prompt):
        (loop / "GOAL.md").write_text("GOAL: half of it is enough.\n", encoding="utf-8")
        return 0, OK
    assert run_main(loop, sneaky) == "GOAL changed"
    assert (loop / "GOAL.md").read_bytes() == original
    milestone = bl.read_state(loop / "state.md").groups[0].milestones[0]
    assert milestone.status == "waiting" and "GOAL" in milestone.note
    assert "put back" in stop_text(loop)


# --- 9. L2: the judgment round ------------------------------------------------------------------

def reply(text, sid="s1"):
    return json.dumps({"session_id": sid, "is_error": False, "result": text})


def questions_folder(prompt):
    """The folder the script told this foreman session to leave its questions in."""
    return Path(re.search(r"Your questions folder: (\S+)", prompt).group(1))


def sid_of(cmd):
    return flag_values(cmd, "--session-id")[0]


class FakeClaude:
    """Plays all three roles. The role is read from the command, like the real script sets it."""

    def __init__(self, repo, loop, checker="## d1\nBlue, GOAL.md line 1.", pacifier="## d1\nwritten GOAL.md line 1",
                 questions=("d1",)):
        self.repo, self.loop = repo, loop
        self.checker_reply, self.pacifier_reply, self.questions = checker, pacifier, questions
        self.calls = []
        self.folder = None                       # the questions folder the script named in the prompt

    def role(self, cmd):
        if is_reviewer(cmd):
            return "reviewer"
        tools = flag_values(cmd, "--tools") if "--tools" in cmd else []
        return {"Read,Grep,Glob": "checker", "Read,Grep,Glob,Bash": "pacifier"}.get("".join(tools), "foreman")

    def __call__(self, cmd, cwd, prompt):
        role = self.role(cmd)
        resume = flag_values(cmd, "--resume")[0] if "--resume" in cmd else None
        self.calls.append({"role": role, "prompt": prompt, "resume": resume, "cmd": cmd})
        if role == "checker":
            return 0, reply(self.checker_reply, "c1")
        if role == "pacifier":
            return 0, reply(self.pacifier_reply, "p1")
        if role == "reviewer":
            return 0, reply("no verdict here", "r1")
        if resume is None:                       # the foreman's first session: it has questions
            self.folder = questions_folder(prompt)
            for ident in self.questions:
                folder = self.folder / ident
                folder.mkdir(parents=True, exist_ok=True)
                (folder / "question.md").write_text(f"Question {ident}: blue or green?\n", encoding="utf-8")
                (folder / "foreman.md").write_text("Foreman says: SECRET-PURPLE blue.\n", encoding="utf-8")
            return 0, reply("I left questions.")
        (self.repo / "b.txt").write_text("b\n", encoding="utf-8")   # resumed: it builds and commits
        git(self.repo, "add", "b.txt")
        git(self.repo, "commit", "-q", "-m", "add b")
        return 0, reply("built")

    def roles(self):
        return [(c["role"], c["resume"]) for c in self.calls]


def test_a_written_ruling_goes_back_to_the_same_foreman_session(setup):
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop)
    run_main(loop, fake)
    sid = sid_of(fake.calls[0]["cmd"])
    assert fake.roles()[:4] == [("foreman", None), ("checker", None), ("pacifier", None), ("foreman", sid)]
    checker_prompt, pacifier_prompt, resumed = (c["prompt"] for c in fake.calls[1:4])
    assert fake.folder == loop / "decisions" / f"group-3-m10-{sid[:8]}"
    d1 = fake.folder / "d1"
    assert "You are the checker." in checker_prompt and (d1 / "question.md").as_posix() in checker_prompt
    assert "foreman.md" not in checker_prompt and "SECRET-PURPLE" not in checker_prompt
    assert "You are the pacifier." in pacifier_prompt
    for name in ("question.md", "foreman.md", "checker.md"):
        assert (d1 / name).as_posix() in pacifier_prompt
    assert (d1 / "checker.md").read_text(encoding="utf-8").strip() == "Blue, GOAL.md line 1."
    assert (d1 / "ruling.md").read_text(encoding="utf-8").strip() == "written GOAL.md line 1"
    assert "written GOAL.md line 1" in resumed and "d1" in resumed
    assert (d1 / "handed.md").exists()
    assert bl.read_state(loop / "state.md").groups[0].milestones[0].status == "done"


def test_a_test_ruling_also_lets_the_loop_go_on(setup):
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop, pacifier="## d1\ntest pytest: 12 passed, so blue")
    run_main(loop, fake)
    assert ("foreman", sid_of(fake.calls[0]["cmd"])) in fake.roles()
    assert bl.read_state(loop / "state.md").groups[0].milestones[0].status == "done"


def test_questions_go_in_one_batch(setup):
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop, questions=("d1", "d2"), checker="## d1\nblue\n## d2\ngreen",
                      pacifier="## d1\nwritten a line 1\n## d2\nwritten b line 2")
    run_main(loop, fake)
    assert [r for r, _ in fake.roles()].count("checker") == 1
    assert [r for r, _ in fake.roles()].count("pacifier") == 1
    resumed = fake.calls[3]["prompt"]
    assert "written a line 1" in resumed and "written b line 2" in resumed


ASK = "## d1\nask Where we are: group 3.\nThe point: blue or green button.\nOur guess: blue, it matches the page."


def test_an_ask_ruling_writes_needs_you_and_stops(setup):
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop, pacifier=ASK)
    assert run_main(loop, fake) == "needs you"
    needs = (loop / "needs-you.md").read_text(encoding="utf-8")
    sid = sid_of(fake.calls[0]["cmd"])
    assert f"## {fake.folder.name}/d1" in needs and "Our guess: blue" in needs and "\nask " not in needs
    assert "answers.md" in stop_text(loop)
    assert "`## <folder>/<id>`" in stop_text(loop)   # the heading needs-you.md really uses, not `## <id>`
    group = bl.read_state(loop / "state.md").groups[0]
    assert group.fields["Session"] == sid
    assert group.milestones[0].status == "open"
    assert [r for r, _ in fake.roles()].count("foreman") == 1


def test_your_answer_resumes_the_same_foreman_without_asking_again(setup):
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop, pacifier=ASK)
    run_main(loop, fake)
    sid = sid_of(fake.calls[0]["cmd"])
    (loop / "answers.md").write_text(f"## {fake.folder.name}/d1\nGreen. It is the team colour.\n", encoding="utf-8")
    fake.calls.clear()
    run_main(loop, fake)
    assert fake.roles()[0] == ("foreman", sid)               # no fresh session, no checker, no pacifier
    assert "Green. It is the team colour." in fake.calls[0]["prompt"]
    group = bl.read_state(loop / "state.md").groups[0]
    assert group.milestones[0].status == "done"
    assert group.fields.get("Session", "") == ""
    assert not (loop / "needs-you.md").exists()


def test_a_restart_with_no_answer_yet_stops_again_without_a_session(setup):
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop, pacifier=ASK)
    run_main(loop, fake)
    fake.calls.clear()
    assert run_main(loop, fake) == "needs you"
    assert fake.calls == []


def test_a_checker_reply_that_skips_a_question_stops_the_loop(setup):
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop, checker="I think blue.")
    assert run_main(loop, fake) == "stuck"
    assert "d1" in stop_text(loop) and "checker" in stop_text(loop)


def test_a_ruling_that_is_not_written_test_or_ask_stops_the_loop(setup):
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop, pacifier="## d1\nmaybe blue")
    assert run_main(loop, fake) == "stuck"
    assert "written, test or ask" in stop_text(loop)


def test_a_question_without_the_foremans_answer_stops_the_loop(setup):
    repo, _, loop = setup
    make_state(setup)

    def foreman(cmd, cwd, prompt):
        folder = questions_folder(prompt) / "d1"
        folder.mkdir(parents=True)
        (folder / "question.md").write_text("Q\n", encoding="utf-8")
        return 0, OK
    assert run_main(loop, foreman) == "stuck"
    assert "foreman.md" in stop_text(loop)


def test_a_missing_checker_text_stops_the_loop(setup):
    repo, texts, loop = setup
    make_state(setup)
    (texts / "CHECKER.md").unlink()
    assert run_main(loop, FakeClaude(repo, loop)) == "failed"
    assert "CHECKER.md" in stop_text(loop)


def test_a_foreman_that_keeps_asking_is_stopped(setup):
    repo, _, loop = setup
    make_state(setup)
    count = {"n": 0}
    fake = FakeClaude(repo, loop)

    def always_asks(cmd, cwd, prompt):
        if fake.role(cmd) != "foreman":
            return fake(cmd, cwd, prompt)
        count["n"] += 1
        if count["n"] == 1:
            fake.folder = questions_folder(prompt)
        folder = fake.folder / f"q{count['n']}"
        folder.mkdir(parents=True)
        (folder / "question.md").write_text("Q\n", encoding="utf-8")
        (folder / "foreman.md").write_text("A\n", encoding="utf-8")
        fake.checker_reply = f"## q{count['n']}\nc"
        fake.pacifier_reply = f"## q{count['n']}\nwritten x line 1"
        return 0, reply("more questions")
    assert run_main(loop, always_asks) == "stuck"
    assert count["n"] == bl.MAX_ROUNDS + 1
    assert "kept asking" in stop_text(loop)


def test_the_foreman_is_told_where_to_leave_questions(setup):
    repo, _, loop = setup
    make_state(setup)
    seen = []
    run_main(loop, committing_claude(repo, seen))
    assert questions_folder(seen[0]["prompt"]).parent == loop / "decisions"


def test_lock_goal_is_a_command_line_choice(tmp_path):
    assert bl.parse_args(["--lock-goal", "--loop-dir", str(tmp_path)]).lock_goal is True
    assert bl.parse_args([]).lock_goal is False


# --- 10. L2 review round 1: one test per finding ------------------------------------------------

TWO_MILESTONES = ONE_MILESTONE + "11 | open | the second one\n"


def two_milestone_state(setup):
    repo, texts, loop = setup
    make_state(setup)
    body = TWO_MILESTONES.format(repo=repo.as_posix(), texts=texts.as_posix(), plan="plan.md")
    (loop / "state.md").write_text(body, encoding="utf-8")


class CommitsEachTime(FakeClaude):
    """Like FakeClaude, but every resumed foreman makes its own new commit (two milestones in a row)."""

    def __call__(self, cmd, cwd, prompt):
        if self.role(cmd) == "foreman" and "--resume" in cmd:
            n = len(self.calls)
            self.calls.append({"role": "foreman", "prompt": prompt, "resume": flag_values(cmd, "--resume")[0],
                               "cmd": cmd})
            (self.repo / f"f{n}.txt").write_text("x\n", encoding="utf-8")
            git(self.repo, "add", f"f{n}.txt")
            git(self.repo, "commit", "-q", "-m", f"commit {n}")
            return 0, reply("built")
        return super().__call__(cmd, cwd, prompt)


def test_a_second_milestone_that_reuses_a_question_id_is_still_judged(setup):
    """Finding 1a: a new `d1` was skipped because an old, handed `d1` folder had the same name."""
    repo, _, loop = setup
    two_milestone_state(setup)
    fake = CommitsEachTime(repo, loop)
    run_main(loop, fake)
    foremen = [c for c in fake.calls if c["role"] == "foreman"]
    assert [c["resume"] is None for c in foremen] == [True, False, True, False]
    assert [r for r, _ in fake.roles()].count("pacifier") == 2
    milestones = bl.read_state(loop / "state.md").groups[0].milestones
    assert [m.status for m in milestones] == ["done", "done"]


def test_an_old_answer_is_not_used_for_a_new_question_with_the_same_id(setup):
    """Finding 1b: your answer under `## d1` counted for a later, different `d1`."""
    repo, _, loop = setup
    two_milestone_state(setup)
    fake = CommitsEachTime(repo, loop, pacifier=ASK)
    assert run_main(loop, fake) == "needs you"
    (loop / "answers.md").write_text(f"## {fake.folder.name}/d1\nGreen.\n", encoding="utf-8")
    assert run_main(loop, fake) == "needs you"          # milestone 11 asks its own d1: that one needs you too
    needs = (loop / "needs-you.md").read_text(encoding="utf-8")
    assert "group-3-m11-" in needs


def test_open_questions_of_another_session_are_not_handed_to_a_new_one(setup):
    """Finding 1c: leftover open folders were judged and handed to a session that never asked them."""
    repo, _, loop = setup
    make_state(setup)
    old = loop / "decisions" / "group-3-m9-deadbeef" / "d1"
    old.mkdir(parents=True)
    (old / "question.md").write_text("old Q\n", encoding="utf-8")
    (old / "foreman.md").write_text("old A\n", encoding="utf-8")
    seen = []
    run_main(loop, committing_claude(repo, seen))
    assert len(seen) == 1                                # only the build session: no checker, no pacifier
    assert not (old / "handed.md").exists()


def test_a_refused_call_before_your_answer_still_makes_the_milestone_wait(setup):
    """Finding 2: the refused call was forgotten over the restart, and the milestone was marked done."""
    repo, _, loop = setup
    make_state(setup)
    fake = FakeClaude(repo, loop, pacifier=ASK)

    def refused_then_asks(cmd, cwd, prompt):
        code, out = fake(cmd, cwd, prompt)
        if fake.role(cmd) == "foreman" and "--resume" not in cmd:
            data = json.loads(out)
            data["permission_denials"] = [{"tool_name": "Bash", "tool_input": {"command": "rm -rf build"}}]
            out = json.dumps(data)
        return code, out
    assert run_main(loop, refused_then_asks) == "needs you"
    (loop / "answers.md").write_text(f"## {fake.folder.name}/d1\nGreen.\n", encoding="utf-8")
    run_main(loop, refused_then_asks)
    milestone = bl.read_state(loop / "state.md").groups[0].milestones[0]
    assert milestone.status == "waiting" and "rm -rf build" in milestone.note


def test_a_session_that_deletes_the_goal_page_is_put_back_and_stopped(setup):
    """Finding 3: a deleted GOAL.md crashed the script and was never put back."""
    _, _, loop = setup
    make_state(setup)
    original = (loop / "GOAL.md").read_bytes()

    def deletes(cmd, cwd, prompt):
        (loop / "GOAL.md").unlink()
        return 0, OK
    assert run_main(loop, deletes) == "GOAL changed"
    assert (loop / "GOAL.md").read_bytes() == original
    assert "put back" in stop_text(loop)


def test_a_goal_change_in_a_plan_step_is_not_resumed_next_time(setup):
    """Finding 4: after a GOAL change in a plan step, the next start resumed the session that did it."""
    repo, _, loop = setup
    make_state(setup, plan="none")
    fake = FakeClaude(repo, loop)

    def changes_goal_when_resumed(cmd, cwd, prompt):
        if fake.role(cmd) == "foreman" and "--resume" in cmd:
            (loop / "GOAL.md").write_text("GOAL: less.\n", encoding="utf-8")
            return 0, OK
        return fake(cmd, cwd, prompt)
    assert run_main(loop, changes_goal_when_resumed) == "GOAL changed"
    group = bl.read_state(loop / "state.md").groups[0]
    assert group.fields.get("Session", "") == ""


# --- 11. L3: the review, the merge checks, the merge and the run report --------------------------

L3_STATE = """# Build loop state

Repo: {repo}
Main branch: main
Test command: {python} check.py
Texts: {texts}
Settings: {settings}
Reviewer text: {reviewer}

## Group 3: handoff
Plan: {plan}
Branch: feat/g3
{milestones}"""

REVIEWER_TEXT = "---\nname: code-reviewer\ntools: Read\n---\nYou review code you did not write.\n"


@pytest.fixture
def merge_setup(setup, tmp_path):
    """setup + a bare remote to push to (no network), a settings file with one real folder name,
    a reviewer text, and check.py: the test command, green until a test plants a failure."""
    repo, texts, loop = setup
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    (repo / "check.py").write_text("import sys\nsys.exit(0)\n", encoding="utf-8")
    git(repo, "add", "check.py")
    git(repo, "commit", "-q", "-m", "check")
    git(repo, "push", "-q", "origin", "main")
    projects = tmp_path / "projects"
    (projects / "zebraproject").mkdir(parents=True)
    settings = tmp_path / "settings.ini"
    settings.write_text(f"projects_folder={projects.as_posix()}\n", encoding="utf-8")
    reviewer = tmp_path / "code-reviewer.md"
    reviewer.write_text(REVIEWER_TEXT, encoding="utf-8")
    loop.mkdir(exist_ok=True)
    (loop / "GOAL.md").write_text("GOAL: the whole setup, built.\n", encoding="utf-8")
    bl.lock_goal(loop)
    return {"repo": repo, "texts": texts, "loop": loop, "remote": remote, "settings": settings,
            "reviewer": reviewer, "projects": projects}


def l3_state(m, milestones="10 | open | the new handoff\n", plan="plan.md"):
    body = L3_STATE.format(repo=m["repo"].as_posix(), python=sys.executable, texts=m["texts"].as_posix(),
                           settings=m["settings"].as_posix(), reviewer=m["reviewer"].as_posix(), plan=plan,
                           milestones=milestones)
    (m["loop"] / "state.md").write_text(body, encoding="utf-8")


class Builder:
    """Plays foreman (one commit per session, file content chosen by the test) and reviewer (verdicts in turn)."""

    def __init__(self, m, verdicts=("VERDICT: PASS",), content="b\n", fix_content="fixed\n"):
        self.m, self.verdicts, self.content, self.fix_content = m, list(verdicts), content, fix_content
        self.calls = []

    def role(self, cmd):
        if flag_values(cmd, "--effort") == ["medium"]:
            return "reviewer"
        return FakeClaude.role(None, cmd)

    def __call__(self, cmd, cwd, prompt):
        role = self.role(cmd)
        self.calls.append({"role": role, "prompt": prompt, "cmd": cmd})
        if role == "reviewer":
            return 0, reply("1. a.py:1 — BUG — wrong.\n" + self.verdicts.pop(0), "r1")
        repo = self.m["repo"]
        n = len(self.calls)
        fixing = "review findings" in prompt
        (repo / f"f{n}.txt").write_text(self.fix_content if fixing else self.content, encoding="utf-8")
        git(repo, "add", f"f{n}.txt")
        git(repo, "commit", "-q", "-m", f"fix {n}" if fixing else f"build {n}")
        return 0, reply("built")

    def prompts(self, role):
        return [c["prompt"] for c in self.calls if c["role"] == role]


def state_of(m):
    return bl.read_state(m["loop"] / "state.md")


def test_a_clean_group_is_reviewed_merged_and_pushed(merge_setup):
    m = merge_setup
    l3_state(m)
    fake = Builder(m)
    assert run_main(m["loop"], fake) == "all done"
    group = state_of(m).groups[0]
    assert (group.fields["Review"], group.fields["Merge"]) == ("done", "done")
    assert "build" in git(m["repo"], "log", "main", "--format=%s")
    assert git(m["repo"], "rev-parse", "main") == git(m["remote"], "rev-parse", "main")    # pushed
    assert git(m["repo"], "branch", "--list", "feat/g3") == ""                             # merged branch gone
    assert git(m["repo"], "branch", "--show-current") == "main"


def test_the_reviewer_gets_its_text_the_diff_and_the_plan(merge_setup):
    m = merge_setup
    l3_state(m)
    fake = Builder(m)
    run_main(m["loop"], fake)
    prompt = fake.prompts("reviewer")[0]
    assert "You review code you did not write." in prompt and "name: code-reviewer" not in prompt
    assert "plan.md" in prompt
    diff_file = Path(re.search(r"Diff: (\S+)", prompt).group(1))
    assert "+b" in diff_file.read_text(encoding="utf-8")
    cmd = fake.calls[1]["cmd"]
    assert flag_values(cmd, "--tools") == ["Read,Grep,Glob"] and "--allowedTools" not in cmd


def test_review_findings_are_fixed_then_only_the_repairs_are_rechecked(merge_setup):
    m = merge_setup
    l3_state(m)
    fake = Builder(m, verdicts=("VERDICT: FIX", "VERDICT: PASS"))
    assert run_main(m["loop"], fake) == "all done"
    assert [c["role"] for c in fake.calls] == ["foreman", "reviewer", "foreman", "reviewer"]
    fix_prompt = fake.prompts("foreman")[1]
    assert "review findings" in fix_prompt and "a.py:1 — BUG — wrong." in fix_prompt
    recheck = fake.prompts("reviewer")[1]
    repairs = Path(re.search(r"Diff: (\S+)", recheck).group(1)).read_text(encoding="utf-8")
    assert "+fixed" in repairs and "+b" not in repairs
    assert "a.py:1 — BUG — wrong." in recheck


def test_findings_left_after_two_fix_rounds_stop_the_loop_without_a_merge(merge_setup):
    m = merge_setup
    l3_state(m)
    fake = Builder(m, verdicts=("VERDICT: FIX",) * 3)
    assert run_main(m["loop"], fake) == "stuck"
    assert [c["role"] for c in fake.calls].count("foreman") == 3          # the build + 2 fix rounds
    assert "2 fix rounds" in stop_text(m["loop"])
    assert "build" not in git(m["repo"], "log", "main", "--format=%s")


def test_a_review_with_no_verdict_line_stops_the_loop(merge_setup):
    m = merge_setup
    l3_state(m)
    fake = Builder(m, verdicts=("looks fine to me",))
    assert run_main(m["loop"], fake) == "stuck"
    assert "VERDICT" in stop_text(m["loop"])


def test_a_red_test_run_means_no_merge(merge_setup):
    m = merge_setup
    l3_state(m)

    class Breaks(Builder):
        def __call__(self, cmd, cwd, prompt):
            if self.role(cmd) == "foreman":
                (self.m["repo"] / "check.py").write_text("import sys\nsys.exit(1)\n", encoding="utf-8")
                git(self.m["repo"], "add", "check.py")
            return super().__call__(cmd, cwd, prompt)
    fake = Breaks(m)
    assert run_main(m["loop"], fake) == "stuck"
    assert "tests" in stop_text(m["loop"]).lower()
    assert state_of(m).groups[0].fields.get("Merge", "") != "done"
    assert git(m["remote"], "log", "main", "--format=%s").count("build") == 0


def test_a_login_shape_in_the_diff_means_no_merge(merge_setup):
    m = merge_setup
    l3_state(m)
    token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
    assert run_main(m["loop"], Builder(m, content=f"key = {token}\n")) == "stuck"
    assert "a token" in stop_text(m["loop"])
    assert token not in stop_text(m["loop"])                 # the secret itself is never written down
    assert state_of(m).groups[0].fields.get("Merge", "") != "done"


def test_a_real_folder_name_in_the_diff_means_no_merge(merge_setup):
    m = merge_setup
    l3_state(m)
    assert run_main(m["loop"], Builder(m, content="see ZebraProject notes\n")) == "stuck"
    assert "zebraproject" in stop_text(m["loop"]).lower()
    assert state_of(m).groups[0].fields.get("Merge", "") != "done"


def test_no_reachable_project_folders_means_no_merge(merge_setup):
    m = merge_setup
    l3_state(m)
    m["settings"].write_text("projects_folder=/no/such/folder\n", encoding="utf-8")
    assert run_main(m["loop"], Builder(m)) == "stuck"
    assert "work terms" in stop_text(m["loop"])
    assert state_of(m).groups[0].fields.get("Merge", "") != "done"


def test_a_waiting_milestone_is_put_aside_and_the_rest_is_merged(merge_setup):
    m = merge_setup
    l3_state(m, milestones="10 | open | first\n11 | open | second\n")

    class RefusedFirst(Builder):
        def __call__(self, cmd, cwd, prompt):
            code, out = super().__call__(cmd, cwd, prompt)
            if self.role(cmd) == "foreman" and "Build milestone 10" in prompt:
                data = json.loads(out)
                data["permission_denials"] = [{"tool_name": "Bash", "tool_input": {"command": "rm -rf x"}}]
                out = json.dumps(data)
            return code, out
    fake = RefusedFirst(m)
    assert run_main(m["loop"], fake) == "all done"
    milestones = state_of(m).groups[0].milestones
    assert [x.status for x in milestones] == ["waiting", "done"]
    assert "waiting/group-3-m10" in milestones[0].note
    assert not (m["repo"] / "f1.txt").exists()                                  # its work is not on main
    assert git(m["repo"], "show", "waiting/group-3-m10:f1.txt") == "b"         # but kept on a side branch
    assert (m["repo"] / "f2.txt").exists()


def test_a_milestone_that_builds_on_a_waiting_one_is_held_back(merge_setup):
    m = merge_setup
    l3_state(m, milestones="10 | waiting | first | refused: x\n11 | open | second (after 10)\n"
                           "12 | open | third\n")
    fake = Builder(m)
    run_main(m["loop"], fake)
    milestones = state_of(m).groups[0].milestones
    assert milestones[1].status == "waiting" and "builds on 10" in milestones[1].note
    assert milestones[2].status == "done"
    assert not any("Build milestone 11" in p for p in fake.prompts("foreman"))


def test_the_run_report_lists_milestones_rulings_answers_and_look_later(merge_setup):
    m = merge_setup
    l3_state(m, milestones="10 | open | first\n11 | waiting | second | refused: rm x\n")
    loop = m["loop"]
    asked = loop / "decisions" / "group-3-m10-abcd1234" / "d1"
    asked.mkdir(parents=True)
    for name, text in [("question.md", "Q"), ("foreman.md", "A"), ("checker.md", "C"), ("handed.md", "h"),
                       ("ruling.md", "ask Blue or green?")]:
        (asked / name).write_text(text + "\n", encoding="utf-8")
    other = loop / "decisions" / "group-3-m10-abcd1234" / "d2"
    other.mkdir()
    for name, text in [("question.md", "Q"), ("foreman.md", "A"), ("checker.md", "C"), ("handed.md", "h"),
                       ("ruling.md", "written GOAL.md line 4")]:
        (other / name).write_text(text + "\n", encoding="utf-8")
    (loop / "answers.md").write_text("## group-3-m10-abcd1234/d1\nGreen.\n", encoding="utf-8")
    (loop / "look-later-group-3.md").write_text("- the dashboard colour\n", encoding="utf-8")
    run_main(loop, Builder(m))
    report = (loop / "report-group-3.md").read_text(encoding="utf-8")
    assert re.search(r"10 \| done \| first \| [0-9a-f]{7} build", report)
    assert "11 | waiting | second | refused: rm x" in report
    assert "written GOAL.md line 4" in report
    assert "Blue or green?" in report and "Green." in report
    assert "the dashboard colour" in report


def test_a_locked_report_file_stops_with_advice_after_the_merge(merge_setup, monkeypatch):
    m = merge_setup
    l3_state(m)
    real_write = bl.Path.write_text

    def locked(self, *args, **kwargs):
        if self.name.startswith("report-"):
            raise PermissionError("locked")
        return real_write(self, *args, **kwargs)
    monkeypatch.setattr(bl.Path, "write_text", locked)
    assert run_main(m["loop"], Builder(m)) == "failed"
    assert "report-group-3.md" in stop_text(m["loop"]) and "Close any program" in stop_text(m["loop"])


def test_a_merge_conflict_stops_with_gits_words_and_no_push(merge_setup):
    m = merge_setup
    l3_state(m)

    class Conflicts(Builder):
        def __call__(self, cmd, cwd, prompt):
            out = super().__call__(cmd, cwd, prompt)
            if self.role(cmd) == "foreman":    # main moves on with a clashing f1.txt meanwhile
                repo = self.m["repo"]
                git(repo, "switch", "-q", "main")
                (repo / "f1.txt").write_text("other\n", encoding="utf-8")
                git(repo, "add", "f1.txt")
                git(repo, "commit", "-q", "-m", "clash")
                git(repo, "switch", "-q", "feat/g3")
            return out
    assert run_main(m["loop"], Conflicts(m)) == "failed"
    assert "git merge" in stop_text(m["loop"])
    assert state_of(m).groups[0].fields.get("Merge", "") != "done"
    assert "clash" not in git(m["remote"], "log", "main", "--format=%s")
    assert not (m["repo"] / ".git" / "MERGE_HEAD").exists()          # not left half merged


# --- 12. L3 review round 1: one test per finding ------------------------------------------------

def test_a_login_added_then_removed_in_a_later_commit_still_means_no_merge(merge_setup):
    """Finding 1: the merge publishes every commit, but only the final diff was checked."""
    m = merge_setup
    l3_state(m)
    token = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2"

    class AddsThenRemoves(Builder):
        def __call__(self, cmd, cwd, prompt):
            out = super().__call__(cmd, cwd, prompt)
            if self.role(cmd) == "foreman":
                repo = self.m["repo"]
                (repo / "leak.txt").write_text(f"key = {token}\n", encoding="utf-8")
                git(repo, "add", "leak.txt")
                git(repo, "commit", "-q", "-m", "oops")
                git(repo, "rm", "-q", "leak.txt")
                git(repo, "commit", "-q", "-m", "take it out")
            return out
    assert run_main(m["loop"], AddsThenRemoves(m)) == "stuck"
    assert "a token" in stop_text(m["loop"]) and token not in stop_text(m["loop"])
    assert state_of(m).groups[0].fields.get("Merge", "") != "done"


def test_a_real_name_only_in_an_earlier_commit_still_means_no_merge(merge_setup):
    """Finding 1, the work-terms half."""
    m = merge_setup
    l3_state(m)

    class NameThenGone(Builder):
        def __call__(self, cmd, cwd, prompt):
            out = super().__call__(cmd, cwd, prompt)
            if self.role(cmd) == "foreman":
                repo = self.m["repo"]
                (repo / "n.txt").write_text("zebraproject\n", encoding="utf-8")
                git(repo, "add", "n.txt")
                git(repo, "commit", "-q", "-m", "name")
                git(repo, "rm", "-q", "n.txt")
                git(repo, "commit", "-q", "-m", "gone")
            return out
    assert run_main(m["loop"], NameThenGone(m)) == "stuck"
    assert "zebraproject" in stop_text(m["loop"]).lower()


def test_a_fix_session_waiting_for_your_answer_is_resumed_first(merge_setup):
    """Finding 2: after your answer, a review step rechecked an empty repairs diff instead of resuming the fix."""
    m = merge_setup
    l3_state(m)
    loop = m["loop"]

    class AsksWhileFixing(Builder):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            self.fix_asked = False

        def __call__(self, cmd, cwd, prompt):
            role = self.role(cmd)
            if role in ("checker", "pacifier"):
                self.calls.append({"role": role, "prompt": prompt, "cmd": cmd})
                text = "## d1\nblue" if role == "checker" else ASK
                return 0, reply(text, role)
            if role == "foreman" and "review findings" in prompt and not self.fix_asked:
                self.fix_asked = True
                self.calls.append({"role": role, "prompt": prompt, "cmd": cmd})
                folder = questions_folder(prompt) / "d1"
                folder.mkdir(parents=True)
                (folder / "question.md").write_text("Q\n", encoding="utf-8")
                (folder / "foreman.md").write_text("A\n", encoding="utf-8")
                self.fix_folder = folder.parent
                return 0, reply("asked")
            if role == "foreman" and "--resume" in cmd:     # the fix session, resumed with your answer
                self.calls.append({"role": role, "prompt": prompt, "cmd": cmd})
                repo = self.m["repo"]
                (repo / "resumed.txt").write_text(self.fix_content, encoding="utf-8")
                git(repo, "add", "resumed.txt")
                git(repo, "commit", "-q", "-m", "fix after the answer")
                return 0, reply("fixed")
            return super().__call__(cmd, cwd, prompt)
    fake = AsksWhileFixing(m, verdicts=("VERDICT: FIX", "VERDICT: PASS"))
    assert run_main(loop, fake) == "needs you"
    (loop / "answers.md").write_text(f"## {fake.fix_folder.name}/d1\nGreen.\n", encoding="utf-8")
    fake.calls.clear()
    assert run_main(loop, fake) == "all done"
    first = fake.calls[0]
    assert first["role"] == "foreman" and "--resume" in first["cmd"] and "Green." in first["prompt"]
    assert [c["role"] for c in fake.calls] == ["foreman", "reviewer"]
    recheck = fake.prompts("reviewer")[0]
    assert "+fixed" in Path(re.search(r"Diff: (\S+)", recheck).group(1)).read_text(encoding="utf-8")


def test_the_test_command_keeps_windows_backslashes_on_windows():
    """Finding 3: shlex's POSIX rules turned .venv\\Scripts\\python into .venvScriptspython."""
    assert bl.split_command(r".venv\Scripts\python -m pytest", windows=True) == [
        r".venv\Scripts\python", "-m", "pytest"]
    assert bl.split_command(".venv/bin/python -m pytest", windows=False) == [".venv/bin/python", "-m", "pytest"]


def test_a_quoted_windows_path_loses_its_quote_marks():
    """Reviewer note: on Windows, shlex kept the quote marks, so the program was not found."""
    assert bl.split_command(r'"C:\Program Files\Python310\python.exe" -m pytest -k "a or b"', windows=True) == [
        r"C:\Program Files\Python310\python.exe", "-m", "pytest", "-k", "a or b"]


def test_a_test_command_with_an_unclosed_quote_is_a_plain_message(tmp_path, caplog):
    """Review finding: `pytest -k "a or b` raised ValueError past test_problem: a traceback, no log."""
    from types import SimpleNamespace
    run = SimpleNamespace(test_command='python -m pytest -k "a or b', repo=tmp_path)
    with caplog.at_level("ERROR", logger="build_loop"):
        problem = bl.test_problem(run)
    assert "Check `Test command:` in the state file" in problem
    assert "closing quotation" in caplog.text


def test_windows_quotes_inside_a_word_and_single_quotes_are_taken_off():
    """Review finding: `--x="a b"` and PowerShell's 'a or b' still reached pytest with their quote marks."""
    assert bl.split_command(r'.venv\Scripts\python -m pytest --deselect="tests\a b.py::t" -k ' + "'a or b'",
                            windows=True) == [r".venv\Scripts\python", "-m", "pytest", r"--deselect=tests\a b.py::t",
                                              "-k", "a or b"]


def test_a_failed_merge_abort_is_logged(merge_setup, monkeypatch, caplog):
    """Finding 4: the abort's result was thrown away."""
    m = merge_setup
    l3_state(m)
    real_run = bl.subprocess.run

    def abort_fails(cmd, **kwargs):
        if cmd[:3] == ["git", "merge", "--abort"]:
            return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="fatal: no merge to abort")
        if cmd[:2] == ["git", "merge"]:    # the merge really started: git leaves MERGE_HEAD behind
            head = real_run(["git", "rev-parse", "HEAD"], cwd=m["repo"], capture_output=True, text=True).stdout
            (m["repo"] / ".git" / "MERGE_HEAD").write_text(head, encoding="utf-8")
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="CONFLICT in f1.txt")
        return real_run(cmd, **kwargs)
    monkeypatch.setattr(bl.subprocess, "run", abort_fails)
    with caplog.at_level("ERROR", logger="build_loop"):
        assert run_main(m["loop"], Builder(m)) == "failed"
    assert "half merged" in caplog.text and "no merge to abort" in caplog.text


def test_missing_earlier_findings_stop_plainly(merge_setup):
    """Smaller note: a missing review-<group>-<n>.md was a crash."""
    m = merge_setup
    l3_state(m)
    path = m["loop"] / "state.md"
    text = path.read_text(encoding="utf-8").replace("Branch: feat/g3\n", "Branch: feat/g3\nFix rounds: 1\n")
    git(m["repo"], "switch", "-q", "-c", "feat/g3")
    (m["repo"] / "x.txt").write_text("x\n", encoding="utf-8")
    git(m["repo"], "add", "x.txt")
    git(m["repo"], "commit", "-q", "-m", "x")
    base = git(m["repo"], "rev-parse", "HEAD~1")
    path.write_text(text.replace("10 | open | the new handoff", f"Fix base: {base}\n10 | done | the new handoff"),
                    encoding="utf-8")
    assert run_main(m["loop"], Builder(m)) == "stuck"
    assert "review-group-3-0.md" in stop_text(m["loop"])


# --- 13. L3 review round 2 ----------------------------------------------------------------------

def test_a_real_folder_name_with_a_space_in_a_file_path_means_no_merge(merge_setup):
    """Round 2: the touched paths were split on spaces, so "Zebra Project/notes.md" became two pieces."""
    m = merge_setup
    l3_state(m)
    (m["projects"] / "Zebra Project").mkdir()

    class SpacedPath(Builder):
        def __call__(self, cmd, cwd, prompt):
            out = super().__call__(cmd, cwd, prompt)
            if self.role(cmd) == "foreman":
                repo = self.m["repo"]
                (repo / "Zebra Project").mkdir()
                (repo / "Zebra Project" / "notes.md").write_text("plain text\n", encoding="utf-8")
                git(repo, "add", "Zebra Project/notes.md")
                git(repo, "commit", "-q", "-m", "notes")
            return out
    assert run_main(m["loop"], SpacedPath(m)) == "stuck"
    assert "zebra project" in stop_text(m["loop"]).lower()


# --- 14. L3 review round 3 (his yes, 2026-12-14) -------------------------------------------------

def test_a_real_folder_name_with_an_accent_in_a_file_path_means_no_merge(merge_setup):
    """Round 3: git log --name-only wrote "Zébra Project" coded as "Z\\303\\251bra Project", so it slipped past."""
    m = merge_setup
    l3_state(m)
    (m["projects"] / "Zébra Project").mkdir()

    class AccentPath(Builder):
        def __call__(self, cmd, cwd, prompt):
            out = super().__call__(cmd, cwd, prompt)
            if self.role(cmd) == "foreman":
                repo = self.m["repo"]
                (repo / "Zébra Project").mkdir()
                (repo / "Zébra Project" / "notes.md").write_text("plain text\n", encoding="utf-8")
                git(repo, "add", "Zébra Project/notes.md")
                git(repo, "commit", "-q", "-m", "notes")
            return out
    assert run_main(m["loop"], AccentPath(m)) == "stuck"
    assert "zébra project" in stop_text(m["loop"]).lower()


# --- 13. Refused calls, sorted by the session's own record ----------------------------------------
# permission_denials lists every call that came back with a "no", also an auto mode re-check that
# worked on the repeat (seen 2026-12-14: 10 finished milestones were put aside for it).

RECHECK_TEXT = ("Write did not run yet. The server-side auto mode classifier expected this call not to need a "
                "review, but it needs one. This is a routine re-check, not an error and not a refusal. "
                "Issue the action again once, as-is, in your next response.")
GUARD_TEXT = ("PreToolUse:Bash hook error: The project checks refused this (.claude/gates.json):\n"
              "- brain-shell: a shell command named the brain folder: the brain is changed only by brain_save.py\n"
              "  Fix: read brain files with the Read tool.\n"
              "If a check is wrong, stop and tell the user. Don't work around it.")
OUTCOMES = {   # what the record row of a tool result carries, as read from real records on 2026-12-14
    "ok": {},
    "recheck": {"toolDenialKind": "automode-unavailable",
                "permissionDecision": {"decision": "reject", "source": "config", "reasonType": "classifier",
                                       "reasonCode": "classifier:auto-mode:unavailable"}},
    "guard": {"toolDenialKind": "permission-rule",
              "permissionDecision": {"decision": "reject", "source": "hook", "reasonType": "hook",
                                     "reasonCode": "hook:PreToolUse"}},
    "no": {"toolDenialKind": "permission-rule",
           "permissionDecision": {"decision": "reject", "source": "config", "reasonType": "rule"}},
}
RESULT_TEXT = {"ok": "File created successfully", "recheck": RECHECK_TEXT, "guard": GUARD_TEXT,
               "no": "Permission to use Bash has been denied."}
GATE_WRITE = ("Write", {"file_path": "/made-up/repo/gate_git.py", "content": "x = 1\n"})
BRAIN_CAT = ("Bash", {"command": "cat /made-up/brain/page.md"})


def record_rows(calls):
    """The rows a session record holds for these calls. One call = (tool, input, outcome)."""
    rows = []
    for n, (tool, tool_input, outcome) in enumerate(calls):
        use = {"type": "tool_use", "id": f"toolu_{n}", "name": tool, "input": tool_input}
        rows.append({"type": "assistant", "message": {"role": "assistant", "content": [use]}})
        result = {"type": "tool_result", "tool_use_id": f"toolu_{n}", "content": RESULT_TEXT[outcome]}
        if outcome != "ok":
            result["is_error"] = True
        rows.append({"type": "user", "message": {"role": "user", "content": [result]}, **OUTCOMES[outcome]})
    return rows


def write_record(loop, sid, rows):
    folder = records_of(loop) / "-made-up-repo"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{sid}.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def recorded_claude(repo, loop, calls, commit=True, record=True):
    """A fake build session that made these calls: it commits, leaves its record, and its result lists
    every call that came back with a "no", the way the real `permission_denials` does."""
    def claude(cmd, cwd, prompt):
        if is_reviewer(cmd):
            return 0, OK
        if commit:
            (repo / "b.txt").write_text("b\n", encoding="utf-8")
            git(repo, "add", "b.txt")
            git(repo, "commit", "-q", "-m", "add b")
        if record:
            write_record(loop, "s1", record_rows(calls))
        denied = [{"tool_name": tool, "tool_input": tool_input} for tool, tool_input, outcome in calls
                  if outcome != "ok"]
        return 0, json.dumps({"session_id": "s1", "is_error": False, "result": "built",
                              "permission_denials": denied})
    return claude


def first_milestone(loop):
    return bl.read_state(loop / "state.md").groups[0].milestones[0]


def test_a_re_check_that_worked_on_the_repeat_does_not_make_the_milestone_wait(setup):
    repo, _, loop = setup
    make_state(setup)
    run_main(loop, recorded_claude(repo, loop, [(*GATE_WRITE, "recheck"), (*GATE_WRITE, "ok")]))
    milestone = first_milestone(loop)
    assert (milestone.status, milestone.note) == ("done", f"{git(repo, 'rev-parse', '--short', 'HEAD')} add b")


OTHER_WRITE = ("Write", {"file_path": "/made-up/repo/gate_git.py", "content": "x = 2\n"})


@pytest.mark.parametrize("calls", [
    [(*GATE_WRITE, "recheck")],                                            # never sent again
    [(*GATE_WRITE, "recheck"), (*GATE_WRITE, "recheck")],                  # the repeat got a "no" too
    [(*GATE_WRITE, "recheck"), (*GATE_WRITE, "ok"), (*GATE_WRITE, "recheck")],   # worked once, then a new "no"
    [(*GATE_WRITE, "ok"), (*GATE_WRITE, "recheck")],                       # it only worked before the "no"
    [(*GATE_WRITE, "recheck"), (*OTHER_WRITE, "ok")],                      # what worked later was another call
    [(*BRAIN_CAT, "no")],                                                  # a plain "no"
], ids=["not sent again", "repeat refused", "refused again later", "worked only before", "another call worked",
        "a plain no"])
def test_a_call_that_never_worked_after_its_no_still_makes_the_milestone_wait(setup, calls):
    repo, _, loop = setup
    make_state(setup)
    run_main(loop, recorded_claude(repo, loop, calls))
    milestone = first_milestone(loop)
    assert milestone.status == "waiting"
    assert "refused" in milestone.note and ("gate_git.py" in milestone.note or "cat /made-up" in milestone.note)
    assert "waiting/group-3-m10" in milestone.note        # its commit is still put aside


def test_no_session_record_means_every_refused_call_counts(setup, caplog):
    repo, _, loop = setup
    make_state(setup)
    with caplog.at_level("WARNING", logger="build_loop"):
        run_main(loop, recorded_claude(repo, loop, [(*GATE_WRITE, "recheck"), (*GATE_WRITE, "ok")], record=False))
    assert first_milestone(loop).status == "waiting"
    assert "No session record for s1" in caplog.text and "counts as refused" in caplog.text


def test_a_session_record_that_cannot_be_read_means_every_refused_call_counts(setup, caplog):
    repo, _, loop = setup
    make_state(setup)
    (records_of(loop) / "-made-up-repo" / "s1.jsonl").mkdir(parents=True)     # a folder where the file should be
    with caplog.at_level("WARNING", logger="build_loop"):
        run_main(loop, recorded_claude(repo, loop, [(*GATE_WRITE, "recheck"), (*GATE_WRITE, "ok")], record=False))
    assert first_milestone(loop).status == "waiting"
    assert "Cannot read the session record" in caplog.text and "counts as refused" in caplog.text


def test_a_session_record_with_rows_of_another_shape_means_every_refused_call_counts(setup):
    repo, _, loop = setup
    make_state(setup)
    odd = ['"just a text"', "[1, 2]", '{"message": "text"}', '{"message": {"content": "text"}}',
           '{"message": {"content": ["text", {"type": "tool_result", "tool_use_id": "never-seen"}]}}', "{half"]
    folder = records_of(loop) / "-made-up-repo"
    folder.mkdir(parents=True)
    (folder / "s1.jsonl").write_text("\n".join(odd) + "\n", encoding="utf-8")
    run_main(loop, recorded_claude(repo, loop, [(*GATE_WRITE, "recheck"), (*GATE_WRITE, "ok")], record=False))
    assert first_milestone(loop).status == "waiting"


def test_the_log_says_re_check_and_never_refused_for_it(setup, caplog):
    repo, _, loop = setup
    make_state(setup)
    with caplog.at_level("INFO", logger="build_loop"):
        run_main(loop, recorded_claude(repo, loop, [(*GATE_WRITE, "recheck"), (*GATE_WRITE, "ok")]))
    assert "re-check, worked on the repeat: Write: /made-up/repo/gate_git.py" in caplog.text
    assert "refused" not in caplog.text


# --- 14. A "no" from one of our own guards (a hook) -----------------------------------------------

def test_a_no_from_our_own_guard_does_not_make_the_milestone_wait(setup):
    repo, _, loop = setup
    make_state(setup)
    run_main(loop, recorded_claude(repo, loop, [(*BRAIN_CAT, "guard")]))
    assert first_milestone(loop).status == "done"


def test_a_call_a_guard_and_auto_mode_both_refused_still_makes_the_milestone_wait(setup):
    repo, _, loop = setup
    make_state(setup)
    run_main(loop, recorded_claude(repo, loop, [(*BRAIN_CAT, "guard"), (*BRAIN_CAT, "no")]))
    assert first_milestone(loop).status == "waiting"


def test_a_guard_no_in_a_row_with_two_results_counts_as_refused(setup):
    """The row's mark belongs to one result; with two results in the row nobody can say which."""
    repo, _, loop = setup
    make_state(setup)
    rows = record_rows([(*BRAIN_CAT, "guard"), (*GATE_WRITE, "ok")])
    rows[1]["message"]["content"].append(rows[3]["message"]["content"][0])      # both results in one row
    del rows[3]

    def claude(cmd, cwd, prompt):
        code, out = recorded_claude(repo, loop, [(*BRAIN_CAT, "guard")], record=False)(cmd, cwd, prompt)
        write_record(loop, "s1", rows)
        return code, out
    run_main(loop, claude)
    assert first_milestone(loop).status == "waiting"


class RecordedBuilder(Builder):
    """Builder, and the foreman session whose prompt holds `when` made these calls (record + refused list)."""

    def __init__(self, m, when, calls, **kwargs):
        super().__init__(m, **kwargs)
        self.when, self.session_calls = when, calls

    def __call__(self, cmd, cwd, prompt):
        code, out = super().__call__(cmd, cwd, prompt)
        if self.role(cmd) == "foreman" and self.when in prompt:
            write_record(self.m["loop"], "s1", record_rows(self.session_calls))
            data = json.loads(out)
            data["permission_denials"] = [{"tool_name": tool, "tool_input": tool_input}
                                          for tool, tool_input, outcome in self.session_calls if outcome != "ok"]
            out = json.dumps(data)
        return code, out


def test_the_run_report_shows_a_guard_no_under_its_milestone(merge_setup):
    m = merge_setup
    l3_state(m, milestones="10 | open | first\n11 | open | second\n")
    fake = RecordedBuilder(m, "Build milestone 10", [(*BRAIN_CAT, "guard")])
    assert run_main(m["loop"], fake) == "all done"
    report = (m["loop"] / "report-group-3.md").read_text(encoding="utf-8").splitlines()
    line = next(n for n, text in enumerate(report) if text.startswith("10 | done | first"))
    assert report[line + 1] == ('  guard "no": brain-shell: a shell command named the brain folder: the brain is '
                                "changed only by brain_save.py (Bash: cat /made-up/brain/page.md)")
    assert report[line + 2].startswith("11 | done | second")
    assert sum('guard "no"' in text for text in report) == 1


def test_a_report_with_no_guard_no_has_no_guard_line(merge_setup):
    m = merge_setup
    l3_state(m)
    assert run_main(m["loop"], Builder(m)) == "all done"
    assert "guard" not in (m["loop"] / "report-group-3.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("calls", [[(*GATE_WRITE, "recheck"), (*GATE_WRITE, "ok")], [(*BRAIN_CAT, "guard")]],
                         ids=["re-check", "guard"])
def test_a_fix_session_is_not_stopped_by_a_re_check_or_a_guard_no(merge_setup, calls):
    m = merge_setup
    l3_state(m)
    fake = RecordedBuilder(m, "review findings", calls, verdicts=("VERDICT: FIX", "VERDICT: PASS"))
    assert run_main(m["loop"], fake) == "all done"


def test_a_fix_session_with_a_real_no_still_stops_the_loop(merge_setup):
    m = merge_setup
    l3_state(m)
    fake = RecordedBuilder(m, "review findings", [(*BRAIN_CAT, "no")], verdicts=("VERDICT: FIX", "VERDICT: PASS"))
    assert run_main(m["loop"], fake) == "stuck"
    assert "was refused" in stop_text(m["loop"]) and "cat /made-up/brain/page.md" in stop_text(m["loop"])


@pytest.mark.parametrize("error", [PermissionError("locked"), FileNotFoundError("no such folder")],
                         ids=["locked file", "missing folder"])
def test_a_guard_note_that_cannot_be_written_is_logged_and_the_milestone_stays_done(setup, monkeypatch, caplog,
                                                                                    error):
    repo, _, loop = setup
    make_state(setup)
    real_write = bl.Path.write_text

    def broken(self, *args, **kwargs):
        if self.name.startswith("guard-no-"):
            raise error
        return real_write(self, *args, **kwargs)
    monkeypatch.setattr(bl.Path, "write_text", broken)
    with caplog.at_level("ERROR", logger="build_loop"):
        run_main(loop, recorded_claude(repo, loop, [(*BRAIN_CAT, "guard")]))
    assert first_milestone(loop).status == "done"
    assert "guard-no-group-3.md" in caplog.text and "brain-shell" in caplog.text


# --- 15. --reopen: waiting milestones are sent again ------------------------------------------------

PARKED = """# Build loop state

Repo: {repo}
Main branch: main
Test command: pytest
Texts: {texts}
Reviewer text: {texts}/code-reviewer.md

## Group 3: handoff
Plan: plan-3.md
Branch: feat/g3
Review: done
Merge: done
10 | done | the new handoff | de0c2e8 the new handoff
11 | waiting | start and close | the session made no commit

## Group 4: rules
Plan: plan-4.md
Branch: feat/g4
Review: done
Merge: done
Fix rounds: 1
Fix base: abc1234
17 | waiting | git hooks | refused: Write: /made-up/gate_git.py (its work is kept on waiting/group-4-m17)
18 | waiting | the rest | refused: Edit: /made-up/TIDY.md (its work is kept on waiting/group-4-m18-2)
15 | waiting | the global file (after 17) | held back: builds on 17

## Group 5: skills
Plan: plan-5.md
Branch: feat/g5
Review: done
Merge: done
19 | done | grilling | 38bcb91 grilling
"""


def parked_state(tmp_path):
    return write_state(tmp_path / "loop", body=PARKED)


def lines_of(group):
    return [(m.id, m.status, m.note) for m in group.milestones]


def test_reopen_makes_every_waiting_milestone_open_and_keeps_its_branch_name(tmp_path):
    state = bl.read_state(parked_state(tmp_path))
    bl.reopen(state)
    g3, g4, _ = state.groups
    assert lines_of(g3) == [("10", "done", "de0c2e8 the new handoff"), ("11", "open", "")]
    assert lines_of(g4) == [("17", "open", "bring in waiting/group-4-m17"),
                            ("18", "open", "bring in waiting/group-4-m18-2"), ("15", "open", "")]


def test_reopen_opens_the_review_and_the_merge_of_a_group_it_touched_only(tmp_path):
    state = bl.read_state(parked_state(tmp_path))
    bl.reopen(state)
    g3, g4, g5 = state.groups
    assert g3.fields == {"Plan": "plan-3.md", "Branch": "feat/g3"}
    assert g4.fields == {"Plan": "plan-4.md", "Branch": "feat/g4"}
    assert g5.fields == {"Plan": "plan-5.md", "Branch": "feat/g5", "Review": "done", "Merge": "done"}
    assert lines_of(g5) == [("19", "done", "38bcb91 grilling")]


def test_reopen_says_what_it_reopened_and_a_second_time_changes_nothing(tmp_path):
    state = bl.read_state(parked_state(tmp_path))
    assert bl.reopen(state) == ["Group 3: handoff: 11 start and close",
                                "Group 4: rules: 17 git hooks (bring in waiting/group-4-m17)",
                                "Group 4: rules: 18 the rest (bring in waiting/group-4-m18-2)",
                                "Group 4: rules: 15 the global file (after 17)"]
    before = bl.render_state(state)
    assert bl.reopen(state) == []
    assert bl.render_state(state) == before


def test_after_reopen_the_loop_builds_the_first_reopened_milestone_next(tmp_path):
    state = bl.read_state(parked_state(tmp_path))
    bl.reopen(state)
    step = bl.next_step(state)
    assert (step.kind, step.group.name, step.milestone.id) == ("build", "Group 3: handoff", "11")


def test_the_default_loop_folder_is_outside_the_repo():
    assert bl.parse_args([]).loop_dir == Path.home() / "Desktop" / "build-loop"


def test_a_loop_folder_inside_the_repos_handoffs_is_refused_in_plain_words(capsys):
    inside = Path(bl.__file__).resolve().parent.parent / "handoffs" / "loop"
    with pytest.raises(SystemExit):
        bl.parse_args(["--loop-dir", str(inside)])
    said = capsys.readouterr().err
    assert "handoffs" in said and "--loop-dir" in said


def test_reopen_is_a_command_line_choice_that_saves_the_state_file(tmp_path, caplog):
    path = parked_state(tmp_path)
    assert bl.parse_args(["--reopen", "--loop-dir", str(tmp_path)]).reopen is True
    assert bl.parse_args([]).reopen is False
    with caplog.at_level("INFO", logger="build_loop"):
        bl.reopen_command(path.parent)
    assert [m.status for g in bl.read_state(path).groups for m in g.milestones] == ["done", "open", "open", "open",
                                                                                    "open", "done"]
    assert "Reopened: Group 4: rules: 17 git hooks (bring in waiting/group-4-m17)" in caplog.text


def test_reopen_with_nothing_waiting_says_so_and_leaves_the_file_alone(tmp_path, caplog):
    path = write_state(tmp_path / "loop")
    before = path.read_bytes()
    with caplog.at_level("INFO", logger="build_loop"):
        bl.reopen_command(path.parent)
    assert path.read_bytes() == before
    assert "Nothing is waiting" in caplog.text


def test_reopen_with_no_state_file_says_to_write_it_first(tmp_path, caplog):
    with caplog.at_level("ERROR", logger="build_loop"):
        bl.reopen_command(tmp_path / "no-such-loop")
    assert "There is no state file" in caplog.text and "Write the state file first" in caplog.text


def test_reopen_on_a_locked_state_file_says_what_to_do(tmp_path, caplog, monkeypatch):
    path = parked_state(tmp_path)
    before = path.read_bytes()

    def locked(*args, **kwargs):
        raise PermissionError("locked")
    monkeypatch.setattr(bl.os, "replace", locked)
    with caplog.at_level("ERROR", logger="build_loop"):
        bl.reopen_command(path.parent)
    assert path.read_bytes() == before
    assert "Close any program that has it open" in caplog.text


def test_the_build_prompt_carries_the_milestones_note(setup):
    repo, _, loop = setup
    make_state(setup)
    path = loop / "state.md"
    path.write_text(path.read_text(encoding="utf-8").replace(
        "10 | open | the new handoff", "10 | open | the new handoff | left: 12a only"), encoding="utf-8")
    seen = []
    run_main(loop, committing_claude(repo, seen))
    assert "Note: left: 12a only" in seen[0]["prompt"]


def test_a_build_prompt_without_a_note_has_no_note_line(setup):
    repo, _, loop = setup
    make_state(setup)
    seen = []
    run_main(loop, committing_claude(repo, seen))
    assert "Note:" not in seen[0]["prompt"]


def test_the_foreman_may_cherry_pick_and_revert_but_still_not_merge_or_push(tmp_path):
    cmd = bl.session_command("foreman", "pytest", tmp_path)
    assert {"Bash(git cherry-pick *)", "Bash(git revert *)"} <= set(flag_values(cmd, "--allowedTools"))
    denied = flag_values(cmd, "--disallowedTools")
    assert "Bash(git merge *)" in denied and "Bash(git push *)" in denied
    assert "Bash(git cherry-pick *)" not in flag_values(bl.session_command("pacifier", "pytest", tmp_path),
                                                        "--allowedTools")


# --- 16. Review round 1: one test per finding -------------------------------------------------------

@pytest.mark.parametrize("bad", [
    b'{"message": {"content": [{"type": "tool_use", "id": "x"}]}}\n{"caf\xc3',          # cut in a character
    b'{"message": {"content": [{"type": "tool_use", "id": ["x"], "name": "Write"}]}}\n',
    b'{"message": {"content": [{"type": "tool_result", "tool_use_id": {"a": 1}}]}}\n',
], ids=["not utf-8", "a list as id", "a dict as result id"])
def test_a_session_record_with_a_broken_byte_or_id_still_parks_and_never_crashes(setup, bad, caplog):
    repo, _, loop = setup
    make_state(setup)
    folder = records_of(loop) / "-made-up-repo"
    folder.mkdir(parents=True)
    (folder / "s1.jsonl").write_bytes(bad)
    with caplog.at_level("WARNING", logger="build_loop"):
        reason = run_main(loop, recorded_claude(repo, loop, [(*GATE_WRITE, "recheck"), (*GATE_WRITE, "ok")],
                                                record=False))
    assert reason != "failed"
    assert first_milestone(loop).status == "waiting"


def commit_file(repo, name, text, message):
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message)


def following_foreman(repo, seen):
    """A foreman that runs the git command its note names, then commits; the reviewer passes."""
    def claude(cmd, cwd, prompt):
        if is_reviewer(cmd):
            return 0, reply("VERDICT: PASS", "r1")
        seen.append(prompt)
        found = re.search(r"^Note: bring in \S+?: (git .+)$", prompt, re.MULTILINE)
        if found:
            subprocess.run(found.group(1).split() + ["--no-edit"], cwd=repo, check=True, capture_output=True)
        return 0, reply("built")
    return claude


def test_a_kept_milestone_of_a_group_not_merged_yet_comes_back_once(merge_setup):
    """Finding 2: its waiting branch also holds the group's earlier milestones. Picking `main..<branch>`
    would bring those in twice; undoing the "put aside" commit brings back only this one."""
    m = merge_setup
    repo = m["repo"]
    git(repo, "switch", "-q", "-c", "feat/g3")
    commit_file(repo, "f16.txt", "sixteen\n", "build 16")
    before = git(repo, "rev-parse", "HEAD")
    commit_file(repo, "f17.txt", "seventeen\n", "build 17")
    group = bl.Group("Group 3: handoff", {}, [bl.Milestone("17", "waiting", "git hooks")])
    kept = bl.put_aside(repo, bl.Step("build", group, group.milestones[0]), before)
    git(repo, "switch", "-q", "main")
    l3_state(m, milestones=f"16 | done | lazy | x build 16\n17 | open | git hooks | bring in {kept}\n")
    seen = []
    assert run_main(m["loop"], following_foreman(repo, seen)) == "all done"
    aside = git(repo, "log", "--all", "--format=%h", "--grep", "^Put milestone 17 aside")
    assert f"Note: bring in {kept}: git revert {aside}" in seen[0]
    assert (repo / "f17.txt").read_text(encoding="utf-8") == "seventeen\n"
    assert git(repo, "log", "main", "--format=%s").splitlines().count("build 16") == 1


def test_a_kept_milestone_with_no_put_aside_commit_is_picked_from_its_branch(merge_setup):
    """The by-hand case (milestone 30): its work is a commit on the kept branch only."""
    m = merge_setup
    repo = m["repo"]
    git(repo, "switch", "-q", "-c", "waiting/group-3-m30")
    commit_file(repo, "glue.txt", "glue\n", "Milestone 30, kept aside")
    pick = git(repo, "rev-parse", "--short", "HEAD")
    git(repo, "switch", "-q", "main")
    l3_state(m, milestones="30 | open | glue | bring in waiting/group-3-m30\n")
    seen = []
    assert run_main(m["loop"], following_foreman(repo, seen)) == "all done"
    assert f"Note: bring in waiting/group-3-m30: git cherry-pick {pick}" in seen[0]
    assert (repo / "glue.txt").read_text(encoding="utf-8") == "glue\n"


def test_a_kept_branch_that_is_gone_stops_with_what_to_do(merge_setup):
    m = merge_setup
    l3_state(m, milestones="30 | open | glue | bring in waiting/group-3-m30\n")
    assert run_main(m["loop"], following_foreman(m["repo"], [])) == "stuck"
    assert "waiting/group-3-m30" in stop_text(m["loop"]) and "--reopen" not in stop_text(m["loop"])
    assert "Take the note off" in stop_text(m["loop"])


# --- 15. Retro fixes of 2026-12-14 -------------------------------------------------------------

def test_files_left_staged_by_a_session_with_no_commit_go_onto_its_waiting_branch(setup):
    """M30 staged 8 files and made no commit; the next session's commit carried them to main."""
    repo, _, loop = setup
    make_state(setup)

    def stages_only(cmd, cwd, prompt):
        if is_reviewer(cmd):
            return 0, OK
        (repo / "x.txt").write_text("x\n", encoding="utf-8")
        git(repo, "add", "x.txt")
        (repo / "y.txt").write_text("y\n", encoding="utf-8")       # never added
        return 0, OK
    run_main(loop, stages_only)
    milestone = bl.read_state(loop / "state.md").groups[0].milestones[0]
    assert milestone.status == "waiting" and "kept on waiting/group-3-m10" in milestone.note
    assert git(repo, "show", "waiting/group-3-m10:x.txt") == "x"
    assert git(repo, "show", "waiting/group-3-m10:y.txt") == "y"
    assert git(repo, "status", "--porcelain") == ""
    assert not git(repo, "ls-tree", "--name-only", "feat/g3").count("x.txt")


def test_a_waiting_milestone_keeps_its_commits_and_its_leftovers_on_one_branch(setup):
    repo, _, loop = setup
    make_state(setup)
    refused = json.dumps({"session_id": "s1", "is_error": False, "result": "could not",
                          "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "rm -rf x"}}]})

    def commits_and_leaves(cmd, cwd, prompt):
        if is_reviewer(cmd):
            return 0, OK
        commit_file(repo, "b.txt", "b\n", "add b")
        (repo / "c.txt").write_text("c\n", encoding="utf-8")
        return 0, refused
    run_main(loop, commits_and_leaves)
    milestone = bl.read_state(loop / "state.md").groups[0].milestones[0]
    assert milestone.status == "waiting" and milestone.note.count("kept on waiting/group-3-m10") == 1
    assert git(repo, "show", "waiting/group-3-m10:b.txt") == "b"
    assert git(repo, "show", "waiting/group-3-m10:c.txt") == "c"
    assert git(repo, "status", "--porcelain") == ""
    assert not (repo / "b.txt").exists() and not (repo / "c.txt").exists()
    assert git(repo, "branch", "--list", "waiting/*").split() == ["waiting/group-3-m10"]


def test_a_done_milestone_stays_done_and_its_leftovers_get_their_own_branch(setup):
    repo, _, loop = setup
    make_state(setup)
    base = committing_claude(repo, [])

    def commits_and_leaves(cmd, cwd, prompt):
        out = base(cmd, cwd, prompt)
        if not is_reviewer(cmd):
            (repo / "README.md").write_text("half an edit\n", encoding="utf-8")
        return out
    run_main(loop, commits_and_leaves)
    milestone = bl.read_state(loop / "state.md").groups[0].milestones[0]
    assert milestone.status == "done"
    assert "1 file left uncommitted, kept on waiting/group-3-m10-leftovers" in milestone.note
    assert git(repo, "show", "waiting/group-3-m10-leftovers:README.md") == "half an edit"
    assert git(repo, "status", "--porcelain") == ""
    assert (repo / "b.txt").exists()                                    # the done work stays


def test_a_merge_git_refuses_before_it_starts_is_not_called_half_merged(merge_setup, monkeypatch, caplog):
    m = merge_setup
    l3_state(m)
    real_run = bl.subprocess.run
    aborts = []

    def refused_at_once(cmd, **kwargs):
        if cmd[:3] == ["git", "merge", "--abort"]:
            aborts.append(cmd)
            return subprocess.CompletedProcess(cmd, 128, stdout="", stderr="fatal: no merge to abort")
        if cmd[:2] == ["git", "merge"]:
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="error: your local changes would be "
                                                                         "overwritten by merge")
        return real_run(cmd, **kwargs)
    monkeypatch.setattr(bl.subprocess, "run", refused_at_once)
    with caplog.at_level("ERROR", logger="build_loop"):
        assert run_main(m["loop"], Builder(m)) == "failed"
    assert "local changes would be overwritten" in stop_text(m["loop"])
    assert "half merged" not in stop_text(m["loop"]) and "half merged" not in caplog.text
    assert aborts == []


class FileBuilder(Builder):
    """A Builder whose foreman writes one chosen file (with its folder) instead of f<n>.txt."""

    def __init__(self, m, path, text):
        super().__init__(m)
        self.path, self.text = path, text

    def __call__(self, cmd, cwd, prompt):
        role = self.role(cmd)
        if role == "reviewer":
            return super().__call__(cmd, cwd, prompt)
        self.calls.append({"role": role, "prompt": prompt, "cmd": cmd})
        target = self.m["repo"] / self.path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.text, encoding="utf-8")
        git(self.m["repo"], "add", self.path)
        git(self.m["repo"], "commit", "-q", "-m", "build")
        return 0, reply("built")


FAKE_TOKEN = "gh" + "p_" + "A1b2C3d4E5f6G7h8I9j0K1l2"


@pytest.mark.parametrize("path, text, end", [
    ("tests/test_login.py", 'LOGIN = "password: Hunter22!"\n', "all done"),     # a made-up test password
    ("app.py", 'LOGIN = "password: Hunter22!"\n', "stuck"),                     # real code: as before
    ("tests/test_login.py", f'TOKEN = "{FAKE_TOKEN}"\n', "stuck"),              # a token stops even in tests
    ("tests/test_login.py", 'URL = "https://bob:Hunter22@example.test/api"\n', "all done"),   # review: URL password
])
def test_a_password_shape_in_a_test_file_does_not_stop_the_merge(merge_setup, path, text, end):
    m = merge_setup
    l3_state(m)
    assert run_main(m["loop"], FileBuilder(m, path, text)) == end
    if end == "stuck":
        assert "looks like" in stop_text(m["loop"])


def test_all_done_says_how_many_milestones_still_wait(merge_setup):
    m = merge_setup
    l3_state(m, milestones="10 | open | first\n11 | waiting | second | refused: x\n"
                           "12 | waiting | third | refused: y\n")
    assert run_main(m["loop"], Builder(m)) == "all done"
    assert "2 milestones still wait: 11, 12." in stop_text(m["loop"])


def test_all_done_with_nothing_waiting_says_so(merge_setup):
    m = merge_setup
    l3_state(m)
    assert run_main(m["loop"], Builder(m)) == "all done"
    assert "None wait." in stop_text(m["loop"])


def test_the_report_puts_a_waiting_milestones_look_later_lines_under_not_on_main_yet(merge_setup):
    m = merge_setup
    l3_state(m, milestones="10 | open | first\n12a | waiting | second | refused: rm x\n")
    (m["loop"] / "look-later-group-3.md").write_text(
        "# Look later: group 3\n\n- 12a: the new guards are now on\n- M12a, the README block\n"
        "- 10: read the card\n- the dashboard colour\n", encoding="utf-8")
    run_main(m["loop"], Builder(m))
    report = (m["loop"] / "report-group-3.md").read_text(encoding="utf-8")
    not_yet = report.split("## Not on main yet", 1)[1].split("## Look later", 1)[0]
    later = report.split("## Look later", 1)[1]
    assert "the new guards are now on" in not_yet and "the README block" in not_yet
    assert "read the card" not in not_yet
    assert "read the card" in later and "the dashboard colour" in later
    assert "the new guards" not in later


def test_a_report_with_no_waiting_lines_has_no_not_on_main_yet_heading(merge_setup):
    m = merge_setup
    l3_state(m)
    (m["loop"] / "look-later-group-3.md").write_text("- 10: read the card\n", encoding="utf-8")
    run_main(m["loop"], Builder(m))
    report = (m["loop"] / "report-group-3.md").read_text(encoding="utf-8")
    assert "Not on main yet" not in report and "read the card" in report


def try_folder_claude(repo, records, made):
    """A build session that commits and, like a live try, leaves memory folders behind."""
    base = committing_claude(repo, [])

    def claude(cmd, cwd, prompt):
        if not is_reviewer(cmd):
            for name in made:
                (records / name).mkdir(parents=True)
                (records / name / "s.jsonl").write_text("{}\n", encoding="utf-8")
        return base(cmd, cwd, prompt)
    return claude


def test_a_try_memory_folder_made_during_a_session_is_removed(setup):
    repo, _, loop = setup
    make_state(setup)
    records = records_of(loop)
    (records / "-private-tmp-m9try-old").mkdir(parents=True)               # there before: kept
    made = ["-private-tmp-m10try-ab12-repo", "-private-tmp-claude-501-s-other-chat"]
    run_main(loop, try_folder_claude(repo, records, made))
    assert not (records / "-private-tmp-m10try-ab12-repo").exists()
    assert (records / "-private-tmp-claude-501-s-other-chat").exists()    # maybe his other session: kept
    assert (records / "-private-tmp-m9try-old").exists()


def test_no_records_folder_is_nothing_to_clean(setup):
    repo, _, loop = setup
    make_state(setup)
    run_main(loop, committing_claude(repo, []))
    assert bl.read_state(loop / "state.md").groups[0].milestones[0].status == "done"


def test_a_try_folder_that_cannot_be_removed_is_logged_and_the_loop_goes_on(setup, monkeypatch, caplog):
    repo, _, loop = setup
    make_state(setup)

    def locked(path, *args, **kwargs):
        raise PermissionError(13, "Permission denied", str(path))
    monkeypatch.setattr(bl.shutil, "rmtree", locked)
    with caplog.at_level("WARNING", logger="build_loop"):
        run_main(loop, try_folder_claude(repo, records_of(loop), ["-private-tmp-m10try-ab12-repo"]))
    assert bl.read_state(loop / "state.md").groups[0].milestones[0].status == "done"
    assert "-private-tmp-m10try-ab12-repo" in caplog.text and "Permission denied" in caplog.text


def test_the_build_prompt_names_the_try_folder_and_the_look_later_line_shape(setup):
    repo, _, loop = setup
    make_state(setup)
    seen = []
    run_main(loop, committing_claude(repo, seen))
    assert "/tmp/m10try-<anything>" in seen[0]["prompt"]
    assert "start it with `- 10:`" in seen[0]["prompt"]


# --- 16. Retro fixes, review round 1: one test per finding --------------------------------------

def test_a_try_folder_is_removed_even_when_the_session_stops_the_loop(setup, monkeypatch):
    """Finding 1: a session that asked him ("needs you") kept its try folder for good."""
    repo, _, loop = setup
    make_state(setup)
    records = records_of(loop)

    def asks_him(step, run):
        (records / "-private-tmp-m10try-ab12-repo").mkdir(parents=True)
        raise bl.LoopStop("needs you", "a question for him")
    monkeypatch.setattr(bl, "run_foreman", asks_him)
    assert run_main(loop, committing_claude(repo, [])) == "needs you"
    assert not (records / "-private-tmp-m10try-ab12-repo").exists()


def group_branch_with_milestone_9(repo):
    git(repo, "switch", "-q", "-c", "feat/g3")
    commit_file(repo, "f9.txt", "nine\n", "build 9")
    return bl.Group("Group 3: handoff", {"Branch": "feat/g3"}, [bl.Milestone("10", "waiting", "glue")])


def test_reopen_brings_back_the_leftovers_only_of_a_session_that_never_committed(setup):
    """Finding 2, case B (M30): the branch also holds milestone 9; picking main..branch would pick it twice."""
    repo, _, _ = setup
    group = group_branch_with_milestone_9(repo)
    (repo / "x.txt").write_text("x\n", encoding="utf-8")
    bl.keep_leftovers(repo, "feat/g3", "waiting/group-3-m10", group.milestones[0])
    left = git(repo, "rev-parse", "--short", "waiting/group-3-m10")
    note = bl.bring_in_note(repo, "main", bl.Milestone("10", "open", "glue", "bring in waiting/group-3-m10"))
    assert note == f"bring in waiting/group-3-m10: git cherry-pick {left}"


def test_reopen_brings_back_the_commits_and_the_leftovers_of_a_waiting_milestone(setup):
    """Finding 2, case A: the revert alone brought back the commits but not the leftovers."""
    repo, _, _ = setup
    group = group_branch_with_milestone_9(repo)
    before = git(repo, "rev-parse", "HEAD")
    commit_file(repo, "f10.txt", "ten\n", "build 10")
    (repo / "x.txt").write_text("x\n", encoding="utf-8")
    step = bl.Step("build", group, group.milestones[0])
    name = bl.waiting_name(repo, step)
    bl.keep_leftovers(repo, "feat/g3", name, group.milestones[0])
    left = git(repo, "rev-parse", "--short", name)
    bl.put_aside(repo, step, before, name)
    aside = git(repo, "rev-parse", "--short", "HEAD")
    note = bl.bring_in_note(repo, "main", bl.Milestone("10", "open", "glue", f"bring in {name}"))
    assert note == f"bring in {name}: git revert {aside}, then git cherry-pick {left}"


# --- 17. Retro fixes, review round 2 -------------------------------------------------------------

def test_a_leftovers_commit_already_brought_back_once_is_not_picked_again(setup):
    """Round 2 finding: the first reopen's copy of the leftovers commit sits on the group branch, is taken
    out by the second put-aside, and comes back with its revert: picking it too was an empty cherry-pick."""
    repo, _, _ = setup
    group = group_branch_with_milestone_9(repo)
    (repo / "x.txt").write_text("x\n", encoding="utf-8")
    bl.keep_leftovers(repo, "feat/g3", "waiting/group-3-m10", group.milestones[0])    # first wait
    before = git(repo, "rev-parse", "HEAD")
    git(repo, "cherry-pick", git(repo, "rev-parse", "waiting/group-3-m10"))            # first reopen
    commit_file(repo, "f10.txt", "ten\n", "build 10")
    step = bl.Step("build", group, group.milestones[0])
    name = bl.waiting_name(repo, step)                                                 # waits again
    bl.put_aside(repo, step, before, name)
    aside = git(repo, "rev-parse", "--short", "HEAD")
    note = bl.bring_in_note(repo, "main", bl.Milestone("10", "open", "glue", f"bring in {name}"), "feat/g3")
    assert note == f"bring in {name}: git revert {aside}"
