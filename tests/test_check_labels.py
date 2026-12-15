"""check_labels.py (writing-for-agents): the skill label check. Made-up skill folders only."""
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "ticket-flow" / "skills" / "writing-for-agents" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import check_labels  # noqa: E402

GOOD = "Sorts made-up fruit baskets by colour. Use when the user asks to sort a basket."


def skill(folder, name, description=GOOD, extra="", body="Steps.\n"):
    path = folder / name / "SKILL.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"---\nname: {name}\ndescription: {description}\n{extra}---\n{body}", encoding="utf-8")
    return path


def problems_of(results, name):
    return next(result.problems for result in results if result.name == name)


def test_a_good_label_is_ok(tmp_path):
    skill(tmp_path, "fruit-sorter")
    results = check_labels.check_folders([tmp_path])
    assert problems_of(results, "fruit-sorter") == []


def test_an_empty_label_is_flagged(tmp_path):
    skill(tmp_path, "empty-one", description="")
    assert any("empty" in problem for problem in problems_of(check_labels.check_folders([tmp_path]), "empty-one"))


def test_a_label_with_no_when_part_is_flagged(tmp_path):
    skill(tmp_path, "no-when", description="Sorts made-up fruit baskets by colour.")
    assert any("when" in problem for problem in problems_of(check_labels.check_folders([tmp_path]), "no-when"))


def test_a_skill_only_he_starts_needs_no_when_part(tmp_path):
    skill(tmp_path, "typed-only", description="Sorts made-up fruit baskets.", extra="disable-model-invocation: true\n")
    assert problems_of(check_labels.check_folders([tmp_path]), "typed-only") == []


def test_a_misspelled_field_is_flagged(tmp_path):
    skill(tmp_path, "typo-field", extra="alowed-tools: Read\n")
    found = problems_of(check_labels.check_folders([tmp_path]), "typo-field")
    assert any("alowed-tools" in problem for problem in found)


def test_a_long_label_is_flagged(tmp_path):
    skill(tmp_path, "long-one", description="Use when sorting. " + "x" * 1100)
    assert any("1,024" in problem for problem in problems_of(check_labels.check_folders([tmp_path]), "long-one"))


def test_a_name_that_is_not_the_folder_or_breaks_the_rule_is_flagged(tmp_path):
    path = skill(tmp_path, "right-folder")
    path.write_text(path.read_text(encoding="utf-8").replace("name: right-folder", "name: Wrong_Name"),
                    encoding="utf-8")
    found = problems_of(check_labels.check_folders([tmp_path]), "right-folder")
    assert any("folder" in problem for problem in found)
    assert any("lowercase" in problem for problem in found)


def test_no_frontmatter_is_flagged(tmp_path):
    path = tmp_path / "bare" / "SKILL.md"
    path.parent.mkdir()
    path.write_text("Just steps, no top block.\n", encoding="utf-8")
    assert any("frontmatter" in problem for problem in problems_of(check_labels.check_folders([tmp_path]), "bare"))


def test_two_near_identical_labels_are_flagged_both(tmp_path):
    skill(tmp_path, "sorter-one")
    skill(tmp_path, "sorter-two", description=GOOD.replace("colour", "color"))
    results = check_labels.check_folders([tmp_path])
    assert any("sorter-two" in problem for problem in problems_of(results, "sorter-one"))
    assert any("sorter-one" in problem for problem in problems_of(results, "sorter-two"))


def test_a_folded_label_is_read_whole(tmp_path):
    skill(tmp_path, "folded", description=">\n  Sorts made-up fruit baskets.\n  Use when the user asks.")
    assert problems_of(check_labels.check_folders([tmp_path]), "folded") == []


def test_synced_and_hidden_folders_are_skipped(tmp_path):
    skill(tmp_path / "synced", "not-his", description="")
    skill(tmp_path, ".trash", description="")
    skill(tmp_path, "fruit-sorter")
    assert [result.name for result in check_labels.check_folders([tmp_path])] == ["fruit-sorter"]


def test_one_file_is_checked_against_its_neighbours(tmp_path):
    skill(tmp_path, "sorter-one")
    two = skill(tmp_path, "sorter-two", description=GOOD.replace("colour", "color"))
    result = check_labels.check_one(two, [tmp_path])
    assert result.name == "sorter-two" and any("sorter-one" in problem for problem in result.problems)


def test_the_command_lists_every_skill_and_exits_1_on_a_problem(tmp_path):
    skill(tmp_path, "fruit-sorter")
    skill(tmp_path, "no-when", description="Sorts made-up fruit baskets by colour.")
    done = subprocess.run([sys.executable, str(SCRIPTS / "check_labels.py"), str(tmp_path)],
                          capture_output=True, text=True)
    lines = done.stdout.splitlines()
    assert done.returncode == 1
    assert any(line.startswith("OK") and "fruit-sorter" in line for line in lines)
    assert any(line.startswith("PROBLEM") and "no-when" in line for line in lines)


@pytest.mark.parametrize("folder", sorted(p.name for p in (ROOT / "ticket-flow" / "skills").iterdir() if p.is_dir()))
def test_every_plugin_skill_is_listed(folder):
    names = [result.name for result in check_labels.check_folders([ROOT / "ticket-flow" / "skills"])]
    assert folder in names
