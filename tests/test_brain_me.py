"""Milestone 9 (setup rethink): the notes about the user, `people/me.md` in the second brain.

Session start hands me.md first, then the index, both inside the hook's 10,000-character limit.
Folders are fake (tmp_path), all notes are made up.
"""
import os
import sys
from pathlib import Path

import pytest

import handoff
import second_brain as sb
import work_repos_hooks as hooks

pytestmark = pytest.mark.real_brain

NOTES = "# About me\n\n1. Explain with an example first.\n2. One question per message.\n"


def brain_with(tmp_path, me=None):
    """A starter brain in tmp_path/_2nd_brain; me = the text of people/me.md (None = no page)."""
    folder = tmp_path / "_2nd_brain"
    settings = {"brain_folder": str(folder)}
    hooks.brain_context(settings)                       # makes the starter brain
    if me is not None:
        (folder / sb.ME).write_text(me, encoding="utf-8")
        listed(folder)
    return settings, folder


def listed(folder):
    """The index line brain_save.py writes for me.md, under ## people."""
    index = folder / sb.INDEX
    text = index.read_text(encoding="utf-8")
    holds = f"Holds: {sb.CATEGORIES['people']}\n"
    assert holds in text
    index.write_text(text.replace(holds, holds + f"- [about me]({sb.ME}): notes about the user.\n"), encoding="utf-8")


def start(settings, tmp_path):
    """Session start outside work_repos: the brain's part only."""
    (tmp_path / "elsewhere").mkdir(exist_ok=True)
    return hooks.session_start({"cwd": str(tmp_path / "elsewhere"), "source": "startup"}, settings, None)[0]


def today(folder):
    return hooks.BRAIN_INTRO.format(path=hooks.quoted(folder), index=sb.index_for_claude(folder).rstrip())


def test_me_md_comes_first_then_the_index(tmp_path):
    settings, folder = brain_with(tmp_path, NOTES)
    context = start(settings, tmp_path)
    assert NOTES.rstrip() in context
    assert context.index("One question per message") < context.index("## people")
    assert context.endswith(today(folder))


def test_no_me_md_gives_todays_output(tmp_path):
    settings, folder = brain_with(tmp_path)
    assert start(settings, tmp_path) == today(folder)


def test_an_empty_me_md_gives_todays_output(tmp_path):
    settings, folder = brain_with(tmp_path, "\n  \n")
    assert start(settings, tmp_path) == today(folder)


def test_a_too_big_me_md_is_one_line_read_this_page_first(tmp_path):
    settings, folder = brain_with(tmp_path, "1. note\n" * (sb.ME_BUDGET // 8 + 1))
    context = start(settings, tmp_path)
    assert "1. note" not in context
    assert "people/me.md" in context and "read this page first" in context
    assert context.endswith(today(folder))


def test_me_md_and_index_at_their_budgets_stay_inside_the_hooks_limit(tmp_path):
    settings, folder = brain_with(tmp_path, "x" * sb.ME_BUDGET)
    (folder / sb.INDEX).write_text(sb.TITLE + "\n" + "y" * (sb.INDEX_BUDGET - len(sb.TITLE) - 1), encoding="utf-8")
    context = start(settings, tmp_path)
    assert "x" * sb.ME_BUDGET in context
    assert len(context) < 10000


def test_a_missing_brain_folder_still_says_what_to_fix(tmp_path):
    context = start({"brain_folder": str(tmp_path / "gone" / "_2nd_brain")}, tmp_path)
    assert context.startswith("Second brain:") and "brain_folder=" in context


@pytest.mark.skipif(sys.platform == "win32" or (hasattr(os, "geteuid") and os.geteuid() == 0),
                    reason="chmod 000 does not lock a file on Windows or for root")
def test_a_locked_me_md_is_a_plain_line_and_the_index_still_comes(tmp_path):
    settings, folder = brain_with(tmp_path, NOTES)
    me = folder / sb.ME
    me.chmod(0)
    try:
        context = start(settings, tmp_path)
    finally:
        me.chmod(0o644)
    assert "couldn't read people/me.md" in context
    assert context.endswith(today(folder))


def test_a_me_md_that_is_not_utf8_is_a_plain_line(tmp_path):
    settings, folder = brain_with(tmp_path)
    (folder / sb.ME).write_bytes(b"caf\xe9\n")
    listed(folder)
    context = start(settings, tmp_path)
    assert "couldn't read people/me.md" in context and "UTF-8" in context
    assert context.endswith(today(folder))


def test_session_start_in_any_folder_hands_me_md_before_the_index(tmp_path):
    settings, _ = brain_with(tmp_path, NOTES)
    (tmp_path / "elsewhere").mkdir()
    context = hooks.session_start({"cwd": str(tmp_path / "elsewhere"), "source": "startup"}, settings, None)[0]
    assert context.startswith("About the user (people/me.md")
    assert context.index("One question per message") < context.index("## people")


# ---------- review round 1: only live notes, and me.md first in a ticket folder too ----------

LIVE = "# About me\n\n- 12/14/2026 09:12 EST: one question per message.\n"


def test_replaced_and_removed_notes_are_not_handed(tmp_path):
    page = (LIVE + "- 12/14/2026 09:12 EST: old wish. (replaced 12/15/2026 10:00 EST)\n"
            "- 12/14/2026 09:12 EST: dropped wish. (removed 12/15/2026 10:00 EST)\n")
    settings, _ = brain_with(tmp_path, page)
    context = start(settings, tmp_path)
    assert "one question per message" in context
    assert "old wish" not in context and "dropped wish" not in context


def test_only_live_notes_count_toward_the_budget(tmp_path):
    dead = "- 12/14/2026 09:12 EST: gone. (removed 12/15/2026 10:00 EST)\n" * (sb.ME_BUDGET // 40 + 1)
    settings, _ = brain_with(tmp_path, LIVE + dead)
    context = start(settings, tmp_path)
    assert "one question per message" in context and "read this page first" not in context


def test_a_page_with_only_removed_notes_gives_todays_output(tmp_path):
    settings, folder = brain_with(tmp_path, "- 12/14/2026 09:12 EST: gone. (removed 12/15/2026 10:00 EST)\n")
    assert start(settings, tmp_path) == today(folder)


def test_in_a_ticket_folder_me_md_comes_whole_before_full_dashboard_messages(tmp_path):
    from test_two_way_hooks import LONG, send
    from test_work_repos_hooks import begin, ticket
    settings, work = ticket(tmp_path)
    folder = Path(settings["brain_folder"])
    hooks.brain_context(settings)
    notes = "- 12/14/2026 09:12 EST: " + "n" * (sb.ME_BUDGET - 100) + "\n"
    (folder / sb.ME).write_text(notes, encoding="utf-8")
    listed(folder)
    for n in range(20):
        send(work, text=f"{n} {LONG}", minutes=n)
    context, _ = begin(settings, work)
    # The handoff offer first (the flow is on with no gates.json, final review must-fix 1), then me.md.
    assert context.startswith(handoff.NO_HANDOFF + "\n\nAbout the user (people/me.md")
    assert notes.rstrip() in context[:10_000]
    assert "Got your dashboard note" in context


def test_a_note_ending_in_plain_brackets_is_handed(tmp_path):
    """M9 review round 2: only `(removed <stamp>)` / `(replaced <stamp>)` mark a line."""
    page = LIVE + "- 12/14/2026 09:12 EST: the --fast flag (removed in v3)\n- 12/14/2026 09:12 EST: x (replaced by y)\n"
    settings, _ = brain_with(tmp_path, page)
    context = start(settings, tmp_path)
    assert "the --fast flag (removed in v3)" in context and "x (replaced by y)" in context


@pytest.mark.parametrize("end", [" (removed 12/15/2026 10:00 EST)", " (replaced 07/01/2026 08:30 EDT)  "])
def test_the_marked_pattern_needs_the_stamp(end):
    assert sb.MARKED.search("- a fact." + end)
    assert not sb.MARKED.search("- a fact. (removed in v3)")
    assert not sb.MARKED.search("- a fact. (replaced 12/15/2026)")
