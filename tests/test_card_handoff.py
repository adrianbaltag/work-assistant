"""The card reads handoffs/HANDOFF.md (setup rethink M12a): which file it reads, and the card breaks of the
design review (finding 6) that live in the card: open boxes only, the date kept, sync before the move.

All folders are fake (tmp_path) and all text is made up.
"""
import os
from datetime import datetime

import pytest

import notes
import project_note as pn

NOW = datetime(2026, 12, 14, 9, 30)

HANDOFF = """# HANDOFF: DEMO-7
Written 12/13/2026 18:10 EST. True then: check the code before acting.
This session: built the report parser and its tests.

## Now working on
M2 — the weekly report

## Next up
- [x] Parse the report file
- [ ] Email the report
- [ ] Schedule it at 6:00

## Last update
2026-12-13 — M1 ticked, 6 tests green.

## Watch out
- The report file may be empty.

## Files that matter
- report.py

## Open, Claude's ideas
- None yet.
"""

LOG = "# DEMO-7 — Tracking log\n\n## Now working on\nfrom the old log\n\n## Next up\nold next\n\n## Last update\n2026-12-01 — old line.\n"


def folder(tmp_path, handoff=HANDOFF, log=None, name="DEMO-7"):
    """A fake work_repos\\<name> folder with a handoffs/HANDOFF.md (None: none) and a tracking_log.md (None: none)."""
    work = tmp_path / "work_repos" / name
    (work / "handoffs").mkdir(parents=True)
    if handoff is not None:
        (work / "handoffs" / "HANDOFF.md").write_text(handoff, encoding="utf-8")
    if log is not None:
        (work / "tracking_log.md").write_text(log, encoding="utf-8")
    return work


def projects(tmp_path):
    folder = tmp_path / "projects"
    folder.mkdir(exist_ok=True)
    return folder


def card_of(tmp_path, work):
    """A new card for the folder, synced once. Gives (fields, history)."""
    card = notes.find_project(projects(tmp_path), work.name) or notes.new_project(projects(tmp_path), work.name)
    pn.sync(projects(tmp_path), work, NOW)
    text = (card / notes.NOTE_FILE).read_text(encoding="utf-8")
    return notes.parse_note(text)[0], notes.read_history(text)


def completed(work, name, text):
    (work / "COMPLETED_HANDOFFS").mkdir(exist_ok=True)
    (work / "COMPLETED_HANDOFFS" / name).write_text(text, encoding="utf-8")


# ---------- which file the card reads ----------

def test_the_card_reads_handoff_md_before_tracking_log(tmp_path):
    work = folder(tmp_path, log=LOG)
    assert pn.card_file(work) == work / "handoffs" / "HANDOFF.md"
    fields, history = card_of(tmp_path, work)
    assert fields["working_on"] == "M2 — the weekly report"
    assert [h["text"] for h in history] == ["M1 ticked, 6 tests green."]


def test_without_handoff_md_the_card_reads_the_newest_completed_handoff(tmp_path):
    """A finished project: its last handoff moved to COMPLETED_HANDOFFS/, and the card keeps reading it."""
    work = folder(tmp_path, handoff=None, log=LOG)
    completed(work, "handoff-20261201-0900.md", HANDOFF.replace("M2 — the weekly report", "older one"))
    completed(work, "handoff-20261213-1810.md", HANDOFF)
    os.utime(work / "COMPLETED_HANDOFFS" / "handoff-20261213-1810.md", (1, 1))    # the name says newest, not the time
    assert pn.card_file(work) == work / "COMPLETED_HANDOFFS" / "handoff-20261213-1810.md"
    assert card_of(tmp_path, work)[0]["working_on"] == "M2 — the weekly report"


def test_without_any_handoff_the_card_reads_tracking_log(tmp_path):
    work = folder(tmp_path, handoff=None, log=LOG)
    (work / "COMPLETED_HANDOFFS").mkdir()                       # an empty folder is no handoff
    assert pn.card_file(work) == work / "tracking_log.md"
    assert card_of(tmp_path, work)[0]["working_on"] == "from the old log"


def test_with_no_file_at_all_the_sync_names_both_files(tmp_path):
    work = folder(tmp_path, handoff=None)
    notes.new_project(projects(tmp_path), "DEMO-7")
    assert pn.card_file(work) is None
    with pytest.raises(pn.SyncError, match="handoffs/HANDOFF.md.*tracking_log.md"):
        pn.sync(projects(tmp_path), work, NOW)
    assert not pn.needs_sync(notes.find_project(projects(tmp_path), "DEMO-7"), work)


def test_a_bad_handoff_is_named_in_the_error(tmp_path):
    work = folder(tmp_path, handoff="# HANDOFF: DEMO-7\n## Now working on\nx\n")
    notes.new_project(projects(tmp_path), "DEMO-7")
    with pytest.raises(pn.SyncError, match=r"handoffs/HANDOFF\.md has no ## Next up, ## Last update heading"):
        pn.sync(projects(tmp_path), work, NOW)


def test_a_handoff_not_saved_as_utf8_is_named_in_the_error(tmp_path):
    work = folder(tmp_path, handoff=None)
    (work / "handoffs" / "HANDOFF.md").write_bytes(HANDOFF.replace("report", "café").encode("cp1252"))
    notes.new_project(projects(tmp_path), "DEMO-7")
    with pytest.raises(pn.SyncError, match=r"handoffs/HANDOFF\.md is not saved as UTF-8"):
        pn.sync(projects(tmp_path), work, NOW)


def test_a_handoff_written_into_an_old_folder_needs_a_sync(tmp_path):
    work = folder(tmp_path, handoff=None, log=LOG)
    card = notes.new_project(projects(tmp_path), "DEMO-7")
    pn.sync(projects(tmp_path), work, NOW)
    assert not pn.needs_sync(card, work)
    (work / "handoffs" / "HANDOFF.md").write_text(HANDOFF, encoding="utf-8")
    assert pn.needs_sync(card, work)
    pn.sync(projects(tmp_path), work, NOW)
    assert not pn.needs_sync(card, work)


def test_create_fills_the_card_from_a_handoff_and_says_so(tmp_path, capsys):
    work = folder(tmp_path)
    ini = tmp_path / "settings.ini"
    ini.write_text(f"projects_folder={projects(tmp_path)}\nwork_repos_folder={tmp_path / 'work_repos'}\n",
                   encoding="utf-8")
    assert pn.main(["create", "DEMO-7"], ini, NOW) == 0
    assert "filled from handoffs/HANDOFF.md" in capsys.readouterr().out
    assert pn.main(["sync", "DEMO-7"], ini, NOW) == 0
    assert "updated from handoffs/HANDOFF.md" in capsys.readouterr().out


# ---------- break 1: open boxes only ----------

def test_next_up_is_the_open_boxes_only_in_order(tmp_path):
    fields = card_of(tmp_path, folder(tmp_path))[0]
    assert fields["next"] == "Email the report; Schedule it at 6:00"


def test_a_box_may_run_on_over_more_lines(tmp_path):
    text = HANDOFF.replace("- [ ] Email the report\n", "- [ ] Email the report\n  to the lab team\n")
    assert card_of(tmp_path, folder(tmp_path, handoff=text))[0]["next"] == (
        "Email the report to the lab team; Schedule it at 6:00")


def test_every_box_ticked_leaves_next_empty(tmp_path):
    text = HANDOFF.replace("- [ ]", "- [x]")
    assert card_of(tmp_path, folder(tmp_path, handoff=text))[0]["next"] == ""


def test_a_capital_x_and_a_star_bullet_still_count_as_boxes(tmp_path):
    text = HANDOFF.replace("- [x] Parse", "* [X] Parse").replace("- [ ] Email", "* [ ] Email")
    assert card_of(tmp_path, folder(tmp_path, handoff=text))[0]["next"] == "Email the report; Schedule it at 6:00"


# ---------- break 2: the date is kept ----------

def test_the_last_update_keeps_its_own_date_not_today(tmp_path):
    history = card_of(tmp_path, folder(tmp_path))[1]
    assert [(h["date"], h["who"]) for h in history] == [("2026-12-13", "Claude")]


# ---------- break 3: sync before the move ----------

def test_sync_before_the_move_keeps_the_whole_history_once(tmp_path):
    """The swap: sync, the old handoff moves to COMPLETED_HANDOFFS/, the new one carries the newest Last update line."""
    work = folder(tmp_path)
    card_of(tmp_path, work)                                        # an earlier sync: the 12-13 line
    old = work / "handoffs" / "HANDOFF.md"
    old.write_text(HANDOFF.replace("6 tests green.", "6 tests green.\n2026-12-14 — M2 ticked, 9 tests green."),
                   encoding="utf-8")
    card_of(tmp_path, work)                                        # the sync before the move
    (work / "COMPLETED_HANDOFFS").mkdir()
    os.rename(old, work / "COMPLETED_HANDOFFS" / "handoff-20261214-0930.md")
    new = ("# HANDOFF: DEMO-7\nWritten 12/14/2026 09:30 EST. True then: check the code before acting.\n"
           "This session: what is left of the report.\n\n## Now working on\nM3 — schedule it\n\n"
           "## Next up\n- [ ] Schedule it at 6:00\n\n## Last update\n2026-12-14 — M2 ticked, 9 tests green.\n\n"
           "## Watch out\n- None.\n\n## Files that matter\n- report.py\n\n## Open, Claude's ideas\n- None.\n")
    old.write_text(new, encoding="utf-8")
    fields, history = card_of(tmp_path, work)
    assert (fields["working_on"], fields["next"]) == ("M3 — schedule it", "Schedule it at 6:00")
    assert [(h["date"], h["text"]) for h in history] == [("2026-12-14", "M2 ticked, 9 tests green."),
                                                        ("2026-12-13", "M1 ticked, 6 tests green.")]


# ---------- ticket.md went into requirements.md (M12b) ----------

def requirements(work, text):
    (work / "requirements.md").write_text(text, encoding="utf-8")


PASTED = "# DEMO-7\n\n## Milestones\n- [ ] M1 — parse\n\n## The ticket, as pasted (never change)\nCreated by: Mike\n\n"


def test_the_goal_comes_from_the_pasted_ticket_in_requirements_md(tmp_path):
    work = folder(tmp_path)
    requirements(work, PASTED + "Reports are late.\n\nFix the   parser.\n")
    (work / "ticket.md").write_text("# DEMO-7\n\n## Description (pasted from Jira)\nOld words.\n", encoding="utf-8")
    assert pn.ticket_goal(work) == "Reports are late. Fix the parser."


def test_a_converted_ticket_keeps_its_description_heading_and_the_same_goal(tmp_path):
    work = folder(tmp_path)
    requirements(work, PASTED + "Some note above.\n\n## Description (pasted from Jira)\nReports are late.\n")
    assert pn.ticket_goal(work) == "Reports are late."


def test_without_the_pasted_part_the_goal_falls_back_to_ticket_md(tmp_path):
    work = folder(tmp_path)
    requirements(work, "# DEMO-7\n\n## Milestones\n- [ ] M1 — parse\n")
    (work / "ticket.md").write_text("# DEMO-7\n\n## Description (pasted from Jira)\nOld words.\n", encoding="utf-8")
    assert pn.ticket_goal(work) == "Old words."


def test_only_the_pasted_part_means_a_new_folder(tmp_path):
    assert not pn.only_pasted(folder(tmp_path, handoff=None))      # no requirements.md
    (tmp_path / "w").mkdir()
    new, _ = pn.start_work_folder(tmp_path / "w", "ABC-1", "Fix it.", "Mike")
    assert pn.only_pasted(new)
    text = (new / "requirements.md").read_text(encoding="utf-8")
    requirements(new, text.replace("# ABC-1\n", "# ABC-1\n\n- Status: WAITING FOR CREATOR\n"))
    assert not pn.only_pasted(new)                                 # Claude started the requirements
    requirements(new, "# ABC-1\n\nnotes by hand\n")
    assert not pn.only_pasted(new)                                 # no pasted part: an old folder
