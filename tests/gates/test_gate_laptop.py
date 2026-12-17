"""Milestone 18b: which laptop (machine= in settings.ini), logging per laptop, no plugin edits at work.

Missing or any other value = work. Each guard refuses where the project has "new_guards": "on", else it logs; each
text is handed there (gate_hand), else WOULD-HAND is logged. All folders are fake (tmp_path).
"""

import io
import json

import pytest

import gate_edit
import gate_hand
import gate_laptop
import gates


@pytest.fixture
def home(tmp_path, monkeypatch):
    """A fake Work Assistant folder: the gates read its settings.ini."""
    folder = tmp_path / "work-assistant"
    folder.mkdir()
    monkeypatch.setattr(gate_edit, "work_assistant_folder", lambda: folder)
    return folder


def set_machine(home, value):
    line = "" if value is None else f"machine={value}\n"
    (home / "settings.ini").write_text(f"work_repos_folder=C:\\made\\up\n{line}", encoding="utf-8")


@pytest.fixture
def plugin(tmp_path):
    """A fake copy of the ticket-flow plugin, outside the project."""
    folder = tmp_path / "cache" / "ticket-flow"
    (folder / ".claude-plugin").mkdir(parents=True)
    (folder / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "ticket-flow"}), encoding="utf-8")
    (folder / "skills" / "build-milestone").mkdir(parents=True)
    return folder


def guards_off(root):
    """Milestone 31: the new guards are on unless gates.json says "off"; this project says it."""
    file = root / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "off"}), encoding="utf-8")


def guards_on(repo):
    file = repo / ".claude" / "gates.json"
    file.write_text(json.dumps({**json.loads(file.read_text()), "new_guards": "on"}), encoding="utf-8")


def log_of(root):
    file = root / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


def fire(event):
    return gates.main(stdin=io.StringIO(json.dumps(event)))


def write(repo, file, content="VALUE = 2\n", name="PreToolUse", tool="Write", session="s1"):
    key = "notebook_path" if tool == "NotebookEdit" else "file_path"
    return {"hook_event_name": name, "session_id": session, "cwd": str(repo), "tool_name": tool,
            "tool_input": {key: str(file), "content": content}}


def handed(capsys):
    out = capsys.readouterr().out
    return json.loads(out)["hookSpecificOutput"]["additionalContext"] if out.strip() else ""


# ---------- which laptop ----------

@pytest.mark.parametrize("value, laptop", [("work", "work"), ("personal", "personal"), (" Personal ", "personal"),
                                           (None, "work")])
def test_the_machine_line_says_which_laptop(repo, home, value, laptop):
    set_machine(home, value)

    assert gate_laptop.machine(repo, "s1") == laptop
    assert "FLAG machine" not in log_of(repo)


def test_another_value_counts_as_work_and_is_flagged(repo, home):
    set_machine(home, "laptop")

    assert gate_laptop.machine(repo, "s1") == "work"
    assert "FLAG machine" in log_of(repo)


def test_no_settings_file_counts_as_work(repo, home):
    assert gate_laptop.machine(repo, "s1") == "work"


# ---------- logging ----------

@pytest.mark.parametrize("line", ["import loguru", "from structlog import get_logger", "import logbook as lb",
                                  "    from logzero import logger"])
def test_another_logging_package_is_refused_on_personal(repo, home, line, capsys):
    set_machine(home, "personal")
    guards_on(repo)

    assert fire(write(repo, repo / "app.py", f"{line}\nVALUE = 2\n")) == 2
    err = capsys.readouterr().err
    assert "other-logging" in err and "standard" in err


def test_an_edit_that_adds_the_import_is_refused_on_personal(repo, home):
    set_machine(home, "personal")
    guards_on(repo)
    event = write(repo, repo / "app.py", tool="Edit")
    event["tool_input"] = {"file_path": str(repo / "app.py"), "old_string": "VALUE = 1", "new_string":
                           "import eliot\nVALUE = 1"}

    assert fire(event) == 2


def test_another_logging_package_is_allowed_at_work(repo, home):
    set_machine(home, "work")
    guards_on(repo)

    assert fire(write(repo, repo / "app.py", "import loguru\n")) == 0
    assert "other-logging" not in log_of(repo)


def test_the_standard_logging_and_other_files_are_allowed(repo, home):
    set_machine(home, "personal")
    guards_on(repo)

    assert fire(write(repo, repo / "app.py", "import logging\nimport loguru_helpers_notes\n")) == 0
    assert fire(write(repo, repo / "notes.md", "import loguru\n")) == 0
    assert fire(write(repo, repo / "scripts" / "tool.py", "import loguru\n")) == 0   # exempt in gate_helpers


def test_another_logging_package_only_logs_without_the_switch(repo, home):
    guards_off(repo)
    set_machine(home, "personal")

    assert fire(write(repo, repo / "app.py", "import loguru\n")) == 0
    assert "WOULD-BLOCK other-logging" in log_of(repo)


@pytest.mark.parametrize("laptop, mark, not_mark", [("personal", "job_kit", "MY_DEFAULTS.md"),
                                                    ("work", "MY_DEFAULTS.md", "job_kit")])
def test_the_logging_text_is_handed_once_at_the_first_python_write(repo, home, capsys, laptop, mark, not_mark):
    set_machine(home, laptop)
    guards_on(repo)

    fire(write(repo, repo / "app.py", name="PostToolUse"))
    first = handed(capsys)
    fire(write(repo, repo / "other.py", name="PostToolUse"))

    assert mark in first and not_mark not in first
    assert handed(capsys) == ""


def test_the_logging_text_comes_again_in_a_new_session(repo, home, capsys):
    set_machine(home, "personal")
    guards_on(repo)
    fire(write(repo, repo / "app.py", name="PostToolUse"))
    capsys.readouterr()

    fire(write(repo, repo / "app.py", name="PostToolUse", session="s2"))

    assert "job_kit" in handed(capsys)


def test_no_logging_text_for_other_files(repo, home, capsys):
    set_machine(home, "personal")
    guards_on(repo)

    fire(write(repo, repo / "notes.md", name="PostToolUse"))

    assert handed(capsys) == ""


def test_the_logging_text_is_only_logged_without_the_switch(repo, home, capsys):
    guards_off(repo)
    set_machine(home, "personal")

    fire(write(repo, repo / "app.py", name="PostToolUse"))

    assert handed(capsys) == ""
    assert "WOULD-HAND rules-python-personal app.py" in log_of(repo)


def test_the_logging_text_still_comes_when_the_switch_goes_on_mid_session(repo, home, capsys):
    guards_off(repo)
    set_machine(home, "personal")
    fire(write(repo, repo / "app.py", name="PostToolUse"))
    capsys.readouterr()
    guards_on(repo)

    fire(write(repo, repo / "app.py", name="PostToolUse"))

    assert "job_kit" in handed(capsys)


def test_a_missing_text_file_hands_nothing_and_is_flagged(repo, home, capsys, monkeypatch, tmp_path):
    set_machine(home, "personal")
    guards_on(repo)
    monkeypatch.setattr(gate_hand, "SKILLS", tmp_path / "gone")

    fire(write(repo, repo / "app.py", name="PostToolUse"))

    assert handed(capsys) == ""
    assert "FLAG rules-text" in log_of(repo)


def test_both_logging_texts_exist_and_are_short():
    for laptop in gate_laptop.LAPTOPS:
        text = (gate_hand.SKILLS / gate_hand.MOMENTS[f"python-{laptop}"][1]).read_text(encoding="utf-8")
        assert 0 < len(text) <= gate_hand.MAX_TEXT
        assert "what failed and why" in text and "secret" in text


# ---------- no plugin edits at work ----------

@pytest.mark.parametrize("tool", ["Write", "Edit", "MultiEdit", "NotebookEdit"])
def test_a_plugin_edit_is_refused_at_work(repo, home, plugin, tool, capsys):
    set_machine(home, "work")
    guards_on(repo)

    assert fire(write(repo, plugin / "skills" / "build-milestone" / "SKILL.md", tool=tool)) == 2
    err = capsys.readouterr().err
    assert "plugin-at-work" in err and "retro_issues" in err


def test_no_machine_line_counts_as_work_for_the_plugin(repo, home, plugin):
    set_machine(home, None)
    guards_on(repo)

    assert fire(write(repo, plugin / "scripts" / "door.py")) == 2


def test_a_plugin_edit_is_allowed_on_personal(repo, home, plugin):
    set_machine(home, "personal")
    guards_on(repo)
    gate_edit.note_skill("s1", "writing-for-agents")   # a SKILL.md is text Claude reads: its own guard (on since M31)

    assert fire(write(repo, plugin / "skills" / "build-milestone" / "SKILL.md")) == 0


def test_another_plugin_and_files_outside_it_are_allowed_at_work(repo, home, plugin, tmp_path):
    set_machine(home, "work")
    guards_on(repo)
    other = tmp_path / "other-plugin"
    (other / ".claude-plugin").mkdir(parents=True)
    (other / ".claude-plugin" / "plugin.json").write_text(json.dumps({"name": "notes-kit"}), encoding="utf-8")

    assert fire(write(repo, other / "x.md")) == 0
    assert fire(write(repo, repo / "app.py")) == 0
    assert "plugin-at-work" not in log_of(repo)


def test_a_plugin_edit_at_work_only_logs_without_the_switch(repo, home, plugin):
    guards_off(repo)
    set_machine(home, "work")

    assert fire(write(repo, plugin / "README.md")) == 0
    assert "WOULD-BLOCK plugin-at-work" in log_of(repo)


def test_a_session_started_outside_any_project_is_guarded_too(repo, home, plugin, tmp_path, claude_home):
    """Final review must-fix 5: Claude's folder stands in. Was: not guarded."""
    set_machine(home, "work")
    event = write(repo, plugin / "README.md")
    event["cwd"] = str(tmp_path)

    assert fire(event) == 2
    assert "BLOCKED plugin-at-work" in (claude_home / "state" / "gates.log").read_text(encoding="utf-8")


def test_a_settings_file_that_cannot_be_read_counts_as_work_and_says_why(repo, home):
    (home / "settings.ini").write_bytes(b"machine=personal\n\xff\xfe broken\n")

    assert gate_laptop.machine(repo, "s1") == "work"
    assert "settings.ini" in log_of(repo) and "UTF-8" in log_of(repo)


def test_a_broken_plugin_manifest_is_logged(repo, home, plugin):
    set_machine(home, "work")
    guards_on(repo)
    (plugin / ".claude-plugin" / "plugin.json").write_text("{not json", encoding="utf-8")

    fire(write(repo, plugin / "README.md"))

    assert "plugin.json" in log_of(repo) and "can't be read" in log_of(repo)


def session_start(repo, source):
    return {"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(repo), "source": source}


def test_a_compact_hands_the_logging_text_again(repo, home, capsys):
    set_machine(home, "personal")
    guards_on(repo)
    fire(write(repo, repo / "app.py", name="PostToolUse"))
    fire(session_start(repo, "compact"))
    capsys.readouterr()

    fire(write(repo, repo / "app.py", name="PostToolUse"))

    assert "job_kit" in handed(capsys)


def test_a_resume_does_not_hand_the_logging_text_again(repo, home, capsys):
    set_machine(home, "personal")
    guards_on(repo)
    fire(write(repo, repo / "app.py", name="PostToolUse"))
    fire(session_start(repo, "resume"))
    capsys.readouterr()

    fire(write(repo, repo / "app.py", name="PostToolUse"))

    assert handed(capsys) == ""
