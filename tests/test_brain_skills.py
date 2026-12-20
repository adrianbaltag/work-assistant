"""Redesign M5: the plugin's skill and agent texts point at the brain, and name only the four hooks.

A project's notes (requirements.md, plan.md, handoff.md, review-notes.md) are pages in its brain folder,
projects/NAME/. These tests read the texts git tracks, so a clone (what a fresh install gets) is what is checked.
"""
import re
import subprocess
import sys
from pathlib import Path

from tools import check_pack

REPO = Path(__file__).resolve().parent.parent
PLUGIN = REPO / "ticket-flow"
SKILLS = PLUGIN / "skills"


def tracked():
    """Every file git tracks under ticket-flow/, as paths inside the plugin (`skills/tdd/SKILL.md`)."""
    out = subprocess.run(["git", "ls-files", "ticket-flow"], cwd=REPO, capture_output=True, text=True,
                         check=True).stdout
    return {Path(line).relative_to("ticket-flow").as_posix() for line in out.splitlines() if line}


def texts():
    """Every skill and agent text (.md), as plugin paths. The ui-standards design catalog (data/) is data, not text."""
    return sorted(p for p in tracked() if p.endswith(".md") and p.startswith(("skills/", "agents/"))
                  and "/data/" not in p and (PLUGIN / p).exists())


def read(path):
    return (PLUGIN / path).read_text(encoding="utf-8")


def lines_with(pattern):
    """(path, line) for every text line that matches the pattern."""
    found = re.compile(pattern, re.I)
    return [(path, line.strip()) for path in texts() for line in read(path).splitlines() if found.search(line)]


# ---------- 1. the notes are in the brain, not in the repo ----------

OLD_NOTES = ("handoffs/HANDOFF.md", "tracking_log.md", "COMPLETED_HANDOFFS", "swap_handoff.py", "his_yes.py",
             "gates.json")


def test_no_skill_names_a_notes_file_in_the_repo():
    assert [(path, line) for path, line in lines_with("|".join(map(re.escape, OLD_NOTES)))] == []


# ---------- 2. only the four hooks ----------

# What the four hooks do (ticket-flow/hooks/hooks.json): session start hands the time, the brain index, the To do
# list and the repo's brain folder; the Bash guard refuses a force push, `git add .` and `commit -a`; the write
# guard refuses a secret written into the brain. A line that says "hook" must be about one of these.
FOUR_HOOKS = ("session start", "sessionstart", "force push", "git add .", "commit -a")
# "hook" in its plain sense, or about a hook that is not ours: these lines claim nothing about the plugin.
NOT_OURS = ("pre-commit", "a ruff rule or a hook", "ruff or a hook", "sharper hook", "a hook or a library",
            "not shipped here", "status hook's")


# Places a secret could also be written, where no hook of ours looks.
OTHER_PLACES = re.compile(r"\b(repos?|commits?|work folders?|ticket folders?|work_repos)\b")


def claims_a_gone_hook(line):
    """True when a line that says "hook" is about none of the four hooks (and not about somebody else's hook)."""
    low = line.lower()
    if any(word in low for word in NOT_OURS):
        return False
    if "secret" in low:                         # the write guard looks only at the brain: a line that names
        return "brain" not in low or bool(OTHER_PLACES.search(low))     # another place claims a guard we don't have
    return not any(word in low for word in FOUR_HOOKS)


def test_no_skill_claims_a_hook_that_is_gone():
    claims = [(path, line) for path, line in lines_with(r"\bhooks?\b") if claims_a_gone_hook(line)]
    gates = [(path, line) for path, line in lines_with(r"\bgates?\b") if "fuzzy gate" not in line]
    assert claims + gates == []


# ---------- 3. every script a skill runs ships with the plugin ----------

SCRIPT = re.compile(r"\$\{CLAUDE_SKILL_DIR\}[/\\]+((?:\.\.[/\\]+)*)scripts[/\\]+([\w.-]+\.py)")


def test_every_script_a_skill_names_is_in_the_plugin():
    missing = []
    for path in texts():
        if not path.startswith("skills/"):
            continue
        skill = PLUGIN / Path(path).parts[0] / Path(path).parts[1]
        for ups, name in SCRIPT.findall(read(path)):
            base = PLUGIN if ups else skill               # ../../scripts = the plugin's own scripts/
            script = (base / "scripts" / name).relative_to(PLUGIN).as_posix()
            if script not in tracked():
                missing.append((path, script))
    assert missing == []


def test_the_script_check_sees_a_skill_script_and_a_plugin_script():
    """The pattern above must catch both forms the skills use, or test 3 checks nothing."""
    text = 'python3 "${CLAUDE_SKILL_DIR}/../../scripts/brain_save.py" add\npython "${CLAUDE_SKILL_DIR}\\scripts\\search.py"'
    assert SCRIPT.findall(text) == [("../../", "brain_save.py"), ("", "search.py")]


# ---------- 4. no path of one laptop ----------

def test_no_skill_holds_a_path_of_one_laptop():
    assert lines_with(r"/Users/|C:\\Users\\") == []


# ---------- 5. one handoff skill, for a repo and for outside one ----------

def test_there_is_one_handoff_skill_and_it_covers_both_places():
    handoff_skills = sorted(p.name for p in SKILLS.iterdir() if p.is_dir() and "handoff" in p.name)
    assert handoff_skills == ["handoff"]
    text = read("skills/handoff/SKILL.md")
    assert "handoff.md" in text                          # in a repo: the project's page, edited in place
    assert "session_handoffs/" in text                   # outside a repo: a session page
    assert "brain_save.py" in text and "todo add" in text


# ---------- 6. every label passes the label check ----------

def test_every_skill_label_passes_the_label_check():
    sys.path.insert(0, str(SKILLS / "writing-for-agents" / "scripts"))
    import check_labels
    results = check_labels.check_folders([SKILLS])
    assert {result.name for result in results} >= {"handoff", "build-milestone", "second-brain"}
    assert [(result.name, result.problems) for result in results if result.problems] == []


# ---------- 14. the pack is what git tracks (the version: test_the_plugin_version_is_1_0_2, test_ticket_flow.py) ----------

def test_the_pack_matches_git():
    shipped = {p for p in tracked() if (PLUGIN / p).exists()}
    assert [entry for entry in check_pack.PACK if entry not in shipped] == []
    must_list = {p for p in shipped if re.fullmatch(r"skills/[^/]+/SKILL\.md|agents/[^/]+\.md|scripts/[^/]+\.py"
                                                    r"|hooks/[^/]+", p)}
    assert must_list - set(check_pack.PACK) == set()


# ---------- 15. the people's docs name no gate ----------

DOCS = ("README.md", "ticket-flow/README.md", "INSTALL.md", "work_repos_rules.md")


def test_the_readmes_and_the_rules_block_name_no_gate():
    found = []
    for doc in DOCS:
        for line in (REPO / doc).read_text(encoding="utf-8").splitlines():
            if re.search(r"\bgates?\b|gates\.json|gate_off|statusline\.py|tracking_log|handoffs/HANDOFF\.md",
                         line, re.I):
                found.append((doc, line.strip()))
    assert found == []
