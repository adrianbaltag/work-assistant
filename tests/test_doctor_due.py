"""doctor_due.py: the /doctor reminder. A made-up Claude Code folder only (never the real ~/.claude)."""
import datetime
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "ticket-flow" / "scripts"))

import doctor_due  # noqa: E402

DAY = datetime.date(2026, 12, 14)


@pytest.fixture
def claude(tmp_path):
    folder = tmp_path / "claude"
    (folder / "skills" / "fruit-sorter").mkdir(parents=True)
    (folder / "settings.json").write_text("{}", encoding="utf-8")
    return folder


def test_a_fresh_state_says_a_checkup_is_due(claude):
    line = doctor_due.check(claude, DAY)
    assert line.startswith("Setup checkup is due: run /doctor")
    assert "last one: never" in line


def test_after_done_there_is_no_line(claude):
    doctor_due.done(claude, DAY)
    assert doctor_due.check(claude, DAY + datetime.timedelta(days=1)) is None


def test_a_new_skill_folder_makes_it_due_and_the_reason_names_it(claude):
    doctor_due.done(claude, DAY)
    (claude / "skills" / "new-helper").mkdir()
    line = doctor_due.check(claude, DAY + datetime.timedelta(days=1))
    assert "new-helper" in line and "last one: 12/14/2026" in line


def test_the_line_shows_only_once_a_day(claude):
    assert doctor_due.check(claude, DAY) is not None
    assert doctor_due.check(claude, DAY) is None
    assert doctor_due.check(claude, DAY + datetime.timedelta(days=1)) is not None


def test_31_days_after_the_last_checkup_it_is_due_for_30_days(claude):
    doctor_due.done(claude, DAY - datetime.timedelta(days=31))
    line = doctor_due.check(claude, DAY)
    assert "reason: 30 days" in line


def test_diff_shows_only_the_new_lines_of_the_newest_report(claude):
    reports = claude / "doctor-reports"
    reports.mkdir()
    (reports / "2026-11-14.md").write_text("skills: 12\nhooks: slow door\n", encoding="utf-8")
    (reports / "2026-12-14.md").write_text("skills: 12\nhooks: slow door\nplugins: one unused\n", encoding="utf-8")
    assert doctor_due.diff(claude) == ["plugins: one unused"]


def test_diff_with_fewer_than_two_reports_says_so(claude):
    assert doctor_due.diff(claude) == ["Fewer than 2 reports in doctor-reports/: nothing to compare."]


def test_a_broken_state_file_counts_as_fresh(claude):
    (claude / "state").mkdir()
    (claude / "state" / doctor_due.STATE_NAME).write_text("not json", encoding="utf-8")
    assert doctor_due.check(claude, DAY).startswith("Setup checkup is due")


def test_done_saves_the_date_and_a_fingerprint(claude):
    doctor_due.done(claude, DAY)
    saved = json.loads((claude / "state" / doctor_due.STATE_NAME).read_text(encoding="utf-8"))
    assert saved["last_done"] == "2026-12-14" and "skills/fruit-sorter" in saved["fingerprint"]


def test_the_session_start_hand_is_a_message_for_him_once(claude):
    first = doctor_due.session_start(claude, DAY)
    assert list(first) == ["systemMessage"] and first["systemMessage"].startswith("Setup checkup is due")
    assert doctor_due.session_start(claude, DAY) is None


def test_main_done_and_diff(claude, capsys):
    assert doctor_due.main(["done"], claude=claude, today=DAY) == 0
    assert "12/14/2026" in capsys.readouterr().out
    assert doctor_due.main(["check"], claude=claude, today=DAY) == 0
    assert capsys.readouterr().out == ""


def test_a_state_file_that_cannot_be_written_never_raises(claude):
    (claude / "state" / doctor_due.STATE_NAME).mkdir(parents=True)   # a folder in its place: no write can work
    assert doctor_due.check(claude, DAY) is None                       # no reminder it could not remember showing
