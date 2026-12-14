"""Checks on the one strict reviewer, ticket-flow/agents/code-reviewer.md (setup rethink M22).

Ours + two parts of Matt Pocock's `code-review` (github.com/mattpocock/skills, MIT): the spec lines
(asked but missing, built but not asked, built wrong, each with the requirement line quoted) as MUST FIX
when they break a requirement, and three code smells as GOOD TO KNOW only. The VERDICT line stays the
shape both readers want: gate_proof.verdict_in (the tick) and build_loop.VERDICT (the build loop).
His yes to the text is a look-later line, not a test.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "ticket-flow"
REVIEWER = PLUGIN / "agents" / "code-reviewer.md"
MATT_LICENCE = PLUGIN / "LICENSE-mattpocock-skills.txt"
MATT_COMMIT = "dc4eb4d"  # the newest commit of github.com/mattpocock/skills, read 2026-12-14

sys.path.insert(0, str(PLUGIN / "scripts" / "gates"))
import gate_proof  # noqa: E402

from tools import build_loop  # noqa: E402

SPEC_LINES = ["asked but missing", "built but not asked", "built wrong"]
SMELLS = ["unclear name", "copied code", "code for a need nobody has"]


def text():
    return REVIEWER.read_text(encoding="utf-8")


def section(body, heading):
    """One `## ` section, from its heading to the next `## ` heading."""
    match = re.search(rf"^## {re.escape(heading)}[^\n]*\n(.*?)(?=^## |\Z)", body, re.S | re.M)
    assert match, f"no section {heading!r}"
    return match.group(1)


def block(body, starts_with):
    """A bold-led paragraph and its bullets: from the line that starts with these words to the next blank line."""
    match = re.search(rf"^{re.escape(starts_with)}.*?(?=\n\n|\Z)", body, re.S | re.M)
    assert match, f"no paragraph starting {starts_with!r}"
    return match.group(0)


def test_both_list_headings_are_in_the_report_shape():
    writes = section(text(), "What you write")
    for heading in ("\nMUST FIX\n", "\nGOOD TO KNOW\n"):
        assert heading in writes


def test_the_spec_lines_quote_the_requirement_and_are_must_fix_when_they_break_one():
    spec = section(text(), "The spec")
    for words in SPEC_LINES:
        assert f"`{words}`" in spec
    assert "quote" in spec and "`requirements.md`" in spec
    assert "must fix" in spec.lower() and "`broken promise`" in spec


def test_the_spec_lines_show_in_the_must_fix_shape():
    """The report shape shows where the quoted requirement goes."""
    writes = section(text(), "What you write")
    must_fix = writes.split("\nMUST FIX\n", 1)[1].split("\nGOOD TO KNOW\n", 1)[0]
    assert "spec:" in must_fix and '"<the requirement line, word for word>"' in must_fix


def test_the_three_smells_are_good_to_know_only():
    smells = section(text(), "Three code smells")
    for smell in SMELLS:
        assert f"**{smell}**" in smells.lower()
    assert "GOOD TO KNOW" in smells and "never" in smells
    assert "MUST FIX" not in smells.replace("never MUST FIX", "")       # the only mention says never


def test_the_good_to_know_shape_shows_a_smell():
    writes = section(text(), "What you write")
    good = writes.split("\nGOOD TO KNOW\n", 1)[1]
    assert "smell:" in good


def test_every_verdict_line_in_the_text_matches_both_readers():
    verdicts = set(re.findall(r"VERDICT: \w+", text()))
    assert verdicts == {"VERDICT: PASS", "VERDICT: FIX"}                # no third word neither reader knows
    for line in ("VERDICT: PASS", "VERDICT: FIX"):
        assert gate_proof.verdict_in(f"MUST FIX\nnone\n\n{line}\n") == line.split()[1]
        assert build_loop.VERDICT.match(line)
    assert "Your last line must be exactly `VERDICT: PASS` or `VERDICT: FIX`." in text()


def test_the_reviewer_is_at_most_500_lines():
    assert len(text().splitlines()) <= 500


def test_the_credit_line_names_the_commit_and_the_licence():
    lines = [line for line in text().splitlines() if line.startswith("<!--") and "mattpocock/skills" in line]
    assert len(lines) == 1
    assert MATT_COMMIT in lines[0] and "code-review" in lines[0]
    assert "LICENSE-mattpocock-skills.txt" in lines[0]
    assert MATT_LICENCE.read_text(encoding="utf-8").startswith("MIT License")
