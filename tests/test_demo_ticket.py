"""tools/demo_ticket.py: made-up ticket folders (and their brain folders) for ticket-flow live tries."""

import os
import re
import subprocess
import sys
from datetime import datetime
from pathlib import Path

import pytest

import brain_projects
import second_brain
from tools import demo_ticket as demo

NOW = datetime(2026, 12, 5, 10, 30)


@pytest.fixture
def folders(tmp_path):
    """(work_repos, brain): the brain has its index with the projects heading."""
    work_repos, brain = tmp_path / "work_repos", tmp_path / "brain"
    work_repos.mkdir()
    brain.mkdir()
    (brain / "index.md").write_text(second_brain.starter_index(), encoding="utf-8")
    return work_repos, brain


def test_all_eight_hook_states_are_covered():
    assert set(demo.STATES) == {"new", "old", "waiting", "plan", "build", "done", "reopened", "closed"}


def git_status(folder):
    return subprocess.run(["git", "status", "--porcelain", "--untracked-files=all"], cwd=folder,
                          capture_output=True, text=True, check=True).stdout.splitlines()


def test_new_state_is_a_repo_with_nothing_in_it_and_the_pasted_ticket_in_the_brain(folders):
    work_repos, brain = folders
    folder, made = demo.make(work_repos, brain, "new", NOW)
    assert [p.name for p in folder.iterdir()] == [".git"]
    text = (made / "requirements.md").read_text(encoding="utf-8")
    assert brain_projects.TICKET_HEADING in text and demo.WHAT in text and "**Status:**" not in text


@pytest.mark.parametrize("state", demo.STATES)
def test_the_notes_are_in_the_brain_and_the_repo_holds_none(folders, state):
    """Redesign M5: requirements.md and handoff.md are brain pages; the repo is committed and clean."""
    work_repos, brain = folders
    folder, made = demo.make(work_repos, brain, state, NOW)
    assert git_status(folder) == []
    for name in ("requirements.md", "handoff.md", "tracking_log.md", "ticket.md", "handoffs"):
        assert not (folder / name).exists(), name
    assert (made / "requirements.md").is_file()
    if state != "new":
        assert "Notes: second brain, projects/" in (folder / "CLAUDE.md").read_text(encoding="utf-8")


@pytest.mark.parametrize("state", [s for s in demo.STATES if s != "new"])
def test_the_handoff_has_the_three_headings_the_dashboard_reads(folders, state):
    work_repos, brain = folders
    _, made = demo.make(work_repos, brain, state, NOW)
    text = (made / "handoff.md").read_text(encoding="utf-8")
    for heading in brain_projects.HEADINGS.values():
        assert heading + "\n" in text
    assert brain_projects.read_handoff(text)["last"]          # a dated line under ## Last update


@pytest.mark.parametrize("state", ["old", "build", "done", "reopened", "closed"])
def test_a_ticket_with_a_plan_has_a_small_script_to_read(folders, state):
    work_repos, brain = folders
    folder, _ = demo.make(work_repos, brain, state, NOW)
    assert (folder / "script" / "x.py").is_file()


@pytest.mark.parametrize("state", ["old", "build", "done", "reopened", "closed"])
def test_the_tests_a_ticked_milestone_names_are_there_and_pass(folders, state):
    """0.2.8: a live try in "done" had Claude notice M2's test_writes_report did not exist."""
    work_repos, brain = folders
    folder, _ = demo.make(work_repos, brain, state, NOW)
    _, made = folder, brain / "projects" / folder.name
    named = {name for _, ticked, rest in brain_projects.milestone_lines(brain_projects.requirements_text(made)) if ticked
             for name in re.findall(r"\btest_\w+", rest)}
    assert named                                     # every one of these states has a ticked milestone with tests
    code = "".join(p.read_text(encoding="utf-8") for p in (folder / "script").glob("test_*.py"))
    assert {name for name in named if f"def {name}(" not in code} == set()
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(folder / "script")],
                         capture_output=True, text=True, cwd=folder)
    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.parametrize("state", demo.STATES)
def test_make_also_makes_a_brain_folder_that_follows_the_work_folder(folders, state):
    work_repos, brain = folders
    folder, made = demo.make(work_repos, brain, state, NOW)
    assert made == brain / "projects" / folder.name
    overview = brain_projects.read_overview(made)
    assert overview["title"] == f"Demo ticket {state}" and overview["goal"] == demo.WHAT
    assert brain_projects.repo_of(made, work_repos) == folder           # the dashboard finds the repo by the name
    assert f"(projects/{folder.name}/overview.md)" in (brain / "index.md").read_text(encoding="utf-8")


def test_names_count_up_from_9001_and_skip_taken_ones(folders):
    work_repos, brain = folders
    (brain / "completed_projects" / "DEMO-9002").mkdir(parents=True)
    first, _ = demo.make(work_repos, brain, "new", NOW)
    second, _ = demo.make(work_repos, brain, "closed", NOW)
    assert (first.name, second.name) == ("DEMO-9001", "DEMO-9003")


def test_remove_deletes_the_folder_the_brain_folders_and_the_index_line(folders):
    work_repos, brain = folders
    folder, made = demo.make(work_repos, brain, "closed", NOW)
    other, other_made = demo.make(work_repos, brain, "new", NOW)         # DEMO-9002: stays
    completed = brain / "completed_projects" / folder.name
    completed.mkdir(parents=True)
    keep = brain / "completed_projects" / "DEMO-90011"
    keep.mkdir()

    removed = demo.remove(work_repos, brain, folder.name)

    assert set(removed) == {folder, made, completed}
    assert not folder.exists() and not made.exists() and not completed.exists()
    assert keep.exists() and other.exists() and other_made.exists()
    index = (brain / "index.md").read_text(encoding="utf-8")
    assert f"projects/{folder.name}/" not in index and f"projects/{other.name}/" in index


def test_remove_with_nothing_there_removes_nothing(folders):
    work_repos, brain = folders
    assert demo.remove(work_repos, brain, "DEMO-9001") == []


@pytest.mark.parametrize("name", ["my-real-project", "DEMO-", "demo-9001", "DEMO-9001/..", "../DEMO-9001",
                                  "DEMO-9001 (2026-12-05 10-31)", ""])
def test_remove_refuses_any_name_that_is_not_demo_and_digits(folders, name):
    work_repos, brain = folders
    keep = work_repos / "my-real-project"
    keep.mkdir()
    with pytest.raises(demo.DemoError, match="DEMO-"):
        demo.remove(work_repos, brain, name)
    assert keep.exists()


def test_make_never_writes_over_an_existing_folder(folders, monkeypatch):
    work_repos, brain = folders
    (work_repos / "DEMO-9001").mkdir()
    (work_repos / "DEMO-9001" / "mine.txt").write_text("keep", encoding="utf-8")
    monkeypatch.setattr(demo, "next_name", lambda *_: "DEMO-9001")
    with pytest.raises(demo.DemoError, match="already exists"):
        demo.make(work_repos, brain, "closed", NOW)
    assert [p.name for p in (work_repos / "DEMO-9001").iterdir()] == ["mine.txt"]


def test_main_makes_and_removes_using_the_settings_folders(folders, tmp_path, capsys):
    work_repos, brain = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"brain_folder={brain}\nwork_repos_folder={work_repos}\n", encoding="utf-8")

    assert demo.main(["build"], settings=settings, now=NOW) == 0
    assert (work_repos / "DEMO-9001").is_dir()
    assert (brain / "projects" / "DEMO-9001" / "overview.md").is_file()
    assert "DEMO-9001" in capsys.readouterr().out

    assert demo.main(["--remove", "DEMO-9001"], settings=settings, now=NOW) == 0
    assert not (work_repos / "DEMO-9001").exists()
    assert not (brain / "projects" / "DEMO-9001").exists()


def test_main_prints_a_try_command_that_can_read_the_plugin_and_the_folder_above(folders, tmp_path, capsys):
    """Retro 2026-12-05: without --add-dir, claude -p could not read the side files; without --, it ate the prompt."""
    work_repos, brain = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"work_repos_folder={work_repos}\nbrain_folder={brain}\n", encoding="utf-8")

    assert demo.main(["new"], settings=settings, now=NOW) == 0
    out = capsys.readouterr().out
    plugin = Path(demo.__file__).resolve().parent.parent / "ticket-flow"
    line = next(row for row in out.splitlines() if "claude -p" in row)
    assert f'--add-dir "{plugin}"' in line and f'--add-dir "{work_repos}"' in line
    assert f'--add-dir "{brain}"' in line                               # 0.2.16: the brain has its own place
    assert line.rstrip().endswith('-- "<your message>"')
    assert "--continue" in out                                         # how to send the next turn
    assert str(work_repos / "DEMO-9001") in out                         # where to run it


def test_main_says_what_to_do_when_work_repos_folder_is_not_set(folders, tmp_path, capsys):
    _, brain = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"brain_folder={brain}\n", encoding="utf-8")
    assert demo.main(["new"], settings=settings, now=NOW) == 1
    assert "work_repos_folder=" in capsys.readouterr().out


def test_main_refusal_is_plain_english_and_exits_1(folders, tmp_path, capsys):
    work_repos, brain = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"brain_folder={brain}\nwork_repos_folder={work_repos}\n", encoding="utf-8")
    assert demo.main(["--remove", "my-real-project"], settings=settings, now=NOW) == 1
    assert "DEMO-" in capsys.readouterr().out


# ---------- review round 1: missing folders and failed writes or deletes are plain English ----------

def test_main_with_a_missing_brain_folder_says_so_and_leaves_no_folder_behind(folders, tmp_path, capsys):
    work_repos, _ = folders
    settings = tmp_path / "settings.ini"
    settings.write_text(f"brain_folder={tmp_path / 'no-such-folder'}\nwork_repos_folder={work_repos}\n",
                        encoding="utf-8")
    assert demo.main(["closed"], settings=settings, now=NOW) == 1
    assert "brain_folder=" in capsys.readouterr().out
    assert list(work_repos.iterdir()) == []


def test_make_that_fails_to_make_the_brain_folder_takes_the_work_folder_away_again(folders, monkeypatch):
    work_repos, brain = folders

    def locked(*_, **__):
        raise PermissionError(13, "Permission denied", str(brain / "projects" / "DEMO-9001"))

    monkeypatch.setattr(demo.brain_projects, "new_project", locked)
    with pytest.raises(demo.DemoError, match="Nothing was made"):
        demo.make(work_repos, brain, "closed", NOW)
    assert list(work_repos.iterdir()) == []


def test_make_with_no_projects_heading_in_the_index_takes_the_work_folder_away_again(folders):
    work_repos, brain = folders
    (brain / "index.md").write_text("# Index\n", encoding="utf-8")
    with pytest.raises(demo.DemoError, match="Nothing was made"):
        demo.make(work_repos, brain, "closed", NOW)
    assert list(work_repos.iterdir()) == [] and not (brain / "projects" / "DEMO-9001").exists()


def test_remove_that_fails_on_a_locked_file_says_what_went_and_what_stayed(folders, monkeypatch):
    work_repos, brain = folders
    folder, made = demo.make(work_repos, brain, "closed", NOW)
    real_remove_tree = demo.notes.remove_tree

    def remove_tree(path):
        if path == made:
            raise PermissionError(13, "Permission denied", str(made / "overview.md"))
        real_remove_tree(path)

    monkeypatch.setattr(demo.notes, "remove_tree", remove_tree)
    with pytest.raises(demo.DemoError) as err:
        demo.remove(work_repos, brain, folder.name)
    said = str(err.value)
    assert f"Deleted {folder}" in said and f"Could not delete {made}" in said and "run this again" in said


def test_make_that_cannot_make_the_folder_deletes_nothing(folders, monkeypatch):
    work_repos, brain = folders
    other = work_repos / "DEMO-9001"

    def appears(self, *args, **kwargs):     # someone else makes the folder just before this run does
        os.mkdir(other)                     # not Path.mkdir: that is this fake
        (other / "theirs.txt").write_text("keep", encoding="utf-8")
        raise FileExistsError(17, "File exists", str(other))

    monkeypatch.setattr(demo.Path, "mkdir", appears)
    with pytest.raises(demo.DemoError, match="Nothing was made"):
        demo.make(work_repos, brain, "closed", NOW)
    monkeypatch.undo()
    assert (other / "theirs.txt").is_file()


# ---------- review round 2: a failed clean-up is told ----------

def test_make_whose_clean_up_fails_says_what_stayed_and_how_to_remove_it(folders, monkeypatch):
    work_repos, brain = folders

    def locked(*_, **__):
        raise PermissionError(13, "Permission denied", str(brain / "projects" / "DEMO-9001"))

    def stuck(path, *args, **kwargs):
        raise PermissionError(13, "Permission denied", str(path))

    monkeypatch.setattr(demo.brain_projects, "new_project", locked)     # runs after the work folder was made
    monkeypatch.setattr(demo.notes, "remove_tree", stuck)
    with pytest.raises(demo.DemoError) as err:
        demo.make(work_repos, brain, "closed", NOW)
    said = str(err.value)
    assert "Nothing was made" not in said
    assert str(work_repos / "DEMO-9001") in said
    assert "--remove DEMO-9001" in said
