"""The new guards on a ticket's requirements.md (setup rethink M27, agreed rows 2 and 3, SH L845-846).

Guard A, the shape: a Status line exactly as clear-ticket writes it, only one, the Step 5 headings, the pasted ticket
kept. Guard B, "Confirmed": CONFIRMED BY CREATOR only with the creator's yes written under it, in one of three shapes.
They refuse unless the ticket folder's .claude/gates.json says "new_guards": "off" (or can't be read): then they
log WOULD-BLOCK. No gates.json = on (final review must-fix 1).
Made-up folders and text only.
"""
import json
from datetime import datetime, timezone

import pytest

import project_note as pn
import second_brain as sb
import ticket_start
import work_repos_hooks as hooks

PASTED = f"{pn.TICKET_HEADING}\nCreated by: Sam Example\n\nList the old files in one folder.\n"
NEW = f"# DEMO-12\n\n{PASTED}"
BASE = """
## What the ticket says
A daily list of old files.

## What exists today
Nothing yet

## What we know
- [Guess] the folder is the shared one

## Questions for the creator (Sam)
1. Is it right that 7 days counts as old?

## Answers so far
"""
WAITING = "# DEMO-12 — requirements\n\n**Status:** WAITING FOR CREATOR (since 2026-12-14)\n" + BASE + "\n" + PASTED
CONTRACT = """
## The real issue
Sam checks the folder by hand every morning.

## The fence
- **Version 1:** the list
- **Later:** nothing
- **Not included:** deleting files

## The contract for version 1
- **Given** a folder **When** it runs **Then** the list shows the old files **And** a missing folder is said
"""
WAITING_SENT = WAITING.replace(BASE, BASE + CONTRACT)
YES_PASTED = """
## The creator's yes
Pasted:
> Yes, go ahead.
(Sam Example, Slack, 2026-12-15)
"""
YES_TOLD = "\n## The creator's yes\nTold by Alex: Sam said yes on a call.\nAsked about a \"but\": no but\n"
YES_OWN = "\n## The creator's yes\nSaid in this chat: yes, this is it.\n(own project, Alex Example, 2026-12-15)\n"
CONFIRMED_LINE = "**Status:** CONFIRMED BY CREATOR (2026-12-15)"


def confirmed(proof=YES_PASTED):
    return WAITING_SENT.replace("**Status:** WAITING FOR CREATOR (since 2026-12-14)", CONFIRMED_LINE).replace(
        BASE + CONTRACT, BASE + CONTRACT + proof)


OLD = "# DEMO-12\n\nList the old files every morning.\n\n- [x] M1 — a list · Done when: test_list passes\n"


@pytest.fixture
def work_repos(tmp_path):
    folder = tmp_path / "work_repos"
    folder.mkdir()
    return folder


def ticket(work_repos, text, switch="on"):
    """DEMO-12 with this requirements.md (None = none). switch: "on", "off" or None (no gates.json)."""
    work = work_repos / "DEMO-12"
    work.mkdir(exist_ok=True)
    if text is not None:
        (work / "requirements.md").write_text(text, encoding="utf-8")
    if switch is not None:
        (work / ".claude").mkdir(exist_ok=True)
        (work / ".claude" / "gates.json").write_text(json.dumps({"new_guards": switch}), encoding="utf-8")
    return work


def write(work_repos, work, content, name="requirements.md"):
    """The gate's answer to a Write of this content: "" = go ahead, else the refusal."""
    event = {"session_id": "s1", "tool_name": "Write",
             "tool_input": {"file_path": str(work / name), "content": content}}
    return hooks.gate(event, {"work_repos_folder": str(work_repos)})


def edit(work_repos, work, old, new):
    event = {"session_id": "s1", "tool_name": "Edit",
             "tool_input": {"file_path": str(work / "requirements.md"), "old_string": old, "new_string": new}}
    return hooks.gate(event, {"work_repos_folder": str(work_repos)})


def log_of(work):
    file = work / ".claude" / "state" / "gates.log"
    return file.read_text(encoding="utf-8") if file.is_file() else ""


# ---------- guard A: the shape ----------

@pytest.mark.parametrize("before, after", [
    (NEW, WAITING),                                   # Step 5: the first write
    (WAITING, WAITING.replace("## Answers so far\n", "## Answers so far\n1. yes, 7 days\n")),
    (WAITING, WAITING_SENT),                          # Step 7
    (WAITING_SENT, confirmed()),                      # Step 8
    (WAITING_SENT, confirmed(YES_TOLD)),
    (WAITING_SENT, confirmed(YES_OWN)),
    (NEW, "RISKY: deletes old files\n" + WAITING),        # Step 5 writes the RISKY line first
])
def test_each_good_shape_passes(work_repos, before, after):
    work = ticket(work_repos, before)
    assert write(work_repos, work, after) == ""
    assert log_of(work) == ""


BAD_STATUS = [
    "**Status:** WAITING FOR CREATOR",                         # no date
    "**Status:** WAITING FOR CREATOR (2026-12-14)",            # no "since"
    "Status: WAITING FOR CREATOR (since 2026-12-14)",          # not bold
    "**Status:** waiting for creator (since 2026-12-14)",
    "**Status:** WAITING FOR CREATOR (since 12/14/2026)",
]


@pytest.mark.parametrize("line", BAD_STATUS)
def test_a_status_line_of_another_shape_is_refused(work_repos, line):
    work = ticket(work_repos, NEW)
    message = write(work_repos, work, WAITING.replace("**Status:** WAITING FOR CREATOR (since 2026-12-14)", line))
    assert "Not written: requirements.md" in message
    assert "`**Status:** WAITING FOR CREATOR (since YYYY-MM-DD)`" in message
    assert "BLOCKED requirements-shape" in log_of(work)


def test_two_status_lines_are_refused(work_repos):
    work = ticket(work_repos, WAITING_SENT)
    both = confirmed().replace(CONFIRMED_LINE, CONFIRMED_LINE + "\n**Status:** WAITING FOR CREATOR (since 2026-12-14)")
    assert "2 Status lines" in write(work_repos, work, both)


@pytest.mark.parametrize("heading", ["## What the ticket says", "## What exists today", "## What we know",
                                     "## Answers so far"])
def test_a_step_5_heading_missing_from_the_first_write_is_refused(work_repos, heading):
    work = ticket(work_repos, NEW)
    message = write(work_repos, work, WAITING.replace(heading + "\n", ""))
    assert f"`{heading}`" in message and "Step 5" in message


@pytest.mark.parametrize("heading", ["## The real issue", "## The fence", "## The contract for version 1"])
def test_a_confirmed_ticket_without_the_step_7_parts_is_refused(work_repos, heading):
    work = ticket(work_repos, WAITING)
    message = write(work_repos, work, confirmed().replace(heading + "\n", ""))
    assert f"`{heading}`" in message


def test_an_edit_that_drops_a_heading_is_refused(work_repos):
    work = ticket(work_repos, WAITING)
    assert "`## What we know`" in edit(work_repos, work, "## What we know\n", "")


def test_the_pasted_ticket_heading_can_not_go(work_repos):
    work = ticket(work_repos, WAITING)
    message = edit(work_repos, work, pn.TICKET_HEADING + "\n", "## The ticket\n")
    assert pn.TICKET_HEADING in message and "never change" in message


# ---------- guard B: "Confirmed" ----------

PROOFLESS = [
    "\n## The creator's yes\nShe is fine with it.\n",
    "\n## The creator's yes\nPasted:\n(Sam Example, Slack, 2026-12-15)\n",          # no quote
    "\n## The creator's yes\nPasted:\n> Yes, go ahead.\n",                           # no (name, where, date)
    "\n## The creator's yes\nSaid in this chat: yes\n",                              # no (own project, ...)
    "",                                                                               # no section at all
]


@pytest.mark.parametrize("proof", PROOFLESS)
def test_confirmed_without_the_creators_yes_under_it_is_refused(work_repos, proof):
    work = ticket(work_repos, WAITING_SENT)
    message = write(work_repos, work, confirmed(proof))
    assert "Not written: requirements.md" in message and "`## The creator's yes`" in message
    assert "BLOCKED creator-yes" in log_of(work)


def test_a_proof_line_in_the_pasted_ticket_does_not_count(work_repos):
    """The creator's own text is never read as our proof."""
    work = ticket(work_repos, WAITING_SENT)
    text = confirmed("") + "\n## The creator's yes\nTold by Alex: yes\n"
    assert "`## The creator's yes`" in write(work_repos, work, text)


def test_with_the_switch_on_a_bare_confirmed_line_reads_as_waiting(work_repos):
    """Else the code gate opens on the Status line alone (SH L710-711)."""
    work = ticket(work_repos, confirmed(""))
    assert hooks.ticket_state(work) == "waiting"
    (work / "requirements.md").write_text(confirmed(), encoding="utf-8")
    assert hooks.ticket_state(work) == "plan"


def test_with_the_switch_off_a_bare_confirmed_line_still_opens_the_plan(work_repos):
    work = ticket(work_repos, confirmed(""), switch="off")
    assert hooks.ticket_state(work) == "plan"


def test_with_no_gates_json_a_bare_confirmed_line_reads_as_waiting(work_repos):
    """No gates.json = the new guards on (final review must-fix 1). Was: the plan opened."""
    work = ticket(work_repos, confirmed(""), switch=None)
    assert hooks.ticket_state(work) == "waiting"


def test_a_bare_confirmed_line_keeps_code_shut_with_the_switch_on(work_repos):
    work = ticket(work_repos, confirmed(""))
    assert "Not written: script/x.py" in write(work_repos, work, "x = 1\n", name="script/x.py")


# ---------- the switch, and what is skipped ----------

def test_with_the_switch_off_a_bad_shape_is_only_logged(work_repos):
    work = ticket(work_repos, WAITING_SENT, switch="off")
    assert write(work_repos, work, confirmed("")) == ""
    assert "WOULD-BLOCK creator-yes" in log_of(work)


def test_with_no_gates_json_a_bad_shape_is_refused(work_repos):
    """No gates.json = the new guards on (final review must-fix 1). Was: only logged."""
    work = ticket(work_repos, WAITING_SENT, switch=None)
    assert "Not written: requirements.md" in write(work_repos, work, confirmed(""))
    assert "BLOCKED creator-yes" in log_of(work)


def test_an_old_ticket_without_a_status_line_is_skipped(work_repos):
    work = ticket(work_repos, OLD)
    assert write(work_repos, work, OLD + "\n- [ ] M2 — the report · Done when: test_report passes\n") == ""
    assert log_of(work) == ""


def test_an_old_ticket_confirmed_from_step_0_keeps_its_own_layout(work_repos):
    """clear-ticket Step 0: the Status line and the proof are added, nothing else changes in the file."""
    work = ticket(work_repos, OLD)
    text = f"{CONFIRMED_LINE}\n\n{OLD}{YES_TOLD}"
    assert write(work_repos, work, text) == ""
    assert "`## The creator's yes`" in write(work_repos, work, f"{CONFIRMED_LINE}\n\n{OLD}")


def test_another_file_in_the_ticket_is_not_judged(work_repos):
    work = ticket(work_repos, NEW)
    assert write(work_repos, work, "**Status:** odd\n", name="notes.md") == ""


def test_a_requirements_md_outside_a_ticket_folder_is_not_judged(work_repos, tmp_path):
    elsewhere = tmp_path / "personal"
    elsewhere.mkdir()
    assert write(work_repos, elsewhere, "**Status:** odd\n") == ""


# ---------- done when: a made-up ticket goes from paste to confirmed ----------

def test_a_made_up_ticket_goes_from_paste_to_confirmed(work_repos, tmp_path, capsys):
    """The whole path through the starter script and both guards. Each wrong write on the way is refused."""
    home = tmp_path / "work-assistant"
    home.mkdir()
    sb.make_starter(tmp_path / "brain")
    (home / "settings.ini").write_text(f"projects_folder={tmp_path}\nbrain_folder={tmp_path / 'brain'}\n",
                                       encoding="utf-8")
    work = ticket(work_repos, None)

    def step(content):
        """Claude writes requirements.md: the gate first, then the file, as Claude Code would."""
        answer = write(work_repos, work, content)
        if not answer:
            (work / "requirements.md").write_text(content, encoding="utf-8")
        return answer

    # the paste (Step 1), then the starter script (Step 0)
    assert step(NEW) == ""
    assert ticket_start.main([str(work), "--key", "DEMO-12"], home=home,
                             now=datetime(2026, 12, 14, 14, 12, tzinfo=timezone.utc)) == 0
    assert (work / "handoffs" / "HANDOFF.md").is_file() and (work / "script").is_dir()
    assert (tmp_path / "brain" / "projects" / "demo-12.md").is_file()
    assert hooks.ticket_state(work) == "new"

    # Step 5: WAITING, first with a wrong shape, then right
    assert "Status line must read exactly" in step(WAITING.replace("(since 2026-12-14)", "(2026-12-14)"))
    assert "`## What we know`" in step(WAITING.replace("## What we know\n", ""))
    assert step(WAITING) == ""
    assert hooks.ticket_state(work) == "waiting"

    # Step 6: a reply; Step 7: the real issue goes out (the pasted ticket can not go on the way)
    assert "is gone" in step(WAITING.replace(pn.TICKET_HEADING, "## Ticket"))
    assert step(WAITING_SENT.replace("## Answers so far\n", "## Answers so far\n1. yes, 7 days\n")) == ""
    assert hooks.ticket_state(work) == "waiting"

    # Step 8: CONFIRMED, refused without the proof, then with a Pasted: proof
    sent = (work / "requirements.md").read_text(encoding="utf-8")
    bare = sent.replace("**Status:** WAITING FOR CREATOR (since 2026-12-14)", CONFIRMED_LINE)
    assert "`## The creator's yes`" in step(bare)
    assert hooks.ticket_state(work) == "waiting"
    assert step(bare.replace(PASTED, YES_PASTED.lstrip("\n") + "\n" + PASTED)) == ""
    assert hooks.ticket_state(work) == "plan"
    assert "BLOCKED creator-yes" in log_of(work) and "BLOCKED requirements-shape" in log_of(work)
