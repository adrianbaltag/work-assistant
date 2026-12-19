"""The words for people about the notes rule (charts in docs/diagrams/, queries in queries/).

The gate that judged each write was removed in M4; what is left here are the texts people read.
"""
from pathlib import Path

import pytest

# ---------- the words for people say the same rule (review finding 2026-12-05) ----------

REPO = Path(__file__).resolve().parent.parent


def flat(name):
    """A file's text with all line breaks and runs of spaces made into one space."""
    return " ".join((REPO / name).read_text(encoding="utf-8").split())


@pytest.mark.parametrize("name", ["README.md", "ticket-flow/README.md", "work_repos_rules.md"])
def test_every_text_for_people_says_a_chart_in_docs_diagrams_is_a_note(name):
    text = flat(name)
    assert "docs/diagrams/" in text
    assert "A note is any `.md` file except `PLAN.md`, and `.gitignore`." not in text      # the old rule
    assert "only notes (.md files) can be written" not in text


def test_the_rule_block_commits_new_charts_at_the_tick():
    text = flat("work_repos_rules.md")
    commit = text[text.index("if the folder has .git: `git add`"):text.index("Never push.")]
    assert "docs/diagrams/" in commit


@pytest.mark.parametrize("name", ["README.md", "ticket-flow/README.md", "work_repos_rules.md"])
def test_every_text_for_people_says_a_query_in_queries_is_a_note(name):
    assert "`.sql`" in flat(name) and "directly in `queries/`" in flat(name)


def test_the_rule_block_commits_new_queries_at_the_tick():
    text = flat("work_repos_rules.md")
    commit = text[text.index("if the folder has .git: `git add`"):text.index("Never push.")]
    assert "queries/" in commit


