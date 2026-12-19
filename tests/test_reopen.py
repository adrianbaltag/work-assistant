"""G4: reopen a closed ticket, and "this ticket is done" closes a ticket at any stage.

Decided 2026-11-21 (all A): the newest of `## Closed` / `## Reopened` decides; closed wins at every stage
(also before the creator's yes); after a reopen Claude proposes the fix milestone in the same reply, and it is
built in a new session. Made-up IDs only.
"""
import json

import pytest

import brain_projects
import second_brain
from app import create_app
from test_ticket_flow import PLUGIN, front_matter, section, side_file, skill_text, table_row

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

PLANNED = CONFIRMED + MILESTONES.format(approved="Plan approved by Sam (2026-11-15)\n")
ALL_TICKED = PLANNED.replace("- [ ]", "- [x]")
CLOSED = ALL_TICKED + "\n## Closed\n> Works, thanks.\n(Maria, Slack, 2026-11-20)\n"

REOPENED = CLOSED + "\n## Reopened (2026-11-22): the report skips Sundays\n"
FIX = "- [ ] M4 — Sundays counted · Done when: test_sundays passes\n"
REOPENED_WITH_FIX = REOPENED + FIX                      # the fix milestone goes under the ## Reopened heading
FIX_TICKED = REOPENED + FIX.replace("- [ ]", "- [x]")
CLOSED_AGAIN = REOPENED + "\n## Closed\nClosed by Sam (2026-11-25): fixed.\n"


# ---------- the dashboard: a reopened ticket is in progress again ----------

@pytest.fixture
def client(tmp_path):
    """A made-up brain and work_repos; the client reads and writes them."""
    brain, work = tmp_path / "brain", tmp_path / "work_repos"
    for folder in (brain / "projects", work):
        folder.mkdir(parents=True)
    (brain / "index.md").write_text(second_brain.starter_index(), encoding="utf-8")
    app = create_app(brain, work_repos_folder=str(work), home=tmp_path / "home")
    app.config.update(TESTING=True)
    client = app.test_client()
    client.brain = brain
    return client


def project(client, name, requirements):
    """projects/NAME in the brain, its requirements.md as given."""
    folder = brain_projects.new_project(client.brain, name, "", "A goal.")
    (folder / "requirements.md").write_text(requirements, encoding="utf-8")


def test_a_reopened_ticket_is_grey_again_and_green_once_closed_again(client):
    project(client, "ABC-1", REOPENED)
    project(client, "ABC-2", CLOSED_AGAIN)

    got = {row["id"]: row["ready"] for row in client.get("/api/projects").json["projects"]}

    assert got == {"ABC-1": "", "ABC-2": "closed"}


def test_complete_on_a_reopened_ticket_is_refused_with_plain_words(client):
    project(client, "ABC-1", REOPENED)

    answer = client.post("/api/projects/ABC-1/complete", json={})

    assert answer.status_code == 400
    assert "not closed" in answer.json["error"] and "no ## Closed" not in answer.json["error"]
    assert (client.brain / "projects" / "ABC-1").is_dir()               # nothing moved


# ---------- the skills ----------

def test_build_milestone_sends_a_reopened_ticket_with_no_fix_milestone_to_plan_milestones():
    """Review 2026-11-21: else "take the next row" reaches "Every milestone is ticked" and closes it unfixed."""
    row = table_row(section(skill_text("build-milestone"), "Step 0"), "`requirements.md` has a `## Closed` section")
    assert "every milestone is ticked and no milestone line under it" in row
    # review round 2, 2026-11-21: a ticket closed early (M2 still open) goes back to its own stage
    assert "else take the next row that fits" in row


def test_plan_milestones_sends_a_reopened_ticket_with_no_fix_milestone_to_the_fix_step():
    """Review round 2, 2026-11-21: else "the plan is done, go build" and build-milestone sends it back here."""
    step_0 = section(skill_text("plan-milestones"), "Step 0")
    row = table_row(step_0, "Milestone lines, a `Plan approved by` line, every milestone ticked")
    assert "## Reopened" in row and "no milestone line under it" in row
    assert '"Reopening the ticket"' in row
    assert step_0.index(row) < step_0.index("| Milestone lines and a `Plan approved by` line |")   # first row that fits
    assert "already written, logged and committed" in row


def test_build_milestone_closes_the_ticket_at_any_stage_when_the_engineer_says_so():
    step_0 = section(skill_text("build-milestone"), "Step 0")
    done_row = table_row(step_0, "The engineer says the ticket is done")
    assert "any stage" in done_row and "Closing the ticket" in done_row
    # "take the first row that fits": the engineer's word and a closed ticket come before every stage row
    assert step_0.index(done_row) < step_0.index("`## Closed`") < step_0.index("Status is not `CONFIRMED BY CREATOR`")

    closing = side_file("build-milestone", "CLOSING.md")
    assert "`at-ticket-done.md`" in closing                      # since M16 its start sits there, handed by a hook
    closing += side_file("build-milestone", "at-ticket-done.md")
    assert not closing.split("\n", 2)[2].strip().startswith("Every milestone is ticked")
    assert "at any stage" in closing


@pytest.mark.parametrize("name", ["clear-ticket", "plan-milestones"])
def test_the_other_skills_hand_the_engineers_close_to_build_milestone(name):
    step_0 = section(skill_text(name), "Step 0")
    row = table_row(step_0, "The engineer says the ticket is done")
    assert "ticket-flow:build-milestone" in row and "Closing the ticket" in row


@pytest.mark.parametrize("name", ["clear-ticket", "plan-milestones", "build-milestone"])
def test_a_closed_ticket_in_any_skill_points_to_the_reopen(name):
    row = table_row(section(skill_text(name), "Step 0"), "`requirements.md` has a `## Closed` section")
    assert "stays closed" not in row
    assert "reopen: <what broke>" in row and "Reopening the ticket" in row and "own folder" in row


def test_plan_milestones_says_how_to_reopen():
    """In plan-milestones: a reopen adds the fix milestone (and build-milestone is at its 500-line limit)."""
    text = skill_text("plan-milestones")
    fields, _ = front_matter(text)
    assert "reopen" in fields["description"]
    assert "the ticket is done" in front_matter(skill_text("build-milestone"))[0]["description"]

    reopening = side_file("plan-milestones", "REOPENING.md")
    assert "`at-reopen.md`" in reopening                         # since M16 steps 1 and 2 sit there, handed by a hook
    reopening = " ".join((reopening + side_file("plan-milestones", "at-reopen.md")).split())
    assert "a fault or a small change" in reopening and "new wish" in reopening       # Claude asks first
    assert "## Reopened (<date>): <what broke>" in reopening                          # the very heading the hook reads
    assert "the engineer's own words" in reopening
    assert ".work-assistant-completed" in reopening and "Restore" in reopening        # the folder must come back first
    assert "PROD_SCRIPTS" not in reopening        # review 2026-11-21: only the default name; the tag file finds it
    assert "under the `## Reopened` heading" in reopening        # where the hooks look for the fix milestone
    assert '"Changing the plan later" (`PLAN-CHANGES.md`)' in reopening                                   # the fix = a new milestone
    assert "YYYY-MM-DD — ticket reopened: <what broke>" in reopening
    assert "git commit" not in reopening                        # M5: the notes are brain pages
    assert "new session" in reopening                                                  # built in a new session


# ---------- the words for people ----------


def test_the_plugin_version_is_bumped_for_g4():
    """The Mac's copy of the plugin is keyed by version: every plugin change needs a new one."""
    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert tuple(int(part) for part in version.split(".")) >= (0, 1, 7)


# ---------- 0.2.1: a closed ticket can still be read ----------
# At work a closed ticket's code, read from another folder, was refused "due to guardrails": the closed wording
# said only "stop". The gate only blocks writes, so every closed message says reading is fine.

READING_IS_FINE = "Reading the ticket and answering questions about it is always fine: only writing is limited."


@pytest.mark.parametrize("name", ["clear-ticket", "plan-milestones", "build-milestone"])
def test_every_skill_says_reading_a_closed_ticket_is_fine(name):
    row = " ".join(table_row(section(skill_text(name), "Step 0"), "`requirements.md` has a `## Closed` section").split())
    assert READING_IS_FINE in row
    assert row.index("stop") < row.index(READING_IS_FINE)               # the stop is for writing, said right after it


def test_the_plugin_version_is_bumped_for_the_new_build_rules():
    version = json.loads((PLUGIN / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    assert tuple(int(part) for part in version.split(".")) >= (0, 2, 1)
