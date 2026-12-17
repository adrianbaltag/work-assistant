"""The new guards on a plan (setup rethink M28, agreed rows 4, 5 and 6, SH L845-847).

Guard C, the milestone line: a new or changed open milestone line in requirements.md has the shape
`- [ ] M<n> — <what> · Done when: <proof>`, with a proof and no <placeholder> left.
Guard D, a risky plan: on a ticket whose requirements.md starts with `RISKY:`, the `Plan approved by` line needs a
dry-run milestone before the milestone that changes something, undo steps in PLAN.md, and the approver's name.
Guard E, "TBD": PLAN.md is never left with a step that reads TBD.
They refuse unless the ticket folder's .claude/gates.json says "new_guards": "off" (or can't be read): then they
log WOULD-BLOCK. No gates.json = on (final review must-fix 1).
Made-up folders and text only.
"""
import json
import subprocess

import pytest

import project_note as pn
import work_repos_hooks as hooks
from test_ticket_flow import one_line, section, side_file, skill_text

PASTED = f"{pn.TICKET_HEADING}\nCreated by: Sam Example\n\nList the old files in one folder, then delete them.\n"
CONFIRMED = """# DEMO-21 — requirements

**Status:** CONFIRMED BY CREATOR (2026-12-15)

## What the ticket says
A daily list of old files.

## What exists today
Someone looks through the folder by hand.

## What we know
The folder is shared.

## Answers so far
None yet.

## The real issue
Old files fill the shared folder.

## The fence
Only this one folder.

## The contract for version 1
- **Given** a folder **When** it runs **Then** the list shows the old files

## The creator's yes
Pasted:
> Yes, go ahead.
(Sam Example, Slack, 2026-12-15)

"""
M1 = "- [ ] M1 — look at one real folder listing · Done when: user check — Alex opens one listing and holds it against the contract"
M2 = "- [ ] M2 — build the old files report · Done when: test_lists_old_files, test_empty_folder pass"
DRAFT_LINES = f"## Milestones\n\n{M1}\n{M2}\n\n"
APPROVED = "Plan approved by Alex Example (2026-12-15)"
PLAN = "### M2 — build the old files report\n\n1. Test `test_lists_old_files`: 3 files, 1 older than 7 days, gives 1 row.\n"

RISKY_TOP = "RISKY: deletes old files in the shared folder\n"
DRY = ("- [ ] M2 — dry run: list the files it would delete · Done when: test_dry_run_changes_nothing passes; "
       "user check — Alex reads the list")
CHANGE = "- [ ] M3 — delete the old files · Done when: test_deletes_only_old_files passes"
APPROVER = "Change approved by: Pat Example (email, 2026-12-15)"
RISKY_LINES = f"## Milestones\n\n{APPROVER}\n\n{M1}\n{DRY}\n{CHANGE}\n\n"
RISKY_PLAN = ("### M2 — dry run\n\n1. Test `test_dry_run_changes_nothing`: the folder is the same after.\n\n"
              "### M3 — delete the old files\n\n1. Test `test_deletes_only_old_files`.\n\n"
              "Undo: copy the files back from the backup folder made in step 1.\n")
NOTHING_TO_UNDO = ("### M2 — dry run\n\n1. Test `test_dry_run_changes_nothing`: the folder is the same after, "
                   "nothing to undo.\n\nUndo: nothing, this milestone changes nothing.\n\n"
                   "### M3 — delete the old files\n\n1. Test `test_deletes_only_old_files`.\n")


def req(milestones="", risky=False, approved=False):
    """A made-up requirements.md: the confirmed part (in clear-ticket's layout, which M27's guard checks), the
    milestones, the pasted ticket last."""
    if approved:
        milestones = milestones.replace("## Milestones\n\n", f"## Milestones\n{APPROVED}\n\n", 1)
    return (RISKY_TOP if risky else "") + CONFIRMED + milestones + PASTED


@pytest.fixture
def work_repos(tmp_path):
    folder = tmp_path / "work_repos"
    folder.mkdir()
    return folder


def ticket(work_repos, text, plan=None, switch="on"):
    """DEMO-21 with this requirements.md and PLAN.md (None = none). switch: "on", "off" or None (no gates.json)."""
    work = work_repos / "DEMO-21"
    work.mkdir(exist_ok=True)
    (work / "requirements.md").write_text(text, encoding="utf-8")
    if plan is not None:
        (work / "PLAN.md").write_text(plan, encoding="utf-8")
    if switch is not None:
        (work / ".claude").mkdir(exist_ok=True)
        (work / ".claude" / "gates.json").write_text(json.dumps({"new_guards": switch}), encoding="utf-8")
    return work


def write(work_repos, work, content, name="requirements.md"):
    """The gate's answer to a Write of this content: "" = go ahead, else the refusal."""
    event = {"session_id": "s1", "tool_name": "Write",
             "tool_input": {"file_path": str(work / name), "content": content}}
    return hooks.gate(event, {"work_repos_folder": str(work_repos)})


def edit(work_repos, work, old, new, name="requirements.md"):
    event = {"session_id": "s1", "tool_name": "Edit",
             "tool_input": {"file_path": str(work / name), "old_string": old, "new_string": new}}
    return hooks.gate(event, {"work_repos_folder": str(work_repos)})


def log_of(work):
    file = work / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


# ---------- guard C: the milestone line ----------

BAD_LINES = [
    "- [ ] M2 — <what it delivers> · Done when: <proof>",            # the template, copied as it is
    "- [ ] M2 — build the old files report · Done when: <proof>",     # one placeholder left
    "- [ ] M2 — build the old files report · Done when:",             # no proof
    "- [ ] M2 — build the old files report · Done when:   ",
    "- [ ] M2 — build the old files report",                          # no Done when at all
    "- [ ] M2 — · Done when: test_lists_old_files passes",            # no what
    "- [ ] M2 build the old files report · Done when: test_lists_old_files passes",    # no dash after the ID
    "- [ ] M2 — build the old files report Done when: test_lists_old_files passes",    # no · before Done when
]


@pytest.mark.parametrize("bad", BAD_LINES)
def test_a_milestone_line_in_the_wrong_shape_is_refused(work_repos, bad):
    work = ticket(work_repos, req())
    said = write(work_repos, work, req(f"## Milestones\n\n{M1}\n{bad}\n\n"))
    assert said.startswith("Not written: requirements.md.")
    assert "M2" in said and "- [ ] M<n> — <what> · Done when: <proof>" in said
    assert "BLOCKED milestone-line" in log_of(work)


@pytest.mark.parametrize("bad", BAD_LINES[:3])
def test_an_edit_that_breaks_a_milestone_line_is_refused(work_repos, bad):
    work = ticket(work_repos, req(DRAFT_LINES))
    assert edit(work_repos, work, M2, bad).startswith("Not written: requirements.md.")


@pytest.mark.parametrize("good", [
    M2,
    "- [ ] M2a — build the first half · Done when: test_lists_old_files passes",
    "- [ ] M2 — build the report · Done when: test_limit passes (`< 5 ms`) and user check — Alex reads it",
    "   - [ ] M2 — copied with an indent · Done when: test_lists_old_files passes",
])
def test_a_milestone_line_in_the_right_shape_passes(work_repos, good):
    work = ticket(work_repos, req())
    assert write(work_repos, work, req(f"## Milestones\n\n{M1}\n{good}\n\n")) == ""
    assert log_of(work) == ""


def test_ticked_lines_and_lines_already_there_are_never_judged(work_repos):
    old_bad = "- [ ] M9 — an old line · Done when:"
    work = ticket(work_repos, req(f"## Milestones\n\n{M1}\n{old_bad}\n\n"))
    ticked = "- [x] M1 — <an old template line>"
    after = req(f"## Milestones\n\n{ticked}\n{old_bad}\n{M2}\n\n")
    assert write(work_repos, work, after) == ""
    assert log_of(work) == ""


def test_the_pasted_ticket_and_comments_are_never_judged(work_repos):
    work = ticket(work_repos, req())
    pasted_box = PASTED + "- [ ] M2 — <the creator's own list>\n"
    after = CONFIRMED + DRAFT_LINES + "<!-- - [ ] M3 — <later> -->\n" + pasted_box
    assert write(work_repos, work, after) == ""


def test_a_bad_milestone_line_is_only_logged_where_the_switch_is_off(work_repos):
    work = ticket(work_repos, req(), switch="off")
    assert write(work_repos, work, req(f"## Milestones\n\n{BAD_LINES[0]}\n\n")) == ""
    assert "WOULD-BLOCK milestone-line" in log_of(work)
    assert "BLOCKED" not in log_of(work)


def test_a_bad_milestone_line_is_refused_in_a_ticket_with_no_gates_json(work_repos):
    """No gates.json = the new guards on with their defaults (final review must-fix 1). Was: only logged."""
    work = ticket(work_repos, req(), switch=None)
    assert "Not written: requirements.md" in write(work_repos, work, req(f"## Milestones\n\n{BAD_LINES[0]}\n\n"))
    assert "BLOCKED milestone-line" in log_of(work)


def test_the_reason_names_every_bad_line(work_repos):
    work = ticket(work_repos, req())
    said = write(work_repos, work, req(f"## Milestones\n\n{BAD_LINES[0]}\n{BAD_LINES[4].replace('M2', 'M3')}\n\n"))
    assert "M2" in said and "M3" in said


# ---------- guard D: a risky plan ----------

def test_a_risky_plan_with_its_three_parts_is_approved(work_repos):
    work = ticket(work_repos, req(RISKY_LINES, risky=True), plan=RISKY_PLAN)
    assert write(work_repos, work, req(RISKY_LINES, risky=True, approved=True)) == ""
    assert log_of(work) == ""


@pytest.mark.parametrize("lines, plan, missing", [
    (RISKY_LINES.replace(DRY + "\n", ""), RISKY_PLAN, "dry-run milestone"),
    (RISKY_LINES.replace(DRY, DRY.split("; user check")[0]), RISKY_PLAN, "dry-run milestone"),   # no user check
    (RISKY_LINES.replace(f"{DRY}\n{CHANGE}", f"{CHANGE.replace('M3', 'M2')}\n{DRY.replace('M2', 'M3')}"),
     RISKY_PLAN.replace("### M2 — dry run", "### M3 — dry run").replace("### M3 — delete", "### M2 — delete"),
     "dry-run milestone"),                                                    # the dry run comes after the change
    (RISKY_LINES, RISKY_PLAN.split("Undo:")[0], "undo"),
    (RISKY_LINES, None, "undo"),                                                # no PLAN.md at all
    (RISKY_LINES, NOTHING_TO_UNDO, "undo"),             # "undo" only in the dry run's section, no `Undo:` line
    (RISKY_LINES, RISKY_PLAN.replace("Undo: copy", "We can undo it: copy"), "undo"),     # the word, not the line
    (RISKY_LINES, RISKY_PLAN.replace("Undo: copy the files back from the backup folder made in step 1.", "Undo:"),
     "undo"),                                                                   # an `Undo:` line with no steps
    (RISKY_LINES.replace(APPROVER + "\n\n", ""), RISKY_PLAN, "Change approved by"),
    (RISKY_LINES.replace(APPROVER, "Change approved by:"), RISKY_PLAN, "Change approved by"),    # no name
])
def test_a_risky_plan_missing_a_part_is_not_approved(work_repos, lines, plan, missing):
    work = ticket(work_repos, req(lines, risky=True), plan=plan)
    said = write(work_repos, work, req(lines, risky=True, approved=True))
    assert said.startswith("Not written: requirements.md.")
    assert missing in said
    assert "BLOCKED risky-plan" in log_of(work)


def test_a_risky_plan_is_judged_again_when_its_approval_changes(work_repos):
    lines = RISKY_LINES.replace(APPROVER + "\n\n", "")
    work = ticket(work_repos, req(lines, risky=True, approved=True), plan=RISKY_PLAN)
    said = edit(work_repos, work, APPROVED, APPROVED.replace("2026-12-15", "2026-12-18"))
    assert "Change approved by" in said


def test_a_plan_that_is_not_risky_needs_none_of_it(work_repos):
    work = ticket(work_repos, req(DRAFT_LINES), plan=PLAN)
    assert write(work_repos, work, req(DRAFT_LINES, approved=True)) == ""
    later = CONFIRMED.replace("A daily list", "RISKY: only a word in the text. A daily list")
    work = ticket(work_repos, later + DRAFT_LINES + PASTED, plan=PLAN)
    assert write(work_repos, work, later + DRAFT_LINES.replace("\n\n", f"\n{APPROVED}\n\n", 1) + PASTED) == ""


def test_a_risky_draft_is_not_judged_before_its_approval(work_repos):
    work = ticket(work_repos, req(risky=True))
    assert write(work_repos, work, req(f"## Milestones\n\n{M1}\n{CHANGE}\n\n", risky=True)) == ""


def test_a_risky_plan_missing_a_part_is_only_logged_where_the_switch_is_off(work_repos):
    work = ticket(work_repos, req(RISKY_LINES, risky=True), switch="off")
    assert write(work_repos, work, req(RISKY_LINES, risky=True, approved=True)) == ""
    assert "WOULD-BLOCK risky-plan" in log_of(work)


# ---------- guard E: "TBD" in PLAN.md ----------

@pytest.mark.parametrize("step", ["3. TBD", "3. tbd", "3. Handle the errors: Tbd.", "3. Test name TBD, checks a missing folder"])
def test_a_plan_md_with_a_tbd_step_is_refused(work_repos, step):
    work = ticket(work_repos, req(DRAFT_LINES))
    said = write(work_repos, work, PLAN + step + "\n", name="PLAN.md")
    assert said.startswith("Not written: PLAN.md.") and "TBD" in said
    assert "BLOCKED plan-tbd" in log_of(work)


def test_an_edit_that_leaves_tbd_in_plan_md_is_refused_and_one_that_removes_it_passes(work_repos):
    work = ticket(work_repos, req(DRAFT_LINES), plan=PLAN)
    assert edit(work_repos, work, "1. Test", "1. TBD. Test", name="PLAN.md").startswith("Not written: PLAN.md.")
    work = ticket(work_repos, req(DRAFT_LINES), plan=PLAN + "2. TBD\n")
    assert edit(work_repos, work, "2. TBD", "2. Write `old_files(folder, days) -> list[Path]`.", name="PLAN.md") == ""


@pytest.mark.parametrize("words", ["2. Count the TBDs in the old report.", "2. Read `stubbed.py`.", "<!-- TBD -->"])
def test_tbd_inside_another_word_or_a_comment_passes(work_repos, words):
    work = ticket(work_repos, req(DRAFT_LINES))
    assert write(work_repos, work, PLAN + words + "\n", name="PLAN.md") == ""


def test_tbd_is_only_logged_where_the_switch_is_off(work_repos):
    work = ticket(work_repos, req(DRAFT_LINES), switch="off")
    assert write(work_repos, work, PLAN + "2. TBD\n", name="PLAN.md") == ""
    assert "WOULD-BLOCK plan-tbd" in log_of(work)


def test_the_old_gate_still_comes_first_for_plan_md(work_repos):
    """Before the creator's yes, PLAN.md waits whatever it holds: the old refusal, not the TBD one."""
    work = ticket(work_repos, req().replace("CONFIRMED BY CREATOR (2026-12-15)", "WAITING FOR CREATOR (since 2026-12-14)"))
    said = write(work_repos, work, PLAN + "2. TBD\n", name="PLAN.md")
    assert said.startswith("Not written: PLAN.md.") and "TBD" not in said


# ---------- the skill and the guards use the same words ----------

def test_the_skill_names_the_shapes_the_plan_guards_check():
    """Guards C, D and E check what the skill says, in the same words (agreed rows 4-6)."""
    text = one_line(skill_text("plan-milestones"))
    assert "`- [ ] M1 — <what it delivers> · Done when: <proof>`" in text
    risky = one_line(section(skill_text("plan-milestones"), "Step 4").split("**Risky work.**")[1])
    assert "`dry run`" in risky and "`user check`" in risky
    assert "`Undo:`" in risky and "### M<n>" in risky
    assert f"`{hooks.APPROVER} <name> (<where>, <date>)`" in risky
    step_5 = one_line(section(skill_text("plan-milestones"), "Step 5")       # since M16 its rules sit in at-plan.md
                      + side_file("plan-milestones", "at-plan.md"))
    assert "`at-plan.md`" in step_5
    assert "A hook refuses a `PLAN.md` that still has a `TBD` in it." in step_5



# ---------- done when: a made-up plan and a made-up reopen both pass ----------

def land(work, name, content):
    """The write went through: put it on disk, as Claude Code would."""
    (work / name).write_text(content, encoding="utf-8")


def test_a_made_up_plan_goes_through_c_d_and_e_to_its_approval(work_repos):
    work = ticket(work_repos, req())
    assert hooks.ticket_state(work) == "plan"

    template = req(f"## Milestones\n\n{M1}\n- [ ] M2 — <what it delivers> · Done when: <proof>\n\n")
    assert write(work_repos, work, template).startswith("Not written")              # C: the template copied
    assert write(work_repos, work, req(DRAFT_LINES)) == ""
    land(work, "requirements.md", req(DRAFT_LINES))
    assert write(work_repos, work, PLAN + "2. TBD\n", name="PLAN.md").startswith("Not written")    # E
    assert write(work_repos, work, PLAN, name="PLAN.md") == ""
    land(work, "PLAN.md", PLAN)
    assert write(work_repos, work, req(DRAFT_LINES, approved=True)) == ""
    land(work, "requirements.md", req(DRAFT_LINES, approved=True))
    assert hooks.ticket_state(work) == "build"


def test_a_made_up_risky_plan_is_approved_only_with_its_three_parts(work_repos):
    work = ticket(work_repos, req(risky=True))
    bare = f"## Milestones\n\n{M1}\n{CHANGE.replace('M3', 'M2')}\n\n"
    land(work, "requirements.md", req(bare, risky=True))
    land(work, "PLAN.md", PLAN)
    said = write(work_repos, work, req(bare, risky=True, approved=True))
    assert all(part in said for part in ("dry-run milestone", "undo", "Change approved by"))       # D
    assert write(work_repos, work, req(RISKY_LINES, risky=True)) == ""
    land(work, "requirements.md", req(RISKY_LINES, risky=True))
    assert write(work_repos, work, RISKY_PLAN, name="PLAN.md") == ""
    land(work, "PLAN.md", RISKY_PLAN)
    assert write(work_repos, work, req(RISKY_LINES, risky=True, approved=True)) == ""
    land(work, "requirements.md", req(RISKY_LINES, risky=True, approved=True))
    assert hooks.ticket_state(work) == "build"


def git(work, *args):
    return subprocess.run(["git", "-c", "user.name=Alex Example", "-c", "user.email=alex@example.com", *args],
                          cwd=work, capture_output=True, text=True, check=True).stdout


def test_a_made_up_risky_plan_whose_undo_is_only_in_the_dry_run_is_not_approved(work_repos):
    work = ticket(work_repos, req(RISKY_LINES, risky=True))
    assert write(work_repos, work, NOTHING_TO_UNDO, name="PLAN.md") == ""
    land(work, "PLAN.md", NOTHING_TO_UNDO)
    said = write(work_repos, work, req(RISKY_LINES, risky=True, approved=True))
    assert said.startswith("Not written: requirements.md.") and "undo" in said
    assert hooks.ticket_state(work) != "build"
    land(work, "PLAN.md", NOTHING_TO_UNDO + "\nUndo: copy the files back from the backup folder.\n")
    assert write(work_repos, work, req(RISKY_LINES, risky=True, approved=True)) == ""


def test_a_made_up_reopen_goes_from_the_hand_off_to_one_fix_milestone_and_its_two_commits(work_repos, tmp_path):
    ticked = DRAFT_LINES.replace("- [ ]", "- [x]")
    closed = req(ticked, approved=True).replace(PASTED, "## Closed\n> Works, thanks.\n(Sam Example, Slack, 2026-12-20)\n\n" + PASTED)
    work = ticket(work_repos, closed, plan=PLAN)
    git(work, "init", "-q")
    git(work, "add", "requirements.md", "PLAN.md")
    git(work, "commit", "-q", "-m", "Ticket closed")
    brain = tmp_path / "brain"
    (brain / "projects").mkdir(parents=True)
    (brain / "projects" / "demo-21.md").write_text("# DEMO-21\n- 12/15/2026: where it is: work_repos/DEMO-21\n",
                                                   encoding="utf-8")
    assert hooks.ticket_state(work) == "closed"

    handed = hooks.reopen_handoff({"prompt": "reopen: the report skips Sundays", "cwd": str(work)}, brain,
                                  str(work_repos))
    assert "**Status:** CONFIRMED BY CREATOR (2026-12-15)" in handed and "where it is: work_repos/DEMO-21" in handed
    assert "the contract for version 1" not in handed.casefold()

    reopened = closed.replace(PASTED, "## Reopened (2026-12-21): the report skips Sundays\n\n" + PASTED)
    assert write(work_repos, work, reopened) == ""
    land(work, "requirements.md", reopened)
    git(work, "add", "requirements.md")
    git(work, "commit", "-q", "-m", "Ticket reopened")
    assert hooks.ticket_state(work) == "reopened"

    fix = "- [ ] M3 — Sundays counted, and the folder name in the subject · Done when: test_sundays, test_subject pass; user check — Alex reads one report"
    bad = reopened.replace(PASTED, "- [ ] M3 — Sundays counted · Done when: <proof>\n\n" + PASTED)
    assert write(work_repos, work, bad).startswith("Not written")                      # C, in a reopen too
    with_fix = reopened.replace(PASTED, fix + "\n\n" + PASTED)
    assert write(work_repos, work, with_fix) == ""
    land(work, "requirements.md", with_fix)
    git(work, "add", "requirements.md")
    git(work, "commit", "-q", "-m", "Plan changed")

    assert hooks.ticket_state(work) == "build"
    assert list(pn.folder_milestones(work)) == ["M1", "M2", "M3"]                       # ONE fix milestone
    assert git(work, "log", "--format=%s").split("\n")[:2] == ["Plan changed", "Ticket reopened"]
