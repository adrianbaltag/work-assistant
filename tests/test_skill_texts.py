"""Checks on the plugin's skill texts (setup rethink, group 5).

Each milestone adds its rows. What a script can check: the frontmatter (name = folder, a description
that triggers), the size, the agreed lines (as short marker phrases), the credit line and its licence
file. His yes to each text is a look-later line, not a test.
"""
import hashlib
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "ticket-flow"
SKILLS = PLUGIN / "skills"
MATT_LICENCE = PLUGIN / "LICENSE-mattpocock-skills.txt"
MATT_COMMIT = "dc4eb4d"  # the newest commit of github.com/mattpocock/skills, read 2026-12-14


def frontmatter(text):
    """The key: value lines between the first two '---' lines, as a dict."""
    match = re.match(r"---\n(.*?)\n---\n", text, re.S)
    assert match, "no frontmatter"
    fields = {}
    for line in match.group(1).splitlines():
        key, _, value = line.partition(":")
        fields[key.strip()] = value.strip()
    return fields


def read(name, file="SKILL.md"):
    return (SKILLS / name / file).read_text(encoding="utf-8")


def credit_lines(text):
    return [line for line in text.splitlines() if line.startswith("<!--") and "mattpocock/skills" in line]


# --- every skill this group ships -------------------------------------------------------------

GROUP5_SKILLS = ["grilling", "grill-me", "domain-modeling"]


@pytest.mark.parametrize("name", GROUP5_SKILLS)
def test_frontmatter_name_is_the_folder(name):
    fields = frontmatter(read(name))
    assert fields["name"] == name
    assert len(name) <= 64


@pytest.mark.parametrize("name", GROUP5_SKILLS)
def test_description_triggers(name):
    fields = frontmatter(read(name))
    description = fields["description"]
    assert description
    assert len(description) <= 1024
    # A skill only he can start (disable-model-invocation) has no trigger to write.
    if fields.get("disable-model-invocation") != "true":
        assert "Use when" in description or "Use before" in description


@pytest.mark.parametrize("name", GROUP5_SKILLS)
def test_skill_is_short_enough(name):
    assert len(read(name).splitlines()) <= 500


@pytest.mark.parametrize("name", GROUP5_SKILLS)
def test_credit_line_names_the_commit_and_licence(name):
    lines = credit_lines(read(name))
    assert len(lines) == 1
    assert MATT_COMMIT in lines[0]
    assert "LICENSE-mattpocock-skills.txt" in lines[0]


def test_matt_licence_is_his_mit_text():
    text = MATT_LICENCE.read_text(encoding="utf-8")
    assert text.startswith("MIT License")
    assert "Copyright (c) 2026 Matt Pocock" in text


# --- milestone 19: grilling, grill-me, domain-modeling ----------------------------------------

# The plugin form: in the live try (2026-12-14) the bare name loaded an old personal copy in ~/.claude/skills.
GRILLING_ADDED = "When a word is cleared up, run the `ticket-flow:domain-modeling` skill to save it."


def his_lines(text, ours):
    """The non-blank lines of a text, without our credit comment and our added lines."""
    return [
        line for line in text.splitlines()
        if line.strip() and line not in ours and not (line.startswith("<!--") and "mattpocock/skills" in line)
    ]


def fingerprint(lines):
    return hashlib.sha256("\n".join(lines).encode("utf-8")).hexdigest()


def test_grilling_is_matts_text_plus_one_line():
    text = read("grilling")
    assert text.count(GRILLING_ADDED) == 1
    lines = his_lines(text, {GRILLING_ADDED})
    # Matt's skills/productivity/grilling/SKILL.md at dc4eb4d: 18 non-blank lines, this fingerprint.
    assert len(lines) == 18
    assert fingerprint(lines) == "7aaa4589ae22d168a57b542bdbe17e791913f9affe5b5654b0a66eb6878dbfcb"


def test_grill_me_is_matts_text():
    text = read("grill-me")
    lines = his_lines(text, set())
    assert len(lines) == 6
    assert fingerprint(lines) == "df149bb48bb9630c442495d6cf36063eb3d6439e1d32a4a0abf8fe6399fae903"
    assert frontmatter(text)["disable-model-invocation"] == "true"
    assert 'Call the Skill tool with "grilling".' in text


DOMAIN_FILES = ["SKILL.md", "GLOSSARY-FORMAT.md", "DECISION-FORMAT.md"]


@pytest.mark.parametrize("file", DOMAIN_FILES)
def test_domain_modeling_has_no_adr_left(file):
    text = read("domain-modeling", file)
    assert not re.search(r"\badrs?\b", text, re.I), file
    assert "docs/adr" not in text


def test_domain_modeling_ships_the_decision_format():
    folder = SKILLS / "domain-modeling"
    assert (folder / "DECISION-FORMAT.md").is_file()
    assert not (folder / "ADR-FORMAT.md").exists()
    assert "[DECISION-FORMAT.md](./DECISION-FORMAT.md)" in read("domain-modeling")
    decisions = read("domain-modeling", "DECISION-FORMAT.md")
    assert "docs/decisions/" in decisions
    assert "decision record" in decisions.lower()


def test_domain_modeling_uses_the_agreed_example_file():
    # The file tree in SKILL.md shows docs/decisions/0001-csv-not-database.md, one folder per line.
    text = read("domain-modeling")
    assert "│   └── decisions/" in text
    assert "0001-csv-not-database.md" in text


def test_domain_modeling_glossary_place_line():
    text = read("domain-modeling")
    place = [line for line in text.splitlines() if "work_repos_folder=" in line]
    assert len(place) == 1
    line = place[0]
    assert "top of that folder" in line
    assert "repo's own `GLOSSARY.md`" in line
    assert "only if" in line


def test_domain_modeling_keeps_names_out():
    assert read("domain-modeling").count("Never put people's names or IDs in the glossary.") == 1


def test_domain_modeling_keeps_the_glossary_map_part():
    assert "GLOSSARY-MAP.md" in read("domain-modeling")
    assert "GLOSSARY-MAP.md" in read("domain-modeling", "GLOSSARY-FORMAT.md")


def test_grill_with_docs_is_not_shipped():
    assert not (SKILLS / "grill-with-docs").exists()
