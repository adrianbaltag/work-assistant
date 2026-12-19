"""Milestone 9 (setup rethink): the notes about the user, `people/me.md` in the second brain.

Only the marked-note pattern is left here: the session-start hook that handed me.md first was removed in M4.
"""

import pytest

import second_brain as sb


@pytest.mark.parametrize("end", [" (removed 12/15/2026 10:00 EST)", " (replaced 07/01/2026 08:30 EDT)  "])
def test_the_marked_pattern_needs_the_stamp(end):
    assert sb.MARKED.search("- a fact." + end)
    assert not sb.MARKED.search("- a fact. (removed in v3)")
    assert not sb.MARKED.search("- a fact. (replaced 12/15/2026)")
