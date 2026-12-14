"""tools/convert_ticket_folder.py: an old ticket folder (tracking_log.md + ticket.md) in the new shape
(handoffs/HANDOFF.md + the ticket inside requirements.md).

All folders are fake (tmp_path) and all text is made up.
"""
import re
from datetime import datetime
from pathlib import Path

import pytest

import notes
import project_note as pn
import second_brain
from tools import convert_ticket_folder as conv

NOW = datetime(2026, 12, 14, 9, 30)

LOG = """# DEMO-42 — Tracking log

<!-- Only two things live here: what we're doing now and what comes next. -->

## Now working on
M2 — parse the alarm file
and write its tests.

## Next up
M3 — email the report,
then run it in Spyder.

## Last update
2026-10-20 — started, read the ticket.
2026-10-22 — M1 ticked, 4 tests green.
2026-10-22 — also found the alarm file may be empty.
"""

LOG_WITH_BOXES = LOG.replace("M3 — email the report,\nthen run it in Spyder.",
                             "- [x] Read the file\n- [ ] Email the report\n  and run it in Spyder\n- [ ] Schedule it")

LOG_PENDING = LOG.replace("M2 — parse the alarm file\nand write its tests.",
                          "PENDING (user, 2026-10-22): waiting for the lab admin. Draft v2.")

REQUIREMENTS = """# DEMO-42

## What we build
A small report of old alarms.

## Milestones
- [x] M1 — read the alarm file
- [ ] M2 — parse the alarm file
- [ ] M3 — email the report
- [ ] M4 — run it every morning
"""

TICKET = """# DEMO-42

Created by: Sam Example

## Description (pasted from Jira)
List the alarms older than 7 days
in a short daily report.
"""


def make_folder(root, name="DEMO-42", log=LOG, requirements=REQUIREMENTS, ticket=TICKET):
    """A fake old ticket folder: tracking_log.md, requirements.md, ticket.md (None = leave that file out)."""
    folder = root / "work_repos" / name
    folder.mkdir(parents=True)
    for file, text in (("tracking_log.md", log), ("requirements.md", requirements), ("ticket.md", ticket)):
        if text is not None:
            (folder / file).write_text(text, encoding="utf-8")
    return folder


def snapshot(folder):
    """{relative path as text: file text} for every file under the folder."""
    return {p.relative_to(folder).as_posix(): p.read_text(encoding="utf-8")
            for p in sorted(folder.rglob("*")) if p.is_file()}


def card_of(root, folder):
    """Make and sync the dashboard card of this folder, return what the card shows."""
    projects = root / "projects"
    projects.mkdir(exist_ok=True)
    card, _ = pn.create(projects, folder, "", "", NOW)
    text = (card / "note.md").read_text(encoding="utf-8")
    fields, body = notes.parse_note(text)
    goal = body.partition("## Goal")[2].split("\n## ")[0].strip()
    shown = {k: fields.get(k, "") for k in ("working_on", "next", "status", "blocked_by")}
    return shown, goal, notes.read_history(text)


def headings(text):
    return [line for line in text.splitlines() if re.match(r"#{1,2} ", line)]


# ---------- the card does not change ----------

@pytest.mark.parametrize("log", [LOG, LOG_WITH_BOXES, LOG_PENDING])
@pytest.mark.parametrize("requirements", [REQUIREMENTS, "# DEMO-42\n\nNo milestones written yet.\n"])
def test_the_card_from_the_converted_folder_is_the_card_from_the_old_folder(tmp_path, log, requirements):
    old_root, new_root = tmp_path / "old", tmp_path / "new"
    old = make_folder(old_root, log=log, requirements=requirements)
    new = make_folder(new_root, log=log, requirements=requirements)

    assert conv.main([str(new)], now=NOW) == 0

    before, after = card_of(old_root, old), card_of(new_root, new)
    assert after == before
    assert before[1].startswith("List the alarms older than 7 days")       # the goal is not empty


# ---------- the new HANDOFF.md ----------

def test_handoff_has_the_agreed_shape_and_every_last_update_line(tmp_path):
    folder = make_folder(tmp_path)
    assert conv.main([str(folder)], now=NOW) == 0
    text = (folder / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8")

    assert headings(text) == ["# HANDOFF: DEMO-42", "## Now working on", "## Next up", "## Last update",
                              "## Watch out", "## Files that matter", "## Open, Claude's ideas"]
    assert text.startswith(f"# HANDOFF: DEMO-42\nWritten {second_brain.stamp(NOW)}. True then: check the code "
                           "before acting.\nThis session: converted from tracking_log.md.\n\n")
    assert "## Now working on\nM2 — parse the alarm file\nand write its tests.\n\n## Next up\n" in text
    assert ("## Last update\n2026-10-20 — started, read the ticket.\n2026-10-22 — M1 ticked, 4 tests green.\n"
            "2026-10-22 — also found the alarm file may be empty.\n\n## Watch out\n- Nothing yet.\n\n"
            "## Files that matter\n- requirements.md\n\n## Open, Claude's ideas\n- None yet.\n") in text


def test_a_next_up_without_boxes_becomes_one_open_box(tmp_path):
    folder = make_folder(tmp_path)
    conv.main([str(folder)], now=NOW)
    text = (folder / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8")
    assert "## Next up\n- [ ] M3 — email the report, then run it in Spyder.\n\n## Last update" in text


def test_next_up_boxes_are_kept_as_they_are(tmp_path):
    folder = make_folder(tmp_path, log=LOG_WITH_BOXES)
    conv.main([str(folder)], now=NOW)
    text = (folder / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8")
    assert ("## Next up\n- [x] Read the file\n- [ ] Email the report\n  and run it in Spyder\n- [ ] Schedule it\n\n"
            "## Last update") in text


def test_an_empty_next_up_gives_no_box(tmp_path):
    log = LOG.replace("M3 — email the report,\nthen run it in Spyder.\n", "")
    folder = make_folder(tmp_path, log=log)
    assert conv.main([str(folder)], now=NOW) == 0
    text = (folder / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8")
    assert "## Next up\n\n## Last update" in text


def test_comments_and_other_headings_in_the_log_are_not_copied(tmp_path):
    log = LOG.replace("## Last update", "### Phase 2\nstill in Now? no: in Next\n\n## Last update")
    folder = make_folder(tmp_path, log=log)
    conv.main([str(folder)], now=NOW)
    text = (folder / "handoffs" / "HANDOFF.md").read_text(encoding="utf-8")
    assert "<!--" not in text
    assert "Tracking log" not in text
    assert "### Phase 2" in text          # only "# " and "## " lines are headings: this one is content


# ---------- the ticket moves into requirements.md ----------

def test_ticket_goes_to_the_end_of_requirements_and_its_description_heading_stays(tmp_path):
    folder = make_folder(tmp_path)
    old_goal = pn.ticket_goal(folder)
    assert conv.main([str(folder)], now=NOW) == 0
    text = (folder / "requirements.md").read_text(encoding="utf-8")

    assert text.startswith(REQUIREMENTS + "\n" + pn.TICKET_HEADING + "\nCreated by: Sam Example\n\n"
                           + pn.DESCRIPTION_HEADING + "\n")
    assert "# DEMO-42\n\nCreated by" not in text           # the ticket's own title line is not copied
    assert pn.ticket_goal(folder) == old_goal != ""


def test_a_missing_requirements_md_is_made_with_the_ticket_part(tmp_path):
    folder = make_folder(tmp_path, requirements=None)
    old_goal = pn.ticket_goal(folder)
    assert conv.main([str(folder)], now=NOW) == 0
    text = (folder / "requirements.md").read_text(encoding="utf-8")
    assert text.startswith("# DEMO-42\n\n" + pn.TICKET_HEADING + "\nCreated by: Sam Example\n")
    assert pn.ticket_goal(folder) == old_goal != ""


def test_requirements_that_already_hold_the_ticket_are_left_alone(tmp_path):
    kept = REQUIREMENTS + "\n" + pn.TICKET_HEADING + "\nCreated by: Sam Example\n\n" + pn.DESCRIPTION_HEADING + "\nx\n"
    folder = make_folder(tmp_path, requirements=kept)
    assert conv.main([str(folder)], now=NOW) == 0
    assert (folder / "requirements.md").read_text(encoding="utf-8") == kept
    assert (folder / "old" / "ticket.md").read_text(encoding="utf-8") == TICKET


# ---------- the old files move to old/ ----------

def test_old_files_move_to_old_and_nothing_is_deleted(tmp_path):
    folder = make_folder(tmp_path)
    assert conv.main([str(folder)], now=NOW) == 0
    assert not (folder / "tracking_log.md").exists()
    assert not (folder / "ticket.md").exists()
    assert (folder / "old" / "tracking_log.md").read_text(encoding="utf-8") == LOG
    assert (folder / "old" / "ticket.md").read_text(encoding="utf-8") == TICKET


def test_a_name_already_in_old_gets_a_number(tmp_path):
    folder = make_folder(tmp_path)
    (folder / "old").mkdir()
    (folder / "old" / "tracking_log.md").write_text("earlier", encoding="utf-8")
    (folder / "old" / "tracking_log (2).md").write_text("earlier 2", encoding="utf-8")
    assert conv.main([str(folder)], now=NOW) == 0
    assert (folder / "old" / "tracking_log.md").read_text(encoding="utf-8") == "earlier"
    assert (folder / "old" / "tracking_log (2).md").read_text(encoding="utf-8") == "earlier 2"
    assert (folder / "old" / "tracking_log (3).md").read_text(encoding="utf-8") == LOG


def test_the_command_prints_one_plain_line_per_thing_done(tmp_path, capsys):
    folder = make_folder(tmp_path)
    assert conv.main([str(folder)], now=NOW) == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 4
    assert any("handoffs" in line and "HANDOFF.md" in line for line in lines)
    assert any("requirements.md" in line for line in lines)
    assert any("tracking_log.md" in line and "old" in line for line in lines)
    assert any("ticket.md" in line and "old" in line for line in lines)


# ---------- a second run, and the refusals ----------

def test_converting_twice_changes_nothing_the_second_time(tmp_path, capsys):
    folder = make_folder(tmp_path)
    assert conv.main([str(folder)], now=NOW) == 0
    first = snapshot(folder)
    capsys.readouterr()

    assert conv.main([str(folder)], now=datetime(2027, 1, 1)) == 0
    assert snapshot(folder) == first
    assert "nothing to convert" in capsys.readouterr().out.lower()


def test_handoff_already_there_with_a_tracking_log_is_refused(tmp_path, capsys):
    folder = make_folder(tmp_path)
    (folder / "handoffs").mkdir()
    (folder / "handoffs" / "HANDOFF.md").write_text("# HANDOFF: DEMO-42\n", encoding="utf-8")
    before = snapshot(folder)

    assert conv.main([str(folder)], now=NOW) == 1
    assert snapshot(folder) == before
    assert not (folder / "old").exists()
    assert "HANDOFF.md" in capsys.readouterr().err


def test_a_missing_folder_is_a_plain_error(tmp_path, capsys):
    assert conv.main([str(tmp_path / "nope")], now=NOW) == 1
    err = capsys.readouterr().err
    assert "nope" in err and "Traceback" not in err


def test_a_log_without_its_headings_is_a_plain_error_and_nothing_changes(tmp_path, capsys):
    folder = make_folder(tmp_path, log="# DEMO-42\n\n## Now working on\nsomething\n")
    before = snapshot(folder)
    assert conv.main([str(folder)], now=NOW) == 1
    assert snapshot(folder) == before
    assert "Next up" in capsys.readouterr().err


def test_a_log_that_is_not_utf8_is_a_plain_error_and_nothing_changes(tmp_path, capsys):
    folder = make_folder(tmp_path)
    (folder / "tracking_log.md").write_bytes("## Now working on\ncaf\xe9\n".encode("cp1252"))
    assert conv.main([str(folder)], now=NOW) == 1
    assert (folder / "tracking_log.md").exists() and not (folder / "handoffs").exists()
    assert "UTF-8" in capsys.readouterr().err


def test_a_failed_write_moves_nothing_and_says_what_to_do(tmp_path, monkeypatch, capsys):
    folder = make_folder(tmp_path)
    before = snapshot(folder)

    def locked(path, text):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(conv, "write_file", locked)
    assert conv.main([str(folder)], now=NOW) == 1
    assert snapshot(folder) == before
    assert not (folder / "old").exists()
    err = capsys.readouterr().err
    assert "try again" in err and "Traceback" not in err


def test_a_write_that_fails_halfway_puts_the_first_file_back(tmp_path, monkeypatch, capsys):
    folder = make_folder(tmp_path)
    before = snapshot(folder)
    real = conv.write_file

    def second_one_fails(path, text):
        if Path(path).name == "HANDOFF.md":
            raise PermissionError(13, "Permission denied", str(path))
        real(path, text)

    monkeypatch.setattr(conv, "write_file", second_one_fails)
    assert conv.main([str(folder)], now=NOW) == 1
    assert snapshot(folder) == before
    assert not (folder / "old").exists()
    assert "try again" in capsys.readouterr().err


def test_a_folder_with_only_a_ticket_md_converts_just_the_ticket(tmp_path):
    folder = make_folder(tmp_path, log=None)
    assert conv.main([str(folder)], now=NOW) == 0
    assert not (folder / "handoffs").exists()
    assert pn.TICKET_HEADING in (folder / "requirements.md").read_text(encoding="utf-8")
    assert (folder / "old" / "ticket.md").exists()
