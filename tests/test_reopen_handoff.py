"""The reopen hand-off (setup rethink M28, agreed (c), SH L847-850).

A prompt that starts with `reopen:` in a ticket folder hands Claude only 3 things: the Status line, the newest
`## Reopened` part and the project's brain page (projects/ first, else completed_projects/). The text says the
whole requirements.md can still be opened when the 3 are not enough. Made-up folders and text only.
"""
from datetime import datetime

import pytest

import project_note as pn
import work_repos_hooks as hooks

NOW = datetime(2026, 12, 21, 9, 0)
STATUS = "**Status:** CONFIRMED BY CREATOR (2026-12-15)"
CONTRACT = "The list shows every file older than 7 days"
PASTED = f"{pn.TICKET_HEADING}\nCreated by: Sam Example\n\nA daily list of old files, sent by email.\n"
CLOSED = f"""# DEMO-21 — requirements

{STATUS}

## The contract for version 1
- {CONTRACT}

## Milestones
Plan approved by Alex Example (2026-12-15)

- [x] M1 — build the old files report · Done when: test_lists_old_files passes

## Closed
> Works, thanks.
(Sam Example, Slack, 2026-12-20)

"""
FIRST_REOPEN = "## Reopened (2026-12-21): the report skips Sundays\n\n- [x] M2 — Sundays counted · Done when: test_sundays passes\n\n## Closed\nAgain fine.\n\n"
NEWEST = "## Reopened (2026-12-28): the subject has no folder name\n\nAsked: a fault. Not risky.\n\n"
PAGE = "# DEMO-21\n- 12/15/2026: where it is: work_repos/DEMO-21\n- 12/15/2026: what it is for: a daily list of old files\n"


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work_repos" / "DEMO-21"
    folder.mkdir(parents=True)
    (folder / "requirements.md").write_text(CLOSED + FIRST_REOPEN + NEWEST + PASTED, encoding="utf-8")
    return folder


@pytest.fixture
def brain(tmp_path):
    folder = tmp_path / "brain"
    for name in ("projects", "completed_projects"):
        (folder / name).mkdir(parents=True)
    return folder


def handoff(work, brain, words="reopen: the subject has no folder name", cwd=None, work_repos=None):
    """The hand-off for this prompt in this folder. work_repos: settings.ini's folder (None = the made-up one)."""
    repos = work.parent if work_repos is None else work_repos
    return hooks.reopen_handoff({"prompt": words, "cwd": str(cwd or work), "session_id": "s1"}, brain, str(repos))


def test_a_reopen_hands_exactly_the_three_parts(work, brain):
    (brain / "projects" / "demo-21.md").write_text(PAGE, encoding="utf-8")
    said = handoff(work, brain)
    assert STATUS in said
    assert "## Reopened (2026-12-28): the subject has no folder name" in said and "Asked: a fault. Not risky." in said
    assert "what it is for: a daily list of old files" in said
    assert CONTRACT not in said                                     # the rest of requirements.md stays out
    assert "A daily list of old files, sent by email." not in said     # the pasted ticket too
    assert "requirements.md" in said and "not enough" in said      # it can still be opened
    assert "ticket-flow:plan-milestones" in said


def test_only_the_newest_reopened_part_is_handed(work, brain):
    said = handoff(work, brain)
    assert "the report skips Sundays" not in said and "M2 — Sundays counted" not in said


def test_the_brain_page_comes_from_completed_projects_when_projects_has_none(work, brain):
    (brain / "completed_projects" / "demo-21.md").write_text(PAGE.replace("daily", "nightly"), encoding="utf-8")
    assert "a nightly list of old files" in handoff(work, brain)
    (brain / "projects" / "demo-21.md").write_text(PAGE, encoding="utf-8")
    said = handoff(work, brain)
    assert "a daily list of old files" in said and "nightly" not in said      # projects/ first


@pytest.mark.parametrize("brain_given", [True, False])
def test_no_brain_page_hands_the_two_others(work, brain, brain_given):
    said = handoff(work, brain if brain_given else None)
    assert STATUS in said and "Asked: a fault. Not risky." in said
    assert "no brain page" in said.casefold()


def test_a_first_reopen_has_no_reopened_part_yet(work, brain):
    (work / "requirements.md").write_text(CLOSED + PASTED, encoding="utf-8")
    said = handoff(work, brain, "reopen: the report skips Sundays")
    assert STATUS in said and "no `## Reopened` part yet" in said


def test_it_is_found_from_a_folder_inside_the_ticket(work, brain):
    (work / "script").mkdir()
    assert STATUS in handoff(work, brain, cwd=work / "script")


@pytest.mark.parametrize("words", ["Reopen: the subject", "  reopen:the subject", "REOPEN: x"])
def test_capitals_and_spaces_before_the_word_do_not_matter(work, brain, words):
    assert STATUS in handoff(work, brain, words)


@pytest.mark.parametrize("words", ["please reopen: the subject", "reopen the ticket", "what does reopen: do?", ""])
def test_only_a_prompt_that_starts_with_reopen_colon_counts(work, brain, words):
    assert handoff(work, brain, words) == ""


def test_not_a_ticket_folder_hands_nothing(tmp_path, brain):
    elsewhere = tmp_path / "Desktop"
    elsewhere.mkdir()
    assert handoff(elsewhere, brain, work_repos=tmp_path / "work_repos") == ""


def test_a_requirements_md_outside_work_repos_hands_nothing(work, brain, tmp_path):
    other = tmp_path / "Desktop" / "my_project"            # another project, with a requirements.md of its own
    (other / "docs").mkdir(parents=True)
    (other / "requirements.md").write_text(CLOSED + PASTED, encoding="utf-8")
    assert handoff(other, brain, work_repos=work.parent) == ""
    assert handoff(other, brain, cwd=other / "docs", work_repos=work.parent) == ""


def test_a_requirements_md_above_work_repos_hands_nothing(work, brain, tmp_path):
    (tmp_path / "requirements.md").write_text(CLOSED + PASTED, encoding="utf-8")     # a folder above, not a ticket
    (work.parent / "requirements.md").write_text(CLOSED + PASTED, encoding="utf-8")  # work_repos itself
    assert handoff(work.parent, brain, work_repos=work.parent) == ""
    loose = tmp_path / "Downloads"
    loose.mkdir()
    assert handoff(loose, brain, work_repos=work.parent) == ""


def test_no_work_repos_folder_known_hands_nothing(work, brain):
    assert handoff(work, brain, work_repos="") == ""


def test_a_huge_page_is_cut_so_the_hook_text_stays_short(work, brain):
    (brain / "projects" / "demo-21.md").write_text(PAGE + "- a fact line\n" * 2000, encoding="utf-8")
    said = handoff(work, brain)
    assert len(said) < 6000 and hooks.PART_CUT.strip() in said


def test_the_prompt_hook_hands_it(work, brain, tmp_path):
    (brain / "projects" / "demo-21.md").write_text(PAGE, encoding="utf-8")
    said = hooks.prompt({"prompt": "reopen: the subject has no folder name", "cwd": str(work), "session_id": "s1"},
                        NOW, brain, env={"CLAUDE_CONFIG_DIR": str(tmp_path / "claude")}, work_repos=str(work.parent))
    assert STATUS in said and "what it is for" in said and hooks.ONE_STEP in said
