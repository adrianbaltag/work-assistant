"""skill_runs.py (retro): logs each skill run and makes Claude record clean or a note before it stops.
A made-up Claude Code folder only."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ticket-flow" / "skills" / "retro" / "scripts"))

import skill_runs  # noqa: E402


@pytest.fixture
def claude(tmp_path):
    return tmp_path / "claude"


def ran(claude, skill="handoff", session="s1", project="/made/up/repo"):
    skill_runs.log_run(claude, session, project, skill)


def test_a_skill_run_shows_in_the_report(claude):
    ran(claude)
    assert "handoff" in "\n".join(skill_runs.report(claude, session="s1"))


def test_the_gate_blocks_until_clean_or_a_note(claude):
    ran(claude)
    message = skill_runs.gate(claude, "s1")
    assert "handoff" in message and "clean" in message and "note" in message
    skill_runs.clean(claude, "handoff")
    assert skill_runs.gate(claude, "s1") is None


def test_a_note_makes_the_gate_ask_one_time_or_every_time(claude):
    ran(claude)
    skill_runs.note(claude, "handoff", "the file had no time stamp")
    message = skill_runs.gate(claude, "s1")
    assert "one-time, or every time?" in message
    skill_runs.answer(claude, "handoff", "one-time")
    assert skill_runs.gate(claude, "s1") is None


def test_every_time_stays_open_until_fixed(claude):
    ran(claude)
    skill_runs.note(claude, "handoff", "the file had no time stamp")
    skill_runs.answer(claude, "handoff", "every-time")
    assert skill_runs.gate(claude, "s1") is None                 # nothing left to ask this session
    assert "handoff" in skill_runs.open_line(claude)             # but it is still open
    skill_runs.fixed(claude, "handoff", "Stamp the file name with the script's NOW.")
    assert skill_runs.open_line(claude) is None


def test_skip_closes_an_every_time_note(claude):
    ran(claude)
    skill_runs.note(claude, "handoff", "the file had no time stamp")
    skill_runs.answer(claude, "handoff", "every-time")
    skill_runs.answer(claude, "handoff", "skip")
    assert skill_runs.open_line(claude) is None


def test_two_sessions_with_a_correction_are_flagged(claude):
    for session in ("s1", "s2"):
        ran(claude, session=session)
        skill_runs.note(claude, "handoff", f"a mistake in {session}")
        skill_runs.answer(claude, "handoff", "one-time")
    assert any("corrected in 2 sessions" in line for line in skill_runs.report(claude, session="s2"))


def test_the_gate_lets_go_after_2_blocks_and_leaves_it_open(claude):
    ran(claude)
    assert skill_runs.gate(claude, "s1") is not None
    assert skill_runs.gate(claude, "s1") is not None
    assert skill_runs.gate(claude, "s1") is None
    assert "handoff" in "\n".join(skill_runs.report(claude, session="s1"))


def test_the_gate_only_asks_about_this_sessions_skills(claude):
    ran(claude, session="other")
    assert skill_runs.gate(claude, "s1") is None


def test_answer_needs_a_known_word(claude):
    ran(claude)
    skill_runs.note(claude, "handoff", "x")
    with pytest.raises(skill_runs.Refusal):
        skill_runs.answer(claude, "handoff", "sometimes")


def test_a_note_for_a_skill_that_did_not_run_is_refused(claude):
    with pytest.raises(skill_runs.Refusal, match="did not run"):
        skill_runs.note(claude, "handoff", "x")


def test_a_missing_folder_is_made(claude):
    ran(claude)
    assert (claude / "state" / skill_runs.LOG_NAME).exists()


def test_a_log_that_cannot_be_written_never_raises_from_the_hook(claude):
    (claude / "state" / skill_runs.LOG_NAME).mkdir(parents=True)     # a folder in its place: no write can work
    ran(claude)                                                      # no exception
    assert skill_runs.gate(claude, "s1") is None


def test_a_typed_slash_word_counts_only_when_it_is_a_skill(tmp_path, claude):
    (claude / "skills" / "handoff").mkdir(parents=True)
    (claude / "skills" / "handoff" / "SKILL.md").write_text("---\nname: handoff\n---\n", encoding="utf-8")
    plugin_skills = tmp_path / "plugin-skills"
    (plugin_skills / "retro").mkdir(parents=True)
    (plugin_skills / "retro" / "SKILL.md").write_text("---\nname: retro\n---\n", encoding="utf-8")
    assert skill_runs.typed_skill("/handoff now", claude, tmp_path, plugin_skills) == "handoff"
    assert skill_runs.typed_skill("/ticket-flow:retro", claude, tmp_path, plugin_skills) == "ticket-flow:retro"
    assert skill_runs.typed_skill("/clear", claude, tmp_path, plugin_skills) is None
    assert skill_runs.typed_skill("plain words", claude, tmp_path, plugin_skills) is None


def test_the_log_line_holds_date_project_and_skill(claude):
    ran(claude)
    line = json.loads((claude / "state" / skill_runs.LOG_NAME).read_text(encoding="utf-8").splitlines()[0])
    assert line["skill"] == "handoff" and line["project"] == "/made/up/repo" and line["kind"] == "log"
    assert line["stamp"][:4].isdigit()


def test_the_command_line_note_and_its_refusal(claude, capsys):
    ran(claude)
    assert skill_runs.main(["note", "handoff", "no stamp"], claude=claude) == 0
    assert skill_runs.main(["answer", "handoff", "maybe"], claude=claude) == 1
    assert "one-time" in capsys.readouterr().err


def test_an_every_time_answer_says_the_next_step(claude, capsys):
    ran(claude)
    skill_runs.note(claude, "handoff", "no stamp")
    assert skill_runs.main(["answer", "handoff", "every-time"], claude=claude) == 0
    out = capsys.readouterr().out
    assert "one line" in out and "fix:" in out and "fixed handoff" in out


def test_waiting_lists_this_sessions_open_runs_and_writes_nothing(claude):
    ran(claude)
    before = (claude / "state" / skill_runs.LOG_NAME).read_text(encoding="utf-8")
    assert [run["skill"] for run in skill_runs.waiting(claude, "s1")] == ["handoff"]
    assert skill_runs.waiting(claude, "other") == []
    assert (claude / "state" / skill_runs.LOG_NAME).read_text(encoding="utf-8") == before
