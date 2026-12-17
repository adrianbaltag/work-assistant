"""The status line (milestone 14): today's 4 parts, plus a pulsing dot and NOT SAVED where the flow is on."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from gate_helpers import write

SCRIPTS = Path(__file__).resolve().parents[2] / "ticket-flow" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import statusline  # noqa: E402

SESSION = "sess-1234"
EVEN, ODD = 1_700_000_000.2, 1_700_000_001.7  # two clock times, one on an even second, one on an odd one


@pytest.fixture
def claude(tmp_path, monkeypatch):
    """A made-up ~/.claude, so the real saved marks are never read."""
    folder = tmp_path / "claude-home"
    folder.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


def mark_saved(claude, session=SESSION):
    write(claude, f"state/saved/{session}", "")


def switch_on(repo):
    config = json.loads((repo / ".claude/gates.json").read_text(encoding="utf-8"))
    write(repo, ".claude/gates.json", json.dumps({**config, "new_guards": "on"}))


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def data(folder, pct=12.7, session=SESSION):
    return {
        "session_id": session,
        "model": {"display_name": "Opus"},
        "workspace": {"current_dir": str(folder), "project_dir": str(folder)},
        "context_window": {"used_percentage": pct},
    }


def line(payload, now=EVEN):
    return statusline.line(json.dumps(payload), now)


# ---------- today's 4 parts ----------

def test_the_four_parts(repo, claude):
    text = line(data(repo))
    assert "[Opus]" in text
    assert "📁 project" in text
    assert "\033[35mmain\033[0m" in text
    assert "\033[32m12% context\033[0m" in text


@pytest.mark.parametrize("pct, shown", [
    (59.9, "\033[32m59% context\033[0m"),
    (60, "\033[33m60% context\033[0m"),
    (79, "\033[33m79% context\033[0m"),
    (80, "\033[1;31m80% CONTEXT — PAUSE POINT\033[0m"),
    (None, "\033[32m0% context\033[0m"),
])
def test_context_colours(repo, claude, pct, shown):
    assert shown in line(data(repo, pct=pct))


def test_no_branch_outside_git(tmp_path, claude):
    folder = tmp_path / "plain"
    folder.mkdir()
    text = line(data(folder))
    assert "📁 plain" in text
    assert "\033[35m" not in text


def test_windows_paths_in_the_json(claude, tmp_path, monkeypatch):
    # On the Mac "C:\..." is a relative path: run from an empty folder, so the repo's own gates.json is not found,
    # with no settings.ini, so the real brain folder is not found either.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(statusline, "find_home", lambda: None)
    payload = data(Path("."))
    payload["workspace"] = {"current_dir": "C:\\Users\\someone\\work_repos\\demo-app\\",
                            "project_dir": "C:\\Users\\someone\\work_repos\\demo-app"}
    text = line(payload)
    assert "📁 demo-app" in text
    assert "NOT SAVED" not in text


def test_missing_fields_still_give_a_line(claude):
    text = line({})
    assert "[?]" in text
    assert "0% context" in text


# ---------- NOT SAVED and the dot ----------

def test_not_saved_where_the_flow_is_on(repo, claude):
    switch_on(repo)
    assert "NOT SAVED: type done" in line(data(repo))


def test_gone_once_the_session_is_saved(repo, claude):
    switch_on(repo)
    mark_saved(claude)
    assert "NOT SAVED" not in line(data(repo))


def test_another_sessions_mark_does_not_count(repo, claude):
    switch_on(repo)
    mark_saved(claude, "another-session")
    assert "NOT SAVED" in line(data(repo))


def test_not_shown_where_the_flow_is_off(repo, claude):
    """Milestone 31: was "no key"; the flow is now on unless gates.json says "new_guards": "off"."""
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")
    assert "NOT SAVED" not in line(data(repo))


def test_shown_in_a_gates_json_with_no_switch(repo, claude):
    assert "NOT SAVED: type done" in line(data(repo))


def test_not_shown_outside_a_project_without_a_brain(tmp_path, claude, monkeypatch):
    monkeypatch.setattr(statusline, "read_settings", lambda: {})       # no brain_folder= line
    folder = tmp_path / "plain"
    folder.mkdir()
    assert "NOT SAVED" not in line(data(folder))


# ---------- outside a repo, the flow is on (milestone 13) ----------

@pytest.fixture
def brain_set(tmp_path, monkeypatch):
    """settings.ini names a brain folder (and a work_repos folder) that exist."""
    brain, work_repos = tmp_path / "_2nd_brain", tmp_path / "work_repos"
    brain.mkdir()
    work_repos.mkdir()
    monkeypatch.setattr(statusline, "read_settings",
                        lambda: {"brain_folder": str(brain), "work_repos_folder": str(work_repos)})
    return work_repos


def test_not_saved_outside_a_repo_with_a_brain(tmp_path, claude, brain_set):
    folder = tmp_path / "desk"
    folder.mkdir()
    assert "NOT SAVED: type done" in line(data(folder))
    mark_saved(claude)
    assert "NOT SAVED" not in line(data(folder))


def test_a_git_repo_with_the_switch_off_stays_off_with_a_brain(repo, claude, brain_set):
    guards_off(repo)
    assert "NOT SAVED" not in line(data(repo))


def test_a_work_repos_project_without_git_is_a_repo_not_outside(claude, brain_set):
    project = brain_set / "ticket-101"
    project.mkdir()
    assert "NOT SAVED" not in line(data(project))


def test_the_old_work_jira_folder_name_counts_too(tmp_path, claude, monkeypatch):
    brain, work_repos = tmp_path / "_2nd_brain", tmp_path / "work_repos"
    (work_repos / "ticket-101").mkdir(parents=True)
    brain.mkdir()
    monkeypatch.setattr(statusline, "read_settings",
                        lambda: {"brain_folder": str(brain), "work_jira_folder": str(work_repos)})
    assert "NOT SAVED" not in line(data(work_repos / "ticket-101"))


def test_outside_a_repo_with_the_brain_folder_missing_stays_off(tmp_path, claude, monkeypatch):
    monkeypatch.setattr(statusline, "read_settings", lambda: {"brain_folder": str(tmp_path / "gone")})
    folder = tmp_path / "desk"
    folder.mkdir()
    assert "NOT SAVED" not in line(data(folder))


def test_read_settings_reads_the_work_assistant_settings_file(tmp_path, monkeypatch):
    home = tmp_path / "wa"
    home.mkdir()
    (home / "settings.ini").write_text("# a comment\nbrain_folder = /x/brain\nwork_repos_folder=\n", encoding="utf-8")
    monkeypatch.setattr(statusline, "find_home", lambda: home)
    assert statusline.read_settings() == {"brain_folder": "/x/brain", "work_repos_folder": ""}


def test_read_settings_with_no_settings_file_is_empty(tmp_path, monkeypatch):
    monkeypatch.setattr(statusline, "find_home", lambda: tmp_path)
    assert statusline.read_settings() == {}


def test_switch_read_from_the_start_folder(repo, claude):
    switch_on(repo)
    elsewhere = repo.parent / "elsewhere"
    elsewhere.mkdir()
    payload = data(elsewhere)
    payload["workspace"]["project_dir"] = str(repo)      # Claude cd'd away; the session started in the repo
    assert "NOT SAVED" in line(payload)


def test_a_session_id_cannot_point_outside_the_saved_folder(repo, claude):
    switch_on(repo)
    write(claude, "state/escape", "")
    assert "NOT SAVED" in line(data(repo, session="../escape"))


def test_the_dot_pulses_by_the_second(repo, claude):
    switch_on(repo)
    even, odd = line(data(repo), EVEN), line(data(repo), ODD)
    assert even != odd
    assert "\033[1;31m●" in even
    assert "\033[2;31m●" in odd


# ---------- bad input ----------

@pytest.mark.parametrize("bad", ["not json {", "", "[1, 2]"])
def test_bad_json_gives_one_plain_line(claude, bad):
    text = statusline.line(bad, EVEN)
    assert text == statusline.BAD_INPUT
    assert "\n" not in text


def test_bad_json_is_logged(claude):
    statusline.line("not json {", EVEN)
    import gate_core
    assert "status line" in Path(gate_core.ERROR_LOG).read_text(encoding="utf-8")


def run_script(stdin_text, env_extra):
    env = {**os.environ, **env_extra}
    return subprocess.run([sys.executable, str(SCRIPTS / "statusline.py")], input=stdin_text.encode("utf-8"),
                          capture_output=True, env=env, timeout=30)


def test_the_script_runs_and_exits_0(repo, claude):
    result = run_script(json.dumps(data(repo)), {"CLAUDE_CONFIG_DIR": str(claude)})
    assert result.returncode == 0
    assert "12% context" in result.stdout.decode("utf-8")


def test_the_script_exits_0_on_bad_json(claude):
    result = run_script("not json {", {"CLAUDE_CONFIG_DIR": str(claude)})
    assert result.returncode == 0
    assert result.stdout.decode("utf-8").strip() == statusline.BAD_INPUT


def test_a_windows_console_code_page_does_not_break_it(repo, claude):
    """Windows Python may write in cp1252, which has no 📁 or ●: the script must still print the line."""
    switch_on(repo)
    result = run_script(json.dumps(data(repo)), {"CLAUDE_CONFIG_DIR": str(claude), "PYTHONIOENCODING": "cp1252"})
    assert result.returncode == 0
    out = result.stdout.decode("utf-8")
    assert "📁 project" in out
    assert "NOT SAVED: type done" in out
