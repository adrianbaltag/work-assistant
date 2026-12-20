"""brain_projects.py: a project's pages in the second brain: read them, write them, check them (redesign M1).

Folders are made up (tmp_path), all names and values too. Git in a test is the real git, in a tmp folder.
Part 1 came with the functions it tests, from tests/test_project_note.py, test_sync_stamp.py, test_card_handoff.py,
test_review_fixes.py, test_ticket_gate.py, test_reopen.py and test_hooks_handoff.py: same behaviour, new home.
"""
import os
import subprocess
import sys
import time
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

import brain_projects as bp
import notes
import second_brain as sb

NOW = datetime(2026, 12, 18, 9, 30)

HANDOFF = """# late-orders: handoff

<!-- Only the three headings below are read.
     ## Next up = the next step. -->

## Now working on
M2 — parse the alarm file
and write its tests.

## Next up
M3 — email the report,
then run it in Spyder.

## Last update
2026-10-22 — M1 ticked, 4 tests green.
"""

BOXES = """# late-orders: handoff

## Now working on
M2 — the weekly report

## Next up
- [x] Parse the report file
- [ ] Email the report
- [ ] Schedule it at 6:00

## Last update
- 2026-12-13 — M1 ticked, 6 tests green.
"""


# ====================== Part 1: moved in with their functions ======================

# ---------- read_handoff: the three headings of handoff.md ----------

def test_read_handoff_joins_each_section_into_one_line_and_skips_comments():
    assert bp.read_handoff(HANDOFF) == {"now": "M2 — parse the alarm file and write its tests.",
                                        "next": "M3 — email the report, then run it in Spyder.",
                                        "last": ["2026-10-22 — M1 ticked, 4 tests green."]}


def test_read_handoff_headings_are_case_insensitive_and_sections_may_be_empty():
    assert bp.read_handoff("## NOW WORKING ON\n\n## next up\n\n## Last Update\n") == {"now": "", "next": "", "last": []}


def test_read_handoff_missing_headings_is_a_plain_error():
    with pytest.raises(bp.PageProblem, match="handoff.md has no ## Next up, ## Last update heading"):
        bp.read_handoff("## Now working on\nsomething\n")


def test_read_handoff_takes_the_three_headings_wherever_they_are():
    text = ("# late-orders: handoff\n\n## Watch out\n- The file may be empty.\n\n## Last update\n- 2026-12-13 — a.\n\n"
            "## Files that matter\n- report.py\n\n## Next up\nthe next step\n\n## Now working on\nthe step of now\n")
    assert bp.read_handoff(text) == {"now": "the step of now", "next": "the next step", "last": ["- 2026-12-13 — a."]}


def test_read_handoff_only_level_1_and_2_headings_end_a_section():
    log = bp.read_handoff(HANDOFF.replace("then run it in Spyder.", "### Phase 2\n#42 needs review."))
    assert log["next"] == "M3 — email the report, ### Phase 2 #42 needs review."


def test_next_up_is_the_open_boxes_only_in_order():
    assert bp.read_handoff(BOXES)["next"] == "Email the report; Schedule it at 6:00"


def test_a_box_may_run_on_over_more_lines():
    text = BOXES.replace("- [ ] Email the report\n", "- [ ] Email the report\n  to the lab team\n")
    assert bp.read_handoff(text)["next"] == "Email the report to the lab team; Schedule it at 6:00"


def test_every_box_ticked_leaves_next_empty():
    assert bp.read_handoff(BOXES.replace("- [ ]", "- [x]"))["next"] == ""


def test_a_capital_x_and_a_star_bullet_still_count_as_boxes():
    text = BOXES.replace("- [x] Parse", "* [X] Parse").replace("- [ ] Email", "* [ ] Email")
    assert bp.read_handoff(text)["next"] == "Email the report; Schedule it at 6:00"


def last_lines(*lines):
    """HANDOFF with these lines under ## Last update (instead of the one it has)."""
    return bp.read_handoff(HANDOFF.replace("2026-10-22 — M1 ticked, 4 tests green.\n", "\n".join(lines) + "\n"))["last"]


def test_read_handoff_last_update_is_the_newest_dated_line_wherever_it_is():
    assert last_lines("2026-10-22 — newer.", "2026-10-21 — older.") == ["2026-10-22 — newer."]   # newest on top
    assert last_lines("2026-10-21 — older.", "2026-10-22 — newer.") == ["2026-10-22 — newer."]   # appended at bottom
    assert last_lines("- 2026-10-21 — older.", "- 2026-10-22 — bullet.") == ["- 2026-10-22 — bullet."]
    assert last_lines("no date here", "2026-10-21 — dated.") == ["2026-10-21 — dated."]       # a dated line wins


def test_read_handoff_last_update_without_dates_is_the_first_line():
    assert last_lines("first undated.", "second undated.") == ["first undated."]


def test_read_handoff_last_update_keeps_every_line_of_the_newest_day():
    assert last_lines("2026-10-22 — one.", "2026-10-21 — older.", "2026-10-22 — two.") == [
        "2026-10-22 — one.", "2026-10-22 — two."]


def test_undated_lines_after_a_dated_line_belong_to_that_entry():
    assert last_lines("2026-10-22 — M1 ticked,", "4 tests green.", "2026-10-21 — older.", "more older") == [
        "2026-10-22 — M1 ticked, 4 tests green."]
    assert last_lines("2026-10-21 — older.", "second line of older.", "2026-10-22 — newer.", "- and its detail") == [
        "2026-10-22 — newer. - and its detail"]


def test_lines_before_the_first_dated_line_are_not_an_entry():
    assert last_lines("stray note", "2026-10-21 — dated.") == ["2026-10-21 — dated."]


def test_a_line_of_only_bold_marks_under_last_update_is_ignored():
    assert last_lines("2026-10-22 — M2 ticked", "**", "- **", "****") == ["2026-10-22 — M2 ticked"]
    assert last_lines("**") == []                              # nothing real there: no entry, no crash


def test_last_update_splits_date_and_text_with_any_dash():
    assert bp.last_update("2026-10-21 — grill-me done: D1-D9 decided.") == ("2026-10-21", "grill-me done: D1-D9 decided.")
    assert bp.last_update("2026-10-21 - short dash") == ("2026-10-21", "short dash")
    assert bp.last_update("no date here") == (None, "no date here")
    assert bp.last_update("- 2026-10-21 — as a bullet") == ("2026-10-21", "as a bullet")
    assert bp.last_update("") is None


def test_bold_dates_and_the_date_colon_form():
    assert bp.last_update("**2026-10-21** — M1 ticked") == ("2026-10-21", "M1 ticked")
    assert bp.last_update("**2026-10-21 — M1 ticked**") == ("2026-10-21", "M1 ticked")
    assert bp.last_update("- **2026-10-21:** M1 ticked") == ("2026-10-21", "M1 ticked")
    assert bp.last_update("Date: 2026-10-21 — M1 ticked") == ("2026-10-21", "M1 ticked")


# ---------- PENDING in Now working on ----------

def test_status_from_now_working_on():
    assert bp.status_from("M2 — parse the file") == ("active", "")
    assert bp.status_from("PENDING (user, 2026-10-22): waiting for the lab admin (`q.md`). More text.") == (
        "pending", "waiting for the lab admin (`q.md`).")
    assert bp.status_from("pending: vendor reply") == ("pending", "vendor reply")
    assert bp.status_from("PENDING") == ("pending", "")


def test_working_on_from_now_working_on():
    assert bp.working_on_from("M2 — parse the file") == "M2 — parse the file"
    assert bp.working_on_from("**M4 — demo login** · Done when: demo check prints") == (
        "M4 — demo login · Done when: demo check prints")              # Markdown bold marks dropped
    # pending: the reason is already in blocked_by, so only the text after it
    assert bp.working_on_from("PENDING (user, 2026-10-22): waiting for the lab admin. Draft v2. Idea.") == (
        "Draft v2. Idea.")
    assert bp.working_on_from("PENDING (user, 2026-10-22): waiting for the lab admin.") == ""
    assert bp.working_on_from("PENDING") == ""
    assert bp.working_on_from("- M2 — parse the file") == "M2 — parse the file"       # a bullet goes


@pytest.mark.parametrize("text", [
    "- PENDING (user, 2026-10-22): waiting for the lab admin. More.",
    "* **PENDING** (user, 2026-10-22): waiting for the lab admin. More.",
    "**PENDING:** waiting for the lab admin. More.",
    "pending: waiting for the lab admin. More.",
])
def test_pending_with_bullets_and_bold_marks(text):
    assert bp.pending_parts(text) == ("waiting for the lab admin.", "More.")


@pytest.mark.parametrize("text", [
    "Pending review of M3",
    "PENDING the lab admin",
    "M2 — PENDING items list",
    "pendingness: none",
])
def test_pending_needs_a_bracket_or_a_colon(text):
    assert bp.pending_parts(text) is None
    assert bp.status_from(text) == ("active", "")


def test_pending_reason_is_not_cut_at_an_abbreviation():
    text = "PENDING (user, 2026-10-22): waiting for Dr. Smith to reply. Draft v2 meanwhile."
    assert bp.pending_parts(text) == ("waiting for Dr. Smith to reply.", "Draft v2 meanwhile.")
    assert bp.pending_parts("PENDING: reply from J. Smith, e.g. by mail. Next.") == (
        "reply from J. Smith, e.g. by mail.", "Next.")
    assert bp.pending_parts("PENDING: waiting for the vendor. then more") == ("waiting for the vendor. then more", "")


# ---------- the milestones in requirements.md ----------

REQUIREMENTS = """# DEMO-42 — Requirements

<!-- - [ ] M9 — a commented-out line is not a milestone -->
## Milestones
- [ ] M<n> — <what it delivers> · Done when: <proof>
- [x] M1 — read the alarm file · Done when: test_read_alarms passes
- [X] M2 — parse it · Done when: user check — numbers match Spyder
- [ ] M3a — email the report · Done when: test_email passes
* [ ] M3b — schedule it · Done when: user check — it runs at 6:00
- [x] Mx — not a milestone ID
  - [ ] m4 — written in lower case · Done when: user check — ok
"""


def test_read_milestones_in_file_order_with_ticked_or_not():
    assert bp.read_milestones(REQUIREMENTS) == {"M1": True, "M2": True, "M3a": False, "M3b": False, "M4": False}


def test_template_lines_with_placeholders_are_not_milestones():
    assert bp.read_milestones("- [ ] M1 — <what it delivers> · Done when: <proof>\n") == {}
    assert bp.read_milestones("none yet — waiting for approval\n") == {}


def test_angle_brackets_inside_a_code_quote_do_not_hide_a_milestone():
    text = ("- [x] M5 — catch the `'<ticket> NOT closed'` error · Done when: test_not_closed passes\n"
            "- [ ] M6 — move `<id>.csv` and `<id>.log` · Done when: user check — both moved\n")
    assert bp.read_milestones(text) == {"M5": True, "M6": False}


def test_a_placeholder_outside_the_code_quotes_still_hides_the_line():
    assert bp.read_milestones("- [ ] M1 — <what it delivers> in `job.py` · Done when: <proof>\n") == {}
    assert bp.read_milestones("- [ ] M2 — fix `job.py` · Done when: <proof>\n") == {}
    assert bp.read_milestones("- [ ] M3 — a lone ` mark <what it delivers>\n") == {}


def test_milestone_lines_written_a_little_differently_still_count():
    text = ("- [x] **M1** — bold ID\n- [x] M3A — capital letter\n"
            "- [x] M4 — latency < 5 ms and > 2 ms · Done when: test_latency passes\n")
    assert bp.read_milestones(text) == {"M1": True, "M3a": True, "M4": True}


def test_milestone_names_are_the_short_names_in_file_order():
    assert bp.milestone_names(REQUIREMENTS) == {
        "M1": "read the alarm file", "M2": "parse it", "M3a": "email the report",
        "M3b": "schedule it", "M4": "written in lower case"}
    # bold ID and `code` marks dropped, cut before "· Done when", no dash after the ID
    assert bp.milestone_names("- [ ] **M7** — job logic in `job.py` · Done when: 10 tests pass\n") == {
        "M7": "job logic in job.py"}
    assert bp.milestone_names("- [ ] M8: a colon\n- [ ] M9\n") == {"M8": "a colon", "M9": ""}


def test_requirements_text_of_a_folder_without_the_page_is_empty(tmp_path):
    assert bp.requirements_text(tmp_path) == ""
    (tmp_path / "requirements.md").write_text("\ufeff" + REQUIREMENTS, encoding="utf-8")   # Notepad adds a BOM
    assert bp.read_milestones(bp.requirements_text(tmp_path))["M1"] is True
    (tmp_path / "requirements.md").write_bytes("- [x] M1 — caf\u00e9 \u2013 a\n".encode("cp1252"))  # saved as ANSI
    assert bp.read_milestones(bp.requirements_text(tmp_path)) == {"M1": True}


# ---------- steps: working on and next, from the milestones or from the handoff ----------

def steps_with(tmp_path, requirements):
    (tmp_path / "requirements.md").write_text(requirements, encoding="utf-8")
    return bp.steps(tmp_path, bp.read_handoff(HANDOFF))


def test_steps_with_a_checklist_come_from_it(tmp_path):
    assert steps_with(tmp_path, REQUIREMENTS) == {"working_on": "M3a of 5 · email the report", "next": "M3b · schedule it"}


def test_a_milestone_without_a_name_is_just_its_number(tmp_path):
    assert steps_with(tmp_path, "- [ ] M1\n- [ ] M2\n") == {"working_on": "M1 of 2", "next": "M2"}


def test_on_the_last_milestone_or_all_done_next_comes_from_the_handoff(tmp_path):
    assert steps_with(tmp_path, "- [x] M1 — a\n- [ ] M2 — b · Done when: ok\n") == {
        "working_on": "M2 of 2 · b", "next": "M3 — email the report, then run it in Spyder."}
    assert steps_with(tmp_path, "- [x] M1 — a\n- [x] M2 — b\n") == {
        "working_on": "All 2 milestones done", "next": "M3 — email the report, then run it in Spyder."}


def test_steps_without_a_checklist_come_from_the_handoff(tmp_path):
    assert bp.steps(tmp_path, bp.read_handoff(HANDOFF)) == {
        "working_on": "M2 — parse the alarm file and write its tests.",
        "next": "M3 — email the report, then run it in Spyder."}


# ---------- where a ticket stands: state_of_text and is_closed ----------

WAITING = """# DEMO-42 — requirements

**Status:** WAITING FOR CREATOR (since 2026-11-14)

## Questions for the creator (Maria)
1. Is it right that only late orders count?
"""

CONFIRMED = """# DEMO-42 — requirements

**Status:** CONFIRMED BY CREATOR (2026-11-15)

## The creator's yes
Pasted:
> Yes, go ahead.
(Maria, Slack, 2026-11-15)
"""

MILESTONES = """
## Milestones
{approved}
- [x] M1 — read the file · Done when: test_read passes
- [ ] M2 — parse the alarm file · Done when: test_parse passes
- [ ] M3 — email the report · Done when: user check — report arrives
"""

DRAFT = CONFIRMED + MILESTONES.format(approved="")
PLANNED = CONFIRMED + MILESTONES.format(approved="Plan approved by Sam (2026-11-15)\n")
ALL_TICKED = PLANNED.replace("- [ ]", "- [x]")
CLOSED = ALL_TICKED + "\n## Closed\n> Works, thanks.\n(Maria, Slack, 2026-11-20)\n"
OLD = MILESTONES.format(approved="")                      # a ticket from before ticket-flow: no Status line
OLD_NO_MILESTONES = "# DEMO-42\n\nSend a report of the late orders every morning.\n"
# An old ticket whose own text has a line that starts with "Status:". It is a requirement, not our Status line.
OLD_STATUS_BULLET = "# DEMO-42\n\n- Status: only open alarms count\n- Status : closed ones are skipped\n" + OLD
YES_LINE = "\n**Status:** CONFIRMED BY CREATOR (2026-11-15)\n\n## The creator's yes\nTold by Sam: go ahead.\n\n"
REOPENED = CLOSED + "\n## Reopened (2026-11-22): the report skips Sundays\n"
FIX = "- [ ] M4 — Sundays counted · Done when: test_sundays passes\n"
REOPENED_WITH_FIX = REOPENED + FIX                      # the fix milestone goes under the ## Reopened heading
FIX_TICKED = REOPENED + FIX.replace("- [ ]", "- [x]")
CLOSED_AGAIN = REOPENED + "\n## Closed\nClosed by Sam (2026-11-25): fixed.\n"
DROPPED = "\n## Closed\nClosed by Sam (2026-11-21): dropped.\n"


@pytest.mark.parametrize("reqs, state", [
    ("", "new"),
    ("<!-- nothing yet -->\n", "new"),
    (OLD_NO_MILESTONES, "old"),
    (OLD, "old"),
    (WAITING, "waiting"),
    (CONFIRMED, "plan"),
    (DRAFT, "plan"),                                        # milestones, but the engineer did not approve them yet
    (CONFIRMED + "\nPlan approved by Sam (2026-11-15)\n", "plan"),      # approved, but there is no milestone line
    (PLANNED, "build"),
    (ALL_TICKED, "done"),
    (CLOSED, "closed"),
    (CLOSED.replace("## Closed", "   ## Closed"), "closed"),            # copied with the skill's indent,
    (CLOSED.replace("## Closed", "## Closed (2026-11-20)"), "closed"),  # or with a date after it
    (CLOSED.replace("## Closed", "## Closed: 2026-11-20"), "closed"),
    (ALL_TICKED + "\n## Closed questions\nNone.\n", "done"),            # another heading that only starts the same
    (ALL_TICKED + "\nWe said ## Closed comes later.\n", "done"),
    (PLANNED.replace("**Status:** CONFIRMED", "Status: confirmed"), "build"),      # typed by hand, a little differently
    (WAITING + "\nWe write CONFIRMED BY CREATOR here once Maria says yes.\n", "waiting"),   # prose is not the Status line
    (OLD_STATUS_BULLET, "old"),                             # a requirement that starts with "Status:" is not it either
    (OLD_STATUS_BULLET + YES_LINE, "plan"),                 # the yes counts wherever it is added, also below that bullet
    (OLD_STATUS_BULLET + YES_LINE + "Plan approved by Sam (2026-11-15)\n", "build"),
    ("**Status:** draft, not sent yet\n", "old"),            # only the two Status lines the skill writes count
    (WAITING + YES_LINE, "plan"),                           # an old waiting line left in: the yes wins
    ("<!-- **Status:** CONFIRMED BY CREATOR -->\n" + WAITING, "waiting"),          # a commented-out line does not count
])
def test_the_state_of_a_ticket_comes_from_its_requirements_text(reqs, state):
    assert bp.state_of_text(reqs) == state


@pytest.mark.parametrize("reqs, state", [
    (REOPENED, "reopened"),                                 # every milestone ticked: the fix needs a new milestone
    (FIX_TICKED, "done"),                                   # the fix is built: time to close again
    (REOPENED_WITH_FIX, "build"),                           # the fix milestone is the open one
    (CLOSED_AGAIN, "closed"),                               # closed again: a second ## Closed under the reopen
    (CLOSED.replace("## Closed", "## Reopened: too early\n\n## Closed"), "closed"),     # order in the file decides
    (CLOSED + "\n   ## Reopened\n", "reopened"),            # copied with an indent
    (CLOSED + "\n## Reopened: 2026-11-22\n", "reopened"),
    (CLOSED + "\n## Reopened questions\nNone.\n", "closed"),     # another heading that only starts the same
    (CLOSED + "\n<!-- ## Reopened -->\n", "closed"),        # a commented-out line does not count
    # closed wins at every stage (a dropped ticket can end anywhere)
    (WAITING + DROPPED, "closed"),
    (CONFIRMED + DROPPED, "closed"),
    (PLANNED + DROPPED, "closed"),
    (OLD + DROPPED, "closed"),
    # reopened before the creator's yes: back where it stood
    (WAITING + "\n## Closed\nDropped.\n\n## Reopened (2026-11-22): back on\n", "waiting"),
    (PLANNED + "\n## Closed\nDropped.\n\n## Reopened (2026-11-22): back on\n", "build"),
])
def test_the_newest_of_closed_and_reopened_decides(reqs, state):
    assert bp.state_of_text(reqs) == state


@pytest.mark.parametrize("reqs, closed", [
    (CLOSED, True), (REOPENED, False), (CLOSED_AGAIN, True), (PLANNED, False), (ALL_TICKED, False),
    (WAITING + "\n## Closed\nDropped.\n", True), ("", False),
])
def test_is_closed_is_the_one_answer(reqs, closed):
    assert bp.is_closed(reqs) is closed


def test_the_pasted_ticket_is_never_read_as_the_tickets_state():
    pasted = "# ABC-1\n\n## The ticket, as pasted (never change)\nCreated by: Mike\n\n"
    assert bp.state_of_text(pasted + "Reports are late.\n") == "new"
    tricky = pasted + "- Status: CONFIRMED BY Dana\nPlan approved by Dana\n- [x] M1 — x\n## Closed\n"
    assert bp.state_of_text(tricky) == "new"
    waiting = pasted.replace("# ABC-1\n", "# ABC-1\n\n- Status: WAITING FOR CREATOR\n") + "Reports are late.\n"
    assert bp.state_of_text(waiting) == "waiting"


def test_with_need_proof_a_confirmed_line_counts_only_with_the_creators_yes_under_it():
    no_yes = "**Status:** CONFIRMED BY CREATOR (2026-11-15)\n"
    assert bp.state_of_text(no_yes) == "plan"
    assert bp.state_of_text(no_yes, need_proof=True) == "waiting"
    assert bp.state_of_text(CONFIRMED, need_proof=True) == "plan"                    # Pasted: a quote, who where when
    assert bp.state_of_text(no_yes + YES_LINE, need_proof=True) == "plan"            # Told by <name>: <words>
    own = no_yes + "\n## The creator's yes\nSaid in this chat: build it.\n(own project, Sam, 2026-11-15)\n"
    assert bp.state_of_text(own, need_proof=True) == "plan"


# ====================== Part 2: the tests named in the plan (M1) ======================

OVERVIEW = """---
title: Late orders report
priority: high
tags: reports, sql
jira: DEMO-42
my_blocker:
repo:
---

## Goal
Send the late orders report every morning.
It goes to the lab team.
"""
BLOCKED = OVERVIEW.replace("my_blocker:", "my_blocker: waiting for the lab key")


def made_up(tmp_path):
    """A made-up brain (the starter folders and index.md) and an empty work_repos folder next to it."""
    brain = tmp_path / "_2nd_brain"
    sb.make_starter(brain)
    work_repos = tmp_path / "work_repos"
    work_repos.mkdir()
    return brain, work_repos


def project(brain, name="late-orders", overview=OVERVIEW, **pages):
    """A made-up project folder in the brain: overview.md, and each page given by its name (handoff="...")."""
    folder = brain / "projects" / name
    folder.mkdir(parents=True)
    (folder / "overview.md").write_text(overview, encoding="utf-8")
    for page, text in pages.items():
        (folder / f"{page}.md").write_text(text, encoding="utf-8")
    return folder


# ---------- reading ----------

def test_overview_fields_and_goal_are_read(tmp_path):
    brain, _ = made_up(tmp_path)
    assert bp.read_overview(project(brain, overview=BLOCKED)) == {
        "title": "Late orders report", "priority": "high", "tags": "reports, sql", "jira": "DEMO-42",
        "my_blocker": "waiting for the lab key", "repo": "",
        "goal": "Send the late orders report every morning.\nIt goes to the lab team."}


def test_a_missing_field_gets_its_default(tmp_path):
    brain, _ = made_up(tmp_path)
    only_a_goal = "---\ntitle:\ntags: reports\n---\n\n## Goal\nOnly a goal.\n\n## Links\nNot the goal.\n"
    assert bp.read_overview(project(brain, overview=only_a_goal)) == {
        "title": "late-orders", "priority": "normal", "tags": "reports", "jira": "", "my_blocker": "", "repo": "",
        "goal": "Only a goal."}


def test_an_overview_with_no_fields_block_is_still_read(tmp_path):
    brain, _ = made_up(tmp_path)
    overview = bp.read_overview(project(brain, overview="Just a line I typed.\n"))
    assert (overview["title"], overview["priority"], overview["repo"]) == ("late-orders", "normal", "")
    assert overview["goal"] == "Just a line I typed."         # no ## Goal heading: the text is the goal


def test_the_repo_is_work_repos_name_unless_the_overview_names_another_place(tmp_path):
    brain, work_repos = made_up(tmp_path)
    assert bp.repo_of(project(brain), work_repos) == work_repos / "late-orders"
    elsewhere = project(brain, "work-assistant", OVERVIEW.replace("repo:", "repo: ~/x"))
    assert bp.repo_of(elsewhere, work_repos) == Path.home() / "x"
    assert bp.repo_of(brain / "projects" / "late-orders", "") is None      # no work_repos folder set, no repo: line


def row_of(tmp_path, overview=OVERVIEW, repo=True, **pages):
    """The row of one made-up project, late-orders. repo=True: its folder in work_repos is there (no git)."""
    brain, work_repos = made_up(tmp_path)
    if repo:
        (work_repos / "late-orders").mkdir()
    return bp.read_project(project(brain, overview=overview, **pages), work_repos, NOW)


SPLIT = "- [x] M1 — a\n- [x] M2 — b\n- [x] M3a — c\n- [ ] M3b — d\n- [ ] M4 — e\n"      # M3 was split in two


def test_the_row_counts_the_ticked_milestones_a_split_one_as_two(tmp_path):
    row = row_of(tmp_path, handoff=HANDOFF, requirements=SPLIT)
    assert (row["milestones_done"], row["milestones_total"]) == (3, 5)        # what the page's thin bar shows
    assert row["working_on"] == "M3b of 5 · d"


def test_a_project_with_no_checklist_counts_no_milestones(tmp_path):
    row = row_of(tmp_path, handoff=HANDOFF)
    assert (row["milestones_done"], row["milestones_total"]) == (0, 0)
    assert (bp.problem_row(tmp_path, "x")["milestones_done"], bp.problem_row(tmp_path, "x")["milestones_total"]) == (0, 0)


def test_working_on_and_next_come_from_the_milestones(tmp_path):
    row = row_of(tmp_path, handoff=HANDOFF, requirements=PLANNED)          # 3 milestones, M1 ticked
    assert (row["working_on"], row["next"]) == ("M2 of 3 · parse the alarm file", "M3 · email the report")
    assert (row["id"], row["title"], row["priority"], row["tags"], row["jira"]) == (
        "late-orders", "Late orders report", "high", "reports, sql", "DEMO-42")
    assert row["goal"] == "Send the late orders report every morning.\nIt goes to the lab team."
    assert (row["status"], row["shown_status"], row["blocked"], row["blockers"]) == ("active", "active", False, [])
    assert row["linked"] is True and row["git"] is None and row["notes_behind"] is False


def test_no_milestones_means_working_on_and_next_come_from_the_handoff(tmp_path):
    row = row_of(tmp_path, handoff=BOXES)
    assert (row["working_on"], row["next"]) == ("M2 — the weekly report", "Email the report; Schedule it at 6:00")


def test_a_project_with_no_handoff_yet_has_empty_working_on_and_next(tmp_path):
    row = row_of(tmp_path)
    assert (row["working_on"], row["next"], row["history"], row["status"]) == ("", "", [], "active")


def test_pending_in_now_working_on_gives_status_pending_and_its_reason(tmp_path):
    paused = HANDOFF.replace("M2 — parse the alarm file\nand write its tests.",
                             "PENDING (user, 2026-10-22): waiting for the lab admin. Draft v2 meanwhile.")
    row = row_of(tmp_path, handoff=paused)
    assert (row["status"], row["shown_status"], row["blocked_by"]) == ("pending", "pending", "waiting for the lab admin.")
    assert row["working_on"] == "Draft v2 meanwhile."
    assert row["blockers"] == [{"by": "log", "text": "waiting for the lab admin."}] and row["blocked"] is True


def test_your_blocker_shows_pending_by_you(tmp_path):
    row = row_of(tmp_path, overview=BLOCKED, handoff=HANDOFF)
    assert (row["status"], row["shown_status"]) == ("active", "pending")
    assert row["my_blocker"] == "waiting for the lab key"
    assert row["blockers"] == [{"by": "you", "text": "waiting for the lab key"}] and row["blocked"] is True


def test_no_repo_and_no_requirements_is_an_idea(tmp_path):
    brain, work_repos = made_up(tmp_path)
    idea = project(brain, "some-day", handoff=HANDOFF)                 # your notes on it: still an idea
    assert bp.is_idea(idea, work_repos) is True
    row = bp.read_project(idea, work_repos, NOW)
    assert (row["status"], row["linked"], row["quiet"]) == ("idea", False, False)
    planned = project(brain, "planned", requirements=PLANNED)          # requirements, no repo yet: not an idea
    assert bp.is_idea(planned, work_repos) is False
    (work_repos / "started").mkdir()
    started = project(brain, "started")                                # a repo, no requirements yet: not an idea
    assert bp.is_idea(started, work_repos) is False
    assert bp.read_project(started, work_repos, NOW)["status"] == "active"


def test_a_closed_ticket_is_ready_to_complete(tmp_path):
    brain, work_repos = made_up(tmp_path)
    for name, requirements, ready in [("closed", CLOSED, "closed"), ("reopened", REOPENED, ""),
                                      ("closed-again", CLOSED_AGAIN, "closed"), ("open", PLANNED, "")]:
        (work_repos / name).mkdir()
        row = bp.read_project(project(brain, name, requirements=requirements), work_repos, NOW)
        assert row["ready"] == ready, name
    # the other answers the page knows: you decide when it is done
    assert bp.read_project(project(brain, "old", requirements=OLD), work_repos, NOW)["ready"] == "old_ticket"
    (work_repos / "bare").mkdir()
    assert bp.read_project(project(brain, "bare"), work_repos, NOW)["ready"] == "no_requirements"
    assert bp.read_project(project(brain, "some-day"), work_repos, NOW)["ready"] == "no_ticket"


def test_history_is_the_last_update_lines_newest_first(tmp_path):
    lines = ("- 2026-12-16 — M1 ticked\n- 2026-12-18 — M3 ticked,\n  9 tests pass\n"
             "- 2026-12-17 — M2 ticked\n- 2026-12-18 — review passed\n")
    row = row_of(tmp_path, handoff=HANDOFF.replace("2026-10-22 — M1 ticked, 4 tests green.\n", lines))
    assert row["history"] == [{"date": "2026-12-18", "text": "M3 ticked, 9 tests pass"},
                              {"date": "2026-12-18", "text": "review passed"},
                              {"date": "2026-12-17", "text": "M2 ticked"},
                              {"date": "2026-12-16", "text": "M1 ticked"}]


# ---------- git ----------

def git(repo, *args):
    """Run the real git in a made-up repo and give what it printed."""
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, encoding="utf-8", check=True)
    return done.stdout.strip()


def new_repo(folder):
    """A made-up git repo on branch main, with no commit yet."""
    folder.mkdir(parents=True, exist_ok=True)
    git(folder, "init", "-q")
    git(folder, "symbolic-ref", "HEAD", "refs/heads/main")
    for key, value in (("user.email", "sam@example.com"), ("user.name", "Sam"), ("commit.gpgsign", "false")):
        git(folder, "config", key, value)
    return folder


def commit(repo, name="job.py", text="x = 1\n", message="first job"):
    """Commit one file. Gives the commit's time, in seconds."""
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", name)
    git(repo, "commit", "-q", "-m", message)
    return int(git(repo, "log", "-1", "--format=%ct"))


def set_time(file, seconds):
    """Make a file look last changed at this time."""
    os.utime(file, (seconds, seconds))


def test_git_line_gives_the_last_commit_the_branch_and_the_unsaved_count(tmp_path):
    repo = new_repo(tmp_path / "late-orders")
    when = commit(repo)
    (repo / "job.py").write_text("x = 2\n", encoding="utf-8")             # one changed file
    (repo / "new.py").write_text("y = 1\n", encoding="utf-8")             # one new file
    assert bp.git_line(repo) == {"commit": git(repo, "rev-parse", "--short", "HEAD"), "subject": "first job",
                                 "when": when, "branch": "main", "unsaved": 2}


def test_a_folder_that_is_no_git_repo_has_no_git_line(tmp_path):
    assert bp.git_line(tmp_path) is None
    assert bp.git_line(tmp_path / "not-there") is None
    assert bp.git_line(None) is None                          # a project with no repo at all
    repo = new_repo(tmp_path / "late-orders")
    commit(repo)
    (repo / "docs").mkdir()
    assert bp.git_line(repo / "docs") is None                 # a folder inside a repo is not a repo of its own


def test_no_git_program_gives_no_git_line_and_no_error(tmp_path, monkeypatch):
    repo = new_repo(tmp_path / "late-orders")
    commit(repo)
    monkeypatch.setenv("PATH", str(tmp_path / "no-programs-here"))
    assert bp.git_line(repo) is None


def test_a_git_call_that_takes_too_long_gives_no_git_line(tmp_path, monkeypatch):
    repo = new_repo(tmp_path / "late-orders")
    commit(repo)
    limits = []

    def too_slow(command, **options):
        limits.append(options.get("timeout"))
        raise subprocess.TimeoutExpired(command, options.get("timeout"))

    monkeypatch.setattr(subprocess, "run", too_slow)
    assert bp.git_line(repo) is None
    assert limits and all(0 < limit <= 5 for limit in limits)  # 5 seconds for the repo's git calls in all (M3a)


def test_a_repo_with_no_commit_yet_is_not_behind(tmp_path):
    brain, work_repos = made_up(tmp_path)
    repo = new_repo(work_repos / "late-orders")
    folder = project(brain)                                   # no handoff.md
    line = bp.git_line(repo)
    assert (line["commit"], line["branch"], line["unsaved"]) == ("", "main", 0)
    assert bp.notes_behind(folder, line) is False
    assert bp.notes_behind(folder, None) is False             # no git repo at all
    assert bp.read_project(folder, work_repos, NOW)["notes_behind"] is False


def test_notes_are_behind_when_the_handoff_is_older_than_the_newest_commit(tmp_path):
    brain, work_repos = made_up(tmp_path)
    repo = new_repo(work_repos / "late-orders")
    when = commit(repo)
    folder = project(brain, handoff=HANDOFF)
    set_time(folder / "handoff.md", when - 60)
    assert bp.notes_behind(folder, bp.git_line(repo)) is True
    row = bp.read_project(folder, work_repos, NOW)
    assert row["notes_behind"] is True and row["git"] == bp.git_line(repo) and row["git"]["subject"] == "first job"


def test_notes_are_not_behind_when_the_handoff_is_newer(tmp_path):
    brain, work_repos = made_up(tmp_path)
    repo = new_repo(work_repos / "late-orders")
    when = commit(repo)
    folder = project(brain, handoff=HANDOFF)
    set_time(folder / "handoff.md", when + 60)
    assert bp.notes_behind(folder, bp.git_line(repo)) is False
    assert bp.read_project(folder, work_repos, NOW)["notes_behind"] is False
    set_time(folder / "handoff.md", when)                     # written in the same second as the commit
    assert bp.notes_behind(folder, bp.git_line(repo)) is False


def test_no_handoff_and_a_commit_means_notes_behind(tmp_path):
    brain, work_repos = made_up(tmp_path)
    repo = new_repo(work_repos / "late-orders")
    commit(repo)
    folder = project(brain)
    assert bp.notes_behind(folder, bp.git_line(repo)) is True
    assert bp.read_project(folder, work_repos, NOW)["notes_behind"] is True


# ---------- the list ----------

NOON = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)      # today at 12:00, on this laptop's clock


def age(folder, days):
    """Make every file in the folder look last changed this many days before NOON."""
    for file in folder.rglob("*"):
        if file.is_file():
            set_time(file, (NOON - timedelta(days=days)).timestamp())


def test_project_folders_are_the_folders_that_hold_an_overview_a_to_z(tmp_path):
    brain, _ = made_up(tmp_path)
    for name in ("beta", "Alpha", "gamma"):
        project(brain, name)
    (brain / "projects" / "no-overview").mkdir()
    (brain / "projects" / "loose.md").write_text("a page, not a project\n", encoding="utf-8")
    assert [folder.name for folder in bp.project_folders(brain)] == ["Alpha", "beta", "gamma"]   # capitals don't count
    assert bp.project_folders(tmp_path / "no-brain-here") == []


def test_one_unreadable_page_gives_a_problem_row_and_the_rest_still_show(tmp_path):
    brain, work_repos = made_up(tmp_path)
    project(brain, "good", handoff=HANDOFF)
    (project(brain, "bad") / "handoff.md").write_bytes("## Now working on\ncaf\u00e9\n".encode("cp1252"))
    project(brain, "torn", handoff="## Now working on\nsomething\n")           # two headings are gone
    rows = {row["id"]: row for row in bp.list_projects(brain, work_repos, NOW)}
    assert set(rows) == {"good", "bad", "torn"}
    assert "problem" not in rows["good"] and rows["good"]["working_on"].startswith("M2")
    problem = rows["bad"]["problem"]
    assert str(Path("bad") / "handoff.md") in problem and "UTF-8" in problem and "Save As" in problem
    assert rows["bad"]["working_on"] == problem and rows["bad"]["title"] == "bad"      # the row itself shows it
    assert set(rows["bad"]) == set(rows["good"]) | {"problem"}                         # every value the page reads
    assert "## Next up, ## Last update" in rows["torn"]["problem"] and "Put the headings back" in rows["torn"]["problem"]


def test_a_project_that_cannot_be_read_says_why_in_plain_words(tmp_path, monkeypatch):
    brain, work_repos = made_up(tmp_path)
    project(brain, "locked", handoff=HANDOFF)
    where = r"C:\Users\me\_2nd_brain\projects\locked\overview.md"      # a Windows path: backslashes

    def denied(folder):
        raise PermissionError(13, "Permission denied", where)
    monkeypatch.setattr(bp, "read_overview", denied)
    problem = bp.list_projects(brain, work_repos, NOW)[0]["problem"]
    assert "Permission denied" in problem
    assert problem.count(where) == 1
    assert "[Errno" not in problem and "\\\\" not in problem


def test_projects_sort_critical_first_then_longest_untouched(tmp_path):
    brain, work_repos = made_up(tmp_path)
    for name, priority, days in [("fresh", "normal", 1), ("stale", "high", 9), ("urgent", "critical", 2),
                                 ("older", "normal", 4)]:
        age(project(brain, name, OVERVIEW.replace("priority: high", f"priority: {priority}"), requirements=PLANNED), days)
    rows = bp.list_projects(brain, work_repos, NOON)
    assert [row["id"] for row in rows] == ["urgent", "stale", "older", "fresh"]
    assert [row["days_ago"] for row in rows] == [2, 9, 4, 1]
    assert [row["quiet"] for row in rows] == [False, True, False, False]           # untouched for 7 days or more


def test_days_ago_counts_the_newest_of_the_brain_pages_and_the_repo(tmp_path):
    brain, work_repos = made_up(tmp_path)
    folder = project(brain, handoff=HANDOFF)
    repo = work_repos / "late-orders"
    (repo / "script" / "src").mkdir(parents=True)
    (repo / "script" / "job.py").write_text("x = 1\n", encoding="utf-8")

    def days_ago():
        return bp.read_project(folder, work_repos, NOON)["days_ago"]

    age(folder, 5)
    age(repo, 9)
    assert days_ago() == 5                                    # the brain pages are the newest
    age(repo, 2)
    assert days_ago() == 2                                    # a file in the repo is the newest
    set_time(folder / "handoff.md", (NOON - timedelta(days=1)).timestamp())
    assert days_ago() == 1                                    # one brain page changed after that


# ---------- the check ----------

def in_step(tmp_path):
    """A made-up brain and work_repos that fit: one project, late-orders, with its repo folder."""
    brain, work_repos = made_up(tmp_path)
    (work_repos / "late-orders").mkdir()
    project(brain, requirements=PLANNED)
    return brain, work_repos


def test_check_names_a_repo_with_no_brain_folder(tmp_path):
    brain, work_repos = in_step(tmp_path)
    assert bp.check(brain, work_repos) == []
    (work_repos / "orphan").mkdir()
    problems = bp.check(brain, work_repos)
    assert len(problems) == 1 and "orphan" in problems[0] and "projects/orphan/" in problems[0]
    # a project may name its repo on the overview's repo: line: that folder has its brain folder
    project(brain, "new-name", OVERVIEW.replace("repo:", f"repo: {work_repos / 'orphan'}"), requirements=PLANNED)
    assert bp.check(brain, work_repos) == []


def test_check_names_a_project_whose_repo_is_not_there(tmp_path):
    brain, work_repos = in_step(tmp_path)
    project(brain, "moved-away", requirements=PLANNED)
    problems = bp.check(brain, work_repos)
    assert len(problems) == 1 and "moved-away" in problems[0] and str(work_repos / "moved-away") in problems[0]


def test_check_does_not_name_an_idea(tmp_path):
    brain, work_repos = in_step(tmp_path)
    project(brain, "some-day", handoff=HANDOFF)               # no requirements.md, no repo
    assert bp.check(brain, work_repos) == []


def test_check_names_each_notes_file_left_in_a_repo(tmp_path):
    brain, work_repos = in_step(tmp_path)
    repo = work_repos / "late-orders"
    (repo / "handoffs").mkdir()
    (repo / "tracking_log.md").write_text("## Now working on\n", encoding="utf-8")
    (repo / "plan.md").write_text("# The plan\n", encoding="utf-8")                # PLAN.md in small letters
    (repo / "README.md").write_text("# Late orders\n", encoding="utf-8")           # these two stay in a repo
    (repo / "docs" / "diagrams").mkdir(parents=True)
    problems = bp.check(brain, work_repos)
    assert len(problems) == 3
    for name in ("tracking_log.md", "handoffs", "plan.md"):
        assert sum(name in line for line in problems) == 1, name
    assert all("late-orders" in line and "projects/late-orders/" in line for line in problems)
    (repo / "Docs" / "Research").mkdir(parents=True)                               # docs/research, with capitals
    assert len(bp.check(brain, work_repos)) == 4


def test_check_names_a_glossary_left_in_work_repos(tmp_path):
    brain, work_repos = in_step(tmp_path)
    (work_repos / "glossary.md").write_text("# Team words\n", encoding="utf-8")
    problems = bp.check(brain, work_repos)
    assert len(problems) == 1 and "glossary.md" in problems[0] and str(brain / "GLOSSARY.md") in problems[0]


def test_check_skips_hidden_folders_and_loose_files_in_work_repos(tmp_path):
    brain, work_repos = in_step(tmp_path)
    (work_repos / ".git").mkdir()
    (work_repos / ".claude").mkdir()
    (work_repos / "_templates").mkdir()                       # a name that starts with _ was never a project folder
    (work_repos / "CLAUDE.md").write_text("The rules.\n", encoding="utf-8")
    assert bp.check(brain, work_repos) == []


def test_check_names_a_project_page_that_cannot_be_read(tmp_path):
    brain, work_repos = in_step(tmp_path)
    (work_repos / "bad").mkdir()
    (project(brain, "bad") / "overview.md").write_bytes("---\ntitle: caf\u00e9\n---\n".encode("cp1252"))
    problems = bp.check(brain, work_repos)
    assert len(problems) == 1 and str(Path("bad") / "overview.md") in problems[0] and "UTF-8" in problems[0]


def test_check_says_when_a_folder_from_the_settings_is_not_there(tmp_path):
    brain, work_repos = in_step(tmp_path)
    gone = bp.check(tmp_path / "no-brain", work_repos)
    assert len(gone) == 1 and str(tmp_path / "no-brain") in gone[0] and "brain_folder=" in gone[0]
    gone = bp.check(brain, tmp_path / "no-work-repos")
    assert len(gone) == 1 and str(tmp_path / "no-work-repos") in gone[0] and "work_repos_folder=" in gone[0]


def settings_ini(tmp_path, brain, work_repos):
    file = tmp_path / "settings.ini"
    file.write_text(f"brain_folder={brain}\nwork_repos_folder={work_repos}\n", encoding="utf-8")
    return file


def test_check_prints_0_problems_and_exits_0(tmp_path, capsys):
    brain, work_repos = in_step(tmp_path)
    assert bp.main(["check"], settings_path=settings_ini(tmp_path, brain, work_repos)) == 0
    assert capsys.readouterr().out == "0 problems\n"


def test_check_prints_the_count_and_exits_1(tmp_path, capsys):
    brain, work_repos = in_step(tmp_path)
    (work_repos / "orphan").mkdir()
    (work_repos / "GLOSSARY.md").write_text("# Team words\n", encoding="utf-8")
    assert bp.main(["check"], settings_path=settings_ini(tmp_path, brain, work_repos)) == 1
    printed = capsys.readouterr().out.splitlines()
    assert len(printed) == 3 and "orphan" in printed[0] and "GLOSSARY.md" in printed[1] and printed[2] == "2 problems"
    (work_repos / "GLOSSARY.md").unlink()
    assert bp.main(["check"], settings_path=settings_ini(tmp_path, brain, work_repos)) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "1 problem"


@pytest.mark.parametrize("line, says", [
    ("work_repos_folder={work_repos}\n", "brain_folder="),
    ("brain_folder={brain}\n", "work_repos_folder="),
])
def test_check_with_a_setting_missing_says_what_to_add(tmp_path, capsys, line, says):
    brain, work_repos = in_step(tmp_path)
    (tmp_path / "settings.ini").write_text(line.format(brain=brain, work_repos=work_repos), encoding="utf-8")
    assert bp.main(["check"], settings_path=tmp_path / "settings.ini") == 1
    printed = capsys.readouterr()
    assert says in printed.err and "settings.ini" in printed.err and printed.out == ""


# ---------- writing ----------

def index_of(brain):
    return (brain / "index.md").read_text(encoding="utf-8")


def locked(monkeypatch, name):
    """From now on the file with this name can't be saved: another program has it open (as on Windows)."""
    real = os.replace

    def replace(temp, target):
        if Path(target).name == name:
            raise PermissionError(13, "The process cannot access the file", str(target))
        return real(temp, target)

    monkeypatch.setattr(os, "replace", replace)


def test_new_project_makes_the_overview_and_its_index_line(tmp_path):
    brain, _ = made_up(tmp_path)
    folder = bp.new_project(brain, "late-orders", title="Late orders report",
                            goal="Send the report every morning.\nIt goes to the lab team.")
    assert folder == brain / "projects" / "late-orders"
    assert (folder / "overview.md").read_text(encoding="utf-8") == (
        "---\ntitle: Late orders report\npriority: normal\ntags:\njira:\nmy_blocker:\nrepo:\n---\n\n"
        "## Goal\nSend the report every morning.\nIt goes to the lab team.\n")
    line = "- [Late orders report | late-orders](projects/late-orders/overview.md): Send the report every morning."
    assert f"Holds: {sb.CATEGORIES['projects']}\n{line}\n\n## completed_projects\n" in index_of(brain)
    assert sb.check_index(brain) == []
    assert [found.name for found in bp.project_folders(brain)] == ["late-orders"]
    # no title, no goal, the code somewhere else
    other = bp.new_project(brain, "work-assistant", repo="~/Desktop/work-assistant")
    assert bp.read_overview(other) == {"title": "work-assistant", "priority": "normal", "tags": "", "jira": "",
                                       "my_blocker": "", "repo": "~/Desktop/work-assistant", "goal": ""}
    assert (f"{line}\n- [work-assistant](projects/work-assistant/overview.md): the project work-assistant.\n"
            in index_of(brain))
    assert sb.check_index(brain) == []


def test_new_project_refuses_a_name_that_is_there(tmp_path):
    brain, _ = made_up(tmp_path)
    folder = bp.new_project(brain, "late-orders", title="Late orders report")
    overview, index = (folder / "overview.md").read_text(encoding="utf-8"), index_of(brain)
    with pytest.raises(FileExistsError):
        bp.new_project(brain, "late-orders", title="Another one")
    assert (folder / "overview.md").read_text(encoding="utf-8") == overview and index_of(brain) == index


@pytest.mark.parametrize("name", ["", "../late-orders", "late orders", "late(orders)", ".hidden", "a/b"])
def test_new_project_refuses_a_name_the_index_cannot_hold(tmp_path, name):
    brain, _ = made_up(tmp_path)
    index = index_of(brain)
    with pytest.raises(ValueError):
        bp.new_project(brain, name)
    assert list((brain / "projects").iterdir()) == [] and index_of(brain) == index
    assert not (brain / "late-orders").exists()


def test_new_project_cleans_a_title_the_index_cannot_hold(tmp_path):
    brain, _ = made_up(tmp_path)
    folder = bp.new_project(brain, "late-orders", title="Late [orders] | the\nreport (v2)")
    assert bp.read_overview(folder)["title"] == "Late orders the report v2"
    assert "- [Late orders the report v2 | late-orders](projects/late-orders/overview.md): " in index_of(brain)
    assert sb.check_index(brain) == []


def test_new_project_makes_the_projects_folder_when_it_is_missing(tmp_path):
    brain, _ = made_up(tmp_path)
    (brain / "projects").rmdir()
    assert bp.new_project(brain, "late-orders").is_dir() and sb.check_index(brain) == []


def test_new_project_takes_the_folder_back_when_the_index_cannot_be_saved(tmp_path, monkeypatch):
    brain, _ = made_up(tmp_path)
    index = index_of(brain)
    locked(monkeypatch, "index.md")
    with pytest.raises(notes.Locked, match="index.md"):
        bp.new_project(brain, "late-orders")
    assert not (brain / "projects" / "late-orders").exists() and index_of(brain) == index
    assert [left.name for left in brain.iterdir() if ".tmp" in left.name] == []


def test_new_project_in_a_brain_with_no_index_says_what_to_fix(tmp_path):
    brain = tmp_path / "_2nd_brain"
    brain.mkdir()
    with pytest.raises(sb.BrainError, match="index.md"):
        bp.new_project(brain, "late-orders")
    assert list(brain.iterdir()) == []


def test_set_overview_changes_only_the_fields_sent(tmp_path):
    brain, _ = made_up(tmp_path)
    before = OVERVIEW.replace("repo:\n", "repo:\nowner: Sam\n")              # a line of your own stays too
    folder = project(brain, overview=before)
    bp.set_overview(folder, {"priority": "critical", "my_blocker": "waiting for\nthe lab key"})
    assert (folder / "overview.md").read_text(encoding="utf-8") == before.replace(
        "priority: high", "priority: critical").replace("my_blocker:", "my_blocker: waiting for the lab key")
    bp.set_overview(folder, {"my_blocker": ""})
    assert (folder / "overview.md").read_text(encoding="utf-8") == before.replace("priority: high", "priority: critical")


def test_add_update_puts_a_dated_line_first_under_last_update(tmp_path):
    brain, _ = made_up(tmp_path)
    before = HANDOFF.replace("2026-10-22 — M1", "- 2026-10-22 — M1") + "\n## Watch out\n- The file may be empty.\n"
    folder = project(brain, handoff=before)
    bp.add_update(folder, "M2 ticked,\n  9 tests pass", date(2026, 12, 18))
    assert (folder / "handoff.md").read_text(encoding="utf-8") == before.replace(
        "## Last update\n", "## Last update\n- 2026-12-18 — M2 ticked, 9 tests pass\n")
    bp.add_update(folder, "review passed", datetime(2026, 12, 19, 8, 0))
    assert [entry["text"] for entry in bp.read_history((folder / "handoff.md").read_text(encoding="utf-8"))] == [
        "review passed", "M2 ticked, 9 tests pass", "M1 ticked, 4 tests green."]


def test_add_update_makes_the_handoff_when_it_is_missing(tmp_path):
    brain, _ = made_up(tmp_path)
    folder = project(brain)
    bp.add_update(folder, "idea written down", date(2026, 12, 18))
    assert (folder / "handoff.md").read_text(encoding="utf-8") == (
        "# late-orders: handoff\n\n## Now working on\n## Next up\n## Last update\n- 2026-12-18 — idea written down\n")


def test_add_update_puts_the_heading_back_when_the_handoff_lost_it(tmp_path):
    brain, _ = made_up(tmp_path)
    folder = project(brain, handoff="# late-orders: handoff\n\n## Now working on\nM2\n\n## Next up\nM3\n")
    bp.add_update(folder, "M1 ticked", date(2026, 12, 18))
    assert bp.read_handoff((folder / "handoff.md").read_text(encoding="utf-8")) == {
        "now": "M2", "next": "M3", "last": ["- 2026-12-18 — M1 ticked"]}


def test_set_section_replaces_only_that_section(tmp_path):
    brain, _ = made_up(tmp_path)
    folder = project(brain, handoff=HANDOFF)
    bp.set_section(folder, "Next up", "- [ ] M3 — email the report\n- [ ] run it in Spyder\n")
    assert (folder / "handoff.md").read_text(encoding="utf-8") == HANDOFF.replace(
        "M3 — email the report,\nthen run it in Spyder.", "- [ ] M3 — email the report\n- [ ] run it in Spyder")
    bp.set_section(folder, "## Now working on", "M3 — email the report")
    assert bp.read_handoff((folder / "handoff.md").read_text(encoding="utf-8")) == {
        "now": "M3 — email the report", "next": "M3 — email the report; run it in Spyder",
        "last": ["2026-10-22 — M1 ticked, 4 tests green."]}
    with pytest.raises(ValueError, match="Last update"):
        bp.set_section(folder, "Last update", "not through this door")


def test_set_section_makes_the_handoff_when_it_is_missing(tmp_path):
    brain, _ = made_up(tmp_path)
    folder = project(brain)
    bp.set_section(folder, "Now working on", "think it over")
    assert (folder / "handoff.md").read_text(encoding="utf-8") == (
        "# late-orders: handoff\n\n## Now working on\nthink it over\n## Next up\n## Last update\n")


def test_a_page_open_in_another_program_is_left_as_it_was(tmp_path, monkeypatch):
    brain, _ = made_up(tmp_path)
    folder = project(brain, handoff=HANDOFF)
    locked(monkeypatch, "overview.md")
    locked(monkeypatch, "handoff.md")
    with pytest.raises(notes.Locked, match="overview.md"):
        bp.set_overview(folder, {"priority": "critical"})
    with pytest.raises(notes.Locked, match="handoff.md"):
        bp.add_update(folder, "M2 ticked", date(2026, 12, 18))
    with pytest.raises(notes.Locked, match="handoff.md"):
        bp.set_section(folder, "Next up", "something else")
    assert (folder / "overview.md").read_text(encoding="utf-8") == OVERVIEW
    assert (folder / "handoff.md").read_text(encoding="utf-8") == HANDOFF
    assert sorted(left.name for left in folder.iterdir()) == ["handoff.md", "overview.md"]      # no half-saved file


def test_writing_into_a_project_folder_that_is_gone_makes_nothing(tmp_path):
    brain, _ = made_up(tmp_path)
    gone = brain / "projects" / "gone"
    for write in (lambda: bp.add_update(gone, "a line", date(2026, 12, 18)),
                  lambda: bp.set_section(gone, "Next up", "a step"),
                  lambda: bp.set_overview(gone, {"priority": "high"})):
        with pytest.raises(FileNotFoundError):
            write()
    assert not gone.exists()


# ====================== Part 3: repairs after the M1 review ======================

# ---------- note 1: only critical, high and normal are priorities ----------

def test_a_priority_in_capitals_counts_and_an_unknown_one_reads_as_normal(tmp_path):
    brain, work_repos = made_up(tmp_path)
    capitals = project(brain, "capitals", OVERVIEW.replace("priority: high", "priority: Critical"))
    unknown = project(brain, "unknown", OVERVIEW.replace("priority: high", "priority: urgent"))
    assert bp.read_overview(capitals)["priority"] == "critical"
    assert bp.read_overview(unknown)["priority"] == "normal"
    project(brain, "a-plain-one")
    assert [row["id"] for row in bp.list_projects(brain, work_repos, NOW)][0] == "capitals"      # it sorts first


def test_set_overview_refuses_a_priority_that_is_not_one_of_the_three(tmp_path):
    brain, _ = made_up(tmp_path)
    folder = project(brain)
    with pytest.raises(ValueError, match="critical, high or normal"):
        bp.set_overview(folder, {"priority": "urgent", "tags": "new"})
    assert (folder / "overview.md").read_text(encoding="utf-8") == OVERVIEW                # nothing was written
    bp.set_overview(folder, {"priority": "Critical"})
    assert (folder / "overview.md").read_text(encoding="utf-8") == OVERVIEW.replace("priority: high", "priority: critical")


# ---------- note 3: a repo: line that is no full path ----------

def test_a_repo_line_that_is_no_full_path_is_no_repo_and_the_check_names_it(tmp_path, monkeypatch):
    brain, work_repos = in_step(tmp_path)
    (tmp_path / "alarms").mkdir()
    monkeypatch.chdir(tmp_path)                 # the folder the app started in holds a folder with that name
    folder = project(brain, "alarms-notes", OVERVIEW.replace("repo:", "repo: alarms"), requirements=PLANNED)
    assert bp.repo_of(folder, work_repos) is None
    row = bp.read_project(folder, work_repos, NOW)
    assert (row["linked"], row["git"], row["repo"]) == (False, None, "alarms")
    problems = bp.check(brain, work_repos)
    assert len(problems) == 1
    assert "projects/alarms-notes/overview.md" in problems[0] and "alarms" in problems[0] and "full path" in problems[0]


@pytest.mark.skipif(sys.platform == "win32", reason="Windows gives every ~name a folder under C:\\Users: no unknown user")
def test_a_repo_line_with_an_unknown_user_is_a_plain_problem_not_a_crash(tmp_path):
    brain, work_repos = in_step(tmp_path)
    unknown = OVERVIEW.replace("repo:", "repo: ~nobody-here/x")     # a ~name of no user on this laptop
    folder = project(brain, "alarms-notes", unknown, requirements=PLANNED)
    assert bp.repo_of(folder, work_repos) is None
    row = bp.read_project(folder, work_repos, NOW)
    assert (row["linked"], row["git"], row["repo"]) == (False, None, "~nobody-here/x")
    problems = bp.check(brain, work_repos)
    assert len(problems) == 1
    assert "repo: line in projects/alarms-notes/overview.md" in problems[0]
    assert "~nobody-here/x" in problems[0] and "write the full path" in problems[0]


# ---------- note 4: a brain folder with other capitals than its repo, the same answer on both laptops ----------

@pytest.mark.parametrize("normcase", [os.path.normcase, str.lower], ids=["this laptop", "as Windows folds capitals"])
def test_check_names_a_brain_folder_whose_capitals_differ_from_its_repo(tmp_path, monkeypatch, normcase):
    brain, work_repos = made_up(tmp_path)
    (work_repos / "late-orders").mkdir()
    project(brain, "Late-Orders", requirements=PLANNED)
    monkeypatch.setattr(os.path, "normcase", normcase)
    said = [line for line in bp.check(brain, work_repos) if "capitals" in line]
    assert len(said) == 1
    assert "projects/Late-Orders/" in said[0] and "late-orders" in said[0] and "same letters" in said[0]


# ---------- M3a: git must not hold up the list (M1 review, note 6) ----------

def slow_git(monkeypatch, seconds_for):
    """A fake git: each call waits seconds_for(repo) first, and gives up at its timeout as the real one does.
    Then the real git answers (it is quick)."""
    real = subprocess.run

    def run(command, **options):
        wait, limit = seconds_for(Path(command[3])), options.get("timeout")
        if limit is not None and wait > limit:
            time.sleep(limit)
            raise subprocess.TimeoutExpired(command, limit)
        time.sleep(wait)
        return real(command, **options)
    monkeypatch.setattr(subprocess, "run", run)


def four_repos(tmp_path):
    brain, work_repos = made_up(tmp_path)
    for name in ("alpha", "bravo", "charlie", "delta"):
        project(brain, name, requirements="# x\n")
        commit(new_repo(work_repos / name))
    return brain, work_repos


def test_the_git_lines_are_read_at_the_same_time_not_one_after_the_other(tmp_path, monkeypatch):
    brain, work_repos = four_repos(tmp_path)
    slow_git(monkeypatch, lambda repo: 0.3)

    started = time.monotonic()
    rows = bp.list_projects(brain, work_repos, NOW)

    assert time.monotonic() - started < 2           # one after the other: 4 repos x 3 calls x 0.3 s = 3.6 s
    assert all(row["git"] and row["git"]["branch"] == "main" for row in rows) and len(rows) == 4


def test_a_repo_whose_git_is_too_slow_has_no_git_line_and_the_rest_still_show(tmp_path, monkeypatch):
    brain, work_repos = four_repos(tmp_path)
    monkeypatch.setattr(bp, "GIT_SECONDS", 1)
    slow_git(monkeypatch, lambda repo: 0.45 if repo.name == "bravo" else 0)   # each call in time, not all three

    rows = {row["id"]: row for row in bp.list_projects(brain, work_repos, NOW)}

    assert rows["bravo"]["git"] is None and "problem" not in rows["bravo"]
    assert all(rows[name]["git"]["branch"] == "main" for name in ("alpha", "charlie", "delta"))
