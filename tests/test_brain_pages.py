"""Milestone 6: a second-brain page named in the prompt is handed to Claude by the prompt hook, once per session.

All folders are fake (tmp_path), the Claude folder comes from CLAUDE_CONFIG_DIR, the clock is fixed.
"""
import io
import json
import os
from datetime import datetime, timedelta
from pathlib import Path

import pytest

import second_brain as sb
import work_repos_hooks as hooks

NOW = datetime(2026, 12, 14, 9, 12)
INDEX = """# Second brain: index

## projects
Holds: one page per open project.
- [RRH | 5517](projects/rrh.md): the radio head swap.
- [Big report](projects/big.md): a long page.

## people
Holds: who knows what.
- [Dana](people/dana.md): owns the lab.
"""


@pytest.fixture
def claude(tmp_path, monkeypatch):
    """A fake Claude folder: the hook must never write into the real ~/.claude."""
    folder = tmp_path / "claude_home"
    monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(folder))
    return folder


@pytest.fixture
def brain(tmp_path):
    folder = tmp_path / "_2nd_brain"
    for name in ("projects", "people"):
        (folder / name).mkdir(parents=True)
    (folder / sb.INDEX).write_text(INDEX, encoding="utf-8")
    (folder / "projects" / "rrh.md").write_text("# RRH\nThe RRH lives on rack 4.\n", encoding="utf-8")
    (folder / "projects" / "big.md").write_text("# Big\n" + "x" * 3990 + "\n", encoding="utf-8")
    (folder / "people" / "dana.md").write_text("# Dana\nDana owns the lab.\n", encoding="utf-8")
    return folder


def ask(brain, text, session="s1", now=NOW):
    return hooks.prompt({"cwd": str(brain.parent), "prompt": text, "session_id": session}, now, brain)


def marks(claude):
    return claude / "state" / "brain-handed"


# ---------- second_brain.py: page_names, named_pages ----------

def test_page_names_split_the_bracket_text(brain):
    assert sb.page_names(sb.read_index(brain)) == {
        "projects/rrh.md": ["RRH", "5517"], "projects/big.md": ["Big report"], "people/dana.md": ["Dana"]}


def test_named_pages_whole_word_capitals_ignored(brain):
    index = sb.read_index(brain)
    assert [p["link"] for p in sb.named_pages("check the rrh page", index)] == ["projects/rrh.md"]
    assert [p["link"] for p in sb.named_pages("ticket 5517 please", index)] == ["projects/rrh.md"]
    assert sb.named_pages("the rrhx box, 55170", index) == []
    assert [p["link"] for p in sb.named_pages("Ask DANA and the big report", index)] == [
        "projects/big.md", "people/dana.md"]


def test_a_short_name_does_not_match_inside_a_word(brain):
    (brain / sb.INDEX).write_text(INDEX + "- [me](people/me.md): about me.\n", encoding="utf-8")
    index = sb.read_index(brain)
    assert sb.named_pages("write a memo", index) == []
    assert [p["link"] for p in sb.named_pages("tell me", index)] == ["people/me.md"]


# ---------- the prompt hook ----------

def test_named_page_is_handed_once_per_session(brain, claude):
    said = ask(brain, "what do we know about RRH?")
    assert "The RRH lives on rack 4." in said
    assert "projects/rrh.md" in said
    assert "rack 4" not in ask(brain, "and the rrh again?")
    assert "rack 4" in ask(brain, "rrh in a new session", session="s2")


def test_show_me_hands_nothing_without_a_page_named_me(brain, claude):
    said = ask(brain, "show me")
    assert said == hooks.ONE_STEP
    assert not marks(claude).exists()


def test_no_brain_means_no_pages(brain, claude):
    said = hooks.prompt({"cwd": str(brain.parent), "prompt": "RRH", "session_id": "s1"}, NOW, None)
    assert said == hooks.ONE_STEP


def test_budget_second_page_too_big_gets_one_line(brain, claude):
    said = ask(brain, "RRH and the big report")
    assert "rack 4" in said
    assert "x" * 100 not in said
    assert "projects/big.md" in said and "read this page first" in said
    assert len(said) < sb.INDEX_BUDGET + 1000


def test_usage_log_line_for_each_page_handed(brain, claude):
    ask(brain, "RRH and the big report")
    lines = (brain / sb.USAGE_LOG).read_text(encoding="utf-8").splitlines()
    assert lines == ["12/14/2026 09:12 EST  handed  projects/rrh.md",
                     "12/14/2026 09:12 EST  handed  projects/big.md"]


def test_page_missing_on_disk_gives_a_plain_message(brain, claude):
    (brain / "projects" / "rrh.md").unlink()
    said = ask(brain, "RRH")
    assert "projects/rrh.md" in said and "is not there" in said
    assert not (brain / sb.USAGE_LOG).exists()


def test_mark_folder_missing_is_made(brain, claude):
    assert not claude.exists()
    ask(brain, "RRH")
    files = list(marks(claude).iterdir())
    assert [f.name for f in files] == ["s1.json"]
    assert json.loads(files[0].read_text(encoding="utf-8"))["handed"] == ["projects/rrh.md"]


def test_unwritable_mark_file_still_answers(brain, claude):
    marks(claude).mkdir(parents=True)
    (marks(claude) / "s1.json").mkdir()            # a folder where the file goes: reading and writing both fail
    said = ask(brain, "RRH")
    assert "rack 4" in said


def test_missing_or_odd_session_id_hands_nothing(brain, claude):
    for session in (None, "", "../../evil"):
        said = hooks.prompt({"cwd": str(brain.parent), "prompt": "RRH", "session_id": session}, NOW, brain)
        assert "rack 4" not in said
    assert not marks(claude).exists()


def test_old_mark_files_are_removed(brain, claude):
    marks(claude).mkdir(parents=True)
    old, young = marks(claude) / "old.json", marks(claude) / "young.json"
    for file in (old, young):
        file.write_text('{"handed": []}', encoding="utf-8")
    three_days = (NOW - timedelta(days=3)).timestamp()
    os.utime(old, (three_days, three_days))
    ask(brain, "RRH")
    assert sorted(f.name for f in marks(claude).iterdir()) == ["s1.json", "young.json"]


def test_a_link_outside_the_brain_is_not_read(brain, claude, tmp_path):
    (tmp_path / "secret.md").write_text("outside words", encoding="utf-8")
    (brain / sb.INDEX).write_text(INDEX + "- [Sneak](people/../../secret.md): odd.\n", encoding="utf-8")
    assert "outside words" not in ask(brain, "sneak")


def test_main_hands_the_page_through_settings(brain, claude, tmp_path):
    ini = tmp_path / "settings.ini"
    ini.write_text(f"brain_folder={brain}\n", encoding="utf-8")
    event = {"cwd": str(tmp_path), "prompt": "RRH?", "session_id": "s9"}
    out = io.StringIO()
    from contextlib import redirect_stdout
    with redirect_stdout(out):
        assert hooks.main(["prompt"], io.StringIO(json.dumps(event)), ini, NOW) == 0
    context = json.loads(out.getvalue())["hookSpecificOutput"]["additionalContext"]
    assert "rack 4" in context
    assert Path(marks(claude) / "s9.json").is_file()


# ---------- review round 1 ----------

def start(tmp_path, source, session="s1"):
    settings = {"projects_folder": str(tmp_path / "projects"), "work_repos_folder": str(tmp_path / "work_repos"),
                "brain_folder": str(tmp_path / "_2nd_brain")}
    for key in ("projects_folder", "work_repos_folder"):
        Path(settings[key]).mkdir(exist_ok=True)
    return hooks.session_start({"cwd": str(tmp_path), "source": source, "session_id": session}, settings, NOW)


def test_a_compact_hands_a_named_page_again(tmp_path, brain, claude):
    """Your answer A: after a compact Claude may have lost the page, so it is handed again."""
    assert "rack 4" in ask(brain, "what about RRH?")
    start(tmp_path, "compact")
    assert "rack 4" in ask(brain, "what about RRH?")


def test_a_resume_or_another_session_keeps_the_mark(tmp_path, brain, claude):
    assert "rack 4" in ask(brain, "what about RRH?")
    start(tmp_path, "resume")
    start(tmp_path, "compact", session="other")
    assert "rack 4" not in ask(brain, "what about RRH?")


def test_an_unreadable_page_is_said_and_not_logged(brain, claude):
    (brain / "projects" / "rrh.md").write_bytes(b"\xff\xfe broken")
    said = ask(brain, "what about RRH?")
    assert "couldn't read projects/rrh.md" in said and "UTF-8" in said
    assert not (brain / sb.USAGE_LOG).exists()


def test_a_compact_with_no_mark_folder_is_fine(tmp_path, brain, claude):
    start(tmp_path, "compact")                       # no state folder at all: nothing to forget, no crash
    assert not marks(claude).exists()


def test_a_compact_with_a_locked_mark_still_starts(tmp_path, brain, claude, caplog):
    (marks(claude) / "s1.json").mkdir(parents=True)  # a folder where the mark file goes: unlink fails
    caplog.set_level("WARNING")
    start(tmp_path, "compact")
    assert "not removed after a compact" in caplog.text
