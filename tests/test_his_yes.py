"""his_yes.py: a script knows his yes (setup rethink M10). A yes he typed, after the ask, counts once.

The transcript is a made-up JSONL file: one row per message, `origin.kind == "human"` marks one he typed.
"""
import importlib.util
import json
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "ticket-flow" / "scripts"


def load(name):
    """Import a plugin script from its file (Claude runs these as scripts; they are not on the import path)."""
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


his_yes = load("his_yes")


@pytest.fixture
def folder(tmp_path):
    repo = tmp_path / "garden"
    repo.mkdir()
    return repo


def transcript(tmp_path, *rows):
    file = tmp_path / "talk.jsonl"
    file.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")
    return file


def human_row(prompt_id):
    return {"type": "user", "promptId": prompt_id, "origin": {"kind": "human"}}


def prompt_event(folder, words, prompt_id, file):
    return {"hook_event_name": "UserPromptSubmit", "session_id": "s1", "cwd": str(folder), "prompt": words,
            "prompt_id": prompt_id, "transcript_path": str(file)}


def test_the_tests_never_reach_the_real_claude_folder(tmp_path):
    """note() also writes the ask outside a repo (in the Claude folder): a test must never write a yes into the
    real ~/.claude one (review finding). tests/conftest.py points CLAUDE_CONFIG_DIR at tmp_path for every test."""
    assert tmp_path in his_yes.ask_file(None).parents


@pytest.mark.parametrize("words", ["yes", "Yes", "YES.", "y", "ok", "OK!", "  yes  "])
def test_a_yes_word_he_typed_after_the_ask_counts(folder, tmp_path, words):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder, words, "p1", file))
    assert his_yes.given(folder, "swap") is True


def test_it_counts_once(folder, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder, "yes", "p1", file))
    assert his_yes.given(folder, "swap") is True
    assert his_yes.given(folder, "swap") is False


@pytest.mark.parametrize("words", ["yes please", "no", "yes, but later", "okay", "sure"])
def test_other_words_do_not_count(folder, tmp_path, words):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder, words, "p1", file))
    assert his_yes.given(folder, "swap") is False


def test_a_yes_before_the_ask_does_not_count(folder, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.note(prompt_event(folder, "yes", "p1", file))
    his_yes.ask(folder, "swap")
    assert his_yes.given(folder, "swap") is False


def test_a_new_ask_forgets_the_old_yes(folder, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder, "yes", "p1", file))
    his_yes.ask(folder, "swap")
    assert his_yes.given(folder, "swap") is False


def test_a_yes_from_a_row_not_marked_human_does_not_count(folder, tmp_path):
    file = transcript(tmp_path, {"type": "user", "promptId": "p1", "origin": {"kind": "task-notification"}})
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder, "yes", "p1", file))
    assert his_yes.given(folder, "swap") is False


def test_a_yes_whose_row_is_not_in_the_transcript_does_not_count_yet(folder, tmp_path):
    file = transcript(tmp_path, human_row("other"))
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder, "yes", "p1", file))
    assert his_yes.given(folder, "swap") is False


def test_a_yes_to_another_question_does_not_count(folder, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(folder, "finish")
    his_yes.note(prompt_event(folder, "yes", "p1", file))
    assert his_yes.given(folder, "swap") is False


def test_the_yes_is_found_from_a_folder_below_the_ask(folder, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    (folder / "tests").mkdir()
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder / "tests", "yes", "p1", file))
    assert his_yes.given(folder, "swap") is True


def test_reminder_blocks_before_the_yes_are_left_out(folder, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder, "<system-reminder>x</system-reminder>\nyes", "p1", file))
    assert his_yes.given(folder, "swap") is True


def test_a_missing_transcript_does_not_count(folder, tmp_path):
    his_yes.ask(folder, "swap")
    his_yes.note(prompt_event(folder, "yes", "p1", tmp_path / "gone.jsonl"))
    assert his_yes.given(folder, "swap") is False


def test_note_without_an_ask_writes_nothing(folder, tmp_path):
    his_yes.note(prompt_event(folder, "yes", "p1", transcript(tmp_path, human_row("p1"))))
    assert not (folder / ".claude").exists()


def test_a_damaged_ask_file_counts_as_no_ask(folder, tmp_path):
    his_yes.ask(folder, "swap")
    (folder / his_yes.YES_FILE).write_text("{not json", encoding="utf-8")
    his_yes.note(prompt_event(folder, "yes", "p1", transcript(tmp_path, human_row("p1"))))
    assert his_yes.given(folder, "swap") is False


def test_the_door_hands_each_prompt_to_note(folder, tmp_path):
    sys.path.insert(0, str(SCRIPTS))
    door = load("door")
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(folder, "swap")
    stdin = type("In", (), {"read": lambda self: json.dumps(prompt_event(folder, "yes", "p1", file))})()
    door.main([], stdin=stdin, env={"CLAUDE_CONFIG_DIR": str(tmp_path / "claude")},
              halves=(lambda *a: 0, lambda *a: []))
    assert his_yes.given(folder, "swap") is True


# ---------- outside a repo (milestone 13): the ask waits in the Claude folder, for one session ----------

@pytest.fixture
def claude(tmp_path, monkeypatch):
    folder = tmp_path / "claude-home"
    folder.mkdir()
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


def test_an_ask_outside_a_repo_waits_in_the_claude_folder(claude, tmp_path):
    desk = tmp_path / "desk"
    desk.mkdir()
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(None, "open-item add", "s1")
    assert (claude / "state" / "yes-outside.json").is_file()
    his_yes.note(prompt_event(desk, "yes", "p1", file))               # any folder: no repo ask above it
    assert his_yes.given(None, "open-item add") is True
    assert his_yes.given(None, "open-item add") is False


def test_an_outside_ask_takes_a_yes_from_its_own_session_only(claude, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(None, "open-item add", "another-session")
    his_yes.note(prompt_event(tmp_path, "yes", "p1", file))           # prompt_event's session is s1
    assert his_yes.given(None, "open-item add") is False


def test_a_repo_ask_and_an_outside_ask_each_get_the_yes(claude, folder, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(folder, "swap")
    his_yes.ask(None, "open-item add", "s1")
    his_yes.note(prompt_event(folder, "yes", "p1", file))
    assert his_yes.given(folder, "swap") is True
    assert his_yes.given(None, "open-item add") is True


def test_drop_forgets_the_ask(claude, tmp_path):
    file = transcript(tmp_path, human_row("p1"))
    his_yes.ask(None, "open-item add", "s1")
    his_yes.drop(None, "open-item add")
    his_yes.note(prompt_event(tmp_path, "yes", "p1", file))
    assert his_yes.given(None, "open-item add") is False


def test_drop_leaves_another_ask(claude):
    his_yes.ask(None, "open-item close Pump", "s1")
    his_yes.drop(None, "open-item add")
    assert (claude / "state" / "yes-outside.json").is_file()
