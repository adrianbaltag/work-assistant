"""Milestone 7b: the brain guards. Claude writes brain files only through brain_save.py.

A Write/Edit on a brain file, or a shell command that names the brain folder, is refused unless the project the
session started in says "new_guards": "off" (31; no project = Claude's folder stands in), there logged as WOULD-BLOCK.
All folders are fake (tmp_path).
"""

import io
import json
from pathlib import Path, PureWindowsPath

import pytest

import gate_core
import gate_edit
import gates


@pytest.fixture
def brain(tmp_path, monkeypatch):
    """A fake brain next to the project, and the gates told it is the brain (settings.ini is tested on its own)."""
    folder = tmp_path / "_2nd_brain"
    (folder / "servers").mkdir(parents=True)
    (folder / "index.md").write_text("# Second brain: index\n", encoding="utf-8")
    monkeypatch.setattr(gate_edit, "brain_folder", lambda root: folder)
    return folder


def guards_on(repo):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def edit(repo, file, tool="Write"):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    return {"hook_event_name": "PreToolUse", "session_id": "s1", "cwd": str(repo), "tool_name": tool,
            "tool_input": {key: str(file), "content": "x"}}


def shell(repo, command, name="PreToolUse"):
    return {"hook_event_name": name, "session_id": "s1", "cwd": str(repo), "tool_name": "Bash",
            "tool_input": {"command": command}}


# ---------- a Write or Edit on a brain file ----------

@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit", "NotebookEdit"])
def test_writing_a_brain_file_is_refused_where_new_guards_are_on(repo, brain, tool, capsys):
    guards_on(repo)

    assert fire(edit(repo, brain / "servers" / "lab.md", tool)) == 2
    err = capsys.readouterr().err
    assert "brain-write" in err and "brain_save.py" in err
    assert "BLOCKED brain-write" in log_of(repo)


def test_writing_a_brain_file_only_logs_where_the_project_turns_them_off(repo, brain):
    """Milestone 31: was "without the switch" (no key); no key is now on (the next test)."""
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")

    assert fire(edit(repo, brain / "index.md")) == 0
    assert "WOULD-BLOCK brain-write" in log_of(repo)


def test_writing_a_brain_file_is_refused_in_a_gates_json_with_no_switch(repo, brain):
    assert fire(edit(repo, brain / "index.md")) == 2


def test_a_session_started_outside_any_project_is_guarded_too(tmp_path, brain, claude_home, capsys):
    """Milestone 31: was not guarded. The Claude folder stands in, its log gets the line."""
    loose = tmp_path / "loose"
    loose.mkdir()

    assert fire(edit(loose, brain / "servers" / "lab.md")) == 2
    assert "brain-write" in capsys.readouterr().err
    assert "BLOCKED brain-write" in (claude_home / "state" / "gates.log").read_text(encoding="utf-8")


def test_a_file_outside_the_brain_is_not_a_brain_write(repo, brain, tmp_path):
    guards_on(repo)

    fire(edit(repo, tmp_path / "_2nd_brain_old" / "x.md"))
    fire(edit(repo, repo / "notes.md"))

    assert "brain-write" not in log_of(repo)


def test_capitals_do_not_hide_a_brain_file(repo, brain, capsys):
    guards_on(repo)
    upper = Path(str(brain).upper()) / "index.md"

    assert gate_edit.is_brain_file(brain, upper, pure=PureWindowsPath)


def test_no_brain_set_means_no_brain_guard(repo, brain, monkeypatch):
    guards_on(repo)
    monkeypatch.setattr(gate_edit, "brain_folder", lambda root: None)

    assert fire(edit(repo, brain / "index.md")) == 0
    assert "brain-" not in log_of(repo)


def test_the_guard_goes_by_the_folder_the_session_started_in(repo, brain, monkeypatch, capsys):
    """Claude's cd moves the event's cwd; CLAUDE_PROJECT_DIR stays at the start folder."""
    guards_on(repo)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(repo))
    event = edit(repo, brain / "index.md")
    event["cwd"] = str(brain)

    assert fire(event) == 2


def test_a_brain_write_is_never_refused_after_the_edit(repo, brain):
    guards_on(repo)
    event = edit(repo, brain / "index.md")
    event["hook_event_name"] = "PostToolUse"

    assert fire(event) == 0


# ---------- a shell command that names the brain folder ----------

@pytest.mark.parametrize("command", [
    "cat {brain}/index.md",
    "rm '{brain}/servers/lab.md'",
    "ls ~/_2nd_brain",
    "echo hi > _2nd_brain/servers/lab.md",
    "cd /x && cat _2nd_brain/index.md",
])
def test_a_shell_command_naming_the_brain_is_refused(repo, brain, command, capsys, monkeypatch):
    monkeypatch.setenv("HOME", str(brain.parent))
    monkeypatch.setenv("USERPROFILE", str(brain.parent))  # Windows: Path.home() reads this one
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=brain))) == 2
    err = capsys.readouterr().err
    assert "brain-shell" in err and "brain_save.py" in err


def test_a_windows_path_to_the_brain_is_seen(brain):
    command = r"type C:\Users\x\Desktop\_2nd_brain\index.md"

    assert gate_edit.names_brain(command, PureWindowsPath(r"C:\Users\x\Desktop\_2nd_brain"))


@pytest.mark.parametrize("command", [
    'python3 /plugin/scripts/brain_save.py add servers/lab "the lab is in room 4."',
    "python ticket-flow/scripts/brain_save.py new-category tools \"tools I use\"",
    "ls /tmp/_2nd_brain_old",
    "git status",
])
def test_brain_save_and_other_commands_go_through(repo, brain, command):
    guards_on(repo)

    assert fire(shell(repo, command)) == 0
    assert "brain-shell" not in log_of(repo)


def test_brain_save_chained_with_another_brain_command_is_refused(repo, brain):
    guards_on(repo)
    command = f"python3 brain_save.py add servers/lab \"a fact.\" && rm {brain}/servers/old.md"

    assert fire(shell(repo, command)) == 2


def test_a_shell_command_naming_the_brain_only_logs_where_the_project_turns_them_off(repo, brain):
    """Milestone 31: was "without the switch" (no key); no key is now on (the next test)."""
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")

    assert fire(shell(repo, f"cat {brain}/index.md")) == 0
    assert "WOULD-BLOCK brain-shell" in log_of(repo)


def test_a_shell_command_naming_the_brain_is_refused_in_a_gates_json_with_no_switch(repo, brain):
    assert fire(shell(repo, f"cat {brain}/index.md")) == 2


def test_a_shell_command_runs_no_other_check(repo, brain):
    """Before 7b no Bash event reached the gates: the old checks must not start on one now."""
    assert fire(shell(repo, "git status")) == 0
    assert log_of(repo) == ""


# ---------- where the brain is: settings.ini, as the hooks find it ----------

def test_brain_folder_comes_from_settings_ini(tmp_path, monkeypatch):
    home = tmp_path / "work-assistant"
    home.mkdir()
    (home / "settings.ini").write_text(f"brain_folder={tmp_path / 'brain'}\n", encoding="utf-8")
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: home)

    assert gate_edit.brain_folder(tmp_path) == tmp_path / "brain"


@pytest.mark.parametrize("settings", [None, "work_repos_folder=/x\n", "brain_folder=\n", "brain_folder=not/full\n"])
def test_no_usable_brain_folder_gives_none(tmp_path, monkeypatch, settings):
    home = tmp_path / "work-assistant"
    home.mkdir()
    if settings is not None:
        (home / "settings.ini").write_text(settings, encoding="utf-8")
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: home)

    assert gate_edit.brain_folder(tmp_path) is None


def test_no_work_assistant_folder_gives_none(monkeypatch, tmp_path):
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: None)

    assert gate_edit.brain_folder(tmp_path) is None


@pytest.mark.parametrize("raw, why", [
    ("brain_folder=/x\n".encode("utf-16"), "settings.ini"),
    (b"brain_folder=not/full\n", "full path"),
])
def test_a_settings_problem_that_turns_the_guard_off_is_logged(repo, tmp_path, monkeypatch, raw, why):
    """Review fix: the guard going quiet must leave a line saying why."""
    home = tmp_path / "work-assistant"
    home.mkdir()
    (home / "settings.ini").write_bytes(raw)
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: home)

    assert gate_edit.brain_folder(repo) is None
    assert "brain guard off" in log_of(repo) and why in log_of(repo)


# ---------- review fixes ----------

def test_a_refused_shell_command_never_reaches_the_log(repo, brain):
    """The commands this guard catches are hand-written facts: a password in one must not land in gates.log."""
    guards_on(repo)

    assert fire(shell(repo, f'echo "db1 password=hunter2" >> {brain}/servers/db1.md')) == 2

    state = "".join(f.read_text(encoding="utf-8") for f in (repo / ".claude" / "state").rglob("*") if f.is_file())
    assert "hunter2" not in state and "brain-shell" in state


@pytest.fixture
def plain_brain(tmp_path, monkeypatch):
    """A brain with an everyday name: only its full path or ~ form counts (design answer C)."""
    folder = tmp_path / "notes"
    folder.mkdir()
    monkeypatch.setattr(gate_edit, "brain_folder", lambda root: folder)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Windows: Path.home() reads this one
    return folder


@pytest.mark.parametrize("command", ['git commit -m "update notes"', "ls notes", "grep -r notes src"])
def test_an_everyday_brain_name_alone_is_not_the_brain(repo, plain_brain, command):
    guards_on(repo)

    assert fire(shell(repo, command)) == 0


@pytest.mark.parametrize("command", ["cat {brain}/x.md", "ls ~/notes", "ls ~/notes/servers", "cat '{brain}'"])
def test_an_everyday_brain_name_is_seen_in_its_full_path_or_home_form(repo, plain_brain, command):
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=plain_brain))) == 2


@pytest.mark.parametrize("name, counts", [("_2nd_brain", True), ("brain2", True), ("notes", False),
                                          ("brain", False)])
def test_the_folder_name_alone_counts_only_when_it_starts_with_underscore_or_has_a_digit(name, counts):
    assert gate_edit.names_brain(f"cat {name}/x.md", Path("/far/away") / name) is counts


def test_a_brain_path_with_an_escaped_space_is_seen(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))  # Windows: Path.home() reads this one
    brain = tmp_path / "Desktop" / "My Brain"

    assert gate_edit.names_brain(r"rm ~/Desktop/My\ Brain/servers/lab.md", brain)
    assert gate_edit.names_brain(rf"rm {tmp_path}/Desktop/My\ Brain/x.md", brain)


def test_a_crash_in_the_brain_guard_refuses_nothing_and_is_logged(repo, brain, monkeypatch):
    guards_on(repo)

    def broken(*args):
        raise RuntimeError("guard bug")
    monkeypatch.setattr(gate_edit, "check_brain_edit", broken)

    assert fire(edit(repo, brain / "index.md")) == 0
    assert "brain guard failed" in log_of(repo) and gate_core.refusals is None


# ---------- group 2 review: folders skills write themselves, and quotes in a command ----------
# M24 review d1 (ruled A, GOAL L90): summaries and library notes go only through brain_save.py now.

@pytest.mark.parametrize("page", ["ui_references/shot.png", ".drafts/rrh.md", "UI_References/shot.png"])
@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_skills_write_drafts_and_screenshots_themselves(repo, brain, page, tool):
    guards_on(repo)

    assert fire(edit(repo, brain / page, tool)) == 0
    assert "brain-write" not in log_of(repo)


@pytest.mark.parametrize("page", ["completed_projects/rrh.md", "libraries/flask.md", "Completed_Projects/rrh.md"])
@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_summaries_and_library_notes_are_refused_by_hand(repo, brain, page, tool):
    """A summary page skips his yes and the 3 story checks; a library note skips its dated lines."""
    guards_on(repo)

    assert fire(edit(repo, brain / page, tool)) == 2
    assert "brain-write" in log_of(repo)


@pytest.mark.parametrize("command", [
    "echo story > {brain}/completed_projects/rrh.md",
    "cp note.md {brain}/libraries/flask.md",
])
def test_a_shell_write_into_summaries_or_library_notes_is_refused(repo, brain, command):
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=brain))) == 2


@pytest.mark.parametrize("tool", ["Write", "Edit"])
def test_claude_writes_and_ticks_topic_handoffs_itself(repo, brain, tool):
    """Milestone 13: O.I._HANDOFFS/*.md are skipped here; the handoff shape check judges them instead."""
    guards_on(repo)

    assert fire(edit(repo, brain / "O.I._HANDOFFS" / "garden-pump-plan.md", tool)) == 0
    assert "brain-write" not in log_of(repo)


def test_open_items_md_stays_script_only(repo, brain):
    guards_on(repo)

    assert fire(edit(repo, brain / "OPEN_ITEMS.md")) == 2


@pytest.mark.parametrize("page", ["index.md", "servers/lab.md", "ui_references/../servers/lab.md",
                                  "completed_projects_old/x.md"])
def test_other_brain_files_stay_refused(repo, brain, page):
    guards_on(repo)

    assert fire(edit(repo, brain / page)) == 2


@pytest.mark.parametrize("command", [
    "rm {brain}/.drafts/rrh.md",
    "rm '{brain}/.drafts/rrh.md'",
    "cp shot.png {brain}/ui_references/shot.png",
    "mkdir -p {brain}/.drafts",
])
def test_a_shell_command_on_the_open_folders_goes_through(repo, brain, command):
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=brain))) == 0
    assert "brain-shell" not in log_of(repo)


@pytest.mark.parametrize("command", [
    "rm {brain}/.drafts/rrh.md && rm {brain}/servers/lab.md",
    "rm {brain}/.drafts/rrh.md {brain}/index.md",
    "rm {brain}/ui_references/../index.md",
    "cat {brain}/completed_projects_old/x.md",
])
def test_an_open_folder_does_not_open_the_rest(repo, brain, command):
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=brain))) == 2


@pytest.mark.parametrize("command", [
    'python3 /p/brain_save.py add utils/logs "usage.log: {brain}/usage.log; one line per hand"',
    'python3 /p/brain_save.py add utils/logs "a | b & c && d: {brain}/usage.log"',
    "python3 /p/brain_save.py new-page utils/logs \"Logs\" \"logs in {brain}\" --names 'logs|setup logs'",
])
def test_marks_inside_quotes_do_not_split_a_brain_save(repo, brain, command):
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=brain))) == 0
    assert "brain-shell" not in log_of(repo)


def test_a_mark_outside_quotes_still_splits(repo, brain):
    guards_on(repo)
    command = f'python3 /p/brain_save.py add utils/logs "a fact; still quoted"; rm {brain}/index.md'

    assert fire(shell(repo, command)) == 2


def test_a_windows_path_into_an_open_folder_goes_through(brain):
    windows_brain = PureWindowsPath(r"C:\Users\x\Desktop\_2nd_brain")
    command = r"del C:\Users\x\Desktop\_2nd_brain\.drafts\rrh.md"

    assert not gate_edit.names_brain(gate_edit.without_open_paths(command, windows_brain), windows_brain)
    assert gate_edit.in_open_folder(windows_brain, windows_brain / "ui_references" / "shot.png", pure=PureWindowsPath)


@pytest.mark.parametrize("command", [
    "cat {brain}/ui_references/a.png>{brain}/index.md",
    "cat {brain}/ui_references/a.png<{brain}/index.md",
    "echo $(cat {brain}/ui_references/a.png){brain}/index.md",
    "cd {brain}/ui_references && rm ../index.md",
    "pushd {brain}/.drafts; rm ../index.md",
])
def test_an_open_path_does_not_hide_the_rest(repo, brain, command):
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=brain))) == 2


@pytest.mark.parametrize("command", [
    "(cd {brain}/ui_references && rm ../index.md)",
    'bash -c "cd {brain}/ui_references && rm ../index.md"',
    "Push-Location {brain}/ui_references; rm ../index.md",
    "x=1 cd {brain}/.drafts; rm ../index.md",
])
def test_a_folder_change_anywhere_is_never_open(repo, brain, command):
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=brain))) == 2


@pytest.mark.parametrize("command", [
    "python3 -c \"import os; os.chdir('{brain}/ui_references'); os.remove('../index.md')\"",
    "git -C {brain}/ui_references rm ../index.md",
    "tar -C {brain}/.drafts -xf x.tar ../index.md",
])
def test_an_open_path_with_dot_dot_anywhere_in_the_command_is_not_open(repo, brain, command):
    guards_on(repo)

    assert fire(shell(repo, command.format(brain=brain))) == 2
