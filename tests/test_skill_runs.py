"""skill_runs.py (retro): keeps each skill run Claude logs, its note, the user's answer and the fix.
A made-up Claude Code folder only."""
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ticket-flow" / "skills" / "retro" / "scripts"))

import skill_runs  # noqa: E402

RETRO_TEXT = ROOT / "ticket-flow" / "skills" / "retro" / "SKILL.md"


@pytest.fixture
def claude(tmp_path):
    return tmp_path / "claude"


def ran(claude, skill="handoff", session="s1", project="/made/up/repo"):
    skill_runs.log_run(claude, session, project, skill)


def said(claude, session="s1"):
    """What `report` prints for this session, as one text."""
    return "\n".join(skill_runs.report(claude, session=session))


def test_a_skill_run_shows_in_the_report(claude):
    ran(claude)
    assert "handoff" in "\n".join(skill_runs.report(claude, session="s1"))


def test_a_run_waits_for_clean_or_a_note(claude):
    ran(claude)
    assert "handoff (check)" in said(claude)
    skill_runs.clean(claude, "handoff")
    assert "handoff (closed)" in said(claude)


def test_a_note_waits_for_one_time_or_every_time(claude):
    ran(claude)
    skill_runs.note(claude, "handoff", "the file had no time stamp")
    assert "Open: handoff (ask): the file had no time stamp" in said(claude)
    skill_runs.answer(claude, "handoff", "one-time")
    assert "handoff (closed)" in said(claude) and "Open:" not in said(claude)


def test_every_time_stays_open_until_fixed(claude):
    ran(claude)
    skill_runs.note(claude, "handoff", "the file had no time stamp")
    skill_runs.answer(claude, "handoff", "every-time")
    assert "Open: handoff (every-time): the file had no time stamp" in said(claude)
    skill_runs.fixed(claude, "handoff", "Stamp the file name with the script's NOW.")
    assert "Open:" not in said(claude)


def test_skip_closes_an_every_time_note(claude):
    ran(claude)
    skill_runs.note(claude, "handoff", "the file had no time stamp")
    skill_runs.answer(claude, "handoff", "every-time")
    skill_runs.answer(claude, "handoff", "skip")
    assert "Open:" not in said(claude)


def test_two_sessions_with_a_correction_are_flagged(claude):
    for session in ("s1", "s2"):
        ran(claude, session=session)
        skill_runs.note(claude, "handoff", f"a mistake in {session}")
        skill_runs.answer(claude, "handoff", "one-time")
    assert any("corrected in 2 sessions" in line for line in skill_runs.report(claude, session="s2"))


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


def test_a_log_that_cannot_be_written_never_raises(claude):
    (claude / "state" / skill_runs.LOG_NAME).mkdir(parents=True)     # a folder in its place: no write can work
    ran(claude)                                                      # no exception
    assert skill_runs.main(["log", "handoff", "--session", "s1"], claude=claude) == 0
    assert said(claude) == "No skill runs logged yet."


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


# ---------- redesign M6b: no hook runs this script since M4, so its hook parts are gone ----------

def test_skill_runs_has_no_gate_and_its_help_names_no_hook(claude, capsys):
    for gone in ("gate", "waiting", "open_line", "typed_skill"):
        assert not hasattr(skill_runs, gone), gone
    with pytest.raises(SystemExit) as refused:                   # argparse: no such action
        skill_runs.main(["gate", "--session", "s1"], claude=claude)
    assert refused.value.code == 2 and "invalid choice: 'gate'" in capsys.readouterr().err
    for word in ("hook", "gate", "the door"):
        assert word not in skill_runs.__doc__.lower(), word
    # `log` stays: Claude runs it by hand, as retro/SKILL.md says
    assert "`log <skill> --project <working folder>`" in RETRO_TEXT.read_text(encoding="utf-8")
    assert skill_runs.main(["log", "handoff", "--session", "manual", "--project", "/made/up/repo"], claude=claude) == 0
    assert "handoff (check)" in "\n".join(skill_runs.report(claude, session="manual"))


def test_a_run_logged_by_hand_gets_the_day_as_its_session(claude):
    """M6b review: the retro text said `--session manual` for every run, so every run had the same session:
    "corrected in 2 sessions" could never show, and "this session" listed every run ever logged."""
    assert "--session manual" not in RETRO_TEXT.read_text(encoding="utf-8")
    for day in ("2026-12-19", "2026-12-20"):
        assert skill_runs.main(["log", "handoff", "--project", "/made/up/repo"], claude=claude, today=day) == 0
        skill_runs.note(claude, "handoff", f"a mistake on {day}")
        skill_runs.answer(claude, "handoff", "one-time")
    lines = skill_runs.report(claude)
    assert lines[0] == "Skills that ran this session: handoff (closed)"          # the newest day only
    assert "handoff: corrected in 2 sessions: a fix that is forever (one line in it)" in lines

