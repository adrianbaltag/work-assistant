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
    key = None
    for line in match.group(1).splitlines():
        if key and line.startswith(" "):          # the next line of a folded `description: >` value
            fields[key] = f"{fields[key]} {line.strip()}".strip()
            continue
        key, _, value = line.partition(":")
        key = key.strip()
        fields[key] = "" if value.strip() == ">" else value.strip()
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
    assert "the project's brain folder, `decisions/`" in decisions      # redesign M5: decisions are brain pages
    assert "decision record" in decisions.lower()


def test_domain_modeling_uses_the_agreed_example_file():
    # The file tree in SKILL.md shows projects/NAME/decisions/0001-csv-not-database.md (redesign M5: in the brain).
    text = read("domain-modeling")
    assert "        └── decisions/" in text and "_2nd_brain/" in text
    assert "0001-csv-not-database.md" in text


def test_domain_modeling_glossary_place_line():
    """Redesign M5 (Q17): one GLOSSARY.md at the top of the brain; decision records in the project's brain folder."""
    text = " ".join(read("domain-modeling").split())
    assert "`GLOSSARY.md` sits at the top of the brain, for every project." in text
    assert "Decision records go in the project's brain folder, `decisions/`." in text
    assert "work_repos_folder=" not in text and "docs/decisions" not in text


def test_domain_modeling_keeps_names_out():
    assert read("domain-modeling").count("Never put people's names or IDs in the glossary.") == 1


def test_domain_modeling_has_one_glossary_and_no_map():
    """Redesign M5: one glossary at the top of the brain, so the per-repo GLOSSARY-MAP.md part went."""
    assert "GLOSSARY-MAP.md" not in read("domain-modeling")
    assert "GLOSSARY-MAP.md" not in read("domain-modeling", "GLOSSARY-FORMAT.md")
    assert "One `GLOSSARY.md` at the top of the second brain" in read("domain-modeling", "GLOSSARY-FORMAT.md")


def test_grill_with_docs_is_not_shipped():
    assert not (SKILLS / "grill-with-docs").exists()


# --- milestone 20: best of both, part 1 (systematic-debugging, tdd, research) -----------------

M20_SKILLS = ["systematic-debugging", "tdd", "research"]


@pytest.mark.parametrize("name", M20_SKILLS)
def test_m20_frontmatter_name_is_the_folder(name):
    assert frontmatter(read(name))["name"] == name


@pytest.mark.parametrize("name", M20_SKILLS)
def test_m20_description_triggers(name):
    description = frontmatter(read(name))["description"]
    assert 0 < len(description) <= 1024
    assert "Use when" in description or "Use for" in description


@pytest.mark.parametrize("name", M20_SKILLS)
def test_m20_skill_is_short_enough(name):
    assert len(read(name).splitlines()) <= 500


@pytest.mark.parametrize("name", M20_SKILLS)
def test_m20_credit_line_names_the_commit_read(name):
    lines = credit_lines(read(name))
    assert len(lines) == 1
    assert MATT_COMMIT in lines[0]
    assert "LICENSE-mattpocock-skills.txt" in lines[0]
    assert "72188b2" not in read(name)


def m20_files(name):
    return sorted((SKILLS / name).glob("*.md"))


# The company's name, as a fingerprint, so this public repo does not spell it.
COMPANY_FINGERPRINT = "aacca8bcb37aefa0c533aaf84f4bcdb9c15dfbf7175da4c6c1ce9d3ec5ba4a02"


@pytest.mark.parametrize("name", M20_SKILLS)
def test_m20_no_company_name(name):
    for path in m20_files(name):
        words = set(re.findall(r"[a-z]+", path.read_text(encoding="utf-8").lower()))
        assert COMPANY_FINGERPRINT not in {hashlib.sha256(w.encode("utf-8")).hexdigest() for w in words}, path.name


# systematic-debugging = ours + Matt's diagnosing-bugs lines (SH L455-456).

DEBUG_MERGED = [
    "Tighten the loop",          # his: make the loop tight
    "random inputs",             # his: the fuzz loop
    "old version and the new version",   # his: the old-vs-new loop
    "Debugger first",            # his: debugger before logs
    "commit message",            # his: the cause in the commit message
]
DEBUG_KEPT = [
    "Never touch live systems",          # ours: the live-systems rule, no company name
    "After 3 failed fixes: stop.",       # ours
    "the same thing working somewhere else",  # ours: compare with working code
    "tracing.md",                        # ours: trace a bad value back
]


@pytest.mark.parametrize("marker", DEBUG_MERGED + DEBUG_KEPT)
def test_debugging_has_the_agreed_line(marker):
    assert marker in read("systematic-debugging")


def test_debugging_superpowers_credit_and_python_tracing():
    text = read("systematic-debugging")
    assert "LICENSE-superpowers.txt" in text
    tracing = read("systematic-debugging", "tracing.md")
    assert "```python" in tracing


# tdd = ours + Matt's "mock drift" line and his decision-records line (SH L457).

TDD_MERGED = [
    "mock drift",
    "Respect the decision records in `docs/decisions/`",
]
TDD_KEPT = [
    "Agree the test points with me",
    "a missing folder and a locked file",
    "tests on both sides",
    "Read it back through the code",     # examples.md
]


@pytest.mark.parametrize("marker", TDD_MERGED + TDD_KEPT)
def test_tdd_has_the_agreed_line(marker):
    text = read("tdd") + read("tdd", "examples.md")
    assert marker in text


@pytest.mark.parametrize("file", ["SKILL.md", "examples.md"])
def test_tdd_has_no_javascript_example(file):
    text = read("tdd", file)
    for sign in ["```js", "```ts", "```javascript", "expect(", "toBe(", "const ", "=>"]:
        assert sign not in text, sign


def test_tdd_examples_are_python():
    assert read("tdd", "examples.md").count("```python") >= 5


# research = ours as it is; only the credit line changes (SH L438, L981).

def test_research_is_ours_as_it_is():
    # Redesign M5: the note is a brain page in libraries/, saved with brain_save.py (was: docs/research/, auto memory).
    lines = his_lines(read("research"), set())
    assert len(lines) == 45
    assert fingerprint(lines) == "ba213a5d56d4245dfff8d40c1e8b6c468af5f152e841983cce46f854340517be"
    assert "libraries/" in read("research") and "docs/research/" not in read("research")


# --- milestone 21: best of both, part 2 (retro, wait-what, to-questionnaire, caveman) -------------

M21_MATT = ["retro", "wait-what", "to-questionnaire"]
M21_SKILLS = M21_MATT + ["caveman"]


@pytest.mark.parametrize("name", M21_SKILLS)
def test_m21_frontmatter_name_is_the_folder(name):
    assert frontmatter(read(name))["name"] == name


@pytest.mark.parametrize("name", M21_SKILLS)
def test_m21_description_triggers(name):
    description = frontmatter(read(name))["description"]
    assert 0 < len(description) <= 1024
    assert "Use when" in description or "Use for" in description


@pytest.mark.parametrize("name", M21_SKILLS)
def test_m21_skill_is_short_enough(name):
    assert len(read(name).splitlines()) <= 500


@pytest.mark.parametrize("name", M21_MATT)
def test_m21_credit_line_names_the_commit_read(name):
    lines = credit_lines(read(name))
    assert len(lines) == 1
    assert MATT_COMMIT in lines[0]
    assert "LICENSE-mattpocock-skills.txt" in lines[0]


@pytest.mark.parametrize("name", M21_SKILLS)
def test_m21_no_company_name(name):
    for path in sorted((SKILLS / name).glob("*.md")):
        words = set(re.findall(r"[a-z]+", path.read_text(encoding="utf-8").lower()))
        assert COMPANY_FINGERPRINT not in {hashlib.sha256(w.encode("utf-8")).hexdigest() for w in words}, path.name


# retro = ours + the 7-row "where a fix goes" list (SH L988-995) + Matt's two lines (SH L457) + retro_issues
# (SH L901-916).

RETRO_WHERE = [
    "| About me | the global `CLAUDE.md` |",
    "| One project | that project's `CLAUDE.md` |",
    "| A lasting fact | the second brain",
    "| A word | `GLOSSARY.md`",
    "| Something a script can check | a test, a ruff rule or a hook |",
    "| The plugin | Mac: built in the plugin. Work: one line in `retro_issues/`",
    "| A line that did nothing | delete it |",
]
RETRO_MERGED = [
    "session log",                       # his: read older session logs
    "no check at all",                   # his: no checks at all is a finding
]
RETRO_KEPT = [
    "Review the session, not the code.",
    "| Finding things |",
    "| Automatic checks |",
    "| Review rules |",
    "| CLAUDE.md size |",
    "| Wasted tokens |",
    "| Rules that did nothing |",
    "| Missing information |",
    "Change nothing yourself. Wait for my pick.",
]
RETRO_ISSUES = [
    "`machine=work`, or no `machine=` line",
    "new-page retro_issues/retro-NOW",
    "\"open | <the finding>\"",
    "Never type a time stamp yourself",
]


@pytest.mark.parametrize("marker", RETRO_WHERE + RETRO_MERGED + RETRO_KEPT + RETRO_ISSUES)
def test_retro_has_the_agreed_line(marker):
    assert marker in read("retro")


def test_retro_where_a_fix_goes_has_seven_rows():
    text = read("retro")
    part = text.split("## Where a fix goes", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in part.splitlines() if line.startswith("| ") and not line.startswith("| The finding")]
    assert len(rows) == 7


def test_retro_glossary_row_uses_the_one_place():
    row = next(line for line in read("retro").splitlines() if line.startswith("| A word |"))
    assert "top of the second brain" in row and "work folder" not in row      # M6b: the place since redesign M5


def test_retro_runs_everywhere():
    # One flow everywhere (GOAL L12): the old "personal Mac only" and "never in a ticket folder" lines go.
    text = read("retro")
    assert "Personal Mac only" not in text
    assert "Never in a ticket folder" not in text
    assert "personal Mac" not in frontmatter(text)["description"]


def test_retro_saves_through_brain_save():
    assert "${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py" in read("retro")


# wait-what = ours as it is; only the credit line changes.

def test_wait_what_is_ours_as_it_is():
    lines = his_lines(read("wait-what"), set())
    assert len(lines) == 11
    assert fingerprint(lines) == "a5a6d549edf27262b3bcd6db2c66bee4449232df89eef667e9c5e4b360a1eb6a"


# to-questionnaire = ours + Matt's "done when" per step (SH L463).

QUESTIONNAIRE_DONE = [
    "Done when you know who gets it and what they know that I do not.",
    "Done when you have the list of facts or decisions I must walk away with.",
    "Done when the file exists and every item from step 2 has a question.",
]
QUESTIONNAIRE_KEPT = [
    "**Who gets it?**",
    "**What do I need back?**",
    "Do not question me about the subject itself.",
    "to-questionnaire-<short-topic>.md",
    "Most important questions first.",
    "No real IDs, logins or company addresses.",
    "there `clear-ticket` writes the questions",
]


@pytest.mark.parametrize("marker", QUESTIONNAIRE_DONE + QUESTIONNAIRE_KEPT)
def test_to_questionnaire_has_the_agreed_line(marker):
    assert marker in read("to-questionnaire")


# caveman = the author's newest skills/caveman/SKILL.md (JuliusBrussee/caveman, commit c5fea1e, Apache-2.0),
# minus the paragraph on ultracave / megacave / the status hook (SH L488-493, L977-979).

CAVEMAN = SKILLS / "caveman"
CAVEMAN_COMMIT = "c5fea1e"


def test_caveman_is_the_authors_text_minus_one_paragraph():
    lines = [line for line in read("caveman").splitlines() if line.strip() and not line.startswith("<!--")]
    assert len(lines) == 54
    assert fingerprint(lines) == "9436eddeeba419e6c562bd1ccf9e2c0ad39e35698a817d09357d25917c805dec"


@pytest.mark.parametrize("word", ["ultracave", "megacave", "/caveman status", "Caveman mode:"])
def test_caveman_drops_the_mode_paragraph(word):
    assert word not in read("caveman")


def test_caveman_ships_licence_notice_and_changed_note():
    assert (CAVEMAN / "LICENSE").read_text(encoding="utf-8").strip().startswith("Apache License")
    assert "Copyright 2026 Julius Brussee" in (CAVEMAN / "NOTICE").read_text(encoding="utf-8")
    changed = (CAVEMAN / "CHANGES.md").read_text(encoding="utf-8")
    assert CAVEMAN_COMMIT in changed
    assert "ultracave" in changed and "megacave" in changed


def test_caveman_credit_line():
    credit = [line for line in read("caveman").splitlines() if line.startswith("<!--") and "JuliusBrussee" in line]
    assert len(credit) == 1
    assert CAVEMAN_COMMIT in credit[0]
    assert "Apache-2.0" in credit[0]
    assert "CHANGES.md" in credit[0]


# --- both READMEs credit every skill built on Matt Pocock's texts (review fix 1, group 5) ------

MATT_SKILLS = sorted(path.parent.name for path in SKILLS.glob("*/SKILL.md")
                     if credit_lines(path.read_text(encoding="utf-8")))


def credits_paragraph(readme):
    """The README paragraph that starts 'The three ticket skills are adapted from' (the credits)."""
    text = (ROOT / readme).read_text(encoding="utf-8")
    found = [part for part in text.split("\n\n") if part.startswith("The three ticket skills are adapted from")]
    assert len(found) == 1, f"{readme}: no credits paragraph"
    return " ".join(found[0].split())


@pytest.mark.parametrize("readme", ["README.md", "ticket-flow/README.md"])
@pytest.mark.parametrize("skill", MATT_SKILLS)
def test_both_readmes_credit_each_matt_skill(readme, skill):
    """Copied text ships with its credit (CLAUDE.md, Rules); both READMEs get every plugin change."""
    paragraph = credits_paragraph(readme)
    assert f"`{skill}`" in paragraph
    assert "LICENSE-mattpocock-skills.txt" in paragraph


def test_matt_skills_found():
    assert {"grilling", "grill-me", "domain-modeling", "retro"} <= set(MATT_SKILLS)


# --- milestone 23: ui-standards (his 10-step mock-up flow, SH L577-588; 3 MIT skills borrowed from) ---------

UI = SKILLS / "ui-standards"
UI_UPSTREAM_COMMIT = "8b1c526"   # github.com/nextlevelbuilder/ui-ux-pro-max-skill, newest commit read 2026-12-14
UI_BORROWED = {   # licence file -> (repo, commit read 2026-12-14)
    "LICENSE-daymade-claude-code-skills.txt": ("daymade/claude-code-skills", "911825e"),
    "LICENSE-grasmash-drupal-claude-skills.txt": ("grasmash/drupal-claude-skills", "19514f4"),
    "LICENSE-simota-agent-skills.txt": ("simota/agent-skills", "80dade0"),
}
UI_FLOW = [
    "ui_references/",
    "a reference for colours, fonts and spacing, never a copy",
    "design-system/mockup-<page>.html",
    "**Ask, in chat.**",                                 # redesign M5: mockup_yes.py went, the yes is asked in chat
    "same layout, colours, fonts, sizes and spacing",
    "only the data differs",
    "scripts/compare_mockup.py",
    "3 rounds at most",
    "compares by eye",
    "Laptop width only, unless the project's CLAUDE.md asks for phone",
    "no mock-up for this one",
    "final look",
]


def test_m23_frontmatter_and_size():
    fields = frontmatter(read("ui-standards"))
    assert fields["name"] == "ui-standards"
    assert 0 < len(fields["description"]) <= 1024
    assert "Use before" in fields["description"] or "Use when" in fields["description"]
    assert len(read("ui-standards").splitlines()) <= 500


@pytest.mark.parametrize("marker", UI_FLOW)
def test_ui_standards_has_the_agreed_line(marker):
    assert marker in read("ui-standards")


def test_ui_standards_has_ten_flow_steps_in_order():
    flow = read("ui-standards").split("## A new page: the mock-up flow", 1)[1].split("\n## ", 1)[0]
    numbers = [int(n) for n in re.findall(r"^(\d+)\. ", flow, re.M)]
    assert numbers == list(range(1, 11))


def test_ui_standards_drops_phone_widths_and_the_tokens_page():
    text = read("ui-standards")
    assert "Phone and desktop widths" not in text
    assert "tokens page" not in text


def test_ui_standards_upstream_credit_names_the_newest_commit():
    credit = [line for line in read("ui-standards").splitlines()
              if line.startswith("<!--") and "ui-ux-pro-max-skill" in line]
    assert len(credit) == 1
    assert UI_UPSTREAM_COMMIT in credit[0]
    assert "LICENSE-ui-ux-pro-max.txt" in credit[0]


@pytest.mark.parametrize("licence", sorted(UI_BORROWED))
def test_ui_standards_credits_each_borrowed_skill(licence):
    repo, commit = UI_BORROWED[licence]
    assert (UI / licence).read_text(encoding="utf-8").startswith("MIT License")
    credit = [line for line in read("ui-standards").splitlines() if line.startswith("<!--") and repo in line]
    assert len(credit) == 1
    assert commit in credit[0] and licence in credit[0]
# --- milestone 26: small helpers (labels, skill fixes) --------------------------------------------------------------

RETRO_SKILL_FIXES = [
    "| Skills that ran | Did one need a fix that is forever?",
    '"${CLAUDE_SKILL_DIR}/scripts/skill_runs.py" report',
    "one-time, or every time?",
    "<!-- 2026-12-14 fix: the time stamp was missing -->",
    "keeps every safety rule, deny rule and guard",      # redesign M5: the gates went
]


@pytest.mark.parametrize("marker", RETRO_SKILL_FIXES)
def test_retro_has_the_skill_fixes_line(marker):
    assert marker in read("retro")


def test_retro_ships_skill_runs():
    assert (SKILLS / "retro" / "scripts" / "skill_runs.py").is_file()


def test_writing_for_agents_points_to_check_labels():
    assert '"${CLAUDE_SKILL_DIR}/scripts/check_labels.py"' in read("writing-for-agents")
    assert (SKILLS / "writing-for-agents" / "scripts" / "check_labels.py").is_file()


# --- milestone 24: flowchart and project-summary ----------------------------------------------

M24_SKILLS = ["flowchart", "project-summary"]
FLOWCHART_AGREED = [
    "One question at a time",                            # SH L603: step 1 becomes one question at a time
    "scripts/check_chart.py",                            # the 7 checks run after every chart write
    "--picture",                                         # on the Mac the script takes a picture and Claude looks
    "the engineer looks",                                # no browser tool = he looks
    "before the engineer sees the chart",                # Claude fixes before he sees it (SH L602)
]


@pytest.mark.parametrize("name", M24_SKILLS)
def test_m24_frontmatter_and_size(name):
    fields = frontmatter(read(name))
    assert fields["name"] == name
    assert 0 < len(fields["description"]) <= 1024
    assert "Use when" in fields["description"]
    assert len(read(name).splitlines()) <= 500


@pytest.mark.parametrize("marker", FLOWCHART_AGREED)
def test_flowchart_has_the_agreed_line(marker):
    assert marker in read("flowchart")


def test_flowchart_names_all_seven_checks():
    text = read("flowchart")
    for check in ("chart map", "overlap", "through a box", "legend", "1 to 5 words", "outside the file", "secret"):
        assert check in text


SUMMARY_AGREED = [
    ".drafts/<name>.md",                                 # two drafts: the story ...
    ".drafts/<name>.notes.md",                           # ... and the code notes
    "only the story file",                               # the fresh reader gets only the story
    "word for word",                                     # he sees the story word for word
    "not accurate",                                      # his "not accurate" = redo, checks again
    "story ask",                                         # the script asks his yes
    "story save",                                        # a script saves after his yes
    "never with the Write or Edit tool",                 # no brain page written by hand
]


@pytest.mark.parametrize("marker", SUMMARY_AGREED)
def test_project_summary_has_the_agreed_line(marker):
    assert marker in read("project-summary")


BRAIN_PAGES = ("completed_projects/", "libraries/", "index.md")
WRITE_WORDS = re.compile(r"\b(?:write|writes|written|rewrite|save|saves|saved|add|adds|makes|marks)\b", re.I)


def items(text):
    """The text's steps and paragraphs: a numbered step or a bullet starts a new one, as does a blank line."""
    found, current = [], []
    for line in text.splitlines():
        starts = re.match(r"\s*(?:\d+\.|-)\s", line) and not line.startswith("     ")
        if not line.strip() or starts:
            if current:
                found.append(" ".join(current))
            current = [line.strip()] if line.strip() else []
        else:
            current.append(line.strip())
    if current:
        found.append(" ".join(current))
    return found


@pytest.mark.parametrize("path", ["flowchart/SKILL.md", "project-summary/SKILL.md", "plan-milestones/DOCS.md"])
def test_every_brain_write_names_brain_save(path):
    """GOAL L90: these texts write the brain only through brain_save.py, never with Write or Edit."""
    text = (SKILLS / path).read_text(encoding="utf-8")
    for item in items(text):
        for part in re.split(r"(?<=[.;:])\s", item):        # each sentence or clause on its own
            if any(page in part for page in BRAIN_PAGES) and WRITE_WORDS.search(part):
                assert "brain_save.py" in part or "story save" in part or "story ask" in part, part


# --- 0.3.8: the whole suite runs once per milestone, not after every test or repair -----------------

SUITE_ONCE = [
    ("build-milestone", "SKILL.md", "**Run this milestone's test files**"),
    ("build-milestone", "SKILL.md", "Fix only that. Run this milestone's test files"),
    ("build-milestone", "at-reviewer-back.md", "leaves it when the milestone's test files pass"),
    ("tdd", "SKILL.md", "Run the test files of the code you are changing"),
    ("build-milestone", "BUGS.md", "Run this milestone's test files, then the command"),      # 0.3.9
]


@pytest.mark.parametrize("name, file, marker", SUITE_ONCE)
def test_the_whole_suite_is_not_run_after_every_test_or_repair(name, file, marker):
    text = read(name, file)
    assert marker in text
    for old in ("Run the WHOLE suite", "Fix only that. Run the whole suite.", "Run all the tests.",
                "leaves it when the whole suite passes", "Run the whole suite, then the command"):
        assert old not in text


# --- redesign M6b: the bring-in-repo text says what the ticket start makes ---------------------------

STARTER_MADE = ("`CLAUDE.md`", "`.gitignore`", "`script/`", "`queries/`", "`data/`", "brain folder")


def test_bring_in_repo_text_names_what_the_ticket_start_makes():
    """M5 review: the description said the skill "does nothing else", but the ticket start that runs after the move
    makes the starter files and folders. The description is the trigger, so it must say what really happens."""
    import bring_in
    text = read("bring-in-repo")
    description = frontmatter(text)["description"]
    last_part = text.rsplit("\n## ", 1)[1]                  # the part after the steps: what may touch the folder
    for old in ("does nothing else", "Only the move", "the move alone"):
        assert old not in text, old
    for where, said in (("the description", description), ("the last part", last_part)):
        for made in STARTER_MADE:
            assert made.strip("`") in said, f"{where} does not name {made}"
    docstring = " ".join(bring_in.__doc__.split())
    for made in STARTER_MADE:
        assert made.strip("`") in docstring, f"bring_in.py's docstring does not name {made}"


# --- redesign M6b: the gone-hook check is not fooled by one word -------------------------------------

def test_the_gone_hook_check_catches_a_hook_that_guards_the_repo():
    """M5 review: any line with the word "secret" passed the check in tests/test_brain_skills.py. The secret guard
    only looks at writes into the brain, so a line about a secret anywhere else claims a hook that is not there."""
    from test_brain_skills import claims_a_gone_hook
    assert claims_a_gone_hook("a hook refuses a secret in the repo")
    assert not claims_a_gone_hook("a hook refuses a secret written into the brain")
    assert not claims_a_gone_hook("A hook refuses a force push.")
    assert claims_a_gone_hook("a hook checks the branch before every commit")


def test_the_gone_hook_check_is_not_fooled_by_the_word_brain():
    """M6b review: "brain" anywhere in the line was enough. A line that names another place a secret could be
    written (the repo, a commit, a work folder) claims a guard that is not there, whatever else it says."""
    from test_brain_skills import claims_a_gone_hook
    assert claims_a_gone_hook("a hook refuses a secret in the repo, not in the brain")
    assert claims_a_gone_hook("A hook keeps secrets out of every commit and out of the brain.")
    assert not claims_a_gone_hook("A hook refuses any write into the brain that holds a secret-shaped value.")


# --- redesign M6b, step 10: what plan.md M5 asked of plan-milestones and the text did not say -----------

def test_plan_milestones_keeps_the_notes_in_step_with_the_commits():
    """M5: "the dated line goes into handoff.md after the commit. A session that finds the notes behind offers the
    missing lines." The text wrote the dated line first and then made the "Ticket set up" commit: handoff.md was
    older than the newest commit, so the first build session was told "Notes behind" for nothing."""
    text = read("plan-milestones")
    step_0 = text[text.index("## Step 0"):text.index("## Step 1")]
    assert "Notes behind" in step_0 and "`ticket-flow:handoff`" in step_0
    approved = text[text.index("On their yes, in this order:"):text.index("## Changing the plan later")]
    assert approved.index('git commit -m "Ticket set up"') < approved.index("plan approved, <N> milestones")
    assert "after the commit" in approved
